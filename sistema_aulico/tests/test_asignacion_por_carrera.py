"""Tests de la asignacion filtrada por carrera y luego por materia."""

from __future__ import annotations

from data.modelos import Asignacion, Carrera, Materia, db


def _datos(aula, periodo, **extra):
    base = {
        "id_aula": str(aula.id_aula),
        "tipo_uso": "grado",
        "dia_semana": "1",
        "hora_inicio": "10:00",
        "hora_fin": "12:00",
        "fecha_inicio": "2025-08-04",
        "fecha_fin": "2025-11-28",
        "cantidad_asistentes": "20",
        "idPeriodo": str(periodo.idPeriodo),
    }
    base.update(extra)
    return base


def _dos_carreras(carrera_materia_periodo):
    """Crea una segunda carrera con un codigo repetido en ambas."""
    carrera_a = carrera_materia_periodo["carrera"]
    carrera_b = Carrera(nombre="Licenciatura en Física", codigo="LF")
    db.session.add(carrera_b)
    db.session.flush()
    db.session.add_all(
        [
            Materia(codigoSiu="MAT1", nombre="Matemática A", idCarrera=carrera_a.idCarrera),
            Materia(codigoSiu="MAT1", nombre="Matemática B", idCarrera=carrera_b.idCarrera),
            Materia(codigoSiu="FIS9", nombre="Física", idCarrera=carrera_b.idCarrera),
        ]
    )
    db.session.commit()
    return carrera_a, carrera_b


def test_formulario_ofrece_carreras_y_materias_por_carrera(
    client, carrera_materia_periodo
):
    carrera_a, carrera_b = _dos_carreras(carrera_materia_periodo)
    html = client.get("/asignaciones/nueva").get_data(as_text=True)
    assert 'name="idCarrera"' in html
    assert carrera_a.nombre in html and carrera_b.nombre in html
    # Las materias se entregan agrupadas por carrera para filtrar en el cliente.
    assert '"idCarrera": %d' % carrera_b.idCarrera in html


def test_materia_de_otra_carrera_se_rechaza(
    client, aula_con_equipamiento, carrera_materia_periodo
):
    carrera_a, carrera_b = _dos_carreras(carrera_materia_periodo)
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    respuesta = client.post(
        "/asignaciones/nueva",
        data=_datos(aula, periodo, idCarrera=str(carrera_a.idCarrera), materia_codigo="FIS9"),
    )
    assert respuesta.status_code == 200
    assert "no pertenece a la carrera" in respuesta.get_data(as_text=True)
    assert Asignacion.query.filter_by(materia_codigo="FIS9").count() == 0


def test_codigo_repetido_se_vincula_a_la_carrera_elegida(
    client, aula_con_equipamiento, carrera_materia_periodo
):
    _, carrera_b = _dos_carreras(carrera_materia_periodo)
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    respuesta = client.post(
        "/asignaciones/nueva",
        data=_datos(aula, periodo, idCarrera=str(carrera_b.idCarrera), materia_codigo="MAT1"),
    )
    assert respuesta.status_code == 302
    asignacion = Asignacion.query.filter_by(materia_codigo="MAT1").one()
    materia = db.session.get(Materia, asignacion.idMateria)
    assert asignacion.idCarrera == carrera_b.idCarrera
    assert materia.nombre == "Matemática B"
