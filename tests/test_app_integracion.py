"""Pruebas de integración de páginas Streamlit, navegación, permisos en UI y regresión de caché PM."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import pm_modelo  # noqa: E402
import pm_permisos  # noqa: E402
import pm_servicio  # noqa: E402
import pm_ui  # noqa: E402
import status_ia  # noqa: E402

CON = (RAIZ / "ejemplos" / "ejemplo_con_subtareas.md").read_text(encoding="utf-8")


def _limpiar_entorno(monkeypatch):
    for nombre in (
        "GITHUB_TOKEN",
        "SUBTAREAS_GITHUB_TOKEN",
        "PM_GITHUB_TOKEN",
        "TEAM_PASSWORD",
        "ADMIN_PASSWORD",
        "STATUS_IA_PASSWORD",
        "SUBTAREAS_LOCAL",
        "PM_LOCAL",
        "GITLAB_TOKEN",
    ):
        monkeypatch.delenv(nombre, raising=False)
    pm_ui._leer_cache.clear()


def _ir_pagina_en_app(at, url_path: str):
    """Ejecuta app.py y navega a la página registrada con `url_path`."""
    at.run()
    assert not at.exception, f"Excepción al arrancar app.py: {at.exception}"
    if url_path == "status-ia":
        return at
    objetivo = next(
        (
            page_hash
            for page_hash, info in at._registered_pages.items()
            if info.get("url_pathname") == url_path
        ),
        None,
    )
    assert objetivo is not None, f"Página {url_path} no encontrada en {at._registered_pages}"
    at._page_hash = objetivo
    at.run()
    return at


@pytest.mark.parametrize(
    "url_path",
    [
        "status-ia",
        "dashboard-ejecutivo",
        "producto",
        "roadmap",
        "entregas",
        "equipo",
        "control-git",
    ],
)
def test_todas_las_paginas_arrancan_sin_secretos_y_con_status_ejemplo(monkeypatch, tmp_path, url_path):
    from streamlit.testing.v1 import AppTest

    _limpiar_entorno(monkeypatch)
    archivo = tmp_path / "status.md"
    archivo.write_text(CON, encoding="utf-8")
    monkeypatch.setattr(status_ia, "STATUS_PATH", archivo)

    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)
    _ir_pagina_en_app(at, url_path)
    assert not at.exception, f"Excepción en página {url_path}: {at.exception}"


@pytest.mark.parametrize(
    "url_path",
    [
        "status-ia",
        "dashboard-ejecutivo",
        "producto",
        "roadmap",
        "entregas",
        "equipo",
        "control-git",
    ],
)
def test_todas_las_paginas_arrancan_sin_status_cargado(monkeypatch, tmp_path, url_path):
    from streamlit.testing.v1 import AppTest

    _limpiar_entorno(monkeypatch)
    archivo_inexistente = tmp_path / "no_existe_status.md"
    monkeypatch.setattr(status_ia, "STATUS_PATH", archivo_inexistente)

    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)
    _ir_pagina_en_app(at, url_path)
    assert not at.exception, f"Excepción sin status.md en {url_path}: {at.exception}"


def test_regresion_cache_pm_descarta_snapshot_obsoleto(monkeypatch, tmp_path):
    _limpiar_entorno(monkeypatch)
    pm_json = tmp_path / "pm.json"
    monkeypatch.setenv("PM_LOCAL", str(pm_json))

    class SnapshotViejo:
        """Simula un objeto cacheado por código anterior sin los campos de SnapshotPM."""

        datos = {}

    limpiezas = []

    def cache_vieja(_cfg, _esquema):
        return SnapshotViejo()

    cache_vieja.clear = lambda: limpiezas.append(1)
    monkeypatch.setattr(pm_ui, "_leer_cache", cache_vieja)

    snap = pm_ui.leer_snapshot()
    assert limpiezas == [1]
    assert pm_modelo.vigente_pm(snap)


def test_flujo_completo_dashboard_y_ficha_con_persistencia_local(monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest

    _limpiar_entorno(monkeypatch)
    archivo = tmp_path / "status.md"
    archivo.write_text(CON, encoding="utf-8")
    pm_json = tmp_path / "portafolio_pm.json"
    monkeypatch.setattr(status_ia, "STATUS_PATH", archivo)
    monkeypatch.setenv("PM_LOCAL", str(pm_json))
    monkeypatch.setenv("TEAM_PASSWORD", "clave-equipo")
    monkeypatch.setenv("ADMIN_PASSWORD", "clave-admin")

    alm = pm_permisos.almacen_pm(pm_ui.config())
    assert alm is not None

    def _poblar(datos):
        import pm_migracion

        pm_migracion.migrar_desde_markdown(datos, CON, actor="Shaken Contreras")
        tid = pm_servicio.crear_tarea(
            datos,
            "PROD-0001",
            nombre="Integrar API de permisos",
            tipo="Desarrollo",
            responsable="Carlos Jimenez",
            prioridad="Alta",
            criterios_aceptacion=["Endpoint responde 200"],
            actor="Carlos Jimenez",
            rol=pm_permisos.ROL_EQUIPO,
        )
        pm_servicio.crear_subtarea_pm(
            datos, tid, texto="Configurar rol IAM", actor="Carlos Jimenez", rol=pm_permisos.ROL_EQUIPO
        )
        pm_servicio.crear_entregable(
            datos,
            "PROD-0001",
            nombre="Documento de arquitectura",
            evidencia_url="https://docs.ejemplo/arq",
            tarea_id=tid,
            actor="Carlos Jimenez",
            rol=pm_permisos.ROL_EQUIPO,
        )
        pm_servicio.crear_decision(
            datos,
            "PROD-0001",
            titulo="Usar OAuth2",
            contexto="Acceso cliente",
            problema="Autenticación",
            alternativas=["API Key", "OAuth2"],
            decision_final="OAuth2",
            justificacion="Seguridad",
            responsable="Carlos Jimenez",
            impacto="2 días",
            tareas_afectadas=[tid],
            actor="Carlos Jimenez",
            rol=pm_permisos.ROL_EQUIPO,
        )
        pm_servicio.crear_cambio_alcance(
            datos,
            "PROD-0001",
            titulo="Soporte SSO",
            alcance_original="Login básico",
            cambio_solicitado="Agregar SSO corporativo",
            solicitante="PO",
            justificacion="Requisito corporativo",
            impacto_cronograma="+5 días",
            actor="Carlos Jimenez",
            rol=pm_permisos.ROL_EQUIPO,
        )
        pm_servicio.crear_cambio_ux(
            datos,
            "PROD-0001",
            titulo="Pantalla de login",
            version="v1.1",
            responsable="Ana Torres",
            justificacion="Claridad visual",
            evidencia_antes="https://img/antes",
            evidencia_despues="https://img/despues",
            tarea_id=tid,
            actor="Ana Torres",
            rol=pm_permisos.ROL_EQUIPO,
        )
        pm_servicio.crear_prueba_qa(
            datos,
            "PROD-0001",
            nombre="Prueba de humo SSO",
            responsable="Javier Millan",
            tarea_id=tid,
            actor="Javier Millan",
            rol=pm_permisos.ROL_EQUIPO,
        )
        pm_servicio.crear_release(
            datos,
            "PROD-0001",
            version="v0.9.0",
            ambiente="QA / Staging",
            responsable="Carlos Jimenez",
            actor="Carlos Jimenez",
            rol=pm_permisos.ROL_EQUIPO,
        )

    alm.modificar(_poblar)

    at_dash = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)
    _ir_pagina_en_app(at_dash, "dashboard-ejecutivo")
    assert not at_dash.exception

    # Botón "Abrir Ficha de Producto" navega directamente a Ficha de Producto
    btn_ficha = next(b for b in at_dash.button if "Abrir Ficha de Producto" in b.label)
    btn_ficha.click()
    at_dash.run()
    assert not at_dash.exception
    assert [t.label for t in at_dash.tabs] == [
        "Resumen",
        "Plan de trabajo",
        "Tareas y subtareas",
        "Entregables",
        "Pull Requests",
        "Decisiones",
        "Cambios de alcance",
        "Look & Feel",
        "QA y Testing",
        "Releases",
        "Historial",
    ]

    at_ficha = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)
    _ir_pagina_en_app(at_ficha, "producto")
    assert not at_ficha.exception
    assert len(at_ficha.tabs) == 11


def test_desbloqueo_sesion_pm_y_sincronizacion_status(monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest

    _limpiar_entorno(monkeypatch)
    archivo = tmp_path / "status.md"
    archivo.write_text(CON, encoding="utf-8")
    pm_json = tmp_path / "pm.json"
    monkeypatch.setattr(status_ia, "STATUS_PATH", archivo)
    monkeypatch.setenv("PM_LOCAL", str(pm_json))
    monkeypatch.setenv("TEAM_PASSWORD", "clave-equipo")
    monkeypatch.setenv("ADMIN_PASSWORD", "clave-admin")

    # Sincronización idempotente al publicar status.md
    st_obj = status_ia.parse(CON)
    res_sync = pm_ui.sincronizar_status_en_almacen(st_obj, actor="Shaken Contreras")
    assert res_sync is not None
    assert res_sync["total_status"] == 7

    # Desbloqueo en sidebar de Dashboard Ejecutivo con TEAM_PASSWORD y nombre para auditoría
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)
    _ir_pagina_en_app(at, "dashboard-ejecutivo")
    at.sidebar.text_input(key="de_auth_nombre").set_value("Carlos Jimenez")
    at.sidebar.radio(key="de_auth_nivel").set_value("Equipo")
    at.sidebar.text_input(key="de_auth_pwd").set_value("clave-equipo")
    at.sidebar.form_submit_button[0].click()
    at.run()
    assert not at.exception
    assert at.session_state["pm_rol"] == pm_permisos.ROL_EQUIPO
    assert at.session_state["pm_actor"] == "Carlos Jimenez"

