"""Configuración: SOLO desde variables de entorno (.env), validada al arrancar (fail fast).

Cada campo se lee de la variable con el mismo nombre en mayúsculas (por ejemplo, `top_k` <- TOP_K).
Los valores por defecto de acá son solo para que el esqueleto arranque: los que valen son los de `.env.example`,
que tiene que fijar TODA la configuración salvo las claves.

TODO: agregar acá los parámetros de cada técnica de mejora que usen (reranker, multi-query, etc.)
      y declararlos también en `.env.example`.
"""
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    # --- Proveedor y modelos ---
    proveedor: str = "bedrock"
    aws_region: str = "us-east-1"
    modelo_generacion: str = "global.anthropic.claude-sonnet-4-6"
    modelo_embeddings: str = "cohere.embed-v4:0"
    dimension_embeddings: int = Field(1024, gt=0)
    modelo_preguntas: str = "global.anthropic.claude-sonnet-4-6"     # el que usa ingest.py
    modelo_juez: str = "global.anthropic.claude-sonnet-4-6"          # el que usa evaluar.py (si hay juez)

    # --- Generación ---
    temperatura: float = Field(0.0, ge=0, le=1)
    max_tokens_salida: int = Field(800, gt=0)

    # --- RAG ---
    chunk_tamano: int = Field(1000, gt=0)
    chunk_solapamiento: int = Field(150, ge=0)
    top_k: int = Field(4, gt=0)
    umbral_evidencia: float = 0.35

    # --- Agente ---
    max_pasos_herramientas: int = Field(4, gt=0)       # límite de pasos del loop de herramientas

    # --- Evaluación ---
    semilla: int = 42

    # --- Seguridad ---
    defensas_activas: bool = True                      # evaluar.py mide con y sin defensas
    dominios_permitidos: str = "developer.mozilla.org"
    # Formato: "clave1:usuario1,clave2:usuario2". SecretStr: si se imprime, sale como '**********'.
    api_keys: SecretStr = SecretStr("")

    # --- Costos (USD por millón de tokens; verificar el precio vigente) ---
    precio_entrada_usd_millon: float = 3.0
    precio_salida_usd_millon: float = 15.0

    # --- Rutas ---
    ruta_corpus: str = "data/raw"
    ruta_chunks: str = "data/chunks"
    ruta_vectorstore: str = "data/vectorstore"
    ruta_tickets: str = "data/estado/tickets.db"     # estado que cambia: en Docker, va en un volumen
    ruta_pedidos: str = "data/estado/pedidos.db"
    ruta_dataset: str = "evaluacion/dataset.json"
    ruta_resultados: str = "evaluacion/resultados"

    @field_validator("api_keys")
    @classmethod
    def al_menos_un_usuario(cls, v: SecretStr) -> SecretStr:
        if not any(":" in par for par in v.get_secret_value().split(",")):
            raise ValueError('API_KEYS está vacía o mal formada. Formato: "clave1:usuario1,clave2:usuario2"')
        return v

    def usuarios_por_clave(self) -> dict[str, str]:
        pares = [p.split(":", 1) for p in self.api_keys.get_secret_value().split(",") if ":" in p]
        return {clave.strip(): usuario.strip() for clave, usuario in pares}

    def lista_dominios_permitidos(self) -> set[str]:
        return {d.strip().lower() for d in self.dominios_permitidos.split(",") if d.strip()}


@lru_cache
def configuracion() -> Configuracion:
    """La configuración se lee una sola vez. `configuracion.cache_clear()` obliga a releerla."""
    load_dotenv()                  # .env de la carpeta desde donde se corre (la raíz del proyecto)
    return Configuracion()
