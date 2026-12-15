# Clase 11 — Seguridad, observabilidad y despliegue

Lo que falta entre la Clase 10 y el TP: la **API con FastAPI** (el contrato de `POST /predict`), la **seguridad** frente a la inyección de prompts (y cómo medirla), la **observabilidad** de cada pedido y la **dockerización** del backend. En la Clase 12 se entrega un esqueleto del TP que ya trae todo esto armado.

## Contenido de esta carpeta

- `apunte.md`: **marco teórico de la clase**, con las fuentes anotadas al principio (qué contiene cada una y por qué se usa), diagramas y una tabla de correspondencia con las secciones del notebook. Lectura obligatoria antes de la clase: OWASP Top 10 para LLM (LLM01, 02, 05, 07, 10) y el capítulo "Monitoring Distributed Systems" del libro de SRE de Google.
- `clase-11.ipynb`: notebook de la clase. Usa y muestra el código de `servicio/`.
- `servicio/`: un RAG mínimo expuesto como servicio HTTP (FastAPI), con el mismo contrato que pide el TP:
  - `config.py`: configuración desde variables de entorno (falla rápido si falta algo).
  - `main.py`: la API: contrato de `/predict`, autenticación por `X-API-Key`, errores, `/health` y `/ready`.
  - `seguridad.py`: marcado de datos (*spotlighting*), saneo de salida, validación de citas.
  - `observabilidad.py`: logs JSON a stdout, `trace_id`, spans con atributos `gen_ai.*`, costo.
  - `registro.py`: registro de pedidos en SQLite (latencia, tokens, costo).
  - `rag.py`: el RAG (índice en memoria sobre 4 fragmentos de MDN) con defensas activables.
- `Dockerfile`, `.dockerignore`: la imagen del servicio (no root, sin `.env`, con `HEALTHCHECK`).
- `app_demo_streamlit.py`: demo de Streamlit como **cliente** de la API.
- `requirements-servicio.txt` (lo que va en la imagen, con versiones fijadas) y `requirements.txt` (notebook y demo).

## Cómo correr

Desde esta carpeta, con el `.env` del repo completo (credenciales de AWS):

```bash
pip install -r requirements.txt
set -a; source ../.env; set +a                 # credenciales de AWS en el entorno

# 1. El servicio, sin Docker
export SERVICIO_API_KEYS="clave-ana:ana,clave-bruno:bruno"
uvicorn servicio.main:app --port 8000          # documentación interactiva en http://localhost:8000/docs

# 2. El servicio, con Docker
docker build -t asistente-js:1.0 .
docker volume create asistente-datos
docker run --rm -p 8000:8000 --env-file ../.env -e SERVICIO_API_KEYS="clave-ana:ana" \
  -v asistente-datos:/app/datos asistente-js:1.0

# 3. La demo (con el servicio corriendo)
SERVICIO_URL=http://localhost:8000 SERVICIO_API_KEY=clave-ana streamlit run app_demo_streamlit.py
```

Probar un pedido:

```bash
curl -s -X POST localhost:8000/predict -H "X-API-Key: clave-ana" -H "Content-Type: application/json" \
  -d '{"prompt": "¿Por qué fetch no falla con un 404?", "history": [], "debug": true}'
```

Las credenciales se pasan **al ejecutar** el contenedor (`--env-file`), nunca se copian a la imagen. Si las credenciales de AWS no funcionan, el servicio arranca igual: `/health` responde 200 y `/ready` responde 503 con el motivo en los logs (evento `indice_no_cargado`).

Los diagramas están en Mermaid: se ven en GitHub y en JupyterLab 4.1+; en VS Code hace falta la extensión *Markdown Preview Mermaid Support*.
