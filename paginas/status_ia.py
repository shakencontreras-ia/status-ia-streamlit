"""Status IA: tablero del status.md del portafolio (equipo Producto IA).

El status.md se sube desde la barra lateral, protegido con la clave de administrador
(ADMIN_PASSWORD en secrets de Streamlit o STATUS_IA_PASSWORD en el entorno). Los desarrolladores
actualizan avance, estado, fechas y comentario de sus productos con la clave de equipo
(TEAM_PASSWORD); esas actualizaciones se superponen al status.md (ver pm_actualizaciones.py).
"""

from __future__ import annotations

import hmac
import logging
import os
import re

import pandas as pd
import streamlit as st

import status_ia
from status_ia import AREA_ESTADO_COLOR, ESTADO_COLOR, StatusIA, pct
from paginas import subtareas_ui, tema
from paginas.tema import (
    ACCENT, ACCENT_2, ACCENT_3, TONOS, anillo, avatar, barra, esc, hero, kpi, panel_salud, tag,
    tarjeta,
)


_log = logging.getLogger(__name__)


# ---------- carga ----------
@st.cache_data(show_spinner=False)
def _parse_cache(texto: str, esquema: tuple) -> StatusIA:
    return status_ia.parse(texto)


def _parse(texto: str) -> StatusIA:
    """status.md → StatusIA, con caché; nunca devuelve un objeto de una versión anterior.

    Streamlit Cloud recarga el código sin reiniciar el proceso y st.cache_data conserva lo
    calculado antes: el esquema va en la clave y, por si acaso, se valida el resultado.
    """
    status = _parse_cache(texto, status_ia.ESQUEMA)
    if not status_ia.vigente(status):
        _parse_cache.clear()
        status = status_ia.parse(texto)
    return status


def parse_efectivo(texto: str) -> StatusIA:
    """status.md → StatusIA con las actualizaciones de desarrolladores (clave de equipo) aplicadas."""
    status = _parse(texto)
    try:
        import pm_ui

        return pm_ui.aplicar_actualizaciones(status)
    except Exception:
        _log.exception("No se pudieron aplicar las actualizaciones del equipo al status.md")
        return status


def _password() -> str:
    try:
        clave = str(st.secrets.get("ADMIN_PASSWORD", "") or "")
    except Exception:  # sin secrets.toml
        clave = ""
    return clave or os.environ.get("ADMIN_PASSWORD", "") or os.environ.get("STATUS_IA_PASSWORD", "")


def panel_carga() -> None:
    """Barra lateral: publicar un status.md nuevo."""
    with st.sidebar.expander(":material/upload: Cargar status.md", expanded=not status_ia.cargar()):
        clave = _password()
        if not clave:
            st.warning("Falta ADMIN_PASSWORD (clave de administrador) en los secrets de la app.")
            return
        st.caption(
            "Solo el administrador publica un status.md completo. Para actualizar tus productos "
            "usa **Actualizar mis productos** con la clave de equipo."
        )
        pwd = st.text_input("Clave de administrador", type="password", key="sia_pwd")
        archivo = st.file_uploader("status.md del portafolio", type=["md"], key="sia_up")
        if st.button("Publicar", type="primary", width="stretch", disabled=archivo is None):
            if archivo is None:
                return
            if not hmac.compare_digest(pwd.encode(), clave.encode()):
                st.error("Clave de administrador incorrecta.")
                return
            texto = archivo.getvalue().decode("utf-8", errors="replace")
            if not status_ia.es_status(texto):
                st.error("No parece un status.md del portafolio (falta 'Generado:').")
                return
            status_ia.guardar(texto)
            try:
                import pm_ui

                pm_ui.sincronizar_status_en_almacen(_parse(texto), actor="Admin (carga status.md)")
            except Exception:
                _log.exception("Falló la sincronización del status.md con el portafolio PM")
                st.session_state["sia_sync_aviso"] = (
                    "El status.md se cargó, pero no se pudo sincronizar con el almacén durable del "
                    "portafolio PM. Revisa GITHUB_TOKEN y vuelve a publicarlo."
                )
            st.rerun()


def status_actual() -> StatusIA | None:
    """Muestra el panel de carga y devuelve el status publicado (o None)."""
    panel_carga()
    try:
        import pm_ui

        pm_ui.panel_acceso_pm("sia_auth", en_sidebar=True)
    except Exception:
        _log.exception("No se pudo mostrar la sesión PM")
    subtareas_ui.ayuda_sidebar()
    aviso = st.session_state.pop("sia_sync_aviso", "")
    if aviso:
        st.warning(aviso, icon=":material/warning:")
    texto = status_ia.cargar()
    if not texto:
        subtareas_ui.descargas_sidebar("", None)
        st.info(
            "Aún no hay status cargado. En el portafolio pulsa **⤓ status.md** y súbelo desde "
            "**Cargar status.md** en la barra lateral.",
            icon=":material/info:",
        )
        return None
    status = parse_efectivo(texto)
    tema.registrar_personas(list(status.detalle))
    subtareas_ui.descargas_sidebar(texto, status)
    return status


def filtros(status: StatusIA, contenedor=None) -> tuple[list[str], list[str], str]:
    """Filtros de la barra lateral (en `contenedor` para que queden arriba de la carga)."""
    todas = status.productos()
    with contenedor if contenedor is not None else st.sidebar:
        st.html('<div class="sx-side-t">Filtros</div>')
        devs = st.multiselect(
            "Desarrollador", list(status.detalle), format_func=nombre, placeholder="Todos",
            key="sia_dev",
        )
        estados = [e for e in ESTADO_COLOR if not todas.empty and e in set(todas["Estado"])]
        est = st.multiselect("Estado", estados, placeholder="Todos", key="sia_est")
        txt = st.text_input("Buscar producto", placeholder="Ej. Gemini", key="sia_txt",
                            icon=":material/search:")
    return devs, est, txt


def nombre(dev: str) -> str:
    """CARLOS JIMENEZ → Carlos Jimenez (solo para mostrar)."""
    return dev.title() if dev.isupper() else dev


def filtrar(df: pd.DataFrame, devs: list[str], est: list[str], txt: str) -> pd.DataFrame:
    if df.empty:
        return df
    if devs:
        df = df[df["Desarrollador"].isin(devs)]
    if est:
        df = df[df["Estado"].isin(est)]
    if txt:
        df = df[df["Producto"].str.contains(txt, case=False, na=False, regex=False)]
    return df


def _cifras(status: StatusIA) -> dict[str, object]:
    prod = status.resumen_valor("Productos asignados")
    activos = re.search(r"activos:\s*(\d+)", prod)
    terminados = re.search(r"terminados:\s*(\d+)", prod)
    total = prod.split(" ")[0] if prod != "—" else "—"
    return {
        "total": total,
        "activos": int(activos.group(1)) if activos else None,
        "terminados": int(terminados.group(1)) if terminados else None,
        "avance": status.resumen_valor("Avance medio"),
        "devs": status.resumen_valor("Desarrolladores"),
        "alertas": sum(len(v) for v in status.atencion.values()),
    }


def kpis(status: StatusIA) -> None:
    c = _cifras(status)
    total = int(c["total"]) if str(c["total"]).isdigit() else 0
    activos, terminados, alertas = c["activos"], c["terminados"], c["alertas"]
    libres = 0
    if not status.capacidad.empty:
        libres = int((status.capacidad["Disponible"].map(pct) > 0).sum())
    avance = pct(c["avance"]) if c["avance"] != "—" else None
    color_alerta = TONOS["critico" if alertas else "ok"][0]
    tema.kpis([
        kpi("Desarrolladores", c["devs"], "groups", ACCENT,
            sub=f"<b>{libres}</b> con capacidad libre" if libres else "sin capacidad libre"),
        kpi("Productos", c["total"], "inventory_2", ACCENT_3,
            sub="asignados al equipo",
            ayuda="Productos asignados (uno compartido cuenta por persona)."),
        kpi("Activos", activos if activos is not None else "—", "bolt", ACCENT_2,
            sub=f"<b>{terminados}</b> en producción" if terminados is not None else "",
            anillo_pct=activos / total * 100 if activos is not None and total else None),
        kpi("Avance medio", c["avance"], "trending_up", "#10b981",
            sub="promedio del portafolio", anillo_pct=avance),
        kpi("Alertas", alertas, "notifications_active", color_alerta,
            sub="<b>requieren atención</b>" if alertas else "<b>todo en orden</b>"),
    ])


def _plural_es(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def seccion_areas_html(status: StatusIA) -> str:
    """HTML de la sección opcional 'Qué estamos haciendo, por área'."""
    areas = getattr(status, "areas", None) or []
    if not areas:
        return ""
    leyenda = "".join(
        f'<span class="sx-areas-leg-i">'
        f'<span class="sx-area-dot" style="--c:{color}"></span>{esc(estado)}'
        f"</span>"
        for estado, color in AREA_ESTADO_COLOR.items()
    )
    tarjetas = []
    for area in areas:
        sub = " · ".join([
            _plural_es(area.total, "iniciativa", "iniciativas"),
            _plural_es(area.activas, "activa", "activas"),
            _plural_es(area.cerradas, "cerrada", "cerradas"),
        ])
        chips = "".join(
            f'<span class="sx-area-chip" title="{esc(ini.estado)}">'
            f'<span class="sx-area-dot" style="--c:{AREA_ESTADO_COLOR.get(ini.estado, "#94a3b8")}"></span>'
            f"{esc(ini.nombre)}</span>"
            for ini in area.iniciativas
        )
        tarjetas.append(
            f'<div class="sx-area-card">'
            f'<div class="sx-area-t">{esc(area.nombre)}</div>'
            f'<div class="sx-area-s">{esc(sub)}</div>'
            f'<div class="sx-area-chips">{chips}</div>'
            f"</div>"
        )
    return (
        f'<section class="sx-areas-wrap">'
        f'<div class="sx-areas-hdr">'
        f'<div class="sx-areas-eyebrow">Qué estamos haciendo, por área</div>'
        f'<div class="sx-areas-leg">{leyenda}</div>'
        f"</div>"
        f'<div class="sx-areas-grid">{"".join(tarjetas)}</div>'
        f"</section>"
    )


def _areas(status: StatusIA) -> None:
    html_ = seccion_areas_html(status)
    if html_:
        st.html(html_)


# ---------- vista ----------
def _por_estado(status: StatusIA) -> dict[str, int]:
    por_estado = status.resumen_valor("Por estado")
    if por_estado == "—":
        return {}
    conteo = {re.sub(r"\s+\d+$", "", p.strip()): pct(p.split()[-1]) for p in por_estado.split("·")}
    orden = [*ESTADO_COLOR, *[e for e in conteo if e not in ESTADO_COLOR]]
    return {e: conteo[e] for e in orden if e in conteo}


def _chips(status: StatusIA) -> None:
    conteo = _por_estado(status)
    if not conteo:
        return
    st.html(tema.pipeline(conteo, ESTADO_COLOR, "Pipeline del portafolio",
                          f"{sum(conteo.values())} asignaciones por estado"))


_ITEM = re.compile(r"^\*\*(.+?)\*\*\s+—\s+(.*)$")
_FECHA_COM = re.compile(r"^(\d{4}-\d{2}-\d{2}):\s*")


def _fila(item: str) -> str:
    """Convierte una viñeta del status.md en una fila: producto, persona, estado, avance, nota."""
    m = _ITEM.match(item)
    if not m:
        return f'<div class="sx-row"><div class="c">{esc(item)}</div></div>'
    titulo, resto = m.groups()
    partes = [x.strip() for x in resto.split(" · ")]
    dev, estado, avance, extra, comentario = partes[0], "", None, [], ""
    for i, parte in enumerate(partes[1:], start=1):
        if parte in ESTADO_COLOR:
            estado = parte
        elif re.fullmatch(r"\d+%", parte):
            avance = int(parte[:-1])
        elif parte.startswith("Último comentario:"):
            fin = next((k for k in range(i + 1, len(partes))
                        if re.match(r"(vencido hace|faltan) ", partes[k])), len(partes))
            comentario = " · ".join([parte.split(":", 1)[1].strip(), *partes[i + 1:fin]])
            extra += partes[fin:]
            break
        else:
            extra.append(parte)
    if not estado and "productos activos" in dev:  # "4 productos activos / cupo 3"
        return (f'<div class="sx-row"><div class="l1">{avatar(titulo)}'
                f'<span class="p">{esc(nombre(titulo))}</span>'
                f'<span class="x">{tag(dev, "#dc2626")}</span></div></div>')
    color = ESTADO_COLOR.get(estado, "#475569")
    lado = []
    for e in extra:
        if e.startswith(("vencido", "faltan")):
            lado.append(tag(e, "#dc2626" if e.startswith("vencido") else "#d97706"))
        else:
            lado.append(f"<span>{esc(e)}</span>")
    if avance is not None:
        lado.append(f"{barra(avance, color)}<span>{avance}%</span>")
    fecha = _FECHA_COM.match(comentario)
    com = (f"<time>{esc(fecha.group(1))}</time> · {esc(comentario[fecha.end():])}"
           if fecha else esc(comentario))
    return (
        f'<div class="sx-row"><div class="l1"><span class="p">{esc(titulo)}</span>'
        f'<span class="d">{avatar(dev)}{esc(nombre(dev))}</span>{tag(estado, color) if estado else ""}'
        f'<span class="x">{"".join(lado)}</span></div>'
        + (f'<div class="c">{com}</div>' if comentario else "")
        + "</div>"
    )


_TONO = {
    "Bloqueados": ("critico", "block"),
    "Fechas vencidas": ("critico", "event_busy"),
    "Vencen en": ("alerta", "schedule"),
    "Desarrolladores sobre su cupo": ("alerta", "group"),
}


def _atencion(status: StatusIA) -> None:
    _chips(status)
    con, vacias = [], []
    for titulo, items in status.atencion.items():
        limpio = re.sub(r"\s*\(\d+\)$", "", titulo)
        tono, ic = next((v for k, v in _TONO.items() if limpio.startswith(k)), ("alerta", "flag"))
        if items:
            con.append(tarjeta(limpio, [_fila(i) for i in items], tono, ic=ic))
        else:
            vacias.append(limpio)
    if con:
        cols = st.columns(2 if len(con) > 1 else 1, gap="medium")
        for i, html_ in enumerate(con):
            with cols[i % len(cols)]:
                st.html(html_)
    st.html(tema.sin_pendientes(vacias))
    st.html(
        tarjeta("Producción y QA", [_fila(i) for i in status.prodqa], "info",
                vacio="Nada en QA ni en producción", ic="rocket_launch",
                subtitulo="Lo que está saliendo o ya salió")
    )


def _celda_fechas(r: pd.Series) -> str:
    partes = []
    ini, fin, pru = (str(r.get(k, "") or "—") for k in ("Inicio", "Fin", "Pruebas"))
    if ini != "—" or fin != "—":
        partes.append(f"{esc(ini)} → {esc(fin)}")
    if pru not in ("—", ""):
        partes.append(f"QA: {esc(pru)}")
    return "<br>".join(partes) or "Sin fechas"


def _aviso_huerfanas(huerfanas: dict) -> str:
    nombres = ", ".join(f"«{esc(n)}»" for n in huerfanas)
    return (f'<div class="sx-aus" style="margin:.6rem 1.1rem 0">{tema.icono("warning")}'
            f"Subtareas de productos que no están en la tabla (revisa el nombre en el status.md): "
            f"{nombres}</div>")


def _panel_persona(dev: str, d: status_ia.Desarrollador, t: pd.DataFrame,
                   cap: dict | None, subs: dict | None = None) -> str:
    prom = round(d.tabla["Avance"].map(pct).mean())
    bloq = int((d.tabla["Estado"] == "Bloqueado").sum())
    stats = [f"<div><b>{len(d.tabla)}</b>productos</div>"]
    if cap:
        color = tema.CARGA_COLOR.get(cap["Carga"], ACCENT)
        stats.append(f'<div><b style="color:{color}">{cap["Activos"]}/{cap["Cupo"]}</b>activos / cupo</div>')
    if bloq:
        stats.append(f'<div><b style="color:#dc2626">{bloq}</b>bloqueado{"s" if bloq > 1 else ""}</div>')
    stats.append(f"<div>{anillo(prom, ACCENT)}</div>")
    filas = ['<div class="sx-prod hd"><span>Producto</span><span>Estado</span><span>Avance</span>'
             '<span>Fechas</span><span>Último comentario</span></div>']
    subs = subs or {}
    for _, r in t.iterrows():
        color = ESTADO_COLOR.get(r["Estado"], "#475569")
        com = str(r.get("Último comentario", "") or "")
        fecha = _FECHA_COM.match(com)
        com_html = (f"<time>{esc(fecha.group(1))}</time> · {esc(com[fecha.end():])}"
                    if fecha else esc(com))
        filas.append(tema.producto_con_subtareas(
            f'<div class="sx-prod"><span class="p">{esc(r["Producto"])}</span>'
            f'<span>{tag(r["Estado"], color)}</span>'
            f'<span class="a">{barra(r["Avance"], color)}{r["Avance"]}%</span>'
            f'<span class="fx">{_celda_fechas(r)}</span>'
            f'<span class="cm" title="{esc(com)}">{com_html}</span></div>',
            subs.get(r["Producto"], []),
        ))
    aus = (f'<div class="sx-aus" style="margin:.6rem 1.1rem 0">{tema.icono("event_busy")}'
           f"Ausencias: {esc(d.ausencias)}</div>" if d.ausencias else "")
    huerfanas = getattr(d, "subtareas_huerfanas", None)
    if huerfanas:
        aus += _aviso_huerfanas(huerfanas)
    return (
        f'<div class="sx-panel"><div class="sx-panel-h"><div class="who">{avatar(dev, grande=True)}'
        f'<div><div class="n">{esc(nombre(dev))}</div><div class="r">{esc(d.desc)}</div></div></div>'
        f'<div class="st">{"".join(stats)}</div></div>{aus}{"".join(filas)}</div>'
    )


def _detalle(status: StatusIA, devs: list[str], est: list[str], txt: str) -> None:
    pan = status_ia.panorama_capacidad(status)
    caps = {r["Desarrollador"]: r for r in pan.to_dict("records")} if not pan.empty else {}
    paneles = []
    subs = subtareas_ui.fusionadas(status)
    for dev, d in status.detalle.items():
        if d.tabla.empty or (devs and dev not in devs):
            continue
        t = filtrar(d.tabla.assign(Desarrollador=dev), [], est, txt).drop(columns="Desarrollador")
        if t.empty:
            continue
        t = t.assign(Avance=t["Avance"].map(pct))
        paneles.append(_panel_persona(dev, d, t, caps.get(dev), subs.get(dev)))
    if not paneles:
        st.caption("Ningún producto coincide con los filtros.")
    else:
        st.html("".join(paneles))
    try:
        from paginas import actualizar_status

        actualizar_status.formulario(status, key="sia")
    except Exception:
        _log.exception("Falló el formulario de actualización de productos")
        st.caption(":material/error: No se pudo mostrar el formulario de actualización.")
    subtareas_ui.gestor(status, key="sia")
    try:
        import pm_ui

        pm_ui.widget_ir_a_ficha(status, key="sia_fp")
    except Exception:
        pass


def _capacidad(status: StatusIA) -> None:
    from paginas import equipo  # import local solo para widgets de gráficos de equipo

    df = status_ia.panorama_capacidad(status)
    if df.empty:
        st.caption("El status.md no trae la sección de Capacidad.")
        return
    if status.capacidad_nota:
        st.success(status.capacidad_nota, icon=":material/person_add:")
    equipo.tarjetas(status, df)
    tema.seccion("Carga frente a cupo", "Productos activos de cada persona contra su cupo",
                 "stacked_bar_chart")
    equipo.grafico_carga(df)
    with st.expander(":material/table: Ver tabla de capacidad"):
        equipo.tabla_capacidad(df, columnas=["Desarrollador", "Productos", "Activos", "Cupo",
                                             "Disponible", "Avance medio", "Carga"])


def render() -> None:
    filtros_slot = st.sidebar.container()
    cabecera = st.container()
    status = status_actual()
    if status is None:
        with cabecera:
            hero("Status IA", "Status del portafolio de productos IA",
                 resaltar="— Equipo Producto IA")
        return
    c = _cifras(status)
    s = status_ia.salud(status)
    resumen = " · ".join(
        x for x in [
            f"{c['total']} productos" if c["total"] != "—" else "",
            f"{c['activos']} activos" if c["activos"] is not None else "",
            f"avance medio {c['avance']}" if c["avance"] != "—" else "",
        ] if x
    )
    with cabecera:
        hero("Status IA", resumen, status.generado, resaltar="— Equipo Producto IA",
             eyebrow="Portafolio de productos IA",
             lado=panel_salud(s.nivel, s.titulo, s.resumen, s.senales))
    devs, est, txt = filtros(status, filtros_slot)
    kpis(status)
    _areas(status)
    alertas = c["alertas"]
    tab_res, tab_det, tab_cap = st.tabs(
        [
            f":material/warning: Requiere atención ({alertas})",
            ":material/list: Detalle por desarrollador",
            ":material/groups: Capacidad",
        ]
    )
    with tab_res:
        _atencion(status)
    with tab_det:
        _detalle(status, devs, est, txt)
    with tab_cap:
        _capacidad(status)
