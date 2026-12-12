"""Tests de advertencias retroactivas de disponibilidad docente."""

from data.modelos import DisponibilidadDocente, Docente, db
from modulos.programacion.logica import detectar_advertencias_disponibilidad


def _asignar_docente(asignacion, inicio="08:00", fin="10:00"):
    docente = Docente(nombre="Docente Disponible", activo=True)
    db.session.add(docente)
    db.session.flush()
    db.session.add(
        DisponibilidadDocente(
            id_docente=docente.id_docente,
            dia_semana=asignacion.dia_semana,
            hora_inicio=inicio,
            hora_fin=fin,
        )
    )
    asignacion.id_docente = docente.id_docente
    db.session.commit()
    return docente


def test_detecta_clase_fuera_de_disponibilidad(
    app, asignacion_ejemplo, carrera_materia_periodo
):
    _asignar_docente(asignacion_ejemplo, "08:00", "10:00")
    periodo = carrera_materia_periodo["periodo"]

    advertencias = detectar_advertencias_disponibilidad(periodo.idPeriodo)

    assert len(advertencias) == 1
    assert (
        advertencias[0]["asignacion"].id_asignacion
        == asignacion_ejemplo.id_asignacion
    )
    assert "no está disponible" in advertencias[0]["mensaje"]


def test_no_advierte_si_esta_dentro_de_la_franja(
    app, asignacion_ejemplo, carrera_materia_periodo
):
    _asignar_docente(asignacion_ejemplo, "08:00", "13:00")
    periodo = carrera_materia_periodo["periodo"]

    assert detectar_advertencias_disponibilidad(periodo.idPeriodo) == []


def test_conflictos_muestra_advertencias(
    client, app, asignacion_ejemplo, carrera_materia_periodo
):
    _asignar_docente(asignacion_ejemplo, "08:00", "10:00")
    periodo = carrera_materia_periodo["periodo"]

    response = client.get(f"/conflictos?periodo={periodo.idPeriodo}")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "fuera de la disponibilidad docente" in html
    assert "Docente Disponible" in html
