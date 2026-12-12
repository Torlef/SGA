"""Tests de las operaciones masivas de asignaciones."""

from datetime import date

from data.modelos import Asignacion, Aula, db


def _asignacion(
    periodo,
    aula,
    *,
    codigo,
    dia=1,
    inicio="10:00",
    fin="12:00",
    modalidad="presencial",
    virtualizada=False,
):
    """Crea una asignacion para las pruebas masivas."""
    return Asignacion(
        id_aula=aula.id_aula if aula else None,
        tipo_uso="grado",
        materia_codigo=codigo,
        dia_semana=dia,
        hora_inicio=inicio,
        hora_fin=fin,
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        idPeriodo=periodo.idPeriodo,
        modalidad=modalidad,
        virtualizada=virtualizada,
    )


def _preparar(app, carrera_materia_periodo, aula_con_equipamiento):
    """Crea dos aulas y dos asignaciones en aulas distintas."""
    periodo = carrera_materia_periodo["periodo"]
    aulaA = aula_con_equipamiento["aula"]
    aulaB = Aula(
        nombre="B200",
        id_locacion=aulaA.id_locacion,
        capacidad=30,
    )
    db.session.add(aulaB)
    db.session.flush()
    primera = _asignacion(periodo, aulaA, codigo="AAA")
    segunda = _asignacion(periodo, aulaB, codigo="BBB", inicio="14:00")
    db.session.add_all([primera, segunda])
    db.session.commit()
    return {
        "periodo": periodo,
        "aulaA": aulaA,
        "aulaB": aulaB,
        "primera": primera,
        "segunda": segunda,
    }


def test_mover_asignaciones_masivo(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    datos = _preparar(app, carrera_materia_periodo, aula_con_equipamiento)

    response = client.post(
        "/asignaciones/masivas",
        data={
            "ids": [datos["primera"].id_asignacion],
            "accion": "mover",
            "id_aula": datos["aulaB"].id_aula,
        },
        follow_redirects=True,
    )

    assert "movidas" in response.get_data(as_text=True)
    db.session.refresh(datos["primera"])
    assert datos["primera"].id_aula == datos["aulaB"].id_aula


def test_mover_masivo_aborta_si_hay_conflicto(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    datos = _preparar(app, carrera_materia_periodo, aula_con_equipamiento)
    bloqueo = _asignacion(
        datos["periodo"], datos["aulaB"], codigo="BLOQ", inicio="10:00"
    )
    db.session.add(bloqueo)
    db.session.commit()

    response = client.post(
        "/asignaciones/masivas",
        data={
            "ids": [datos["primera"].id_asignacion],
            "accion": "mover",
            "id_aula": datos["aulaB"].id_aula,
        },
        follow_redirects=True,
    )

    assert "No se movió nada" in response.get_data(as_text=True)
    db.session.refresh(datos["primera"])
    assert datos["primera"].id_aula == datos["aulaA"].id_aula


def test_mover_masivo_sin_aula_valida(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    datos = _preparar(app, carrera_materia_periodo, aula_con_equipamiento)

    response = client.post(
        "/asignaciones/masivas",
        data={
            "ids": [datos["primera"].id_asignacion],
            "accion": "mover",
            "id_aula": 9999,
        },
        follow_redirects=True,
    )

    assert "aula de destino válida" in response.get_data(as_text=True)


def test_mover_masivo_ignora_virtuales(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    datos = _preparar(app, carrera_materia_periodo, aula_con_equipamiento)
    virtual = _asignacion(
        datos["periodo"],
        None,
        codigo="VIR",
        modalidad="virtual",
        virtualizada=True,
    )
    db.session.add(virtual)
    db.session.commit()

    response = client.post(
        "/asignaciones/masivas",
        data={
            "ids": [virtual.id_asignacion],
            "accion": "mover",
            "id_aula": datos["aulaB"].id_aula,
        },
        follow_redirects=True,
    )

    assert "movidas" in response.get_data(as_text=True)
    db.session.refresh(virtual)
    assert virtual.id_aula == datos["aulaB"].id_aula


def test_cambiar_modalidad_masivo(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    datos = _preparar(app, carrera_materia_periodo, aula_con_equipamiento)

    response = client.post(
        "/asignaciones/masivas",
        data={
            "ids": [datos["primera"].id_asignacion],
            "accion": "modalidad",
            "modalidad": "virtual",
        },
        follow_redirects=True,
    )

    assert "cambiadas" in response.get_data(as_text=True)
    db.session.refresh(datos["primera"])
    assert datos["primera"].modalidad == "virtual"
    assert datos["primera"].virtualizada is True


def test_cambiar_modalidad_invalida(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    datos = _preparar(app, carrera_materia_periodo, aula_con_equipamiento)

    response = client.post(
        "/asignaciones/masivas",
        data={
            "ids": [datos["primera"].id_asignacion],
            "accion": "modalidad",
            "modalidad": "inventada",
        },
        follow_redirects=True,
    )

    assert "modalidad válida" in response.get_data(as_text=True)


def test_eliminar_asignaciones_masivo(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    datos = _preparar(app, carrera_materia_periodo, aula_con_equipamiento)
    idPrimera = datos["primera"].id_asignacion

    response = client.post(
        "/asignaciones/masivas",
        data={"ids": [idPrimera], "accion": "eliminar"},
        follow_redirects=True,
    )

    assert "eliminadas" in response.get_data(as_text=True)
    assert db.session.get(Asignacion, idPrimera) is None


def test_masivo_sin_seleccion(client, app):
    response = client.post(
        "/asignaciones/masivas",
        data={"accion": "mover", "ids": ["no-numero"]},
        follow_redirects=True,
    )

    assert "al menos una asignación" in response.get_data(as_text=True)


def test_masivo_accion_invalida(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    datos = _preparar(app, carrera_materia_periodo, aula_con_equipamiento)

    response = client.post(
        "/asignaciones/masivas",
        data={
            "ids": [datos["primera"].id_asignacion],
            "accion": "inventada",
        },
        follow_redirects=True,
    )

    assert "Acción masiva inválida" in response.get_data(as_text=True)
