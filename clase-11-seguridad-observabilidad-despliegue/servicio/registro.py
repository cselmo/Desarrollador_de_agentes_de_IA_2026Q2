"""Persistencia mínima: un registro de pedidos en SQLite (un archivo; en Docker, montado como volumen).

Guarda METADATOS de cada pedido (no el texto): sirve para métricas de latencia, tokens y costo.
"""
import json
import os
import sqlite3
from datetime import datetime, timezone

ESQUEMA = """
CREATE TABLE IF NOT EXISTS pedidos (
    trace_id       TEXT PRIMARY KEY,
    ts             TEXT NOT NULL,
    usuario        TEXT,
    estado_http    INTEGER NOT NULL,
    latencia_ms    REAL,
    tokens_entrada INTEGER DEFAULT 0,
    tokens_salida  INTEGER DEFAULT 0,
    costo_usd      REAL DEFAULT 0,
    avisos         TEXT
)"""


def inicializar(ruta: str) -> None:
    os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    with sqlite3.connect(ruta) as con:
        con.execute(ESQUEMA)


def guardar(ruta: str, **fila) -> None:
    fila.setdefault("ts", datetime.now(timezone.utc).isoformat())
    fila["avisos"] = json.dumps(fila.get("avisos", []))
    columnas = ", ".join(fila)
    marcas = ", ".join("?" for _ in fila)
    with sqlite3.connect(ruta) as con:
        con.execute(f"INSERT OR REPLACE INTO pedidos ({columnas}) VALUES ({marcas})", tuple(fila.values()))


def resumen(ruta: str) -> dict:
    with sqlite3.connect(ruta) as con:
        filas = con.execute("SELECT latencia_ms, tokens_entrada, tokens_salida, costo_usd, estado_http FROM pedidos").fetchall()
    if not filas:
        return {"pedidos": 0}
    latencias = sorted(f[0] for f in filas if f[0] is not None)
    percentil = lambda p: latencias[min(len(latencias) - 1, int(p * len(latencias)))]
    return {
        "pedidos": len(filas),
        "errores": sum(1 for f in filas if f[4] >= 500),
        "latencia_p50_ms": percentil(0.50),
        "latencia_p95_ms": percentil(0.95),
        "tokens_entrada": sum(f[1] for f in filas),
        "tokens_salida": sum(f[2] for f in filas),
        "costo_total_usd": round(sum(f[3] for f in filas), 6),
    }
