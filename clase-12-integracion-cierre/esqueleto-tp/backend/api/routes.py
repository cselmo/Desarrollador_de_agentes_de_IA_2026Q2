"""Rutas: POST /predict, GET /health, GET /ready. El contrato de /predict es el de la consigna."""
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..db import pedidos
from ..observabilidad import costo_usd, registrar, spans_actuales, trace_id_actual, uso_actual
from .seguridad import sanear_salida, usuario_autenticado

router = APIRouter()


class Mensaje(BaseModel):
    role: Literal["user", "assistant"]          # "system" NO: el cliente no manda instrucciones de sistema
    content: str = Field(max_length=10_000)


class PredictEntrada(BaseModel):
    prompt: str = Field(min_length=1, max_length=4_000)
    history: list[Mensaje] = Field(default=[], max_length=30)
    debug: bool = False


class PredictSalida(BaseModel):
    response: str
    trace_id: str
    state: dict | None = None


@router.get("/health", tags=["operación"], summary="Liveness: ¿el proceso responde?")
def health():
    return {"estado": "ok"}


@router.get("/ready", tags=["operación"], summary="Readiness: ¿puede atender pedidos?")
def ready(request: Request):
    if getattr(request.app.state, "grafo", None) is None:
        raise HTTPException(503, f"No listo: {request.app.state.motivo_no_listo}")
    return {"estado": "listo"}


@router.post("/predict", response_model=PredictSalida, response_model_exclude_none=True, tags=["agente"])
def predict(entrada: PredictEntrada, request: Request, usuario: str = Depends(usuario_autenticado)):
    # 'def' y no 'async def': las llamadas al proveedor son bloqueantes; FastAPI corre esto en un pool de hilos
    app = request.app
    cfg = app.state.cfg
    if app.state.grafo is None:
        raise HTTPException(503, "El servicio no está listo.")
    registrar("pedido_recibido", usuario=usuario, caracteres=len(entrada.prompt), mensajes_historial=len(entrada.history))

    inicio = time.perf_counter()
    estado = app.state.grafo.invoke({
        "usuario": usuario,                                   # lo fija el código, no el cliente ni el modelo
        "prompt": entrada.prompt,
        "history": [m.model_dump() for m in entrada.history],
        "defensas": cfg.defensas_activas,
        "messages": [{"role": "user", "content": entrada.prompt}],
    })
    respuesta = estado.get("response", "")
    if cfg.defensas_activas:                                  # la salida del modelo es no confiable
        respuesta, removidos = sanear_salida(respuesta, cfg.lista_dominios_permitidos())
        if removidos:
            registrar("enlaces_removidos", cantidad=len(removidos))

    latencia = round((time.perf_counter() - inicio) * 1000, 1)
    uso = uso_actual()
    costo = costo_usd(uso["tokens_entrada"], uso["tokens_salida"], cfg.precio_entrada_usd_millon, cfg.precio_salida_usd_millon)
    etapas = {s["nombre"]: s["duracion_ms"] for s in spans_actuales()}
    pedidos.guardar(cfg.ruta_pedidos, trace_id=trace_id_actual(), usuario=usuario, ruta=estado.get("route"),
                    latencia_ms=latencia, tokens_entrada=uso["tokens_entrada"], tokens_salida=uso["tokens_salida"],
                    costo_usd=costo, etapas_ms=str(etapas))
    registrar("respuesta_enviada", ruta=estado.get("route"), latencia_ms=latencia, costo_usd=costo, **uso)

    state = None
    if entrada.debug:   # nunca incluir el system prompt, credenciales ni datos de otros usuarios
        state = {
            "messages": estado.get("messages", []),
            "retrieved_docs": estado.get("retrieved_docs", []),
            "ticket_id": estado.get("ticket_id"),
            "route": estado.get("route"),
            "uso": {**uso, "costo_usd": costo},
            "etapas_ms": etapas,
        }
    return PredictSalida(response=respuesta, trace_id=trace_id_actual(), state=state)
