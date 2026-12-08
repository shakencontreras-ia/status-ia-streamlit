"""Almacenamiento durable de archivos JSON en disco local o en una rama dedicada de GitHub.

Reutilizado por `subtareas.py` (`data/subtareas.json`) y `pm_ui.py` (`data/portafolio_pm.json`)
para sobrevivir al sistema de archivos efímero de Streamlit Cloud sin disparar redespliegues en `main`.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Protocol

_REINTENTOS = 3


class ErrorAlmacen(Exception):
    """Error al leer o escribir datos persistentes; el mensaje está en español."""


class Almacen(Protocol):
    def leer(self) -> dict: ...

    def modificar(self, cambio: Callable[[dict], None]) -> dict: ...


class AlmacenLocal:
    """JSON en disco: ideal para desarrollo, CI y pruebas locales."""

    def __init__(
        self,
        ruta: str | Path,
        *,
        normalizador: Callable[[object], dict] | None = None,
        etiqueta: str = "datos",
    ):
        self.ruta = Path(ruta)
        self._normalizar = normalizador or (lambda crudo: crudo if isinstance(crudo, dict) else {})
        self._etiqueta = etiqueta

    def leer(self) -> dict:
        if not self.ruta.exists():
            return self._normalizar(None)
        try:
            return self._normalizar(json.loads(self.ruta.read_text(encoding="utf-8")))
        except json.JSONDecodeError as exc:
            raise ErrorAlmacen(f"El archivo de {self._etiqueta} está dañado (JSON inválido).") from exc

    def modificar(self, cambio: Callable[[dict], None]) -> dict:
        datos = self.leer()
        cambio(datos)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return datos


class AlmacenGitHub:
    """JSON en una rama de datos en GitHub (Contents API) con reintento ante choque de versión."""

    API = "https://api.github.com"

    def __init__(
        self,
        token: str,
        repo: str,
        rama: str,
        ruta: str,
        *,
        timeout: float = 15.0,
        normalizador: Callable[[object], dict] | None = None,
        mensaje_commit: str = "Actualización de datos desde Status IA",
        etiqueta: str = "datos",
    ):
        self.token = token
        self.repo = repo
        self.rama = rama
        self.ruta = ruta
        self.timeout = timeout
        self._normalizar = normalizador or (lambda crudo: crudo if isinstance(crudo, dict) else {})
        self._mensaje_commit = mensaje_commit
        self._etiqueta = etiqueta

    def _http(self, metodo: str, ruta: str, cuerpo: dict | None = None) -> tuple[int, dict]:
        req = urllib.request.Request(
            f"{self.API}{ruta}",
            method=metodo,
            data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "status-ia-streamlit",
                **({"Content-Type": "application/json"} if cuerpo is not None else {}),
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            try:
                detalle = json.loads(e.read() or b"{}")
            except json.JSONDecodeError:
                detalle = {}
            return e.code, detalle
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise ErrorAlmacen(f"No se pudo conectar con GitHub ({e}).") from e

    def _fallo(self, codigo: int, accion: str) -> ErrorAlmacen:
        if codigo == 401:
            motivo = "el token de GitHub es inválido o venció"
        elif codigo in (403, 404):
            motivo = (
                f"el token no tiene permiso de escritura sobre {self.repo} "
                "(Contents: Read and write) o el repositorio no existe"
            )
        else:
            motivo = f"GitHub respondió con el código {codigo}"
        return ErrorAlmacen(f"No se pudo {accion}: {motivo}.")

    def _ruta_archivo(self) -> str:
        return f"/repos/{self.repo}/contents/{self.ruta}"

    def _leer_con_sha(self) -> tuple[dict, str | None]:
        codigo, js = self._http("GET", f"{self._ruta_archivo()}?ref={self.rama}")
        if codigo == 200:
            try:
                crudo = json.loads(base64.b64decode(js.get("content", "")).decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError) as exc:
                raise ErrorAlmacen(f"El archivo de {self._etiqueta} está dañado (JSON inválido).") from exc
            return self._normalizar(crudo), js.get("sha")
        if codigo == 404:
            codigo_repo, _ = self._http("GET", f"/repos/{self.repo}")
            if codigo_repo != 200:
                raise self._fallo(codigo_repo, f"leer {self._etiqueta}")
            return self._normalizar(None), None
        raise self._fallo(codigo, f"leer {self._etiqueta}")

    def leer(self) -> dict:
        return self._leer_con_sha()[0]

    def _asegurar_rama(self) -> None:
        codigo, _ = self._http("GET", f"/repos/{self.repo}/git/ref/heads/{self.rama}")
        if codigo == 200:
            return
        if codigo != 404:
            raise self._fallo(codigo, f"revisar la rama de {self._etiqueta}")
        codigo, repo = self._http("GET", f"/repos/{self.repo}")
        if codigo != 200:
            raise self._fallo(codigo, f"crear la rama de {self._etiqueta}")
        base = repo.get("default_branch", "main")
        codigo, ref = self._http("GET", f"/repos/{self.repo}/git/ref/heads/{base}")
        if codigo != 200:
            raise self._fallo(codigo, f"crear la rama de {self._etiqueta}")
        codigo, _ = self._http(
            "POST",
            f"/repos/{self.repo}/git/refs",
            {"ref": f"refs/heads/{self.rama}", "sha": ref["object"]["sha"]},
        )
        if codigo not in (200, 201, 422):  # 422: otra persona la creó a la vez
            raise self._fallo(codigo, f"crear la rama de {self._etiqueta}")

    def modificar(self, cambio: Callable[[dict], None]) -> dict:
        self._asegurar_rama()
        for intento in range(_REINTENTOS):
            datos, sha = self._leer_con_sha()
            cambio(datos)
            cuerpo: dict[str, object] = {
                "message": self._mensaje_commit,
                "content": base64.b64encode(
                    (json.dumps(datos, ensure_ascii=False, indent=2) + "\n").encode()
                ).decode(),
                "branch": self.rama,
            }
            if sha:
                cuerpo["sha"] = sha
            codigo, _ = self._http("PUT", self._ruta_archivo(), cuerpo)
            if codigo in (200, 201):
                return datos
            if codigo in (409, 422) and intento < _REINTENTOS - 1:
                continue  # alguien guardó antes: se vuelve a leer y se reaplica el cambio
            if codigo in (409, 422):
                raise ErrorAlmacen("Otra persona guardó al mismo tiempo; inténtalo de nuevo.")
            raise self._fallo(codigo, f"guardar {self._etiqueta}")
        raise ErrorAlmacen(f"No se pudo guardar {self._etiqueta}.")
