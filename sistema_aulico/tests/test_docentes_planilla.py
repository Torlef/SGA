"""Tests de la planilla Excel para crear y modificar docentes."""

import io
import os

from openpyxl import Workbook, load_workbook

from data.modelos import Carrera, Docente, Materia, db
from modulos.academico.docentes_excel import (
    _aplicar_datos_docente,
    _docente_por_legajo,
)


def _crear_datos():
    carrera = Carrera(nombre="Ingeniería en Computación", codigo="IC")
    db.session.add(carrera)
    db.session.flush()
    materia = Materia(
        codigoSiu="B1234",
        nombre="Programación I",
        idCarrera=carrera.idCarrera,
        regimen="cuatrimestral",
    )
    db.session.add(materia)
    db.session.commit()
    return carrera, materia


def _crear_planilla(filas):
    libro = Workbook()
    hoja = libro.active
    headers = [
        "Nombre",
        "Legajo",
        "Email",
        "Telefono",
        "Activo",
        "Observaciones",
        "Carreras",
        "Materias",
    ]
    for columna, header in enumerate(headers, 1):
        hoja.cell(row=1, column=columna, value=header)
    for fila, valores in enumerate(filas, 2):
        for columna, valor in enumerate(valores, 1):
            hoja.cell(row=fila, column=columna, value=valor)
    buffer = io.BytesIO()
    libro.save(buffer)
    buffer.seek(0)
    return buffer


def _subir(client, buffer):
    return client.post(
        "/docentes/planilla",
        data={"archivo": (buffer, "docentes.xlsx")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )


def test_descarga_plantilla_con_encabezados(client, app):
    response = client.get("/docentes/planilla")

    assert response.status_code == 200
    assert "spreadsheetml" in response.headers["Content-Type"]
    libro = load_workbook(io.BytesIO(response.data))
    hoja = libro.active
    assert hoja["A1"].value == "Nombre"
    assert hoja["H1"].value == "Materias"


def _assert_ana_actualizada(ana):
    """Verifica los datos actualizados de la docente existente."""
    assert ana.email == "ana@unrn.edu.ar"
    assert ana.observaciones == "Actualizada"
    assert [carrera.codigo for carrera in ana.carreras] == ["IC"]
    assert [materia.codigoSiu for materia in ana.materias] == ["B1234"]


def _assert_beto_creado(beto):
    """Verifica los datos del docente nuevo."""
    assert beto.activo is False
    assert beto.legajo == "1002"
    assert beto.carreras == []


def test_importa_crea_y_actualiza_docentes(client, app):
    _, materia = _crear_datos()
    existente = Docente(nombre="Ana Pérez", legajo="1001", activo=True)
    db.session.add(existente)
    db.session.commit()

    buffer = _crear_planilla(
        [
            [
                "Ana Pérez",
                "1001",
                "ana@unrn.edu.ar",
                "123",
                "SI",
                "Actualizada",
                "Ingeniería en Computación",
                "B1234",
            ],
            [
                "Beto Gómez",
                "1002",
                "",
                "",
                "NO",
                "",
                "Carrera inexistente",
                "",
            ],
        ]
    )
    response = _subir(client, buffer)
    html = response.get_data(as_text=True)

    assert "1 docente(s) creado(s) y 1 actualizado(s)" in html
    assert "Carrera inexistente" in html

    ana = db.session.get(Docente, existente.id_docente)
    _assert_ana_actualizada(ana)

    beto = Docente.query.filter_by(nombre="Beto Gómez").one()
    _assert_beto_creado(beto)


def test_aplicar_datos_avisa_legajo_invalido(app):
    docente = Docente(nombre="Ana Pérez", activo=True)
    db.session.add(docente)
    db.session.flush()

    advertencias = _aplicar_datos_docente(
        docente,
        {
            "nombre": "Ana Pérez",
            "legajo": "ABC",
            "email": "",
            "telefono": "",
            "activo": True,
            "observaciones": None,
            "carreras": "",
            "materias": "",
        },
    )

    assert any("1 y 5" in advertencia for advertencia in advertencias)
    assert docente.legajo is None


def test_omite_nombre_invalido_y_avisa(client, app):
    _crear_datos()
    buffer = _crear_planilla(
        [["Ana", "1001", "ana@unrn.edu.ar", "", "SI", "", "", ""]]
    )

    response = _subir(client, buffer)

    html = response.get_data(as_text=True)
    assert "nombre y apellido" in html
    assert Docente.query.count() == 0


def test_avisa_legajo_y_email_invalidos(client, app):
    _crear_datos()
    buffer = _crear_planilla(
        [["Ana Pérez", "ABC", "ana", "", "SI", "", "", ""]]
    )

    response = _subir(client, buffer)

    html = response.get_data(as_text=True)
    assert "1 y 5" in html
    assert "correo válido" in html
    docente = Docente.query.one()
    assert docente.legajo is None
    assert docente.email is None


def test_adhiere_por_legajo_aunque_cambie_el_nombre(client, app):
    _crear_datos()
    existente = Docente(nombre="Ana Pérez", legajo="1001", activo=True)
    db.session.add(existente)
    db.session.commit()

    buffer = _crear_planilla(
        [
            [
                "Ana Pérez Gómez",
                "1001",
                "nueva@unrn.edu.ar",
                "",
                "SI",
                "",
                "",
                "",
            ],
        ]
    )
    _subir(client, buffer)

    assert Docente.query.count() == 1
    actualizado = db.session.get(Docente, existente.id_docente)
    assert actualizado.nombre == "Ana Pérez Gómez"
    assert actualizado.email == "nueva@unrn.edu.ar"


def test_adhiere_conflicto_de_legajo(client, app):
    _crear_datos()
    db.session.add_all(
        [
            Docente(nombre="Ana Pérez", legajo="1001", activo=True),
            Docente(nombre="Beto Gómez", legajo="1002", activo=True),
        ]
    )
    db.session.commit()

    buffer = _crear_planilla(
        [
            ["Ana Pérez", "1002", "", "", "SI", "", "", ""],
        ]
    )
    response = _subir(client, buffer)

    assert "pertenece a" in response.get_data(as_text=True)
    ana = Docente.query.filter_by(nombre="Ana Pérez").one()
    assert ana.legajo == "1001"


def test_busca_docente_por_legajo_sin_nombre(app):
    docente = Docente(nombre="Ana Pérez", legajo="777")
    db.session.add(docente)
    db.session.commit()

    encontrado, error = _docente_por_legajo(None, "777")

    assert encontrado is docente
    assert error is None


def test_planilla_eliminada_antes_del_error(client, monkeypatch):
    from modulos.academico import docentes as modulo

    def fallar(ruta):
        os.remove(ruta)
        raise RuntimeError("fallo de importacion")

    monkeypatch.setattr(modulo, "importar_planilla_docentes", fallar)

    response = client.post(
        "/docentes/planilla",
        data={"archivo": (io.BytesIO(b"x"), "docentes.xlsx")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302


def test_planilla_eliminada_por_el_importador(client, monkeypatch):
    from modulos.academico import docentes as modulo

    def importar(ruta):
        os.remove(ruta)
        return {"creados": 0, "actualizados": 0, "advertencias": []}

    monkeypatch.setattr(modulo, "importar_planilla_docentes", importar)

    response = client.post(
        "/docentes/planilla",
        data={"archivo": (io.BytesIO(b"x"), "docentes.xlsx")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302
