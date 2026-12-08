"""Servicios de dominio PM/EM: CRUD transaccional, permisos, trazabilidad y auditoría."""

from __future__ import annotations

from typing import Any

from pm_modelo import (
    AMBIENTES_RELEASE,
    ESTADOS_ALCANCE,
    ESTADOS_DECISION,
    ESTADOS_ENTREGABLE,
    ESTADOS_PR,
    ESTADOS_QA,
    ESTADOS_RELEASE,
    ESTADOS_UX,
    PENDIENTE,
    PRIORIDADES_TAREA,
    TIPOS_QA,
    TIPOS_TAREA,
    TIPOS_UX,
    ErrorTrazabilidad,
    ErrorValidacion,
    ahora_iso,
    calcular_avance_tarea,
    clave_normalizada,
    es_pendiente,
    hoy_iso,
    normalizar_datos,
    siguiente_id,
    subtareas_de_tarea,
    validar_dependencias_tarea,
    validar_entrega_producto,
    valor_o_pendiente,
)
from pm_permisos import ROL_ADMIN, ROL_EQUIPO, exigir_permiso, registrar_auditoria


def _prod_existe(datos: dict[str, Any], producto_id: str) -> dict[str, Any]:
    prod = datos.get("productos", {}).get(producto_id)
    if not prod:
        raise ErrorTrazabilidad(f"El producto {producto_id} no existe.")
    return prod


def _texto_obligatorio(valor: str, campo: str) -> str:
    limpio = " ".join(str(valor or "").split())
    if not limpio:
        raise ErrorValidacion(f"El campo «{campo}» es obligatorio.")
    return limpio


def _recalcular_tarea(datos: dict[str, Any], tarea_id: str) -> None:
    tarea = datos["tareas"][tarea_id]
    subs = subtareas_de_tarea(datos, tarea_id)
    pct, fuente = calcular_avance_tarea(tarea, subs)
    tarea["porcentaje_avance"] = pct
    tarea["avance_fuente"] = fuente
    tarea["actualizado_en"] = ahora_iso()


# ---------- PRODUCTOS ----------
def crear_producto(
    datos: dict[str, Any],
    *,
    nombre: str,
    responsable_principal: str,
    estado: str = "Pendiente",
    descripcion: str = PENDIENTE,
    objetivo_negocio: str = PENDIENTE,
    fecha_inicio: str = PENDIENTE,
    fecha_fin: str = PENDIENTE,
    alcance_original: str = PENDIENTE,
    repositorios: list[str] | None = None,
    actor: str,
    rol: str,
) -> str:
    quien = exigir_permiso(rol, ROL_ADMIN, actor)
    nombre_limpio = _texto_obligatorio(nombre, "Nombre del producto")
    clave = clave_normalizada(nombre_limpio)
    for pid_ex, p_ex in datos.get("productos", {}).items():
        if p_ex.get("clave_normalizada") == clave:
            raise ErrorValidacion(f"Ya existe el producto {pid_ex} con el nombre «{p_ex['nombre']}».")
    resp_limpio = _texto_obligatorio(responsable_principal, "Responsable principal")
    pid = siguiente_id(datos, "PROD")
    ahora = ahora_iso()
    alc = valor_o_pendiente(alcance_original)
    versiones = (
        [{"version": 1, "fecha": ahora, "alcance": alc, "scp_id": "BASE", "aprobado_por": quien}]
        if not es_pendiente(alc)
        else []
    )
    datos["productos"][pid] = {
        "id": pid,
        "clave_normalizada": clave,
        "nombre": nombre_limpio,
        "descripcion": valor_o_pendiente(descripcion),
        "objetivo_negocio": valor_o_pendiente(objetivo_negocio),
        "estado": estado,
        "porcentaje_avance": 0,
        "responsable_principal": resp_limpio,
        "equipo": [resp_limpio],
        "asignaciones_status": [],
        "fecha_inicio": valor_o_pendiente(fecha_inicio),
        "fecha_fin": valor_o_pendiente(fecha_fin),
        "ventana_pruebas": PENDIENTE,
        "ultimo_comentario": PENDIENTE,
        "bloqueado": estado == "Bloqueado",
        "motivo_bloqueo": "",
        "alcance_original": alc,
        "alcance_actual": alc,
        "alcance_actual_version": 1 if versiones else 0,
        "versiones_alcance": versiones,
        "diseno_original": {
            "mockup_url": PENDIENTE,
            "prototipo_url": PENDIENTE,
            "componentes": PENDIENTE,
            "colores": PENDIENTE,
            "tipografias": PENDIENTE,
            "responsive": PENDIENTE,
            "version": PENDIENTE,
            "notas": PENDIENTE,
        },
        "repositorios": [r.strip() for r in (repositorios or []) if r.strip()],
        "origen": "app",
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="PROD",
        entidad_id=pid,
        producto_id=pid,
        detalle=f"Producto creado: {nombre_limpio} ({estado})",
    )
    return pid


def actualizar_info_producto(
    datos: dict[str, Any],
    producto_id: str,
    *,
    descripcion: str | None = None,
    objetivo_negocio: str | None = None,
    alcance_original: str | None = None,
    repositorios: list[str] | None = None,
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    prod = _prod_existe(datos, producto_id)
    cambios: list[str] = []
    if descripcion is not None:
        nuevo = valor_o_pendiente(descripcion)
        if nuevo != prod.get("descripcion"):
            prod["descripcion"] = nuevo
            cambios.append("descripción")
    if objetivo_negocio is not None:
        nuevo = valor_o_pendiente(objetivo_negocio)
        if nuevo != prod.get("objetivo_negocio"):
            prod["objetivo_negocio"] = nuevo
            cambios.append("objetivo de negocio")
    if alcance_original is not None:
        nuevo = valor_o_pendiente(alcance_original)
        # Solo permite definir la línea base si aún estaba pendiente; si ya existe alcance aprobado,
        # debe gestionarse mediante un Cambio de Alcance (SCP-xxxx).
        if not es_pendiente(prod.get("alcance_original")) and nuevo != prod.get("alcance_original"):
            raise ErrorValidacion(
                "El alcance base ya fue establecido. Para modificar el alcance usa un Cambio de alcance (SCP)."
            )
        if nuevo != prod.get("alcance_original"):
            prod["alcance_original"] = nuevo
            if es_pendiente(prod.get("alcance_actual")):
                prod["alcance_actual"] = nuevo
                prod["alcance_actual_version"] = 1
                prod["versiones_alcance"] = [
                    {
                        "version": 1,
                        "fecha": ahora_iso(),
                        "alcance": nuevo,
                        "scp_id": "BASE",
                        "aprobado_por": quien,
                    }
                ]
            cambios.append("alcance base")
    if repositorios is not None:
        limpios = list(dict.fromkeys(r.strip() for r in repositorios if r.strip()))
        if limpios != prod.get("repositorios", []):
            prod["repositorios"] = limpios
            cambios.append("repositorios")
    if cambios:
        prod["actualizado_en"] = ahora_iso()
        registrar_auditoria(
            datos,
            quien=quien,
            rol=rol,
            accion="ACTUALIZAR",
            entidad_tipo="PROD",
            entidad_id=producto_id,
            producto_id=producto_id,
            detalle=f"Actualizado ({', '.join(cambios)})",
        )


def marcar_producto_entregado(
    datos: dict[str, Any],
    producto_id: str,
    *,
    actor: str,
    rol: str,
) -> None:
    """Regla 5: exige rol Admin y todos los entregables obligatorios validados con evidencia."""
    quien = exigir_permiso(rol, ROL_ADMIN, actor)
    prod = _prod_existe(datos, producto_id)
    ok, motivos = validar_entrega_producto(datos, producto_id)
    if not ok:
        raise ErrorValidacion(
            "No se puede marcar el producto como entregado:\n- " + "\n- ".join(motivos)
        )
    estado_prev = prod.get("estado", "Pendiente")
    prod["estado"] = "Producción"
    prod["bloqueado"] = False
    prod["actualizado_en"] = ahora_iso()
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="ENTREGAR_PRODUCTO",
        entidad_tipo="PROD",
        entidad_id=producto_id,
        producto_id=producto_id,
        detalle=f"Producto marcado como entregado/Producción (antes: {estado_prev}) con entregables validados.",
    )


# ---------- CONFIGURACIÓN WORKFLOW ----------
def actualizar_config_workflow(
    datos: dict[str, Any],
    *,
    estados_tarea: list[str],
    transiciones_tarea: dict[str, list[str]],
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_ADMIN, actor)
    limpios = list(dict.fromkeys(e.strip() for e in estados_tarea if e.strip()))
    if not limpios or "Completada" not in limpios:
        raise ErrorValidacion("La lista de estados debe incluir al menos un estado inicial y 'Completada'.")
    trans_limpias: dict[str, list[str]] = {}
    for orig in limpios:
        dests = [d.strip() for d in transiciones_tarea.get(orig, []) if d.strip() in limpios and d.strip() != orig]
        trans_limpias[orig] = list(dict.fromkeys(dests))
    datos["config_workflow"] = {
        "estados_tarea": limpios,
        "transiciones_tarea": trans_limpias,
    }
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CONFIGURAR_WORKFLOW",
        entidad_tipo="CONFIG",
        entidad_id="WORKFLOW_TAREAS",
        detalle=f"Estados configurados: {', '.join(limpios)}",
    )


# ---------- TAREAS Y SUBTAREAS ----------
def crear_tarea(
    datos: dict[str, Any],
    producto_id: str,
    *,
    nombre: str,
    descripcion: str = PENDIENTE,
    tipo: str = "Desarrollo",
    responsable: str = PENDIENTE,
    prioridad: str = "Media",
    estado: str | None = None,
    fecha_inicio: str = PENDIENTE,
    fecha_limite: str = PENDIENTE,
    dependencias: list[str] | None = None,
    criterios_aceptacion: list[str] | None = None,
    actor: str,
    rol: str,
) -> str:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    _prod_existe(datos, producto_id)
    nombre_limpio = _texto_obligatorio(nombre, "Nombre de la tarea")
    if prioridad not in PRIORIDADES_TAREA:
        raise ErrorValidacion(f"Prioridad inválida: {prioridad}")
    if tipo not in TIPOS_TAREA:
        raise ErrorValidacion(f"Tipo de tarea inválido: {tipo}")
    estados_validos = datos.get("config_workflow", {}).get("estados_tarea", [])
    estado_final = estado or (estados_validos[0] if estados_validos else "Pendiente")
    if estados_validos and estado_final not in estados_validos:
        raise ErrorValidacion(f"Estado de tarea no configurado: {estado_final}")
    deps = validar_dependencias_tarea(datos.get("tareas", {}), None, dependencias or [])

    criterios = []
    for i, c in enumerate(criterios_aceptacion or [], start=1):
        txt = " ".join(str(c).split())
        if txt:
            criterios.append({"id": f"CA-{i}", "texto": txt, "verificado": False, "evidencia": ""})

    tid = siguiente_id(datos, "TASK")
    ahora = ahora_iso()
    datos["tareas"][tid] = {
        "id": tid,
        "producto_id": producto_id,
        "nombre": nombre_limpio,
        "descripcion": valor_o_pendiente(descripcion),
        "tipo": tipo,
        "responsable": valor_o_pendiente(responsable),
        "prioridad": prioridad,
        "estado": estado_final,
        "fecha_creacion": hoy_iso(),
        "fecha_inicio": valor_o_pendiente(fecha_inicio),
        "fecha_limite": valor_o_pendiente(fecha_limite),
        "porcentaje_avance": 0,
        "avance_fuente": "estado inicial",
        "dependencias": deps,
        "criterios_aceptacion": criterios,
        "evidencias": [],
        "comentarios": [],
        "historial_cambios": [
            {"fecha": ahora, "por": quien, "campo": "creación", "antes": "—", "despues": estado_final}
        ],
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    _recalcular_tarea(datos, tid)
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="TASK",
        entidad_id=tid,
        producto_id=producto_id,
        detalle=f"Tarea creada: {nombre_limpio} ({tipo}, {prioridad})",
    )
    return tid


def cambiar_estado_tarea(
    datos: dict[str, Any],
    tarea_id: str,
    nuevo_estado: str,
    *,
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    tarea = datos.get("tareas", {}).get(tarea_id)
    if not tarea:
        raise ErrorTrazabilidad(f"La tarea {tarea_id} no existe.")
    wf = datos.get("config_workflow", {})
    estados = wf.get("estados_tarea", [])
    if estados and nuevo_estado not in estados:
        raise ErrorValidacion(f"Estado «{nuevo_estado}» no está permitido en la configuración actual.")
    actual = tarea.get("estado", "Pendiente")
    if nuevo_estado == actual:
        return
    permitidos = wf.get("transiciones_tarea", {}).get(actual, [])
    if nuevo_estado not in permitidos:
        raise ErrorValidacion(
            f"Transición no permitida de «{actual}» a «{nuevo_estado}». "
            f"Permitidos: {', '.join(permitidos) or 'ninguno'}."
        )
    if nuevo_estado == "Completada":
        subs = subtareas_de_tarea(datos, tarea_id)
        if any(not s.get("hecha") for s in subs):
            raise ErrorValidacion(
                "No se puede completar la tarea mientras existan subtareas pendientes."
            )
        if any(not c.get("verificado") for c in tarea.get("criterios_aceptacion", [])):
            raise ErrorValidacion(
                "No se puede completar la tarea sin verificar todos los criterios de aceptación."
            )
    ahora = ahora_iso()
    tarea["estado"] = nuevo_estado
    tarea.setdefault("historial_cambios", []).append(
        {"fecha": ahora, "por": quien, "campo": "estado", "antes": actual, "despues": nuevo_estado}
    )
    _recalcular_tarea(datos, tarea_id)
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CAMBIAR_ESTADO",
        entidad_tipo="TASK",
        entidad_id=tarea_id,
        producto_id=tarea["producto_id"],
        detalle=f"Estado de tarea: {actual} → {nuevo_estado} (avance {tarea['porcentaje_avance']}%)",
    )


def actualizar_dependencias_tarea(
    datos: dict[str, Any],
    tarea_id: str,
    dependencias: list[str],
    *,
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    tarea = datos.get("tareas", {}).get(tarea_id)
    if not tarea:
        raise ErrorTrazabilidad(f"La tarea {tarea_id} no existe.")
    limpias = validar_dependencias_tarea(datos["tareas"], tarea_id, dependencias)
    antes = list(tarea.get("dependencias", []))
    tarea["dependencias"] = limpias
    ahora = ahora_iso()
    tarea.setdefault("historial_cambios", []).append(
        {"fecha": ahora, "por": quien, "campo": "dependencias", "antes": str(antes), "despues": str(limpias)}
    )
    tarea["actualizado_en"] = ahora
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="ACTUALIZAR",
        entidad_tipo="TASK",
        entidad_id=tarea_id,
        producto_id=tarea["producto_id"],
        detalle=f"Dependencias actualizadas: {', '.join(limpias) or 'ninguna'}",
    )


def agregar_criterio_aceptacion(
    datos: dict[str, Any],
    tarea_id: str,
    texto: str,
    *,
    actor: str,
    rol: str,
) -> str:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    tarea = datos.get("tareas", {}).get(tarea_id)
    if not tarea:
        raise ErrorTrazabilidad(f"La tarea {tarea_id} no existe.")
    limpio = _texto_obligatorio(texto, "Criterio de aceptación")
    criterios = tarea.setdefault("criterios_aceptacion", [])
    cid = f"CA-{len(criterios) + 1}"
    criterios.append({"id": cid, "texto": limpio, "verificado": False, "evidencia": ""})
    tarea.setdefault("historial_cambios", []).append(
        {"fecha": ahora_iso(), "por": quien, "campo": "criterio_aceptacion", "antes": "—", "despues": f"{cid}: {limpio}"}
    )
    _recalcular_tarea(datos, tarea_id)
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="ACTUALIZAR",
        entidad_tipo="TASK",
        entidad_id=tarea_id,
        producto_id=tarea["producto_id"],
        detalle=f"Criterio {cid} agregado: {limpio}",
    )
    return cid


def verificar_criterio_aceptacion(
    datos: dict[str, Any],
    tarea_id: str,
    criterio_id: str,
    verificado: bool,
    *,
    evidencia: str = "",
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    tarea = datos.get("tareas", {}).get(tarea_id)
    if not tarea:
        raise ErrorTrazabilidad(f"La tarea {tarea_id} no existe.")
    for c in tarea.get("criterios_aceptacion", []):
        if c.get("id") == criterio_id:
            antes = bool(c.get("verificado"))
            c["verificado"] = bool(verificado)
            if evidencia.strip():
                c["evidencia"] = evidencia.strip()
            tarea.setdefault("historial_cambios", []).append(
                {
                    "fecha": ahora_iso(),
                    "por": quien,
                    "campo": f"criterio:{criterio_id}",
                    "antes": "Verificado" if antes else "Pendiente",
                    "despues": "Verificado" if verificado else "Pendiente",
                }
            )
            _recalcular_tarea(datos, tarea_id)
            registrar_auditoria(
                datos,
                quien=quien,
                rol=rol,
                accion="VERIFICAR_CRITERIO",
                entidad_tipo="TASK",
                entidad_id=tarea_id,
                producto_id=tarea["producto_id"],
                detalle=f"Criterio {criterio_id} → {'verificado' if verificado else 'pendiente'} (avance {tarea['porcentaje_avance']}%)",
            )
            return
    raise ErrorValidacion(f"No se encontró el criterio {criterio_id} en {tarea_id}.")


def agregar_evidencia_tarea(
    datos: dict[str, Any],
    tarea_id: str,
    *,
    descripcion: str,
    url_o_archivo: str,
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    tarea = datos.get("tareas", {}).get(tarea_id)
    if not tarea:
        raise ErrorTrazabilidad(f"La tarea {tarea_id} no existe.")
    desc = _texto_obligatorio(descripcion, "Descripción de la evidencia")
    url = _texto_obligatorio(url_o_archivo, "Archivo o URL de evidencia")
    ahora = ahora_iso()
    tarea.setdefault("evidencias", []).append(
        {"descripcion": desc, "url_o_archivo": url, "fecha": ahora, "por": quien}
    )
    tarea.setdefault("historial_cambios", []).append(
        {"fecha": ahora, "por": quien, "campo": "evidencia", "antes": "—", "despues": url}
    )
    tarea["actualizado_en"] = ahora
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="AGREGAR_EVIDENCIA",
        entidad_tipo="TASK",
        entidad_id=tarea_id,
        producto_id=tarea["producto_id"],
        detalle=f"Evidencia agregada: {desc} ({url})",
    )


def agregar_comentario_tarea(
    datos: dict[str, Any],
    tarea_id: str,
    texto: str,
    *,
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    tarea = datos.get("tareas", {}).get(tarea_id)
    if not tarea:
        raise ErrorTrazabilidad(f"La tarea {tarea_id} no existe.")
    msg = _texto_obligatorio(texto, "Comentario")
    ahora = ahora_iso()
    tarea.setdefault("comentarios", []).append({"fecha": ahora, "autor": quien, "texto": msg})
    tarea["actualizado_en"] = ahora
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="COMENTAR",
        entidad_tipo="TASK",
        entidad_id=tarea_id,
        producto_id=tarea["producto_id"],
        detalle=f"Comentario: {msg}",
    )


def crear_subtarea_pm(
    datos: dict[str, Any],
    tarea_id: str,
    *,
    texto: str,
    responsable: str = PENDIENTE,
    fecha_limite: str = PENDIENTE,
    actor: str,
    rol: str,
) -> str:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    tarea = datos.get("tareas", {}).get(tarea_id)
    if not tarea:
        raise ErrorTrazabilidad(f"Toda subtarea debe pertenecer a una tarea existente ({tarea_id} no existe).")
    limpio = _texto_obligatorio(texto, "Texto de la subtarea")
    sid = siguiente_id(datos, "SUB")
    ahora = ahora_iso()
    datos["subtareas"][sid] = {
        "id": sid,
        "producto_id": tarea["producto_id"],
        "tarea_id": tarea_id,
        "texto": limpio,
        "hecha": False,
        "responsable": valor_o_pendiente(responsable),
        "fecha_limite": valor_o_pendiente(fecha_limite),
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    _recalcular_tarea(datos, tarea_id)
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="SUB",
        entidad_id=sid,
        producto_id=tarea["producto_id"],
        detalle=f"Subtarea creada en {tarea_id}: {limpio}",
    )
    return sid


def marcar_subtarea_pm(
    datos: dict[str, Any],
    subtarea_id: str,
    hecha: bool,
    *,
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    sub = datos.get("subtareas", {}).get(subtarea_id)
    if not sub:
        raise ErrorTrazabilidad(f"La subtarea {subtarea_id} no existe.")
    sub["hecha"] = bool(hecha)
    sub["actualizado_en"] = ahora_iso()
    _recalcular_tarea(datos, sub["tarea_id"])
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="MARCAR_SUBTAREA",
        entidad_tipo="SUB",
        entidad_id=subtarea_id,
        producto_id=sub["producto_id"],
        detalle=f"Subtarea {'completada' if hecha else 'reabierta'}: {sub['texto']}",
    )


# ---------- ENTREGABLES ----------
def crear_entregable(
    datos: dict[str, Any],
    producto_id: str,
    *,
    nombre: str,
    descripcion: str = PENDIENTE,
    responsable: str = PENDIENTE,
    fecha_comprometida: str = PENDIENTE,
    evidencia_url: str = "",
    tarea_id: str = "",
    version: str = "v1.0",
    obligatorio: bool = True,
    actor: str,
    rol: str,
) -> str:
    """Crea `DEL-0001`. Regla 12: todo entregable tiene evidencia (obligatoria al crear/validar)."""
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    _prod_existe(datos, producto_id)
    nombre_limpio = _texto_obligatorio(nombre, "Nombre del entregable")
    evidencia_limpia = _texto_obligatorio(evidencia_url, "Archivo / URL de evidencia del entregable")
    if tarea_id and tarea_id not in datos.get("tareas", {}):
        raise ErrorTrazabilidad(f"La tarea relacionada {tarea_id} no existe.")
    did = siguiente_id(datos, "DEL")
    ahora = ahora_iso()
    datos["entregables"][did] = {
        "id": did,
        "producto_id": producto_id,
        "nombre": nombre_limpio,
        "descripcion": valor_o_pendiente(descripcion),
        "responsable": valor_o_pendiente(responsable),
        "fecha_comprometida": valor_o_pendiente(fecha_comprometida),
        "evidencia_url": evidencia_limpia,
        "tarea_id": tarea_id,
        "version": valor_o_pendiente(version),
        "obligatorio": bool(obligatorio),
        "estado_validacion": "Pendiente",
        "aprobador": PENDIENTE,
        "fecha_aprobacion": PENDIENTE,
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="DEL",
        entidad_id=did,
        producto_id=producto_id,
        detalle=f"Entregable creado: {nombre_limpio} (obligatorio={obligatorio})",
    )
    return did


def validar_entregable(
    datos: dict[str, Any],
    entregable_id: str,
    nuevo_estado: str,
    *,
    evidencia_url: str | None = None,
    actor: str,
    rol: str,
) -> None:
    if nuevo_estado not in ESTADOS_ENTREGABLE:
        raise ErrorValidacion(f"Estado de validación inválido: {nuevo_estado}")
    rol_req = ROL_ADMIN if nuevo_estado in {"Aprobado", "Rechazado"} else ROL_EQUIPO
    quien = exigir_permiso(rol, rol_req, actor)
    deliv = datos.get("entregables", {}).get(entregable_id)
    if not deliv:
        raise ErrorTrazabilidad(f"El entregable {entregable_id} no existe.")
    if evidencia_url is not None and evidencia_url.strip():
        deliv["evidencia_url"] = evidencia_url.strip()
    if nuevo_estado == "Aprobado" and es_pendiente(deliv.get("evidencia_url")):
        raise ErrorValidacion("No se puede aprobar un entregable sin archivo o URL de evidencia.")
    prev = deliv.get("estado_validacion", "Pendiente")
    deliv["estado_validacion"] = nuevo_estado
    ahora = ahora_iso()
    if nuevo_estado in {"Aprobado", "Rechazado"}:
        deliv["aprobador"] = quien
        deliv["fecha_aprobacion"] = hoy_iso()
    deliv["actualizado_en"] = ahora
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="APROBAR" if nuevo_estado == "Aprobado" else "VALIDAR_ENTREGABLE",
        entidad_tipo="DEL",
        entidad_id=entregable_id,
        producto_id=deliv["producto_id"],
        detalle=f"Validación de entregable {deliv['nombre']}: {prev} → {nuevo_estado}",
    )


# ---------- PULL REQUESTS ----------
def registrar_o_actualizar_pr(
    datos: dict[str, Any],
    *,
    proveedor: str,
    id_original: str,
    url: str,
    repositorio: str,
    titulo: str,
    rama_origen: str,
    rama_destino: str,
    autor: str,
    revisores: list[str] | None = None,
    estado: str = "Abierto",
    fecha_apertura: str = PENDIENTE,
    fecha_aprobacion: str = PENDIENTE,
    fecha_merge: str = PENDIENTE,
    archivos_afectados: list[str] | None = None,
    componentes_afectados: list[str] | None = None,
    producto_id: str = "",
    tarea_id: str = "",
    numero_original: str | int = "",
    actor: str,
    rol: str,
) -> tuple[str, bool]:
    """Registra o actualiza un PR evitando duplicados por `(proveedor, repositorio, id_original)`.

    Devuelve `(pr_id, es_nuevo)`.
    """
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    prov = proveedor.strip().lower()
    if prov not in {"github", "gitlab"}:
        raise ErrorValidacion(f"Proveedor Git no soportado: {proveedor}")
    if estado not in ESTADOS_PR:
        raise ErrorValidacion(f"Estado de PR inválido: {estado}")
    if producto_id:
        _prod_existe(datos, producto_id)
    if tarea_id:
        tarea = datos.get("tareas", {}).get(tarea_id)
        if not tarea:
            raise ErrorTrazabilidad(f"La tarea relacionada {tarea_id} no existe.")
        if not producto_id:
            producto_id = tarea["producto_id"]

    repo_limpio = _texto_obligatorio(repositorio, "Repositorio")
    id_orig_limpio = _texto_obligatorio(str(id_original), "ID original del proveedor")
    url_limpia = _texto_obligatorio(url, "URL del Pull Request")

    clave_dedupe = (prov, clave_normalizada(repo_limpio), id_orig_limpio.casefold())
    existente_id = None
    for pid_pr, pr in datos.get("pull_requests", {}).items():
        pr_key = (
            str(pr.get("proveedor", "")).lower(),
            clave_normalizada(str(pr.get("repositorio", ""))),
            str(pr.get("id_original", "")).casefold(),
        )
        if pr_key == clave_dedupe or (url_limpia and pr.get("url") == url_limpia):
            existente_id = pid_pr
            break

    ahora = ahora_iso()
    payload = {
        "proveedor": prov,
        "id_original": id_orig_limpio,
        "numero_original": str(numero_original or id_orig_limpio),
        "url": url_limpia,
        "titulo": valor_o_pendiente(titulo),
        "repositorio": repo_limpio,
        "rama_origen": valor_o_pendiente(rama_origen),
        "rama_destino": valor_o_pendiente(rama_destino),
        "autor": valor_o_pendiente(autor),
        "revisores": list(dict.fromkeys(r.strip() for r in (revisores or []) if r.strip())),
        "estado": estado,
        "fecha_apertura": valor_o_pendiente(fecha_apertura),
        "fecha_aprobacion": valor_o_pendiente(fecha_aprobacion),
        "fecha_merge": valor_o_pendiente(fecha_merge),
        "archivos_afectados": list(archivos_afectados or []),
        "componentes_afectados": list(componentes_afectados or []),
        "actualizado_en": ahora,
    }

    if existente_id:
        pr_ex = datos["pull_requests"][existente_id]
        if producto_id:
            pr_ex["producto_id"] = producto_id
        if tarea_id:
            pr_ex["tarea_id"] = tarea_id
        pr_ex.update(payload)
        registrar_auditoria(
            datos,
            quien=quien,
            rol=rol,
            accion="SINCRONIZAR_PR",
            entidad_tipo="PR",
            entidad_id=existente_id,
            producto_id=pr_ex.get("producto_id", ""),
            detalle=f"PR actualizado sin duplicar ({prov}:{repo_limpio}#{id_orig_limpio}) → {estado}",
        )
        return existente_id, False

    pr_id = siguiente_id(datos, "PR")
    datos["pull_requests"][pr_id] = {
        "id": pr_id,
        "producto_id": producto_id,
        "tarea_id": tarea_id,
        "creado_en": ahora,
        **payload,
    }
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="PR",
        entidad_id=pr_id,
        producto_id=producto_id,
        detalle=f"PR registrado ({prov}:{repo_limpio}#{id_orig_limpio}) [{estado}]",
    )
    return pr_id, True


def vincular_pr(
    datos: dict[str, Any],
    pr_id: str,
    *,
    producto_id: str,
    tarea_id: str = "",
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    pr = datos.get("pull_requests", {}).get(pr_id)
    if not pr:
        raise ErrorTrazabilidad(f"El PR {pr_id} no existe.")
    _prod_existe(datos, producto_id)
    if tarea_id:
        tarea = datos.get("tareas", {}).get(tarea_id)
        if not tarea:
            raise ErrorTrazabilidad(f"La tarea {tarea_id} no existe.")
        if tarea["producto_id"] != producto_id:
            raise ErrorTrazabilidad(
                f"La tarea {tarea_id} pertenece a {tarea['producto_id']}, no a {producto_id}."
            )
    pr["producto_id"] = producto_id
    pr["tarea_id"] = tarea_id
    pr["actualizado_en"] = ahora_iso()
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="VINCULAR_PR",
        entidad_tipo="PR",
        entidad_id=pr_id,
        producto_id=producto_id,
        detalle=f"PR vinculado a producto {producto_id}" + (f" y tarea {tarea_id}" if tarea_id else ""),
    )


# ---------- DECISIONES IMPORTANTES ----------
def crear_decision(
    datos: dict[str, Any],
    producto_id: str,
    *,
    titulo: str,
    contexto: str,
    problema: str,
    alternativas: list[str],
    decision_final: str,
    justificacion: str,
    responsable: str,
    impacto: str,
    tareas_afectadas: list[str] | None = None,
    entregables_afectados: list[str] | None = None,
    productos_afectados: list[str] | None = None,
    actor: str,
    rol: str,
) -> str:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    _prod_existe(datos, producto_id)
    tit = _texto_obligatorio(titulo, "Título de la decisión")
    resp = _texto_obligatorio(responsable, "Responsable de la decisión")
    prods = list(dict.fromkeys([producto_id, *(productos_afectados or [])]))
    for pid in prods:
        _prod_existe(datos, pid)
    for tid in tareas_afectadas or []:
        if tid not in datos.get("tareas", {}):
            raise ErrorTrazabilidad(f"La tarea afectada {tid} no existe.")
    for did in entregables_afectados or []:
        if did not in datos.get("entregables", {}):
            raise ErrorTrazabilidad(f"El entregable afectado {did} no existe.")

    dec_id = siguiente_id(datos, "DEC")
    ahora = ahora_iso()
    datos["decisiones"][dec_id] = {
        "id": dec_id,
        "producto_id": producto_id,
        "titulo": tit,
        "contexto": valor_o_pendiente(contexto),
        "problema": valor_o_pendiente(problema),
        "alternativas": [a.strip() for a in alternativas if a.strip()],
        "decision_final": valor_o_pendiente(decision_final),
        "justificacion": valor_o_pendiente(justificacion),
        "responsable": resp,
        "aprobador": PENDIENTE,
        "estado": "Pendiente",
        "fecha": hoy_iso(),
        "impacto": valor_o_pendiente(impacto),
        "tareas_afectadas": list(dict.fromkeys(tareas_afectadas or [])),
        "entregables_afectados": list(dict.fromkeys(entregables_afectados or [])),
        "productos_afectados": prods,
        "historial_inalterable": [
            {
                "fecha": ahora,
                "por": quien,
                "evento": "Registro inicial (Pendiente de aprobación)",
                "decision_final": valor_o_pendiente(decision_final),
            }
        ],
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="DEC",
        entidad_id=dec_id,
        producto_id=producto_id,
        detalle=f"Decisión registrada: {tit} (Responsable: {resp})",
    )
    return dec_id


def resolver_decision(
    datos: dict[str, Any],
    decision_id: str,
    nuevo_estado: str,
    *,
    nota_resolucion: str = "",
    actor: str,
    rol: str,
) -> None:
    if nuevo_estado not in ESTADOS_DECISION or nuevo_estado == "Pendiente":
        raise ErrorValidacion(f"Resolución inválida para decisión: {nuevo_estado}")
    quien = exigir_permiso(rol, ROL_ADMIN, actor)
    dec = datos.get("decisiones", {}).get(decision_id)
    if not dec:
        raise ErrorTrazabilidad(f"La decisión {decision_id} no existe.")
    prev = dec.get("estado", "Pendiente")
    ahora = ahora_iso()
    dec["estado"] = nuevo_estado
    dec["aprobador"] = quien
    dec["actualizado_en"] = ahora
    # Historial inalterable: únicamente se anexan nuevos eventos, nunca se borran ni editan previos.
    dec["historial_inalterable"] = [
        *dec.get("historial_inalterable", []),
        {
            "fecha": ahora,
            "por": quien,
            "evento": f"{prev} → {nuevo_estado}",
            "nota": nota_resolucion.strip(),
        },
    ]
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="APROBAR" if nuevo_estado == "Aprobada" else "RESOLVER_DECISION",
        entidad_tipo="DEC",
        entidad_id=decision_id,
        producto_id=dec["producto_id"],
        detalle=f"Decisión {dec['titulo']}: {prev} → {nuevo_estado}",
    )


# ---------- CONTROL DE CAMBIOS DE ALCANCE ----------
def crear_cambio_alcance(
    datos: dict[str, Any],
    producto_id: str,
    *,
    titulo: str,
    alcance_original: str,
    cambio_solicitado: str,
    solicitante: str,
    justificacion: str,
    impacto_cronograma: str,
    impacto_presupuesto: str = "No aplica",
    impacto_tecnico: str = PENDIENTE,
    impacto_funcional: str = PENDIENTE,
    nuevas_tareas: list[str] | None = None,
    entregables_afectados: list[str] | None = None,
    actor: str,
    rol: str,
) -> str:
    """Registra `SCP-0001`. No incorpora el cambio al alcance aprobado hasta obtener autorización Admin."""
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    prod = _prod_existe(datos, producto_id)
    tit = _texto_obligatorio(titulo, "Título del cambio de alcance")
    solic = _texto_obligatorio(solicitante, "Solicitante")
    cambio = _texto_obligatorio(cambio_solicitado, "Cambio solicitado")
    just = _texto_obligatorio(justificacion, "Justificación")

    orig = valor_o_pendiente(alcance_original)
    if es_pendiente(orig):
        orig = prod.get("alcance_actual") or prod.get("alcance_original") or PENDIENTE
    elif es_pendiente(prod.get("alcance_original")):
        prod["alcance_original"] = orig
        if es_pendiente(prod.get("alcance_actual")):
            prod["alcance_actual"] = orig
            prod["alcance_actual_version"] = 1
            prod["versiones_alcance"] = [
                {
                    "version": 1,
                    "fecha": ahora_iso(),
                    "alcance": orig,
                    "scp_id": "BASE",
                    "aprobado_por": quien,
                }
            ]

    scp_id = siguiente_id(datos, "SCP")
    ahora = ahora_iso()
    datos["cambios_alcance"][scp_id] = {
        "id": scp_id,
        "producto_id": producto_id,
        "titulo": tit,
        "alcance_original": orig,
        "cambio_solicitado": cambio,
        "solicitante": solic,
        "justificacion": just,
        "impacto_cronograma": valor_o_pendiente(impacto_cronograma),
        "impacto_presupuesto": valor_o_pendiente(impacto_presupuesto),
        "impacto_tecnico": valor_o_pendiente(impacto_tecnico),
        "impacto_funcional": valor_o_pendiente(impacto_funcional),
        "nuevas_tareas": [t.strip() for t in (nuevas_tareas or []) if t.strip()],
        "entregables_afectados": list(dict.fromkeys(entregables_afectados or [])),
        "aprobador": PENDIENTE,
        "estado": "Solicitado",
        "fecha_solicitud": hoy_iso(),
        "fecha_resolucion": PENDIENTE,
        "version_alcance_resultante": None,
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="SCP",
        entidad_id=scp_id,
        producto_id=producto_id,
        detalle=f"Cambio de alcance solicitado ({tit}) por {solic}; pendiente de aprobación.",
    )
    return scp_id


def resolver_cambio_alcance(
    datos: dict[str, Any],
    scp_id: str,
    nuevo_estado: str,
    *,
    alcance_resultante: str = "",
    actor: str,
    rol: str,
) -> None:
    """Aprueba o rechaza explícitamente un cambio de alcance (`ADMIN_PASSWORD`)."""
    if nuevo_estado not in ESTADOS_ALCANCE:
        raise ErrorValidacion(f"Estado de cambio de alcance inválido: {nuevo_estado}")
    rol_req = ROL_ADMIN if nuevo_estado in {"Aprobado", "Rechazado"} else ROL_EQUIPO
    quien = exigir_permiso(rol, rol_req, actor)
    scp = datos.get("cambios_alcance", {}).get(scp_id)
    if not scp:
        raise ErrorTrazabilidad(f"El cambio de alcance {scp_id} no existe.")
    if scp.get("estado") in {"Aprobado", "Rechazado"}:
        raise ErrorValidacion(f"El cambio {scp_id} ya fue resuelto como «{scp['estado']}».")

    prod = _prod_existe(datos, scp["producto_id"])
    ahora = ahora_iso()
    scp["estado"] = nuevo_estado
    scp["actualizado_en"] = ahora

    if nuevo_estado == "Aprobado":
        scp["aprobador"] = quien
        scp["fecha_resolucion"] = hoy_iso()
        nueva_ver = int(prod.get("alcance_actual_version", 0)) + 1
        texto_nuevo = (
            alcance_resultante.strip()
            or f"{scp['alcance_original']} + [{scp_id}] {scp['cambio_solicitado']}"
        )
        prod["alcance_actual"] = texto_nuevo
        prod["alcance_actual_version"] = nueva_ver
        prod.setdefault("versiones_alcance", []).append(
            {
                "version": nueva_ver,
                "fecha": ahora,
                "alcance": texto_nuevo,
                "scp_id": scp_id,
                "aprobado_por": quien,
            }
        )
        prod["actualizado_en"] = ahora
        scp["version_alcance_resultante"] = nueva_ver
    elif nuevo_estado == "Rechazado":
        scp["aprobador"] = quien
        scp["fecha_resolucion"] = hoy_iso()

    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="APROBAR_ALCANCE" if nuevo_estado == "Aprobado" else "ACTUALIZAR_ALCANCE",
        entidad_tipo="SCP",
        entidad_id=scp_id,
        producto_id=scp["producto_id"],
        detalle=f"Cambio de alcance {scp_id} → {nuevo_estado}",
    )


# ---------- LOOK & FEEL / UX-UI ----------
def actualizar_diseno_original(
    datos: dict[str, Any],
    producto_id: str,
    *,
    mockup_url: str = PENDIENTE,
    prototipo_url: str = PENDIENTE,
    componentes: str = PENDIENTE,
    colores: str = PENDIENTE,
    tipografias: str = PENDIENTE,
    responsive: str = PENDIENTE,
    version: str = "v1.0",
    notas: str = PENDIENTE,
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    prod = _prod_existe(datos, producto_id)
    prod["diseno_original"] = {
        "mockup_url": valor_o_pendiente(mockup_url),
        "prototipo_url": valor_o_pendiente(prototipo_url),
        "componentes": valor_o_pendiente(componentes),
        "colores": valor_o_pendiente(colores),
        "tipografias": valor_o_pendiente(tipografias),
        "responsive": valor_o_pendiente(responsive),
        "version": valor_o_pendiente(version),
        "notas": valor_o_pendiente(notas),
    }
    prod["actualizado_en"] = ahora_iso()
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="ACTUALIZAR_DISENO_BASE",
        entidad_tipo="PROD",
        entidad_id=producto_id,
        producto_id=producto_id,
        detalle=f"Línea base Look & Feel actualizada (versión {prod['diseno_original']['version']})",
    )


def crear_cambio_ux(
    datos: dict[str, Any],
    producto_id: str,
    *,
    titulo: str,
    version: str,
    responsable: str,
    justificacion: str,
    tipo_cambio: str = "Solicitud de cambio",
    componentes: str = PENDIENTE,
    colores: str = PENDIENTE,
    tipografias: str = PENDIENTE,
    responsive: str = PENDIENTE,
    mockup_url: str = PENDIENTE,
    prototipo_url: str = PENDIENTE,
    evidencia_antes: str,
    evidencia_despues: str,
    tarea_id: str = "",
    actor: str,
    rol: str,
) -> str:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    _prod_existe(datos, producto_id)
    if tipo_cambio not in TIPOS_UX:
        raise ErrorValidacion(f"Tipo de cambio UX inválido: {tipo_cambio}")
    if tarea_id and tarea_id not in datos.get("tareas", {}):
        raise ErrorTrazabilidad(f"La tarea relacionada {tarea_id} no existe.")
    tit = _texto_obligatorio(titulo, "Título del cambio visual")
    ver = _texto_obligatorio(version, "Versión UX/UI")
    resp = _texto_obligatorio(responsable, "Responsable")
    just = _texto_obligatorio(justificacion, "Justificación")
    antes = _texto_obligatorio(evidencia_antes, "Evidencia antes")
    despues = _texto_obligatorio(evidencia_despues, "Evidencia después")

    ux_id = siguiente_id(datos, "UX")
    ahora = ahora_iso()
    datos["cambios_ux"][ux_id] = {
        "id": ux_id,
        "producto_id": producto_id,
        "titulo": tit,
        "version": ver,
        "responsable": resp,
        "justificacion": just,
        "tipo_cambio": tipo_cambio,
        "componentes": valor_o_pendiente(componentes),
        "colores": valor_o_pendiente(colores),
        "tipografias": valor_o_pendiente(tipografias),
        "responsive": valor_o_pendiente(responsive),
        "mockup_url": valor_o_pendiente(mockup_url),
        "prototipo_url": valor_o_pendiente(prototipo_url),
        "evidencia_antes": antes,
        "evidencia_despues": despues,
        "tarea_id": tarea_id,
        "estado": "En revisión",
        "aprobador": PENDIENTE,
        "fecha_aprobacion": PENDIENTE,
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="UX",
        entidad_id=ux_id,
        producto_id=producto_id,
        detalle=f"Cambio Look & Feel {ux_id} ({ver}): {tit}",
    )
    return ux_id


def resolver_cambio_ux(
    datos: dict[str, Any],
    ux_id: str,
    nuevo_estado: str,
    *,
    actor: str,
    rol: str,
) -> None:
    if nuevo_estado not in ESTADOS_UX:
        raise ErrorValidacion(f"Estado UX inválido: {nuevo_estado}")
    rol_req = ROL_ADMIN if nuevo_estado in {"Aprobado", "Rechazado"} else ROL_EQUIPO
    quien = exigir_permiso(rol, rol_req, actor)
    ux = datos.get("cambios_ux", {}).get(ux_id)
    if not ux:
        raise ErrorTrazabilidad(f"El cambio UX {ux_id} no existe.")
    if nuevo_estado == "Aprobado" and (
        es_pendiente(ux.get("evidencia_antes")) or es_pendiente(ux.get("evidencia_despues"))
    ):
        raise ErrorValidacion("Todo cambio visual aprobado requiere evidencia antes y después.")
    prev = ux.get("estado")
    ux["estado"] = nuevo_estado
    ux["actualizado_en"] = ahora_iso()
    if nuevo_estado in {"Aprobado", "Rechazado"}:
        ux["aprobador"] = quien
        ux["fecha_aprobacion"] = hoy_iso()
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="APROBAR_UX" if nuevo_estado == "Aprobado" else "ACTUALIZAR_UX",
        entidad_tipo="UX",
        entidad_id=ux_id,
        producto_id=ux["producto_id"],
        detalle=f"Cambio UX {ux_id} ({ux['version']}): {prev} → {nuevo_estado}",
    )


# ---------- QA Y TESTING ----------
def crear_prueba_qa(
    datos: dict[str, Any],
    producto_id: str,
    *,
    nombre: str,
    tipo: str = "UAT / Usuarios",
    responsable: str,
    estado: str = "Planificada",
    fecha: str = "",
    tarea_id: str = "",
    entregable_id: str = "",
    pr_id: str = "",
    evidencia: str = PENDIENTE,
    observaciones: str = PENDIENTE,
    actor: str,
    rol: str,
) -> str:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    _prod_existe(datos, producto_id)
    if tipo not in TIPOS_QA:
        raise ErrorValidacion(f"Tipo de prueba QA inválido: {tipo}")
    if estado not in ESTADOS_QA:
        raise ErrorValidacion(f"Estado QA inválido: {estado}")
    if tarea_id and tarea_id not in datos.get("tareas", {}):
        raise ErrorTrazabilidad(f"La tarea {tarea_id} no existe.")
    if entregable_id and entregable_id not in datos.get("entregables", {}):
        raise ErrorTrazabilidad(f"El entregable {entregable_id} no existe.")
    if pr_id and pr_id not in datos.get("pull_requests", {}):
        raise ErrorTrazabilidad(f"El PR {pr_id} no existe.")
    nom = _texto_obligatorio(nombre, "Nombre de la prueba QA")
    resp = _texto_obligatorio(responsable, "Responsable de QA")
    qa_id = siguiente_id(datos, "QA")
    ahora = ahora_iso()
    datos["pruebas_qa"][qa_id] = {
        "id": qa_id,
        "producto_id": producto_id,
        "nombre": nom,
        "tipo": tipo,
        "responsable": resp,
        "estado": estado,
        "fecha": fecha.strip() or hoy_iso(),
        "tarea_id": tarea_id,
        "entregable_id": entregable_id,
        "pr_id": pr_id,
        "evidencia": valor_o_pendiente(evidencia),
        "observaciones": valor_o_pendiente(observaciones),
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="QA",
        entidad_id=qa_id,
        producto_id=producto_id,
        detalle=f"Prueba QA registrada: {nom} ({tipo}, {estado})",
    )
    return qa_id


def actualizar_estado_qa(
    datos: dict[str, Any],
    qa_id: str,
    nuevo_estado: str,
    *,
    evidencia: str | None = None,
    observaciones: str | None = None,
    actor: str,
    rol: str,
) -> None:
    quien = exigir_permiso(rol, ROL_EQUIPO, actor)
    if nuevo_estado not in ESTADOS_QA:
        raise ErrorValidacion(f"Estado QA inválido: {nuevo_estado}")
    qa = datos.get("pruebas_qa", {}).get(qa_id)
    if not qa:
        raise ErrorTrazabilidad(f"La prueba {qa_id} no existe.")
    prev = qa.get("estado")
    qa["estado"] = nuevo_estado
    if evidencia is not None and evidencia.strip():
        qa["evidencia"] = evidencia.strip()
    if observaciones is not None and observaciones.strip():
        qa["observaciones"] = observaciones.strip()
    qa["actualizado_en"] = ahora_iso()
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="ACTUALIZAR_QA",
        entidad_tipo="QA",
        entidad_id=qa_id,
        producto_id=qa["producto_id"],
        detalle=f"Prueba {qa['nombre']}: {prev} → {nuevo_estado}",
    )


# ---------- RELEASES Y DESPLIEGUES ----------
def crear_release(
    datos: dict[str, Any],
    producto_id: str,
    *,
    version: str,
    ambiente: str,
    responsable: str,
    fecha: str = "",
    estado: str = "Planificado",
    prs_incluidos: list[str] | None = None,
    entregables_incluidos: list[str] | None = None,
    qa_validaciones: list[str] | None = None,
    notas: str = PENDIENTE,
    actor: str,
    rol: str,
) -> str:
    if ambiente not in AMBIENTES_RELEASE:
        raise ErrorValidacion(f"Ambiente inválido: {ambiente}")
    if estado not in ESTADOS_RELEASE:
        raise ErrorValidacion(f"Estado de release inválido: {estado}")
    rol_req = ROL_ADMIN if (ambiente == "Producción" and estado == "Desplegado") else ROL_EQUIPO
    quien = exigir_permiso(rol, rol_req, actor)
    _prod_existe(datos, producto_id)
    ver = _texto_obligatorio(version, "Versión del release")
    resp = _texto_obligatorio(responsable, "Responsable del despliegue")

    if ambiente == "Producción" and estado == "Desplegado":
        ok, motivos = validar_entrega_producto(datos, producto_id)
        if not ok:
            raise ErrorValidacion(
                "No se puede desplegar a Producción sin validar entregables obligatorios:\n- "
                + "\n- ".join(motivos)
            )

    rel_id = siguiente_id(datos, "REL")
    ahora = ahora_iso()
    datos["releases"][rel_id] = {
        "id": rel_id,
        "producto_id": producto_id,
        "version": ver,
        "ambiente": ambiente,
        "estado": estado,
        "fecha": fecha.strip() or hoy_iso(),
        "responsable": resp,
        "aprobador": quien if (ambiente == "Producción" and estado == "Desplegado") else PENDIENTE,
        "prs_incluidos": list(dict.fromkeys(prs_incluidos or [])),
        "entregables_incluidos": list(dict.fromkeys(entregables_incluidos or [])),
        "qa_validaciones": list(dict.fromkeys(qa_validaciones or [])),
        "notas": valor_o_pendiente(notas),
        "creado_en": ahora,
        "actualizado_en": ahora,
    }
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="CREAR",
        entidad_tipo="REL",
        entidad_id=rel_id,
        producto_id=producto_id,
        detalle=f"Release {ver} en {ambiente} ({estado})",
    )
    return rel_id


def actualizar_estado_release(
    datos: dict[str, Any],
    rel_id: str,
    nuevo_estado: str,
    *,
    notas: str | None = None,
    actor: str,
    rol: str,
) -> None:
    if nuevo_estado not in ESTADOS_RELEASE:
        raise ErrorValidacion(f"Estado de release inválido: {nuevo_estado}")
    rel = datos.get("releases", {}).get(rel_id)
    if not rel:
        raise ErrorTrazabilidad(f"El release {rel_id} no existe.")
    es_prod_final = rel.get("ambiente") == "Producción" and nuevo_estado == "Desplegado"
    quien = exigir_permiso(rol, ROL_ADMIN if es_prod_final else ROL_EQUIPO, actor)
    if es_prod_final:
        ok, motivos = validar_entrega_producto(datos, rel["producto_id"])
        if not ok:
            raise ErrorValidacion(
                "No se puede completar el despliegue a Producción:\n- " + "\n- ".join(motivos)
            )
        rel["aprobador"] = quien
    prev = rel.get("estado")
    rel["estado"] = nuevo_estado
    if notas is not None and notas.strip():
        rel["notas"] = notas.strip()
    rel["actualizado_en"] = ahora_iso()
    registrar_auditoria(
        datos,
        quien=quien,
        rol=rol,
        accion="DESPLEGAR" if nuevo_estado == "Desplegado" else "ACTUALIZAR_RELEASE",
        entidad_tipo="REL",
        entidad_id=rel_id,
        producto_id=rel["producto_id"],
        detalle=f"Release {rel['version']} ({rel['ambiente']}): {prev} → {nuevo_estado}",
    )
