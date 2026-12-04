"""Status IA — tablero Streamlit del equipo Producto IA.

Mismo diseño que el tablero de I+D: tema en .streamlit/config.toml, estilos en
paginas/tema.py y navegación lateral por páginas. El status.md se carga desde la
barra lateral con contraseña (ADMIN_PASSWORD en Settings → Secrets).
"""

from __future__ import annotations

import streamlit as st

from paginas import asistente, entregas, equipo, roadmap, status_ia, tema

st.set_page_config(
    page_title="Status IA — Equipo Producto IA",
    page_icon=":material/fact_check:",
    layout="wide",
)
tema.aplicar()

st.navigation(
    [
        st.Page(status_ia.render, title="Status IA", icon=":material/fact_check:",
                url_path="status-ia", default=True),
        st.Page(roadmap.render, title="Roadmap", icon=":material/view_timeline:",
                url_path="roadmap"),
        st.Page(entregas.render, title="Entregas", icon=":material/rocket_launch:",
                url_path="entregas"),
        st.Page(equipo.render, title="Equipo", icon=":material/groups:",
                url_path="equipo"),
        st.Page(asistente.render, title="Asistente", icon=":material/forum:",
                url_path="asistente"),
    ]
).run()
