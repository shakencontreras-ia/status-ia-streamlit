"""Roadmap del Status IA: Gantt por desarrollador a partir del status.md."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import status_ia
import pm_modelo
from status_ia import ESTADO_COLOR
from paginas import tema
from paginas.tema import ACCENT, ACCENT_2, ACCENT_3, hero, kpi, nombre_persona
from paginas.status_ia import filtrar, filtros, status_actual

_VISTAS = {"3 meses": 3, "6 meses": 6, "Año": 12}
_MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _grafico(rm: pd.DataFrame, dominio: list[pd.Timestamp], hoy: pd.Timestamp) -> go.Figure:
    orden = list(dict.fromkeys(rm["Desarrollador"]))
    rm = rm.assign(_o=rm["Desarrollador"].map(orden.index)).sort_values(["_o"], kind="stable")
    fila = [p if f == "Desarrollo" else f"{p} · QA" for p, f in zip(rm["Producto"], rm["Fase"], strict=True)]
    dev = rm["Desarrollador"].map(nombre_persona).tolist()
    qa = (rm["Fase"] == "QA / Pruebas").tolist()
    duracion = ((rm["Fin"] - rm["Inicio"]).dt.total_seconds() * 1000).clip(lower=86_400_000)
    fig = go.Figure(
        go.Bar(
            y=[dev, fila], x=duracion, base=rm["Inicio"].dt.strftime("%Y-%m-%d"), orientation="h",
            marker={
                "color": [ESTADO_COLOR.get(e, "#94a3b8") for e in rm["Estado"]],
                "opacity": [0.45 if e else 1 for e in rm["Estimado"]],
                "cornerradius": 6,
                "pattern": {"shape": ["/" if q else "" for q in qa], "fgcolor": "#ffffff",
                            "size": 6, "solidity": 0.25},
                "line": {"width": [1.5 if q else 0 for q in qa], "color": "#0f172a"},
            },
            customdata=list(zip(rm["Producto"], dev, rm["Fase"], rm["Estado"], rm["Avance"],
                                rm["Fechas"], strict=True)),
            hovertemplate=("<b>%{customdata[0]}</b><br>%{customdata[1]} · %{customdata[2]}<br>"
                           "%{customdata[3]} · %{customdata[4]}%<br>%{customdata[5]}<extra></extra>"),
            width=0.62,
        )
    )
    meses = pd.date_range(dominio[0].to_period("M").to_timestamp(), dominio[1], freq="MS")
    fig.update_layout(
        showlegend=False,
        bargap=0.3,
        margin={"l": 8, "r": 16, "t": 40, "b": 8},
        xaxis={
            "type": "date", "range": [d.strftime("%Y-%m-%d") for d in dominio], "side": "top",
            "tickvals": [m.strftime("%Y-%m-%d") for m in meses],
            "ticktext": [f"{_MESES[m.month - 1]} {m:%y}" for m in meses],
            "showgrid": True, "gridcolor": "#eef1f7",
        },
        yaxis={"autorange": "reversed", "title": None, "tickfont": {"size": 12, "color": tema.INK_SOFT},
               "dividercolor": tema.GRID, "dividerwidth": 1, "showdividers": True},
        shapes=[{"type": "line", "xref": "x", "yref": "paper", "x0": hoy.strftime("%Y-%m-%d"),
                 "x1": hoy.strftime("%Y-%m-%d"), "y0": 0, "y1": 1,
                 "line": {"color": "#ef4444", "width": 2, "dash": "dot"}}],
        annotations=[{"x": hoy.strftime("%Y-%m-%d"), "y": 1, "xref": "x", "yref": "paper",
                      "text": "Hoy", "showarrow": False, "yanchor": "bottom", "yshift": 22,
                      "font": {"color": "#fff", "size": 11}, "bgcolor": "#ef4444",
                      "borderpad": 3}],
    )
    fig.update_layout(height=90 + 30 * len(rm))
    return fig


def _leyenda(estados: list[str]) -> str:
    items = "".join(
        f'<span class="sx-leg" style="--c:{ESTADO_COLOR[e]}"><i></i>{e}</span>'
        for e in ESTADO_COLOR if e in estados
    )
    return f'<div class="sx-pipe-leg" style="margin:0 0 .6rem">{items}</div>'


def render() -> None:
    filtros_slot = st.sidebar.container()
    cabecera = st.container()
    status = status_actual()
    if status is None:
        with cabecera:
            hero("Roadmap", "Fechas de desarrollo y QA por producto", resaltar="— Equipo Producto IA")
        return
    devs, est, txt = filtros(status, filtros_slot)
    rm, sin_fechas = status_ia.roadmap(status)
    rm = filtrar(rm, devs, est, txt)
    sf = filtrar(sin_fechas, devs, est, txt)
    hoy = pd.Timestamp(pm_modelo.hoy_local())

    with cabecera:
        hero("Roadmap", "Fechas de desarrollo y QA por producto", status.generado,
             resaltar="— Equipo Producto IA",
             lado=tema.stat_lateral("Hoy", f"{hoy.day} {_MESES[hoy.month - 1]} {hoy.year}",
                                    "La línea roja del calendario marca este día"))
        dev_rm = rm[rm["Fase"] == "Desarrollo"] if not rm.empty else rm
        en_curso = int(((dev_rm["Inicio"] <= hoy) & (dev_rm["Fin"] >= hoy)).sum()) if not rm.empty else 0
        n_qa = int((rm["Fase"] == "QA / Pruebas").sum()) if not rm.empty else 0
        n_est = int(dev_rm["Estimado"].sum()) if not rm.empty else 0
        tema.kpis([
            kpi("Con fechas", len(dev_rm), "calendar_month", ACCENT,
                sub=f"<b>{en_curso}</b> en curso hoy"),
            kpi("Ventanas de QA", n_qa, "science", ACCENT_3, sub="pruebas con fecha"),
            kpi("Fechas estimadas", n_est, "hourglass_top", "#f59e0b",
                sub="inicio o fin a ±3 meses"),
            kpi("Sin fechas", len(sf), "event_busy", ACCENT_2 if len(sf) else "#16a34a",
                sub="<b>por calendarizar</b>" if len(sf) else "todo calendarizado"),
        ])

    izq, der = st.columns([3, 1], vertical_alignment="center")
    vista = izq.segmented_control(
        "Vista", ["Todo", *_VISTAS], default="Todo", label_visibility="collapsed"
    )
    if not der.toggle("Mostrar QA / Pruebas", value=True) and not rm.empty:
        rm = rm[rm["Fase"] == "Desarrollo"]

    if rm.empty:
        st.info("No hay productos con fechas para los filtros seleccionados.")
    else:
        meses = _VISTAS.get(vista or "Todo")
        if meses:
            dom = [hoy - pd.DateOffset(months=1), hoy + pd.DateOffset(months=meses)]
        else:
            dom = [
                min(rm["Inicio"].min(), hoy) - pd.Timedelta(days=7),
                max(rm["Fin"].max(), hoy) + pd.Timedelta(days=7),
            ]
        st.html(_leyenda(sorted(set(rm["Estado"]))))
        tema.plotly(_grafico(rm, dom, hoy))
        tema.nota(
            "Barras sólidas: desarrollo · rayadas con borde: QA / pruebas · semitransparentes: "
            "fin o inicio estimado (±3 meses) · línea roja: hoy.",
        )

    if not sf.empty:
        with st.expander(f":material/event_busy: Productos sin fechas ({len(sf)})"):
            st.dataframe(
                sf.assign(Desarrollador=sf["Desarrollador"].map(nombre_persona)),
                hide_index=True,
                width="stretch",
                column_config={
                    "Avance": st.column_config.ProgressColumn(
                        min_value=0, max_value=100, format="%d%%"
                    )
                },
            )
