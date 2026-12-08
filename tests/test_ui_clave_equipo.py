"""La app con TEAM_PASSWORD: el desarrollador actualiza sin la clave de administrador."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import pm_ui  # noqa: E402
import status_ia  # noqa: E402
from paginas import subtareas_ui  # noqa: E402

CON = (RAIZ / "ejemplos" / "ejemplo_con_subtareas.md").read_text(encoding="utf-8")


def _app(monkeypatch, tmp_path, *, team="eq", admin="adm"):
    from streamlit.testing.v1 import AppTest

    for nombre in ("GITHUB_TOKEN", "SUBTAREAS_GITHUB_TOKEN", "PM_GITHUB_TOKEN", "STATUS_IA_PASSWORD"):
        monkeypatch.delenv(nombre, raising=False)
    pm_json, sub_json = tmp_path / "pm.json", tmp_path / "sub.json"
    monkeypatch.setenv("PM_LOCAL", str(pm_json))
    monkeypatch.setenv("SUBTAREAS_LOCAL", str(sub_json))
    for nombre, valor in (("TEAM_PASSWORD", team), ("ADMIN_PASSWORD", admin)):
        if valor:
            monkeypatch.setenv(nombre, valor)
        else:
            monkeypatch.delenv(nombre, raising=False)
    md = tmp_path / "status.md"
    md.write_text(CON, encoding="utf-8")
    monkeypatch.setattr(status_ia, "STATUS_PATH", md)
    pm_ui._leer_cache.clear()
    subtareas_ui._leer.clear()
    at = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)
    at.run()
    assert not at.exception, at.exception
    return at, pm_json


def _desbloquear(at, clave, nombre="Ana Torres"):
    at.text_input(key="sia_upd_auth_nombre").set_value(nombre)
    at.text_input(key="sia_upd_auth_pwd").set_value(clave)
    next(b for b in at.button if b.key and b.key.startswith("FormSubmitter:sia_upd_auth_form")).click()
    at.run()
    assert not at.exception, at.exception


def _auditoria(ruta: Path) -> list[dict]:
    return json.loads(ruta.read_text(encoding="utf-8"))["auditoria"]


def test_formulario_pide_clave_de_equipo_y_rechaza_la_de_admin_o_vacia(monkeypatch, tmp_path):
    at, _ = _app(monkeypatch, tmp_path)
    etiquetas = {t.label for t in at.text_input if t.key and t.key.startswith("sia_upd_auth")}
    assert "Clave de equipo" in etiquetas
    assert not any("administrador" in e.lower() for e in etiquetas)

    _desbloquear(at, "adm")  # la clave de admin no abre el formulario de desarrollo
    assert "pm_rol" not in at.session_state or at.session_state["pm_rol"] == "Lectura"
    assert any("Clave de equipo incorrecta" in e.value for e in at.error)
    assert not any(s.label == "Estado" for s in at.selectbox)

    _desbloquear(at, "")
    assert "pm_rol" not in at.session_state or at.session_state["pm_rol"] == "Lectura"
    assert not any(s.label == "Estado" for s in at.selectbox)


def test_dev_actualiza_su_producto_con_clave_de_equipo_y_queda_auditado(monkeypatch, tmp_path):
    at, pm_json = _app(monkeypatch, tmp_path)
    _desbloquear(at, "eq")
    assert at.session_state["pm_rol"] == "Equipo"
    assert at.session_state["pm_actor"] == "Ana Torres"
    assert not any("administrador" in t.label.lower() for t in at.text_input if t.key and t.key.startswith("sia_upd"))

    producto = next(s.value for s in at.selectbox if s.label == "Producto" and s.key.startswith("sia_upd_prod"))
    next(s for s in at.slider if s.label == "Avance (%)").set_value(95)
    next(s for s in at.text_area if s.label == "Último comentario").set_value("Pruebas con usuarios")
    next(b for b in at.button if "Guardar actualización" in (b.label or "")).click()
    at.run()
    assert not at.exception, at.exception
    assert not at.error

    datos = json.loads(pm_json.read_text(encoding="utf-8"))
    assert datos["actualizaciones_dev"], "la actualización debe quedar en el almacén durable"
    ev = [e for e in datos["auditoria"] if e["accion"] == "ACTUALIZAR_STATUS"]
    assert len(ev) == 1
    assert ev[0]["quien"] == "Ana Torres" and ev[0]["rol"] == "Equipo"
    assert "95%" in ev[0]["detalle"]
    prod = next(p for p in datos["productos"].values() if p["nombre"] == producto)
    assert prod["porcentaje_avance"] == 95
    assert "Pruebas con usuarios" in prod["ultimo_comentario"]
    assert any("Actualizado por Ana Torres" in s.value for s in at.success)


def test_dev_agrega_subtarea_con_clave_de_equipo_y_queda_con_su_nombre(monkeypatch, tmp_path):
    at, pm_json = _app(monkeypatch, tmp_path)
    at.text_input(key="sia_sub_auth_nombre").set_value("Ana Torres")
    at.text_input(key="sia_sub_auth_pwd").set_value("eq")
    next(b for b in at.button if b.key and b.key.startswith("FormSubmitter:sia_sub_auth_form")).click()
    at.run()
    assert not at.exception, at.exception
    at.text_input(key="sub_sia_texto").set_value("Subtarea desde la app")
    at.button(key="sub_sia_agregar").click()
    at.run()
    assert not at.exception, at.exception
    guardado = json.loads((tmp_path / "sub.json").read_text(encoding="utf-8"))
    subs = [s for por_prod in guardado["subtareas"].values() for lista in por_prod.values() for s in lista]
    assert [s["texto"] for s in subs] == ["Subtarea desde la app"]
    assert subs[0]["por"] == "Ana Torres"
    ev = [e for e in _auditoria(pm_json) if e["accion"] == "CREAR_SUBTAREA"]
    assert len(ev) == 1 and ev[0]["quien"] == "Ana Torres" and ev[0]["rol"] == "Equipo"


def test_sin_team_password_avisa_y_no_pide_la_clave_de_admin_como_respaldo(monkeypatch, tmp_path):
    at, _ = _app(monkeypatch, tmp_path, team="", admin="adm")
    avisos = [w.value for w in at.warning]
    assert any("TEAM_PASSWORD" in a for a in avisos)
    claves_dev = {t.label for t in at.text_input if t.key and (t.key.startswith("sia_upd") or t.key.startswith("sia_sub"))}
    assert claves_dev <= {"Tu nombre (para auditoría)"}, claves_dev
    assert not any(s.label == "Estado" for s in at.selectbox)
    # el administrador conserva su nivel en la sesión PM de la barra lateral
    assert any(t.label == "Clave de administrador" for t in at.text_input if t.key == "sia_auth_pwd")


@pytest.mark.parametrize("url_path", ["equipo", "producto"])
def test_paginas_con_formulario_de_dev_cargan_sin_error(monkeypatch, tmp_path, url_path):
    at, _ = _app(monkeypatch, tmp_path)
    objetivo = next(h for h, i in at._registered_pages.items() if i.get("url_pathname") == url_path)
    at._page_hash = objetivo
    at.run()
    assert not at.exception, at.exception


def test_ficha_de_producto_permite_actualizar_con_clave_de_equipo(monkeypatch, tmp_path):
    at, pm_json = _app(monkeypatch, tmp_path)
    objetivo = next(h for h, i in at._registered_pages.items() if i.get("url_pathname") == "producto")
    at._page_hash = objetivo
    at.run()
    pid = at.selectbox(key="fp_selector_prod").value
    at.text_input(key=f"fp_{pid}_upd_auth_nombre").set_value("Carlos Jimenez")
    at.text_input(key=f"fp_{pid}_upd_auth_pwd").set_value("eq")
    next(b for b in at.button if b.key and b.key.startswith(f"FormSubmitter:fp_{pid}_upd_auth_form")).click()
    at.run()
    assert not at.exception, at.exception
    next(s for s in at.slider if s.label == "Avance (%)").set_value(100)
    next(b for b in at.button if "Guardar actualización" in (b.label or "")).click()
    at.run()
    assert not at.exception, at.exception
    ev = [e for e in _auditoria(pm_json) if e["accion"] == "ACTUALIZAR_STATUS"]
    assert len(ev) == 1 and ev[0]["quien"] == "Carlos Jimenez" and ev[0]["producto_id"] == pid
