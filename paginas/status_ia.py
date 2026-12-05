"""Status IA: tablero del status.md del portafolio (equipo Producto IA).

El status.md se sube desde la barra lateral, protegido con contraseña
(ADMIN_PASSWORD en secrets de Streamlit o STATUS_IA_PASSWORD en el entorno).
"""

from __future__ import annotations

import hmac
import os
import re

import pandas as pd
import streamlit as st

import status_ia
from status_ia import ESTADO_COLOR, StatusIA, pct
from paginas.tema import barra, encabezado, esc, tarjeta, tag


# ---------- carga ----------
@st.cache_data(show_spinner=False)
def _parse(texto: str) -> StatusIA:
    return status_ia.parse(texto)


def _password() -> str:
    try:
        clave = str(st.secrets.get("ADMIN_PASSWORD", "") or "")
    except Exception:  # sin secrets.toml
        clave = ""
    return clave or os.environ.get("STATUS_IA_PASSWORD", "")


def panel_carga() -> None:
    """Barra lateral: publicar un status.md nuevo."""
    with st.sidebar.expander(":material/upload: Cargar status.md", expanded=not status_ia.cargar()):
        clave = _password()
        if not clave:
            st.warning("Falta ADMIN_PASSWORD en los secrets de la app.")
            return
        pwd = st.text_input("Contraseña", type="password", key="sia_pwd")
        archivo = st.file_uploader("status.md del portafolio", type=["md"], key="sia_up")
        if st.button("Publicar", type="primary", width="stretch", disabled=archivo is None):
            if archivo is None:
                return
            if not hmac.compare_digest(pwd.encode(), clave.encode()):
                st.error("Contraseña incorrecta.")
                return
            texto = archivo.getvalue().decode("utf-8", errors="replace")
            if not status_ia.es_status(texto):
                st.error("No parece un status.md del portafolio (falta 'Generado:').")
                return
            status_ia.guardar(texto)
            st.rerun()


def status_actual() -> StatusIA | None:
    """Muestra el panel de carga y devuelve el status publicado (o None)."""
    panel_carga()
    texto = status_ia.cargar()
    if not texto:
        st.info(
            "Aún no hay status cargado. En el portafolio pulsa **⤓ status.md** y súbelo desde "
            "**Cargar status.md** en la barra lateral.",
            icon=":material/info:",
        )
        return None
    return _parse(texto)


def filtros(status: StatusIA, contenedor=None) -> tuple[list[str], list[str], str]:
    """Filtros de la barra lateral (en `contenedor` para que queden arriba de la carga)."""
    todas = status.productos()
    with contenedor if contenedor is not None else st.sidebar:
        st.markdown("**Filtros**")
        devs = st.multiselect(
            "Desarrollador", list(status.detalle), format_func=nombre, placeholder="Todos",
            key="sia_dev",
        )
        estados = [e for e in ESTADO_COLOR if not todas.empty and e in set(todas["Estado"])]
        est = st.multiselect("Estado", estados, placeholder="Todos", key="sia_est")
        txt = st.text_input("Buscar producto", placeholder="Ej. Gemini", key="sia_txt")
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


def kpis(status: StatusIA) -> None:
    prod = status.resumen_valor("Productos asignados")
    total = prod.split(" ")[0] if prod != "—" else "—"
    activos = re.search(r"activos:\s*(\d+)", prod)
    terminados = re.search(r"terminados:\s*(\d+)", prod)
    alertas = sum(len(v) for v in status.atencion.values())
    cols = st.columns(5)
    cols[0].metric("Desarrolladores", status.resumen_valor("Desarrolladores"), border=True)
    cols[1].metric("Productos", total, border=True,
                   help="Productos asignados (uno compartido cuenta por persona).")
    cols[2].metric("Activos", activos.group(1) if activos else "—", border=True,
                   delta=f"{terminados.group(1)} en producción" if terminados else None,
                   delta_color="off", delta_arrow="off")
    cols[3].metric("Avance medio", status.resumen_valor("Avance medio"), border=True)
    cols[4].metric("Alertas", alertas, border=True,
                   delta="requieren atención" if alertas else "todo en orden",
                   delta_color="inverse" if alertas else "normal",
                   delta_arrow="off")


# ---------- vista ----------
def _chips(status: StatusIA) -> None:
    por_estado = status.resumen_valor("Por estado")
    if por_estado == "—":
        return
    conteo = {re.sub(r"\s+\d+$", "", p.strip()): pct(p.split()[-1]) for p in por_estado.split("·")}
    chips = []
    for estado in [*ESTADO_COLOR, *[e for e in conteo if e not in ESTADO_COLOR]]:
        if estado not in conteo:
            continue
        c = ESTADO_COLOR.get(estado, "#475569")
        chips.append(
            f'<span class="sia-chip" style="color:{c};border-color:{c}55;background:{c}12">'
            f"{esc(estado)}<b>{conteo[estado]}</b></span>"
        )
    st.markdown(f'<div class="sia-chips">{"".join(chips)}</div>', unsafe_allow_html=True)


_ITEM = re.compile(r"^\*\*(.+?)\*\*\s+—\s+(.*)$")
_FECHA_COM = re.compile(r"^(\d{4}-\d{2}-\d{2}):\s*")


def _fila(item: str) -> str:
    """Convierte una viñeta del status.md en una fila: producto, persona, estado, avance, nota."""
    m = _ITEM.match(item)
    if not m:
        return f'<div class="sia-row"><div class="c">{esc(item)}</div></div>'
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
        return (f'<div class="sia-row"><div class="l1"><span class="p">{esc(nombre(titulo))}</span>'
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
        f'<div class="sia-row"><div class="l1"><span class="p">{esc(titulo)}</span>'
        f'<span class="d">{esc(nombre(dev))}</span>{tag(estado, color) if estado else ""}'
        f'<span class="x">{"".join(lado)}</span></div>'
        + (f'<div class="c">{com}</div>' if comentario else "")
        + "</div>"
    )


_TONO = {
    "Bloqueados": "critico",
    "Fechas vencidas": "critico",
    "Vencen en": "alerta",
    "Desarrolladores sobre su cupo": "alerta",
}


def _atencion(status: StatusIA) -> None:
    _chips(status)
    tarjetas = []
    for titulo, items in status.atencion.items():
        limpio = re.sub(r"\s*\(\d+\)$", "", titulo)
        tono = next((t for k, t in _TONO.items() if limpio.startswith(k)), "alerta")
        tarjetas.append(tarjeta(limpio, [_fila(i) for i in items], tono))
    # Lo que tiene pendientes primero; las tarjetas vacías al final.
    tarjetas.sort(key=lambda html_: "sia-vacio" in html_)
    cols = st.columns(2, gap="medium")
    for i, html_ in enumerate(tarjetas):
        cols[i % 2].markdown(html_, unsafe_allow_html=True)
    st.markdown(
        tarjeta("Producción y QA", [_fila(i) for i in status.prodqa], "info",
                vacio="Nada en QA ni en producción"),
        unsafe_allow_html=True,
    )


def _detalle(status: StatusIA, devs: list[str], est: list[str], txt: str) -> None:
    hay = False
    for dev, d in status.detalle.items():
        if d.tabla.empty or (devs and dev not in devs):
            continue
        t = filtrar(d.tabla.assign(Desarrollador=dev), [], est, txt).drop(columns="Desarrollador")
        if t.empty:
            continue
        hay = True
        t = t.assign(Avance=t["Avance"].map(pct))
        prom = round(d.tabla["Avance"].map(pct).mean())
        bloq = int((d.tabla["Estado"] == "Bloqueado").sum())
        aviso = f" · :red[{bloq} bloqueado{'s' if bloq > 1 else ''}]" if bloq else ""
        with st.expander(
            f"**{nombre(dev)}** · {len(d.tabla)} productos · {prom}% promedio{aviso}",
            expanded=bool(devs or est or txt),
        ):
            if d.desc:
                st.caption(d.desc)
            if d.ausencias:
                st.info(f"Ausencias: {d.ausencias}", icon=":material/event_busy:")
            st.dataframe(
                t.style.map(
                    lambda e: f"color: {ESTADO_COLOR.get(e, '#191919')}; font-weight: 600",
                    subset=["Estado"],
                ),
                hide_index=True,
                width="stretch",
                column_config={
                    "Avance": st.column_config.ProgressColumn(
                        "Avance", min_value=0, max_value=100, format="%d%%"
                    ),
                    "Último comentario": st.column_config.TextColumn(width="large"),
                },
            )
    if not hay:
        st.caption("Ningún producto coincide con los filtros.")


def _capacidad(status: StatusIA) -> None:
    from paginas import equipo  # import local: equipo importa este módulo

    df = equipo._panorama(status)
    if df.empty:
        st.caption("El status.md no trae la sección de Capacidad.")
        return
    if status.capacidad_nota:
        st.success(status.capacidad_nota, icon=":material/person_add:")
    st.altair_chart(equipo._grafico_carga(df.assign(Desarrollador=df["Desarrollador"].map(nombre))),
                    width="stretch")
    st.dataframe(
        df.assign(Desarrollador=df["Desarrollador"].map(nombre))[
            ["Desarrollador", "Productos", "Activos", "Cupo", "Disponible", "Avance medio",
             "Carga"]
        ].style.map(
            lambda v: {"Sobre cupo": "color:#dc2626;font-weight:600",
                       "Al límite": "color:#a16207;font-weight:600",
                       "Con capacidad": "color:#16a34a;font-weight:600"}.get(v, ""),
            subset=["Carga"],
        ),
        hide_index=True,
        width="stretch",
        column_config={
            "Avance medio": st.column_config.ProgressColumn(
                min_value=0, max_value=100, format="%d%%"
            )
        },
    )


def render() -> None:
    filtros_slot = st.sidebar.container()
    status = status_actual()
    encabezado("Status IA — Equipo Producto IA",
               status.generado if status else None,
               "Status del portafolio de productos IA" if status is None else "")
    if status is None:
        return
    devs, est, txt = filtros(status, filtros_slot)
    kpis(status)
    alertas = sum(len(v) for v in status.atencion.values())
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
