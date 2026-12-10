"""Tests de excepciones de ocurrencias recurrentes."""

from datetime import date

from data.modelos import (
    Asignacion,
    Aula,
    Docente,
    ExcepcionAsignacion,
    db,
)
from modulos.programacion.logica import (
    _excepcion_resuelve,
    _ocurrencia_efectiva,
    detectar_conflictos_periodo,
)


def _asignacion(
    periodo,
    aula,
    *,
    codigo,
    fecha_inicio=date(2025, 8, 4),
    fecha_fin=date(2025, 8, 4),
    docente=None,
):
    """Crea una asignacion de una sola fecha para probar excepciones."""
    return Asignacion(
        id_aula=aula.id_aula if aula else None,
        tipo_uso="grado",
        materia_codigo=codigo,
        dia_semana=fecha_inicio.isoweekday(),
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        cantidad_asistentes=20,
        idPeriodo=periodo.idPeriodo,
        id_docente=docente.id_docente if docente else None,
        docente_responsable=docente.nombre if docente else None,
        modalidad="presencial",
    )


def test_excepcion_to_dict():
    excepcion = ExcepcionAsignacion(
        id_asignacion=1,
        fecha=date(2025, 9, 1),
        tipo="cancelada",
        motivo="Feriado",
    )

    datos = excepcion.to_dict()

    assert datos["fecha"] == "2025-09-01"
    assert datos["tipo"] == "cancelada"
    assert datos["motivo"] == "Feriado"


def test_agregar_excepcion_reubicada(client, asignacion_ejemplo):
    aula = Aula(nombre="Reubicada", id_locacion=1, capacidad=20)
    db.session.add(aula)
    db.session.commit()

    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/excepciones",
        data={
            "fecha": "2025-09-15",
            "tipo": "reubicada",
            "id_aula": aula.id_aula,
            "hora_inicio": "14:00",
            "hora_fin": "16:00",
            "motivo": "Mudanza",
        },
        follow_redirects=True,
    )

    assert "Excepción guardada" in response.get_data(as_text=True)
    excepcion = ExcepcionAsignacion.query.one()
    assert excepcion.fecha == date(2025, 9, 15)
    assert excepcion.id_aula == aula.id_aula
    assert excepcion.hora_inicio == "14:00"


def test_agregar_excepcion_actualiza_la_misma_fecha(client, asignacion_ejemplo):
    url = f"/asignaciones/{asignacion_ejemplo.id_asignacion}/excepciones"
    client.post(url, data={"fecha": "2025-09-15", "tipo": "cancelada"})
    client.post(
        url,
        data={
            "fecha": "2025-09-15",
            "tipo": "reubicada",
            "hora_inicio": "14:00",
            "hora_fin": "16:00",
        },
    )

    assert ExcepcionAsignacion.query.count() == 1
    assert ExcepcionAsignacion.query.one().tipo == "reubicada"


def test_agregar_excepcion_sin_fecha(client, asignacion_ejemplo):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/excepciones",
        data={"tipo": "cancelada"},
        follow_redirects=True,
    )

    assert "Elegí una fecha" in response.get_data(as_text=True)


def test_agregar_excepcion_fuera_de_rango(client, asignacion_ejemplo):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/excepciones",
        data={"fecha": "2025-01-01", "tipo": "cancelada"},
        follow_redirects=True,
    )

    assert "dentro del rango" in response.get_data(as_text=True)


def test_agregar_excepcion_tipo_invalido(client, asignacion_ejemplo):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/excepciones",
        data={"fecha": "2025-09-15", "tipo": "otro"},
        follow_redirects=True,
    )

    assert "Tipo de excepción inválido" in response.get_data(as_text=True)


def test_agregar_excepcion_reubicada_sin_datos(client, asignacion_ejemplo):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/excepciones",
        data={"fecha": "2025-09-15", "tipo": "reubicada"},
        follow_redirects=True,
    )

    assert "Indicá un aula u horario" in response.get_data(as_text=True)


def test_agregar_excepcion_con_horas_incompletas(client, asignacion_ejemplo):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/excepciones",
        data={
            "fecha": "2025-09-15",
            "tipo": "reubicada",
            "hora_inicio": "14:00",
        },
        follow_redirects=True,
    )

    assert "Completá la hora de inicio" in response.get_data(as_text=True)


def test_agregar_excepcion_con_horas_invertidas(client, asignacion_ejemplo):
    response = client.post(
        f"/asignaciones/{asignacion_ejemplo.id_asignacion}/excepciones",
        data={
            "fecha": "2025-09-15",
            "tipo": "reubicada",
            "hora_inicio": "16:00",
            "hora_fin": "14:00",
        },
        follow_redirects=True,
    )

    assert "anterior a la de fin" in response.get_data(as_text=True)


def test_eliminar_excepcion(client, asignacion_ejemplo):
    excepcion = ExcepcionAsignacion(
        id_asignacion=asignacion_ejemplo.id_asignacion,
        fecha=date(2025, 9, 15),
        tipo="cancelada",
    )
    db.session.add(excepcion)
    db.session.commit()

    response = client.post(
        f"/asignaciones/excepciones/{excepcion.id_excepcion}/eliminar",
        follow_redirects=True,
    )

    assert "Excepción eliminada" in response.get_data(as_text=True)
    assert ExcepcionAsignacion.query.count() == 0


def test_eliminar_excepcion_inexistente(client):
    response = client.post("/asignaciones/excepciones/9999/eliminar")

    assert response.status_code == 404


def test_calendario_cancela_la_ocurrencia(client, asignacion_ejemplo):
    excepcion = ExcepcionAsignacion(
        id_asignacion=asignacion_ejemplo.id_asignacion,
        fecha=date(2025, 8, 11),
        tipo="cancelada",
    )
    db.session.add(excepcion)
    db.session.commit()

    datos = client.get("/api/asignaciones/json").get_json()
    ids = {evento["id"] for evento in datos["eventos"]}

    assert f"{asignacion_ejemplo.id_asignacion}-2025-08-11" not in ids
    assert f"{asignacion_ejemplo.id_asignacion}-2025-08-04" in ids


def test_calendario_reubica_la_ocurrencia(
    client, asignacion_ejemplo, aula_con_equipamiento
):
    destino = Aula(
        nombre="Nueva Aula",
        id_locacion=aula_con_equipamiento["locacion"].id_locacion,
        capacidad=25,
    )
    db.session.add(destino)
    db.session.flush()
    excepcion = ExcepcionAsignacion(
        id_asignacion=asignacion_ejemplo.id_asignacion,
        fecha=date(2025, 8, 11),
        tipo="reubicada",
        id_aula=destino.id_aula,
        hora_inicio="14:00",
        hora_fin="16:00",
    )
    db.session.add(excepcion)
    db.session.commit()

    datos = client.get("/api/asignaciones/json").get_json()
    evento = next(
        evento
        for evento in datos["eventos"]
        if evento["id"].endswith("2025-08-11")
    )

    assert evento["extendedProps"]["aula"] == "Nueva Aula"
    assert evento["extendedProps"]["excepcion"] is True
    assert "14:00-16:00" in evento["title"]


def test_calendario_excepcion_solo_cambia_horario(client, asignacion_ejemplo):
    excepcion = ExcepcionAsignacion(
        id_asignacion=asignacion_ejemplo.id_asignacion,
        fecha=date(2025, 8, 11),
        tipo="reubicada",
        hora_inicio="15:00",
        hora_fin="17:00",
    )
    db.session.add(excepcion)
    db.session.commit()

    datos = client.get("/api/asignaciones/json").get_json()
    evento = next(
        evento
        for evento in datos["eventos"]
        if evento["id"].endswith("2025-08-11")
    )

    assert evento["extendedProps"]["aula"] == "B103"
    assert "15:00-17:00" in evento["title"]


def test_ocurrencia_efectiva_sin_excepcion(asignacion_ejemplo):
    ocurrencia = _ocurrencia_efectiva(asignacion_ejemplo, date(2025, 8, 4))

    assert ocurrencia["id_aula"] == asignacion_ejemplo.id_aula
    assert ocurrencia["hora_inicio"] == "10:00"


def test_ocurrencia_efectiva_cancelada(asignacion_ejemplo):
    db.session.add(
        ExcepcionAsignacion(
            id_asignacion=asignacion_ejemplo.id_asignacion,
            fecha=date(2025, 8, 4),
            tipo="cancelada",
        )
    )
    db.session.commit()

    assert _ocurrencia_efectiva(asignacion_ejemplo, date(2025, 8, 4)) is None


def test_ocurrencia_efectiva_reubicada(asignacion_ejemplo):
    db.session.add(
        ExcepcionAsignacion(
            id_asignacion=asignacion_ejemplo.id_asignacion,
            fecha=date(2025, 8, 4),
            tipo="reubicada",
            hora_inicio="14:00",
            hora_fin="16:00",
        )
    )
    db.session.commit()

    ocurrencia = _ocurrencia_efectiva(asignacion_ejemplo, date(2025, 8, 4))

    assert ocurrencia["hora_inicio"] == "14:00"
    assert ocurrencia["hora_fin"] == "16:00"


def test_excepcion_resuelve_sin_fechas():
    primera = Asignacion(fecha_inicio=None, fecha_fin=None)
    segunda = Asignacion(fecha_inicio=None, fecha_fin=None)

    assert _excepcion_resuelve(primera, segunda, "aula") is False


def test_excepcion_resuelve_sin_fechas_compartidas(app):
    primera = Asignacion(
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 8, 4),
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        id_asignacion=1,
    )
    segunda = Asignacion(
        fecha_inicio=date(2025, 8, 6),
        fecha_fin=date(2025, 8, 6),
        dia_semana=3,
        hora_inicio="10:00",
        hora_fin="12:00",
        id_asignacion=2,
    )

    assert _excepcion_resuelve(primera, segunda, "aula") is False


def test_conflicto_de_aula_se_resuelve_con_cancelacion(
    app, carrera_materia_periodo, aula_con_equipamiento
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    primera = _asignacion(periodo, aula, codigo="AAA")
    segunda = _asignacion(periodo, aula, codigo="BBB")
    db.session.add_all([primera, segunda])
    db.session.commit()
    db.session.add(
        ExcepcionAsignacion(
            id_asignacion=segunda.id_asignacion,
            fecha=date(2025, 8, 4),
            tipo="cancelada",
        )
    )
    db.session.commit()

    conflictos = detectar_conflictos_periodo(periodo.idPeriodo)

    assert conflictos == []


def test_conflicto_de_aula_se_resuelve_con_reubicacion(
    app, carrera_materia_periodo, aula_con_equipamiento
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    otra = Aula(nombre="Otra", id_locacion=aula.id_locacion, capacidad=20)
    db.session.add(otra)
    db.session.flush()
    primera = _asignacion(periodo, aula, codigo="AAA")
    segunda = _asignacion(periodo, aula, codigo="BBB")
    db.session.add_all([primera, segunda])
    db.session.commit()
    db.session.add(
        ExcepcionAsignacion(
            id_asignacion=segunda.id_asignacion,
            fecha=date(2025, 8, 4),
            tipo="reubicada",
            id_aula=otra.id_aula,
        )
    )
    db.session.commit()

    assert detectar_conflictos_periodo(periodo.idPeriodo) == []


def test_conflicto_de_aula_se_resuelve_con_cambio_de_horario(
    app, carrera_materia_periodo, aula_con_equipamiento
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    primera = _asignacion(periodo, aula, codigo="AAA")
    segunda = _asignacion(periodo, aula, codigo="BBB")
    db.session.add_all([primera, segunda])
    db.session.commit()
    db.session.add(
        ExcepcionAsignacion(
            id_asignacion=segunda.id_asignacion,
            fecha=date(2025, 8, 4),
            tipo="reubicada",
            hora_inicio="14:00",
            hora_fin="16:00",
        )
    )
    db.session.commit()

    assert detectar_conflictos_periodo(periodo.idPeriodo) == []


def test_conflicto_de_docente_se_resuelve_con_cancelacion(
    app, carrera_materia_periodo, aula_con_equipamiento
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    docente = Docente(nombre="Docente Único")
    db.session.add(docente)
    db.session.flush()
    primera = _asignacion(periodo, aula, codigo="AAA", docente=docente)
    segunda = _asignacion(periodo, None, codigo="BBB", docente=docente)
    db.session.add_all([primera, segunda])
    db.session.commit()
    db.session.add(
        ExcepcionAsignacion(
            id_asignacion=segunda.id_asignacion,
            fecha=date(2025, 8, 4),
            tipo="cancelada",
        )
    )
    db.session.commit()

    conflictos = detectar_conflictos_periodo(periodo.idPeriodo)

    assert all(conflicto["tipo"] != "docente" for conflicto in conflictos)


def test_conflicto_sin_excepcion_se_mantiene(
    app, carrera_materia_periodo, aula_con_equipamiento
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    db.session.add_all(
        [
            _asignacion(periodo, aula, codigo="AAA"),
            _asignacion(periodo, aula, codigo="BBB"),
        ]
    )
    db.session.commit()

    conflictos = detectar_conflictos_periodo(periodo.idPeriodo)

    assert any(conflicto["tipo"] == "aula" for conflicto in conflictos)
