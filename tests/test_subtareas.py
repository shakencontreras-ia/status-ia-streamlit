import base64
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import status_ia  # noqa: E402
import subtareas  # noqa: E402

CON = (RAIZ / "ejemplos" / "ejemplo_con_subtareas.md").read_text(encoding="utf-8")
SIN = (RAIZ / "ejemplos" / "ejemplo_sin_subtareas.md").read_text(encoding="utf-8")


def test_parser_lee_bloque_y_empareja_sin_mayusculas():
    st = status_ia.parse(CON)
    carlos = st.detalle["CARLOS JIMENEZ"]
    assert [s.texto for s in carlos.subtareas["Extractor de Contratos"]][:1] == ["Parser de cláusulas"]
    assert [s.hecha for s in carlos.subtareas["Extractor de Contratos"]] == [True, True, False, False]
    assert "Asistente Legal" in carlos.subtareas  # escrito "asistente legal"
    assert list(carlos.subtareas_huerfanas) == ["Producto que no existe"]


def test_bloque_no_ensucia_descripcion_ni_tabla():
    st = status_ia.parse(CON)
    assert st.detalle["CARLOS JIMENEZ"].desc == "Ingeniero de IA — agentes y automatización"
    assert len(st.detalle["CARLOS JIMENEZ"].tabla) == 3


def test_sin_subtareas_no_cambia_nada():
    st = status_ia.parse(SIN)
    assert [len(d.tabla) for d in st.detalle.values()] == [3, 2, 2]
    assert st.detalle["ANA TORRES"].desc == "Ingeniera de ML — clasificación y NLP"
    assert st.detalle["CARLOS JIMENEZ"].ausencias.startswith("2026-12-22")
    for d in st.detalle.values():
        assert not d.subtareas and not d.subtareas_huerfanas
    assert subtareas.fusionar(st, None) == {}
    assert subtareas.fusionar(st, subtareas.vacio()) == {}
    assert subtareas.exportar_md(SIN, st, subtareas.vacio()) == SIN


def test_fusionar_y_exportar_ida_y_vuelta():
    st = status_ia.parse(CON)
    datos = subtareas.vacio()
    subtareas.agregar(datos, "carlos jimenez", "chatbot rrhh", "Definir alcance",
                      responsable="Ana", fecha="2026-12-20")
    fus = subtareas.fusionar(st, datos)
    assert [s.origen for s in fus["CARLOS JIMENEZ"]["Chatbot RRHH"]] == ["app"]
    md = subtareas.exportar_md(CON, st, datos)
    st2 = status_ia.parse(md)
    assert "Producto que no existe" in st2.detalle["CARLOS JIMENEZ"].subtareas_huerfanas
    # tras re-subir el archivo exportado no hay duplicados y el export es estable
    fus2 = subtareas.fusionar(st2, datos)
    assert [s.origen for s in fus2["CARLOS JIMENEZ"]["Chatbot RRHH"]] == ["status"]
    assert subtareas.exportar_md(md, st2, datos) == md
    assert subtareas.exportar_md(CON, st, None) == CON


def test_marcar_y_eliminar():
    datos = subtareas.vacio()
    id_ = subtareas.agregar(datos, "ANA", "RAG", "x")
    assert subtareas.marcar(datos, "ana", "rag", id_, True)
    assert datos["subtareas"]["ANA"]["RAG"][0]["hecha"] is True
    assert subtareas.eliminar(datos, "ANA", "RAG", id_)
    assert not subtareas.marcar(datos, "ANA", "RAG", id_, True)
    with pytest.raises(ValueError):
        subtareas.agregar(datos, "ANA", "RAG", "   ")


def test_almacen_local(tmp_path):
    alm = subtareas.AlmacenLocal(tmp_path / "d" / "s.json")
    assert alm.leer() == subtareas.vacio()
    alm.modificar(lambda d: subtareas.agregar(d, "A", "P", "t"))
    assert alm.leer()["subtareas"]["A"]["P"][0]["texto"] == "t"


class FalsoGitHub(subtareas.AlmacenGitHub):
    """GitHub simulado: rama y archivo en memoria, con un choque de versión opcional."""

    def __init__(self, choques=0):
        super().__init__("tok", "o/r", "subtareas-data", "data/subtareas.json")
        self.rama_existe, self.contenido, self.sha, self.choques, self.llamadas = False, None, 0, choques, []

    def _http(self, metodo, ruta, cuerpo=None):
        self.llamadas.append((metodo, ruta))
        if ruta == "/repos/o/r":
            return 200, {"default_branch": "main"}
        if ruta.endswith("/git/ref/heads/subtareas-data"):
            return (200, {}) if self.rama_existe else (404, {})
        if ruta.endswith("/git/ref/heads/main"):
            return 200, {"object": {"sha": "abc"}}
        if ruta.endswith("/git/refs") and metodo == "POST":
            assert cuerpo == {"ref": "refs/heads/subtareas-data", "sha": "abc"}
            self.rama_existe = True
            return 201, {}
        if "/contents/" in ruta and metodo == "GET":
            if self.contenido is None:
                return 404, {}
            return 200, {"content": base64.b64encode(self.contenido).decode(), "sha": str(self.sha)}
        if "/contents/" in ruta and metodo == "PUT":
            if self.choques:
                self.choques -= 1
                self.sha += 1  # alguien guardó antes
                return 409, {}
            assert cuerpo["branch"] == "subtareas-data"
            assert cuerpo.get("sha") == (str(self.sha) if self.contenido is not None else None)
            self.contenido, self.sha = base64.b64decode(cuerpo["content"]), self.sha + 1
            return 200, {}
        raise AssertionError((metodo, ruta))


def test_github_crea_rama_y_archivo():
    gh = FalsoGitHub()
    assert gh.leer() == subtareas.vacio()
    gh.modificar(lambda d: subtareas.agregar(d, "A", "P", "hola"))
    assert gh.rama_existe
    assert json.loads(gh.contenido)["subtareas"]["A"]["P"][0]["texto"] == "hola"


def test_github_reintenta_ante_choque_de_version():
    gh = FalsoGitHub(choques=1)
    gh.modificar(lambda d: subtareas.agregar(d, "A", "P", "uno"))
    assert len(json.loads(gh.contenido)["subtareas"]["A"]["P"]) == 1


def test_github_errores_en_espanol():
    class SinPermiso(FalsoGitHub):
        def _http(self, metodo, ruta, cuerpo=None):
            return 403, {}

    with pytest.raises(subtareas.ErrorAlmacen, match="permiso"):
        SinPermiso().modificar(lambda d: None)


def test_configuracion_sin_secretos_es_solo_lectura():
    cfg = subtareas.desde_secretos(lambda _n: "")
    assert not cfg.almacen_listo and not cfg.puede_editar
    secretos = {"GITHUB_TOKEN": "t", "TEAM_PASSWORD": "p"}
    cfg = subtareas.desde_secretos(lambda n: secretos.get(n, ""))
    assert cfg.puede_editar and cfg.rama == "subtareas-data"
