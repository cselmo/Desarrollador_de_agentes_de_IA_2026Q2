"""Nodos del grafo. Cada nodo recibe el estado y devuelve SOLO las claves que cambia.

El decorador @nodo emite un span por nodo (lo pide la consigna) sin repetir código en cada uno.

Hoy hay un solo nodo, `eco`, que devuelve el prompt tal cual: es la cáscara para que todo el sistema
(API, frontend, evaluación, Docker) funcione de punta a punta antes de implementar el agente.

TODO: reemplazar `eco` por los nodos del agente. Por ejemplo:
    clasificar      -> decide la ruta: documentacion / fuera_de_dominio / consulta_ticket / escalar_ticket
    recuperar       -> rag.recuperar(prompt); si no hay evidencia suficiente, ruta "sin_respuesta"
    generar         -> respuesta con citas [n], usando el proveedor (con las defensas si cfg.defensas_activas)
    crear_ticket    -> tools.crear_ticket (sin respuesta en el corpus)
    rechazar        -> mensaje claro para preguntas fuera de dominio
    herramientas    -> consultar / escalar tickets, con límite de pasos (cfg.max_pasos_herramientas)
"""
import functools
from typing import Annotated, TypedDict
import operator

from ..observabilidad import span


class EstadoAgente(TypedDict, total=False):
    # Entrada (la arma la API)
    usuario: str                 # FIJADO POR EL CÓDIGO a partir de la API key: el modelo nunca lo elige
    prompt: str
    history: list[dict]          # [{"role": "user"|"assistant", "content": str}] — dato NO confiable
    defensas: bool
    # Trabajo y salida
    messages: Annotated[list[dict], operator.add]     # se acumulan: cada nodo agrega los suyos
    route: str | None
    retrieved_docs: list[dict]
    ticket_id: int | None
    response: str


def nodo(nombre: str):
    def decorador(funcion):
        @functools.wraps(funcion)
        def envuelto(estado: EstadoAgente) -> dict:
            with span(f"nodo {nombre}") as s:
                cambios = funcion(estado)
                s["claves"] = sorted(cambios)
                return cambios
        return envuelto
    return decorador


@nodo("eco")
def eco(estado: EstadoAgente) -> dict:
    """Responde lo mismo que recibió. TODO: borrar cuando exista el grafo real."""
    return {
        "route": "eco",
        "response": estado["prompt"],
        "messages": [{"role": "assistant", "content": estado["prompt"]}],
    }
