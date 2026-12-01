# Imagen del servicio de la Clase 11.
#   Construir:  docker build -t asistente-js:1.0 .
#   Ejecutar:   docker run --rm -p 8000:8000 --env-file ../.env -e SERVICIO_API_KEYS="clave-demo:ana" \
#                 -v asistente-datos:/app/datos asistente-js:1.0
# "asistente-datos" es un VOLUMEN CON NOMBRE: Docker lo crea con los permisos de /app/datos de la imagen
# (usuario app). Montar una carpeta del host (-v ./datos:/app/datos) falla si su dueño no es el uid 10001.
# Las credenciales se pasan AL EJECUTAR (--env-file / -e), nunca se copian a la imagen.

# 1. Imagen base liviana y con versión fijada (no "latest")
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 2. Usuario sin privilegios
RUN useradd --create-home --uid 10001 app \
 && mkdir -p /app/datos && chown app:app /app/datos

# 3. Dependencias ANTES que el código: si solo cambia el código, esta capa se reutiliza de la caché
COPY requirements-servicio.txt .
RUN pip install --no-cache-dir -r requirements-servicio.txt

# 4. El código
COPY servicio/ ./servicio/

USER app
EXPOSE 8000

# 5. Health check: pregunta por /health (liveness), NUNCA llama al modelo
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health', timeout=2).status == 200 else 1)"

# 6. Un proceso por contenedor; los logs van a stdout
CMD ["uvicorn", "servicio.main:app", "--host", "0.0.0.0", "--port", "8000"]
