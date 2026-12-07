"""Subtareas agregadas desde la app: almacenamiento durable y mezcla con las del status.md.

Streamlit Cloud no tiene disco persistente y el status.md se vuelve a subir cada vez, así que
las subtareas creadas en la app viven en un JSON dentro del repositorio de GitHub
(`data/subtareas.json`), escrito con la API de contenidos. Se guardan en una rama aparte
(por defecto `subtareas-data`) para que cada cambio NO reinicie la app: Streamlit Cloud solo
se redespliega cuando se empuja a la rama que sirve la app.

Funciones puras (sin Streamlit): el módulo `paginas/subtareas_ui.py` aporta secretos y pantalla.
"""

from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol

from status_ia import StatusIA, Subtarea

REPO_POR_DEFECTO = "shakencontreras-ia/status-ia-streamlit"
RAMA_POR_DEFECTO = "subtareas-data"
RUTA_POR_DEFECTO = "data/subtareas.json"
_REINTENTOS = 3

Datos = dict  # {"version": 1, "subtareas": {desarrollador: {producto: [subtarea, ...]}}}


class ErrorAlmacen(Exception):
    """Error al leer o escribir las subtareas; el mensaje está en español y es apto para mostrar."""


def vacio() -> Datos:
    return {"version": 1, "subtareas": {}}


# ---------- configuración ----------
@dataclass(frozen=True)
class Config:
    token: str = ""
    repo: str = REPO_POR_DEFECTO
    rama: str = RAMA_POR_DEFECTO
    ruta: str = RUTA_POR_DEFECTO
    local: str = ""  # ruta de un JSON local (pruebas); sustituye a GitHub
    password: str = ""

    @property
    def almacen_listo(self) -> bool:
        return bool(self.local or self.token)

    @property
    def puede_editar(self) -> bool:
        return self.almacen_listo and bool(self.password)


def desde_secretos(leer: Callable[[str], str]) -> Config:
    """Arma la configuración con `leer(nombre)` (secretos de Streamlit o variables de entorno).

    GITHUB_TOKEN (o SUBTAREAS_GITHUB_TOKEN si ya se usa GITHUB_TOKEN para otra cosa) y
    TEAM_PASSWORD son los dos secretos que hacen falta; el resto es opcional.
    """
    return Config(
        token=leer("SUBTAREAS_GITHUB_TOKEN") or leer("GITHUB_TOKEN"),
        repo=leer("SUBTAREAS_REPO") or REPO_POR_DEFECTO,
        rama=leer("SUBTAREAS_BRANCH") or RAMA_POR_DEFECTO,
        ruta=leer("SUBTAREAS_PATH") or RUTA_POR_DEFECTO,
        local=leer("SUBTAREAS_LOCAL"),
        password=leer("TEAM_PASSWORD"),
    )


# ---------- almacenes ----------
class Almacen(Protocol):
    def leer(self) -> Datos: ...

    def modificar(self, cambio: Callable[[Datos], None]) -> Datos: ...


def _normalizar(crudo: object) -> Datos:
    if not isinstance(crudo, dict) or not isinstance(crudo.get("subtareas"), dict):
        return vacio()
    return crudo


class AlmacenLocal:
    """JSON en disco: para desarrollo y pruebas locales."""

    def __init__(self, ruta: str | Path):
        self.ruta = Path(ruta)

    def leer(self) -> Datos:
        if not self.ruta.exists():
            return vacio()
        try:
            return _normalizar(json.loads(self.ruta.read_text(encoding="utf-8")))
        except json.JSONDecodeError as exc:
            raise ErrorAlmacen("El archivo de subtareas está dañado (JSON inválido).") from exc

    def modificar(self, cambio: Callable[[Datos], None]) -> Datos:
        datos = self.leer()
        cambio(datos)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return datos


class AlmacenGitHub:
    """JSON en un repositorio de GitHub (API de contenidos), con reintento si hay choque de versión."""

    API = "https://api.github.com"

    def __init__(self, token: str, repo: str, rama: str, ruta: str, *, timeout: float = 15.0):
        self.token, self.repo, self.rama, self.ruta, self.timeout = token, repo, rama, ruta, timeout

    # --- HTTP ---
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
            motivo = (f"el token no tiene permiso de escritura sobre {self.repo} "
                      "(Contents: Read and write) o el repositorio no existe")
        else:
            motivo = f"GitHub respondió con el código {codigo}"
        return ErrorAlmacen(f"No se pudo {accion}: {motivo}.")

    # --- archivo ---
    def _ruta_archivo(self) -> str:
        return f"/repos/{self.repo}/contents/{self.ruta}"

    def _leer_con_sha(self) -> tuple[Datos, str | None]:
        codigo, js = self._http("GET", f"{self._ruta_archivo()}?ref={self.rama}")
        if codigo == 200:
            try:
                crudo = json.loads(base64.b64decode(js.get("content", "")).decode("utf-8") or "{}")
            except (ValueError, UnicodeDecodeError) as exc:
                raise ErrorAlmacen("El archivo de subtareas está dañado (JSON inválido).") from exc
            return _normalizar(crudo), js.get("sha")
        if codigo == 404:
            codigo_repo, _ = self._http("GET", f"/repos/{self.repo}")
            if codigo_repo != 200:
                raise self._fallo(codigo_repo, "leer las subtareas")
            return vacio(), None
        raise self._fallo(codigo, "leer las subtareas")

    def leer(self) -> Datos:
        return self._leer_con_sha()[0]

    def _asegurar_rama(self) -> None:
        codigo, _ = self._http("GET", f"/repos/{self.repo}/git/ref/heads/{self.rama}")
        if codigo == 200:
            return
        if codigo != 404:
            raise self._fallo(codigo, "revisar la rama de subtareas")
        codigo, repo = self._http("GET", f"/repos/{self.repo}")
        if codigo != 200:
            raise self._fallo(codigo, "crear la rama de subtareas")
        base = repo.get("default_branch", "main")
        codigo, ref = self._http("GET", f"/repos/{self.repo}/git/ref/heads/{base}")
        if codigo != 200:
            raise self._fallo(codigo, "crear la rama de subtareas")
        codigo, _ = self._http("POST", f"/repos/{self.repo}/git/refs",
                               {"ref": f"refs/heads/{self.rama}", "sha": ref["object"]["sha"]})
        if codigo not in (200, 201, 422):  # 422: otra persona la creó a la vez
            raise self._fallo(codigo, "crear la rama de subtareas")

    def modificar(self, cambio: Callable[[Datos], None]) -> Datos:
        self._asegurar_rama()
        for intento in range(_REINTENTOS):
            datos, sha = self._leer_con_sha()
            cambio(datos)
            cuerpo = {
                "message": "Subtareas: actualización desde la app",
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
            raise self._fallo(codigo, "guardar la subtarea")
        raise ErrorAlmacen("No se pudo guardar la subtarea.")


def almacen(cfg: Config) -> Almacen | None:
    if cfg.local:
        return AlmacenLocal(cfg.local)
    if cfg.token:
        return AlmacenGitHub(cfg.token, cfg.repo, cfg.rama, cfg.ruta)
    return None


# ---------- operaciones sobre los datos ----------
def _clave(texto: str) -> str:
    return " ".join(str(texto).split()).casefold()


def _lista(datos: Datos, dev: str, producto: str, *, crear: bool = False) -> list[dict]:
    """Lista de subtareas de (dev, producto); empareja sin distinguir mayúsculas ni espacios."""
    por_dev = datos["subtareas"]
    dev_real = next((d for d in por_dev if _clave(d) == _clave(dev)), dev)
    productos = por_dev.setdefault(dev_real, {}) if crear else por_dev.get(dev_real, {})
    prod_real = next((p for p in productos if _clave(p) == _clave(producto)), producto)
    if crear:
        return productos.setdefault(prod_real, [])
    return productos.get(prod_real, [])


def agregar(datos: Datos, dev: str, producto: str, texto: str, *, responsable: str = "",
            fecha: str = "", por: str = "") -> str:
    """Agrega una subtarea y devuelve su id."""
    texto = " ".join(texto.split())
    if not texto:
        raise ValueError("La subtarea no puede estar vacía.")
    nueva = {
        "id": uuid.uuid4().hex[:10],
        "texto": texto,
        "hecha": False,
        "responsable": responsable.strip().lstrip("@"),
        "fecha": fecha,
        "creada": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "por": por,
    }
    _lista(datos, dev, producto, crear=True).append(nueva)
    return nueva["id"]


def marcar(datos: Datos, dev: str, producto: str, id_: str, hecha: bool) -> bool:
    for s in _lista(datos, dev, producto):
        if s.get("id") == id_:
            s["hecha"] = hecha
            return True
    return False


def eliminar(datos: Datos, dev: str, producto: str, id_: str) -> bool:
    lista = _lista(datos, dev, producto)
    antes = len(lista)
    lista[:] = [s for s in lista if s.get("id") != id_]
    return len(lista) < antes


def fusionar(status: StatusIA, datos: Datos | None) -> dict[str, dict[str, list[Subtarea]]]:
    """Subtareas del status.md + las de la app, por desarrollador y producto (solo con subtareas).

    Las del status.md van primero y son de solo lectura; las de la app se editan desde la app.
    Las subtareas guardadas de un producto que ya no está en el status.md no se muestran.
    """
    out: dict[str, dict[str, list[Subtarea]]] = {}
    for dev, d in status.detalle.items():
        if d.tabla.empty:
            continue
        for producto in dict.fromkeys(d.tabla["Producto"]):
            subs = list((getattr(d, "subtareas", None) or {}).get(producto, []))
            if datos:
                en_status = {_clave(t) for s in subs for t in (s.texto, texto_exportado(s))}
                subs += [
                    Subtarea(
                        texto=str(s.get("texto", "")),
                        hecha=bool(s.get("hecha")),
                        responsable=str(s.get("responsable", "") or ""),
                        fecha=str(s.get("fecha", "") or ""),
                        origen="app",
                        id=str(s.get("id", "")),
                    )
                    for s in _lista(datos, dev, producto)
                    if str(s.get("texto", "")).strip()
                    and _clave(str(s.get("texto", ""))) not in en_status
                    and _clave(texto_exportado_dict(s)) not in en_status
                ]
            if subs:
                out.setdefault(dev, {})[producto] = subs
    return out


def texto_exportado(s: Subtarea) -> str:
    """Texto de una subtarea tal como se escribe en el status.md (responsable y fecha al final)."""
    extra = ", ".join(x for x in (s.responsable, f"hasta {s.fecha}" if s.fecha else "") if x)
    return f"{s.texto} ({extra})" if extra else s.texto


def texto_exportado_dict(s: dict) -> str:
    return texto_exportado(Subtarea(texto=str(s.get("texto", "")),
                                    responsable=str(s.get("responsable", "") or ""),
                                    fecha=str(s.get("fecha", "") or "")))


def _bloque(por_producto: dict[str, list[Subtarea]]) -> list[str]:
    lineas = ["#### Subtareas", ""]
    for producto, subs in por_producto.items():
        lineas.append(f"- **{producto}**")
        lineas += [f"  - [{'x' if s.hecha else ' '}] {texto_exportado(s)}" for s in subs]
    return lineas


def exportar_md(texto: str, status: StatusIA, datos: Datos | None) -> str:
    """El status.md con las subtareas de la app escritas en los bloques `#### Subtareas`.

    Solo se reescribe el bloque de quien tiene subtareas agregadas desde la app; el resto del
    archivo (y los bloques de los demás) queda tal cual. Sin subtareas de la app devuelve el
    texto original sin cambios.
    """
    fusion = fusionar(status, datos)
    lineas = texto.split("\n")
    inicio = next((i for i, x in enumerate(lineas) if x.strip() == "## Detalle por desarrollador"),
                  None)
    if inicio is None:
        return texto
    cabeceras = [i for i in range(inicio + 1, len(lineas)) if re.match(r"^### (?!#)", lineas[i])]
    for k in reversed(range(len(cabeceras))):
        i = cabeceras[k]
        dev = lineas[i][4:].strip()
        d = status.detalle.get(dev)
        if d is None:
            continue
        fin = next((j for j in range(i + 1, len(lineas)) if re.match(r"^#{1,3} (?!#)", lineas[j])),
                   len(lineas))
        propias = fusion.get(dev, {})
        if not any(s.origen == "app" for subs in propias.values() for s in subs):
            continue
        cuerpo = lineas[i + 1 : fin]
        sin_bloque, en_bloque = [], False
        for linea in cuerpo:
            if linea.startswith("#"):
                en_bloque = bool(re.match(r"^####\s+subtareas\s*$", linea.strip(), re.IGNORECASE))
            if not en_bloque:
                sin_bloque.append(linea)
        while sin_bloque and not sin_bloque[-1].strip():
            sin_bloque.pop()
        completo = {**propias, **(getattr(d, "subtareas_huerfanas", None) or {})}
        nuevo = [*sin_bloque, "", *_bloque(completo)]
        if fin < len(lineas):
            nuevo.append("")
        lineas[i + 1 : fin] = nuevo
    return "\n".join(lineas)


def conteo(subs: list[Subtarea]) -> tuple[int, int]:
    """(hechas, total)."""
    return sum(s.hecha for s in subs), len(subs)


def conteo_total(por_producto: dict[str, list[Subtarea]]) -> tuple[int, int]:
    hechas = total = 0
    for subs in por_producto.values():
        h, t = conteo(subs)
        hechas, total = hechas + h, total + t
    return hechas, total
