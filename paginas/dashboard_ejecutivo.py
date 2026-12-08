"""Dashboard Ejecutivo integral del portafolio Producto IA."""

from __future__ import annotations

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import pm_modelo
import pm_ui
import status_ia
from paginas import equipo, subtareas_ui, tema
from paginas.tema import ACCENT, ACCENT_2, ACCENT_3, TONOS, hero, kpi, nombre_persona
from status_ia import ESTADO_COLOR


def _subtareas_status_totales(
    status: status_ia.StatusIA | None,
    productos_visibles: list[dict],
) -> tuple[int, int]:
    """Cuenta subtareas pendientes y totales del status.md + subtareas.json para productos visibles."""
    if status is None:
        return 0, 0
    fusion = subtareas_ui.fusionadas(status)
    claves = {pm_modelo.clave_normalizada(p["nombre"]) for p in productos_visibles}
    pendientes = total = 0
    vistos: set[tuple[str, str]] = set()
    for por_prod in fusion.values():
        for prod_nombre, lista in por_prod.items():
            ck = pm_modelo.clave_normalizada(prod_nombre)
            if ck not in claves:
                continue
            for s in lista:
                firma = (ck, pm_modelo.clave_normalizada(s.texto))
                if firma in vistos:
                    continue
                vistos.add(firma)
                total += 1
                if not s.hecha:
                    pendientes += 1
    return pendientes, total


def _grafico_plan_vs_real(filas: list[dict]) -> None:
    con_plan = [f for f in filas if f["Avance planificado"] is not None]
    sin_plan = [f for f in filas if f["Avance planificado"] is None]
    if not con_plan:
        st.info(
            "Ninguno de los productos filtrados tiene fechas de inicio y fin completas para calcular "
            "avance planificado (no se inventan fechas estimadas).",
            icon=":material/info:",
        )
        return
    df = pd.DataFrame(con_plan)
    etiquetas = [f"{r['ID']} · {r['Producto'][:28]}" for r in con_plan]
    fig = go.Figure()
    fig.add_bar(
        y=etiquetas,
        x=df["Avance planificado"],
        orientation="h",
        name="Planificado (%)",
        marker={"color": "#cbd5e1", "cornerradius": 5},
        hovertemplate="%{y}<br>Planificado: %{x}%<extra></extra>",
    )
    fig.add_bar(
        y=etiquetas,
        x=df["Avance real"],
        orientation="h",
        name="Real (%)",
        marker={"color": ACCENT, "cornerradius": 5},
        hovertemplate="%{y}<br>Real: %{x}%<extra></extra>",
    )
    fig.update_layout(
        barmode="group",
        xaxis={"range": [0, 105], "ticksuffix": "%", "title": None},
        yaxis={"autorange": "reversed", "title": None},
    )
    tema.plotly(fig, alto=max(260, 75 + 34 * len(con_plan)))
    if sin_plan:
        tema.nota(
            f"{len(sin_plan)} producto(s) sin fechas de inicio/fin registradas quedan como "
            "«Pendiente de completar» y no se interpolan."
        )


def _grafico_tareas_estado(tareas_por_estado: dict[str, int], estados_orden: list[str]) -> None:
    if not tareas_por_estado:
        st.info(
            "Aún no hay tareas operativas registradas (`TASK-0001`). Crea tareas desde "
            "**Ficha de Producto → Tareas y subtareas**.",
            icon=":material/task_alt:",
        )
        return
    orden = [e for e in estados_orden if e in tareas_por_estado] + [
        e for e in tareas_por_estado if e not in estados_orden
    ]
    valores = [tareas_por_estado[e] for e in orden]
    colores = {
        "Pendiente": "#a16207",
        "En progreso": "#2563eb",
        "En revisión": "#0891b2",
        "Bloqueada": "#dc2626",
        "Completada": "#16a34a",
        "Cancelada": "#64748b",
    }
    fig = go.Figure(
        go.Bar(
            y=orden,
            x=valores,
            orientation="h",
            marker={"color": [colores.get(e, ACCENT) for e in orden], "cornerradius": 6},
            text=valores,
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig.update_layout(
        showlegend=False,
        xaxis={"dtick": 1, "title": None},
        yaxis={"autorange": "reversed", "title": None},
    )
    tema.plotly(fig, alto=max(240, 70 + 38 * len(orden)))


def _filtros_sidebar(datos: dict) -> dict:
    productos = list(datos.get("productos", {}).values())
    tareas = list(datos.get("tareas", {}).values())
    with st.sidebar:
        st.html('<div class="sx-side-t">Filtros Ejecutivos</div>')
        opciones_prod = {p["id"]: f"{p['id']} · {p['nombre']}" for p in productos}
        prods_sel = st.multiselect(
            "Producto",
            list(opciones_prod.keys()),
            format_func=lambda k: opciones_prod[k],
            placeholder="Todos",
            key="de_prods",
        )
        devs_all = sorted(
            {
                d
                for p in productos
                for d in p.get("equipo", [])
                if d and not pm_modelo.es_pendiente(d)
            }
        )
        devs_sel = st.multiselect(
            "Desarrollador",
            devs_all,
            format_func=nombre_persona,
            placeholder="Todos",
            key="de_devs",
        )
        resps_all = sorted(
            {
                r
                for r in (
                    [p.get("responsable_principal", "") for p in productos]
                    + [t.get("responsable", "") for t in tareas]
                )
                if r and not pm_modelo.es_pendiente(r)
            }
        )
        resps_sel = st.multiselect(
            "Responsable",
            resps_all,
            format_func=nombre_persona,
            placeholder="Todos",
            key="de_resps",
        )
        estados_all = [e for e in ESTADO_COLOR if any(p.get("estado") == e for p in productos)]
        est_sel = st.multiselect("Estado del producto", estados_all, placeholder="Todos", key="de_est")
        prio_sel = st.multiselect(
            "Prioridad (tareas)",
            pm_modelo.PRIORIDADES_TAREA,
            placeholder="Todas",
            key="de_prio",
        )
        usar_fechas = st.checkbox("Filtrar por rango de fechas", value=False, key="de_usar_f")
        f_desde = f_hasta = None
        if usar_fechas:
            c1, c2 = st.columns(2)
            f_desde = c1.date_input("Desde", value=date(2026, 1, 1), key="de_f_desde")
            f_hasta = c2.date_input("Hasta", value=date(2027, 12, 31), key="de_f_hasta")
    return {
        "productos_ids": prods_sel,
        "desarrolladores": devs_sel,
        "responsables": resps_sel,
        "estados_producto": est_sel,
        "prioridades": prio_sel,
        "fecha_desde": f_desde,
        "fecha_hasta": f_hasta,
    }


def render() -> None:
    pm_ui.panel_acceso_pm("de_auth", en_sidebar=True)
    status = pm_ui.status_cargado()
    datos, snap = pm_ui.cargar_datos_pm(status)

    if snap.error:
        st.warning(f"No se pudo leer el almacén durable PM: {snap.error}", icon=":material/warning:")

    if not datos.get("productos"):
        hero(
            "Dashboard Ejecutivo",
            "Visión integral de productos, tareas, entregables, PRs y gobernanza",
            resaltar="— Producto IA",
        )
        st.info(
            "Aún no hay productos cargados. Sube un archivo **status.md** en la página **Status IA** "
            "(barra lateral → Cargar status.md) para migrar el portafolio inicial sin inventar datos históricos.",
            icon=":material/info:",
        )
        return

    filtros = _filtros_sidebar(datos)
    hoy = (
        date.fromisoformat(status.generado[:10])
        if status and status.generado[:4].isdigit()
        else pm_modelo.hoy_local()
    )
    res = pm_modelo.resumen_ejecutivo(datos, hoy=hoy, **filtros)

    sub_md_pend, sub_md_tot = _subtareas_status_totales(status, res["productos"])
    sub_pend = res["subtareas_pendientes"] + sub_md_pend
    sub_tot = res["subtareas_total"] + sub_md_tot

    gen = status.generado if status else datos.get("ultima_migracion", {}).get("generado_status")
    hero(
        "Dashboard Ejecutivo",
        f"{res['total_productos']} productos en vista · {res['productos_activos']} activos",
        gen,
        resaltar="— PM & Engineering",
        eyebrow="Control integral del portafolio",
        lado=tema.stat_lateral(
            "Bloqueos y retrasos",
            f"{len(res['productos_bloqueados'])} bloq. · {len(res['productos_retrasados'])} retr.",
            f"Almacén: {snap.origen_almacen.replace('_', ' ')}",
        ),
    )

    total_t = len(res["tareas"])
    t_comp = res["tareas_por_estado"].get("Completada", 0)
    t_bloq = res["tareas_por_estado"].get("Bloqueada", 0)
    tema.kpis(
        [
            kpi(
                "Productos activos",
                res["productos_activos"],
                "inventory_2",
                ACCENT,
                sub=f"de <b>{res['total_productos']}</b> productos",
                anillo_pct=(res["productos_activos"] / res["total_productos"] * 100)
                if res["total_productos"]
                else 0,
            ),
            kpi(
                "Tareas operativas",
                total_t,
                "task_alt",
                ACCENT_3,
                sub=f"<b>{t_comp}</b> completadas · <b>{t_bloq}</b> bloqueadas",
            ),
            kpi(
                "Subtareas pendientes",
                sub_pend,
                "checklist",
                ACCENT_2,
                sub=f"de <b>{sub_tot}</b> totales (PM + status.md)",
            ),
            kpi(
                "Entregables",
                res["entregables_aprobados"],
                "verified",
                "#10b981",
                sub=f"aprobados · <b>{res['entregables_pendientes']}</b> pendientes",
            ),
            kpi(
                "Pull Requests",
                res["prs_abiertos"],
                "merge_type",
                "#0891b2",
                sub=f"abiertos · <b>{res['prs_pendientes_revision']}</b> por revisar",
            ),
        ]
    )

    tema.kpis(
        [
            kpi(
                "Decisiones pendientes",
                res["decisiones_pendientes"],
                "gavel",
                TONOS["alerta" if res["decisiones_pendientes"] else "ok"][0],
                sub=f"de <b>{res['decisiones_total']}</b> registradas",
            ),
            kpi(
                "Cambios de alcance",
                res["alcance_pendientes"],
                "tune",
                TONOS["alerta" if res["alcance_pendientes"] else "info"][0],
                sub=f"pendientes · <b>{res['alcance_total']}</b> totales",
            ),
            kpi(
                "Cambios UX / UI",
                res["ux_pendientes"],
                "palette",
                ACCENT_2,
                sub=f"en revisión · <b>{res['ux_total']}</b> totales",
            ),
            kpi(
                "Productos bloqueados",
                len(res["productos_bloqueados"]),
                "block",
                TONOS["critico" if res["productos_bloqueados"] else "ok"][0],
                sub="requieren desbloqueo" if res["productos_bloqueados"] else "sin bloqueos",
            ),
            kpi(
                "Con retraso",
                len(res["productos_retrasados"]),
                "event_busy",
                TONOS["critico" if res["productos_retrasados"] else "ok"][0],
                sub="fechas vencidas" if res["productos_retrasados"] else "en fecha",
            ),
        ]
    )

    # Gráficos comparativos
    c_izq, c_der = st.columns([3, 2], gap="medium")
    with c_izq:
        tema.seccion(
            "Avance planificado vs real",
            "Comparación basada únicamente en fechas reales registradas",
            "monitoring",
        )
        _grafico_plan_vs_real(res["filas_productos"])
    with c_der:
        tema.seccion(
            "Tareas por estado",
            "Flujo operativo con transiciones controladas",
            "stacked_bar_chart",
        )
        _grafico_tareas_estado(
            res["tareas_por_estado"],
            datos.get("config_workflow", {}).get("estados_tarea", pm_modelo.ESTADOS_TAREA_DEFECTO),
        )

    # Alertas de gobernanza y trazabilidad
    tema.seccion("Alertas de trazabilidad y retrasos", "Detección automática de brechas", "policy")
    a1, a2 = st.columns(2, gap="medium")
    with a1:
        filas_bloq = [
            f'<div class="sx-row"><div class="l1"><span class="p">{tema.esc(p["id"])} · {tema.esc(p["nombre"])}</span>'
            f'{tema.tag(p.get("estado", "Bloqueado"), "#dc2626")}</div>'
            f'<div class="c">{tema.esc(p.get("motivo_bloqueo") or p.get("ultimo_comentario") or pm_modelo.PENDIENTE)}</div></div>'
            for p in res["productos_bloqueados"]
        ]
        st.html(
            tema.tarjeta(
                "Productos bloqueados",
                filas_bloq,
                "critico",
                vacio="Ningún producto bloqueado",
                ic="block",
            )
        )
    with a2:
        filas_ret = [
            f'<div class="sx-row"><div class="l1"><span class="p">{tema.esc(p["id"])} · {tema.esc(p["nombre"])}</span>'
            f'<span class="x">{tema.tag(f"{dias} días de retraso", "#dc2626")}</span></div>'
            f'<div class="c">Responsable: {tema.esc(nombre_persona(p.get("responsable_principal", "")))} · Fin: {tema.esc(p.get("fecha_fin", pm_modelo.PENDIENTE))}</div></div>'
            for p, dias in res["productos_retrasados"]
        ]
        st.html(
            tema.tarjeta(
                "Productos y tareas con retraso",
                filas_ret,
                "critico",
                vacio="Sin retrasos respecto a fechas comprometidas",
                ic="schedule",
            )
        )

    g1, g2 = st.columns(2, gap="medium")
    with g1:
        filas_pr_sin = [
            f'<div class="sx-row"><div class="l1"><span class="p">{tema.esc(pr["id"])} · {tema.esc(pr["titulo"])}</span>'
            f'{tema.tag(pr.get("estado", "Abierto"), "#d97706")}</div>'
            f'<div class="c">{tema.esc(pr.get("proveedor", ""))} · {tema.esc(pr.get("repositorio", ""))}</div></div>'
            for pr in res["prs_sin_tarea"]
        ]
        st.html(
            tema.tarjeta(
                "PRs sin tarea relacionada",
                filas_pr_sin,
                "alerta",
                vacio="Todos los PRs están vinculados a una tarea",
                ic="link_off",
            )
        )
    with g2:
        filas_t_sin = [
            f'<div class="sx-row"><div class="l1"><span class="p">{tema.esc(t["id"])} · {tema.esc(t["nombre"])}</span>'
            f'{tema.tag(t.get("estado", "Pendiente"), "#2563eb")}</div>'
            f'<div class="c">Producto: {tema.esc(t.get("producto_id"))} · Responsable: {tema.esc(t.get("responsable"))}</div></div>'
            for t in res["tareas_desarrollo_sin_pr"]
        ]
        st.html(
            tema.tarjeta(
                "Tareas de desarrollo sin PR asociado",
                filas_t_sin,
                "alerta",
                vacio="Todas las tareas de desarrollo tienen PR asociado",
                ic="code_off",
            )
        )

    # Capacidad de desarrolladores (reutiliza componente existente sin duplicar)
    if status is not None and not status.capacidad.empty:
        tema.seccion(
            "Capacidad de desarrolladores",
            "Carga activa frente al cupo definido en el portafolio",
            "groups",
        )
        pan = status_ia.panorama_capacidad(status)
        if not pan.empty:
            equipo.grafico_carga(pan)

    # Matriz ejecutiva y salto a Ficha de Producto
    tema.seccion(
        "Portafolio de productos y acceso directo a ficha",
        "Selecciona un producto para inspeccionar sus 11 dimensiones de trazabilidad",
        "folder_open",
    )
    if res["filas_productos"]:
        df_mat = pd.DataFrame(res["filas_productos"]).copy()
        df_mat["Responsable"] = df_mat["Responsable"].map(nombre_persona)
        st.dataframe(
            df_mat[
                [
                    "ID",
                    "Producto",
                    "Responsable",
                    "Estado",
                    "Avance reportado",
                    "Avance planificado",
                    "Tareas",
                    "Tareas pendientes",
                    "PRs abiertos",
                    "Entregables pendientes",
                    "Retraso (días)",
                ]
            ].style.map(
                lambda e: f"color: {ESTADO_COLOR.get(e, '#191919')}; font-weight: 600",
                subset=["Estado"],
            ),
            column_config={
                "ID": st.column_config.TextColumn(pinned=True),
                "Avance reportado": st.column_config.ProgressColumn(format="%d%%", min_value=0, max_value=100),
                "Avance planificado": st.column_config.NumberColumn("Planificado (%)", format="%d%%"),
            },
            hide_index=True,
            width="stretch",
        )

        opciones = {p["id"]: f"{p['id']} — {p['nombre']} ({p['estado']})" for p in res["productos"]}
        col_sel, col_btn = st.columns([3, 1], vertical_alignment="bottom")
        prod_sel = col_sel.selectbox(
            "Ir a la ficha integral del producto",
            list(opciones.keys()),
            format_func=lambda k: opciones[k],
            key="de_ir_prod",
        )
        if col_btn.button("Abrir Ficha de Producto", type="primary", icon=":material/open_in_new:", width="stretch"):
            pm_ui.ir_a_ficha_producto(prod_sel)
