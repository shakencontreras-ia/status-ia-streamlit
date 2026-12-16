"""Status IA: lectura del status.md que exporta el portafolio (botón "⤓ status.md").

Funciones puras (sin Streamlit) para convertir el Markdown en estructuras y DataFrames,
más el guardado del último status.md cargado desde la app.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field, fields
from pathlib import Path

import pandas as pd

# data/status.md (no se versiona: ver .gitignore)
STATUS_PATH = Path(__file__).resolve().parent / "data" / "status.md"

ESTADO_COLOR: dict[str, str] = {
    "Bloqueado": "#dc2626",
    "Freezado": "#64748b",
    "Pendiente": "#a16207",
    "En desarrollo": "#2563eb",
    "Elaborando": "#7c3aed",
    "QA": "#0891b2",
    "Testing": "#0d9488",
    "Fixing bugs": "#ea580c",
    "Producción": "#16a34a",
}

AREA_ESTADO_COLOR: dict[str, str] = {
    "Activa": "#2563eb",
    "En desarrollo": "#0891b2",
    "En riesgo": "#f59e0b",
    "Pausada": "#64748b",
    "Cerrada": "#cbd5e1",
}
AREA_ESTADOS_ACTIVOS: frozenset[str] = frozenset({"Activa", "En desarrollo"})
AREA_ESTADOS_CERRADOS: frozenset[str] = frozenset({"Cerrada"})

_AREA_ESTADO_ALIAS: dict[str, str] = {
    "activa": "Activa",
    "activo": "Activa",
    "produccion": "Activa",
    "en produccion": "Activa",
    "en desarrollo": "En desarrollo",
    "desarrollo": "En desarrollo",
    "en curso": "En desarrollo",
    "piloto": "En desarrollo",
    "qa": "En desarrollo",
    "testing": "En desarrollo",
    "en riesgo": "En riesgo",
    "riesgo": "En riesgo",
    "bloqueada": "En riesgo",
    "bloqueado": "En riesgo",
    "alerta": "En riesgo",
    "pausada": "Pausada",
    "pausado": "Pausada",
    "pendiente": "Pausada",
    "freezada": "Pausada",
    "freezado": "Pausada",
    "en espera": "Pausada",
    "cerrada": "Cerrada",
    "cerrado": "Cerrada",
    "finalizada": "Cerrada",
    "finalizado": "Cerrada",
    "completada": "Cerrada",
    "completado": "Cerrada",
    "terminada": "Cerrada",
    "terminado": "Cerrada",
}

_FECHA = re.compile(r"\d{4}-\d{2}-\d{2}")
_MESES_ESTIMADOS = 3


@dataclass
class Subtarea:
    """Subtarea de un producto: viene del status.md o fue agregada desde la app."""

    texto: str
    hecha: bool = False
    responsable: str = ""
    fecha: str = ""  # AAAA-MM-DD o ""
    origen: str = "status"  # "status" (solo lectura) | "app" (editable)
    id: str = ""


@dataclass
class Desarrollador:
    desc: str
    ausencias: str
    tabla: pd.DataFrame
    subtareas: dict[str, list[Subtarea]] = field(default_factory=dict)  # producto → subtareas
    # subtareas cuyo producto no está en la tabla (nombre mal escrito): se avisan, no se pierden
    subtareas_huerfanas: dict[str, list[Subtarea]] = field(default_factory=dict)


@dataclass
class IniciativaArea:
    """Iniciativa dentro de un área en el bloque opcional 'Qué estamos haciendo, por área'."""

    nombre: str
    estado: str = "Activa"


@dataclass
class AreaIniciativas:
    """Agrupación de iniciativas por área."""

    nombre: str
    iniciativas: list[IniciativaArea] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.iniciativas)

    @property
    def activas(self) -> int:
        return sum(1 for i in self.iniciativas if i.estado in AREA_ESTADOS_ACTIVOS)

    @property
    def cerradas(self) -> int:
        return sum(1 for i in self.iniciativas if i.estado in AREA_ESTADOS_CERRADOS)


@dataclass
class StatusIA:
    generado: str
    resumen: list[str]
    atencion: dict[str, list[str]]
    capacidad: pd.DataFrame
    capacidad_nota: str
    detalle: dict[str, Desarrollador]
    prodqa: list[str] = field(default_factory=list)
    areas: list[AreaIniciativas] = field(default_factory=list)

    def resumen_valor(self, clave: str) -> str:
        for linea in self.resumen:
            if linea.lower().startswith(clave.lower()):
                return linea.split(":", 1)[1].strip()
        return "—"

    def productos(self) -> pd.DataFrame:
        """Todas las filas de detalle con la columna Desarrollador."""
        partes = [
            d.tabla.assign(Desarrollador=n) for n, d in self.detalle.items() if not d.tabla.empty
        ]
        return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame()


def _campos(cls: type) -> tuple[str, ...]:
    return tuple(f.name for f in fields(cls))


# Cambia sola cuando cambian los campos de las clases: sirve de clave de caché para que un
# objeto guardado con una versión anterior del código nunca se reutilice tras un despliegue.
ESQUEMA = (
    _campos(StatusIA),
    _campos(Desarrollador),
    _campos(Subtarea),
    _campos(AreaIniciativas),
    _campos(IniciativaArea),
)


def vigente(status: object) -> bool:
    """¿El objeto tiene todos los campos de la versión actual? (False si viene de código viejo)."""
    if not isinstance(status, StatusIA) or not all(hasattr(status, c) for c in ESQUEMA[0]):
        return False
    return all(
        isinstance(d, Desarrollador) and all(hasattr(d, c) for c in ESQUEMA[1])
        for d in status.detalle.values()
    )


# ---------- almacenamiento ----------
def cargar() -> str:
    return STATUS_PATH.read_text(encoding="utf-8") if STATUS_PATH.exists() else ""


def guardar(texto: str) -> None:
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATUS_PATH.write_text(texto, encoding="utf-8")


def es_status(texto: str) -> bool:
    return bool(re.search(r"^Generado:", texto, re.MULTILINE))


# ---------- parser ----------
def secciones(md: str, nivel: int) -> dict[str, str]:
    """Divide el texto por encabezados de un nivel (## o ###)."""
    marca = "#" * nivel + " "
    out: dict[str, str] = {}
    actual: str | None = None
    buf: list[str] = []
    for line in md.splitlines():
        if line.startswith(marca) and not line.startswith(marca + "#"):
            if actual is not None:
                out[actual] = "\n".join(buf).strip()
            actual, buf = line[len(marca) :].strip(), []
        elif actual is not None:
            buf.append(line)
    if actual is not None:
        out[actual] = "\n".join(buf).strip()
    return out


def tabla(texto: str) -> pd.DataFrame:
    filas = [linea.strip() for linea in texto.splitlines() if linea.strip().startswith("|")]
    if len(filas) < 2:
        return pd.DataFrame()

    def celdas(linea: str) -> list[str]:
        return [c.strip() for c in linea.strip("|").split("|")]

    cab = celdas(filas[0])
    datos = [c for c in (celdas(f) for f in filas[2:]) if len(c) == len(cab)]
    return pd.DataFrame(datos, columns=cab)


def vinetas(texto: str) -> list[str]:
    return [linea[2:].strip() for linea in texto.splitlines() if linea.startswith("- ")]


def pct(valor: object) -> int:
    m = re.search(r"-?\d+", str(valor))
    return int(m.group()) if m else 0


# Subtareas: bloque opcional "#### Subtareas" al final de la sección de cada desarrollador.
#   #### Subtareas
#
#   - **Nombre del producto**
#     - [x] Subtarea hecha
#     - [ ] Subtarea pendiente
_BLOQUE_SUBTAREAS = re.compile(r"^####\s+subtareas\s*$", re.IGNORECASE)
_PRODUCTO_SUB = re.compile(r"^\s*[-*+]\s+\*\*(.+?)\*\*\s*:?\s*$")
_SUBTAREA = re.compile(r"^\s*[-*+]\s+\[([ xX])\]\s*(.*)$")
SIN_PRODUCTO = "(sin producto)"


def _clave_producto(nombre: str) -> str:
    return " ".join(nombre.split()).casefold()


def _extraer_subtareas(cuerpo: str) -> tuple[str, list[tuple[str, Subtarea]]]:
    """Separa el bloque "#### Subtareas" del resto del cuerpo de un desarrollador.

    Devuelve (cuerpo sin el bloque, [(nombre del producto tal como se escribió, subtarea)]).
    """
    resto: list[str] = []
    subs: list[tuple[str, Subtarea]] = []
    en_bloque, producto = False, SIN_PRODUCTO
    for linea in cuerpo.splitlines():
        if linea.startswith("#"):
            en_bloque = bool(_BLOQUE_SUBTAREAS.match(linea.strip()))
            producto = SIN_PRODUCTO
            if not en_bloque:
                resto.append(linea)
            continue
        if not en_bloque:
            resto.append(linea)
            continue
        if m := _PRODUCTO_SUB.match(linea):
            producto = m.group(1).strip()
        elif m := _SUBTAREA.match(linea):
            if m.group(2).strip():
                subs.append((producto, Subtarea(texto=m.group(2).strip(),
                                                hecha=m.group(1).lower() == "x")))
    return "\n".join(resto), subs


def _asignar_subtareas(
    tabla_: pd.DataFrame, subs: list[tuple[str, Subtarea]]
) -> tuple[dict[str, list[Subtarea]], dict[str, list[Subtarea]]]:
    """Reparte las subtareas entre los productos de la tabla (sin distinguir mayúsculas).

    Devuelve (por producto de la tabla, de productos que no existen en la tabla).
    """
    reales = {}
    if not tabla_.empty and "Producto" in tabla_:
        for nombre in tabla_["Producto"]:
            reales.setdefault(_clave_producto(nombre), nombre)
    ok: dict[str, list[Subtarea]] = {}
    huerfanas: dict[str, list[Subtarea]] = {}
    for nombre, sub in subs:
        real = reales.get(_clave_producto(nombre))
        (ok if real else huerfanas).setdefault(real or nombre, []).append(sub)
    return ok, huerfanas


def _normalizar_clave(texto: str) -> str:
    sin_acentos = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    return " ".join(sin_acentos.split()).casefold()


def _normalizar_estado_area(raw: str) -> str:
    limpio = raw.strip()
    if not limpio:
        return "Activa"
    return _AREA_ESTADO_ALIAS.get(_normalizar_clave(limpio), limpio)


def _parse_areas(h2: dict[str, str]) -> list[AreaIniciativas]:
    """Extrae el bloque opcional '## Qué estamos haciendo, por área'."""
    objetivo = _normalizar_clave("Qué estamos haciendo, por área")
    bloque = next((v for k, v in h2.items() if _normalizar_clave(k) == objetivo), "")
    if not bloque:
        return []
    areas: list[AreaIniciativas] = []
    for nombre_area, cuerpo in secciones(bloque, 3).items():
        iniciativas: list[IniciativaArea] = []
        for item in vinetas(cuerpo):
            if "·" in item:
                nombre_ini, estado_raw = item.rsplit("·", 1)
                nombre_ini = nombre_ini.strip()
                estado = _normalizar_estado_area(estado_raw)
            else:
                nombre_ini, estado = item.strip(), "Activa"
            if nombre_ini:
                iniciativas.append(IniciativaArea(nombre=nombre_ini, estado=estado))
        if iniciativas:
            areas.append(AreaIniciativas(nombre=nombre_area.strip(), iniciativas=iniciativas))
    return areas


def parse(md: str) -> StatusIA:
    g = re.search(r"^Generado:\s*(.+)$", md, re.MULTILINE)
    h2 = secciones(md, 2)
    detalle: dict[str, Desarrollador] = {}
    for dev, cuerpo in secciones(h2.get("Detalle por desarrollador", ""), 3).items():
        cuerpo, bloque = _extraer_subtareas(cuerpo)
        lineas = [x for x in cuerpo.splitlines() if x.strip() and not x.startswith("|")]
        aus = next((x.split(":", 1)[1].strip() for x in lineas if x.startswith("Ausencias:")), "")
        desc = " ".join(x for x in lineas if not x.startswith("Ausencias:"))
        t = tabla(cuerpo)
        subs, huerfanas = _asignar_subtareas(t, bloque)
        detalle[dev] = Desarrollador(desc=desc, ausencias=aus, tabla=t, subtareas=subs,
                                     subtareas_huerfanas=huerfanas)
    cap = h2.get("Capacidad", "")
    return StatusIA(
        generado=g.group(1).strip() if g else "—",
        resumen=vinetas(h2.get("Resumen", "")),
        atencion={
            k: [v for v in vinetas(t) if v != "Ninguno"]
            for k, t in secciones(h2.get("Requiere atención", ""), 3).items()
        },
        capacidad=tabla(cap),
        capacidad_nota=next((x for x in cap.splitlines() if x.startswith("Con capacidad")), ""),
        detalle=detalle,
        prodqa=[v for v in vinetas(h2.get("Producción y QA", "")) if v != "Ninguno"],
        areas=_parse_areas(h2),
    )


# ---------- salud del equipo ----------
@dataclass
class Salud:
    nivel: str  # "verde" | "ámbar" | "rojo"
    resumen: str
    senales: list[tuple[str, int, str]]  # (etiqueta, cantidad, tono)

    @property
    def titulo(self) -> str:
        return f"Equipo en {self.nivel}"


def _conteo(status: StatusIA, prefijo: str) -> int:
    return sum(len(v) for k, v in status.atencion.items() if k.startswith(prefijo))


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def _unir(partes: list[str]) -> str:
    return partes[0] if len(partes) == 1 else ", ".join(partes[:-1]) + " y " + partes[-1]


def salud(status: StatusIA) -> Salud:
    """Semáforo del equipo a partir de "Requiere atención".

    Rojo: alguna fecha vencida, 2+ bloqueados o 3+ personas sobre su cupo.
    Ámbar: algún bloqueo, sobrecarga o vencimiento en ≤21 días. Verde: nada de eso.
    """
    bloq = _conteo(status, "Bloqueados")
    venc = _conteo(status, "Fechas vencidas")
    prox = _conteo(status, "Vencen en")
    cupo = _conteo(status, "Desarrolladores sobre su cupo")
    if venc or bloq >= 2 or cupo >= 3:
        nivel = "rojo"
    elif bloq or cupo or prox:
        nivel = "ámbar"
    else:
        nivel = "verde"
    partes = [
        txt
        for n, txt in [
            (venc, _plural(venc, "fecha vencida", "fechas vencidas")),
            (bloq, _plural(bloq, "producto bloqueado", "productos bloqueados")),
            (cupo, _plural(cupo, "desarrollador sobre su cupo", "desarrolladores sobre su cupo")),
            (prox, _plural(prox, "entrega vence en ≤21 días", "entregas vencen en ≤21 días")),
        ]
        if n
    ]
    resumen = (_unir(partes) + ".") if partes else "Sin bloqueos, vencimientos ni sobrecarga."
    senales = [
        ("Bloqueados", bloq, "critico" if bloq else "ok"),
        ("Vencidas", venc, "critico" if venc else "ok"),
        ("Sobre cupo", cupo, "alerta" if cupo else "ok"),
        ("Vencen ≤21 d", prox, "alerta" if prox else "ok"),
    ]
    return Salud(nivel=nivel, resumen=resumen[0].upper() + resumen[1:], senales=senales)


# ---------- roadmap ----------
def _fecha(valor: object) -> pd.Timestamp | None:
    m = _FECHA.search(str(valor or ""))
    return pd.Timestamp(m.group()) if m else None


def roadmap(status: StatusIA) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Barras de Desarrollo (Inicio→Fin) y QA (Pruebas), y productos sin fechas.

    Igual que el portafolio: si falta una de las dos fechas se estima ±3 meses.
    """
    barras: list[dict[str, object]] = []
    sin_fechas: list[dict[str, object]] = []
    for dev, d in status.detalle.items():
        for _, r in d.tabla.iterrows():
            ini, fin, est = _fecha(r.get("Inicio")), _fecha(r.get("Fin")), False
            if ini is not None and fin is None:
                fin, est = ini + pd.DateOffset(months=_MESES_ESTIMADOS), True
            elif fin is not None and ini is None:
                ini, est = fin - pd.DateOffset(months=_MESES_ESTIMADOS), True
            base = {
                "Desarrollador": dev,
                "Producto": r["Producto"],
                "Estado": r["Estado"],
                "Avance": pct(r["Avance"]),
            }
            if ini is not None and fin is not None:
                barras.append(
                    {
                        **base,
                        "Fase": "Desarrollo",
                        "Inicio": ini,
                        "Fin": max(fin, ini),
                        "Fechas": f"{ini:%Y-%m-%d} → {fin:%Y-%m-%d}"
                        + (" (estimado)" if est else ""),
                        "Estimado": est,
                    }
                )
            pruebas = _FECHA.findall(str(r.get("Pruebas", "")))
            if pruebas:
                qi, qf = pd.Timestamp(pruebas[0]), pd.Timestamp(pruebas[-1])
                barras.append(
                    {
                        **base,
                        "Fase": "QA / Pruebas",
                        "Inicio": qi,
                        "Fin": max(qf, qi),
                        "Fechas": f"{qi:%Y-%m-%d} → {qf:%Y-%m-%d}",
                        "Estimado": False,
                    }
                )
            if ini is None and not pruebas:
                sin_fechas.append({**base, "Último comentario": r.get("Último comentario", "")})
    return pd.DataFrame(barras), pd.DataFrame(sin_fechas)


def panorama_capacidad(status: StatusIA) -> pd.DataFrame:
    """Resumen de carga y capacidad por desarrollador a partir de `status.md`."""
    productos = status.productos()
    filas = []
    for _, c in status.capacidad.iterrows():
        nombre = c["Desarrollador"]
        mios = productos[productos["Desarrollador"] == nombre] if not productos.empty else productos
        estados = mios["Estado"].tolist() if not mios.empty else []
        activos, cupo = pct(c["Activos"]), pct(c["Cupo"])
        filas.append(
            {
                "Desarrollador": nombre,
                "Rol": status.detalle.get(nombre).desc if nombre in status.detalle else "",
                "Productos": pct(c["Productos"]),
                "Activos": activos,
                "Cupo": cupo,
                "Disponible": cupo - activos,
                "Avance medio": pct(c["Avance medio"]),
                "Carga": (
                    "Sobre cupo"
                    if activos > cupo
                    else "Al límite"
                    if activos == cupo
                    else "Con capacidad"
                ),
                "Bloqueados": estados.count("Bloqueado"),
                "En QA/Testing": sum(e in {"QA", "Testing"} for e in estados),
                "En producción": estados.count("Producción"),
            }
        )
    return pd.DataFrame(filas)

