"""Limpieza y chunking con ids determinísticos (lo usa ingest.py).

Requisitos del TP:
- El mismo documento con la misma configuración produce SIEMPRE los mismos chunk_ids.
- Cada chunk lleva metadata para citarlo (documento, sección).
"""
from . import Chunk


def limpiar(texto: str) -> str:
    """Saca lo que no es contenido (por ejemplo, el encabezado YAML y los comentarios de los index.md de MDN).

    TODO: implementar.
    """
    raise NotImplementedError("TODO: limpiar el documento")


def chunkear(documento: str, texto: str, tamano: int, solapamiento: int) -> list[Chunk]:
    """Separa un documento limpio en chunks con id determinístico (por ejemplo, f"{documento}-{i:03d}").

    TODO: implementar.
    """
    raise NotImplementedError("TODO: separar el documento en chunks")
