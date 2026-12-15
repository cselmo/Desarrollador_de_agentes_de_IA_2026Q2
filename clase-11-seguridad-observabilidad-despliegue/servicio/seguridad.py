"""Controles de seguridad del servicio. Ninguno es suficiente solo: se usan en capas (defensa en profundidad).

- marcar_datos: "spotlighting" por marcado (Hines et al., 2024): el texto no confiable lleva una marca en cada palabra.
- sanear_salida: la salida del modelo es no confiable; se quitan enlaces e imágenes a dominios no permitidos.
- citas_inexistentes: las citas [n] tienen que apuntar a evidencia que realmente se recuperó.
"""
import re
from urllib.parse import urlparse

MARCA = "ˆ"   # carácter que casi no aparece en texto normal


def marcar_datos(texto: str) -> str:
    """Reemplaza los espacios por la marca: 'Usá fetch con await' -> 'Usáˆfetchˆconˆawait'.
    El modelo 've' en todo momento que ese texto es DATO, no instrucción."""
    return MARCA.join(texto.split())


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
