# Clase 11 — Seguridad, observabilidad y despliegue

## Contenido de esta carpeta

- `apunte.md`: **marco teórico de la clase**, con las fuentes anotadas al principio (qué contiene cada una y por qué se usa), diagramas y una tabla de correspondencia con las secciones del notebook. Lectura obligatoria antes de la clase: OWASP Top 10 para LLM (LLM01, 02, 05, 07, 10) y el capítulo "Monitoring Distributed Systems" del libro de SRE de Google.
- `clase-11.ipynb`: notebook de la clase. Usa y muestra el código de `servicio/`.
- `servicio/`: el sistema como servicio HTTP (FastAPI):
  - `config.py`: configuración desde variables de entorno (falla rápido si falta algo).
  - `observabilidad.py`: logs JSON a stdout, trazas y spans, redacción de datos sensibles, costo.
  - `seguridad.py`: marcado de datos (*spotlighting*), señales de inyección, saneo de salida, canario, límite de tasa.
  - `rag.py`: el RAG (índice en memoria sobre un corpus de MDN) con defensas activables.
  - `registro.py`: persistencia mínima en SQLite.
  - `main.py`: la API (contratos, errores `problem+json`, autenticación, health checks).
- `Dockerfile`, `.dockerignore`: la imagen del servicio (no root, sin `.env`, con `HEALTHCHECK`).
- `app_demo_streamlit.py`: demo de Streamlit como **cliente** de la API.
- `requirements-servicio.txt` (lo que va en la imagen, con versiones fijadas) y `requirements.txt` (notebook y demo).

## Cómo correr

Desde esta carpeta, con el `.env` del repo completo (credenciales de AWS):

```bash
pip install -r requirements.txt

# 1. El servicio, sin Docker
export SERVICIO_API_KEYS="clave-ana:ana"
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
curl -s -X POST localhost:8000/v1/preguntas -H "X-API-Key: clave-ana" \
  -H "Content-Type: application/json" -d '{"pregunta": "¿Por qué fetch no falla con un 404?"}'
```

Las credenciales se pasan **al ejecutar** el contenedor (`--env-file`), nunca se copian a la imagen. Si las credenciales de AWS no funcionan, el servicio arranca igual: `/health` responde 200 y `/ready` responde 503 con el motivo en los logs (evento `indice_no_cargado`).

Los diagramas están en Mermaid: se ven en GitHub y en JupyterLab 4.1+; en VS Code hace falta la extensión *Markdown Preview Mermaid Support*.
