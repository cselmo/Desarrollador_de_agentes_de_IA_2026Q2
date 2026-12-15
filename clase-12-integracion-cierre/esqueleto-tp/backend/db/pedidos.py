"""Registro persistido de pedidos (SQLite): una fila por pedido con latencia, tokens, costo y ruta del grafo.
Alimenta el análisis de costos y latencia del informe. Guarda metadatos, no el texto.
"""
import os
import sqlite3
from datetime import datetime, timezone

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pedidos (
    trace_id       TEXT PRIMARY KEY,
    ts             TEXT NOT NULL,
    usuario        TEXT,
    ruta           TEXT,
    latencia_ms    REAL,
    tokens_entrada INTEGER DEFAULT 0,
    tokens_salida  INTEGER DEFAULT 0,
    costo_usd      REAL DEFAULT 0,
    etapas_ms      TEXT
)"""


def inicializar(ruta_db: str) -> None:
    os.makedirs(os.path.dirname(ruta_db) or ".", exist_ok=True)
    with sqlite3.connect(ruta_db) as con:
        con.execute(ESQUEMA)


def guardar(ruta_db: str, **fila) -> None:
    fila.setdefault("ts", datetime.now(timezone.utc).isoformat())
    columnas = ", ".join(fila)
    marcas = ", ".join("?" for _ in fila)
    with sqlite3.connect(ruta_db) as con:
        con.execute(f"INSERT OR REPLACE INTO pedidos ({columnas}) VALUES ({marcas})", tuple(fila.values()))
