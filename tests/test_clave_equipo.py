"""Claves por rol: las acciones de desarrollo usan TEAM_PASSWORD y las de aprobación ADMIN_PASSWORD.

También cubre las actualizaciones de status de los desarrolladores (superpuestas al status.md),
su regla de precedencia y las fechas relativas en America/El_Salvador.
"""

from __future__ import annotations

import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import pm_actualizaciones  # noqa: E402
import pm_migracion  # noqa: E402
import pm_modelo  # noqa: E402
import pm_permisos  # noqa: E402
import pm_servicio as sv  # noqa: E402
import pm_ui  # noqa: E402
import status_ia  # noqa: E402
from pm_permisos import ROL_ADMIN, ROL_EQUIPO, ROL_LECTURA  # noqa: E402

CON = (RAIZ / "ejemplos" / "ejemplo_con_subtareas.md").read_text(encoding="utf-8")
EQUIPO_PWD, ADMIN_PWD = "clave-equipo", "clave-admin"
DEV = "Ana Torres"


def _cfg(**extra):
    valores = {"PM_LOCAL": "/tmp/x.json", "TEAM_PASSWORD": EQUIPO_PWD, "ADMIN_PASSWORD": ADMIN_PWD, **extra}
    return pm_permisos.desde_secretos(lambda k: valores.get(k, ""))


def _rol_con_clave(cfg, nivel, clave):
    return pm_permisos.verificar_credencial(cfg, nivel, clave) or ROL_LECTURA


# ---------- credenciales ----------
def test_clave_de_equipo_solo_concede_equipo_y_la_de_admin_no_es_respaldo():
    cfg = _cfg()
    assert pm_permisos.verificar_credencial(cfg, ROL_EQUIPO, EQUIPO_PWD) == ROL_EQUIPO
    assert pm_permisos.verificar_credencial(cfg, ROL_ADMIN, EQUIPO_PWD) is None
    assert pm_permisos.verificar_credencial(cfg, ROL_ADMIN, ADMIN_PWD) == ROL_ADMIN
    # la clave de administrador ya no sirve en el nivel Equipo (no hay respaldo)
    assert pm_permisos.verificar_credencial(cfg, ROL_EQUIPO, ADMIN_PWD) is None
    for nivel in (ROL_EQUIPO, ROL_ADMIN):
        assert pm_permisos.verificar_credencial(cfg, nivel, "") is None
        assert pm_permisos.verificar_credencial(cfg, nivel, "otra") is None


def test_sin_team_password_no_se_edita_ni_con_admin_como_respaldo():
    cfg = _cfg(TEAM_PASSWORD="")
    assert not cfg.puede_editar_equipo
    assert cfg.puede_editar_admin
    assert pm_permisos.verificar_credencial(cfg, ROL_EQUIPO, ADMIN_PWD) is None
    assert pm_permisos.verificar_credencial(cfg, ROL_EQUIPO, "") is None
    assert "TEAM_PASSWORD" in pm_permisos.AVISO_FALTA_TEAM_PASSWORD


# ---------- matriz de acciones ----------
@pytest.fixture(scope="module")
def base():
    datos, _ = pm_migracion.migrar_desde_markdown(None, CON, actor="Shaken Contreras")
    e = dict(actor="Ana Torres", rol=ROL_EQUIPO)
    tid = sv.crear_tarea(datos, "PROD-0001", nombre="Tarea base", **e)
    cid = sv.agregar_criterio_aceptacion(datos, tid, "Criterio base", **e)
    sid = sv.crear_subtarea_pm(datos, tid, texto="Subtarea base", **e)
    did = sv.crear_entregable(datos, "PROD-0001", nombre="Entregable base", evidencia_url="https://e/1", **e)
    pr_id, _ = sv.registrar_o_actualizar_pr(
        datos, proveedor="github", id_original="1", url="https://github.com/o/r/pull/1",
        repositorio="o/r", titulo="PR base", rama_origen="a", rama_destino="main", autor="ana", **e,
    )
    dec = sv.crear_decision(
        datos, "PROD-0001", titulo="D", contexto="c", problema="p", alternativas=["a", "b"],
        decision_final="a", justificacion="j", responsable="Ana", impacto="i", **e,
    )
    scp = sv.crear_cambio_alcance(
        datos, "PROD-0001", titulo="S", alcance_original="", cambio_solicitado="x",
        solicitante="Ana", justificacion="j", impacto_cronograma="+1", **e,
    )
    ux = sv.crear_cambio_ux(
        datos, "PROD-0001", titulo="U", version="v1", responsable="Ana", justificacion="j",
        evidencia_antes="a", evidencia_despues="d", **e,
    )
    qa = sv.crear_prueba_qa(datos, "PROD-0001", nombre="QA base", responsable="Ana", **e)
    rel = sv.crear_release(datos, "PROD-0001", version="v0.1", ambiente="Desarrollo", responsable="Ana", **e)
    ids = dict(tid=tid, cid=cid, sid=sid, did=did, pr=pr_id, dec=dec, scp=scp, ux=ux, qa=qa, rel=rel)
    return datos, ids


def _status():
    return status_ia.parse(CON)


def _acciones_dev(ids):
    """Cada acción habitual de un desarrollador: (nombre, función(datos, actor, rol))."""
    return {
        "info_producto": lambda d, **k: sv.actualizar_info_producto(d, "PROD-0001", descripcion="x", **k),
        "crear_tarea": lambda d, **k: sv.crear_tarea(d, "PROD-0001", nombre="Nueva", **k),
        "estado_tarea": lambda d, **k: sv.cambiar_estado_tarea(d, ids["tid"], "En progreso", **k),
        "criterio": lambda d, **k: sv.agregar_criterio_aceptacion(d, ids["tid"], "otro", **k),
        "verificar_criterio": lambda d, **k: sv.verificar_criterio_aceptacion(d, ids["tid"], ids["cid"], True, **k),
        "evidencia": lambda d, **k: sv.agregar_evidencia_tarea(d, ids["tid"], descripcion="d", url_o_archivo="https://x", **k),
        "comentario": lambda d, **k: sv.agregar_comentario_tarea(d, ids["tid"], "hola", **k),
        "crear_subtarea": lambda d, **k: sv.crear_subtarea_pm(d, ids["tid"], texto="nueva", **k),
        "marcar_subtarea": lambda d, **k: sv.marcar_subtarea_pm(d, ids["sid"], True, **k),
        "entregable": lambda d, **k: sv.crear_entregable(d, "PROD-0001", nombre="E2", evidencia_url="https://e/2", **k),
        "entregable_a_revision": lambda d, **k: sv.validar_entregable(d, ids["did"], "En revisión", **k),
        "pr_registrar": lambda d, **k: sv.registrar_o_actualizar_pr(
            d, proveedor="github", id_original="2", url="https://github.com/o/r/pull/2", repositorio="o/r",
            titulo="PR2", rama_origen="b", rama_destino="main", autor="ana", **k),
        "pr_vincular": lambda d, **k: sv.vincular_pr(d, ids["pr"], producto_id="PROD-0001", tarea_id=ids["tid"], **k),
        "decision_borrador": lambda d, **k: sv.crear_decision(
            d, "PROD-0001", titulo="D2", contexto="c", problema="p", alternativas=["a", "b"],
            decision_final="a", justificacion="j", responsable="Ana", impacto="i", **k),
        "solicitud_alcance": lambda d, **k: sv.crear_cambio_alcance(
            d, "PROD-0001", titulo="S2", alcance_original="", cambio_solicitado="x", solicitante="Ana",
            justificacion="j", impacto_cronograma="+1", **k),
        "diseno_original": lambda d, **k: sv.actualizar_diseno_original(d, "PROD-0001", notas="n", **k),
        "cambio_ux": lambda d, **k: sv.crear_cambio_ux(
            d, "PROD-0001", titulo="U2", version="v2", responsable="Ana", justificacion="j",
            evidencia_antes="a", evidencia_despues="d", **k),
        "qa_crear": lambda d, **k: sv.crear_prueba_qa(d, "PROD-0001", nombre="QA2", responsable="Ana", **k),
        "qa_estado": lambda d, **k: sv.actualizar_estado_qa(d, ids["qa"], "En ejecución", **k),
        "release_no_prod": lambda d, **k: sv.crear_release(
            d, "PROD-0001", version="v0.2", ambiente="QA / Staging", responsable="Ana", **k),
        "release_estado": lambda d, **k: sv.actualizar_estado_release(d, ids["rel"], "En despliegue", **k),
        "status_producto": lambda d, **k: pm_actualizaciones.actualizar_status_asignacion(
            d, "PROD-0001", "CARLOS JIMENEZ", status=_status(), porcentaje_avance=77, **k),
    }


def _acciones_admin(ids):
    return {
        "aprobar_entregable": lambda d, **k: sv.validar_entregable(d, ids["did"], "Aprobado", **k),
        "rechazar_entregable": lambda d, **k: sv.validar_entregable(d, ids["did"], "Rechazado", **k),
        "aprobar_decision": lambda d, **k: sv.resolver_decision(d, ids["dec"], "Aprobada", **k),
        "aprobar_alcance": lambda d, **k: sv.resolver_cambio_alcance(d, ids["scp"], "Aprobado", **k),
        "aprobar_ux": lambda d, **k: sv.resolver_cambio_ux(d, ids["ux"], "Aprobado", **k),
        "marcar_entregado": lambda d, **k: sv.marcar_producto_entregado(d, "PROD-0001", **k),
        "release_produccion": lambda d, **k: sv.crear_release(
            d, "PROD-0001", version="v1", ambiente="Producción", estado="Desplegado", responsable="Ana", **k),
        "workflow": lambda d, **k: sv.actualizar_config_workflow(
            d, estados_tarea=["Pendiente", "Completada"], transiciones_tarea={"Pendiente": ["Completada"]}, **k),
        "crear_producto": lambda d, **k: sv.crear_producto(d, nombre="Nuevo", responsable_principal="Ana", **k),
        "status_a_produccion": lambda d, **k: pm_actualizaciones.actualizar_status_asignacion(
            d, "PROD-0001", "CARLOS JIMENEZ", status=_status(), estado="Producción", **k),
    }


def test_acciones_de_desarrollo_aceptan_team_password_y_quedan_en_auditoria(base):
    datos0, ids = base
    cfg = _cfg()
    rol = _rol_con_clave(cfg, ROL_EQUIPO, EQUIPO_PWD)
    assert rol == ROL_EQUIPO
    acciones = _acciones_dev(ids)
    assert len(acciones) >= 20
    for nombre, accion in acciones.items():
        datos = copy.deepcopy(datos0)
        antes = len(datos["auditoria"])
        accion(datos, actor="Ana Torres", rol=rol)
        nuevos = datos["auditoria"][antes:]
        assert nuevos, f"{nombre}: no dejó evento de auditoría"
        assert all(e["quien"] == "Ana Torres" and e["rol"] == ROL_EQUIPO for e in nuevos), nombre


def test_acciones_de_desarrollo_rechazan_sin_clave_o_sin_nombre(base):
    datos0, ids = base
    cfg = _cfg()
    for clave in ("", "equivocada", ADMIN_PWD):  # la clave de admin tampoco abre el nivel Equipo
        assert _rol_con_clave(cfg, ROL_EQUIPO, clave) == ROL_LECTURA
    for nombre, accion in _acciones_dev(ids).items():
        datos = copy.deepcopy(datos0)
        with pytest.raises(pm_modelo.ErrorPermiso, match="Clave de equipo"):
            accion(datos, actor="Ana Torres", rol=ROL_LECTURA)
        assert len(datos["auditoria"]) == len(datos0["auditoria"]), nombre
        with pytest.raises(pm_modelo.ErrorValidacion, match="auditoría"):
            accion(copy.deepcopy(datos0), actor="  ", rol=ROL_EQUIPO)


def test_acciones_de_admin_siguen_requiriendo_admin_password(base):
    datos0, ids = base
    cfg = _cfg()
    rol_equipo = _rol_con_clave(cfg, ROL_EQUIPO, EQUIPO_PWD)
    # TEAM_PASSWORD no abre el nivel Admin
    assert _rol_con_clave(cfg, ROL_ADMIN, EQUIPO_PWD) == ROL_LECTURA
    rol_admin = _rol_con_clave(cfg, ROL_ADMIN, ADMIN_PWD)
    assert rol_admin == ROL_ADMIN
    acciones = _acciones_admin(ids)
    for nombre, accion in acciones.items():
        with pytest.raises(pm_modelo.ErrorPermiso, match="Clave de administrador"):
            accion(copy.deepcopy(datos0), actor="Ana Torres", rol=rol_equipo)
        with pytest.raises(pm_modelo.ErrorPermiso):
            accion(copy.deepcopy(datos0), actor="Ana Torres", rol=ROL_LECTURA)
    # con ADMIN_PASSWORD las aprobaciones funcionan (las que no dependen de otras compuertas)
    for nombre in ("aprobar_entregable", "aprobar_decision", "aprobar_alcance", "aprobar_ux", "workflow", "crear_producto"):
        datos = copy.deepcopy(datos0)
        acciones[nombre](datos, actor="Shaken Contreras", rol=rol_admin)
        assert datos["auditoria"][-1]["quien"] == "Shaken Contreras"
        assert datos["auditoria"][-1]["rol"] == ROL_ADMIN


# ---------- actualizaciones de status del desarrollador ----------
def _datos_y_status(md=CON):
    status = status_ia.parse(md)
    datos, _ = pm_migracion.migrar_desde_markdown(None, md, actor="Admin")
    return datos, status


def _prod(datos, nombre):
    return next(i for i, p in datos["productos"].items() if p["nombre"] == nombre)


def _fila(status, dev, producto):
    t = status.detalle[dev].tabla
    return t[t["Producto"] == producto].iloc[0]


def test_dev_actualiza_avance_estado_fechas_y_comentario_con_team_password():
    datos, status = _datos_y_status()
    dev = next(iter(status.detalle))
    producto = status.detalle[dev].tabla.iloc[0]["Producto"]
    pid = _prod(datos, producto)
    cambios = pm_actualizaciones.actualizar_status_asignacion(
        datos, pid, dev, status=status, estado="QA", porcentaje_avance=85,
        fecha_inicio="2026-09-01", fecha_fin="2027-01-31", ventana_pruebas="2027-01-10 → 2027-01-20",
        ultimo_comentario="Listo para QA", actor="Ana Torres", rol=ROL_EQUIPO,
    )
    assert set(cambios) >= {"Estado", "Avance", "Fin", "Último comentario"}
    efectivo = pm_actualizaciones.status_efectivo(status, datos)
    fila = _fila(efectivo, dev, producto)
    assert (fila["Estado"], fila["Avance"], fila["Fin"]) == ("QA", "85%", "2027-01-31")
    assert fila["Pruebas"] == "2027-01-10 → 2027-01-20"
    assert fila["Último comentario"] == f"{pm_modelo.hoy_iso()}: Listo para QA"
    # el status.md original no se toca y el producto PM refleja el cambio
    assert _fila(status, dev, producto)["Estado"] != "QA" or _fila(status, dev, producto)["Avance"] != "85%"
    assert datos["productos"][pid]["porcentaje_avance"] == 85
    assert datos["productos"][pid]["estado"] == "QA"
    evento = datos["auditoria"][-1]
    assert evento["accion"] == "ACTUALIZAR_STATUS" and evento["quien"] == "Ana Torres"
    assert evento["rol"] == ROL_EQUIPO and "85%" in evento["detalle"]
    # sin cambios no hay evento nuevo
    n = len(datos["auditoria"])
    assert pm_actualizaciones.actualizar_status_asignacion(
        datos, pid, dev, status=status, porcentaje_avance=85, actor="Ana Torres", rol=ROL_EQUIPO
    ) == []
    assert len(datos["auditoria"]) == n
    # persiste como JSON (almacén durable)
    assert json.loads(json.dumps(datos))["actualizaciones_dev"]
    assert pm_modelo.normalizar_datos(json.loads(json.dumps(datos)))["actualizaciones_dev"]


def test_validaciones_de_la_actualizacion():
    datos, status = _datos_y_status()
    dev = next(iter(status.detalle))
    pid = _prod(datos, status.detalle[dev].tabla.iloc[0]["Producto"])
    kw = dict(status=status, actor="Ana", rol=ROL_EQUIPO)
    with pytest.raises(pm_modelo.ErrorValidacion, match="entre 0 y 100"):
        pm_actualizaciones.actualizar_status_asignacion(datos, pid, dev, porcentaje_avance=101, **kw)
    with pytest.raises(pm_modelo.ErrorValidacion, match="AAAA-MM-DD"):
        pm_actualizaciones.actualizar_status_asignacion(datos, pid, dev, fecha_fin="31/01/2027", **kw)
    with pytest.raises(pm_modelo.ErrorValidacion, match="anterior"):
        pm_actualizaciones.actualizar_status_asignacion(
            datos, pid, dev, fecha_inicio="2027-02-01", fecha_fin="2027-01-01", **kw)
    with pytest.raises(pm_modelo.ErrorValidacion, match="no válido"):
        pm_actualizaciones.actualizar_status_asignacion(datos, pid, dev, estado="Inventado", **kw)
    with pytest.raises(pm_modelo.ErrorTrazabilidad, match="no tiene asignado"):
        pm_actualizaciones.actualizar_status_asignacion(datos, pid, "NADIE", porcentaje_avance=1, **kw)
    assert not datos["actualizaciones_dev"]


def test_pasar_a_produccion_exige_admin_y_entregables():
    datos, status = _datos_y_status()
    dev = next(iter(status.detalle))
    pid = _prod(datos, status.detalle[dev].tabla.iloc[0]["Producto"])
    with pytest.raises(pm_modelo.ErrorPermiso, match="Clave de administrador"):
        pm_actualizaciones.actualizar_status_asignacion(
            datos, pid, dev, status=status, estado="Producción", actor="Ana", rol=ROL_EQUIPO)
    with pytest.raises(pm_modelo.ErrorValidacion, match="entregables obligatorios"):
        pm_actualizaciones.actualizar_status_asignacion(
            datos, pid, dev, status=status, estado="Producción", actor="Shaken", rol=ROL_ADMIN)


def _con_cambio(md: str, producto: str, columna_valor: tuple[str, str], generado: str) -> str:
    """Copia de `md` con otra fecha de generación y un valor distinto en la fila de `producto`."""
    s = status_ia.parse(md)
    dev = next(d for d, v in s.detalle.items() if producto in set(v.tabla["Producto"]))
    fila = _fila(s, dev, producto)
    lineas = []
    for linea in md.splitlines():
        if linea.startswith("Generado:"):
            linea = f"Generado: {generado}"
        elif linea.startswith("|") and f"| {producto} |" in linea:
            celdas = [c.strip() for c in linea.strip("|").split("|")]
            cabecera = list(s.detalle[dev].tabla.columns)
            if len(celdas) == len(cabecera):
                celdas[cabecera.index(columna_valor[0])] = columna_valor[1]
                linea = "| " + " | ".join(celdas) + " |"
        lineas.append(linea)
    assert fila is not None
    return "\n".join(lineas) + "\n"


def test_un_status_md_nuevo_no_pisa_la_actualizacion_si_ese_campo_no_cambio_y_gana_si_cambio():
    datos, status = _datos_y_status()
    dev = next(iter(status.detalle))
    producto = status.detalle[dev].tabla.iloc[0]["Producto"]
    pid = _prod(datos, producto)
    avance_md = _fila(status, dev, producto)["Avance"]
    estado_md = _fila(status, dev, producto)["Estado"]
    nuevo_estado = "Testing" if estado_md != "Testing" else "QA"
    pm_actualizaciones.actualizar_status_asignacion(
        datos, pid, dev, status=status, porcentaje_avance=90, estado=nuevo_estado,
        actor="Ana Torres", rol=ROL_EQUIPO)

    # 1) el admin publica un status.md más nuevo donde esos campos NO cambiaron: gana el dev
    md2 = _con_cambio(CON, producto, ("Fin", "2027-06-30"), "2026-12-09 10:00")
    s2 = status_ia.parse(md2)
    resumen = pm_actualizaciones.migrar_con_actualizaciones(datos, s2, actor="Admin (carga status.md)")
    assert resumen["actualizaciones_superadas"] == []
    assert datos["productos"][pid]["porcentaje_avance"] == 90
    assert datos["productos"][pid]["estado"] == nuevo_estado
    assert datos["productos"][pid]["fecha_fin"] == "2027-06-30"  # lo nuevo del status.md sí entra
    fila = _fila(pm_actualizaciones.status_efectivo(s2, datos), dev, producto)
    assert fila["Avance"] == "90%" and fila["Estado"] == nuevo_estado

    # 2) otro status.md donde el avance SÍ cambió: gana el status.md para ese campo
    md3 = _con_cambio(md2, producto, ("Avance", "55%"), "2026-12-10 10:00")
    s3 = status_ia.parse(md3)
    assert avance_md != "55%"
    resumen = pm_actualizaciones.migrar_con_actualizaciones(datos, s3, actor="Admin (carga status.md)")
    assert len(resumen["actualizaciones_superadas"]) == 1
    assert datos["productos"][pid]["porcentaje_avance"] == 55
    assert datos["productos"][pid]["estado"] == nuevo_estado  # el estado no cambió en el md: sigue el dev
    assert any(e["accion"] == "STATUS_MD_PREVALECE" for e in datos["auditoria"])
    # y si el md vuelve al valor viejo, la actualización superada no resucita
    s4 = status_ia.parse(_con_cambio(md3, producto, ("Avance", avance_md), "2026-12-11 10:00"))
    pm_actualizaciones.migrar_con_actualizaciones(datos, s4, actor="Admin (carga status.md)")
    assert datos["productos"][pid]["porcentaje_avance"] == pct_md(avance_md)


def pct_md(valor: str) -> int:
    return status_ia.pct(valor)


def test_devolver_un_campo_al_valor_del_status_md_elimina_la_actualizacion():
    datos, status = _datos_y_status()
    dev = next(iter(status.detalle))
    producto = status.detalle[dev].tabla.iloc[0]["Producto"]
    pid = _prod(datos, producto)
    original = status_ia.pct(_fila(status, dev, producto)["Avance"])
    pm_actualizaciones.actualizar_status_asignacion(
        datos, pid, dev, status=status, porcentaje_avance=(original + 5) % 100, actor="Ana", rol=ROL_EQUIPO)
    assert datos["actualizaciones_dev"]
    pm_actualizaciones.actualizar_status_asignacion(
        datos, pid, dev, status=status, porcentaje_avance=original, actor="Ana", rol=ROL_EQUIPO)
    assert datos["actualizaciones_dev"] == {}


# ---------- fechas relativas en America/El_Salvador ----------
def test_actualizado_ayer_usa_la_hora_de_el_salvador_y_no_utc(monkeypatch):
    from paginas import tema

    # 7 dic 18:50 en El Salvador (UTC-6) = 8 dic 00:50 UTC
    ahora_utc = datetime(2026, 12, 8, 0, 50, tzinfo=timezone.utc)
    assert ahora_utc.date().isoformat() == "2026-12-08"
    generado = "2026-12-07 16:22"
    assert tema.dias_desde(generado, hoy=ahora_utc) == 0
    assert "Actualizado hoy" in tema.frescura(generado, hoy=ahora_utc)
    assert "ayer" not in tema.frescura(generado, hoy=ahora_utc)

    # sin pasar `hoy`, el reloj local también es El Salvador
    monkeypatch.setattr(pm_modelo, "ahora_local", lambda: ahora_utc.astimezone(pm_modelo.zona_horaria()))
    assert tema.dias_desde(generado) == 0
    assert pm_modelo.hoy_local().isoformat() == "2026-12-07"
    assert pm_modelo.hoy_iso() == "2026-12-07"

    # al día siguiente en El Salvador (8 dic 09:00 local = 15:00 UTC) sí es "ayer"
    manana = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
    assert "Actualizado ayer" in tema.frescura(generado, hoy=manana)


def test_zona_horaria_el_salvador_es_utc_menos_6():
    zona = pm_modelo.zona_horaria()
    desfase = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc).astimezone(zona).utcoffset()
    assert desfase.total_seconds() == -6 * 3600
    pm_modelo_hoy = pm_modelo.dias_retraso_producto(
        {"estado": "En desarrollo", "fecha_fin": "2026-12-06"}, [], hoy=pm_modelo.hoy_local().replace(year=2026, month=12, day=7)
    )
    assert pm_modelo_hoy == 1


def test_release_a_produccion_desplegado_requiere_admin_pero_no_los_demas_ambientes(base):
    datos0, ids = base
    datos = copy.deepcopy(datos0)
    rel_prod = sv.crear_release(
        datos, "PROD-0001", version="v9", ambiente="Producción", responsable="Ana",
        actor="Ana Torres", rol=ROL_EQUIPO,  # planificarlo es trabajo del equipo
    )
    with pytest.raises(pm_modelo.ErrorPermiso, match="Clave de administrador"):
        sv.actualizar_estado_release(datos, rel_prod, "Desplegado", actor="Ana Torres", rol=ROL_EQUIPO)
    sv.actualizar_estado_release(datos, ids["rel"], "Desplegado", actor="Ana Torres", rol=ROL_EQUIPO)
