"""Pruebas de validaciones aplicadas a la importacion academica."""

from data.modelos import Materia
from modulos.programacion.importacion import (
    _limpiar_importaciones_antiguas,
)
from modulos.programacion.importacion_confirmacion import (
    _crear_materia_importacion,
    _importar_materias,
    _mensaje_importacion,
)


def _materia(codigo):
    return {
        "codigoSiu": codigo,
        "nombre": "Materia importada",
        "regimen": "cuatrimestral",
        "anioPlan": 1,
        "comisiones": [],
    }


def test_importacion_omite_codigo_invalido(app, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]

    totales = _importar_materias(
        {"materias": [_materia("INVALIDO")]}, carrera, periodo
    )

    assert totales["codigos_invalidos"] == 1
    assert Materia.query.filter_by(codigoSiu="INVALIDO").first() is None


def test_importacion_completa_periodo_y_cuatrimestre(
    app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]

    _importar_materias({"materias": [_materia("IMP101")]}, carrera, periodo)

    materia = Materia.query.filter_by(codigoSiu="IMP101").one()
    assert materia.idPeriodoDictado == periodo.idPeriodo
    assert materia.cuatrimestrePlan == periodo.cuatrimestre


def test_mensaje_importacion_informa_codigos_invalidos():
    mensaje = _mensaje_importacion(
        {
            "materias": 1,
            "comisiones": 2,
            "omitidas": 0,
            "aulas": 0,
            "locaciones": 0,
            "codigos_invalidos": 3,
        }
    )

    assert "código inválido" in mensaje


def test_limpiar_importaciones_conserva_archivo_reciente(
    app, tmp_path, monkeypatch
):
    from modulos.programacion import importacion as modulo

    archivo = tmp_path / "import_reciente.json"
    archivo.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(
        modulo, "_directorio_importaciones", lambda: str(tmp_path)
    )

    _limpiar_importaciones_antiguas(horas=24)

    assert archivo.exists()


def test_crear_materia_sin_codigo_usa_modalidad(app, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    datos = {
        "codigoSiu": None,
        "nombre": "Materia sin codigo",
        "regimen": "cuatrimestral",
        "anioPlan": None,
        "comisiones": [{"modalidad": "virtual"}],
    }

    materia, creada = _crear_materia_importacion(datos, carrera)

    assert creada is True
    assert materia.modalidad == "virtual"


def test_importar_materias_sin_codigo(app, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]
    datos = {
        "materias": [
            {
                "codigoSiu": None,
                "nombre": "Materia sin codigo importada",
                "regimen": "cuatrimestral",
                "anioPlan": None,
                "comisiones": [],
            }
        ]
    }

    totales = _importar_materias(datos, carrera, periodo)

    assert totales["materias"] == 1
    assert Materia.query.filter_by(nombre="Materia sin codigo importada").one()
