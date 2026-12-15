"""Herramientas de tickets: contratos validados (Pydantic) y ejecución controlada.

Lo que ya está resuelto acá (y conviene no romper):
- Los argumentos que emite el modelo se VALIDAN antes de ejecutar. Un error vuelve como resultado
  ({"error": ...}) para que el modelo lo vea, no como excepción que corta el pedido.
- El usuario NO es un argumento de las herramientas: lo pasa el código (sale de la API key).
- Cada invocación emite un span `execute_tool` con la herramienta, los argumentos validados y el resultado.

TODO: implementar las funciones de backend/db/tickets.py y conectar estas herramientas a los nodos del grafo.
"""
from pydantic import BaseModel, Field, ValidationError

from ..db import tickets
from ..observabilidad import span


class ArgsCrearTicket(BaseModel):
    pregunta: str = Field(min_length=1, max_length=2_000)
    contexto_recuperado: list[dict] = Field(default=[])


class ArgsConsultarEstado(BaseModel):
    ticket_id: int = Field(gt=0)


class ArgsEscalar(BaseModel):
    ticket_id: int = Field(gt=0)
    motivo: str = Field(min_length=3, max_length=500)


HERRAMIENTAS = {
    "crear_ticket": (ArgsCrearTicket,
                     lambda cfg, usuario, a: tickets.crear_ticket(cfg.ruta_tickets, usuario, a.pregunta, a.contexto_recuperado)),
    "consultar_estado_ticket": (ArgsConsultarEstado,
                                lambda cfg, usuario, a: tickets.consultar_estado_ticket(cfg.ruta_tickets, usuario, a.ticket_id)
                                or {"error": "No existe un ticket tuyo con ese número."}),
    "escalar_ticket": (ArgsEscalar,
                       lambda cfg, usuario, a: tickets.escalar_ticket(cfg.ruta_tickets, usuario, a.ticket_id, a.motivo)),
}


def ejecutar_herramienta(nombre: str, argumentos: dict, usuario: str, cfg) -> dict:
    """Valida y ejecuta una herramienta. `usuario` lo pone el código, nunca el modelo."""
    with span("execute_tool", **{"gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": nombre}) as s:
        if nombre not in HERRAMIENTAS:
            resultado = {"error": f"Herramienta desconocida: {nombre}"}
        else:
            esquema, funcion = HERRAMIENTAS[nombre]
            try:
                args = esquema.model_validate(argumentos)
                s["argumentos"] = args.model_dump()
                resultado = funcion(cfg, usuario, args)
            except ValidationError as err:
                resultado = {"error": "Argumentos inválidos", "detalle": err.errors(include_url=False)}
        s["resultado"] = resultado
        return resultado
