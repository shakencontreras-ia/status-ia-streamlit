"""Migración idempotente desde `status.md` hacia el modelo integral PM/EM.

Reglas clave:
- Conserva exactamente los N productos presentes en `status.md` (sin duplicar los compartidos).
- Conserva responsables, estados, porcentajes históricos, fechas y comentarios tal cual vienen.
- No inventa tareas, subtareas, PRs, decisiones ni entregables históricos.
- Todo campo faltante queda marcado como "Pendiente de completar".
"""

from __future__ import annotations

import re
from typing import Any

import status_ia
from pm_modelo import (
    PENDIENTE,
    ahora_iso,
    clave_normalizada,
    extraer_fecha_iso,
    normalizar_datos,
    siguiente_id,
    valor_o_pendiente,
)
from pm_permisos import ROL_ADMIN, registrar_auditoria
from status_ia import StatusIA, pct

_FECHA_PREFIJO = re.compile(r"^(\d{4}-\d{2}-\d{2}):\s*")


def _fecha_comentario(texto: str) -> str:
    m = _FECHA_PREFIJO.match(str(texto or "").strip())
    return m.group(1) if m else ""


def _diseno_inicial() -> dict[str, str]:
    return {
        "mockup_url": PENDIENTE,
        "prototipo_url": PENDIENTE,
        "componentes": PENDIENTE,
        "colores": PENDIENTE,
        "tipografias": PENDIENTE,
        "responsive": PENDIENTE,
        "version": PENDIENTE,
        "notas": PENDIENTE,
    }


def _agrupar_productos_status(status: StatusIA) -> list[dict[str, Any]]:
    grupos: dict[str, dict[str, Any]] = {}
    for dev, d in status.detalle.items():
        if d.tabla.empty:
            continue
        for _, row in d.tabla.iterrows():
            nombre = " ".join(str(row.get("Producto", "")).split())
            if not nombre:
                continue
            clave = clave_normalizada(nombre)
            asignacion = {
                "desarrollador": dev,
                "estado": str(row.get("Estado", "Pendiente") or "Pendiente").strip(),
                "porcentaje_avance": pct(row.get("Avance", 0)),
                "fecha_inicio": extraer_fecha_iso(row.get("Inicio")),
                "fecha_fin": extraer_fecha_iso(row.get("Fin")),
                "ventana_pruebas": valor_o_pendiente(row.get("Pruebas")),
                "ultimo_comentario": valor_o_pendiente(row.get("Último comentario")),
            }
            if clave not in grupos:
                grupos[clave] = {
                    "clave_normalizada": clave,
                    "nombre": nombre,
                    "asignaciones": [],
                }
            grupos[clave]["asignaciones"].append(asignacion)

    resultado: list[dict[str, Any]] = []
    for g in grupos.values():
        asigs = g["asignaciones"]
        equipo = list(dict.fromkeys(a["desarrollador"] for a in asigs))
        con_fecha_com = sorted(
            asigs,
            key=lambda a: _fecha_comentario(a["ultimo_comentario"]),
            reverse=True,
        )
        principal = con_fecha_com[0]
        fechas_ini = sorted(a["fecha_inicio"] for a in asigs if a["fecha_inicio"] != PENDIENTE)
        fechas_fin = sorted(a["fecha_fin"] for a in asigs if a["fecha_fin"] != PENDIENTE)
        pruebas = next((a["ventana_pruebas"] for a in asigs if a["ventana_pruebas"] != PENDIENTE), PENDIENTE)
        comentario = next(
            (a["ultimo_comentario"] for a in con_fecha_com if a["ultimo_comentario"] != PENDIENTE),
            PENDIENTE,
        )
        bloqueados = [a for a in asigs if a["estado"] == "Bloqueado"]
        estado = principal["estado"]
        avance = (
            asigs[0]["porcentaje_avance"]
            if len(asigs) == 1
            else max(a["porcentaje_avance"] for a in asigs)
        )
        resultado.append(
            {
                "clave_normalizada": g["clave_normalizada"],
                "nombre": g["nombre"],
                "equipo": equipo,
                "responsable_principal": asigs[0]["desarrollador"],
                "asignaciones_status": asigs,
                "estado": estado,
                "porcentaje_avance": avance,
                "fecha_inicio": fechas_ini[0] if fechas_ini else PENDIENTE,
                "fecha_fin": fechas_fin[-1] if fechas_fin else PENDIENTE,
                "ventana_pruebas": pruebas,
                "ultimo_comentario": comentario,
                "bloqueado": bool(bloqueados),
                "motivo_bloqueo": bloqueados[0]["ultimo_comentario"] if bloqueados else "",
            }
        )
    return resultado


def migrar_desde_status(
    datos: dict[str, Any] | None,
    status: StatusIA,
    *,
    actor: str = "Migración status.md",
    rol: str = ROL_ADMIN,
    registrar_audit: bool = True,
) -> dict[str, Any]:
    """Sincroniza de forma idempotente los productos del `status.md` hacia el almacén PM.

    Retorna un diccionario resumen con `creados`, `actualizados`, `sin_cambios` y `total_status`.
    """
    datos_norm = normalizar_datos(datos)
    if isinstance(datos, dict):
        datos.update(datos_norm)
    else:
        datos = datos_norm

    productos = datos["productos"]
    por_clave = {
        str(p.get("clave_normalizada") or clave_normalizada(p.get("nombre", ""))): pid
        for pid, p in productos.items()
    }
    agrupados = _agrupar_productos_status(status)
    creados: list[str] = []
    actualizados: list[str] = []
    sin_cambios: list[str] = []
    ahora = ahora_iso()

    campos_sync = (
        "nombre",
        "equipo",
        "responsable_principal",
        "asignaciones_status",
        "estado",
        "porcentaje_avance",
        "fecha_inicio",
        "fecha_fin",
        "ventana_pruebas",
        "ultimo_comentario",
        "bloqueado",
        "motivo_bloqueo",
    )

    for item in agrupados:
        clave = item["clave_normalizada"]
        pid_existente = por_clave.get(clave)
        if pid_existente is None:
            pid = siguiente_id(datos, "PROD")
            productos[pid] = {
                "id": pid,
                "clave_normalizada": clave,
                "nombre": item["nombre"],
                "descripcion": PENDIENTE,
                "objetivo_negocio": PENDIENTE,
                "estado": item["estado"],
                "porcentaje_avance": item["porcentaje_avance"],
                "responsable_principal": item["responsable_principal"],
                "equipo": item["equipo"],
                "asignaciones_status": item["asignaciones_status"],
                "fecha_inicio": item["fecha_inicio"],
                "fecha_fin": item["fecha_fin"],
                "ventana_pruebas": item["ventana_pruebas"],
                "ultimo_comentario": item["ultimo_comentario"],
                "bloqueado": item["bloqueado"],
                "motivo_bloqueo": item["motivo_bloqueo"],
                "alcance_original": PENDIENTE,
                "alcance_actual": PENDIENTE,
                "alcance_actual_version": 0,
                "versiones_alcance": [],
                "diseno_original": _diseno_inicial(),
                "repositorios": [],
                "origen": "status.md",
                "creado_en": ahora,
                "actualizado_en": ahora,
            }
            por_clave[clave] = pid
            creados.append(pid)
            if registrar_audit:
                registrar_auditoria(
                    datos,
                    quien=actor,
                    rol=rol,
                    accion="MIGRAR",
                    entidad_tipo="PROD",
                    entidad_id=pid,
                    producto_id=pid,
                    detalle=(
                        f"Producto migrado desde status.md ({status.generado}): "
                        f"{item['nombre']} [{item['estado']}, {item['porcentaje_avance']}%]"
                    ),
                )
        else:
            prod = productos[pid_existente]
            # Si el producto ya tenía entrega explícita validada en PM o cambios posteriores,
            # preservamos exactamente el snapshot de status.md sin tocar descripciones, tareas ni alcance.
            cambio = any(prod.get(c) != item[c] for c in campos_sync)
            if cambio:
                for c in campos_sync:
                    prod[c] = item[c]
                prod["actualizado_en"] = ahora
                actualizados.append(pid_existente)
                if registrar_audit:
                    registrar_auditoria(
                        datos,
                        quien=actor,
                        rol=rol,
                        accion="ACTUALIZAR_MIGRACION",
                        entidad_tipo="PROD",
                        entidad_id=pid_existente,
                        producto_id=pid_existente,
                        detalle=(
                            f"Snapshot actualizado desde status.md ({status.generado}): "
                            f"{item['estado']}, {item['porcentaje_avance']}%"
                        ),
                    )
            else:
                sin_cambios.append(pid_existente)

    datos["ultima_migracion"] = {
        "generado_status": status.generado,
        "fecha_ejecucion": ahora,
        "productos_status": len(agrupados),
        "creados": len(creados),
        "actualizados": len(actualizados),
    }
    return {
        "total_status": len(agrupados),
        "creados": creados,
        "actualizados": actualizados,
        "sin_cambios": sin_cambios,
        "total_en_almacen": len(productos),
    }


def migrar_desde_markdown(
    datos: dict[str, Any] | None,
    md: str,
    *,
    actor: str = "Migración status.md",
    rol: str = ROL_ADMIN,
    registrar_audit: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Atajo conveniente para parsear un Markdown `status.md` y migrarlo sobre `datos`."""
    datos_norm = normalizar_datos(datos)
    status = status_ia.parse(md)
    resumen = migrar_desde_status(
        datos_norm,
        status,
        actor=actor,
        rol=rol,
        registrar_audit=registrar_audit,
    )
    return datos_norm, resumen
