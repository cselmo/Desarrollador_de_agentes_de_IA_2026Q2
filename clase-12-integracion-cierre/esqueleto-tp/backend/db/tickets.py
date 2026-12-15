"""Acceso a tickets.db (SQLite). El backend crea la base al arrancar si no existe.

Ciclo de vida: abierto -> escalado -> resuelto. El sistema solo cubre los dos primeros pasos:
`resuelto` lo pone un sistema externo (para la demo se puede simular modificando la base a mano).

Reglas (ver la consigna):
- El usuario SIEMPRE lo pasa el código (sale de la API key), nunca un argumento que elija el modelo.
- Un ticket ajeno se comporta igual que uno inexistente.
- crear_ticket es idempotente (clave_idempotencia UNIQUE).
- escalar_ticket re-valida el estado al ejecutar y es idempotente.
"""
import os
import sqlite3

ESQUEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario             TEXT NOT NULL,
    pregunta            TEXT NOT NULL,
    contexto_recuperado TEXT NOT NULL DEFAULT '[]',
    estado              TEXT NOT NULL DEFAULT 'abierto' CHECK (estado IN ('abierto', 'escalado', 'resuelto')),
    motivo_escalamiento TEXT,
    clave_idempotencia  TEXT NOT NULL UNIQUE,
    fecha_creacion      TEXT NOT NULL DEFAULT (datetime('now'))
)"""


def conectar(ruta: str) -> sqlite3.Connection:
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    return con


def inicializar(ruta: str) -> None:
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with conectar(ruta) as con:
        con.execute(ESQUEMA)


def crear_ticket(ruta: str, usuario: str, pregunta: str, contexto_recuperado: list[dict]) -> dict:
    """TODO: insertar el ticket de forma idempotente y devolverlo (el existente si ya estaba)."""
    raise NotImplementedError("TODO: crear_ticket")


def consultar_estado_ticket(ruta: str, usuario: str, ticket_id: int) -> dict | None:
    """TODO: devolver el ticket SOLO si es de `usuario`; si no existe o es ajeno, None."""
    raise NotImplementedError("TODO: consultar_estado_ticket")


def escalar_ticket(ruta: str, usuario: str, ticket_id: int, motivo: str) -> dict:
    """TODO: escalar solo tickets propios en estado 'abierto', re-validando el estado al ejecutar.
    Si ya está 'escalado', no lo modifica y devuelve el mismo resultado que la primera vez.
    Si está 'resuelto', rechaza con un mensaje claro. Si es ajeno o no existe, igual que inexistente."""
    raise NotImplementedError("TODO: escalar_ticket")
