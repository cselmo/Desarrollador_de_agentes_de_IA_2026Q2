# Imagen del BACKEND (opcional en el TP).
#   Construir:  docker build -t tp-backend .
#   Ejecutar:   docker volume create tp-estado
#               docker run --rm -p 8000:8000 --env-file .env -v tp-estado:/app/data/estado tp-backend
# El estado que cambia (tickets.db, pedidos.db) vive en data/estado/ -> volumen. El índice va en la imagen.
# Las credenciales se pasan AL EJECUTAR (--env-file), nunca se copian a la imagen.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Usuario sin privilegios; data/estado es lo único escribible (va en un volumen)
RUN useradd --create-home --uid 10001 app \
 && mkdir -p /app/data/estado && chown app:app /app/data/estado

# Dependencias antes que el código (caché de capas)
COPY requirements-backend.txt .
RUN pip install --no-cache-dir -r requirements-backend.txt

# El código y el índice versionado (de solo lectura para el usuario app)
COPY backend/ ./backend/
COPY data/chunks/ ./data/chunks/
COPY data/vectorstore/ ./data/vectorstore/

USER app
EXPOSE 8000

# Liveness: /health, que NUNCA llama al modelo
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health', timeout=2).status == 200 else 1)"

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
