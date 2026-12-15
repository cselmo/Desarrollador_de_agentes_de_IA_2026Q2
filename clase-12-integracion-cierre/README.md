# Clase 12 — Integración y cierre del Trabajo Práctico Final

## Contenido de esta carpeta

- [`esqueleto-tp/`](esqueleto-tp/): **la base para arrancar el TP**, con la estructura de directorios de la [consigna](../proyecto-integrador/README.md). Ya levanta completa: la API con el contrato de `POST /predict`, el frontend de Streamlit, `start.sh`, `evaluar.py` y el `Dockerfile`. El agente es un grafo de LangGraph de **un solo nodo que devuelve lo mismo que recibe** (eco): es la cáscara que hay que reemplazar por el sistema real.

## Qué trae resuelto y qué falta

El esqueleto resuelve la **infraestructura** que se vio en la Clase 11: configuración validada por entorno, autenticación por `X-API-Key`, saneo de salida, logs JSON con `trace_id` y spans, costo por pedido, registro de pedidos, `/health` y `/ready`, y la imagen de Docker.

Lo que se evalúa en el TP queda como `TODO`: el RAG (`recuperar`), la ingesta (chunking, índice, preguntas generadas), el grafo del agente, las herramientas de tickets, el dataset y las métricas de `evaluar.py`. La tabla completa está en [`esqueleto-tp/README.md`](esqueleto-tp/README.md).

## Cómo empezar

```bash
cp -r clase-12-integracion-cierre/esqueleto-tp ~/mi-tp && cd ~/mi-tp
git init
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # completar solo las claves
./start.sh                    # API en :8000, frontend en :8501: escribir algo y debería volver lo mismo
```

Después, buscar los pendientes con `grep -rn TODO --include=*.py .` y empezar por el RAG: `ingest.py` → `backend/rag/` → el nodo de recuperación del grafo → `evaluar.py` para tener un baseline cuanto antes.
