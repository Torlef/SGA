"""Tests del flujo de reasignacion de materias de "Sin carrera"."""

from datetime import date

from models.database import (
    Asignacion,
    Carrera,
    Docente,
    Materia,
    Periodo,
    db,
)


def _crear_contexto(nombre_destino="Ingeniería en Computación"):
    carrera_sin = Carrera(nombre="Sin carrera", codigo="SIN")
    carrera_destino = Carrera(nombre=nombre_destino, codigo="IC")
    db.session.add_all([carrera_sin, carrera_destino])
    db.session.flush()

    periodo = Periodo(nombre="2do cuatrimestre 2025", anio=2025, cuatrimestre=2)
    db.session.add(periodo)
    db.session.commit()
    return carrera_sin, carrera_destino, periodo


def _crear_materia(carrera, codigo, nombre):
    materia = Materia(
        codigoSiu=codigo,
        nombre=nombre,
        idCarrera=carrera.idCarrera,
        regimen="cuatrimestral",
    )
    db.session.add(materia)
    db.session.commit()
    return materia


def _crear_asignacion(materia, periodo, carrera):
    asignacion = Asignacion(
        tipo_uso="grado",
        materia_codigo=materia.codigoSiu,
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=30,
        idMateria=materia.idMateria,
        idCarrera=carrera.idCarrera,
        idPeriodo=periodo.idPeriodo,
    )
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


def test_previsualiza_y_mueve_materia_sin_carrera(client, app):
    carrera_sin, carrera_destino, periodo = _crear_contexto()
    materia = _crear_materia(carrera_sin, "SIN01", "Materia Huérfana")
    asignacion = _crear_asignacion(materia, periodo, carrera_sin)

    response = client.post(
        "/materias/reasignar-carrera",
        data={
            "ids": [str(materia.idMateria)],
            "idCarreraDestino": str(carrera_destino.idCarrera),
        },
    )
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Mover a la carrera destino: 1" in html

    response = client.post(
        "/materias/reasignar-carrera",
        data={
            "ids": [str(materia.idMateria)],
            "idCarreraDestino": str(carrera_destino.idCarrera),
            "confirmar": "1",
        },
    )
    assert response.status_code == 302

    assert (
        db.session.get(Materia, materia.idMateria).idCarrera
        == carrera_destino.idCarrera
    )
    assert (
        db.session.get(Asignacion, asignacion.id_asignacion).idCarrera
        == carrera_destino.idCarrera
    )


def test_fusiona_por_codigo_y_conserva_asignaciones_y_docentes(client, app):
    carrera_sin, carrera_destino, periodo = _crear_contexto()
    origen = _crear_materia(carrera_sin, "MAT01", "Materia Duplicada")
    destino = _crear_materia(carrera_destino, "MAT01", "Materia Duplicada")
    asignacion = _crear_asignacion(origen, periodo, carrera_sin)

    docente_origen = Docente(nombre="Docente Origen")
    docente_destino = Docente(nombre="Docente Destino")
    db.session.add_all([docente_origen, docente_destino])
    db.session.flush()
    origen.docentes = [docente_origen]
    destino.docentes = [docente_destino]
    db.session.commit()

    response = client.post(
        "/materias/reasignar-carrera",
        data={
            "ids": [str(origen.idMateria)],
            "idCarreraDestino": str(carrera_destino.idCarrera),
        },
    )
    html = response.get_data(as_text=True)
    assert "Fusionar con una materia existente: 1" in html
    assert "mismo código" in html

    response = client.post(
        "/materias/reasignar-carrera",
        data={
            "ids": [str(origen.idMateria)],
            "idCarreraDestino": str(carrera_destino.idCarrera),
            "confirmar": "1",
        },
    )
    assert response.status_code == 302

    assert db.session.get(Materia, origen.idMateria) is None
    assert (
        db.session.get(Asignacion, asignacion.id_asignacion).idMateria
        == destino.idMateria
    )
    assert {docente.id_docente for docente in destino.docentes} == {
        docente_origen.id_docente,
        docente_destino.id_docente,
    }


def test_fusiona_por_nombre_aunque_cambie_el_codigo(client, app):
    carrera_sin, carrera_destino, periodo = _crear_contexto()
    origen = _crear_materia(carrera_sin, "AAA01", "Misma Materia")
    _crear_materia(carrera_destino, "BBB02", "Misma Materia")

    response = client.post(
        "/materias/reasignar-carrera",
        data={
            "ids": [str(origen.idMateria)],
            "idCarreraDestino": str(carrera_destino.idCarrera),
        },
    )
    html = response.get_data(as_text=True)
    assert "mismo nombre" in html


def test_rechaza_destino_sin_carrera(client, app):
    carrera_sin, _, _ = _crear_contexto()
    materia = _crear_materia(carrera_sin, "SIN02", "Otra")

    response = client.post(
        "/materias/reasignar-carrera",
        data={
            "ids": [str(materia.idMateria)],
            "idCarreraDestino": str(carrera_sin.idCarrera),
        },
        follow_redirects=True,
    )

    assert "No se puede reasignar" in response.get_data(as_text=True)
    assert (
        db.session.get(Materia, materia.idMateria).idCarrera
        == carrera_sin.idCarrera
    )


def test_lista_incluye_carreras_sin_codigo(client, app):
    carrera_sin, carrera_destino, _ = _crear_contexto()
    carrera_destino.codigo = None
    _crear_materia(carrera_sin, "SIN03", "Materia a mover")
    db.session.commit()

    response = client.get("/materias/sin-carrera")

    assert response.status_code == 200
    assert "Ingeniería en Computación" in response.get_data(as_text=True)
