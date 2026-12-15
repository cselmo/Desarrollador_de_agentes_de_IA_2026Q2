"""Ingesta de datos.   python ingest.py <ruta>      (un documento, o una carpeta: procesa cada documento)

Por cada documento:
  1. lo limpia y lo separa en chunks con id determinístico        -> backend/rag/chunking.py
  2. calcula los embeddings (en lotes) y los indexa (upsert)       -> TODO: guardar_en_indice
  3. genera preguntas single-chunk y multi-chunk con un LLM        -> backend/rag/preguntas.py
  4. guarda las preguntas en evaluacion/dataset.json, reemplazando solo las de ESE documento

Todo lo que genera (chunks, índice, dataset) se versiona en el repositorio.
Al terminar imprime un resumen: documentos, chunks, dimensión, llamadas de embeddings y preguntas por tipo.
"""
import argparse
import json
import sys
from pathlib import Path

from backend.config import configuracion
from backend.llm.provider import crear_proveedor
from backend.rag import Chunk
from backend.rag.chunking import chunkear, limpiar
from backend.rag.preguntas import generar_multi_chunk, generar_single_chunk


def documentos_en(ruta: Path) -> list[Path]:
    if ruta.is_file():
        return [ruta]
    return sorted(p for p in ruta.rglob("*.md") if p.is_file())


def guardar_en_indice(chunks: list[Chunk], vectores: list[list[float]], cfg) -> None:
    """TODO: upsert de los chunks y sus vectores en el índice (cfg.ruta_vectorstore) y de los chunks en
    cfg.ruta_chunks. El índice tiene que quedar atado al modelo de embeddings y su dimensión."""
    raise NotImplementedError("TODO: guardar_en_indice")


def actualizar_dataset(ruta_dataset: str, documento: str, nuevas: list[dict]) -> None:
    """Reemplaza las preguntas generadas de `documento` y conserva todas las demás (incluidas las fijas)."""
    ruta = Path(ruta_dataset)
    actuales = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else []
    conservadas = [p for p in actuales if p.get("documento") != documento]
    ruta.write_text(json.dumps(conservadas + [{**p, "documento": documento} for p in nuevas],
                               ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingesta: chunks, embeddings, índice y preguntas generadas")
    parser.add_argument("ruta", type=Path, help="documento o carpeta con documentos")
    args = parser.parse_args()

    cfg = configuracion()
    proveedor = crear_proveedor(cfg)
    resumen = {"documentos": 0, "chunks": 0, "dimension": cfg.dimension_embeddings,
               "llamadas_embeddings": 0, "single_chunk": 0, "multi_chunk": 0}

    docs = documentos_en(args.ruta)
    if not docs:
        print(f"No hay documentos en {args.ruta}")
        return 1
    try:
        for doc in docs:
            nombre = doc.parent.name if doc.name == "index.md" else doc.stem     # los de MDN se llaman todos index.md
            chunks = chunkear(nombre, limpiar(doc.read_text(encoding="utf-8")), cfg.chunk_tamano, cfg.chunk_solapamiento)
            vectores = proveedor.embeber([c.texto for c in chunks], "documento")
            resumen["llamadas_embeddings"] += -(-len(chunks) // 96)
            guardar_en_indice(chunks, vectores, cfg)

            single = generar_single_chunk(chunks, proveedor, cfg)
            multi = generar_multi_chunk(chunks, proveedor, cfg)
            actualizar_dataset(cfg.ruta_dataset, nombre, single + multi)

            resumen["documentos"] += 1
            resumen["chunks"] += len(chunks)
            resumen["single_chunk"] += len(single)
            resumen["multi_chunk"] += len(multi)
            print(f"  {nombre}: {len(chunks)} chunks, {len(single)} single, {len(multi)} multi")
    except NotImplementedError as err:
        print(f"Falta implementar: {err}", file=sys.stderr)
        return 1

    print("\nResumen:", json.dumps(resumen, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
