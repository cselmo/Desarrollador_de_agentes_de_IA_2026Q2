"""Configuración del servicio: SOLO desde variables de entorno (Twelve-Factor App, III. Config).

Si falta una variable obligatoria o tiene un valor inválido, el servicio NO arranca
(falla rápido al iniciar, en vez de fallar en el primer pedido de un usuario).
"""
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings


class Configuracion(BaseSettings):
    # --- Proveedor del modelo (las credenciales de AWS las lee boto3 del entorno, no pasan por acá) ---
    aws_region: str = "us-east-1"
    bedrock_model_id_claude: str = "global.anthropic.claude-sonnet-4-6"
    bedrock_model_id_embed: str = "cohere.embed-v4:0"

    # --- Seguridad ---
    # Formato: "clave1:usuario1,clave2:usuario2". SecretStr: si se imprime, sale como '**********'.
    servicio_api_keys: SecretStr
    servicio_max_caracteres: int = Field(1000, gt=0)          # tamaño máximo de una pregunta
    servicio_pedidos_por_minuto: int = Field(10, gt=0)        # límite de tasa por usuario
    servicio_dominios_permitidos: str = "developer.mozilla.org"  # para enlaces/imágenes en la salida

    # --- RAG ---
    servicio_umbral_similitud: float = Field(0.25, ge=-1, le=1)

    # --- Observabilidad y costos ---
    servicio_registrar_contenido: bool = False   # opt-in: el texto de preguntas/respuestas NO se loguea por defecto
    servicio_precio_entrada_usd_millon: float = 3.0     # valores de ejemplo: verificar el precio vigente
    servicio_precio_salida_usd_millon: float = 15.0

    # --- Persistencia ---
    servicio_ruta_db: str = "datos/servicio.db"

    def usuarios_por_clave(self) -> dict[str, str]:
        pares = [p.split(":", 1) for p in self.servicio_api_keys.get_secret_value().split(",") if ":" in p]
        return {clave.strip(): usuario.strip() for clave, usuario in pares}

    def dominios_permitidos(self) -> set[str]:
        return {d.strip().lower() for d in self.servicio_dominios_permitidos.split(",") if d.strip()}
