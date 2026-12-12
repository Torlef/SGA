"""Tests de materias asignadas desde el formulario de carrera."""

from data.modelos import Carrera, Docente, Materia, db
from modulos.academico.academia import _carrera_sin_asignar


def test_crear_carrera_asigna_materias(client, app):
    carreraOrigen = Carrera(nombre="Origen", codigo="OR")
    db.session.add(carreraOrigen)
    db.session.flush()
    materia = Materia(
        codigoSiu="CM101",
        nombre="Materia movida",
        idCarrera=carreraOrigen.idCarrera,
        modalidad="presencial",
    )
    db.session.add(materia)
    db.session.commit()

    response = client.post(
        "/carreras/nueva",
        data={
            "nombre": "Carrera destino",
            "codigo": "CD",
            "materias": [str(materia.idMateria)],
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    db.session.refresh(materia)
    destino = Carrera.query.filter_by(codigo="CD").one()
    assert materia.idCarrera == destino.idCarrera


def test_editar_carrera_mueve_y_desasigna_materias(client, app):
    carrera = Carrera(nombre="Carrera editable", codigo="CE")
    db.session.add(carrera)
    db.session.flush()
    materia = Materia(
        codigoSiu="CM102",
        nombre="Materia de carrera",
        idCarrera=carrera.idCarrera,
        modalidad="presencial",
    )
    db.session.add(materia)
    db.session.commit()

    client.post(
        f"/carreras/{carrera.idCarrera}/editar",
        data={"nombre": "Carrera editable", "codigo": "CE"},
    )

    db.session.refresh(materia)
    sinCarrera = Carrera.query.filter_by(codigo="SIN").one()
    assert materia.idCarrera == sinCarrera.idCarrera

    client.post(
        f"/carreras/{carrera.idCarrera}/editar",
        data={
            "nombre": "Carrera editable",
            "codigo": "CE",
            "materias": [str(materia.idMateria)],
        },
    )

    db.session.refresh(materia)
    assert materia.idCarrera == carrera.idCarrera


def test_docentes_se_sincronizan_entre_carrera_y_docente(client, app):
    carrera = Carrera(nombre="Carrera con docentes", codigo="CCD")
    docente = Docente(nombre="Ana Pérez", legajo="12345")
    db.session.add_all([carrera, docente])
    db.session.commit()

    client.post(
        "/carreras/nueva",
        data={
            "nombre": "Otra carrera",
            "codigo": "OCC",
            "docentes": [str(docente.id_docente)],
        },
    )
    otra = Carrera.query.filter_by(codigo="OCC").one()
    db.session.refresh(docente)
    assert otra in docente.carreras

    client.post(
        f"/docentes/{docente.id_docente}/editar",
        data={
            "nombre": "Ana Pérez",
            "legajo": "12345",
            "carreras": [str(carrera.idCarrera)],
        },
    )
    db.session.refresh(carrera)
    assert docente in carrera.docentes


def test_docente_agrega_carrera_de_sus_materias(client, app):
    carrera = Carrera(nombre="Carrera de materia", codigo="CDM")
    db.session.add(carrera)
    db.session.flush()
    materia = Materia(
        codigoSiu="CDM101",
        nombre="Materia asociada",
        idCarrera=carrera.idCarrera,
        modalidad="presencial",
    )
    db.session.add(materia)
    db.session.commit()

    response = client.post(
        "/docentes/nuevo",
        data={
            "nombre": "Ana Pérez",
            "legajo": "12345",
            "materias": [str(materia.idMateria)],
        },
    )

    assert response.status_code == 302
    docente = Docente.query.one()
    assert carrera in docente.carreras


def test_carrera_sin_asignar_reutiliza(app):
    primera = _carrera_sin_asignar()
    segunda = _carrera_sin_asignar()

    assert primera.idCarrera == segunda.idCarrera


def test_formulario_carrera_muestra_materias(client, app):
    carrera = Carrera(nombre="Carrera con materias", codigo="CCM")
    db.session.add(carrera)
    db.session.flush()
    db.session.add(
        Materia(
            codigoSiu="CM103",
            nombre="Materia visible",
            idCarrera=carrera.idCarrera,
            modalidad="presencial",
        )
    )
    db.session.commit()

    html = client.get(f"/carreras/{carrera.idCarrera}/editar").get_data(
        as_text=True
    )

    assert 'name="materias"' in html
    assert "Materia visible" in html
