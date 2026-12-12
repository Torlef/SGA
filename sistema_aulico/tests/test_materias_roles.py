"""Tests de docentes y auxiliares por materia."""

from data.modelos import Docente, Materia, db


def _docente(nombre):
    """Crea y confirma un docente."""
    docente = Docente(nombre=nombre)
    db.session.add(docente)
    db.session.commit()
    return docente


def _datos_materia(carrera, codigo="ROL101"):
    """Datos minimos para crear una materia."""
    return {
        "codigoSiu": codigo,
        "nombre": "Materia con roles",
        "idCarrera": str(carrera.idCarrera),
        "regimen": "cuatrimestral",
        "modalidad": "presencial",
    }


def test_materia_guarda_docentes_y_auxiliares(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    docenteA = _docente("Docente A")
    docenteB = _docente("Docente B")
    auxiliar = _docente("Auxiliar A")
    datos = _datos_materia(carrera)
    datos["docentes"] = [str(docenteA.id_docente), str(docenteB.id_docente)]
    datos["auxiliares"] = [str(auxiliar.id_docente)]

    response = client.post("/materias/nueva", data=datos)

    assert response.status_code == 302
    materia = Materia.query.filter_by(codigoSiu="ROL101").one()
    assert {docente.id_docente for docente in materia.docentes} == {
        docenteA.id_docente,
        docenteB.id_docente,
    }
    assert [docente.id_docente for docente in materia.auxiliares] == [
        auxiliar.id_docente
    ]


def test_materia_rechaza_mas_de_cinco_docentes(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    docentes = [_docente(f"Docente {indice}") for indice in range(6)]
    datos = _datos_materia(carrera, codigo="ROL102")
    datos["docentes"] = [str(docente.id_docente) for docente in docentes]

    response = client.post("/materias/nueva", data=datos)

    assert response.status_code == 200
    assert "máximo 5 docentes" in response.get_data(as_text=True)
    assert Materia.query.filter_by(codigoSiu="ROL102").first() is None


def test_materia_rechaza_mas_de_cinco_auxiliares(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    auxiliares = [_docente(f"Auxiliar {indice}") for indice in range(6)]
    datos = _datos_materia(carrera, codigo="ROL103")
    datos["auxiliares"] = [str(auxiliar.id_docente) for auxiliar in auxiliares]

    response = client.post("/materias/nueva", data=datos)

    assert response.status_code == 200
    assert "máximo 5 auxiliares" in response.get_data(as_text=True)
    assert Materia.query.filter_by(codigoSiu="ROL103").first() is None


def test_materia_rechaza_mismo_docente_en_ambos_roles(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    docente = _docente("Docente repetido")
    datos = _datos_materia(carrera, codigo="ROL104")
    datos["docentes"] = [str(docente.id_docente)]
    datos["auxiliares"] = [str(docente.id_docente)]

    response = client.post("/materias/nueva", data=datos)

    assert response.status_code == 200
    assert "docente y auxiliar" in response.get_data(as_text=True)
    assert Materia.query.filter_by(codigoSiu="ROL104").first() is None


def test_formulario_materia_separa_docentes_y_auxiliares(
    client, seed_data, carrera_materia_periodo
):
    _docente("Docente visible")

    html = client.get("/materias/nueva").get_data(as_text=True)

    assert 'name="docentes"' in html
    assert 'name="auxiliares"' in html
    assert "Auxiliares asignados" in html
