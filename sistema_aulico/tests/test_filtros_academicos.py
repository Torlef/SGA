"""Pruebas de filtros academicos en docentes, carreras y calendario."""

from types import SimpleNamespace

from data.modelos import Carrera, Docente, Materia, db
from modulos.programacion.conflictos import _conflicto_coincide


def test_filtra_docentes_por_carrera_materia_estado_y_texto(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    materia = carrera_materia_periodo["materia"]
    activo = Docente(
        nombre="Juan Pérez",
        legajo="12345",
        email="juan@unrn.edu.ar",
        activo=True,
    )
    inactivo = Docente(nombre="Ana Gómez", legajo="54321", activo=False)
    activo.carreras = [carrera]
    activo.materias = [materia]
    db.session.add_all([activo, inactivo])
    db.session.commit()

    casos = (
        (f"/docentes?carrera={carrera.idCarrera}", "Juan Pérez", "Ana Gómez"),
        (f"/docentes?materia={materia.idMateria}", "Juan Pérez", "Ana Gómez"),
        ("/docentes?activo=0", "Ana Gómez", "Juan Pérez"),
        ("/docentes?activo=1", "Juan Pérez", "Ana Gómez"),
        ("/docentes?q=12345", "Juan Pérez", "Ana Gómez"),
    )
    for url, presente, ausente in casos:
        html = client.get(url).get_data(as_text=True)
        assert presente in html
        assert ausente not in html


def test_filtra_carreras_por_docente_y_texto(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    otra = Carrera(nombre="Otra carrera", codigo="OTR")
    docente = Docente(nombre="Juan Pérez", legajo="12345")
    docente.carreras = [carrera]
    db.session.add_all([otra, docente])
    db.session.commit()

    html = client.get(f"/carreras?docente={docente.id_docente}").get_data(
        as_text=True
    )
    assert carrera.nombre in html
    assert "Otra carrera" not in html

    html = client.get("/carreras?q=OTR").get_data(as_text=True)
    assert "Otra carrera" in html
    assert carrera.nombre not in html


def test_filtra_materias_por_docente_estado_y_texto(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    materia = carrera_materia_periodo["materia"]
    otra = Materia(
        codigoSiu="SIN202",
        nombre="Materia sin docentes",
        idCarrera=carrera.idCarrera,
        modalidad="presencial",
    )
    docente = Docente(nombre="Juan Pérez", legajo="12345")
    materia.docentes = [docente]
    db.session.add_all([otra, docente])
    db.session.commit()

    html = client.get(f"/materias?docente={docente.id_docente}").get_data(
        as_text=True
    )
    assert materia.codigoSiu in html
    assert otra.codigoSiu not in html

    html = client.get("/materias?estado=sin_docentes").get_data(as_text=True)
    assert otra.codigoSiu in html
    assert materia.codigoSiu not in html

    html = client.get("/materias?q=SIN202").get_data(as_text=True)
    assert otra.codigoSiu in html
    assert materia.codigoSiu not in html


def test_filtra_materias_por_periodo_y_estados(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    materia.idPeriodoDictado = periodo.idPeriodo
    sinCodigo = Materia(
        codigoSiu=None,
        nombre="Materia sin código",
        idCarrera=carrera.idCarrera,
        modalidad="presencial",
    )
    sinCarrera = Carrera(nombre="Sin carrera", codigo="SIN")
    db.session.add_all([sinCodigo, sinCarrera])
    db.session.flush()
    materiaSinCarrera = Materia(
        codigoSiu="SCN101",
        nombre="Materia sin carrera",
        idCarrera=sinCarrera.idCarrera,
        modalidad="presencial",
    )
    db.session.add(materiaSinCarrera)
    db.session.commit()

    html = client.get(f"/materias?periodo={periodo.idPeriodo}").get_data(
        as_text=True
    )
    assert materia.codigoSiu in html
    assert sinCodigo.nombre not in html

    html = client.get("/materias?estado=sin_codigo").get_data(as_text=True)
    assert sinCodigo.nombre in html
    assert materia.codigoSiu not in html

    html = client.get("/materias?estado=sin_carrera").get_data(as_text=True)
    assert materiaSinCarrera.codigoSiu in html
    assert materia.codigoSiu not in html


def test_filtra_aulas_por_equipamiento_extension_y_disponibilidad(
    client, app, seed_data, aula_con_equipamiento, asignacion_ejemplo
):
    aula = aula_con_equipamiento["aula"]
    equipamiento = aula_con_equipamiento["equipamiento"]
    aula.abrible = True
    aula.esPosgrado = True
    db.session.commit()

    html = client.get(
        f"/aulas?equipamiento={equipamiento.id_equipamiento}"
    ).get_data(as_text=True)
    assert aula.nombre in html

    html = client.get("/aulas?abrible=1&posgrado=1").get_data(as_text=True)
    assert aula.nombre in html

    html = client.get("/aulas?dia=1&hora_inicio=10:00&hora_fin=12:00").get_data(
        as_text=True
    )
    assert aula.nombre not in html


def test_conflictos_acepta_filtros_academicos(client, seed_data):
    response = client.get("/conflictos?tipo=grado")

    assert response.status_code == 200
    assert "Conflictos en Horarios" in response.get_data(as_text=True)


def test_conflicto_coincide_con_filtros_academicos():
    primera = SimpleNamespace(
        idCarrera=1, tipo_uso="grado", modalidad="presencial"
    )
    segunda = SimpleNamespace(
        idCarrera=2, tipo_uso="evento", modalidad="virtual"
    )
    conflicto = {"asignacionA": primera, "asignacionB": segunda}

    assert _conflicto_coincide(conflicto, None, None, None)
    assert _conflicto_coincide(conflicto, 1, "grado", "presencial")
    assert _conflicto_coincide(conflicto, 2, "evento", "virtual")
    assert not _conflicto_coincide(conflicto, 3, None, None)
    assert not _conflicto_coincide(conflicto, None, "posgrado", None)
    assert not _conflicto_coincide(conflicto, None, None, "hibrida")


def test_calendario_filtra_por_carrera_tipo_y_anio(
    client, app, asignacion_ejemplo, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    carrera = carrera_materia_periodo["carrera"]
    materia.anioPlan = 2
    db.session.commit()

    data = client.get(
        "/api/asignaciones/json?carrera="
        f"{carrera.idCarrera}&tipo=grado&anioPlan=2"
    ).get_json()
    assert data["eventos"]

    data = client.get("/api/asignaciones/json?tipo=evento").get_json()
    assert data["eventos"] == []
