"""Subtareas en pantalla: lectura mezclada (status.md + app) y alta/marcado por el equipo.

Secretos (Streamlit Cloud → Settings → Secrets):
  GITHUB_TOKEN     token con permiso Contents: Read and write sobre este repositorio
                   (o SUBTAREAS_GITHUB_TOKEN si GITHUB_TOKEN ya se usa para otra cosa).
  TEAM_PASSWORD    clave de equipo para agregar, marcar y borrar subtareas (la misma Sesión PM que
                   el resto de acciones de desarrollo; nunca se pide la clave de administrador).
Opcionales: SUBTAREAS_REPO (dueño/repo), SUBTAREAS_BRANCH (rama de datos), SUBTAREAS_PATH.
Sin ellos la app sigue funcionando: muestra las subtareas del status.md en solo lectura.
"""

from __future__ import annotations

import functools
import logging
import os
from datetime import date
from pathlib import Path

import streamlit as st

import subtareas
from status_ia import StatusIA, Subtarea

_TTL = 30  # segundos que se reutiliza la lectura de GitHub
_log = logging.getLogger(__name__)


def _seguro(que: str, *, valor=None, aviso: bool = True, en_sidebar: bool = False):
    """Las subtareas y descargas son extras: si fallan se registra y se sigue con la página."""

    def deco(fn):
        @functools.wraps(fn)
        def envuelta(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except Exception:
                _log.exception("Falló %s", que)
                if aviso:
                    (st.sidebar if en_sidebar else st).caption(
                        f":material/error: No se pudo mostrar {que}. El resto del tablero "
                        "funciona con normalidad."
                    )
                return valor

        return envuelta

    return deco


# ---------- configuración y lectura ----------
def _secreto(nombre: str) -> str:
    try:
        valor = str(st.secrets.get(nombre, "") or "")
    except Exception:  # sin secrets.toml
        valor = ""
    return valor or os.environ.get(nombre, "")


def config() -> subtareas.Config:
    return subtareas.desde_secretos(_secreto)


@st.cache_data(ttl=_TTL, show_spinner=False)
def _leer(cfg: subtareas.Config) -> tuple[dict, str]:
    """(datos, error): nunca lanza, para que una falla de GitHub no tumbe las páginas."""
    alm = subtareas.almacen(cfg)
    if alm is None:
        return subtareas.vacio(), ""
    try:
        return alm.leer(), ""
    except subtareas.ErrorAlmacen as exc:
        return subtareas.vacio(), str(exc)
    except Exception:
        _log.exception("Falló la lectura de subtareas")
        return subtareas.vacio(), "Error inesperado al leer las subtareas guardadas."


@_seguro("las subtareas", valor={}, aviso=False)
def fusionadas(status: StatusIA) -> dict[str, dict[str, list[Subtarea]]]:
    """Subtareas por desarrollador y producto (status.md + app); vacío si no hay ninguna."""
    datos, _ = _leer(config())
    return subtareas.fusionar(status, datos)


# ---------- ayuda ----------
EJEMPLO = """\
### CARLOS JIMENEZ
Ingeniero de IA

| Producto | Estado | Avance | Inicio | Fin | Pruebas | Último comentario |
|---|---|---|---|---|---|---|
| Grafo Universidades | En desarrollo | 50% | 2026-10-01 | 2027-02-15 | — | Parser listo |
| RAG | Pendiente | 0% | — | — | — | — |

#### Subtareas

- **Grafo Universidades**
  - [x] Carrera de ingeniería
  - [ ] Carrera de ciberseguridad
- **RAG**
  - [ ] Conectar RAG con el grafo
"""


@_seguro("la ayuda de subtareas", en_sidebar=True)
def ayuda_sidebar() -> None:
    """Ayuda en la barra lateral: cómo escribir subtareas en el status.md."""
    with st.sidebar.expander(":material/checklist: Cómo agregar subtareas"):
        st.markdown(
            "Dentro de la sección de cada desarrollador (`### NOMBRE`), **después de la tabla "
            "de productos**, agrega un bloque opcional `#### Subtareas`:\n\n"
            "- Un producto por viñeta, con su nombre en **negrita** (igual al de la tabla; no "
            "importan mayúsculas ni espacios de más).\n"
            "- Debajo, sus subtareas con sangría: `- [ ]` pendiente, `- [x]` hecha.\n"
            "- El bloque y cada producto son opcionales: sin subtareas todo se ve como siempre."
        )
        st.code(EJEMPLO, language="markdown")
        st.caption(
            "Las subtareas del status.md se actualizan al volver a cargar el archivo. "
            "El equipo también puede agregar y marcar subtareas desde las páginas "
            "Status IA y Equipo (con la clave de equipo)."
        )


# ---------- descargas ----------
PLANTILLA = Path(__file__).resolve().parents[1] / "ejemplos" / "plantilla_status.md"


@_seguro("las descargas", en_sidebar=True)
def descargas_sidebar(texto: str, status: StatusIA | None) -> None:
    """Botones de la barra lateral: el status.md actual (con las subtareas de la app) y la plantilla.

    Abiertos a quien pueda ver la app: no traen nada que el tablero no muestre ya.
    """
    with st.sidebar:
        if status is not None and texto:
            datos, _ = _leer(config())
            st.download_button(
                "Descargar status.md actual", subtareas.exportar_md(texto, status, datos),
                file_name="status.md", mime="text/markdown", icon=":material/download:",
                width="stretch", key="sia_dl_actual",
                help="Incluye las subtareas agregadas desde la app, en los bloques "
                     "#### Subtareas, para editarlo y volver a cargarlo sin perder nada.",
            )
        if PLANTILLA.exists():
            st.download_button(
                "Descargar plantilla", PLANTILLA.read_text(encoding="utf-8"),
                file_name="plantilla_status.md", mime="text/markdown",
                icon=":material/description:", width="stretch", key="sia_dl_plantilla",
                help="Ejemplo de status.md con la sintaxis de subtareas.",
            )


# ---------- edición ----------
def _clave_sesion(key: str, nombre: str) -> str:
    return f"sub_{key}_{nombre}"


def _sesion_equipo() -> bool:
    import pm_ui

    return pm_ui.puede_escribir_equipo()


def _auditar(accion: str, dev: str, producto: str, sub_id: str, detalle: str) -> str:
    """Deja en la auditoría PM quién hizo el cambio sobre la subtarea. Devuelve un aviso o ''."""
    import pm_modelo
    import pm_permisos
    import pm_ui

    def _op(datos: dict) -> None:
        clave = pm_modelo.clave_normalizada(producto)
        pid = next(
            (p for p, v in datos.get("productos", {}).items() if v.get("clave_normalizada") == clave), ""
        )
        pm_permisos.registrar_auditoria(
            datos,
            quien=pm_ui.actor_actual(),
            rol=pm_ui.rol_actual(),
            accion=accion,
            entidad_tipo="SUBTAREA",
            entidad_id=sub_id,
            producto_id=pid,
            detalle=f"{dev} · {producto}: {detalle}",
        )

    ok, _, msg = pm_ui.ejecutar_cambio(_op, migrar_antes=False)
    return "" if ok else f" Pero no se pudo registrar en la auditoría: {msg}"


def _aplicar(accion, *args, aud: tuple[str, str, str, str] | None = None, **kwargs) -> None:
    """Escribe en el almacén y deja el resultado en la sesión (se muestra en el siguiente ciclo).

    Exige sesión PM con la clave de equipo; `aud` = (acción, dev, producto, detalle) para la auditoría.
    """
    if not _sesion_equipo():
        st.session_state["sub_msg"] = (
            "error",
            "Para cambiar subtareas ingresa tu nombre y la Clave de equipo (TEAM_PASSWORD).",
        )
        return
    alm = subtareas.almacen(config())
    if alm is None:
        st.session_state["sub_msg"] = ("error", "Guardar subtareas no está configurado.")
        return
    resultado: dict = {}

    def _op(datos) -> None:
        resultado["valor"] = accion(datos, *args, **kwargs)

    try:
        alm.modificar(_op)
    except subtareas.ErrorAlmacen as exc:
        st.session_state["sub_msg"] = ("error", str(exc))
    except Exception:
        _log.exception("Falló el guardado de subtareas")
        st.session_state["sub_msg"] = ("error", "No se pudo guardar la subtarea. Inténtalo de nuevo.")
    else:
        _leer.clear()
        aviso = ""
        if aud:
            accion_aud, dev, producto, detalle = aud
            sub_id = resultado["valor"] if isinstance(resultado.get("valor"), str) else str(args[2] if len(args) > 2 else "")
            aviso = _auditar(accion_aud, dev, producto, sub_id, detalle)
        st.session_state["sub_msg"] = (
            ("error" if aviso else "ok"),
            "Listo, la subtarea quedó guardada." + aviso,
        )


def _marcar(dev: str, producto: str, id_: str, key: str) -> None:
    hecha = bool(st.session_state[key])
    _aplicar(
        subtareas.marcar, dev, producto, id_, hecha,
        aud=("MARCAR_SUBTAREA", dev, producto,
             f"Subtarea {id_} marcada como {'hecha' if hecha else 'pendiente'}"),
    )


def _borrar(dev: str, producto: str, id_: str) -> None:
    _aplicar(
        subtareas.eliminar, dev, producto, id_,
        aud=("ELIMINAR_SUBTAREA", dev, producto, f"Subtarea {id_} eliminada"),
    )


def _agregar(dev: str, producto: str, key: str) -> None:
    texto = st.session_state.get(_clave_sesion(key, "texto"), "")
    if not texto.strip():
        st.session_state["sub_msg"] = ("error", "Escribe el texto de la subtarea.")
        return
    fecha = st.session_state.get(_clave_sesion(key, "fecha"))
    import pm_ui

    _aplicar(
        subtareas.agregar, dev, producto, texto,
        responsable=st.session_state.get(_clave_sesion(key, "resp"), ""),
        fecha=fecha.isoformat() if isinstance(fecha, date) else "",
        por=pm_ui.actor_actual(),
        aud=("CREAR_SUBTAREA", dev, producto, f"Subtarea creada: {' '.join(texto.split())}"),
    )
    if st.session_state["sub_msg"][0] == "ok":
        for campo in ("texto", "resp", "fecha"):
            st.session_state.pop(_clave_sesion(key, campo), None)


def _mensaje() -> None:
    msg = st.session_state.pop("sub_msg", None)
    if msg:
        (st.success if msg[0] == "ok" else st.error)(msg[1], icon=None)


@_seguro("el editor de subtareas")
def gestor(status: StatusIA, dev: str | None = None, key: str = "sub") -> None:
    """Expander para agregar y marcar subtareas. Si `dev` viene fijo no se pide la persona."""
    cfg = config()
    datos, error = _leer(cfg)
    fusion = subtareas.fusionar(status, datos)
    with st.expander(":material/add_task: Agregar o marcar subtareas"):
        if error:
            st.warning(f"No se pudieron leer las subtareas guardadas. {error}",
                       icon=":material/warning:")
        if not cfg.almacen_listo:
            st.info(
                "Las subtareas agregadas desde la app no están disponibles: falta el secreto "
                "**GITHUB_TOKEN** de la app. Se muestran solo las subtareas del status.md "
                "(solo lectura).",
                icon=":material/lock:",
            )
            return
        if not cfg.password and not _sesion_equipo():
            st.warning(
                "Agregar subtareas está desactivado: falta el secreto **TEAM_PASSWORD** (clave de "
                "equipo) en Streamlit Secrets. El administrador debe configurarlo; la clave de "
                "administrador no se usa como respaldo. Las subtareas guardadas se muestran en "
                "solo lectura.",
                icon=":material/lock:",
            )
            return
        _mensaje()
        import pm_ui

        if not pm_ui.aviso_solo_lectura(f"{key}_sub_auth"):
            st.caption("Sin la clave de equipo solo puedes ver las subtareas.")
            return
        _formulario(status, fusion, dev, key)


def _formulario(status: StatusIA, fusion: dict, dev_fijo: str | None, key: str) -> None:
    import pm_ui

    devs = [d for d, v in status.detalle.items() if not v.tabla.empty]
    if not devs:
        st.caption("El status.md no trae productos.")
        return
    if dev_fijo in devs:
        dev = dev_fijo
    else:
        dev = st.selectbox("Persona", devs, key=_clave_sesion(key, "dev"),
                           format_func=lambda d: d.title() if d.isupper() else d)
    productos = list(dict.fromkeys(status.detalle[dev].tabla["Producto"]))
    producto = st.selectbox("Producto", productos, key=_clave_sesion(key, f"prod_{dev}"))

    existentes = fusion.get(dev, {}).get(producto, [])
    if existentes:
        for s in existentes:
            if s.origen == "app":
                c1, c2 = st.columns([12, 1], vertical_alignment="center")
                k = _clave_sesion(key, f"chk_{s.id}")
                c1.checkbox(
                    s.texto + (f" · @{s.responsable}" if s.responsable else "")
                    + (f" · {s.fecha}" if s.fecha else ""),
                    value=s.hecha, key=k, on_change=_marcar, args=(dev, producto, s.id, k),
                )
                c2.button("", icon=":material/delete:", key=_clave_sesion(key, f"del_{s.id}"),
                          help="Borrar subtarea", type="tertiary",
                          on_click=_borrar, args=(dev, producto, s.id))
            else:
                st.checkbox(s.texto + " · del status.md", value=s.hecha, disabled=True,
                            key=_clave_sesion(key, f"st_{dev}_{producto}_{s.texto}"))
    else:
        st.caption("Este producto aún no tiene subtareas.")

    with st.container(border=True):
        st.text_input("Nueva subtarea", placeholder="Ej. Pruebas con el cliente",
                      key=_clave_sesion(key, "texto"))
        c1, c2 = st.columns(2)
        c1.text_input("Responsable (opcional)", placeholder="Ej. Ana",
                      key=_clave_sesion(key, "resp"))
        c2.date_input("Fecha límite (opcional)", value=None, format="YYYY-MM-DD",
                      key=_clave_sesion(key, "fecha"))
        st.button("Agregar subtarea", type="primary", icon=":material/add:",
                  key=_clave_sesion(key, "agregar"),
                  on_click=_agregar, args=(dev, producto, key))
    st.caption(
        f"Los cambios se registran en la auditoría como **{pm_ui.actor_actual()}**."
    )
