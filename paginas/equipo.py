"""Equipo: los desarrolladores de IA según el status.md del portafolio.

Carga, cupo, avance y productos de cada persona. La actividad en GitHub (PRs, revisiones)
del tablero de I+D se agrega abajo solo cuando la app tiene GITHUB_TOKEN; sin token
no se muestran datos de demostración para no confundir con el equipo real.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import status_ia
import subtareas
from paginas import avance_id, subtareas_ui, tema
from paginas.status_ia import _parse, _panel_persona
from paginas.tema import ACCENT, ACCENT_2, ACCENT_3, CARGA_COLOR, hero, kpi, nombre_persona
from status_ia import StatusIA, pct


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


def tarjetas(status: StatusIA, df: pd.DataFrame) -> None:
    orden = {"Sobre cupo": 0, "Al límite": 1, "Con capacidad": 2}
    filas = sorted(df.to_dict("records"), key=lambda f: orden.get(f["Carga"], 3))
    subs = subtareas_ui.fusionadas(status)
    tema.personas([
        tema.tarjeta_persona(f, status.detalle[f["Desarrollador"]].ausencias
                             if f["Desarrollador"] in status.detalle else "",
                             subtareas.conteo_total(subs.get(f["Desarrollador"], {})))
        for f in filas
    ])


def grafico_carga(df: pd.DataFrame) -> None:
    d = df.assign(Nombre=df["Desarrollador"].map(nombre_persona)).iloc[::-1]
    colores = [CARGA_COLOR.get(c, ACCENT) for c in d["Carga"]]
    fig = go.Figure()
    fig.add_bar(
        y=d["Nombre"], x=d["Cupo"], orientation="h", name="Cupo", width=0.72,
        marker={"color": "#e0e7ff", "cornerradius": 6},
        hovertemplate="%{y}<br>Cupo: %{x}<extra></extra>",
    )
    fig.add_bar(
        y=d["Nombre"], x=d["Activos"], orientation="h", name="Activos", width=0.38,
        marker={"color": colores, "cornerradius": 6},
        text=[f"{a}/{c}" for a, c in zip(d["Activos"], d["Cupo"], strict=True)],
        textposition="outside", textfont={"size": 12, "color": tema.INK_SOFT},
        customdata=d["Carga"], cliponaxis=False,
        hovertemplate="%{y}<br>Activos: %{x}<br>%{customdata}<extra></extra>",
    )
    tope = max(int(d["Cupo"].max()), int(d["Activos"].max())) + 1
    fig.update_layout(
        barmode="overlay", showlegend=False, bargap=0.25,
        xaxis={"title": None, "dtick": 1, "range": [0, tope]},
        yaxis={"title": None, "ticksuffix": "   "},
    )
    tema.plotly(fig, alto=70 + 44 * len(d))
    st.html(
        '<div class="sx-pipe-leg" style="margin:-.4rem 0 .8rem">'
        '<span class="sx-leg" style="--c:#e0e7ff"><i></i>Cupo</span>'
        + "".join(f'<span class="sx-leg" style="--c:{c}"><i></i>Activos · {esc}</span>'
                  for esc, c in CARGA_COLOR.items())
        + "</div>"
    )


_ESTILO_CARGA = {"Sobre cupo": "color:#dc2626;font-weight:600",
                 "Al límite": "color:#a16207;font-weight:600",
                 "Con capacidad": "color:#16a34a;font-weight:600"}


def tabla_capacidad(df: pd.DataFrame, columnas: list[str] | None = None) -> None:
    vista = df.assign(Desarrollador=df["Desarrollador"].map(nombre_persona))
    if columnas:
        vista = vista[columnas]
    st.dataframe(
        vista.style.map(lambda v: _ESTILO_CARGA.get(v, ""), subset=["Carga"]),
        column_config={
            "Desarrollador": st.column_config.TextColumn(pinned=True),
            "Rol": st.column_config.TextColumn(width="medium"),
            "Avance medio": st.column_config.ProgressColumn(format="%d%%", min_value=0,
                                                            max_value=100),
        },
        hide_index=True,
        width="stretch",
    )


def _detalle_persona(status: StatusIA, df: pd.DataFrame) -> None:
    tema.seccion("Detalle por persona", "Productos, avance y últimos comentarios", "person_search")
    persona = st.selectbox(
        "Persona", df["Desarrollador"].tolist(), format_func=nombre_persona,
        label_visibility="collapsed", key="eq_persona",
    )
    fila = df.set_index("Desarrollador").loc[persona]
    dev = status.detalle.get(persona)
    color = CARGA_COLOR.get(fila["Carga"], ACCENT)
    bloq = int(fila["Bloqueados"])
    tema.kpis([
        kpi("Productos", int(fila["Productos"]), "inventory_2", ACCENT_3),
        kpi("Activos / cupo", f"{int(fila['Activos'])} / {int(fila['Cupo'])}", "speed", color,
            sub=f"<b>{fila['Carga']}</b>"),
        kpi("Avance medio", f"{int(fila['Avance medio'])}%", "trending_up", "#10b981",
            anillo_pct=float(fila["Avance medio"])),
        kpi("Bloqueados", bloq, "block", "#dc2626" if bloq else "#16a34a",
            sub="<b>requiere atención</b>" if bloq else "sin bloqueos"),
    ])
    if dev is None or dev.tabla.empty:
        return
    tabla = dev.tabla.assign(Avance=dev.tabla["Avance"].map(pct))
    subs = subtareas_ui.fusionadas(status).get(persona)
    st.html(_panel_persona(persona, dev, tabla, fila.to_dict() | {"Desarrollador": persona}, subs))
    subtareas_ui.gestor(status, dev=persona, key="eq")


def _actividad_github() -> None:
    st.divider()
    if not avance_id.tiene_token():
        tema.nota(
            "La actividad en GitHub (PRs integrados, revisiones, ciclo) aparece aquí cuando la "
            "app tenga el secreto GITHUB_TOKEN."
        )
        return
    avance_id.equipo()


def render() -> None:
    texto = status_ia.cargar()
    if not texto:
        hero("Equipo", "Desarrolladores de IA")
        st.info(
            "Aún no hay status cargado. Súbelo desde la página **Status IA** "
            "(barra lateral → Cargar status.md).",
            icon=":material/info:",
        )
        return
    status = _parse(texto)
    tema.registrar_personas(list(status.detalle))
    df = _panorama(status)
    if df.empty:
        hero("Equipo", "Desarrolladores de IA", status.generado)
        st.warning("El status.md no trae la sección de Capacidad.")
        return

    sobre = int((df["Carga"] == "Sobre cupo").sum())
    libres = int(df["Disponible"].clip(lower=0).sum())
    hero("Equipo", "Carga, cupo y avance de cada persona", status.generado,
         resaltar="— Desarrolladores de IA",
         lado=tema.stat_lateral("Capacidad libre", f"{libres} lugares",
                                f"{int((df['Disponible'] > 0).sum())} personas pueden tomar algo nuevo"))

    total_cupo = int(df["Cupo"].sum())
    activos = int(df["Activos"].sum())
    tema.kpis([
        kpi("Desarrolladores", len(df), "groups", ACCENT),
        kpi("Productos activos", activos, "bolt", ACCENT_2,
            sub=f"de <b>{total_cupo}</b> lugares de cupo",
            anillo_pct=activos / total_cupo * 100 if total_cupo else None),
        kpi("Sobre su cupo", sobre, "warning", "#dc2626" if sobre else "#16a34a",
            sub="<b>requieren redistribuir</b>" if sobre else "nadie sobrecargado"),
        kpi("Con capacidad", int((df["Disponible"] > 0).sum()), "person_add", "#10b981",
            sub=f"<b>{libres}</b> lugares libres"),
    ])

    if status.capacidad_nota:
        st.success(status.capacidad_nota, icon=":material/person_add:")
    tema.seccion("Panorama del equipo", "Ordenado por carga: primero quien está sobre su cupo",
                 "groups")
    tarjetas(status, df)
    with st.expander(":material/table: Ver tabla del panorama"):
        tabla_capacidad(df)

    tema.seccion("Carga frente a cupo",
                 "Productos activos (en desarrollo, elaborando, QA, testing o bugs) frente al cupo",
                 "stacked_bar_chart")
    grafico_carga(df)

    _detalle_persona(status, df)
    _actividad_github()
