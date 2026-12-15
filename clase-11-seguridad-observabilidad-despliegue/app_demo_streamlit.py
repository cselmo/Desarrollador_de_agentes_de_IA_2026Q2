"""Demo de Streamlit como CLIENTE de la API (Clase 11).

La interfaz no tiene credenciales de AWS ni lógica de RAG: solo hace pedidos HTTP a POST /predict.
Antes, levantar el servicio (uvicorn o Docker). Después:

    SERVICIO_URL=http://localhost:8000 SERVICIO_API_KEY=clave-ana streamlit run app_demo_streamlit.py
"""
import os

import httpx
import streamlit as st

URL = os.environ.get("SERVICIO_URL", "http://localhost:8000")
API_KEY = os.environ.get("SERVICIO_API_KEY", "")

st.set_page_config(page_title="Asistente JS", page_icon="📘")
st.title("📘 Asistente de documentación JavaScript")
st.caption(f"Cliente de la API en {URL}")
debug = st.sidebar.toggle("debug (ver el estado interno)")

if "historial" not in st.session_state:
    st.session_state.historial = []          # [{"role": "user"|"assistant", "content": str}]

for mensaje in st.session_state.historial:
    with st.chat_message(mensaje["role"]):
        st.markdown(mensaje["content"])

if prompt := st.chat_input("Preguntá sobre JavaScript"):
    with st.chat_message("user"):
        st.markdown(prompt)

    try:
        r = httpx.post(f"{URL}/predict", timeout=90, headers={"X-API-Key": API_KEY},
                       json={"prompt": prompt, "history": st.session_state.historial, "debug": debug})
        datos = r.json()
    except (httpx.HTTPError, ValueError) as err:
        texto, datos = f"⚠️ No pude conectarme con el servicio: {err}", {}
    else:
        texto = datos["response"] if r.status_code == 200 else f"⚠️ Error {r.status_code}: {datos.get('detail')}"

    with st.chat_message("assistant"):
        st.markdown(texto)
        st.caption(f"trace_id `{datos.get('trace_id', '-')}`")
        if datos.get("state"):
            st.json(datos["state"], expanded=False)

    # El historial guarda solo el texto que vio el usuario (sin el estado de debug)
    st.session_state.historial += [{"role": "user", "content": prompt}, {"role": "assistant", "content": texto}]
