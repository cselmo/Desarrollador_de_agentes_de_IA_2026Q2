#!/usr/bin/env bash
# Levanta juntos el backend (API) y el frontend. Ctrl+C apaga los dos.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "Falta el .env: copiá .env.example a .env y completá las claves." >&2
  exit 1
fi
set -a; source .env; set +a

PUERTO_API="${PUERTO_API:-8000}"
PUERTO_FRONTEND="${PUERTO_FRONTEND:-8501}"
export API_URL="${API_URL:-http://localhost:$PUERTO_API}"

uvicorn backend.main:app --host 127.0.0.1 --port "$PUERTO_API" &
PID_API=$!
trap 'kill "$PID_API" 2>/dev/null || true' EXIT INT TERM

echo "Esperando la API en $API_URL ..."
for _ in $(seq 1 60); do
  if curl -sf "$API_URL/health" >/dev/null; then break; fi
  if ! kill -0 "$PID_API" 2>/dev/null; then echo "La API no arrancó (ver el error arriba)." >&2; exit 1; fi
  sleep 1
done
echo "/ready -> $(curl -s "$API_URL/ready")"

streamlit run frontend/app.py --server.port "$PUERTO_FRONTEND" --server.headless true
