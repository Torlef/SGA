"""Tests de las rutas de accion sobre asignaciones existentes."""

from models.database import Asignacion, Aula, db


def _crear_aula_alternativa(aula):
    """Crea una segunda aula en la misma locacion."""
    alternativa = Aula(
        nombre="B104",
        id_locacion=aula.id_locacion,
        capacidad=30,
    )
    db.session.add(alternativa)
    db.session.commit()
    return alternativa


def test_eliminar_asignacion_la_borra(client, asignacion_ejemplo):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/eliminar"
    )

    assert response.status_code == 302
    assert db.session.get(Asignacion, asignacion_ejemplo.id_asignacion) is None


def test_virtualizar_marca_la_asignacion_como_virtual(
    client, asignacion_ejemplo
):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/virtualizar"
    )

    assert response.status_code == 302
    db.session.expire_all()
    actualizada = db.session.get(Asignacion, asignacion_ejemplo.id_asignacion)
    assert actualizada.virtualizada is True
    assert actualizada.modalidad == "virtual"


def test_deshacer_virtualizacion_restaura_la_modalidad(
    client, asignacion_ejemplo
):
    client.post(f"/asignaciones/{asignacion_ejemplo.id_asignacion}/virtualizar")

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}"
        "/deshacer_virtualizacion"
    )

    assert response.status_code == 302
    db.session.expire_all()
    actualizada = db.session.get(Asignacion, asignacion_ejemplo.id_asignacion)
    assert actualizada.virtualizada is False
    assert actualizada.modalidad == "presencial"


def test_reasignar_mueve_la_asignacion_a_otra_aula(
    client, asignacion_ejemplo, aula_con_equipamiento
):
    alternativa = _crear_aula_alternativa(aula_con_equipamiento["aula"])

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/reasignar",
        data={"id_aula_nueva": str(alternativa.id_aula)},
    )

    assert response.status_code == 302
    db.session.expire_all()
    actualizada = db.session.get(Asignacion, asignacion_ejemplo.id_asignacion)
    assert actualizada.id_aula == alternativa.id_aula


def test_reasignar_sin_aula_no_modifica_la_asignacion(
    client, asignacion_ejemplo
):
    aula_original = asignacion_ejemplo.id_aula

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/reasignar"
    )

    assert response.status_code == 302
    db.session.expire_all()
    actualizada = db.session.get(Asignacion, asignacion_ejemplo.id_asignacion)
    assert actualizada.id_aula == aula_original
