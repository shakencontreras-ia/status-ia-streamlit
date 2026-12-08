"""Actualizaciones de status hechas por desarrolladores desde la app (clave de equipo).

El `status.md` que sube el administrador es una fotografía del portafolio. Para que un
desarrollador pueda actualizar avance, estado, fechas y último comentario de sus productos sin
la clave de administrador, esos cambios se guardan aparte, en `datos["actualizaciones_dev"]`
(persistido en el almacén durable), y se superponen al `status.md` cargado.

Regla de precedencia (por campo y por asignación producto + desarrollador):

1. Cada actualización recuerda el valor que tenía el `status.md` cuando el desarrollador la
   hizo (`base`).
2. Mientras el `status.md` publicado siga diciendo lo mismo que la base, **gana la
   actualización del desarrollador**: un `status.md` nuevo no la pisa si ese campo no cambió.
3. Si el administrador publica un `status.md` donde ese campo **sí cambió** respecto a la
   base, **gana el `status.md`** para ese campo y la actualización queda superada (se elimina
   y se deja registro en la auditoría).
4. Si el desarrollador devuelve un campo al valor del `status.md`, la actualización se borra.

Sin Streamlit ni I/O: funciones puras sobre `datos` y `StatusIA`.
"""

from __future__ import annotations

import copy
import re
from datetime import date
from typing import Any

import pm_migracion
from pm_modelo import (
    ErrorTrazabilidad,
    ErrorValidacion,
    ahora_iso,
    clave_normalizada,
    hoy_local,
    validar_entrega_producto,
)
from pm_permisos import ROL_ADMIN, ROL_EQUIPO, exigir_permiso, registrar_auditoria
from status_ia import ESTADO_COLOR, StatusIA, pct

SIN_DATO = "—"
ESTADO_PRODUCCION = "Producción"

# campo PM → (columna de la tabla del status.md, etiqueta para pantalla y auditoría)
CAMPOS: dict[str, tuple[str, str]] = {
    "estado": ("Estado", "Estado"),
    "porcentaje_avance": ("Avance", "Avance"),
    "fecha_inicio": ("Inicio", "Inicio"),
    "fecha_fin": ("Fin", "Fin"),
    "ventana_pruebas": ("Pruebas", "Pruebas"),
    "ultimo_comentario": ("Último comentario", "Último comentario"),
}

_FECHA_ISO = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PREFIJO_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}:\s*")
_MAX_COMENTARIO = 500
_MAX_PRUEBAS = 80


def _clave(producto_id: str, desarrollador: str) -> str:
    return f"{producto_id}|{clave_normalizada(desarrollador)}"


def _celda(valor: object) -> str:
    return " ".join(str(valor if valor is not None else "").split())


def _buscar_fila(status: StatusIA, desarrollador: str, producto_clave: str):
    """(nombre real del desarrollador, índice de fila, tabla) o None."""
    for dev, d in status.detalle.items():
        if clave_normalizada(dev) != clave_normalizada(desarrollador) or d.tabla.empty:
            continue
        for idx, producto in d.tabla["Producto"].items():
            if clave_normalizada(producto) == producto_clave:
                return dev, idx, d.tabla
    return None


def _producto_por_clave(datos: dict[str, Any]) -> dict[str, str]:
    return {
        str(p.get("clave_normalizada") or clave_normalizada(p.get("nombre", ""))): pid
        for pid, p in datos.get("productos", {}).items()
    }


def _vigente(campo_override: dict[str, Any], crudo: str) -> bool:
    return _celda(campo_override.get("base")) == _celda(crudo)


def status_efectivo(status: StatusIA, datos: dict[str, Any] | None) -> StatusIA:
    """Copia del `status.md` con las actualizaciones vigentes de los desarrolladores aplicadas."""
    actualizaciones = (datos or {}).get("actualizaciones_dev") or {}
    if not actualizaciones:
        return status
    por_clave = _producto_por_clave(datos or {})
    resultado = copy.deepcopy(status)
    for dev, d in resultado.detalle.items():
        if d.tabla.empty:
            continue
        for idx, producto in d.tabla["Producto"].items():
            pid = por_clave.get(clave_normalizada(producto))
            entrada = actualizaciones.get(_clave(pid, dev)) if pid else None
            if not entrada:
                continue
            for campo, valor in (entrada.get("campos") or {}).items():
                columna = CAMPOS.get(campo, ("",))[0]
                if columna and columna in d.tabla.columns and _vigente(valor, d.tabla.at[idx, columna]):
                    d.tabla.at[idx, columna] = valor["valor"]
    return resultado


def _valor_efectivo(entrada: dict[str, Any] | None, campo: str, crudo: str) -> str:
    sobre = ((entrada or {}).get("campos") or {}).get(campo)
    return str(sobre["valor"]) if sobre and _vigente(sobre, crudo) else crudo


def podar_superadas(
    datos: dict[str, Any],
    status: StatusIA,
    *,
    actor: str,
    rol: str,
    registrar_audit: bool = True,
) -> list[str]:
    """Elimina las actualizaciones cuyo campo cambió en el `status.md` publicado (gana status.md)."""
    actualizaciones = datos.setdefault("actualizaciones_dev", {})
    por_clave = _producto_por_clave(datos)
    pid_de = {pid: clave for clave, pid in por_clave.items()}
    superadas: list[str] = []
    for clave_entrada in list(actualizaciones):
        entrada = actualizaciones[clave_entrada]
        pid = str(entrada.get("producto_id", ""))
        ubicada = _buscar_fila(status, str(entrada.get("desarrollador", "")), pid_de.get(pid, ""))
        if ubicada is None:
            continue
        _, idx, tabla = ubicada
        for campo in list((entrada.get("campos") or {})):
            columna = CAMPOS.get(campo, ("",))[0]
            if not columna or columna not in tabla.columns:
                continue
            valor = entrada["campos"][campo]
            if _vigente(valor, tabla.at[idx, columna]):
                continue
            superadas.append(f"{pid}/{entrada.get('desarrollador')}/{CAMPOS[campo][1]}")
            del entrada["campos"][campo]
            if registrar_audit:
                registrar_auditoria(
                    datos,
                    quien=actor,
                    rol=rol,
                    accion="STATUS_MD_PREVALECE",
                    entidad_tipo="PROD",
                    entidad_id=pid,
                    producto_id=pid,
                    detalle=(
                        f"{CAMPOS[campo][1]} ({entrada.get('desarrollador')}): el status.md publicado "
                        f"({status.generado}) cambió este campo y prevalece sobre la actualización de "
                        f"{entrada.get('actualizado_por', '?')} ({valor['valor']})."
                    ),
                )
        if not entrada.get("campos"):
            del actualizaciones[clave_entrada]
    return superadas


def migrar_con_actualizaciones(
    datos: dict[str, Any],
    status: StatusIA,
    *,
    actor: str,
    rol: str = ROL_ADMIN,
    registrar_audit: bool = True,
) -> dict[str, Any]:
    """Sincroniza el `status.md` al portafolio PM respetando las actualizaciones de desarrolladores."""
    datos.setdefault("actualizaciones_dev", {})
    superadas = podar_superadas(datos, status, actor=actor, rol=rol, registrar_audit=registrar_audit)
    resumen = pm_migracion.migrar_desde_status(
        datos,
        status_efectivo(status, datos),
        actor=actor,
        rol=rol,
        registrar_audit=registrar_audit,
    )
    resumen["actualizaciones_superadas"] = superadas
    return resumen


# ---------- validación de entradas ----------
def _fecha_o_vacio(valor: str, etiqueta: str) -> str:
    txt = _celda(valor)
    if not txt or txt in {SIN_DATO, "-", "Pendiente de completar"}:
        return SIN_DATO
    if not _FECHA_ISO.match(txt):
        raise ErrorValidacion(f"{etiqueta}: usa el formato AAAA-MM-DD.")
    try:
        date.fromisoformat(txt)
    except ValueError as exc:
        raise ErrorValidacion(f"{etiqueta}: la fecha {txt} no es válida.") from exc
    return txt


def _comentario_con_fecha(texto: str) -> str:
    limpio = _celda(texto)
    if len(limpio) > _MAX_COMENTARIO:
        raise ErrorValidacion(f"El comentario no puede superar {_MAX_COMENTARIO} caracteres.")
    if _PREFIJO_FECHA.match(limpio):
        return limpio
    return f"{hoy_local().isoformat()}: {limpio}"


def valores_actuales(
    datos: dict[str, Any], status: StatusIA, producto_id: str, desarrollador: str
) -> dict[str, str] | None:
    """Valores efectivos (status.md + actualización vigente) de una asignación, o None."""
    prod = datos.get("productos", {}).get(producto_id)
    if not prod:
        return None
    ubicada = _buscar_fila(status, desarrollador, str(prod.get("clave_normalizada", "")))
    if ubicada is None:
        return None
    dev, idx, tabla = ubicada
    entrada = (datos.get("actualizaciones_dev") or {}).get(_clave(producto_id, dev))
    return {
        campo: _valor_efectivo(entrada, campo, _celda(tabla.at[idx, columna]))
        for campo, (columna, _) in CAMPOS.items()
        if columna in tabla.columns
    }


# ---------- servicio ----------
def actualizar_status_asignacion(
    datos: dict[str, Any],
    producto_id: str,
    desarrollador: str,
    *,
    status: StatusIA,
    estado: str | None = None,
    porcentaje_avance: int | None = None,
    fecha_inicio: str | None = None,
    fecha_fin: str | None = None,
    ventana_pruebas: str | None = None,
    ultimo_comentario: str | None = None,
    actor: str,
    rol: str,
) -> list[str]:
    """Actualiza estado, avance, fechas y comentario de una asignación (clave de equipo).

    Devuelve las etiquetas de los campos que cambiaron (lista vacía si no hubo cambios).
    Pasar a Producción requiere rol Admin y la compuerta de entregables validados.
    """
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    prod = datos.get("productos", {}).get(producto_id)
    if not prod:
        raise ErrorTrazabilidad(f"El producto {producto_id} no existe.")
    ubicada = _buscar_fila(status, desarrollador, str(prod.get("clave_normalizada", "")))
    if ubicada is None:
        raise ErrorTrazabilidad(
            f"«{desarrollador}» no tiene asignado «{prod['nombre']}» en el status.md cargado."
        )
    dev, idx, tabla = ubicada
    clave_entrada = _clave(producto_id, dev)
    entrada = (datos.get("actualizaciones_dev") or {}).get(clave_entrada)
    crudo = {
        campo: _celda(tabla.at[idx, columna])
        for campo, (columna, _) in CAMPOS.items()
        if columna in tabla.columns
    }
    actual = {campo: _valor_efectivo(entrada, campo, valor) for campo, valor in crudo.items()}

    nuevos: dict[str, str] = {}
    if estado is not None:
        if estado not in ESTADO_COLOR:
            raise ErrorValidacion(f"Estado «{estado}» no válido. Opciones: {', '.join(ESTADO_COLOR)}.")
        nuevos["estado"] = estado
    if porcentaje_avance is not None:
        try:
            numero = int(porcentaje_avance)
        except (TypeError, ValueError) as exc:
            raise ErrorValidacion("El avance debe ser un número entre 0 y 100.") from exc
        if not 0 <= numero <= 100:
            raise ErrorValidacion("El avance debe estar entre 0 y 100.")
        nuevos["porcentaje_avance"] = f"{numero}%"
    if fecha_inicio is not None:
        nuevos["fecha_inicio"] = _fecha_o_vacio(fecha_inicio, "Inicio")
    if fecha_fin is not None:
        nuevos["fecha_fin"] = _fecha_o_vacio(fecha_fin, "Fin")
    if ventana_pruebas is not None:
        txt = _celda(ventana_pruebas) or SIN_DATO
        if len(txt) > _MAX_PRUEBAS:
            raise ErrorValidacion(f"Pruebas no puede superar {_MAX_PRUEBAS} caracteres.")
        nuevos["ventana_pruebas"] = txt
    if ultimo_comentario is not None and _celda(ultimo_comentario):
        nuevos["ultimo_comentario"] = _comentario_con_fecha(ultimo_comentario)

    cambios = {
        c: v for c, v in nuevos.items()
        if (pct(v) != pct(actual.get(c)) if c == "porcentaje_avance" else v != actual.get(c))
    }
    if not cambios:
        return []

    ini = {**actual, **cambios}["fecha_inicio"]
    fin = {**actual, **cambios}["fecha_fin"]
    if _FECHA_ISO.match(ini) and _FECHA_ISO.match(fin) and fin < ini:
        raise ErrorValidacion("La fecha de fin no puede ser anterior a la de inicio.")

    if cambios.get("estado") == ESTADO_PRODUCCION:
        exigir_permiso(rol, ROL_ADMIN, actor)
        ok, motivos = validar_entrega_producto(datos, producto_id)
        if not ok:
            raise ErrorValidacion(
                "No se puede pasar a Producción sin validar entregables obligatorios:\n- "
                + "\n- ".join(motivos)
            )

    actualizaciones = datos.setdefault("actualizaciones_dev", {})
    registro = actualizaciones.get(clave_entrada) or {
        "producto_id": producto_id,
        "desarrollador": dev,
        "campos": {},
    }
    campos = {c: v for c, v in (registro.get("campos") or {}).items() if _vigente(v, crudo.get(c, ""))}
    for campo, valor in cambios.items():
        if _celda(valor) == crudo.get(campo, ""):
            campos.pop(campo, None)
        else:
            campos[campo] = {"valor": valor, "base": crudo.get(campo, "")}
    if campos:
        registro.update(
            {
                "campos": campos,
                "actualizado_por": quien,
                "rol": rol,
                "actualizado_en": ahora_iso(),
            }
        )
        actualizaciones[clave_entrada] = registro
    else:
        actualizaciones.pop(clave_entrada, None)

    etiquetas = [CAMPOS[c][1] for c in cambios]
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="ACTUALIZAR_STATUS",
        entidad_tipo="PROD",
        entidad_id=producto_id,
        producto_id=producto_id,
        detalle=f"{dev}: "
        + "; ".join(f"{CAMPOS[c][1]}: {actual.get(c) or SIN_DATO} → {v}" for c, v in cambios.items()),
    )
    pm_migracion.migrar_desde_status(
        datos, status_efectivo(status, datos), actor=quien, rol=rol, registrar_audit=False
    )
    return etiquetas


def listar_vigentes(datos: dict[str, Any], status: StatusIA | None = None) -> list[dict[str, str]]:
    """Filas legibles de las actualizaciones de desarrolladores (vigentes frente al status.md)."""
    filas: list[dict[str, str]] = []
    productos = datos.get("productos", {})
    for entrada in (datos.get("actualizaciones_dev") or {}).values():
        pid = str(entrada.get("producto_id", ""))
        nombre = productos.get(pid, {}).get("nombre", pid)
        ubicada = (
            _buscar_fila(status, str(entrada.get("desarrollador", "")),
                         str(productos.get(pid, {}).get("clave_normalizada", "")))
            if status is not None
            else None
        )
        for campo, valor in (entrada.get("campos") or {}).items():
            columna = CAMPOS.get(campo, ("",))[0]
            if ubicada is not None and columna in ubicada[2].columns:
                if not _vigente(valor, ubicada[2].at[ubicada[1], columna]):
                    continue
            filas.append(
                {
                    "Producto": nombre,
                    "Desarrollador": str(entrada.get("desarrollador", "")),
                    "Campo": CAMPOS.get(campo, ("", campo))[1],
                    "Valor del equipo": str(valor.get("valor", "")),
                    "status.md decía": str(valor.get("base", "")),
                    "Actualizó": str(entrada.get("actualizado_por", "")),
                    "Cuándo (UTC)": str(entrada.get("actualizado_en", "")),
                }
            )
    return filas
