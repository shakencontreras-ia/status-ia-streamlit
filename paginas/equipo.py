"""Equipo: los desarrolladores de IA según el status.md del portafolio.

Carga, cupo, avance y productos de cada persona. La actividad en GitHub (PRs, revisiones)
del tablero de I+D se agrega abajo solo cuando la app tiene GITHUB_TOKEN; sin token
no se muestran datos de demostración para no confundir con el equipo real.
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import status_ia
from paginas import avance_id
from paginas.status_ia import _parse
from paginas.tema import page_header
from status_ia import ESTADO_COLOR, StatusIA, pct


def _panorama(status: StatusIA) -> pd.DataFrame:
    productos = status.productos()
    filas = []
    for _, c in status.capacidad.iterrows():
        nombre = c["Desarrollador"]
        mios = productos[productos["Desarrollador"] == nombre] if not productos.empty else productos
        estados = mios["Estado"].tolist() if not mios.empty else []
        activos, cupo = pct(c["Activos"]), pct(c["Cupo"])
        filas.append(
            {
                "Desarrollador": nombre,
                "Rol": status.detalle.get(nombre).desc if nombre in status.detalle else "",
                "Productos": pct(c["Productos"]),
                "Activos": activos,
                "Cupo": cupo,
                "Disponible": cupo - activos,
                "Avance medio": pct(c["Avance medio"]),
                "Carga": "Sobre cupo" if activos > cupo else "Al límite" if activos == cupo
                else "Con capacidad",
                "Bloqueados": estados.count("Bloqueado"),
                "En QA/Testing": sum(e in {"QA", "Testing"} for e in estados),
                "En producción": estados.count("Producción"),
            }
        )
    return pd.DataFrame(filas)


def _grafico_carga(df: pd.DataFrame) -> alt.Chart:
    largo = df[["Desarrollador", "Activos", "Cupo"]].melt(
        id_vars="Desarrollador", var_name="Medida", value_name="Cantidad"
    )
    return (
        alt.Chart(largo)
        .mark_bar(cornerRadiusEnd=3)
        .encode(
            y=alt.Y("Desarrollador:N", sort=df["Desarrollador"].tolist(), title=None),
            yOffset="Medida:N",
            x=alt.X("Cantidad:Q", title="Productos", axis=alt.Axis(tickMinStep=1)),
            color=alt.Color(
                "Medida:N",
                scale=alt.Scale(domain=["Activos", "Cupo"], range=["#257de0", "#cce3fd"]),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=["Desarrollador", "Medida", "Cantidad"],
        )
        .properties(height=alt.Step(14))
    )


def _detalle_persona(status: StatusIA, df: pd.DataFrame) -> None:
    st.subheader("Detalle por persona", anchor=False)
    persona = st.selectbox(
        "Persona", df["Desarrollador"].tolist(), label_visibility="collapsed", key="eq_persona"
    )
    fila = df.set_index("Desarrollador").loc[persona]
    dev = status.detalle.get(persona)
    if dev and dev.desc:
        st.caption(dev.desc)
    c = st.columns(4)
    c[0].metric("Productos", int(fila["Productos"]), border=True)
    c[1].metric("Activos / cupo", f"{int(fila['Activos'])} / {int(fila['Cupo'])}", border=True)
    c[2].metric("Avance medio", f"{int(fila['Avance medio'])}%", border=True)
    c[3].metric("Bloqueados", int(fila["Bloqueados"]), border=True)
    if dev and dev.ausencias:
        st.info(f"Ausencias: {dev.ausencias}", icon=":material/event_busy:")
    if dev is None or dev.tabla.empty:
        return
    tabla = dev.tabla.assign(Avance=dev.tabla["Avance"].map(pct))
    st.dataframe(
        tabla.style.map(
            lambda e: f"color: {ESTADO_COLOR.get(e, '#191919')}; font-weight: 600",
            subset=["Estado"],
        ),
        column_config={
            "Avance": st.column_config.ProgressColumn("Avance", format="%d%%", min_value=0,
                                                      max_value=100),
            "Último comentario": st.column_config.TextColumn(width="large"),
        },
        hide_index=True,
        width="stretch",
    )


def _actividad_github() -> None:
    st.divider()
    if not avance_id.tiene_token():
        st.caption(
            ":material/info: La actividad en GitHub (PRs integrados, revisiones, ciclo) aparece "
            "aquí cuando la app tenga el secreto GITHUB_TOKEN."
        )
        return
    avance_id.equipo()


def render() -> None:
    texto = status_ia.cargar()
    if not texto:
        page_header("Equipo", "Desarrolladores de IA")
        st.info(
            "Aún no hay status cargado. Súbelo desde la página **Status IA** "
            "(barra lateral → Cargar status.md).",
            icon=":material/info:",
        )
        return
    status = _parse(texto)
    page_header("Equipo — Desarrolladores de IA", f"Datos al {status.generado} · status.md del portafolio")

    df = _panorama(status)
    if df.empty:
        st.warning("El status.md no trae la sección de Capacidad.")
        return

    k = st.columns(4)
    k[0].metric("Desarrolladores", len(df), border=True)
    k[1].metric("Productos activos", int(df["Activos"].sum()), border=True)
    k[2].metric("Sobre su cupo", int((df["Carga"] == "Sobre cupo").sum()), border=True)
    k[3].metric("Con capacidad", int((df["Disponible"] > 0).sum()), border=True)

    st.subheader("Panorama", anchor=False)
    st.dataframe(
        df.style.map(
            lambda v: {"Sobre cupo": "color:#dc2626;font-weight:600",
                       "Al límite": "color:#a16207;font-weight:600",
                       "Con capacidad": "color:#16a34a;font-weight:600"}.get(v, ""),
            subset=["Carga"],
        ),
        column_config={
            "Desarrollador": st.column_config.TextColumn(pinned=True),
            "Rol": st.column_config.TextColumn(width="medium"),
            "Avance medio": st.column_config.ProgressColumn(format="%d%%", min_value=0,
                                                            max_value=100),
        },
        hide_index=True,
        width="stretch",
    )
    if status.capacidad_nota:
        st.success(status.capacidad_nota, icon=":material/person_add:")

    st.subheader("Carga frente a cupo", anchor=False)
    st.caption("Productos activos (en desarrollo, elaborando, QA, testing o bugs) frente al cupo.")
    st.altair_chart(_grafico_carga(df), width="stretch")

    _detalle_persona(status, df)
    _actividad_github()
