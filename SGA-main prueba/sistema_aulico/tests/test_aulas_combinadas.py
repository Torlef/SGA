"""Tests de aulas combinadas: conflictos existentes y capacidad."""

from datetime import date

from data.modelos import Asignacion, Aula, Periodo, db
from modulos.programacion.logica import (
    detectar_conflictos_periodo,
    verificar_capacidad,
    verificar_disponibilidad,
)


def _crear_par_de_aulas(seed_data):
    locacion = seed_data["locaciones"][0]
    principal = Aula(
        nombre="B103",
        id_locacion=locacion.id_locacion,
        capacidad=30,
        abrible=True,
        id_aula_adyacente=None,
    )
    adyacente = Aula(
        nombre="B104",
        id_locacion=locacion.id_locacion,
        capacidad=20,
    )
    db.session.add_all([principal, adyacente])
    db.session.flush()
    principal.id_aula_adyacente = adyacente.id_aula
    db.session.commit()
    return principal, adyacente


def _crear_periodo():
    periodo = Periodo(nombre="2do cuatrimestre 2025", anio=2025, cuatrimestre=2)
    db.session.add(periodo)
    db.session.commit()
    return periodo


def _crear_asignacion(aula, periodo, codigo, inicio, fin):
    asignacion = Asignacion(
        id_aula=aula.id_aula,
        tipo_uso="grado",
        materia_codigo=codigo,
        dia_semana=1,
        hora_inicio=inicio,
        hora_fin=fin,
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        idPeriodo=periodo.idPeriodo,
    )
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


def test_detecta_conflicto_entre_aula_y_adyacente(seed_data):
    principal, adyacente = _crear_par_de_aulas(seed_data)
    periodo = _crear_periodo()

    _crear_asignacion(principal, periodo, "MAT01", "10:00", "12:00")
    _crear_asignacion(adyacente, periodo, "MAT02", "11:00", "13:00")

    conflictos = detectar_conflictos_periodo(periodo.idPeriodo)
    combinados = [c for c in conflictos if c["tipo"] == "combinada"]

    assert len(combinados) == 1
    assert combinados[0]["aula"].id_aula == principal.id_aula
    assert combinados[0]["aulaB"].id_aula == adyacente.id_aula


def test_no_detecta_conflicto_si_no_se_superponen(seed_data):
    principal, adyacente = _crear_par_de_aulas(seed_data)
    periodo = _crear_periodo()

    _crear_asignacion(principal, periodo, "MAT01", "08:00", "10:00")
    _crear_asignacion(adyacente, periodo, "MAT02", "10:00", "12:00")

    conflictos = detectar_conflictos_periodo(periodo.idPeriodo)
    assert not [c for c in conflictos if c["tipo"] == "combinada"]


def test_capacidad_suma_adyacentes(seed_data):
    principal, _ = _crear_par_de_aulas(seed_data)

    assert verificar_capacidad(principal.id_aula, 45)["advertencia"] is False
    assert verificar_capacidad(principal.id_aula, 55)["advertencia"] is True


def test_uso_simultaneo_de_combinada_bloquea(seed_data):
    principal, adyacente = _crear_par_de_aulas(seed_data)
    periodo = _crear_periodo()

    _crear_asignacion(principal, periodo, "MAT01", "10:00", "12:00")

    resultado = verificar_disponibilidad(
        adyacente.id_aula,
        1,
        "11:00",
        "12:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
    )
    assert resultado["ok"] is False
