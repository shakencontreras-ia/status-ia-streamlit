"""Control de acceso (ADMIN_PASSWORD / TEAM_PASSWORD), configuración de almacén y auditoría.

Dos claves independientes:
- **Clave de equipo** (`TEAM_PASSWORD`): todo el trabajo habitual de los desarrolladores.
- **Clave de administrador** (`ADMIN_PASSWORD`): publicar `status.md`, aprobaciones, paso a
  Producción y configuración del workflow. Nunca se usa como respaldo de la clave de equipo.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Any, Callable

from almacen_json import Almacen, AlmacenGitHub, AlmacenLocal
from pm_modelo import ErrorPermiso, ErrorValidacion, ahora_iso, normalizar_datos, siguiente_id

REPO_POR_DEFECTO = "shakencontreras-ia/status-ia-streamlit"
RAMA_POR_DEFECTO = "subtareas-data"
RUTA_PM_POR_DEFECTO = "data/portafolio_pm.json"

ROL_LECTURA = "Lectura"
ROL_EQUIPO = "Equipo"
ROL_ADMIN = "Admin"

NOMBRE_CLAVE_EQUIPO = "Clave de equipo"
NOMBRE_CLAVE_ADMIN = "Clave de administrador"
AVISO_FALTA_TEAM_PASSWORD = (
    "Falta el secreto **TEAM_PASSWORD** en Streamlit Secrets: sin él los desarrolladores no "
    "pueden editar. El administrador debe configurarlo (Settings → Secrets). La clave de "
    "administrador no se usa como respaldo para tareas de desarrollo."
)


@dataclass(frozen=True)
class ConfigPM:
    token_github: str = ""
    repo: str = REPO_POR_DEFECTO
    rama: str = RAMA_POR_DEFECTO
    ruta_pm: str = RUTA_PM_POR_DEFECTO
    local_pm: str = ""
    team_password: str = ""
    admin_password: str = ""
    gitlab_token: str = ""
    gitlab_url: str = "https://gitlab.com"

    @property
    def almacen_listo(self) -> bool:
        return bool(self.local_pm or self.token_github)

    @property
    def puede_editar_equipo(self) -> bool:
        return self.almacen_listo and bool(self.team_password)

    @property
    def puede_editar_admin(self) -> bool:
        return self.almacen_listo and bool(self.admin_password)

    @property
    def github_sync_listo(self) -> bool:
        return bool(self.token_github)

    @property
    def gitlab_sync_listo(self) -> bool:
        return bool(self.gitlab_token)


def desde_secretos(leer: Callable[[str], str]) -> ConfigPM:
    """Lee configuración sin requerir secretos nuevos para que la app arranque limpia."""
    return ConfigPM(
        token_github=(
            leer("PM_GITHUB_TOKEN")
            or leer("SUBTAREAS_GITHUB_TOKEN")
            or leer("GITHUB_TOKEN")
        ),
        repo=leer("PM_REPO") or leer("SUBTAREAS_REPO") or REPO_POR_DEFECTO,
        rama=leer("PM_BRANCH") or leer("SUBTAREAS_BRANCH") or RAMA_POR_DEFECTO,
        ruta_pm=leer("PM_PATH") or RUTA_PM_POR_DEFECTO,
        local_pm=leer("PM_LOCAL"),
        team_password=leer("TEAM_PASSWORD"),
        admin_password=leer("ADMIN_PASSWORD") or leer("STATUS_IA_PASSWORD"),
        gitlab_token=leer("GITLAB_TOKEN"),
        gitlab_url=(leer("GITLAB_URL") or "https://gitlab.com").rstrip("/"),
    )


def almacen_pm(cfg: ConfigPM) -> Almacen | None:
    if cfg.local_pm:
        return AlmacenLocal(
            cfg.local_pm,
            normalizador=normalizar_datos,
            etiqueta="el portafolio PM",
        )
    if cfg.token_github:
        return AlmacenGitHub(
            cfg.token_github,
            cfg.repo,
            cfg.rama,
            cfg.ruta_pm,
            normalizador=normalizar_datos,
            mensaje_commit="Portafolio PM: actualización desde Status IA",
            etiqueta="el portafolio PM",
        )
    return None


def verificar_credencial(cfg: ConfigPM, rol_objetivo: str, password: str) -> str | None:
    """Devuelve el rol concedido (`Admin` o `Equipo`) si la contraseña coincide; si no, None.

    Reglas:
    - `Admin` acepta exclusivamente `ADMIN_PASSWORD`.
    - `Equipo` acepta exclusivamente `TEAM_PASSWORD`: la clave de administrador no es un
      respaldo para las acciones de desarrollo (quien administra entra con el nivel Admin,
      que ya incluye todas las acciones de equipo).
    """
    pwd = (password or "").encode("utf-8")
    if not pwd:
        return None
    if rol_objetivo == ROL_ADMIN:
        if cfg.admin_password and hmac.compare_digest(pwd, cfg.admin_password.encode("utf-8")):
            return ROL_ADMIN
        return None
    if rol_objetivo == ROL_EQUIPO:
        if cfg.team_password and hmac.compare_digest(pwd, cfg.team_password.encode("utf-8")):
            return ROL_EQUIPO
        return None
    return None


def exigir_permiso(rol_actual: str, rol_requerido: str, actor: str) -> str:
    """Valida jerarquía de permisos y exige nombre del responsable para auditoría."""
    actor_limpio = " ".join(str(actor or "").split())
    if not actor_limpio:
        raise ErrorValidacion("Debes indicar quién realiza el cambio para el registro de auditoría.")
    if rol_requerido == ROL_ADMIN and rol_actual != ROL_ADMIN:
        raise ErrorPermiso(
            f"Esta acción requiere la {NOMBRE_CLAVE_ADMIN} (ADMIN_PASSWORD)."
        )
    if rol_requerido == ROL_EQUIPO and rol_actual not in {ROL_EQUIPO, ROL_ADMIN}:
        raise ErrorPermiso(
            f"Esta acción requiere la {NOMBRE_CLAVE_EQUIPO} (TEAM_PASSWORD): desbloquea la "
            "Sesión PM con tu nombre."
        )
    return actor_limpio


def registrar_auditoria(
    datos: dict[str, Any],
    *,
    quien: str,
    rol: str,
    accion: str,
    entidad_tipo: str,
    entidad_id: str,
    producto_id: str = "",
    detalle: str = "",
) -> str:
    """Inserta un evento inmutable `AUD-0001` (quién / cuándo / qué) en el historial."""
    aud_id = siguiente_id(datos, "AUD")
    datos.setdefault("auditoria", []).append(
        {
            "id": aud_id,
            "fecha": ahora_iso(),
            "quien": " ".join(str(quien or "").split()) or "Sistema",
            "rol": rol,
            "accion": accion,
            "entidad_tipo": entidad_tipo,
            "entidad_id": entidad_id,
            "producto_id": producto_id,
            "detalle": detalle,
        }
    )
    return aud_id
