"""Tests de la importacion con modalidad, locacion y link virtual."""

import os

from openpyxl import Workbook, load_workbook

from data.modelos import Asignacion, Locacion, Materia


def _crear_planilla(tmp_path, filas):
    """Crea una planilla con el formato ITEL de LUGAR/MODALIDAD."""
    libro = Workbook()
    hoja = libro.active
    hoja["A2"] = "LICENCIATURA EN DISEÑO AUDIOVISUAL"
    hoja["A4"] = "2do CUATRIMESTRE 2025"

    headers = [
        "ASIGNATURA",
        "CÓDIGO",
        "RÉGIMEN",
        "TEOR/PRAC COMISIÓN",
        "DÍA",
        "LUGAR/MODALIDAD",
        "AULA",
        "HORARIO",
        "PROFESOR",
        "AUXILIAR",
        "PROMOCIONA",
        "CUPO",
        "LEGAJO",
    ]
    for columna, header in enumerate(headers, 1):
        hoja.cell(row=7, column=columna, value=header)

    for numeroFila, fila in enumerate(filas, 8):
        for columna, valor in enumerate(fila, 1):
            hoja.cell(row=numeroFila, column=columna, value=valor)

    ruta = os.path.join(str(tmp_path), "modalidad.xlsx")
    libro.save(ruta)
    return ruta


def _subir(client, ruta):
    with open(ruta, "rb") as archivo:
        return client.post(
            "/importar",
            data={"archivo": (archivo, "modalidad.xlsx")},
            content_type="multipart/form-data",
        )


FILAS = [
    [
        "Programación I",
        "I001",
        "C",
        "1",
        "Lunes",
        "San Martin",
        "7",
        "10 a 12",
        "Docente Uno",
        "",
        "NO",
        30,
        "L-1",
    ],
    [
        "Cultura Visual - HIBRIDA",
        "I002",
        "C",
        "1",
        "Martes",
        "Híbrida",
        "5",
        "11 a 13",
        "Docente Dos",
        "",
        "NO",
        25,
        None,
    ],
    [
        "Arte Contemporáneo VIRTUAL",
        "I003",
        "C",
        "1",
        "Miércoles",
        "Virtual",
        None,
        "12 a 14",
        "Docente Tres",
        "",
        "NO",
        20,
        None,
    ],
]


def test_preview_muestra_selectores_y_avisos(client, monkeypatch, tmp_path):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    response = _subir(client, _crear_planilla(tmp_path, FILAS))
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'name="modalidad_1"' in html
    assert 'name="locacion_2"' in html
    assert 'name="link_3"' in html
    assert "Falta link" in html
    assert "Falta locación" in html
    assert "Docente Uno" in html
    assert "No registrado" in html


def _assert_presencial(presencial):
    """Verifica una asignacion presencial importada."""
    assert presencial.modalidad == "presencial"
    assert presencial.virtualizada is False
    assert presencial.aula.nombre == "7"
    assert presencial.aula.locacion.nombre == "San Martin"
    assert presencial.linkVirtual is None


def _assert_hibrida(hibrida):
    """Verifica una asignacion hibrida importada."""
    assert hibrida.modalidad == "hibrida"
    assert hibrida.virtualizada is True
    assert hibrida.aula.nombre == "5"
    assert hibrida.aula.locacion.nombre == "Anasagasti"
    assert hibrida.linkVirtual is None


def _assert_virtual(virtual):
    """Verifica una asignacion virtual importada."""
    assert virtual.modalidad == "virtual"
    assert virtual.virtualizada is True
    assert virtual.id_aula is None
    assert virtual.linkVirtual == "https://zoom.us/j/123"


def _assert_materias_importadas():
    """Verifica la marca de virtualidad y el conjunto de materias."""
    presencial = Materia.query.filter_by(codigoSiu="I001").one()
    hibrida = Materia.query.filter_by(codigoSiu="I002").one()
    virtual = Materia.query.filter_by(codigoSiu="I003").one()
    assert presencial.modalidad == "presencial"
    assert presencial.esVirtual is False
    assert hibrida.modalidad == "hibrida"
    assert hibrida.esVirtual is False
    assert virtual.modalidad == "virtual"
    assert virtual.esVirtual is True
    assert {materia.codigoSiu for materia in Materia.query.all()} == {
        "I001",
        "I002",
        "I003",
    }


def test_confirmar_respeta_modalidad_locacion_y_link(
    client, monkeypatch, tmp_path
):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    _subir(client, _crear_planilla(tmp_path, FILAS))

    response = client.post(
        "/importar/confirmar",
        data={
            "idCarrera": "sin",
            "modalidad_1": "presencial",
            "locacion_1": "San Martin",
            "link_1": "",
            "modalidad_2": "hibrida",
            "locacion_2": "Anasagasti",
            "link_2": "",
            "modalidad_3": "virtual",
            "locacion_3": "",
            "link_3": "https://zoom.us/j/123",
        },
    )
    assert response.status_code == 302

    assert Locacion.query.filter_by(nombre="Virtual").first() is None
    assert Locacion.query.filter_by(nombre="Híbrida").first() is None

    _assert_presencial(Asignacion.query.filter_by(materia_codigo="I001").one())
    _assert_hibrida(Asignacion.query.filter_by(materia_codigo="I002").one())
    _assert_virtual(Asignacion.query.filter_by(materia_codigo="I003").one())
    _assert_materias_importadas()


def test_virtual_sin_link_importa_con_advertencia(
    client, monkeypatch, tmp_path
):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    _subir(client, _crear_planilla(tmp_path, [FILAS[2]]))

    response = client.post(
        "/importar/confirmar",
        data={
            "idCarrera": "sin",
            "modalidad_1": "virtual",
            "locacion_1": "",
            "link_1": "",
        },
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "quedaron sin link" in html

    virtual = Asignacion.query.filter_by(materia_codigo="I003").one()
    assert virtual.modalidad == "virtual"
    assert virtual.linkVirtual is None


def test_vincula_docente_por_legajo(client, monkeypatch, tmp_path):
    from data.modelos import Docente, db

    monkeypatch.setattr(
        "modulos.programacion.importacion.get_data_path", lambda: str(tmp_path)
    )
    docente = Docente(nombre="Nombre Distinto", legajo="L-1", activo=True)
    db.session.add(docente)
    db.session.commit()

    _subir(client, _crear_planilla(tmp_path, [FILAS[0]]))
    client.post(
        "/importar/confirmar",
        data={
            "idCarrera": "sin",
            "modalidad_1": "presencial",
            "locacion_1": "San Martin",
            "link_1": "",
        },
    )

    presencial = Asignacion.query.filter_by(materia_codigo="I001").one()
    assert presencial.id_docente == docente.id_docente


def test_confirmar_sin_datos_muestra_error(client, monkeypatch, tmp_path):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))

    response = client.post("/importar/confirmar", follow_redirects=True)

    html = response.get_data(as_text=True)
    assert "No hay datos de importación guardados" in html


def test_selecciona_carrera_existente_por_id(client, monkeypatch, tmp_path):
    from data.modelos import Carrera, db

    monkeypatch.setattr(
        "modulos.programacion.importacion.get_data_path", lambda: str(tmp_path)
    )
    carrera = Carrera(nombre="Carrera Elegida", codigo="CE")
    db.session.add(carrera)
    db.session.commit()

    _subir(client, _crear_planilla(tmp_path, [FILAS[0]]))
    client.post(
        "/importar/confirmar",
        data={
            "idCarrera": str(carrera.idCarrera),
            "modalidad_1": "presencial",
            "locacion_1": "San Martin",
            "link_1": "",
        },
    )

    materia = Materia.query.filter_by(codigoSiu="I001").one()
    assert materia.idCarrera == carrera.idCarrera
    assert (
        Carrera.query.filter_by(
            nombre="LICENCIATURA EN DISEÑO AUDIOVISUAL"
        ).first()
        is None
    )


def test_sin_carrera_detectada_muestra_error(client, monkeypatch, tmp_path):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    ruta = _crear_planilla(tmp_path, [FILAS[0]])
    libro = load_workbook(ruta)
    libro.active["A2"] = None
    libro.save(ruta)

    _subir(client, ruta)
    response = client.post(
        "/importar/confirmar",
        data={
            "modalidad_1": "presencial",
            "locacion_1": "San Martin",
            "link_1": "",
        },
        follow_redirects=True,
    )

    html = response.get_data(as_text=True)
    assert "No se pudo determinar la carrera" in html
    assert Materia.query.count() == 0


def test_reimportar_no_duplica_asignaciones(client, monkeypatch, tmp_path):
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    ruta = _crear_planilla(tmp_path, [FILAS[0]])
    datos = {
        "idCarrera": "sin",
        "modalidad_1": "presencial",
        "locacion_1": "San Martin",
        "link_1": "",
    }

    _subir(client, ruta)
    client.post("/importar/confirmar", data=datos)
    _subir(client, ruta)
    client.post("/importar/confirmar", data=datos)

    assert Asignacion.query.filter_by(materia_codigo="I001").count() == 1
    assert Materia.query.filter_by(codigoSiu="I001").count() == 1


def test_locacion_importada_crea_horarios_default(
    client, monkeypatch, tmp_path
):
    from data.modelos import HorarioLocacion
    from modulos.programacion import importacion as rutas

    monkeypatch.setattr(rutas, "get_data_path", lambda: str(tmp_path))
    _subir(client, _crear_planilla(tmp_path, [FILAS[0]]))
    client.post(
        "/importar/confirmar",
        data={
            "idCarrera": "sin",
            "modalidad_1": "presencial",
            "locacion_1": "San Martin",
            "link_1": "",
        },
    )

    locacion = Locacion.query.filter_by(nombre="San Martin").one()
    assert (
        HorarioLocacion.query.filter_by(
            id_locacion=locacion.id_locacion
        ).count()
        == 6
    )
