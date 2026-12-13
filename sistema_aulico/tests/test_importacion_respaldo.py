"""Tests del respaldo previo a la importacion de Excel."""

from data.modelos import Materia
from tests.test_importacion_modalidad import FILAS, _crear_planilla, _subir


def test_respaldar_antes_de_importar_en_memoria(app):
    from data import respaldos

    ok, ruta = respaldos.respaldar_antes_de_importar("planilla.xlsx")

    assert ok is True
    assert ruta is None


def test_respaldar_antes_de_importar_crea_archivo(monkeypatch):
    from data import respaldos

    llamadas = []

    def crear(motivo, **kwargs):
        llamadas.append((motivo, kwargs))
        return "backup_antes_de_importar.db"

    monkeypatch.setattr(respaldos, "_ruta_db_archivo", lambda: "base.db")
    monkeypatch.setattr(respaldos, "_crear_respaldo", crear)

    ok, ruta = respaldos.respaldar_antes_de_importar("planilla.xlsx")

    assert ok is True
    assert ruta == "backup_antes_de_importar.db"
    assert llamadas[0][0] == "antes_de_importar"
    assert llamadas[0][1]["accion"] == "crear"
    assert "planilla.xlsx" in llamadas[0][1]["detalle"]


def test_respaldar_antes_de_importar_fallido(monkeypatch):
    from data import respaldos

    monkeypatch.setattr(respaldos, "_ruta_db_archivo", lambda: "base.db")
    monkeypatch.setattr(
        respaldos, "_crear_respaldo", lambda *args, **kwargs: None
    )

    ok, ruta = respaldos.respaldar_antes_de_importar("planilla.xlsx")

    assert ok is False
    assert ruta is None


def test_confirmar_crea_respaldo_antes_de_importar(
    client, monkeypatch, tmp_path
):
    from modulos.programacion import importacion as rutas

    eventos = []

    def respaldar(detalle):
        eventos.append(("respaldo", detalle))
        return True, "C:/backups/backup_antes.db"

    def importar(datos, carrera, periodo):
        eventos.append(("importar", None))
        return {
            "materias": 1,
            "comisiones": 1,
            "omitidas": 0,
            "aulas": 0,
            "locaciones": 0,
            "codigos_invalidos": 0,
        }

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    monkeypatch.setattr(rutas, "respaldar_antes_de_importar", respaldar)
    monkeypatch.setattr(rutas, "_importar_materias", importar)
    _subir(client, _crear_planilla(tmp_path, FILAS[:1]))

    response = client.post(
        "/importar/confirmar",
        data={"idCarrera": "sin"},
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert eventos[0][0] == "respaldo"
    assert eventos[0][1] == "Importación de modalidad.xlsx"
    assert eventos[1][0] == "importar"
    assert "Respaldo previo creado: backup_antes.db." in html


def test_confirmar_aborta_si_falla_el_respaldo(client, monkeypatch, tmp_path):
    from modulos.programacion import importacion as rutas

    llamadas = []

    def respaldar(detalle):
        return False, None

    def importar(datos, carrera, periodo):
        llamadas.append("importar")
        return {}

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    monkeypatch.setattr(rutas, "respaldar_antes_de_importar", respaldar)
    monkeypatch.setattr(rutas, "_importar_materias", importar)
    _subir(client, _crear_planilla(tmp_path, FILAS[:1]))

    response = client.post(
        "/importar/confirmar",
        data={"idCarrera": "sin"},
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "No se pudo crear el respaldo previo" in html
    assert llamadas == []
    assert Materia.query.count() == 0
