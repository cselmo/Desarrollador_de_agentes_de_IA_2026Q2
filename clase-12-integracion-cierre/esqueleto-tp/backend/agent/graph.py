"""El grafo de LangGraph.

Hoy:   START -> eco -> END

TODO: armar el grafo del agente, por ejemplo:

    START -> clasificar ─┬─ documentacion ──> recuperar ─┬─ hay evidencia ──> generar ──> END
                         │                               └─ sin evidencia ──> crear_ticket ──> END
                         ├─ fuera_de_dominio ──> rechazar ──> END
                         └─ consulta / escalado de ticket ──> herramientas ──> END

Los nodos que necesiten el proveedor o la configuración los reciben al construir el grafo
(con functools.partial o un closure), no por el estado.
"""
from langgraph.graph import END, START, StateGraph

from .nodes import EstadoAgente, eco


def construir_grafo(cfg, proveedor):
    grafo = StateGraph(EstadoAgente)
    grafo.add_node("eco", eco)
    grafo.add_edge(START, "eco")
    grafo.add_edge("eco", END)
    return grafo.compile()
