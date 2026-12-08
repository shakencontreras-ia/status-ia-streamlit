"""Status IA — tablero Streamlit y plataforma PM/EM del equipo Producto IA.

Tema en .streamlit/config.toml, estilos, componentes y plantilla Plotly en
paginas/tema.py y navegación lateral por páginas. El status.md se carga desde la
barra lateral con la clave de administrador (ADMIN_PASSWORD en Settings → Secrets). Los
desarrolladores editan con la clave de equipo (TEAM_PASSWORD), nunca con la de administrador.
"""

from __future__ import annotations

import streamlit as st

import pm_ui
from paginas import (
    dashboard_ejecutivo,
    entregas,
    equipo,
    ficha_producto,
    integraciones_ui,
    roadmap,
    status_ia,
    tema,
)

st.set_page_config(
    page_title="Status IA — Equipo Producto IA",
    page_icon=":material/fact_check:",
    layout="wide",
)
tema.aplicar()

pag_status = st.Page(
    status_ia.render,
    title="Status IA",
    icon=":material/fact_check:",
    url_path="status-ia",
    default=True,
)
pag_dashboard = st.Page(
    dashboard_ejecutivo.render,
    title="Dashboard Ejecutivo",
    icon=":material/space_dashboard:",
    url_path="dashboard-ejecutivo",
)
pag_ficha = st.Page(
    ficha_producto.render,
    title="Ficha de Producto",
    icon=":material/inventory_2:",
    url_path="producto",
)
pag_roadmap = st.Page(
    roadmap.render,
    title="Roadmap",
    icon=":material/view_timeline:",
    url_path="roadmap",
)
pag_entregas = st.Page(
    entregas.render,
    title="Entregas",
    icon=":material/rocket_launch:",
    url_path="entregas",
)
pag_equipo = st.Page(
    equipo.render,
    title="Equipo",
    icon=":material/groups:",
    url_path="equipo",
)
pag_control = st.Page(
    integraciones_ui.render,
    title="Control, Git y Auditoría",
    icon=":material/settings_ethernet:",
    url_path="control-git",
)

pm_ui.registrar_paginas(
    {
        "status_ia": pag_status,
        "dashboard_ejecutivo": pag_dashboard,
        "ficha_producto": pag_ficha,
        "roadmap": pag_roadmap,
        "entregas": pag_entregas,
        "equipo": pag_equipo,
        "control_git": pag_control,
    }
)

st.navigation(
    {
        "Tablero Operativo": [pag_status, pag_roadmap, pag_entregas, pag_equipo],
        "Product Management": [pag_dashboard, pag_ficha, pag_control],
    }
).run()
