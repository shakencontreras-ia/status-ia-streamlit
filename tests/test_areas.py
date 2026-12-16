"""Pruebas para la sección opcional 'Qué estamos haciendo, por área' en status.md."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import status_ia  # noqa: E402
from paginas import status_ia as pagina_status  # noqa: E402

PLANTILLA = (RAIZ / "ejemplos" / "plantilla_status.md").read_text(encoding="utf-8")
SIN_BLOQUE = (RAIZ / "ejemplos" / "ejemplo_sin_subtareas.md").read_text(encoding="utf-8")


def test_parse_plantilla_reproduce_conteos_del_mockup():
    st = status_ia.parse(PLANTILLA)
    assert len(st.areas) == 6
    resumen = [(a.nombre, a.total, a.activas, a.cerradas) for a in st.areas]
    assert resumen == [
        ("Aprendizaje y alfabetización", 6, 4, 1),
        ("Contenido educativo y grafos de conocimiento", 12, 8, 2),
        ("Tutorías y evaluación", 5, 1, 2),
        ("Gobierno y atención ciudadana", 5, 3, 2),
        ("Salud", 2, 2, 0),
        ("Riesgo ambiental y emergencias", 2, 1, 0),
    ]


def test_status_sin_bloque_no_se_afecta():
    st = status_ia.parse(SIN_BLOQUE)
    assert st.areas == []
    assert pagina_status.seccion_areas_html(st) == ""


def test_parse_areas_sin_acentos_y_alias():
    md = (
        "# Status IA\n\nGenerado: 2026-12-07 09:00\n\n"
        "## Que estamos haciendo, por area\n\n"
        "### Educación\n"
        "- Proyecto Uno · activa\n"
        "- Proyecto Dos · en curso\n"
        "- Proyecto Tres · bloqueado\n"
        "- Proyecto Cuatro · pendiente\n"
        "- Proyecto Cinco · finalizada\n"
        "- Proyecto Sin Estado\n"
    )
    st = status_ia.parse(md)
    assert len(st.areas) == 1
    area = st.areas[0]
    assert [i.estado for i in area.iniciativas] == [
        "Activa",
        "En desarrollo",
        "En riesgo",
        "Pausada",
        "Cerrada",
        "Activa",
    ]
    assert (area.total, area.activas, area.cerradas) == (6, 3, 1)


def test_seccion_areas_html_incluye_leyenda_subtitulos_y_chips():
    st = status_ia.parse(PLANTILLA)
    html_ = pagina_status.seccion_areas_html(st)
    assert "Qué estamos haciendo, por área" in html_
    for estado, color in status_ia.AREA_ESTADO_COLOR.items():
        assert estado in html_
        assert color in html_
    assert "6 iniciativas · 4 activas · 1 cerrada" in html_
    assert "12 iniciativas · 8 activas · 2 cerradas" in html_
    assert "5 iniciativas · 1 activa · 2 cerradas" in html_
    assert "2 iniciativas · 2 activas · 0 cerradas" in html_
    assert "Sumo y Leo — Lectoescritura" in html_
    assert "Bomberos IA" in html_


@pytest.mark.parametrize("contenido,espera_seccion", [(PLANTILLA, True), (SIN_BLOQUE, False)])
def test_app_renderiza_seccion_areas_solo_cuando_existe(
    monkeypatch, tmp_path, contenido, espera_seccion
):
    from streamlit.testing.v1 import AppTest

    archivo = tmp_path / "status.md"
    archivo.write_text(contenido, encoding="utf-8")
    monkeypatch.setattr(status_ia, "STATUS_PATH", archivo)
    for nombre in ("GITHUB_TOKEN", "SUBTAREAS_GITHUB_TOKEN", "TEAM_PASSWORD", "SUBTAREAS_LOCAL"):
        monkeypatch.delenv(nombre, raising=False)

    app = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)
    app.run()
    assert not app.exception
    htmls = " ".join(str(el.value) for el in app.get("html"))
    assert ('<section class="sx-areas-wrap">' in htmls) is espera_seccion
