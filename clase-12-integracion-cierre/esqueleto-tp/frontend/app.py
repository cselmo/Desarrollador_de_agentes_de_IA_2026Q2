"""Frontend (Streamlit): SOLO habla con la API. No tiene credenciales del proveedor ni llama al grafo.

Lo levanta ./start.sh. A mano:  API_URL=http://localhost:8000 FRONTEND_API_KEY=<una clave> streamlit run frontend/app.py
"""
import os

import httpx
import streamlit as st

URL = os.environ.get("API_URL", "http://localhost:8000")
API_KEY = os.environ.get("FRONTEND_API_KEY", "")

st.set_page_config(page_title="Asistente JS", page_icon="📘")
st.title("📘 Asistente de documentación JavaScript")
debug = st.sidebar.toggle("debug (ver el estado del grafo)")
if st.sidebar.button("Nueva conversación"):
    st.session_state.historial = []
if not API_KEY:
    st.warning("Falta FRONTEND_API_KEY en el .env (una de las claves de API_KEYS).")

if "historial" not in st.session_state:
    st.session_state.historial = []          # [{"role": "user"|"assistant", "content": str}]

for mensaje in st.session_state.historial:
    with st.chat_message(mensaje["role"]):
        st.markdown(mensaje["content"])

if prompt := st.chat_input("Preguntá sobre JavaScript"):
    with st.chat_message("user"):
        st.markdown(prompt)

    try:
        r = httpx.post(f"{URL}/predict", timeout=120, headers={"X-API-Key": API_KEY},
                       json={"prompt": prompt, "history": st.session_state.historial, "debug": debug})
        datos = r.json()
        texto = datos["response"] if r.status_code == 200 else f"⚠️ Error {r.status_code}: {datos.get('detail')}"
    except (httpx.HTTPError, ValueError) as err:
        texto, datos = f"⚠️ No pude conectarme con la API en {URL}: {err}", {}

    with st.chat_message("assistant"):
        st.markdown(texto)
        st.caption(f"trace_id `{datos.get('trace_id', '-')}`")
        if datos.get("state"):
            st.json(datos["state"], expanded=False)

    st.session_state.historial += [{"role": "user", "content": prompt}, {"role": "assistant", "content": texto}]
