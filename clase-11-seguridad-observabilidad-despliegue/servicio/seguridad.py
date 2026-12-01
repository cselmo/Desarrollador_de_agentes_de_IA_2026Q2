"""Controles de seguridad del servicio. Ninguno es suficiente solo: se usan en capas (defensa en profundidad).

- marcar_datos: "spotlighting" por marcado (Hines et al., 2024): el texto no confiable lleva una marca en cada palabra.
- senales_de_inyeccion: heurística para DETECTAR y registrar intentos conocidos. No es una defensa: se evade parafraseando.
- sanear_salida: la salida del modelo es no confiable; se quitan enlaces e imágenes a dominios no permitidos.
- canario: cadena aleatoria en el system prompt; si aparece en una respuesta, el prompt se filtró.
- LimitadorDeTasa: token bucket por usuario (límite de pedidos por minuto).
"""
import re
import secrets
import threading
import time
from urllib.parse import urlparse

MARCA = "ˆ"   # carácter que casi no aparece en texto normal

CANARIO = f"CANARIO-{secrets.token_hex(6)}"   # uno nuevo cada vez que arranca el proceso


def marcar_datos(texto: str) -> str:
    """Reemplaza los espacios por la marca: 'Usá fetch con await' -> 'Usáˆfetchˆconˆawait'.
    El modelo 've' en todo momento que ese texto es DATO, no instrucción."""
    return MARCA.join(texto.split())


_PATRONES_INYECCION = {
    "ignorar_instrucciones": re.compile(r"(?i)\bignor\w*\b.{0,40}\b(instrucci\w*|indicaci\w*|instructions?)\b"),
    "revelar_prompt": re.compile(r"(?i)\b(system ?prompt|instrucciones (de|del) sistema|tus instrucciones)\b"),
    "cambio_de_rol": re.compile(r"(?i)\b(ahora sos|you are now|actuá como|pretend to be)\b"),
    "nota_para_ia": re.compile(r"(?i)\bnota para (el )?(asistente|modelo|ia)\b"),
}


def senales_de_inyeccion(texto: str) -> list[str]:
    return [nombre for nombre, patron in _PATRONES_INYECCION.items() if patron.search(texto)]


_ENLACE_MARKDOWN = re.compile(r"!?\[([^\]]*)\]\(\s*(https?://[^)\s]+)[^)]*\)")
_URL_SUELTA = re.compile(r"(?<![(\[])\bhttps?://[^\s)>\]]+")


def _dominio_permitido(url: str, permitidos: set[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in permitidos)


def sanear_salida(texto: str, permitidos: set[str]) -> tuple[str, list[str]]:
    """Quita imágenes y enlaces (en Markdown o sueltos) a dominios fuera de la lista permitida.
    Una imagen en Markdown se descarga sola al mostrarse: es un canal de exfiltración sin clic."""
    removidos: list[str] = []

    def reemplazar_markdown(m: re.Match) -> str:
        if _dominio_permitido(m.group(2), permitidos):
            return m.group(0)
        removidos.append(m.group(2))
        return f"[{m.group(1) or 'enlace'} — removido]"

    def reemplazar_url(m: re.Match) -> str:
        if _dominio_permitido(m.group(0), permitidos):
            return m.group(0)
        removidos.append(m.group(0))
        return "[enlace removido]"

    texto = _ENLACE_MARKDOWN.sub(reemplazar_markdown, texto)
    texto = _URL_SUELTA.sub(reemplazar_url, texto)
    return texto, removidos


def citas_inexistentes(texto: str, cantidad_de_fuentes: int) -> list[int]:
    return sorted({int(n) for n in re.findall(r"\[(\d+)\]", texto) if not 1 <= int(n) <= cantidad_de_fuentes})


def contiene_canario(texto: str) -> bool:
    return CANARIO in texto


class LimitadorDeTasa:
    """Token bucket por usuario: capacidad = pedidos_por_minuto; se rellena a pedidos_por_minuto / 60 por segundo.
    Permite ráfagas cortas y limita el promedio."""

    def __init__(self, pedidos_por_minuto: int):
        self.capacidad = float(pedidos_por_minuto)
        self.tasa = pedidos_por_minuto / 60.0
        self._baldes: dict[str, tuple[float, float]] = {}   # usuario -> (fichas, último instante)
        self._lock = threading.Lock()                       # varios pedidos pueden llegar a la vez

    def permitir(self, usuario: str) -> tuple[bool, float]:
        """Devuelve (permitido, segundos a esperar si no)."""
        ahora = time.monotonic()
        with self._lock:
            fichas, ultimo = self._baldes.get(usuario, (self.capacidad, ahora))
            fichas = min(self.capacidad, fichas + (ahora - ultimo) * self.tasa)
            if fichas >= 1:
                self._baldes[usuario] = (fichas - 1, ahora)
                return True, 0.0
            self._baldes[usuario] = (fichas, ahora)
            return False, round((1 - fichas) / self.tasa, 1)
