"""Entregas: qué productos de IA están en producción, en QA o en desarrollo (status.md).

Misma estructura que la página de Entregas del tablero de I+D, pero con los productos del
portafolio: un producto compartido por varias personas cuenta una sola vez.
"""

from __future__ import annotations

import re

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import pm_modelo
import status_ia
from paginas import tema
from paginas.status_ia import parse_efectivo
from paginas.tema import barra, esc, hero, kpi, tag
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
DESTINO_COLOR = {"Producción": "#16a34a", "QA / Testing": "#0891b2", "Desarrollo": "#4f46e5",
                 "Detenido": "#94a3b8"}
_DESTINO_ICONO = {"Producción": "rocket_launch", "QA / Testing": "science", "Desarrollo": "code",
                  "Detenido": "pause_circle"}
_FECHA = re.compile(r"^(\d{4}-\d{2}-\d{2}):\s*")
_PERIODOS = {"Semana": 7, "Quincena": 15, "Mes": 30, "Todo": None}
_MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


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


def _grafico_destinos(df: pd.DataFrame) -> None:
    conteo = df["Destino"].value_counts().reindex(DESTINOS).fillna(0).astype(int)
    fig = go.Figure(
        go.Pie(
            labels=conteo.index, values=conteo.values, hole=0.68, sort=False,
            marker={"colors": [DESTINO_COLOR[d] for d in conteo.index],
                    "line": {"color": "#fff", "width": 3}},
            textinfo="none", hovertemplate="%{label}: %{value} (%{percent})<extra></extra>",
        )
    )
    fig.update_layout(
        showlegend=True,
        legend={"orientation": "v", "x": 1.0, "xanchor": "left", "y": 0.5, "yanchor": "middle"},
        annotations=[{"text": f"<b style='font-size:30px'>{len(df)}</b><br>productos",
                      "showarrow": False, "font": {"size": 13, "color": tema.INK_MUTED}}],
        margin={"l": 8, "r": 8, "t": 8, "b": 8},
    )
    tema.plotly(fig, alto=290)


def _grafico_etapas(df: pd.DataFrame) -> None:
    conteo = df.groupby(["Estado", "Destino"]).size().reset_index(name="Productos")
    orden = [e for e in ESTADO_COLOR if e in set(conteo["Estado"])]
    conteo = conteo.set_index("Estado").loc[orden[::-1]].reset_index()
    fig = go.Figure(
        go.Bar(
            y=conteo["Estado"], x=conteo["Productos"], orientation="h",
            marker={"color": [ESTADO_COLOR.get(e, "#94a3b8") for e in conteo["Estado"]],
                    "cornerradius": 6},
            text=conteo["Productos"], textposition="outside", cliponaxis=False,
            textfont={"color": tema.INK_SOFT, "size": 12},
            customdata=conteo["Destino"],
            hovertemplate="%{y} · %{customdata}: %{x}<extra></extra>",
        )
    )
    fig.update_layout(xaxis={"dtick": 2, "title": None}, yaxis={"title": None}, bargap=0.3)
    tema.plotly(fig, alto=290)


def _proximas(df: pd.DataFrame, hoy: pd.Timestamp) -> pd.DataFrame:
    pendientes = df[df["Fin"].notna() & (df["Destino"] != "Producción")].copy()
    pendientes["Días"] = (pendientes["Fin"] - hoy).dt.days
    return pendientes.sort_values("Fin")[["Producto", "Estado", "Fin", "Días", "Avance"]]


def _lista_proximas(prox: pd.DataFrame) -> list[str]:
    filas = []
    for _, r in prox.iterrows():
        color = ESTADO_COLOR.get(r["Estado"], "#475569")
        dias = int(r["Días"])
        if dias < 0:
            cuenta, tono = f"{-dias}", "#dc2626"
            leyenda = "días vencido"
        else:
            cuenta, tono = f"{dias}", "#d97706" if dias <= 21 else tema.INK
            leyenda = "días restantes"
        fin = r["Fin"]
        filas.append(
            f'<div class="sx-dl"><div class="sx-date"><b>{fin.day}</b>'
            f"<span>{_MESES[fin.month - 1]} {fin:%y}</span></div>"
            f'<div class="m"><div class="p">{esc(r["Producto"])}</div>'
            f'<div class="d">{tag(r["Estado"], color)}{barra(int(r["Avance"]), color)}'
            f'<span>{int(r["Avance"])}%</span></div></div>'
            f'<div class="sx-count"><b style="color:{tono}">{cuenta}</b><span>{leyenda}</span></div></div>'
        )
    return filas


def render() -> None:
    texto = status_ia.cargar()
    if not texto:
        hero("Entregas", "Productos de IA")
        st.info(
            "Aún no hay status cargado. Súbelo desde la página **Status IA** "
            "(barra lateral → Cargar status.md).",
            icon=":material/info:",
        )
        return
    status = parse_efectivo(texto)
    df = _productos(status)
    if df.empty:
        hero("Entregas", "productos del portafolio por destino", status.generado)
        st.warning("El status.md no trae detalle de productos.")
        return
    hoy = pd.Timestamp(status.generado[:10]) if status.generado[:4].isdigit() else pd.Timestamp(pm_modelo.hoy_local())

    en_prod = int((df["Destino"] == "Producción").sum())
    en_qa = int((df["Destino"] == "QA / Testing").sum())
    hero("Entregas", "Productos del portafolio por destino", status.generado,
         resaltar="— Productos de IA",
         lado=tema.stat_lateral("Camino a producción", f"{en_prod + en_qa} de {len(df)}",
                                f"{en_prod} en producción · {en_qa} en QA / Testing"))

    total = len(df)
    tarjetas = []
    for destino in DESTINOS:
        n = int((df["Destino"] == destino).sum())
        tarjetas.append(kpi(destino, n, _DESTINO_ICONO[destino], DESTINO_COLOR[destino],
                            sub=f"<b>{round(n / total * 100)}%</b> del portafolio",
                            anillo_pct=n / total * 100))
    tema.kpis(tarjetas)

    izq, der = st.columns([1, 1], gap="medium")
    with izq:
        tema.seccion("Por destino", "Cada producto una vez, aunque lo compartan varias personas",
                     "donut_large")
        _grafico_destinos(df)
    with der:
        tema.seccion("Por estado", "Detalle del pipeline", "bar_chart")
        _grafico_etapas(df)

    tema.seccion("Próximas entregas",
                 "Fecha de fin registrada en el portafolio (lo que no está en producción)", "event")
    prox = _proximas(df, hoy)
    sin_fecha = int((df["Fin"].isna() & (df["Destino"] != "Producción")).sum())
    st.html(tema.tarjeta("Calendario de entregas", _lista_proximas(prox), "info",
                         vacio="Ningún producto pendiente tiene fecha de fin registrada.",
                         ic="event_upcoming",
                         subtitulo=f"{sin_fecha} productos sin fecha de fin registrada"
                         if sin_fecha else ""))

    tema.seccion("Productos", "Filtra por destino y por fecha del último avance", "view_list")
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
    fechas = {c: vista[c].dt.strftime("%Y-%m-%d").fillna("—") for c in ("Inicio", "Fin", "Actualizado")}
    st.dataframe(
        vista.assign(**fechas)[["Producto", "Desarrolladores", "Destino", "Estado", "Avance",
                                "Inicio", "Fin", "Actualizado", "Comentario"]].style.map(
            lambda e: f"color: {ESTADO_COLOR.get(e, '#191919')}; font-weight: 600",
            subset=["Estado"],
        ),
        column_config={
            "Producto": st.column_config.TextColumn(pinned=True),
            "Avance": st.column_config.ProgressColumn(format="%d%%", min_value=0, max_value=100),
            "Actualizado": st.column_config.Column("Último avance"),
            "Comentario": st.column_config.TextColumn("Último comentario", width="large"),
        },
        hide_index=True,
        width="stretch",
    )
    tema.nota(f"{len(vista)} productos" + ("" if dias is None else f" actualizados en los últimos {dias} días"),
              ic="filter_list")
    try:
        import pm_ui

        pm_ui.widget_ir_a_ficha(status, key="ent_fp")
    except Exception:
        pass
