"""Entregas: qué productos de IA están en producción, en QA o en desarrollo (status.md).

Misma estructura que la página de Entregas del tablero de I+D, pero con los productos del
portafolio: un producto compartido por varias personas cuenta una sola vez.
"""

from __future__ import annotations

import re

import altair as alt
import pandas as pd
import streamlit as st

import status_ia
from paginas.status_ia import _parse
from paginas.tema import page_header
from status_ia import ESTADO_COLOR, StatusIA, pct

# Estado del portafolio → destino (equivalente a los ambientes del tablero de I+D).
DESTINO: dict[str, str] = {
    "Producción": "Producción",
    "QA": "QA / Testing",
    "Testing": "QA / Testing",
    "Fixing bugs": "Desarrollo",
    "En desarrollo": "Desarrollo",
    "Elaborando": "Desarrollo",
    "Pendiente": "Detenido",
    "Freezado": "Detenido",
    "Bloqueado": "Detenido",
}
DESTINOS = ["Producción", "QA / Testing", "Desarrollo", "Detenido"]
_FECHA = re.compile(r"^(\d{4}-\d{2}-\d{2}):\s*")
_PERIODOS = {"Semana": 7, "Quincena": 15, "Mes": 30, "Todo": None}


def _productos(status: StatusIA) -> pd.DataFrame:
    """Un renglón por producto (los compartidos juntan a sus desarrolladores)."""
    df = status.productos()
    if df.empty:
        return df
    df = df.assign(
        Avance=df["Avance"].map(pct),
        Comentario=df["Último comentario"].str.replace(_FECHA, "", regex=True),
        Actualizado=pd.to_datetime(
            df["Último comentario"].str.extract(_FECHA, expand=False), errors="coerce"
        ),
        Fin=pd.to_datetime(df["Fin"], errors="coerce", format="%Y-%m-%d"),
        Inicio=pd.to_datetime(df["Inicio"], errors="coerce", format="%Y-%m-%d"),
    )
    df["Destino"] = df["Estado"].map(DESTINO).fillna("Desarrollo")
    clave = df["Producto"].str.replace(r"^Management\s+", "", regex=True).str.strip()
    out = (
        df.assign(Clave=clave)
        .sort_values("Actualizado", ascending=False, na_position="last")
        .groupby("Clave", sort=False)
        .agg(
            Producto=("Clave", "first"),
            Desarrolladores=("Desarrollador", lambda s: ", ".join(dict.fromkeys(x.title() for x in s))),
            Estado=("Estado", "first"),
            Destino=("Destino", "first"),
            Avance=("Avance", "max"),
            Inicio=("Inicio", "min"),
            Fin=("Fin", "max"),
            Actualizado=("Actualizado", "max"),
            Comentario=("Comentario", "first"),
        )
        .reset_index(drop=True)
    )
    return out


def _grafico_etapas(df: pd.DataFrame) -> alt.Chart:
    conteo = df.groupby(["Estado", "Destino"]).size().reset_index(name="Productos")
    orden = [e for e in ESTADO_COLOR if e in set(conteo["Estado"])]
    return (
        alt.Chart(conteo)
        .mark_bar(cornerRadiusEnd=3)
        .encode(
            y=alt.Y("Estado:N", sort=orden, title=None),
            x=alt.X("Productos:Q", title=None, axis=alt.Axis(tickMinStep=1)),
            color=alt.Color(
                "Estado:N",
                scale=alt.Scale(domain=list(ESTADO_COLOR), range=list(ESTADO_COLOR.values())),
                legend=None,
            ),
            tooltip=["Estado", "Destino", "Productos"],
        )
        .properties(height=alt.Step(26))
        + alt.Chart(conteo)
        .mark_text(align="left", dx=4, fontSize=11, color="#666666")
        .encode(y=alt.Y("Estado:N", sort=orden), x="Productos:Q", text="Productos:Q")
    )


def _proximas(df: pd.DataFrame, hoy: pd.Timestamp) -> pd.DataFrame:
    pendientes = df[df["Fin"].notna() & (df["Destino"] != "Producción")].copy()
    pendientes["Días"] = (pendientes["Fin"] - hoy).dt.days
    return pendientes.sort_values("Fin")[["Producto", "Estado", "Fin", "Días", "Avance"]]


def render() -> None:
    texto = status_ia.cargar()
    if not texto:
        page_header("Entregas", "Productos de IA")
        st.info(
            "Aún no hay status cargado. Súbelo desde la página **Status IA** "
            "(barra lateral → Cargar status.md).",
            icon=":material/info:",
        )
        return
    status = _parse(texto)
    df = _productos(status)
    page_header(
        "Entregas",
        f"Datos al {status.generado} · productos del portafolio por destino",
    )
    if df.empty:
        st.warning("El status.md no trae detalle de productos.")
        return
    hoy = pd.Timestamp(status.generado[:10]) if status.generado[:4].isdigit() else pd.Timestamp.today()

    k = st.columns(4)
    for col, destino in zip(k, DESTINOS, strict=True):
        col.metric(destino, int((df["Destino"] == destino).sum()), border=True)

    izq, der = st.columns([2, 3], gap="large")
    with izq:
        st.subheader("Productos por estado", anchor=False)
        st.caption("Cada producto una vez, aunque lo compartan varias personas.")
        st.altair_chart(_grafico_etapas(df), width="stretch")
    with der:
        st.subheader("Próximas entregas", anchor=False)
        st.caption("Fecha de fin registrada en el portafolio (lo que no está en producción).")
        prox = _proximas(df, hoy)
        if prox.empty:
            st.caption("Ningún producto pendiente tiene fecha de fin registrada.")
        else:
            st.dataframe(
                prox,
                column_config={
                    "Fin": st.column_config.DateColumn("Fin", format="D MMM YYYY"),
                    "Días": st.column_config.NumberColumn("Faltan (días)"),
                    "Avance": st.column_config.ProgressColumn(format="%d%%", min_value=0,
                                                              max_value=100),
                },
                hide_index=True,
                width="stretch",
            )
        sin_fecha = int((df["Fin"].isna() & (df["Destino"] != "Producción")).sum())
        if sin_fecha:
            st.caption(f":material/info: {sin_fecha} productos sin fecha de fin registrada.")

    st.subheader("Productos", anchor=False)
    c1, c2 = st.columns([3, 2])
    with c1:
        elegidos = st.pills(
            "Destino", DESTINOS, selection_mode="multi", default=DESTINOS[:3],
            label_visibility="collapsed", key="ent_destino",
        )
    with c2:
        periodo = st.segmented_control(
            "Actualizados en", list(_PERIODOS), default="Todo", key="ent_periodo",
            label_visibility="collapsed",
        ) or "Todo"
    vista = df[df["Destino"].isin(elegidos or DESTINOS)]
    dias = _PERIODOS[periodo]
    if dias is not None:
        vista = vista[vista["Actualizado"] >= hoy - pd.Timedelta(days=dias)]
    st.dataframe(
        vista[["Producto", "Desarrolladores", "Destino", "Estado", "Avance", "Inicio", "Fin",
               "Actualizado", "Comentario"]].style.map(
            lambda e: f"color: {ESTADO_COLOR.get(e, '#191919')}; font-weight: 600",
            subset=["Estado"],
        ),
        column_config={
            "Producto": st.column_config.TextColumn(pinned=True),
            "Avance": st.column_config.ProgressColumn(format="%d%%", min_value=0, max_value=100),
            "Inicio": st.column_config.DateColumn(format="D MMM YYYY"),
            "Fin": st.column_config.DateColumn(format="D MMM YYYY"),
            "Actualizado": st.column_config.DateColumn("Último avance", format="D MMM YYYY"),
            "Comentario": st.column_config.TextColumn("Último comentario", width="large"),
        },
        hide_index=True,
        width="stretch",
    )
    st.caption(f"{len(vista)} productos" + ("" if dias is None else f" actualizados en los últimos {dias} días"))
