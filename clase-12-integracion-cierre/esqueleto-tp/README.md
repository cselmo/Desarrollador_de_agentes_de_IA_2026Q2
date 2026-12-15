# TP — Asistente de documentación JavaScript (esqueleto)

Esqueleto del Trabajo Práctico Final Integrador. Ya **levanta completo**: API, frontend, evaluación y Docker. Hoy el agente es un grafo de LangGraph de **un solo nodo que responde lo mismo que recibe** (eco). El trabajo es reemplazar esa cáscara por el sistema real.

> Este README es del esqueleto: reemplazalo por el de tu proyecto (cómo instalar, cómo correr, decisiones principales).

## Arranque rápido

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # completar SOLO las secciones marcadas "COMPLETAR"
./start.sh                    # API en http://localhost:8000 (docs en /docs) y frontend en http://localhost:8501
```

En otra terminal:

```bash
curl -s -X POST localhost:8000/predict -H "X-API-Key: <tu clave>" -H "Content-Type: application/json" \
  -d '{"prompt": "hola", "history": [], "debug": true}'
python evaluacion/evaluar.py --etiqueta baseline    # corre el dataset contra la API y guarda la corrida
python ingest.py data/raw                           # falla con "Falta implementar: ..." hasta completar los TODO
```

Docker (opcional):

```bash
docker build -t tp-backend .
docker volume create tp-estado
docker run --rm -p 8000:8000 --env-file .env -v tp-estado:/app/data/estado tp-backend
```

## Qué ya está hecho y qué falta

| Pieza | Archivo | Estado |
|---|---|---|
| Configuración por entorno, validada al arrancar | `backend/config.py`, `.env.example` | ✅ Hecho. Agregar los parámetros de cada técnica de mejora |
| API: `POST /predict`, `/health`, `/ready`, `X-API-Key`, errores | `backend/main.py`, `backend/api/routes.py` | ✅ Hecho |
| Autenticación, marcado de datos, saneo de salida, validación de citas | `backend/api/seguridad.py` | ✅ Funciones listas. **TODO**: usar `marcar_datos` y `citas_invalidas` en el nodo de generación |
| Logs JSON, `trace_id`, spans por nodo y por llamada al modelo, tokens, costo | `backend/observabilidad.py` | ✅ Hecho |
| Registro persistido de pedidos | `backend/db/pedidos.py` | ✅ Hecho |
| Proveedor agnóstico (`chat`, `embeber`) con Bedrock | `backend/llm/provider.py` | ✅ Hecho |
| Grafo de LangGraph | `backend/agent/graph.py`, `nodes.py` | ⚠️ **Eco de un nodo. TODO: el agente** |
| Herramientas de tickets: contratos y ejecución validada | `backend/agent/tools.py` | ✅ Contratos y validación. **TODO**: conectarlas al grafo |
| Tickets en SQLite | `backend/db/tickets.py` | ✅ Esquema. **TODO**: `crear_ticket`, `consultar_estado_ticket`, `escalar_ticket` |
| RAG como caja negra: `recuperar(query) -> list[Chunk]` | `backend/rag/__init__.py` | ⚠️ **TODO**: devuelve `[]`. También `verificar_indice` |
| Chunking con ids determinísticos | `backend/rag/chunking.py` | ⚠️ **TODO** |
| Preguntas single-chunk y multi-chunk | `backend/rag/preguntas.py` | ⚠️ **TODO** |
| `ingest.py` | `ingest.py` | ✅ Flujo armado. **TODO**: `guardar_en_indice` y las funciones de `rag/` |
| `evaluar.py` | `evaluacion/evaluar.py` | ✅ Runner, guardado de corridas y tabla. **TODO**: estado inicial, métricas, bootstrap, comparación pareada |
| Dataset | `evaluacion/dataset.json` | ⚠️ Un ejemplo por tipo. **TODO**: las preguntas generadas y las fijas |
| Frontend (solo habla con la API) | `frontend/app.py` | ✅ Hecho |
| `start.sh`, `Dockerfile`, `.dockerignore` | raíz | ✅ Hecho |
| Informe | `informe.md` | ⚠️ **TODO**: plantilla con las secciones que pide la consigna |

Buscar los pendientes: `grep -rn TODO --include=*.py .`

## Estructura

```text
├── .env.example             # Toda la configuración salvo las claves
├── ingest.py                # Ingesta: chunks, embeddings, índice y preguntas generadas
├── start.sh                 # Levanta backend + frontend
├── Dockerfile, .dockerignore
├── informe.md
├── backend/
│   ├── main.py              # App FastAPI: arranque, middleware de traza, errores
│   ├── config.py            # Configuración desde variables de entorno
│   ├── observabilidad.py    # Logs JSON, trace_id, spans, tokens y costo
│   ├── api/                 # routes.py (POST /predict, /health, /ready) · seguridad.py
│   ├── agent/               # graph.py · nodes.py · tools.py
│   ├── llm/provider.py      # Interfaz agnóstica de proveedor
│   ├── rag/                 # Caja negra: recuperar(query) -> chunks · chunking.py · preguntas.py
│   └── db/                  # tickets.py · pedidos.py
├── evaluacion/              # dataset.json · evaluar.py · resultados/
├── frontend/app.py          # Streamlit (solo habla con la API)
└── data/
    ├── raw/                 # Corpus MDN descargado
    ├── chunks/              # Generado por ingest.py (se versiona)
    ├── vectorstore/         # Generado por ingest.py (se versiona)
    └── estado/              # tickets.db y pedidos.db (los crea el backend; NO se versionan)
```

## Reglas que el esqueleto ya respeta (y conviene no romper)

- El **usuario** sale de la API key: el grafo lo recibe en el estado (`usuario`) y las herramientas lo reciben del código, nunca del modelo.
- El `history` lo manda el cliente: es **dato no confiable**. El contrato solo admite los roles `user` y `assistant`.
- La respuesta se **sanea** antes de devolverla (con `DEFENSAS_ACTIVAS=true`).
- `/health` nunca llama al modelo. `/ready` responde 503 si el grafo no se pudo construir o `verificar_indice` falla.
- Ninguna credencial en el código, el repositorio, la imagen ni los logs.
