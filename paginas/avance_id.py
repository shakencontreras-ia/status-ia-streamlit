"""Entregas y Equipo del tablero de I+D (avance-id-goes), dentro de Status IA.

El código de las páginas es el del paquete `goes_rd_dashboard` (repo Reporte_Status_IA-,
carpeta dashboard/), instalado desde requirements.txt: los cambios de ese tablero llegan
aquí sin copiar archivos. Solo se define dónde vive la configuración y la caché.

Datos: con el secreto GITHUB_TOKEN se sincronizan los PRs de los repos de
config/dashboard.yml; sin él se muestran datos de demostración.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st
from goes_rd_dashboard.settings import Settings
from goes_rd_dashboard.ui.context import DashboardContext, sidebar_filters
from goes_rd_dashboard.ui.pages import delivery, team
from goes_rd_dashboard.ui.theme import CSS, register_plotly_template

_RAIZ = Path(__file__).resolve().parents[1]


def _contexto() -> DashboardContext:
    register_plotly_template()
    st.markdown(CSS, unsafe_allow_html=True)
    settings = Settings(
        dashboard_config=_RAIZ / "config" / "dashboard.yml",
        cache_dir=_RAIZ / ".cache",
    )
    return sidebar_filters(settings, settings.load_dashboard_config())


def tiene_token() -> bool:
    """¿Hay GITHUB_TOKEN (secreto de Streamlit o variable de entorno)?"""
    return Settings().github_token is not None


def entregas() -> None:
    delivery.render(_contexto())


def equipo() -> None:
    team.render(_contexto())
