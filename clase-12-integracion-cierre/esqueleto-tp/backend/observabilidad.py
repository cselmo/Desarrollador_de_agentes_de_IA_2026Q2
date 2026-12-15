"""Observabilidad: logs estructurados (JSON, una línea por evento, a stdout), trazas y spans.

- Cada pedido tiene un trace_id. Todos los eventos de ese pedido lo llevan.
- Cada etapa (nodo del grafo, llamada al modelo, herramienta) es un "span" con su duración y atributos.
- Los atributos de las llamadas al modelo siguen las convenciones de OpenTelemetry para IA generativa (gen_ai.*).
- Nunca se registran secretos (API keys, credenciales).

Uso:
    with span("nodo recuperar", k=4) as s:
        ...
        s["chunk_ids"] = [...]           # atributos que se agregan adentro
    registrar("evento", dato=1)
"""
import contextvars
import json
import logging
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

# Variables "de contexto": cada pedido (aunque se atiendan varios a la vez) ve SU propio valor
_trace_id = contextvars.ContextVar("trace_id", default="-")
_spans = contextvars.ContextVar("spans", default=None)
_uso = contextvars.ContextVar("uso", default=None)


def iniciar_traza(trace_id: str | None = None) -> str:
    tid = trace_id or uuid.uuid4().hex
    _trace_id.set(tid)
    _spans.set([])
    _uso.set({"tokens_entrada": 0, "tokens_salida": 0})
    return tid


def trace_id_actual() -> str:
    return _trace_id.get()


def spans_actuales() -> list[dict]:
    return _spans.get() or []


def acumular_uso(tokens_entrada: int, tokens_salida: int) -> None:
    """Lo llama el proveedor en cada llamada al modelo: así el costo del pedido sale de un solo lugar."""
    uso = _uso.get()
    if uso is not None:
        uso["tokens_entrada"] += tokens_entrada
        uso["tokens_salida"] += tokens_salida


def uso_actual() -> dict:
    return dict(_uso.get() or {"tokens_entrada": 0, "tokens_salida": 0})


class FormatoJSON(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        evento = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "evento": record.getMessage(),
            "trace_id": trace_id_actual(),
            **getattr(record, "datos", {}),
        }
        return json.dumps(evento, ensure_ascii=False, default=str)


def _crear_logger() -> logging.Logger:
    logger = logging.getLogger("tp")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(FormatoJSON())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


log = _crear_logger()


def registrar(evento: str, nivel: int = logging.INFO, **datos) -> None:
    log.log(nivel, evento, extra={"datos": datos})


@contextmanager
def span(nombre: str, **atributos):
    datos = dict(atributos)
    inicio = time.perf_counter()
    try:
        yield datos
    except Exception as err:
        datos["error.type"] = type(err).__name__
        raise
    finally:
        datos["duracion_ms"] = round((time.perf_counter() - inicio) * 1000, 1)
        lista = _spans.get()
        if lista is not None:
            lista.append({"nombre": nombre, **datos})
        registrar("span", nombre=nombre, **datos)


def costo_usd(tokens_entrada: int, tokens_salida: int, precio_entrada: float, precio_salida: float) -> float:
    return round(tokens_entrada / 1e6 * precio_entrada + tokens_salida / 1e6 * precio_salida, 6)
