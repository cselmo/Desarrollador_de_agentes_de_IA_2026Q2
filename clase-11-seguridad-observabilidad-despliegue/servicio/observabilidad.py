"""Observabilidad: logs estructurados (JSON, una línea por evento, a stdout), trazas y spans por etapa.

- Cada pedido tiene un trace_id. Todos los eventos de ese pedido lo llevan.
- Cada etapa (embeddings, recuperación, generación…) es un "span" con su duración y atributos.
- Los nombres de atributos siguen las convenciones de OpenTelemetry para IA generativa (gen_ai.*).
- El CONTENIDO (texto de preguntas y respuestas) no se registra salvo que se active, y siempre redactado.
"""
import contextvars
import json
import logging
import re
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

# Variables "de contexto": cada pedido (aunque se atiendan varios a la vez) ve SU propio valor
_trace_id = contextvars.ContextVar("trace_id", default="-")
_spans = contextvars.ContextVar("spans", default=None)


def iniciar_traza(trace_id: str | None = None) -> str:
    """Arranca una traza nueva (o continúa la que vino del cliente) y la deja activa para este pedido."""
    tid = trace_id or uuid.uuid4().hex
    _trace_id.set(tid)
    _spans.set([])
    return tid


def trace_id_actual() -> str:
    return _trace_id.get()


def spans_actuales() -> list[dict]:
    return _spans.get() or []


class FormatoJSON(logging.Formatter):
    """Convierte cada registro de log en una línea de JSON."""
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
    logger = logging.getLogger("servicio")
    if not logger.handlers:                       # evitar handlers duplicados si se importa dos veces
        handler = logging.StreamHandler(sys.stdout)   # logs = flujo de eventos a la salida estándar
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
    """Mide una etapa. Uso:
        with span("recuperar", k=3) as s:
            ...
            s["resultados"] = 2      # se pueden agregar atributos adentro
    Al salir registra un evento 'span' con la duración y, si hubo excepción, su tipo."""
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


# --- Redacción de datos sensibles (OWASP Logging Cheat Sheet: no registrar tokens, PII, credenciales) ---
_PATRONES_SENSIBLES = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<email>"),
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "<clave_aws>"),
    (re.compile(r"(?i)\b(api[_-]?key|token|password|contraseña|secret)\b\s*[:=]\s*\S+"), r"\1=<redactado>"),
    (re.compile(r"\+?\d[\d\s-]{7,}\d"), "<numero>"),
]


def redactar(texto: str) -> str:
    for patron, reemplazo in _PATRONES_SENSIBLES:
        texto = patron.sub(reemplazo, texto)
    return texto


def costo_usd(tokens_entrada: int, tokens_salida: int, precio_entrada: float, precio_salida: float) -> float:
    return round(tokens_entrada / 1e6 * precio_entrada + tokens_salida / 1e6 * precio_salida, 6)
