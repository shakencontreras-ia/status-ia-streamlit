"""Modelo de datos, validaciones, reglas de trazabilidad y métricas del sistema PM/EM.

Funciones puras (sin Streamlit ni I/O) compartidas por migración, servicios, integraciones y UI.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, fields
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any

VERSION_PM = 1
ZONA_HORARIA = "America/El_Salvador"
PENDIENTE = "Pendiente de completar"

PREFIJOS_ID: dict[str, str] = {
    "PROD": "productos",
    "TASK": "tareas",
    "SUB": "subtareas",
    "DEL": "entregables",
    "PR": "pull_requests",
    "DEC": "decisiones",
    "SCP": "cambios_alcance",
    "UX": "cambios_ux",
    "QA": "pruebas_qa",
    "REL": "releases",
    "AUD": "auditoria",
}

PRIORIDADES_TAREA = ["Crítica", "Alta", "Media", "Baja"]
TIPOS_TAREA = [
    "Desarrollo",
    "Investigación",
    "UX/UI",
    "QA",
    "Documentación",
    "Despliegue",
    "Gestión",
]
ESTADOS_TAREA_DEFECTO = [
    "Pendiente",
    "En progreso",
    "En revisión",
    "Bloqueada",
    "Completada",
    "Cancelada",
]
TRANSICIONES_TAREA_DEFECTO: dict[str, list[str]] = {
    "Pendiente": ["En progreso", "Bloqueada", "Cancelada"],
    "En progreso": ["En revisión", "Bloqueada", "Completada", "Pendiente", "Cancelada"],
    "En revisión": ["Completada", "En progreso", "Bloqueada", "Cancelada"],
    "Bloqueada": ["Pendiente", "En progreso", "En revisión", "Cancelada"],
    "Completada": ["En progreso", "En revisión"],
    "Cancelada": ["Pendiente"],
}

ESTADOS_ENTREGABLE = ["Pendiente", "En revisión", "Aprobado", "Rechazado"]
ESTADOS_PR = ["Abierto", "Bloqueado", "Aprobado", "Rechazado", "Fusionado", "Cerrado"]
ESTADOS_DECISION = ["Pendiente", "Aprobada", "Rechazada", "Reemplazada"]
ESTADOS_ALCANCE = ["Solicitado", "En evaluación", "Aprobado", "Rechazado"]
ESTADOS_UX = ["Borrador", "En revisión", "Aprobado", "Rechazado"]
ESTADOS_QA = ["Planificada", "En ejecución", "Aprobada", "Fallida", "Bloqueada"]
TIPOS_QA = ["Unitaria", "Integración", "E2E", "UAT / Usuarios", "Seguridad", "Rendimiento"]
ESTADOS_RELEASE = ["Planificado", "En despliegue", "Desplegado", "Rollback", "Fallido"]
AMBIENTES_RELEASE = ["Desarrollo", "QA / Staging", "Producción"]
TIPOS_UX = [
    "Diseño original",
    "Mockup",
    "Prototipo",
    "Componentes",
    "Colores",
    "Tipografías",
    "Responsive",
    "Solicitud de cambio",
]

_FECHA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FECHA_EN_TEXTO = re.compile(r"\d{4}-\d{2}-\d{2}")
_NUM_ID = re.compile(r"-(\d+)$")


class ErrorPM(Exception):
    """Error base del módulo de Product Management."""


class ErrorValidacion(ErrorPM, ValueError):
    """Error de validación de campos, estados o reglas de negocio (en español)."""


class ErrorPermiso(ErrorPM, PermissionError):
    """Error por falta de autenticación o privilegios insuficientes."""


class ErrorTrazabilidad(ErrorPM, ValueError):
    """Error cuando se rompe una regla obligatoria de trazabilidad."""


@dataclass
class SnapshotPM:
    """Contenedor cacheable de lectura del almacén PM con firma de esquema anti hot-reload."""

    datos: dict[str, Any]
    origen_almacen: str
    error: str = ""
    version_esquema: int = VERSION_PM


ESQUEMA_PM = (
    VERSION_PM,
    tuple(f.name for f in fields(SnapshotPM)),
    tuple(PREFIJOS_ID.keys()),
)


def vigente_pm(obj: object) -> bool:
    """Verifica que un objeto cacheado corresponda a la versión vigente del código."""
    if not isinstance(obj, SnapshotPM):
        return False
    if not all(hasattr(obj, c) for c in ESQUEMA_PM[1]):
        return False
    return isinstance(obj.datos, dict) and all(
        coleccion in obj.datos for coleccion in PREFIJOS_ID.values()
    )


def ahora_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def zona_horaria() -> tzinfo:
    """America/El_Salvador (UTC-6, sin horario de verano); respaldo fijo si falta la base tz."""
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(ZONA_HORARIA)
    except Exception:
        return timezone(timedelta(hours=-6), "CST")


def ahora_local() -> datetime:
    """Fecha y hora actuales en El Salvador (el servidor de Streamlit Cloud corre en UTC)."""
    return datetime.now(zona_horaria())


def hoy_local() -> date:
    """Fecha de hoy en El Salvador: base de toda fecha relativa (hoy, ayer, vencido, retraso)."""
    return ahora_local().date()


def hoy_iso() -> str:
    return hoy_local().isoformat()


def clave_normalizada(texto: str) -> str:
    return " ".join(str(texto or "").split()).casefold()


def valor_o_pendiente(valor: object) -> str:
    txt = " ".join(str(valor or "").split())
    if not txt or txt in {"-", "—", "N/A", "na", "None"}:
        return PENDIENTE
    return txt


def es_pendiente(valor: object) -> bool:
    txt = str(valor or "").strip()
    return not txt or txt == PENDIENTE or txt in {"-", "—"}


def extraer_fecha_iso(valor: object) -> str:
    txt = str(valor or "").strip()
    if _FECHA_ISO.match(txt):
        return txt
    m = _FECHA_EN_TEXTO.search(txt)
    return m.group() if m else PENDIENTE


def config_workflow_defecto() -> dict[str, Any]:
    return {
        "estados_tarea": list(ESTADOS_TAREA_DEFECTO),
        "transiciones_tarea": {k: list(v) for k, v in TRANSICIONES_TAREA_DEFECTO.items()},
    }


def datos_vacios() -> dict[str, Any]:
    return {
        "version": VERSION_PM,
        "secuencias": {p: 0 for p in PREFIJOS_ID},
        "config_workflow": config_workflow_defecto(),
        "productos": {},
        "tareas": {},
        "subtareas": {},
        "entregables": {},
        "pull_requests": {},
        "decisiones": {},
        "cambios_alcance": {},
        "cambios_ux": {},
        "pruebas_qa": {},
        "releases": {},
        "auditoria": [],
        "ultima_migracion": {},
        "actualizaciones_dev": {},
    }


def normalizar_datos(crudo: object) -> dict[str, Any]:
    base = datos_vacios()
    if not isinstance(crudo, dict):
        return base
    out = {**base, **{k: v for k, v in crudo.items() if k in base}}
    sec = dict(base["secuencias"])
    if isinstance(crudo.get("secuencias"), dict):
        for p in PREFIJOS_ID:
            try:
                sec[p] = max(0, int(crudo["secuencias"].get(p, 0)))
            except (TypeError, ValueError):
                sec[p] = 0
    out["secuencias"] = sec
    for p, col in PREFIJOS_ID.items():
        if p == "AUD":
            if not isinstance(out.get(col), list):
                out[col] = []
        elif not isinstance(out.get(col), dict):
            out[col] = {}
    wf = out.get("config_workflow")
    if not isinstance(wf, dict) or not isinstance(wf.get("estados_tarea"), list):
        out["config_workflow"] = config_workflow_defecto()
    else:
        if not wf["estados_tarea"]:
            wf["estados_tarea"] = list(ESTADOS_TAREA_DEFECTO)
        if not isinstance(wf.get("transiciones_tarea"), dict):
            wf["transiciones_tarea"] = {k: list(v) for k, v in TRANSICIONES_TAREA_DEFECTO.items()}
    if not isinstance(out.get("ultima_migracion"), dict):
        out["ultima_migracion"] = {}
    if not isinstance(out.get("actualizaciones_dev"), dict):
        out["actualizaciones_dev"] = {}
    return out


def siguiente_id(datos: dict[str, Any], prefijo: str) -> str:
    """Genera un identificador único e irrepetible con formato `PREFIJO-0001`."""
    if prefijo not in PREFIJOS_ID:
        raise ValueError(f"Prefijo de identificador desconocido: {prefijo}")
    sec = datos.setdefault("secuencias", {})
    actual = int(sec.get(prefijo, 0))
    col_nombre = PREFIJOS_ID[prefijo]
    col = datos.get(col_nombre)
    max_existente = 0
    if isinstance(col, dict):
        for k in col:
            if m := _NUM_ID.search(str(k)):
                max_existente = max(max_existente, int(m.group(1)))
    elif isinstance(col, list):
        for item in col:
            if isinstance(item, dict) and (m := _NUM_ID.search(str(item.get("id", "")))):
                max_existente = max(max_existente, int(m.group(1)))
    nuevo_num = max(actual, max_existente) + 1
    sec[prefijo] = nuevo_num
    return f"{prefijo}-{nuevo_num:04d}"


# ---------- Cálculos y reglas de trazabilidad ----------
def subtareas_de_tarea(datos: dict[str, Any], tarea_id: str) -> list[dict[str, Any]]:
    return [
        s for s in datos.get("subtareas", {}).values()
        if s.get("tarea_id") == tarea_id
    ]


def calcular_avance_tarea(
    tarea: dict[str, Any],
    subs: list[dict[str, Any]] | None = None,
) -> tuple[int, str]:
    """Calcula el avance de una tarea desde subtareas y criterios verificables.

    Evita depender de porcentajes arbitrarios manuales.
    """
    subs = list(subs or [])
    criterios = list(tarea.get("criterios_aceptacion") or [])
    total_sub = len(subs)
    hechas_sub = sum(1 for s in subs if s.get("hecha"))
    total_crit = len(criterios)
    verif_crit = sum(1 for c in criterios if c.get("verificado"))
    total = total_sub + total_crit
    if total > 0:
        pct = round((hechas_sub + verif_crit) / total * 100)
        if total_sub and total_crit:
            fuente = f"subtareas ({hechas_sub}/{total_sub}) y criterios ({verif_crit}/{total_crit})"
        elif total_sub:
            fuente = f"subtareas ({hechas_sub}/{total_sub})"
        else:
            fuente = f"criterios verificables ({verif_crit}/{total_crit})"
        return pct, fuente
    if tarea.get("estado") == "Completada":
        return 100, "estado Completada"
    return 0, "estado inicial (agrega subtareas o criterios verificables)"


def validar_dependencias_tarea(
    tareas: dict[str, dict[str, Any]],
    origen_id: str | None,
    dependencias: list[str],
) -> list[str]:
    """Valida existencia de dependencias y rechaza ciclos o auto-dependencias."""
    limpias = list(dict.fromkeys(str(d).strip() for d in dependencias if str(d).strip()))
    for dep_id in limpias:
        if origen_id and dep_id == origen_id:
            raise ErrorValidacion(f"Una tarea no puede depender de sí misma ({dep_id}).")
        if dep_id not in tareas:
            raise ErrorTrazabilidad(f"La tarea dependiente {dep_id} no existe.")
    if origen_id:
        visitados: set[str] = set()
        pila = list(limpias)
        while pila:
            actual = pila.pop()
            if actual == origen_id:
                raise ErrorValidacion(
                    f"Dependencia circular detectada al vincular {origen_id} con {limpias}."
                )
            if actual in visitados:
                continue
            visitados.add(actual)
            pila.extend(tareas.get(actual, {}).get("dependencias", []))
    return limpias


def validar_entrega_producto(datos: dict[str, Any], producto_id: str) -> tuple[bool, list[str]]:
    """Regla 5: No permitir marcar como entregado un producto sin validar sus entregables obligatorios."""
    if producto_id not in datos.get("productos", {}):
        return False, [f"El producto {producto_id} no existe."]
    entregables = [
        d for d in datos.get("entregables", {}).values()
        if d.get("producto_id") == producto_id
    ]
    obligatorios = [d for d in entregables if d.get("obligatorio", True)]
    if not obligatorios:
        return False, [
            "No hay entregables obligatorios registrados para este producto. "
            "Registra y aprueba al menos un entregable con evidencia antes de marcarlo como entregado."
        ]
    motivos: list[str] = []
    for d in obligatorios:
        eid = d.get("id", "DEL-?")
        nombre = d.get("nombre", "Sin nombre")
        if es_pendiente(d.get("evidencia_url")):
            motivos.append(f"{eid} ({nombre}) no tiene archivo/URL de evidencia.")
        if d.get("estado_validacion") != "Aprobado":
            motivos.append(
                f"{eid} ({nombre}) tiene estado «{d.get('estado_validacion', 'Pendiente')}» "
                "(requiere Aprobado)."
            )
    return len(motivos) == 0, motivos


def avance_planificado_producto(
    producto: dict[str, Any],
    *,
    hoy: date | None = None,
) -> int | None:
    """Calcula el avance planificado lineal cuando existen ambas fechas reales."""
    ini_s = str(producto.get("fecha_inicio") or "")
    fin_s = str(producto.get("fecha_fin") or "")
    if not (_FECHA_ISO.match(ini_s) and _FECHA_ISO.match(fin_s)):
        return None
    ini = date.fromisoformat(ini_s)
    fin = date.fromisoformat(fin_s)
    ref = hoy or hoy_local()
    if ref <= ini:
        return 0
    if ref >= fin:
        return 100
    total_dias = max(1, (fin - ini).days)
    return round((ref - ini).days / total_dias * 100)


def avance_calculado_producto(datos: dict[str, Any], producto_id: str) -> int | None:
    """Promedio de avance calculado de las tareas activas/cerradas del producto (None si no hay tareas)."""
    tareas = [
        t for t in datos.get("tareas", {}).values()
        if t.get("producto_id") == producto_id and t.get("estado") != "Cancelada"
    ]
    if not tareas:
        return None
    return round(sum(int(t.get("porcentaje_avance", 0)) for t in tareas) / len(tareas))


def dias_retraso_producto(
    producto: dict[str, Any],
    tareas_producto: list[dict[str, Any]] | None = None,
    *,
    hoy: date | None = None,
) -> int:
    """Retorna >0 si el producto o alguna tarea no cerrada tiene fecha vencida."""
    ref = hoy or hoy_local()
    retraso = 0
    estado_p = str(producto.get("estado") or "")
    fin_p = str(producto.get("fecha_fin") or "")
    if estado_p != "Producción" and _FECHA_ISO.match(fin_p):
        fin_d = date.fromisoformat(fin_p)
        if fin_d < ref:
            retraso = max(retraso, (ref - fin_d).days)
    for t in tareas_producto or []:
        if t.get("estado") in {"Completada", "Cancelada"}:
            continue
        lim = str(t.get("fecha_limite") or "")
        if _FECHA_ISO.match(lim):
            lim_d = date.fromisoformat(lim)
            if lim_d < ref:
                retraso = max(retraso, (ref - lim_d).days)
    return retraso


def prs_sin_tarea(datos: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        pr for pr in datos.get("pull_requests", {}).values()
        if not pr.get("tarea_id") or pr.get("tarea_id") not in datos.get("tareas", {})
    ]


def tareas_desarrollo_sin_pr(datos: dict[str, Any]) -> list[dict[str, Any]]:
    vinculadas = {
        pr.get("tarea_id")
        for pr in datos.get("pull_requests", {}).values()
        if pr.get("tarea_id")
    }
    return [
        t for t in datos.get("tareas", {}).values()
        if t.get("tipo") == "Desarrollo"
        and t.get("estado") != "Cancelada"
        and t.get("id") not in vinculadas
    ]


def resumen_ejecutivo(
    datos: dict[str, Any],
    *,
    productos_ids: list[str] | None = None,
    desarrolladores: list[str] | None = None,
    responsables: list[str] | None = None,
    estados_producto: list[str] | None = None,
    prioridades: list[str] | None = None,
    fecha_desde: date | None = None,
    fecha_hasta: date | None = None,
    hoy: date | None = None,
) -> dict[str, Any]:
    """Calcula todas las métricas e inventarios del Dashboard Ejecutivo con filtros combinados."""
    ref = hoy or hoy_local()
    productos = list(datos.get("productos", {}).values())
    dev_set = {clave_normalizada(d) for d in (desarrolladores or [])}
    resp_set = {clave_normalizada(r) for r in (responsables or [])}
    est_set = set(estados_producto or [])
    prio_set = set(prioridades or [])
    prod_set = set(productos_ids or [])

    def _pasa_producto(p: dict[str, Any]) -> bool:
        if prod_set and p["id"] not in prod_set:
            return False
        if est_set and p.get("estado") not in est_set:
            return False
        if dev_set:
            devs_p = {clave_normalizada(x) for x in p.get("equipo", [])}
            devs_p.add(clave_normalizada(p.get("responsable_principal", "")))
            if not (devs_p & dev_set):
                return False
        if resp_set:
            if clave_normalizada(p.get("responsable_principal", "")) not in resp_set:
                return False
        if fecha_desde or fecha_hasta:
            ini_s = str(p.get("fecha_inicio") or "")
            fin_s = str(p.get("fecha_fin") or "")
            fechas_p = [
                date.fromisoformat(f)
                for f in (ini_s, fin_s)
                if _FECHA_ISO.match(f)
            ]
            if not fechas_p:
                return False
            if fecha_desde and all(f < fecha_desde for f in fechas_p):
                return False
            if fecha_hasta and all(f > fecha_hasta for f in fechas_p):
                return False
        return True

    prods_filtrados = [p for p in productos if _pasa_producto(p)]
    ids_validos = {p["id"] for p in prods_filtrados}

    tareas = [
        t for t in datos.get("tareas", {}).values()
        if t.get("producto_id") in ids_validos
        and (not prio_set or t.get("prioridad") in prio_set)
        and (not resp_set or clave_normalizada(t.get("responsable", "")) in resp_set)
    ]
    # Si se filtró por prioridad explícita, restringimos también productos con tareas de esa prioridad
    # únicamente cuando el usuario eligió prioridad y hay productos sin tareas. No ocultamos productos
    # si no se filtró por prioridad.
    if prio_set:
        prods_con_prio = {t["producto_id"] for t in tareas}
        prods_filtrados = [p for p in prods_filtrados if p["id"] in prods_con_prio]
        ids_validos = {p["id"] for p in prods_filtrados}

    tareas_ids = {t["id"] for t in tareas}
    subtareas = [
        s for s in datos.get("subtareas", {}).values()
        if s.get("producto_id") in ids_validos
        and (not prio_set or s.get("tarea_id") in tareas_ids)
    ]
    entregables = [d for d in datos.get("entregables", {}).values() if d.get("producto_id") in ids_validos]
    prs = [pr for pr in datos.get("pull_requests", {}).values() if pr.get("producto_id") in ids_validos]
    decisiones = [d for d in datos.get("decisiones", {}).values() if d.get("producto_id") in ids_validos]
    alcances = [s for s in datos.get("cambios_alcance", {}).values() if s.get("producto_id") in ids_validos]
    ux_cambios = [u for u in datos.get("cambios_ux", {}).values() if u.get("producto_id") in ids_validos]
    qas = [q for q in datos.get("pruebas_qa", {}).values() if q.get("producto_id") in ids_validos]
    releases = [r for r in datos.get("releases", {}).values() if r.get("producto_id") in ids_validos]

    tareas_por_estado: dict[str, int] = {}
    for t in tareas:
        e = t.get("estado", "Pendiente")
        tareas_por_estado[e] = tareas_por_estado.get(e, 0) + 1

    activos = [
        p for p in prods_filtrados
        if p.get("estado") not in {"Producción", "Freezado", "Cancelado"}
    ]
    bloqueados = [
        p for p in prods_filtrados
        if p.get("estado") == "Bloqueado"
        or p.get("bloqueado")
        or any(t.get("estado") == "Bloqueada" for t in tareas if t.get("producto_id") == p["id"])
    ]
    retrasados = []
    filas_productos = []
    for p in prods_filtrados:
        ts_p = [t for t in tareas if t.get("producto_id") == p["id"]]
        retraso = dias_retraso_producto(p, ts_p, hoy=ref)
        if retraso > 0:
            retrasados.append((p, retraso))
        plan = avance_planificado_producto(p, hoy=ref)
        calc_tareas = avance_calculado_producto(datos, p["id"])
        real = calc_tareas if calc_tareas is not None else int(p.get("porcentaje_avance", 0))
        filas_productos.append(
            {
                "ID": p["id"],
                "Producto": p["nombre"],
                "Responsable": p.get("responsable_principal", PENDIENTE),
                "Equipo": ", ".join(p.get("equipo", [])) or PENDIENTE,
                "Estado": p.get("estado", "Pendiente"),
                "Avance reportado": int(p.get("porcentaje_avance", 0)),
                "Avance tareas": calc_tareas,
                "Avance real": real,
                "Avance planificado": plan,
                "Brecha": (real - plan) if plan is not None else None,
                "Retraso (días)": retraso,
                "Tareas": len(ts_p),
                "Tareas pendientes": sum(1 for t in ts_p if t.get("estado") not in {"Completada", "Cancelada"}),
                "PRs abiertos": sum(1 for pr in prs if pr.get("producto_id") == p["id"] and pr.get("estado") in {"Abierto", "Bloqueado"}),
                "Entregables pendientes": sum(1 for d in entregables if d.get("producto_id") == p["id"] and d.get("estado_validacion") != "Aprobado"),
                "Inicio": p.get("fecha_inicio", PENDIENTE),
                "Fin": p.get("fecha_fin", PENDIENTE),
            }
        )

    prs_sin_t = [pr for pr in prs if not pr.get("tarea_id") or pr.get("tarea_id") not in datos.get("tareas", {})]
    vinculadas = {pr.get("tarea_id") for pr in prs if pr.get("tarea_id")}
    tareas_sin_pr = [
        t for t in tareas
        if t.get("tipo") == "Desarrollo" and t.get("estado") != "Cancelada" and t.get("id") not in vinculadas
    ]

    return {
        "productos": prods_filtrados,
        "filas_productos": filas_productos,
        "total_productos": len(prods_filtrados),
        "productos_activos": len(activos),
        "productos_bloqueados": bloqueados,
        "productos_retrasados": retrasados,
        "tareas": tareas,
        "tareas_por_estado": tareas_por_estado,
        "subtareas_pendientes": sum(1 for s in subtareas if not s.get("hecha")),
        "subtareas_total": len(subtareas),
        "entregables_pendientes": sum(1 for d in entregables if d.get("estado_validacion") in {"Pendiente", "En revisión"}),
        "entregables_aprobados": sum(1 for d in entregables if d.get("estado_validacion") == "Aprobado"),
        "entregables_total": len(entregables),
        "prs_abiertos": sum(1 for pr in prs if pr.get("estado") == "Abierto"),
        "prs_pendientes_revision": sum(1 for pr in prs if pr.get("estado") in {"Abierto", "Bloqueado"} and not pr.get("fecha_aprobacion") or (pr.get("estado") in {"Abierto", "Bloqueado"} and es_pendiente(pr.get("fecha_aprobacion")))),
        "prs_bloqueados": sum(1 for pr in prs if pr.get("estado") == "Bloqueado"),
        "prs_aprobados": sum(1 for pr in prs if pr.get("estado") == "Aprobado"),
        "prs_fusionados": sum(1 for pr in prs if pr.get("estado") == "Fusionado"),
        "prs_sin_tarea": prs_sin_t,
        "tareas_desarrollo_sin_pr": tareas_sin_pr,
        "decisiones_pendientes": sum(1 for d in decisiones if d.get("estado") == "Pendiente"),
        "decisiones_total": len(decisiones),
        "alcance_pendientes": sum(1 for s in alcances if s.get("estado") in {"Solicitado", "En evaluación"}),
        "alcance_total": len(alcances),
        "ux_pendientes": sum(1 for u in ux_cambios if u.get("estado") in {"Borrador", "En revisión"}),
        "ux_total": len(ux_cambios),
        "qa_total": len(qas),
        "qa_fallidas": sum(1 for q in qas if q.get("estado") in {"Fallida", "Bloqueada"}),
        "releases_total": len(releases),
    }
