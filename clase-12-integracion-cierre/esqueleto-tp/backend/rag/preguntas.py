"""Generación de preguntas single-chunk y multi-chunk con un LLM (lo usa ingest.py).

Requisitos del TP:
- Cada pregunta referencia los chunk_ids que la responden.
- Single-chunk: se responde con un solo chunk. Multi-chunk: solo combinando varios.
- No copiar literalmente el texto del chunk (infla las métricas de recuperación).
- Idempotente: re-ingestar un documento reemplaza SUS preguntas generadas y no toca las demás.
"""
from ..llm.provider import LLMProvider
from . import Chunk


def generar_single_chunk(chunks: list[Chunk], proveedor: LLMProvider, cfg) -> list[dict]:
    """Devuelve preguntas con el formato del dataset: {"id", "tipo": "single_chunk", "particion", "pregunta", "chunk_ids"}.

    TODO: implementar (usar cfg.modelo_preguntas y cfg.semilla).
    """
    raise NotImplementedError("TODO: generar preguntas single-chunk")


def generar_multi_chunk(chunks: list[Chunk], proveedor: LLMProvider, cfg) -> list[dict]:
    """Devuelve preguntas con el formato del dataset: {"id", "tipo": "multi_chunk", "particion", "pregunta", "chunk_ids"}.

    TODO: implementar.
    """
    raise NotImplementedError("TODO: generar preguntas multi-chunk")
