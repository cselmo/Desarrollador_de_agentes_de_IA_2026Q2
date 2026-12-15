"""El servicio HTTP. Correr con:   uvicorn servicio.main:app --port 8000
Documentación interactiva automática en http://localhost:8000/docs

Expone el mismo contrato que pide el TP:  POST /predict  (X-API-Key · prompt · history · debug)
"""
import secrets
import time
from contextlib import asynccontextmanager
from typing import Literal

from botocore.exceptions import BotoCoreError, ClientError, ConnectTimeoutError, ReadTimeoutError
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import registro
from .config import Configuracion
from .observabilidad import iniciar_traza, registrar, spans_actuales, trace_id_actual
from .rag import CORPUS, SistemaRAG


# ----------------------------------------------------------------- arranque y apagado
@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    iniciar_traza("arranque")
    cfg = Configuracion()                                  # falla acá si falta configuración obligatoria
    app.state.cfg = cfg
    app.state.usuarios = cfg.usuarios_por_clave()
    registro.inicializar(cfg.servicio_ruta_db)
    app.state.rag = SistemaRAG(cfg)
    app.state.ultimo_intento_indice = 0.0
    intentar_cargar_indice(app)          # si falla (p. ej. credenciales), el proceso sigue VIVO pero NO LISTO
    yield
    registrar("servicio_detenido")


def intentar_cargar_indice(app: FastAPI) -> None:
    """Carga el índice. Si falla, lo registra y deja el servicio sin estar listo (/ready = 503).
    Se reintenta desde /ready, como mucho cada 30 segundos."""
    app.state.ultimo_intento_indice = time.monotonic()
    try:
        app.state.rag.cargar_indice(CORPUS)
        registrar("servicio_listo", documentos=len(CORPUS))
    except Exception as err:
        registrar("indice_no_cargado", nivel=40, error_type=type(err).__name__, error=str(err)[:200])


app = FastAPI(title="Asistente de documentación JavaScript", version="1.0.0",
              description="RAG sobre documentación de MDN. Clase 11 del curso.", lifespan=ciclo_de_vida)


# ----------------------------------------------------------------- contrato (entrada y salida)
class Mensaje(BaseModel):
    role: Literal["user", "assistant"]          # "system" NO: el cliente no puede mandar instrucciones de sistema
    content: str = Field(max_length=10_000)


class PredictEntrada(BaseModel):
    prompt: str = Field(min_length=1, max_length=2_000, examples=["¿Por qué fetch no falla con un 404?"])
    history: list[Mensaje] = Field(default=[], max_length=20)
    debug: bool = False


class PredictSalida(BaseModel):
    response: str
    trace_id: str
    state: dict | None = None                   # solo con debug=true


# ----------------------------------------------------------------- errores: el detalle va a los logs, no al cliente
@app.exception_handler(Exception)
async def manejar_inesperado(request: Request, exc: Exception):
    if isinstance(exc, (ReadTimeoutError, ConnectTimeoutError)):
        status, detalle = 504, "El modelo no respondió a tiempo."
    elif isinstance(exc, ClientError) and exc.response["Error"]["Code"] in ("ThrottlingException", "ServiceUnavailableException"):
        status, detalle = 503, "El proveedor del modelo está saturado."
    elif isinstance(exc, (ClientError, BotoCoreError)):
        status, detalle = 502, "Falló el proveedor del modelo."
    else:
        status, detalle = 500, "Error interno."
    registrar("error", nivel=40, error_type=type(exc).__name__, error=str(exc)[:300], ruta=request.url.path)
    return JSONResponse({"detail": detalle, "trace_id": trace_id_actual()}, status_code=status)


# ----------------------------------------------------------------- traza por pedido
@app.middleware("http")
async def traza_por_pedido(request: Request, call_next):
    iniciar_traza()
    inicio = time.perf_counter()
    respuesta = await call_next(request)
    registrar("pedido", metodo=request.method, ruta=request.url.path, estado_http=respuesta.status_code,
              duracion_ms=round((time.perf_counter() - inicio) * 1000, 1))
    respuesta.headers["X-Trace-Id"] = trace_id_actual()
    return respuesta


# ----------------------------------------------------------------- autenticación
def usuario_autenticado(request: Request, x_api_key: str | None = Header(default=None)) -> str:
    """El usuario sale de la API key, nunca del cuerpo del pedido ni de lo que diga el modelo."""
    if x_api_key:
        for clave, usuario in request.app.state.usuarios.items():
            if secrets.compare_digest(x_api_key, clave):    # comparación en tiempo constante
                return usuario
    raise HTTPException(401, "Falta la API key o es inválida (encabezado X-API-Key).")


# ----------------------------------------------------------------- endpoints
@app.get("/health", tags=["operación"], summary="Liveness: ¿el proceso responde?")
def health():
    return {"estado": "ok"}


@app.get("/ready", tags=["operación"], summary="Readiness: ¿puede atender pedidos?")
def ready(request: Request):
    rag = getattr(request.app.state, "rag", None)
    if rag is not None and not rag.listo and time.monotonic() - request.app.state.ultimo_intento_indice > 30:
        intentar_cargar_indice(request.app)
    if rag is None or not rag.listo:
        raise HTTPException(503, "El índice no está cargado (ver logs: evento indice_no_cargado).")
    return {"estado": "listo", "documentos": len(rag.documentos)}


@app.post("/predict", response_model=PredictSalida, response_model_exclude_none=True, tags=["asistente"],
          summary="Responde una pregunta sobre la documentación, con citas")
def predict(entrada: PredictEntrada, request: Request, usuario: str = Depends(usuario_autenticado)):
    # 'def' y no 'async def': boto3 es bloqueante; FastAPI corre esto en un pool de hilos
    cfg = request.app.state.cfg
    if not request.app.state.rag.listo:
        raise HTTPException(503, "El servicio todavía no está listo para responder.")
    registrar("pedido_recibido", usuario=usuario, caracteres=len(entrada.prompt), mensajes_historial=len(entrada.history))

    inicio = time.perf_counter()
    historial = [m.model_dump() for m in entrada.history]
    resultado = request.app.state.rag.responder(entrada.prompt, historial, defensas=True)
    latencia = round((time.perf_counter() - inicio) * 1000, 1)
    etapas = {s["nombre"]: s["duracion_ms"] for s in spans_actuales()}
    ruta = "sin_evidencia" if not resultado["chunks"] else "rag"

    registro.guardar(cfg.servicio_ruta_db, trace_id=trace_id_actual(), usuario=usuario, ruta=ruta,
                     latencia_ms=latencia, tokens_entrada=resultado["tokens_entrada"],
                     tokens_salida=resultado["tokens_salida"], costo_usd=resultado["costo_usd"])
    registrar("respuesta_enviada", ruta=ruta, latencia_ms=latencia, costo_usd=resultado["costo_usd"],
              etapas=etapas, avisos=resultado["avisos"])

    estado = None
    if entrada.debug:   # el estado interno solo se expone si se pide; nunca incluye el system prompt ni secretos
        estado = {"route": ruta, "retrieved_docs": resultado["chunks"], "avisos": resultado["avisos"],
                  "uso": {"tokens_entrada": resultado["tokens_entrada"], "tokens_salida": resultado["tokens_salida"],
                          "costo_usd": resultado["costo_usd"]},
                  "etapas_ms": etapas}
    return PredictSalida(response=resultado["respuesta"], trace_id=trace_id_actual(), state=estado)
