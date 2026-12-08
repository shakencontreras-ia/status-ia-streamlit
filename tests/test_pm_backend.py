"""Pruebas unitarias e integración del backend PM/EM: modelo, migración, trazabilidad, permisos y Git."""

from __future__ import annotations

import base64
import json
import sys
from datetime import date
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import almacen_json  # noqa: E402
import integraciones_git  # noqa: E402
import pm_migracion  # noqa: E402
import pm_modelo  # noqa: E402
import pm_permisos  # noqa: E402
import pm_servicio  # noqa: E402
import status_ia  # noqa: E402

CON = (RAIZ / "ejemplos" / "ejemplo_con_subtareas.md").read_text(encoding="utf-8")
SIN = (RAIZ / "ejemplos" / "ejemplo_sin_subtareas.md").read_text(encoding="utf-8")


def _datos_migrados():
    datos, resumen = pm_migracion.migrar_desde_markdown(None, CON, actor="Shaken Contreras")
    return datos, resumen


def test_migracion_conserva_productos_sin_inventar_historicos():
    datos, res = _datos_migrados()
    # ejemplo_con_subtareas.md tiene 7 productos reales
    assert res["total_status"] == 7
    assert len(datos["productos"]) == 7
    assert list(datos["productos"].keys())[0] == "PROD-0001"
    assert list(datos["productos"].keys())[-1] == "PROD-0007"
    # No inventa tareas, entregables, PRs, decisiones, alcance ni UX históricos
    assert datos["tareas"] == {}
    assert datos["subtareas"] == {}
    assert datos["entregables"] == {}
    assert datos["pull_requests"] == {}
    assert datos["decisiones"] == {}
    assert datos["cambios_alcance"] == {}
    assert datos["cambios_ux"] == {}
    # Conserva estados, porcentajes y marca campos vacíos como Pendiente de completar
    asistente = next(p for p in datos["productos"].values() if p["nombre"] == "Asistente Legal")
    assert asistente["estado"] == "Bloqueado"
    assert asistente["porcentaje_avance"] == 35
    assert asistente["descripcion"] == pm_modelo.PENDIENTE
    assert asistente["alcance_original"] == pm_modelo.PENDIENTE
    chatbot = next(p for p in datos["productos"].values() if p["nombre"] == "Chatbot RRHH")
    assert chatbot["fecha_inicio"] == pm_modelo.PENDIENTE
    assert chatbot["porcentaje_avance"] == 0


def test_migracion_idempotente_y_deduplica_producto_compartido():
    md_compartido = SIN.replace(
        "| Clasificador de Tickets | Testing | 80% | 2026-08-15 | 2026-12-02 | 2026-11-20 → 2026-12-02 | 2026-11-28: Ajustes finales de precisión |",
        "| Asistente Legal | Testing | 80% | 2026-08-15 | 2026-12-02 | 2026-11-20 → 2026-12-02 | 2026-12-05: Apoyo ML |",
    )
    datos, res1 = pm_migracion.migrar_desde_markdown(None, md_compartido)
    assert res1["total_status"] == 6
    asistente = next(p for p in datos["productos"].values() if p["nombre"] == "Asistente Legal")
    assert asistente["equipo"] == ["CARLOS JIMENEZ", "ANA TORRES"]
    assert len(asistente["asignaciones_status"]) == 2

    aud_antes = len(datos["auditoria"])
    res2 = pm_migracion.migrar_desde_status(datos, status_ia.parse(md_compartido))
    assert res2["creados"] == []
    assert res2["actualizados"] == []
    assert len(res2["sin_cambios"]) == 6
    assert len(datos["auditoria"]) == aud_antes


def test_ids_unicos_y_monotonos():
    datos = pm_modelo.datos_vacios()
    assert pm_modelo.siguiente_id(datos, "PROD") == "PROD-0001"
    assert pm_modelo.siguiente_id(datos, "PROD") == "PROD-0002"
    assert pm_modelo.siguiente_id(datos, "TASK") == "TASK-0001"
    assert pm_modelo.siguiente_id(datos, "DEL") == "DEL-0001"
    assert pm_modelo.siguiente_id(datos, "PR") == "PR-0001"
    assert pm_modelo.siguiente_id(datos, "DEC") == "DEC-0001"
    assert pm_modelo.siguiente_id(datos, "SCP") == "SCP-0001"
    assert pm_modelo.siguiente_id(datos, "UX") == "UX-0001"
    assert pm_modelo.siguiente_id(datos, "QA") == "QA-0001"
    assert pm_modelo.siguiente_id(datos, "REL") == "REL-0001"


def test_tareas_transiciones_dependencias_y_avance_automatico():
    datos, _ = _datos_migrados()
    t1 = pm_servicio.crear_tarea(
        datos,
        "PROD-0001",
        nombre="Diseñar esquema",
        responsable="Carlos Jimenez",
        prioridad="Alta",
        criterios_aceptacion=["Diagrama revisado"],
        actor="Carlos Jimenez",
        rol=pm_permisos.ROL_EQUIPO,
    )
    t2 = pm_servicio.crear_tarea(
        datos,
        "PROD-0001",
        nombre="Implementar API",
        responsable="Carlos Jimenez",
        dependencias=[t1],
        actor="Carlos Jimenez",
        rol=pm_permisos.ROL_EQUIPO,
    )
    assert t1 == "TASK-0001" and t2 == "TASK-0002"

    # Dependencia circular rechazada
    with pytest.raises(pm_modelo.ErrorValidacion, match="circular"):
        pm_servicio.actualizar_dependencias_tarea(
            datos, t1, [t2], actor="Carlos", rol=pm_permisos.ROL_EQUIPO
        )

    # Transición inválida rechazada (Pendiente -> Completada directo)
    with pytest.raises(pm_modelo.ErrorValidacion, match="Transición no permitida"):
        pm_servicio.cambiar_estado_tarea(
            datos, t1, "Completada", actor="Carlos", rol=pm_permisos.ROL_EQUIPO
        )

    pm_servicio.cambiar_estado_tarea(datos, t1, "En progreso", actor="Carlos", rol=pm_permisos.ROL_EQUIPO)

    # Subtarea ligada a TASK-0001 recalcula avance automáticamente junto con el criterio
    sub_id = pm_servicio.crear_subtarea_pm(
        datos, t1, texto="Validar llaves foráneas", actor="Carlos", rol=pm_permisos.ROL_EQUIPO
    )
    assert datos["tareas"][t1]["porcentaje_avance"] == 0  # 0/2 verificados
    pm_servicio.marcar_subtarea_pm(datos, sub_id, True, actor="Carlos", rol=pm_permisos.ROL_EQUIPO)
    assert datos["tareas"][t1]["porcentaje_avance"] == 50  # 1/2 (subtarea hecha, criterio pendiente)

    # No permite Completada mientras falten criterios por verificar
    with pytest.raises(pm_modelo.ErrorValidacion, match="criterios de aceptación"):
        pm_servicio.cambiar_estado_tarea(
            datos, t1, "Completada", actor="Carlos", rol=pm_permisos.ROL_EQUIPO
        )

    pm_servicio.verificar_criterio_aceptacion(
        datos, t1, "CA-1", True, evidencia="https://docs.ejemplo/er", actor="Carlos", rol=pm_permisos.ROL_EQUIPO
    )
    assert datos["tareas"][t1]["porcentaje_avance"] == 100
    pm_servicio.cambiar_estado_tarea(datos, t1, "Completada", actor="Carlos", rol=pm_permisos.ROL_EQUIPO)
    assert datos["tareas"][t1]["estado"] == "Completada"


def test_entregables_bloquean_entrega_hasta_validacion_admin():
    datos, _ = _datos_migrados()
    # Sin entregables obligatorios no se puede marcar entregado
    with pytest.raises(pm_modelo.ErrorValidacion, match="entregables obligatorios"):
        pm_servicio.marcar_producto_entregado(
            datos, "PROD-0001", actor="Shaken Contreras", rol=pm_permisos.ROL_ADMIN
        )

    del_id = pm_servicio.crear_entregable(
        datos,
        "PROD-0001",
        nombre="Manual y paquete final",
        evidencia_url="https://repo/releases/v1.0",
        obligatorio=True,
        actor="Ana Torres",
        rol=pm_permisos.ROL_EQUIPO,
    )
    assert del_id == "DEL-0001"

    # Equipo NO puede aprobar entregables
    with pytest.raises(pm_modelo.ErrorPermiso):
        pm_servicio.validar_entregable(
            datos, del_id, "Aprobado", actor="Ana Torres", rol=pm_permisos.ROL_EQUIPO
        )

    # Todavía pendiente -> bloquea entrega y release a Producción
    with pytest.raises(pm_modelo.ErrorValidacion, match="DEL-0001"):
        pm_servicio.marcar_producto_entregado(
            datos, "PROD-0001", actor="Shaken Contreras", rol=pm_permisos.ROL_ADMIN
        )
    with pytest.raises(pm_modelo.ErrorValidacion, match="DEL-0001"):
        pm_servicio.crear_release(
            datos,
            "PROD-0001",
            version="v1.0.0",
            ambiente="Producción",
            estado="Desplegado",
            responsable="Shaken",
            actor="Shaken Contreras",
            rol=pm_permisos.ROL_ADMIN,
        )

    pm_servicio.validar_entregable(
        datos, del_id, "Aprobado", actor="Shaken Contreras", rol=pm_permisos.ROL_ADMIN
    )
    pm_servicio.marcar_producto_entregado(
        datos, "PROD-0001", actor="Shaken Contreras", rol=pm_permisos.ROL_ADMIN
    )
    assert datos["productos"]["PROD-0001"]["estado"] == "Producción"


def test_control_cambios_alcance_y_decisiones_inalterables():
    datos, _ = _datos_migrados()
    pm_servicio.actualizar_info_producto(
        datos,
        "PROD-0002",
        alcance_original="Extracción básica de PDF",
        actor="Carlos Jimenez",
        rol=pm_permisos.ROL_EQUIPO,
    )
    scp_id = pm_servicio.crear_cambio_alcance(
        datos,
        "PROD-0002",
        titulo="Agregar soporte OCR escaneado",
        alcance_original="",
        cambio_solicitado="Integrar OCR en documentos escaneados",
        solicitante="Dirección Legal",
        justificacion="30% de contratos llegan escaneados",
        impacto_cronograma="+2 semanas",
        impacto_tecnico="Pipeline OCR adicional",
        actor="Carlos Jimenez",
        rol=pm_permisos.ROL_EQUIPO,
    )
    # Mientras no esté aprobado, el alcance actual NO cambia
    assert datos["productos"]["PROD-0002"]["alcance_actual"] == "Extracción básica de PDF"
    assert datos["productos"]["PROD-0002"]["alcance_actual_version"] == 1

    with pytest.raises(pm_modelo.ErrorPermiso):
        pm_servicio.resolver_cambio_alcance(
            datos, scp_id, "Aprobado", actor="Carlos", rol=pm_permisos.ROL_EQUIPO
        )

    pm_servicio.resolver_cambio_alcance(
        datos,
        scp_id,
        "Aprobado",
        alcance_resultante="Extracción PDF + OCR escaneado",
        actor="Shaken Contreras",
        rol=pm_permisos.ROL_ADMIN,
    )
    assert datos["productos"]["PROD-0002"]["alcance_actual"] == "Extracción PDF + OCR escaneado"
    assert datos["productos"]["PROD-0002"]["alcance_actual_version"] == 2
    assert len(datos["productos"]["PROD-0002"]["versiones_alcance"]) == 2

    dec_id = pm_servicio.crear_decision(
        datos,
        "PROD-0002",
        titulo="Motor OCR seleccionado",
        contexto="Contratos escaneados",
        problema="Elegir motor OCR",
        alternativas=["Tesseract", "PaddleOCR"],
        decision_final="PaddleOCR",
        justificacion="Mayor precisión en español",
        responsable="Carlos Jimenez",
        impacto="Requiere GPU ligera en worker",
        actor="Carlos Jimenez",
        rol=pm_permisos.ROL_EQUIPO,
    )
    assert len(datos["decisiones"][dec_id]["historial_inalterable"]) == 1
    pm_servicio.resolver_decision(
        datos, dec_id, "Aprobada", nota_resolucion="Validado en PoC", actor="Shaken", rol=pm_permisos.ROL_ADMIN
    )
    assert len(datos["decisiones"][dec_id]["historial_inalterable"]) == 2
    assert datos["decisiones"][dec_id]["aprobador"] == "Shaken"


def test_ux_qa_y_pull_requests_con_dedupe_github_gitlab():
    datos, _ = _datos_migrados()
    tid = pm_servicio.crear_tarea(
        datos,
        "PROD-0002",
        nombre="Construir endpoint OCR",
        tipo="Desarrollo",
        responsable="Carlos Jimenez",
        actor="Carlos Jimenez",
        rol=pm_permisos.ROL_EQUIPO,
    )
    # Tarea de desarrollo sin PR detectada
    assert [t["id"] for t in pm_modelo.tareas_desarrollo_sin_pr(datos)] == [tid]

    raw_gh = {
        "id": 987654,
        "number": 42,
        "title": "feat: endpoint OCR",
        "html_url": "https://github.com/org/repo/pull/42",
        "state": "open",
        "created_at": "2026-12-01T10:00:00Z",
        "user": {"login": "carlos"},
        "head": {"ref": "feat/ocr"},
        "base": {"ref": "main"},
    }
    pr_gh = integraciones_git.parse_github_pr(
        "org/repo",
        raw_gh,
        reviews=[{"user": {"login": "gerardo"}, "state": "APPROVED", "submitted_at": "2026-12-03T12:00:00Z"}],
        files=[{"filename": "api/ocr.py"}],
    )
    assert pr_gh.estado == "Aprobado"
    assert pr_gh.componentes_afectados == ["api"]

    raw_gl = {
        "id": 551122,
        "iid": 7,
        "title": "fix: responsive tabla",
        "web_url": "https://gitlab.com/org/ui/-/merge_requests/7",
        "state": "opened",
        "has_conflicts": True,
        "created_at": "2026-12-04T08:00:00Z",
        "author": {"username": "ana"},
        "source_branch": "fix/ui",
        "target_branch": "main",
    }
    pr_gl = integraciones_git.parse_gitlab_mr("org/ui", raw_gl)
    assert pr_gl.estado == "Bloqueado"

    res1 = integraciones_git.sincronizar_prs_en_datos(
        datos, [pr_gh, pr_gl], producto_id="PROD-0002", actor="Carlos", rol=pm_permisos.ROL_EQUIPO
    )
    assert len(res1["creados"]) == 2
    assert len(pm_modelo.prs_sin_tarea(datos)) == 2

    # Re-sincronizar los mismos PRs con estado fusionado no duplica registros
    raw_gh_merged = {**raw_gh, "state": "closed", "merged_at": "2026-12-06T16:00:00Z"}
    pr_gh_merged = integraciones_git.parse_github_pr("org/repo", raw_gh_merged)
    res2 = integraciones_git.sincronizar_prs_en_datos(
        datos, [pr_gh_merged], producto_id="PROD-0002", tarea_id=tid, actor="Carlos", rol=pm_permisos.ROL_EQUIPO
    )
    assert res2["creados"] == []
    assert res2["actualizados"] == ["PR-0001"]
    assert len(datos["pull_requests"]) == 2
    assert datos["pull_requests"]["PR-0001"]["estado"] == "Fusionado"
    assert pm_modelo.tareas_desarrollo_sin_pr(datos) == []

    # Cambio UX con evidencia antes/después y aprobación Admin
    ux_id = pm_servicio.crear_cambio_ux(
        datos,
        "PROD-0002",
        titulo="Rediseño visor de cláusulas",
        version="v1.1",
        responsable="Ana Torres",
        justificacion="Mejorar legibilidad",
        evidencia_antes="https://figma/antes",
        evidencia_despues="https://figma/despues",
        tarea_id=tid,
        actor="Ana Torres",
        rol=pm_permisos.ROL_EQUIPO,
    )
    pm_servicio.resolver_cambio_ux(datos, ux_id, "Aprobado", actor="Shaken", rol=pm_permisos.ROL_ADMIN)
    assert datos["cambios_ux"][ux_id]["estado"] == "Aprobado"

    qa_id = pm_servicio.crear_prueba_qa(
        datos,
        "PROD-0002",
        nombre="Prueba UAT OCR",
        responsable="Javier Millan",
        estado="Aprobada",
        tarea_id=tid,
        pr_id="PR-0001",
        evidencia="https://qa/reporte-1",
        actor="Javier Millan",
        rol=pm_permisos.ROL_EQUIPO,
    )
    assert qa_id == "QA-0001"


def test_resumen_ejecutivo_y_auditoria():
    datos, _ = _datos_migrados()
    pm_servicio.crear_tarea(
        datos,
        "PROD-0004",
        nombre="Validar métricas",
        prioridad="Crítica",
        fecha_limite="2026-12-01",
        actor="Ana",
        rol=pm_permisos.ROL_EQUIPO,
    )
    res = pm_modelo.resumen_ejecutivo(datos, hoy=date(2026, 12, 8))
    assert res["total_productos"] == 7
    assert res["productos_activos"] == 6  # Buscador Semántico está en Producción
    assert len(res["productos_bloqueados"]) == 1
    assert len(res["productos_retrasados"]) >= 1
    # Auditoría registra quién/cuándo/qué
    ultimo = datos["auditoria"][-1]
    assert ultimo["id"].startswith("AUD-")
    assert ultimo["quien"] == "Ana"
    assert ultimo["fecha"].endswith("Z")
    assert ultimo["entidad_id"] == "TASK-0001"


def test_permisos_secretos_y_almacen_sin_secretos(tmp_path):
    cfg_vacio = pm_permisos.desde_secretos(lambda _k: "")
    assert not cfg_vacio.almacen_listo
    assert not cfg_vacio.puede_editar_equipo
    assert not cfg_vacio.puede_editar_admin
    assert pm_permisos.almacen_pm(cfg_vacio) is None

    ruta = tmp_path / "pm.json"
    cfg_local = pm_permisos.desde_secretos(
        lambda k: {
            "PM_LOCAL": str(ruta),
            "TEAM_PASSWORD": "eq",
            "ADMIN_PASSWORD": "adm",
        }.get(k, "")
    )
    assert cfg_local.puede_editar_equipo and cfg_local.puede_editar_admin
    assert pm_permisos.verificar_credencial(cfg_local, pm_permisos.ROL_EQUIPO, "eq") == pm_permisos.ROL_EQUIPO
    assert pm_permisos.verificar_credencial(cfg_local, pm_permisos.ROL_ADMIN, "eq") is None
    assert pm_permisos.verificar_credencial(cfg_local, pm_permisos.ROL_ADMIN, "adm") == pm_permisos.ROL_ADMIN

    alm = pm_permisos.almacen_pm(cfg_local)
    assert alm is not None
    alm.modificar(lambda d: pm_migracion.migrar_desde_markdown(d, CON))
    leido = alm.leer()
    assert len(leido["productos"]) == 7

    # AlmacenGitHub funciona con la misma infraestructura sobre subtareas-data
    class _FalsoGH(almacen_json.AlmacenGitHub):
        def __init__(self):
            super().__init__("tok", "o/r", "subtareas-data", "data/portafolio_pm.json", normalizador=pm_modelo.normalizar_datos)
            self.rama_ok = False
            self.raw = None
            self.sha = 0

        def _http(self, metodo, ruta_api, cuerpo=None):
            if ruta_api == "/repos/o/r":
                return 200, {"default_branch": "main"}
            if ruta_api.endswith("/git/ref/heads/subtareas-data"):
                return (200, {}) if self.rama_ok else (404, {})
            if ruta_api.endswith("/git/ref/heads/main"):
                return 200, {"object": {"sha": "abc"}}
            if ruta_api.endswith("/git/refs") and metodo == "POST":
                self.rama_ok = True
                return 201, {}
            if "/contents/" in ruta_api and metodo == "GET":
                if self.raw is None:
                    return 404, {}
                return 200, {"content": base64.b64encode(self.raw).decode(), "sha": str(self.sha)}
            if "/contents/" in ruta_api and metodo == "PUT":
                self.raw = base64.b64decode(cuerpo["content"])
                self.sha += 1
                return 200, {}
            raise AssertionError((metodo, ruta_api))

    gh = _FalsoGH()
    gh.modificar(lambda d: pm_migracion.migrar_desde_markdown(d, SIN))
    assert gh.rama_ok
    assert len(json.loads(gh.raw)["productos"]) == 7


def test_filtros_ejecutivos_rechazo_alcance_y_adaptadores_http(monkeypatch):
    import io
    import urllib.request

    datos, _ = _datos_migrados()
    pm_servicio.actualizar_info_producto(
        datos,
        "PROD-0001",
        alcance_original="MVP Legal",
        actor="Carlos",
        rol=pm_permisos.ROL_EQUIPO,
    )
    scp_id = pm_servicio.crear_cambio_alcance(
        datos,
        "PROD-0001",
        titulo="Módulo no aprobado",
        alcance_original="",
        cambio_solicitado="Agregar facturación",
        solicitante="Ventas",
        justificacion="Solicitud comercial",
        impacto_cronograma="+4 semanas",
        actor="Carlos",
        rol=pm_permisos.ROL_EQUIPO,
    )
    pm_servicio.resolver_cambio_alcance(
        datos, scp_id, "Rechazado", actor="Shaken", rol=pm_permisos.ROL_ADMIN
    )
    assert datos["productos"]["PROD-0001"]["alcance_actual"] == "MVP Legal"
    assert len(datos["productos"]["PROD-0001"]["versiones_alcance"]) == 1

    # Cambio UX sin evidencia antes/después debe fallar
    with pytest.raises(pm_modelo.ErrorValidacion):
        pm_servicio.crear_cambio_ux(
            datos,
            "PROD-0001",
            titulo="Sin evidencia",
            version="v1.0",
            responsable="Ana",
            justificacion="Test",
            evidencia_antes="",
            evidencia_despues="https://ok",
            actor="Ana",
            rol=pm_permisos.ROL_EQUIPO,
        )

    # Entregable sin evidencia debe fallar
    with pytest.raises(pm_modelo.ErrorValidacion):
        pm_servicio.crear_entregable(
            datos,
            "PROD-0001",
            nombre="Entregable vacío",
            evidencia_url="",
            actor="Ana",
            rol=pm_permisos.ROL_EQUIPO,
        )

    # Filtros ejecutivos por desarrollador y prioridad
    pm_servicio.crear_tarea(
        datos,
        "PROD-0001",
        nombre="Tarea crítica",
        prioridad="Crítica",
        responsable="CARLOS JIMENEZ",
        actor="Carlos",
        rol=pm_permisos.ROL_EQUIPO,
    )
    res_prio = pm_modelo.resumen_ejecutivo(datos, prioridades=["Crítica"])
    assert res_prio["total_productos"] == 1
    assert res_prio["productos"][0]["id"] == "PROD-0001"

    # Prueba HTTP simulada de GitHubAdapter y GitLabAdapter
    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=15):
        url = req.full_url
        if "api.github.com/repos/org/app/pulls?" in url:
            payload = [
                {
                    "id": 101,
                    "number": 5,
                    "title": "feat: login",
                    "html_url": "https://github.com/org/app/pull/5",
                    "state": "open",
                    "user": {"login": "dev1"},
                    "head": {"ref": "feat/login"},
                    "base": {"ref": "main"},
                    "created_at": "2026-12-01T00:00:00Z",
                }
            ]
        elif "pulls/5/reviews" in url:
            payload = []
        elif "pulls/5/files" in url:
            payload = [{"filename": "auth/login.py"}]
        elif "/api/v4/projects/grupo%2Fapp/merge_requests?" in url:
            payload = [
                {
                    "id": 202,
                    "iid": 9,
                    "title": "fix: css",
                    "web_url": "https://gitlab.com/grupo/app/-/merge_requests/9",
                    "state": "merged",
                    "author": {"username": "dev2"},
                    "source_branch": "fix/css",
                    "target_branch": "main",
                    "created_at": "2026-12-02T00:00:00Z",
                    "merged_at": "2026-12-03T00:00:00Z",
                }
            ]
        elif "/approvals" in url:
            payload = {"approved_by": [{"user": {"username": "lead"}}]}
        elif "/changes" in url:
            payload = {"changes": [{"new_path": "ui/styles.css"}]}
        else:
            raise AssertionError(f"URL inesperada: {url}")
        return _Resp(json.dumps(payload).encode())

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    prs_gh = integraciones_git.GitHubAdapter("tok").listar_prs("org/app")
    assert len(prs_gh) == 1 and prs_gh[0].componentes_afectados == ["auth"]
    prs_gl = integraciones_git.GitLabAdapter("tok").listar_prs("grupo/app")
    assert len(prs_gl) == 1 and prs_gl[0].estado == "Fusionado"
    assert prs_gl[0].componentes_afectados == ["ui"]

