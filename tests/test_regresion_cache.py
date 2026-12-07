"""Regresión: tras un despliegue, Streamlit Cloud recarga el código sin reiniciar el proceso y
st.cache_data devuelve el StatusIA calculado con el código anterior (sin campos nuevos)."""

import copy
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import status_ia  # noqa: E402
import subtareas  # noqa: E402

SIN = (RAIZ / "ejemplos" / "ejemplo_sin_subtareas.md").read_text(encoding="utf-8")


def viejo(texto: str) -> status_ia.StatusIA:
    """Como lo deja pickle al cargar un StatusIA del código anterior: sin los campos nuevos."""
    st = copy.deepcopy(status_ia.parse(texto))
    for d in st.detalle.values():
        del d.subtareas
        del d.subtareas_huerfanas
    return st


def test_objeto_viejo_no_es_vigente():
    assert status_ia.vigente(status_ia.parse(SIN))
    assert not status_ia.vigente(viejo(SIN))
    assert not status_ia.vigente(object())


def test_subtareas_toleran_objeto_viejo():
    st = viejo(SIN)
    assert subtareas.fusionar(st, None) == {}
    datos = subtareas.vacio()
    subtareas.agregar(datos, "CARLOS JIMENEZ", "Chatbot RRHH", "x")
    assert subtareas.exportar_md(SIN, st, None) == SIN
    assert "- **Chatbot RRHH**" in subtareas.exportar_md(SIN, st, datos)


def test_parse_descarta_cache_vieja(monkeypatch):
    from paginas import status_ia as pagina

    limpiezas = []

    def cache_vieja(texto, esquema):
        return viejo(texto)

    cache_vieja.clear = lambda: limpiezas.append(1)
    monkeypatch.setattr(pagina, "_parse_cache", cache_vieja)
    st = pagina._parse(SIN)
    assert status_ia.vigente(st) and limpiezas == [1]


def test_esquema_cambia_con_los_campos():
    assert "subtareas" in status_ia.ESQUEMA[1]


@pytest.fixture
def app(monkeypatch, tmp_path):
    from streamlit.testing.v1 import AppTest

    archivo = tmp_path / "status.md"
    archivo.write_text(SIN, encoding="utf-8")
    monkeypatch.setattr(status_ia, "STATUS_PATH", archivo)
    for nombre in ("GITHUB_TOKEN", "SUBTAREAS_GITHUB_TOKEN", "TEAM_PASSWORD", "SUBTAREAS_LOCAL"):
        monkeypatch.delenv(nombre, raising=False)
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)


def test_app_no_cae_con_cache_vieja(app, monkeypatch):
    from paginas import status_ia as pagina

    def cache_vieja(texto, esquema):
        return viejo(texto)

    cache_vieja.clear = lambda: None
    monkeypatch.setattr(pagina, "_parse_cache", cache_vieja)
    app.run()
    assert not app.exception
    assert any(b.label == "Descargar status.md actual" for b in app.get("download_button"))


def test_app_no_cae_si_fallan_las_descargas(app, monkeypatch):
    def rota(*_a, **_k):
        raise AttributeError("simulado")

    monkeypatch.setattr(subtareas, "exportar_md", rota)
    monkeypatch.setattr(subtareas, "fusionar", rota)
    app.run()
    assert not app.exception
    assert any("No se pudo mostrar las descargas" in c.value for c in app.sidebar.caption)
