"""Interfaz agnóstica de proveedor: el grafo, la ingesta y la evaluación usan `LLMProvider`, nunca boto3 directo.
Cambiar de proveedor es cambiar PROVEEDOR en el .env (y agregar acá su implementación), no tocar el grafo.

Cada llamada al modelo emite un span con atributos gen_ai.* y acumula los tokens del pedido (para el costo).
"""
import json
from dataclasses import dataclass
from typing import Protocol

from ..observabilidad import acumular_uso, span


@dataclass
class Mensaje:
    rol: str        # "user" | "assistant"
    texto: str


@dataclass
class RespuestaLLM:
    texto: str
    tokens_entrada: int
    tokens_salida: int
    motivo_fin: str


class LLMProvider(Protocol):
    def chat(self, system: str, mensajes: list[Mensaje], modelo: str | None = None) -> RespuestaLLM: ...

    def embeber(self, textos: list[str], tipo: str) -> list[list[float]]:
        """tipo: "documento" (al indexar) o "consulta" (al recuperar)."""
        ...


class ProveedorBedrock:
    def __init__(self, cfg):
        import boto3
        from botocore.config import Config
        self.cfg = cfg
        self.cliente = boto3.client(
            "bedrock-runtime", region_name=cfg.aws_region,
            config=Config(connect_timeout=5, read_timeout=60, retries={"total_max_attempts": 3, "mode": "standard"}),
        )

    def chat(self, system: str, mensajes: list[Mensaje], modelo: str | None = None) -> RespuestaLLM:
        modelo = modelo or self.cfg.modelo_generacion
        with span(f"chat {modelo}", **{"gen_ai.operation.name": "chat", "gen_ai.provider.name": "aws.bedrock",
                                       "gen_ai.request.model": modelo}) as s:
            resp = self.cliente.converse(
                modelId=modelo,
                system=[{"text": system}],
                messages=[{"role": m.rol, "content": [{"text": m.texto}]} for m in mensajes],
                inferenceConfig={"temperature": self.cfg.temperatura, "maxTokens": self.cfg.max_tokens_salida},
            )
            uso = resp["usage"]
            s["gen_ai.usage.input_tokens"] = uso["inputTokens"]
            s["gen_ai.usage.output_tokens"] = uso["outputTokens"]
            s["gen_ai.response.finish_reasons"] = [resp["stopReason"]]
        acumular_uso(uso["inputTokens"], uso["outputTokens"])
        texto = "".join(b.get("text", "") for b in resp["output"]["message"]["content"])
        return RespuestaLLM(texto, uso["inputTokens"], uso["outputTokens"], resp["stopReason"])

    def embeber(self, textos: list[str], tipo: str) -> list[list[float]]:
        input_type = {"documento": "search_document", "consulta": "search_query"}[tipo]
        vectores: list[list[float]] = []
        with span("embeddings", **{"gen_ai.operation.name": "embeddings", "gen_ai.provider.name": "aws.bedrock",
                                   "gen_ai.request.model": self.cfg.modelo_embeddings, "textos": len(textos)}):
            for i in range(0, len(textos), 96):          # Cohere en Bedrock: hasta 96 textos por llamada
                body = json.dumps({"texts": textos[i:i + 96], "input_type": input_type,
                                   "embedding_types": ["float"], "output_dimension": self.cfg.dimension_embeddings})
                resp = self.cliente.invoke_model(modelId=self.cfg.modelo_embeddings, body=body,
                                                 accept="*/*", contentType="application/json")
                vectores += json.loads(resp["body"].read())["embeddings"]["float"]
        return vectores


def crear_proveedor(cfg) -> LLMProvider:
    if cfg.proveedor == "bedrock":
        return ProveedorBedrock(cfg)
    # TODO (opcional): otros proveedores, con la misma interfaz
    raise ValueError(f"Proveedor no soportado: {cfg.proveedor!r}")
