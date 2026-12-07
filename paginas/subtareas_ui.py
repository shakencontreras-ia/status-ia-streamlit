"""Subtareas en pantalla: lectura mezclada (status.md + app) y alta/marcado por el equipo.

Secretos (Streamlit Cloud → Settings → Secrets):
  GITHUB_TOKEN     token con permiso Contents: Read and write sobre este repositorio
                   (o SUBTAREAS_GITHUB_TOKEN si GITHUB_TOKEN ya se usa para otra cosa).
  TEAM_PASSWORD    contraseña del equipo para agregar, marcar y borrar subtareas.
Opcionales: SUBTAREAS_REPO (dueño/repo), SUBTAREAS_BRANCH (rama de datos), SUBTAREAS_PATH.
Sin ellos la app sigue funcionando: muestra las subtareas del status.md en solo lectura.
"""

from __future__ import annotations

import functools
import hmac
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
            "Status IA y Equipo (con la contraseña del equipo)."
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


def _desbloqueado() -> bool:
    return bool(st.session_state.get("sub_ok"))


def _aplicar(accion, *args, **kwargs) -> None:
    """Escribe en el almacén y deja el resultado en la sesión (se muestra en el siguiente ciclo)."""
    alm = subtareas.almacen(config())
    if alm is None:
        st.session_state["sub_msg"] = ("error", "Guardar subtareas no está configurado.")
        return
    try:
        alm.modificar(lambda datos: accion(datos, *args, **kwargs))
    except subtareas.ErrorAlmacen as exc:
        st.session_state["sub_msg"] = ("error", str(exc))
    except Exception:
        _log.exception("Falló el guardado de subtareas")
        st.session_state["sub_msg"] = ("error", "No se pudo guardar la subtarea. Inténtalo de nuevo.")
    else:
        _leer.clear()
        st.session_state["sub_msg"] = ("ok", "Listo, la subtarea quedó guardada.")


def _marcar(dev: str, producto: str, id_: str, key: str) -> None:
    _aplicar(subtareas.marcar, dev, producto, id_, bool(st.session_state[key]))


def _borrar(dev: str, producto: str, id_: str) -> None:
    _aplicar(subtareas.eliminar, dev, producto, id_)


def _agregar(dev: str, producto: str, key: str) -> None:
    texto = st.session_state.get(_clave_sesion(key, "texto"), "")
    if not texto.strip():
        st.session_state["sub_msg"] = ("error", "Escribe el texto de la subtarea.")
        return
    fecha = st.session_state.get(_clave_sesion(key, "fecha"))
    _aplicar(
        subtareas.agregar, dev, producto, texto,
        responsable=st.session_state.get(_clave_sesion(key, "resp"), ""),
        fecha=fecha.isoformat() if isinstance(fecha, date) else "",
    )
    if st.session_state["sub_msg"][0] == "ok":
        for campo in ("texto", "resp", "fecha"):
            st.session_state.pop(_clave_sesion(key, campo), None)


def _mensaje() -> None:
    msg = st.session_state.pop("sub_msg", None)
    if msg:
        (st.success if msg[0] == "ok" else st.error)(msg[1], icon=None)


def _desbloquear(cfg: subtareas.Config, key: str) -> None:
    with st.form(_clave_sesion(key, "form_pwd"), border=False):
        pwd = st.text_input("Contraseña del equipo", type="password",
                            key=_clave_sesion(key, "pwd"))
        if st.form_submit_button("Desbloquear", type="primary"):
            if hmac.compare_digest(pwd.encode(), cfg.password.encode()):
                st.session_state["sub_ok"] = True
                st.rerun()
            st.error("Contraseña incorrecta.")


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
        if not cfg.password:
            st.info(
                "Agregar subtareas está desactivado: falta el secreto **TEAM_PASSWORD** de la "
                "app. Las subtareas guardadas se muestran en solo lectura.",
                icon=":material/lock:",
            )
            return
        if not _desbloqueado():
            st.caption("Para agregar o marcar subtareas ingresa la contraseña del equipo. "
                       "Sin ella solo puedes verlas.")
            _desbloquear(cfg, key)
            return
        _mensaje()
        _formulario(status, fusion, dev, key)


def _formulario(status: StatusIA, fusion: dict, dev_fijo: str | None, key: str) -> None:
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
    if st.button("Bloquear edición", type="tertiary", key=_clave_sesion(key, "bloquear")):
        st.session_state["sub_ok"] = False
        st.rerun()
