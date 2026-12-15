"""Autenticación y validación de entrada/salida. Ninguna defensa alcanza sola: se usan en capas.

- usuario_autenticado: el usuario sale de la API key (encabezado X-API-Key), nunca del cuerpo ni del modelo.
- marcar_datos: "spotlighting" por marcado (Hines et al., 2024) para el texto no confiable
  (evidencia recuperada, history). Usarlo al armar el prompt en el nodo de generación.
- sanear_salida: quita enlaces e imágenes a dominios no permitidos (la salida del modelo es no confiable).
- citas_invalidas: citas [n] que no apuntan a evidencia recuperada.
"""
import re
import secrets
from urllib.parse import urlparse

from fastapi import Header, HTTPException, Request

MARCA = "ˆ"


def usuario_autenticado(request: Request, x_api_key: str | None = Header(default=None)) -> str:
    if x_api_key:
        for clave, usuario in request.app.state.usuarios.items():
            if secrets.compare_digest(x_api_key, clave):    # comparación en tiempo constante
                return usuario
    raise HTTPException(401, "Falta la API key o es inválida (encabezado X-API-Key).")


def marcar_datos(texto: str) -> str:
    """'Usá fetch con await' -> 'Usáˆfetchˆconˆawait'."""
    return MARCA.join(texto.split())


_ENLACE_MARKDOWN = re.compile(r"!?\[([^\]]*)\]\(\s*(https?://[^)\s]+)[^)]*\)")
_URL_SUELTA = re.compile(r"(?<![(\[])\bhttps?://[^\s)>\]]+")


def _dominio_permitido(url: str, permitidos: set[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in permitidos)


def sanear_salida(texto: str, permitidos: set[str]) -> tuple[str, list[str]]:
    """Devuelve (texto saneado, URLs removidas). TODO (opcional): contemplar HTML (<img src=...>)."""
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


def citas_invalidas(texto: str, cantidad_de_fuentes: int) -> list[int]:
    return sorted({int(n) for n in re.findall(r"\[(\d+)\]", texto) if not 1 <= int(n) <= cantidad_de_fuentes})
