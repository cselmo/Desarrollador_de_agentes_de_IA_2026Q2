"""Demo de Streamlit como CLIENTE de la API (Clase 11).

La interfaz no tiene credenciales de AWS ni lógica de RAG: solo hace pedidos HTTP al servicio.
Antes, levantar el servicio (uvicorn o Docker). Después:

    SERVICIO_URL=http://localhost:8000 SERVICIO_API_KEY=clave-demo streamlit run app_demo_streamlit.py
"""
import os
import uuid

import httpx
import streamlit as st

URL = os.environ.get("SERVICIO_URL", "http://localhost:8000")
API_KEY = os.environ.get("SERVICIO_API_KEY", "")

st.set_page_config(page_title="Asistente JS", page_icon="📘")
st.title("📘 Asistente de documentación JavaScript")
st.caption(f"Cliente de la API en {URL}")

if "historial" not in st.session_state:
    st.session_state.historial = []

for mensaje in st.session_state.historial:
    with st.chat_message(mensaje["rol"]):
        st.markdown(mensaje["texto"])

if pregunta := st.chat_input("Preguntá sobre JavaScript"):
    st.session_state.historial.append({"rol": "user", "texto": pregunta})
    with st.chat_message("user"):
        st.markdown(pregunta)

    # W3C Trace Context: la traza empieza en el cliente y el servicio la continúa
    traceparent = f"00-{uuid.uuid4().hex}-{uuid.uuid4().hex[:16]}-01"
    try:
        r = httpx.post(f"{URL}/v1/preguntas", json={"pregunta": pregunta}, timeout=90,
                       headers={"X-API-Key": API_KEY, "traceparent": traceparent})
    except httpx.HTTPError as err:
        texto = f"⚠️ No pude conectarme con el servicio: {err}"
    else:
        datos = r.json()
        if r.status_code == 200:
            fuentes = "\n".join(f"- [{f['ref']}] [{f['id']}]({f['url']})" for f in datos["fuentes"])
            texto = (f"{datos['respuesta']}\n\n**Fuentes**\n{fuentes}\n\n"
                     f"<small>trace_id `{datos['trace_id']}` · {datos['latencia_ms']:.0f} ms · "
                     f"US$ {datos['costo_usd']:.5f}</small>")
        else:   # errores en formato problem+json (RFC 9457)
            texto = f"⚠️ **{datos.get('title')}** ({r.status_code}): {datos.get('detail')}\n\n`trace_id: {datos.get('trace_id')}`"

    st.session_state.historial.append({"rol": "assistant", "texto": texto})
    with st.chat_message("assistant"):
        st.markdown(texto, unsafe_allow_html=True)
