"""El servicio HTTP. Correr con:   uvicorn servicio.main:app --port 8000
Documentación interactiva automática en http://localhost:8000/docs
"""
import secrets
import time
from contextlib import asynccontextmanager

from botocore.exceptions import BotoCoreError, ClientError, ConnectTimeoutError, ReadTimeoutError
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import registro
from .config import Configuracion
from .observabilidad import iniciar_traza, registrar, spans_actuales, trace_id_actual
from .rag import CORPUS, SistemaRAG
from .seguridad import LimitadorDeTasa, senales_de_inyeccion


# ----------------------------------------------------------------- arranque y apagado
@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    iniciar_traza("arranque")
    cfg = Configuracion()                                  # falla acá si falta configuración obligatoria
    app.state.cfg = cfg
    app.state.usuarios = cfg.usuarios_por_clave()
    app.state.limitador = LimitadorDeTasa(cfg.servicio_pedidos_por_minuto)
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


# ----------------------------------------------------------------- contratos (entrada y salida)
class PreguntaEntrada(BaseModel):
    pregunta: str = Field(min_length=3, max_length=10_000, examples=["¿Por qué fetch no falla con un 404?"])


class Fuente(BaseModel):
    ref: int
    id: str
    url: str


class RespuestaSalida(BaseModel):
    respuesta: str
    fuentes: list[Fuente]
    trace_id: str
    tokens_entrada: int
    tokens_salida: int
    costo_usd: float
    latencia_ms: float
    avisos: list[str]


# ----------------------------------------------------------------- errores en formato estándar (RFC 9457)
def problema(status: int, titulo: str, detalle: str, instancia: str, headers: dict | None = None) -> JSONResponse:
    cuerpo = {"type": f"https://ejemplo.edu/problemas/{status}", "title": titulo, "status": status,
              "detail": detalle, "instance": instancia, "trace_id": trace_id_actual()}
    return JSONResponse(cuerpo, status_code=status, headers=headers, media_type="application/problem+json")


@app.exception_handler(HTTPException)
async def manejar_http(request: Request, exc: HTTPException):
    return problema(exc.status_code, {401: "No autenticado", 404: "No encontrado", 422: "Pedido inválido",
                                      429: "Demasiados pedidos", 503: "Servicio no disponible"}.get(exc.status_code, "Error"),
                    str(exc.detail), request.url.path, getattr(exc, "headers", None))


@app.exception_handler(RequestValidationError)
async def manejar_validacion(request: Request, exc: RequestValidationError):
    campos = "; ".join(f"{'.'.join(str(x) for x in e['loc'][1:])}: {e['msg']}" for e in exc.errors())
    return problema(422, "Pedido inválido", campos, request.url.path)


@app.exception_handler(Exception)
async def manejar_inesperado(request: Request, exc: Exception):
    # El detalle va a los LOGS, nunca al cliente (no exponer rutas, consultas ni stack traces)
    if isinstance(exc, (ReadTimeoutError, ConnectTimeoutError)):
        status, titulo = 504, "El modelo no respondió a tiempo"
    elif isinstance(exc, ClientError) and exc.response["Error"]["Code"] in ("ThrottlingException", "ServiceUnavailableException"):
        status, titulo = 503, "El proveedor del modelo está saturado"
    elif isinstance(exc, (ClientError, BotoCoreError)):
        status, titulo = 502, "Falló el proveedor del modelo"
    else:
        status, titulo = 500, "Error interno"
    registrar("error", error_type=type(exc).__name__, error=str(exc)[:300], ruta=request.url.path)
    return problema(status, titulo, "Si el problema persiste, informá el trace_id.", request.url.path)


# ----------------------------------------------------------------- traza por pedido
@app.middleware("http")
async def traza_por_pedido(request: Request, call_next):
    # Si el cliente manda un traceparent (W3C Trace Context), continuamos su traza; si no, empezamos una
    traceparent = request.headers.get("traceparent", "")
    partes = traceparent.split("-")
    iniciar_traza(partes[1] if len(partes) == 4 and len(partes[1]) == 32 else None)
    inicio = time.perf_counter()
    respuesta = await call_next(request)
    registrar("pedido", metodo=request.method, ruta=request.url.path, estado_http=respuesta.status_code,
              duracion_ms=round((time.perf_counter() - inicio) * 1000, 1))
    respuesta.headers["X-Trace-Id"] = trace_id_actual()
    return respuesta


# ----------------------------------------------------------------- autenticación y límite de tasa
def usuario_autenticado(request: Request, x_api_key: str | None = Header(default=None)) -> str:
    if x_api_key:
        for clave, usuario in request.app.state.usuarios.items():
            if secrets.compare_digest(x_api_key, clave):    # comparación en tiempo constante
                return usuario
    raise HTTPException(401, "Falta la API key o es inválida (encabezado X-API-Key).")


def con_limite_de_tasa(request: Request, usuario: str = Depends(usuario_autenticado)) -> str:
    permitido, esperar = request.app.state.limitador.permitir(usuario)
    if not permitido:
        raise HTTPException(429, f"Superaste el límite de pedidos por minuto. Reintentá en {esperar} s.",
                            headers={"Retry-After": str(max(1, round(esperar)))})
    return usuario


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


@app.post("/v1/preguntas", response_model=RespuestaSalida, tags=["asistente"],
          summary="Responde una pregunta sobre la documentación, con citas")
def preguntar(entrada: PreguntaEntrada, request: Request, usuario: str = Depends(con_limite_de_tasa)):
    # 'def' y no 'async def': boto3 es bloqueante; FastAPI corre esto en un pool de hilos
    cfg = request.app.state.cfg
    if not request.app.state.rag.listo:
        raise HTTPException(503, "El servicio todavía no está listo para responder.")
    if len(entrada.pregunta) > cfg.servicio_max_caracteres:
        raise HTTPException(422, f"La pregunta supera el máximo de {cfg.servicio_max_caracteres} caracteres.")

    senales = senales_de_inyeccion(entrada.pregunta)        # solo para registrar y medir, no bloquea
    registrar("pregunta_recibida", usuario=usuario, caracteres=len(entrada.pregunta), senales_inyeccion=senales)

    inicio = time.perf_counter()
    resultado = request.app.state.rag.responder(entrada.pregunta, defensas=True)
    latencia = round((time.perf_counter() - inicio) * 1000, 1)

    avisos = resultado["avisos"] + [f"senal:{s}" for s in senales]
    registro.guardar(cfg.servicio_ruta_db, trace_id=trace_id_actual(), usuario=usuario, estado_http=200,
                     latencia_ms=latencia, tokens_entrada=resultado["tokens_entrada"],
                     tokens_salida=resultado["tokens_salida"], costo_usd=resultado["costo_usd"], avisos=avisos)
    registrar("respuesta_enviada", latencia_ms=latencia, costo_usd=resultado["costo_usd"],
              etapas={s["nombre"]: s["duracion_ms"] for s in spans_actuales()}, avisos=avisos)
    return RespuestaSalida(**{**resultado, "avisos": avisos}, trace_id=trace_id_actual(), latencia_ms=latencia)


@app.get("/v1/metricas", tags=["operación"], summary="Latencia, tokens y costo agregados")
def metricas(request: Request, usuario: str = Depends(usuario_autenticado)):
    return registro.resumen(request.app.state.cfg.servicio_ruta_db)
