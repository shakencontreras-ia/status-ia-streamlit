"""Subtareas agregadas desde la app: almacenamiento durable y mezcla con las del status.md.

Streamlit Cloud no tiene disco persistente y el status.md se vuelve a subir cada vez, así que
las subtareas creadas en la app viven en un JSON dentro del repositorio de GitHub
(`data/subtareas.json`), escrito con la API de contenidos. Se guardan en una rama aparte
(por defecto `subtareas-data`) para que cada cambio NO reinicie la app: Streamlit Cloud solo
se redespliega cuando se empuja a la rama que sirve la app.

Funciones puras (sin Streamlit): el módulo `paginas/subtareas_ui.py` aporta secretos y pantalla.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from almacen_json import Almacen, AlmacenGitHub as _BaseGitHub, AlmacenLocal as _BaseLocal, ErrorAlmacen
from status_ia import StatusIA, Subtarea

REPO_POR_DEFECTO = "shakencontreras-ia/status-ia-streamlit"
RAMA_POR_DEFECTO = "subtareas-data"
RUTA_POR_DEFECTO = "data/subtareas.json"

Datos = dict  # {"version": 1, "subtareas": {desarrollador: {producto: [subtarea, ...]}}}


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
def _normalizar(crudo: object) -> Datos:
    if not isinstance(crudo, dict) or not isinstance(crudo.get("subtareas"), dict):
        return vacio()
    return crudo


class AlmacenLocal(_BaseLocal):
    """JSON en disco: para desarrollo y pruebas locales."""

    def __init__(self, ruta: str | Path):
        super().__init__(ruta, normalizador=_normalizar, etiqueta="las subtareas")


class AlmacenGitHub(_BaseGitHub):
    """JSON en un repositorio de GitHub (API de contenidos), con reintento si hay choque de versión."""

    def __init__(self, token: str, repo: str, rama: str, ruta: str, *, timeout: float = 15.0):
        super().__init__(
            token,
            repo,
            rama,
            ruta,
            timeout=timeout,
            normalizador=_normalizar,
            mensaje_commit="Subtareas: actualización desde la app",
            etiqueta="las subtareas",
        )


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
