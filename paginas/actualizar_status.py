"""Formulario "Actualizar mis productos": avance, estado, fechas y último comentario.

Lo usa un desarrollador con la **Clave de equipo** (`TEAM_PASSWORD`); nunca pide la clave de
administrador. Los cambios se guardan en el almacén durable como actualizaciones que se
superponen al `status.md` (reglas en `pm_actualizaciones.py`) y quedan en la auditoría con el
nombre de quien las hizo. Pasar un producto a Producción es una aprobación de entrega y sigue
requiriendo la clave de administrador.
"""

from __future__ import annotations

from datetime import date

import streamlit as st

import pm_actualizaciones
import pm_modelo
import pm_permisos
import pm_ui
from pm_permisos import ROL_ADMIN
from status_ia import ESTADO_COLOR, StatusIA, pct

_FLASH = "_pm_status_flash"


def _fecha(valor: str) -> date | None:
    try:
        return date.fromisoformat(str(valor or "")[:10])
    except ValueError:
        return None


def _dev_por_defecto(devs: list[str], actor: str) -> int:
    """Índice del desarrollador que corresponde al nombre de la sesión (o 0)."""
    a = pm_modelo.clave_normalizada(actor)
    if not a:
        return 0
    for i, d in enumerate(devs):
        if pm_modelo.clave_normalizada(d) == a:
            return i
    palabras = set(a.split())
    for i, d in enumerate(devs):
        partes = set(pm_modelo.clave_normalizada(d).split())
        if partes and partes <= palabras:
            return i
    return 0


def _nombre(dev: str) -> str:
    return dev.title() if dev.isupper() else dev


def formulario(
    status: StatusIA,
    *,
    key: str,
    dev_fijo: str | None = None,
    producto_id: str | None = None,
) -> None:
    """Expander con el formulario de actualización de status de un desarrollador."""
    flash = st.session_state.pop(_FLASH, None)
    if flash:
        st.toast(flash, icon=":material/check_circle:")
    with st.expander(
        ":material/edit_note: Actualizar mis productos (avance, estado, fechas y comentario)",
        expanded=bool(flash),
    ):
        st.caption(
            f"Se pide la **{pm_permisos.NOMBRE_CLAVE_EQUIPO}** (`TEAM_PASSWORD`), no la del "
            "administrador. Tu cambio se guarda con tu nombre en la auditoría y se superpone al "
            "status.md cargado."
        )
        if not pm_ui.aviso_solo_lectura(f"{key}_upd_auth"):
            return
        if flash:
            st.success(flash, icon=":material/check_circle:")
        datos, _ = pm_ui.cargar_datos_pm(status)
        _cuerpo(status, datos, key=key, dev_fijo=dev_fijo, producto_id=producto_id)


def _cuerpo(
    status: StatusIA,
    datos: dict,
    *,
    key: str,
    dev_fijo: str | None,
    producto_id: str | None,
) -> None:
    devs = [d for d, v in status.detalle.items() if not v.tabla.empty]
    if producto_id:
        clave = datos["productos"][producto_id]["clave_normalizada"]
        devs = [
            d for d in devs
            if any(pm_modelo.clave_normalizada(p) == clave for p in status.detalle[d].tabla["Producto"])
        ]
    if not devs:
        st.caption("El status.md no trae productos asignados.")
        return
    if dev_fijo in devs:
        dev = dev_fijo
    else:
        dev = st.selectbox(
            "Desarrollador",
            devs,
            index=_dev_por_defecto(devs, pm_ui.actor_actual()),
            format_func=_nombre,
            key=f"{key}_upd_dev",
        )
    tabla = status.detalle[dev].tabla
    if producto_id:
        productos = [datos["productos"][producto_id]["nombre"]]
    else:
        productos = list(dict.fromkeys(tabla["Producto"]))
    producto = (
        productos[0]
        if len(productos) == 1
        else st.selectbox("Producto", productos, key=f"{key}_upd_prod_{dev}")
    )
    clave_prod = pm_modelo.clave_normalizada(producto)
    pid = next(
        (p for p, v in datos["productos"].items() if v.get("clave_normalizada") == clave_prod), None
    )
    fila = next(
        (r for _, r in tabla.iterrows() if pm_modelo.clave_normalizada(r["Producto"]) == clave_prod),
        None,
    )
    if pid is None or fila is None:
        st.warning("Este producto aún no está en el portafolio; pide al administrador publicar el status.md.")
        return

    es_admin = pm_ui.rol_actual() == ROL_ADMIN
    estado_actual = str(fila.get("Estado", "") or "")
    estados = [e for e in ESTADO_COLOR if e != "Producción" or es_admin or estado_actual == "Producción"]
    if estado_actual and estado_actual not in estados:
        estados.insert(0, estado_actual)
    avance_actual = max(0, min(100, pct(fila.get("Avance", 0))))
    com_actual = str(fila.get("Último comentario", "") or "")

    st.markdown(f"**{producto}** · {_nombre(dev)}")
    with st.form(f"{key}_upd_form_{pid}_{pm_modelo.clave_normalizada(dev)}"):
        c1, c2 = st.columns(2)
        estado = c1.selectbox("Estado", estados, index=estados.index(estado_actual) if estado_actual in estados else 0)
        avance = c2.slider("Avance (%)", 0, 100, avance_actual, step=5)
        c3, c4, c5 = st.columns(3)
        ini = c3.date_input("Inicio", value=_fecha(fila.get("Inicio")), format="YYYY-MM-DD")
        fin = c4.date_input("Fin", value=_fecha(fila.get("Fin")), format="YYYY-MM-DD")
        pruebas = c5.text_input("Pruebas (ventana o fecha)", value=str(fila.get("Pruebas", "") or ""))
        comentario = st.text_area(
            "Último comentario",
            value="",
            placeholder="Qué avanzaste o qué te bloquea. Se guarda como «AAAA-MM-DD: texto» con la fecha de hoy.",
            help="Déjalo vacío para conservar el comentario actual.",
        )
        st.caption(
            f"Comentario actual: {com_actual or '—'}  \n"
            f"Se registrará en la auditoría como **{pm_ui.actor_actual()}** ({pm_permisos.NOMBRE_CLAVE_EQUIPO}). "
            + ("" if es_admin else "Pasar a **Producción** requiere la clave de administrador (aprobación de entrega).")
        )
        enviar = st.form_submit_button("Guardar actualización", type="primary", icon=":material/save:")
    if enviar:
        crudo = pm_ui.status_cargado(efectivo=False)

        def _accion(d: dict) -> list[str]:
            return pm_actualizaciones.actualizar_status_asignacion(
                d,
                pid,
                dev,
                status=crudo,
                estado=estado,
                porcentaje_avance=avance,
                fecha_inicio=ini.isoformat() if ini else "",
                fecha_fin=fin.isoformat() if fin else "",
                ventana_pruebas=pruebas,
                ultimo_comentario=comentario,
                actor=pm_ui.actor_actual(),
                rol=pm_ui.rol_actual(),
            )

        ok, cambios, msg = pm_ui.ejecutar_cambio(_accion)
        if not ok:
            st.error(msg, icon=":material/error:")
        elif not cambios:
            st.info("No hay cambios que guardar.", icon=":material/info:")
        else:
            st.session_state[_FLASH] = (
                f"Actualizado por {pm_ui.actor_actual()}: {', '.join(cambios)}. "
                "Queda en la auditoría y se superpone al status.md."
            )
            st.rerun()

    filas = [
        f for f in pm_actualizaciones.listar_vigentes(datos, pm_ui.status_cargado(efectivo=False))
        if f["Producto"] == producto
    ]
    if filas:
        st.caption(
            "Actualizaciones del equipo vigentes (prevalecen sobre el status.md hasta que el "
            "administrador publique uno donde ese campo haya cambiado):"
        )
        st.dataframe(filas, hide_index=True, width="stretch")
