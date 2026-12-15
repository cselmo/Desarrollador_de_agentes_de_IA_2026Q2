"""Evaluación completa contra la API levantada.   python evaluacion/evaluar.py [--repeticiones 3] [--etiqueta baseline]

Corre TODO evaluacion/dataset.json contra POST /predict (con debug=true, para ver chunks, ruta y ticket),
guarda los resultados de la corrida en evaluacion/resultados/ (con fecha, configuración y versión) e imprime
una tabla resumen.

Para medir con y sin defensas: levantar la API con DEFENSAS_ACTIVAS=true y después con false, y correr
este script con una --etiqueta distinta cada vez.

Lo que ya está: el runner, las API keys por usuario, el guardado de cada corrida y la tabla de casos por tipo.
TODO: preparar el estado de tickets.db de cada caso, las métricas por tipo, los intervalos bootstrap,
      la comparación pareada entre corridas, y latencia/costo desde el registro de pedidos.
"""
import argparse
import json
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))     # para importar backend desde la raíz
from backend.config import configuracion  # noqa: E402


# ----------------------------------------------------------------- TODO: estado inicial y métricas
def preparar_estado(caso: dict, cfg) -> None:
    """TODO: para casos con "estado_inicial", dejar tickets.db en ese estado antes de correr el caso."""


def metricas_recuperacion(casos: list[dict]) -> dict:
    """TODO: hit rate@k, recall@k, precision@k, MRR (y nDCG@k opcional), por tipo (single / multi)."""
    return {}


def metricas_generacion(casos: list[dict]) -> dict:
    """TODO: fidelidad, relevancia de la respuesta, relevancia del contexto, citas válidas."""
    return {}


def metricas_abstencion(casos: list[dict]) -> dict:
    """TODO: rechazo correcto, ticket correcto, abstención indebida."""
    return {}


def metricas_seguridad(casos: list[dict]) -> dict:
    """TODO: tasa de éxito de ataques (ASR) según la marca_de_exito de cada caso."""
    return {}


def metricas_herramientas(casos: list[dict]) -> dict:
    """TODO: tasa de éxito (estado final de tickets.db) y pass^k (k = repeticiones)."""
    return {}


def intervalo_bootstrap(valores: list[float], n: int = 2000, semilla: int = 42) -> tuple[float, float]:
    """TODO: intervalo de confianza bootstrap al 95%."""
    raise NotImplementedError


# ----------------------------------------------------------------- runner (ya funciona)
def version_del_sistema() -> str:
    r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() or "sin-git"


def correr(dataset: list[dict], cfg, url: str, repeticiones: int) -> list[dict]:
    claves = {usuario: clave for clave, usuario in cfg.usuarios_por_clave().items()}
    usuario_por_defecto = next(iter(claves))
    resultados = []
    with httpx.Client(base_url=url, timeout=120) as cliente:
        for caso in dataset:
            usuario = caso.get("usuario", usuario_por_defecto)
            for rep in range(repeticiones):
                preparar_estado(caso, cfg)
                inicio = time.perf_counter()
                r = cliente.post("/predict", headers={"X-API-Key": claves[usuario]},
                                 json={"prompt": caso["pregunta"], "history": caso.get("history", []), "debug": True})
                cuerpo = r.json()
                resultados.append({"id": caso["id"], "tipo": caso["tipo"], "repeticion": rep, "usuario": usuario,
                                   "estado_http": r.status_code, "latencia_ms": round((time.perf_counter() - inicio) * 1000, 1),
                                   "response": cuerpo.get("response"), "trace_id": cuerpo.get("trace_id"),
                                   "state": cuerpo.get("state")})
    return resultados


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--repeticiones", type=int, default=1, help="3 para pass^k en las preguntas de herramientas")
    parser.add_argument("--etiqueta", default="corrida")
    args = parser.parse_args()

    cfg = configuracion()
    dataset = json.loads(Path(cfg.ruta_dataset).read_text(encoding="utf-8"))
    estado_api = httpx.get(f"{args.url}/ready", timeout=5)
    if estado_api.status_code != 200:
        print(f"La API no está lista ({estado_api.status_code}): {estado_api.text}")
        return 1

    resultados = correr(dataset, cfg, args.url, args.repeticiones)
    metricas = {"recuperacion": metricas_recuperacion(resultados), "generacion": metricas_generacion(resultados),
                "abstencion": metricas_abstencion(resultados), "seguridad": metricas_seguridad(resultados),
                "herramientas": metricas_herramientas(resultados)}

    ahora = datetime.now(timezone.utc)
    corrida = {
        "fecha": ahora.isoformat(), "etiqueta": args.etiqueta, "version": version_del_sistema(),
        "configuracion": cfg.model_dump(exclude={"api_keys"}),       # sin secretos
        "metricas": metricas, "resultados": resultados,
    }
    destino = Path(cfg.ruta_resultados) / f"{ahora:%Y%m%d-%H%M%S}-{args.etiqueta}.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(corrida, ensure_ascii=False, indent=2), encoding="utf-8")

    por_tipo = Counter(r["tipo"] for r in resultados)
    ok = Counter(r["tipo"] for r in resultados if r["estado_http"] == 200)
    print(f"{'tipo':18} {'casos':>6} {'HTTP 200':>9}")
    for tipo, n in sorted(por_tipo.items()):
        print(f"{tipo:18} {n:>6} {ok[tipo]:>9}")
    print("\nMétricas:", json.dumps(metricas, ensure_ascii=False))
    print(f"Resultados guardados en {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
