"""Adaptadores preparados para integración de Pull Requests / Merge Requests en GitHub y GitLab.

- Soporta sincronización en vivo cuando existen secretos (`GITHUB_TOKEN` / `GITLAB_TOKEN`)
  y también parseo/importación de cargas JSON reales para pruebas y entornos sin red.
- Evita duplicados mediante `(proveedor, repositorio, id_original)` y URL.
- La aplicación arranca con normalidad sin ningún token configurado.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Protocol

from pm_modelo import PENDIENTE, ErrorPM
from pm_permisos import ROL_EQUIPO
from pm_servicio import registrar_o_actualizar_pr


class ErrorIntegracionGit(ErrorPM):
    """Error al consultar la API de GitHub o GitLab (mensaje en español)."""


@dataclass(frozen=True)
class PRNormalizado:
    proveedor: str  # "github" | "gitlab"
    id_original: str
    numero_original: str
    url: str
    repositorio: str
    titulo: str
    rama_origen: str
    rama_destino: str
    autor: str
    revisores: list[str] = field(default_factory=list)
    estado: str = "Abierto"
    fecha_apertura: str = PENDIENTE
    fecha_aprobacion: str = PENDIENTE
    fecha_merge: str = PENDIENTE
    archivos_afectados: list[str] = field(default_factory=list)
    componentes_afectados: list[str] = field(default_factory=list)


class ProveedorGit(Protocol):
    nombre: str

    def listar_prs(self, repositorio: str, *, estado: str = "all") -> list[PRNormalizado]: ...


def _componentes_desde_archivos(archivos: list[str]) -> list[str]:
    comps: list[str] = []
    for a in archivos:
        partes = [p for p in str(a).split("/") if p]
        comp = partes[0] if len(partes) > 1 else "raíz"
        if comp not in comps:
            comps.append(comp)
    return comps


def _fecha_corta(valor: object) -> str:
    s = str(valor or "").strip()
    return s[:10] if len(s) >= 10 and s[4:5] == "-" and s[7:8] == "-" else PENDIENTE


# ---------- GITHUB ----------
def parse_github_pr(
    repositorio: str,
    raw: dict[str, Any],
    *,
    reviews: list[dict[str, Any]] | None = None,
    files: list[dict[str, Any]] | None = None,
) -> PRNormalizado:
    """Convierte un PR de GitHub (REST o payload normalizado) a `PRNormalizado`."""
    revs = list(reviews or [])
    revisores: list[str] = []
    for rr in raw.get("requested_reviewers") or []:
        login = rr.get("login") if isinstance(rr, dict) else str(rr)
        if login and login not in revisores:
            revisores.append(login)
    aprob_fechas: list[str] = []
    cambios_pedidos = False
    for r in revs:
        user = (r.get("user") or r.get("author") or {})
        login = user.get("login") if isinstance(user, dict) else ""
        if login and login not in revisores:
            revisores.append(login)
        st_rev = str(r.get("state", "")).upper()
        if st_rev == "APPROVED":
            f = _fecha_corta(r.get("submitted_at") or r.get("submittedAt"))
            if f != PENDIENTE:
                aprob_fechas.append(f)
        elif st_rev == "CHANGES_REQUESTED":
            cambios_pedidos = True

    merged_at = raw.get("merged_at") or raw.get("mergedAt")
    raw_state = str(raw.get("state", "open")).lower()
    is_draft = bool(raw.get("draft") or raw.get("isDraft"))
    mergeable_state = str(raw.get("mergeable_state", "")).lower()

    if merged_at or raw_state == "merged":
        estado = "Fusionado"
    elif raw_state == "closed":
        estado = "Rechazado" if cambios_pedidos else "Cerrado"
    elif cambios_pedidos or mergeable_state in {"dirty", "blocked"}:
        estado = "Bloqueado"
    elif aprob_fechas and not is_draft:
        estado = "Aprobado"
    else:
        estado = "Abierto"

    archivos = [
        str(f.get("filename") or f.get("path") or "")
        for f in (files or raw.get("files") or [])
        if isinstance(f, dict) and (f.get("filename") or f.get("path"))
    ]
    user = raw.get("user") or raw.get("author") or {}
    autor = user.get("login") if isinstance(user, dict) else str(user or PENDIENTE)
    head = raw.get("head") or {}
    base = raw.get("base") or {}
    rama_origen = head.get("ref") if isinstance(head, dict) else (raw.get("headRefName") or PENDIENTE)
    rama_destino = base.get("ref") if isinstance(base, dict) else (raw.get("baseRefName") or PENDIENTE)

    numero = str(raw.get("number") or raw.get("id") or "")
    id_orig = str(raw.get("id") or f"{repositorio}#{numero}")

    return PRNormalizado(
        proveedor="github",
        id_original=id_orig,
        numero_original=numero or id_orig,
        url=str(raw.get("html_url") or raw.get("url") or ""),
        repositorio=repositorio,
        titulo=str(raw.get("title") or PENDIENTE),
        rama_origen=str(rama_origen or PENDIENTE),
        rama_destino=str(rama_destino or PENDIENTE),
        autor=str(autor or PENDIENTE),
        revisores=revisores,
        estado=estado,
        fecha_apertura=_fecha_corta(raw.get("created_at") or raw.get("createdAt")),
        fecha_aprobacion=aprob_fechas[-1] if aprob_fechas else PENDIENTE,
        fecha_merge=_fecha_corta(merged_at),
        archivos_afectados=archivos,
        componentes_afectados=_componentes_desde_archivos(archivos),
    )


class GitHubAdapter:
    nombre = "github"
    API = "https://api.github.com"

    def __init__(self, token: str = "", *, timeout: float = 15.0):
        self.token = token.strip()
        self.timeout = timeout

    def _get(self, ruta: str) -> Any:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "status-ia-streamlit",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(f"{self.API}{ruta}", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"[]")
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise ErrorIntegracionGit("Token de GitHub inválido o vencido (HTTP 401).") from e
            if e.code in (403, 404):
                raise ErrorIntegracionGit(
                    f"No se pudo leer el repositorio en GitHub (HTTP {e.code}). "
                    "Verifica GITHUB_TOKEN y el nombre dueño/repo."
                ) from e
            raise ErrorIntegracionGit(f"GitHub respondió HTTP {e.code}.") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ErrorIntegracionGit(f"Error de red al conectar con GitHub: {e}") from e

    def listar_prs(
        self,
        repositorio: str,
        *,
        estado: str = "all",
        incluir_detalles: bool = True,
        limite: int = 30,
    ) -> list[PRNormalizado]:
        repo = repositorio.strip()
        if "/" not in repo:
            raise ErrorIntegracionGit("El repositorio de GitHub debe tener formato dueño/repositorio.")
        crudos = self._get(
            f"/repos/{repo}/pulls?state={urllib.parse.quote(estado)}&per_page={min(max(1, limite), 100)}"
        )
        salida: list[PRNormalizado] = []
        for raw in crudos:
            num = raw.get("number")
            revs, files = [], []
            if incluir_detalles and num is not None:
                try:
                    revs = self._get(f"/repos/{repo}/pulls/{num}/reviews")
                    files = self._get(f"/repos/{repo}/pulls/{num}/files")
                except ErrorIntegracionGit:
                    pass
            salida.append(parse_github_pr(repo, raw, reviews=revs, files=files))
        return salida


# ---------- GITLAB ----------
def parse_gitlab_mr(
    proyecto: str,
    raw: dict[str, Any],
    *,
    approvals: dict[str, Any] | None = None,
    changes: dict[str, Any] | None = None,
) -> PRNormalizado:
    """Convierte un Merge Request de GitLab REST v4 a `PRNormalizado`."""
    state = str(raw.get("state", "opened")).lower()
    has_conflicts = bool(raw.get("has_conflicts"))
    blocking_ok = raw.get("blocking_discussions_resolved", True)
    is_draft = bool(raw.get("draft") or raw.get("work_in_progress"))
    approved_by = (approvals or {}).get("approved_by") or []
    aprobadores = [
        (a.get("user") or {}).get("username") or (a.get("user") or {}).get("name")
        for a in approved_by
        if isinstance(a, dict)
    ]
    revisores = list(
        dict.fromkeys(
            [
                *(
                    (r.get("username") or r.get("name") or "")
                    for r in (raw.get("reviewers") or [])
                    if isinstance(r, dict)
                ),
                *[x for x in aprobadores if x],
            ]
        )
    )
    if state == "merged":
        estado = "Fusionado"
    elif state == "closed":
        estado = "Cerrado"
    elif has_conflicts or (blocking_ok is False):
        estado = "Bloqueado"
    elif aprobadores and not is_draft:
        estado = "Aprobado"
    else:
        estado = "Abierto"

    archivos_raw = (changes or {}).get("changes") or raw.get("changes") or []
    archivos = [
        str(c.get("new_path") or c.get("old_path") or "")
        for c in archivos_raw
        if isinstance(c, dict) and (c.get("new_path") or c.get("old_path"))
    ]
    autor_obj = raw.get("author") or {}
    autor = (
        autor_obj.get("username") or autor_obj.get("name")
        if isinstance(autor_obj, dict)
        else str(autor_obj or PENDIENTE)
    )
    iid = str(raw.get("iid") or raw.get("id") or "")
    id_orig = str(raw.get("id") or f"{proyecto}!{iid}")

    return PRNormalizado(
        proveedor="gitlab",
        id_original=id_orig,
        numero_original=iid or id_orig,
        url=str(raw.get("web_url") or ""),
        repositorio=proyecto,
        titulo=str(raw.get("title") or PENDIENTE),
        rama_origen=str(raw.get("source_branch") or PENDIENTE),
        rama_destino=str(raw.get("target_branch") or PENDIENTE),
        autor=str(autor or PENDIENTE),
        revisores=[r for r in revisores if r],
        estado=estado,
        fecha_apertura=_fecha_corta(raw.get("created_at")),
        fecha_aprobacion=_fecha_corta(raw.get("updated_at")) if aprobadores else PENDIENTE,
        fecha_merge=_fecha_corta(raw.get("merged_at")),
        archivos_afectados=archivos,
        componentes_afectados=_componentes_desde_archivos(archivos),
    )


class GitLabAdapter:
    nombre = "gitlab"

    def __init__(self, token: str = "", *, base_url: str = "https://gitlab.com", timeout: float = 15.0):
        self.token = token.strip()
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, ruta: str) -> Any:
        headers = {"User-Agent": "status-ia-streamlit"}
        if self.token:
            headers["PRIVATE-TOKEN"] = self.token
        req = urllib.request.Request(f"{self.base_url}/api/v4{ruta}", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read() or b"[]")
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise ErrorIntegracionGit("Token de GitLab inválido o vencido (HTTP 401).") from e
            if e.code in (403, 404):
                raise ErrorIntegracionGit(
                    f"No se pudo leer el proyecto en GitLab (HTTP {e.code}). "
                    "Verifica GITLAB_TOKEN, GITLAB_URL y la ruta del proyecto."
                ) from e
            raise ErrorIntegracionGit(f"GitLab respondió HTTP {e.code}.") from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ErrorIntegracionGit(f"Error de red al conectar con GitLab: {e}") from e

    def listar_prs(
        self,
        repositorio: str,
        *,
        estado: str = "all",
        incluir_detalles: bool = True,
        limite: int = 30,
    ) -> list[PRNormalizado]:
        proyecto = repositorio.strip()
        if not proyecto:
            raise ErrorIntegracionGit("Debes indicar la ruta o ID del proyecto en GitLab.")
        enc = urllib.parse.quote(proyecto, safe="")
        crudos = self._get(
            f"/projects/{enc}/merge_requests?state={urllib.parse.quote(estado)}&per_page={min(max(1, limite), 100)}"
        )
        salida: list[PRNormalizado] = []
        for raw in crudos:
            iid = raw.get("iid")
            approvals, changes = {}, {}
            if incluir_detalles and iid is not None:
                try:
                    approvals = self._get(f"/projects/{enc}/merge_requests/{iid}/approvals")
                except ErrorIntegracionGit:
                    approvals = {}
                try:
                    changes = self._get(f"/projects/{enc}/merge_requests/{iid}/changes")
                except ErrorIntegracionGit:
                    changes = {}
            salida.append(parse_gitlab_mr(proyecto, raw, approvals=approvals, changes=changes))
        return salida


# ---------- SINCRONIZACIÓN DEDUPLICADA ----------
def sincronizar_prs_en_datos(
    datos: dict[str, Any],
    prs: list[PRNormalizado],
    *,
    producto_id: str = "",
    tarea_id: str = "",
    actor: str = "Sincronización Git",
    rol: str = ROL_EQUIPO,
) -> dict[str, Any]:
    """Inserta o actualiza una lista de `PRNormalizado` deduplicando por ID original."""
    creados: list[str] = []
    actualizados: list[str] = []
    for pr in prs:
        pr_id, es_nuevo = registrar_o_actualizar_pr(
            datos,
            proveedor=pr.proveedor,
            id_original=pr.id_original,
            numero_original=pr.numero_original,
            url=pr.url,
            repositorio=pr.repositorio,
            titulo=pr.titulo,
            rama_origen=pr.rama_origen,
            rama_destino=pr.rama_destino,
            autor=pr.autor,
            revisores=pr.revisores,
            estado=pr.estado,
            fecha_apertura=pr.fecha_apertura,
            fecha_aprobacion=pr.fecha_aprobacion,
            fecha_merge=pr.fecha_merge,
            archivos_afectados=pr.archivos_afectados,
            componentes_afectados=pr.componentes_afectados,
            producto_id=producto_id,
            tarea_id=tarea_id,
            actor=actor,
            rol=rol,
        )
        (creados if es_nuevo else actualizados).append(pr_id)
    return {"creados": creados, "actualizados": actualizados, "total_procesados": len(prs)}
