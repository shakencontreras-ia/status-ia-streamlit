"""Puente Streamlit para el módulo PM/EM: secretos, caché segura, sesión, navegación y guardado."""

from __future__ import annotations

import copy
import logging
import os
from typing import Any, Callable

import streamlit as st

import pm_actualizaciones
import pm_migracion
import pm_modelo
import pm_permisos
import status_ia
from paginas import subtareas_ui, tema
from pm_modelo import ESQUEMA_PM, ErrorPM, SnapshotPM, vigente_pm
from pm_permisos import ROL_ADMIN, ROL_EQUIPO, ROL_LECTURA
from status_ia import StatusIA

_TTL = 30
_log = logging.getLogger(__name__)


def _secreto(nombre: str) -> str:
    try:
        valor = str(st.secrets.get(nombre, "") or "")
    except Exception:
        valor = ""
    return valor or os.environ.get(nombre, "")


def config() -> pm_permisos.ConfigPM:
    return pm_permisos.desde_secretos(_secreto)


@st.cache_data(ttl=_TTL, show_spinner=False)
def _leer_cache(cfg: pm_permisos.ConfigPM, _esquema: tuple) -> SnapshotPM:
    alm = pm_permisos.almacen_pm(cfg)
    if alm is None:
        return SnapshotPM(datos=pm_modelo.datos_vacios(), origen_almacen="solo_lectura")
    try:
        return SnapshotPM(
            datos=alm.leer(),
            origen_almacen="local" if cfg.local_pm else "github",
        )
    except Exception as exc:
        _log.exception("Falló la lectura del portafolio PM")
        return SnapshotPM(
            datos=pm_modelo.datos_vacios(),
            origen_almacen="error",
            error=str(exc),
        )


def leer_snapshot() -> SnapshotPM:
    cfg = config()
    snap = _leer_cache(cfg, ESQUEMA_PM)
    if not vigente_pm(snap):
        _leer_cache.clear()
        alm = pm_permisos.almacen_pm(cfg)
        if alm is None:
            return SnapshotPM(datos=pm_modelo.datos_vacios(), origen_almacen="solo_lectura")
        snap = SnapshotPM(
            datos=alm.leer(),
            origen_almacen="local" if cfg.local_pm else "github",
        )
    return snap


def aplicar_actualizaciones(status: StatusIA) -> StatusIA:
    """Superpone al `status.md` las actualizaciones hechas por desarrolladores (clave de equipo)."""
    return pm_actualizaciones.status_efectivo(status, leer_snapshot().datos)


def status_cargado(*, efectivo: bool = True) -> StatusIA | None:
    """`status.md` cargado. `efectivo=True` incluye las actualizaciones de desarrolladores."""
    texto = status_ia.cargar()
    if not texto:
        return None
    from paginas.status_ia import _parse  # evita duplicar el caché de StatusIA

    status = _parse(texto)
    tema.registrar_personas(list(status.detalle))
    if efectivo:
        try:
            status = aplicar_actualizaciones(status)
        except Exception:
            _log.exception("No se pudieron aplicar las actualizaciones del equipo al status.md")
    return status


def cargar_datos_pm(status: StatusIA | None) -> tuple[dict[str, Any], SnapshotPM]:
    """Devuelve una copia editable en memoria con la migración idempotente de `status.md`."""
    snap = leer_snapshot()
    datos = copy.deepcopy(snap.datos)
    if status is not None:
        pm_migracion.migrar_desde_status(
            datos, pm_actualizaciones.status_efectivo(status, datos), registrar_audit=False
        )
    return datos, snap


def sincronizar_status_en_almacen(status: StatusIA, *, actor: str = "Admin (carga status.md)") -> dict[str, Any] | None:
    """Si hay almacén durable configurado, persiste la migración idempotente de `status.md`."""
    alm = pm_permisos.almacen_pm(config())
    if alm is None:
        return None
    resumen: dict[str, Any] = {}

    def _op(datos: dict[str, Any]) -> None:
        resumen.update(
            pm_actualizaciones.migrar_con_actualizaciones(
                datos,
                status,
                actor=actor,
                rol=ROL_ADMIN,
                registrar_audit=True,
            )
        )

    alm.modificar(_op)
    _leer_cache.clear()
    return resumen


def ejecutar_cambio(
    accion: Callable[[dict[str, Any]], Any],
    *,
    migrar_antes: bool = True,
) -> tuple[bool, Any, str]:
    """Ejecuta una mutación atómica contra el almacén durable y limpia la caché."""
    cfg = config()
    alm = pm_permisos.almacen_pm(cfg)
    if alm is None:
        return (
            False,
            None,
            "El almacenamiento durable no está configurado. Agrega GITHUB_TOKEN (o PM_LOCAL "
            "en desarrollo local) en Secrets para guardar cambios.",
        )

    status = status_cargado(efectivo=False) if migrar_antes else None
    resultado: dict[str, Any] = {"valor": None}

    def _transaccion(datos: dict[str, Any]) -> None:
        if status is not None:
            pm_actualizaciones.migrar_con_actualizaciones(
                datos,
                status,
                actor=actor_actual() or "Migración automática",
                rol=rol_actual() if rol_actual() in {ROL_ADMIN, ROL_EQUIPO} else ROL_ADMIN,
                registrar_audit=True,
            )
        resultado["valor"] = accion(datos)

    try:
        alm.modificar(_transaccion)
    except ErrorPM as exc:
        return False, None, str(exc)
    except Exception as exc:
        _log.exception("Error inesperado al guardar en el portafolio PM")
        return False, None, f"No se pudo guardar el cambio: {exc}"
    else:
        _leer_cache.clear()
        return True, resultado["valor"], "Cambio guardado correctamente."


# ---------- Navegación entre páginas ----------
def registrar_paginas(paginas: dict[str, Any]) -> None:
    st.session_state["_pm_paginas"] = paginas


def ir_a_ficha_producto(producto_id: str) -> None:
    st.session_state["pm_producto_activo"] = producto_id
    paginas = st.session_state.get("_pm_paginas") or {}
    ficha = paginas.get("ficha_producto")
    if ficha is not None:
        st.switch_page(ficha, query_params={"producto": producto_id})


def widget_ir_a_ficha(status: StatusIA | None, *, key: str = "nav_fp") -> None:
    """Selector compacto para saltar directamente a la ficha integral de un producto."""
    if status is None:
        return
    datos, _ = cargar_datos_pm(status)
    prods = datos.get("productos", {})
    if not prods:
        return
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    sel = c1.selectbox(
        "Abrir ficha integral de producto (tareas, entregables, PRs, decisiones, alcance, UX)",
        list(prods.keys()),
        format_func=lambda k: f"{k} — {prods[k]['nombre']} ({prods[k]['estado']})",
        key=f"{key}_sel",
    )
    if c2.button("Ver Ficha", icon=":material/open_in_new:", key=f"{key}_btn", width="stretch"):
        ir_a_ficha_producto(sel)


# ---------- Sesión de autenticación (Equipo / Admin) ----------
def rol_actual() -> str:
    return str(st.session_state.get("pm_rol") or ROL_LECTURA)


def actor_actual() -> str:
    return str(st.session_state.get("pm_actor") or "").strip()


def puede_escribir_equipo() -> bool:
    return rol_actual() in {ROL_EQUIPO, ROL_ADMIN} and bool(actor_actual())


def puede_escribir_admin() -> bool:
    return rol_actual() == ROL_ADMIN and bool(actor_actual())


def subtareas_legacy_producto(status: StatusIA | None, producto_nombre: str) -> list[dict[str, Any]]:
    """Devuelve subtareas existentes en `status.md` + `subtareas.json` para un producto."""
    if status is None:
        return []
    fusion = subtareas_ui.fusionadas(status)
    clave_obj = pm_modelo.clave_normalizada(producto_nombre)
    salida: list[dict[str, Any]] = []
    for dev, por_prod in fusion.items():
        for prod, lista in por_prod.items():
            if pm_modelo.clave_normalizada(prod) == clave_obj:
                for idx, s in enumerate(lista, start=1):
                    salida.append(
                        {
                            "ref": f"SUB-MD-{idx:03d}",
                            "desarrollador": dev,
                            "texto": s.texto,
                            "hecha": s.hecha,
                            "responsable": s.responsable or dev,
                            "fecha": s.fecha or pm_modelo.PENDIENTE,
                            "origen": "status.md" if s.origen == "status" else "app (subtareas.json)",
                        }
                    )
    return salida


_ETIQUETA_NIVEL = {
    ROL_EQUIPO: f"Equipo (desarrolladores) · {pm_permisos.NOMBRE_CLAVE_EQUIPO}",
    ROL_ADMIN: f"Administrador · {pm_permisos.NOMBRE_CLAVE_ADMIN}",
}


def formulario_desbloqueo(
    cfg: pm_permisos.ConfigPM, key_prefix: str, *, solo_equipo: bool = False
) -> None:
    """Nombre + clave para abrir la sesión PM. Deja claro qué clave se pide en cada nivel.

    `solo_equipo=True` (formularios de desarrollo) no ofrece la clave de administrador.
    Si falta TEAM_PASSWORD avisa al administrador en lugar de pedir su clave como respaldo.
    """
    if not cfg.team_password:
        st.warning(pm_permisos.AVISO_FALTA_TEAM_PASSWORD, icon=":material/warning:")
    niveles = [n for n, hay in ((ROL_EQUIPO, cfg.team_password), (ROL_ADMIN, cfg.admin_password)) if hay]
    if solo_equipo:
        niveles = [n for n in niveles if n == ROL_EQUIPO]
    if not niveles:
        return
    nivel = niveles[0]
    if len(niveles) > 1:
        nivel = st.radio(
            "Nivel de acceso",
            niveles,
            format_func=_ETIQUETA_NIVEL.get,
            key=f"{key_prefix}_nivel",
        )
    etiqueta_clave = (
        pm_permisos.NOMBRE_CLAVE_EQUIPO if nivel == ROL_EQUIPO else pm_permisos.NOMBRE_CLAVE_ADMIN
    )
    with st.form(f"{key_prefix}_form", border=False):
        nombre = st.text_input(
            "Tu nombre (para auditoría)",
            value=actor_actual(),
            placeholder="Ej. Shaken Contreras",
            key=f"{key_prefix}_nombre",
        )
        pwd = st.text_input(etiqueta_clave, type="password", key=f"{key_prefix}_pwd")
        if st.form_submit_button(
            f"Desbloquear con {etiqueta_clave.lower()}", type="primary", width="stretch"
        ):
            if not nombre.strip():
                st.error("Ingresa tu nombre para registrar quién realiza los cambios.")
            else:
                concedido = pm_permisos.verificar_credencial(cfg, nivel, pwd)
                if concedido is None:
                    st.error(f"{etiqueta_clave} incorrecta.")
                else:
                    st.session_state["pm_rol"] = concedido
                    st.session_state["pm_actor"] = " ".join(nombre.split())
                    st.rerun()


def panel_acceso_pm(key_prefix: str = "pm_auth", *, en_sidebar: bool = True) -> None:
    """Sesión PM: nombre (auditoría) + Clave de equipo (desarrolladores) o de administrador."""
    cfg = config()
    destino = st.sidebar if en_sidebar else st
    rol = rol_actual()
    actor = actor_actual()
    etiqueta_estado = f"{rol}: {actor}" if actor and rol != ROL_LECTURA else "Solo lectura"

    with destino.expander(f":material/verified_user: Sesión PM ({etiqueta_estado})", expanded=False):
        if not cfg.almacen_listo:
            st.info(
                "Modo solo lectura: para guardar cambios durables configura **GITHUB_TOKEN** "
                "(o **PM_LOCAL** en local) en Streamlit Secrets.",
                icon=":material/lock:",
            )
            return
        if not cfg.team_password and not cfg.admin_password:
            st.warning(
                "Faltan **TEAM_PASSWORD** (clave de equipo) y **ADMIN_PASSWORD** (clave de "
                "administrador) en los secrets de la app.",
                icon=":material/warning:",
            )
            return

        if rol != ROL_LECTURA and actor:
            st.success(f"Edición activa como **{actor}** (rol **{rol}**).", icon=":material/check_circle:")
            if rol == ROL_EQUIPO:
                st.caption(
                    f"Con la {pm_permisos.NOMBRE_CLAVE_EQUIPO} puedes actualizar tus productos, tareas, "
                    f"evidencias, PRs y QA. Las aprobaciones, el paso a Producción y la carga del "
                    f"status.md piden la {pm_permisos.NOMBRE_CLAVE_ADMIN}."
                )
            if st.button("Cerrar sesión PM", key=f"{key_prefix}_salir", width="stretch"):
                st.session_state["pm_rol"] = ROL_LECTURA
                st.session_state.pop("pm_actor", None)
                st.rerun()
            if rol == ROL_ADMIN:
                return
            st.caption("¿Eres administrador? Entra con tu clave de administrador:")

        formulario_desbloqueo(cfg, key_prefix)


def aviso_solo_lectura(key_prefix: str, *, requiere: str = ROL_EQUIPO) -> bool:
    """Devuelve True si hay sesión suficiente; si no, explica qué clave hace falta.

    Para `requiere=ROL_EQUIPO` muestra el desbloqueo con la clave de equipo en el propio lugar.
    """
    if requiere == ROL_ADMIN:
        if puede_escribir_admin():
            return True
        st.info(
            f"Esta acción requiere la **{pm_permisos.NOMBRE_CLAVE_ADMIN}** (`ADMIN_PASSWORD`): "
            "abre **Sesión PM** en la barra lateral con nivel Administrador.",
            icon=":material/admin_panel_settings:",
        )
        return False
    if puede_escribir_equipo():
        return True
    cfg = config()
    if not cfg.almacen_listo:
        st.info(
            "Modo solo lectura: falta el almacenamiento durable (**GITHUB_TOKEN**) en Secrets.",
            icon=":material/lock:",
        )
        return False
    st.info(
        f"Para editar ingresa tu nombre y la **{pm_permisos.NOMBRE_CLAVE_EQUIPO}** (`TEAM_PASSWORD`). "
        "No necesitas la clave de administrador.",
        icon=":material/lock:",
    )
    formulario_desbloqueo(cfg, key_prefix, solo_equipo=True)
    return False
