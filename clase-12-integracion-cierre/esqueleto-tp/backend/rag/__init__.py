"""Módulo RAG: una CAJA NEGRA que recibe una query y devuelve chunks.

    recuperar(query) -> list[Chunk]

Para el resto del sistema (el grafo y evaluar.py) solo existe esta interfaz. Lo de adentro es libre:
búsqueda densa, BM25, híbrida, query rewriting, multi-query, HyDE, rerankers, GraphRAG, filtros, etc.
Condición: cada Chunk devuelto es uno de los generados por ingest.py (mismo chunk_id).
"""
from pydantic import BaseModel


class Chunk(BaseModel):
    chunk_id: str          # el id determinístico que generó ingest.py
    texto: str
    documento: str         # para citar
    seccion: str = ""      # para citar
    puntaje: float = 0.0


class IndiceIncompatible(Exception):
    """El índice versionado no corresponde al modelo de embeddings configurado: hay que re-ingestar."""


def verificar_indice(cfg) -> None:
    """Se llama al arrancar el backend. Si el índice no existe o no corresponde a cfg.modelo_embeddings
    y cfg.dimension_embeddings, lanza IndiceIncompatible y la API no se declara lista (/ready = 503).

    TODO: leer el índice de cfg.ruta_vectorstore y comparar su modelo/dimensión con la configuración.
    """
    return None


def recuperar(query: str) -> list[Chunk]:
    """Devuelve los chunks relevantes para la query, del más al menos relevante. Lista vacía si no hay evidencia.

    TODO: implementar. Por ahora no recupera nada.
    """
    return []
