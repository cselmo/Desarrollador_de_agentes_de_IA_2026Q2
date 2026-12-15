"""App FastAPI. Correr desde la raíz del proyecto:   uvicorn backend.main:app --port 8000
(o ./start.sh, que levanta backend y frontend). Documentación interactiva en http://localhost:8000/docs
"""
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import rag
from .agent.graph import construir_grafo
from .api.routes import router
from .config import configuracion
from .db import pedidos, tickets
from .llm.provider import crear_proveedor
from .observabilidad import iniciar_traza, registrar, trace_id_actual


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    iniciar_traza("arranque")
    cfg = configuracion()                     # fail fast: si falta configuración, el proceso no arranca
    app.state.cfg = cfg
    app.state.usuarios = cfg.usuarios_por_clave()
    tickets.inicializar(cfg.ruta_tickets)
    pedidos.inicializar(cfg.ruta_pedidos)
    app.state.grafo, app.state.motivo_no_listo = None, ""
    try:
        rag.verificar_indice(cfg)             # índice incompatible -> vivo pero NO listo (/ready = 503)
        app.state.grafo = construir_grafo(cfg, crear_proveedor(cfg))
        registrar("servicio_listo", proveedor=cfg.proveedor, modelo=cfg.modelo_generacion,
                  defensas_activas=cfg.defensas_activas)
    except Exception as err:
        app.state.motivo_no_listo = f"{type(err).__name__}: {err}"
        registrar("servicio_no_listo", nivel=40, error_type=type(err).__name__, error=str(err)[:300])
    yield
    registrar("servicio_detenido")


app = FastAPI(title="TP — Asistente de documentación JavaScript", version="0.1.0", lifespan=ciclo_de_vida)
app.include_router(router)


@app.middleware("http")
async def traza_por_pedido(request: Request, call_next):
    iniciar_traza()
    inicio = time.perf_counter()
    respuesta = await call_next(request)
    registrar("pedido", metodo=request.method, ruta=request.url.path, estado_http=respuesta.status_code,
              duracion_ms=round((time.perf_counter() - inicio) * 1000, 1))
    respuesta.headers["X-Trace-Id"] = trace_id_actual()
    return respuesta


@app.exception_handler(Exception)
async def error_inesperado(request: Request, exc: Exception):
    # El detalle va a los logs; al cliente, un mensaje genérico y el trace_id (nunca stack traces ni rutas)
    registrar("error", nivel=40, error_type=type(exc).__name__, error=str(exc)[:300], ruta=request.url.path)
    return JSONResponse({"detail": "Error interno. Si persiste, informá el trace_id.", "trace_id": trace_id_actual()},
                        status_code=500)
