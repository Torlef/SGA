"""Tests de resolucion de duplicados desde /diagnostico."""

from datetime import date

from sqlalchemy import text

from data.modelos import (
    Asignacion,
    Aula,
    HorarioLocacion,
    Locacion,
    Periodo,
    db,
)
from modulos.programacion.diagnostico import _eliminar_aulas_vacias


def _recrear_horario_sin_unique():
    db.session.execute(text("DROP TABLE horario_locacion"))
    db.session.execute(text("""
        CREATE TABLE horario_locacion (
            id_horario INTEGER PRIMARY KEY AUTOINCREMENT,
            id_locacion INTEGER NOT NULL,
            dia_semana INTEGER NOT NULL,
            hora_apertura VARCHAR(5) NOT NULL,
            hora_cierre VARCHAR(5) NOT NULL
        )
    """))
    db.session.commit()


def _recrear_aula_sin_unique():
    db.session.execute(text("DROP TABLE aula"))
    db.session.execute(text("""
        CREATE TABLE aula (
            id_aula INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre VARCHAR(100) NOT NULL,
            id_locacion INTEGER NOT NULL,
            capacidad INTEGER NOT NULL,
            abrible BOOLEAN,
            id_aula_adyacente INTEGER,
            id_aula_adyacente_2 INTEGER,
            esPosgrado BOOLEAN
        )
    """))
    db.session.commit()


def _crear_locacion(nombre="Locación Test"):
    locacion = Locacion(nombre=nombre, direccion="Calle 1")
    db.session.add(locacion)
    db.session.commit()
    return locacion


def test_fusiona_horarios_duplicados(client, app):
    locacion = _crear_locacion()
    _recrear_horario_sin_unique()
    db.session.add_all(
        [
            HorarioLocacion(
                id_locacion=locacion.id_locacion,
                dia_semana=1,
                hora_apertura="08:00",
                hora_cierre="12:00",
            ),
            HorarioLocacion(
                id_locacion=locacion.id_locacion,
                dia_semana=1,
                hora_apertura="10:00",
                hora_cierre="18:00",
            ),
        ]
    )
    db.session.commit()

    response = client.post(
        "/diagnostico/horarios-duplicados",
        data={
            "locacion": locacion.id_locacion,
            "dia": 1,
            "accion": "fusionar",
        },
        follow_redirects=True,
    )
    html = response.get_data(as_text=True)

    restantes = HorarioLocacion.query.filter_by(
        id_locacion=locacion.id_locacion, dia_semana=1
    ).all()
    assert "fusionados" in html
    assert len(restantes) == 1
    assert restantes[0].hora_apertura == "08:00"
    assert restantes[0].hora_cierre == "18:00"


def test_conserva_horario_elegido(client, app):
    locacion = _crear_locacion()
    _recrear_horario_sin_unique()
    primero = HorarioLocacion(
        id_locacion=locacion.id_locacion,
        dia_semana=2,
        hora_apertura="08:00",
        hora_cierre="12:00",
    )
    segundo = HorarioLocacion(
        id_locacion=locacion.id_locacion,
        dia_semana=2,
        hora_apertura="14:00",
        hora_cierre="20:00",
    )
    db.session.add_all([primero, segundo])
    db.session.commit()

    response = client.post(
        "/diagnostico/horarios-duplicados",
        data={
            "locacion": locacion.id_locacion,
            "dia": 2,
            "accion": "conservar",
            "id_horario": segundo.id_horario,
        },
        follow_redirects=True,
    )

    restantes = HorarioLocacion.query.filter_by(
        id_locacion=locacion.id_locacion, dia_semana=2
    ).all()
    assert "resuelto" in response.get_data(as_text=True)
    assert len(restantes) == 1
    assert restantes[0].id_horario == segundo.id_horario


def test_renombra_aulas_duplicadas(client, app):
    locacion = _crear_locacion()
    _recrear_aula_sin_unique()
    primera = Aula(
        nombre="B103", id_locacion=locacion.id_locacion, capacidad=30
    )
    segunda = Aula(
        nombre="B103", id_locacion=locacion.id_locacion, capacidad=20
    )
    db.session.add_all([primera, segunda])
    db.session.commit()

    response = client.post(
        "/diagnostico/aulas-duplicadas",
        data={
            "locacion": locacion.id_locacion,
            "nombre": "B103",
            "accion": "renombrar",
            "id_aula_conservar": primera.id_aula,
            f"nombre_{primera.id_aula}": "B103",
            f"nombre_{segunda.id_aula}": "B103 B",
        },
        follow_redirects=True,
    )

    assert "actualizados" in response.get_data(as_text=True)
    assert db.session.get(Aula, primera.id_aula).nombre == "B103"
    assert db.session.get(Aula, segunda.id_aula).nombre == "B103 B"


def test_renombrar_rechaza_nombre_duplicado(client, app):
    locacion = _crear_locacion()
    _recrear_aula_sin_unique()
    primera = Aula(
        nombre="B103", id_locacion=locacion.id_locacion, capacidad=30
    )
    segunda = Aula(
        nombre="B103", id_locacion=locacion.id_locacion, capacidad=20
    )
    db.session.add_all([primera, segunda])
    db.session.commit()

    response = client.post(
        "/diagnostico/aulas-duplicadas",
        data={
            "locacion": locacion.id_locacion,
            "nombre": "B103",
            "accion": "renombrar",
            "id_aula_conservar": primera.id_aula,
            f"nombre_{primera.id_aula}": "B103",
            f"nombre_{segunda.id_aula}": "B103",
        },
        follow_redirects=True,
    )

    assert "ya está en uso" in response.get_data(as_text=True)
    assert db.session.get(Aula, segunda.id_aula).nombre == "B103"


def test_elimina_aulas_duplicadas_vacias(client, app):
    locacion = _crear_locacion()
    _recrear_aula_sin_unique()
    con_datos = Aula(
        nombre="B103", id_locacion=locacion.id_locacion, capacidad=30
    )
    vacia = Aula(nombre="B103", id_locacion=locacion.id_locacion, capacidad=20)
    db.session.add_all([con_datos, vacia])
    db.session.commit()

    periodo = Periodo(nombre="2do cuatrimestre 2025", anio=2025, cuatrimestre=2)
    db.session.add(periodo)
    db.session.flush()
    db.session.add(
        Asignacion(
            id_aula=con_datos.id_aula,
            tipo_uso="grado",
            materia_codigo="X1001",
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=10,
            idPeriodo=periodo.idPeriodo,
        )
    )
    db.session.commit()

    response = client.post(
        "/diagnostico/aulas-duplicadas",
        data={
            "locacion": locacion.id_locacion,
            "nombre": "B103",
            "accion": "eliminar_vacias",
            "id_aula_conservar": con_datos.id_aula,
        },
        follow_redirects=True,
    )

    assert "eliminadas: 1" in response.get_data(as_text=True)
    assert db.session.get(Aula, con_datos.id_aula) is not None
    assert db.session.get(Aula, vacia.id_aula) is None


def test_pagina_horarios_duplicados_muestra_horarios(client, app):
    locacion = _crear_locacion()
    _recrear_horario_sin_unique()
    db.session.add_all(
        [
            HorarioLocacion(
                id_locacion=locacion.id_locacion,
                dia_semana=1,
                hora_apertura="08:00",
                hora_cierre="12:00",
            ),
            HorarioLocacion(
                id_locacion=locacion.id_locacion,
                dia_semana=1,
                hora_apertura="10:00",
                hora_cierre="18:00",
            ),
        ]
    )
    db.session.commit()

    response = client.get(
        "/diagnostico/horarios-duplicados"
        f"?locacion={locacion.id_locacion}&dia=1"
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "08:00" in html
    assert "10:00" in html


def test_pagina_aulas_duplicadas_muestra_aulas(client, app):
    locacion = _crear_locacion()
    _recrear_aula_sin_unique()
    primera = Aula(
        nombre="A101", id_locacion=locacion.id_locacion, capacidad=30
    )
    segunda = Aula(
        nombre="A101", id_locacion=locacion.id_locacion, capacidad=20
    )
    db.session.add_all([primera, segunda])
    db.session.commit()

    response = client.get(
        "/diagnostico/aulas-duplicadas"
        f"?locacion={locacion.id_locacion}&nombre=A101"
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "A101" in html
    assert "A101 (2)" in html


def test_resolver_duplicados_sin_parametros_redirige(client, app):
    assert client.get("/diagnostico/horarios-duplicados").status_code == 302
    assert client.get("/diagnostico/aulas-duplicadas").status_code == 302


def test_eliminar_aulas_vacias_conserva_las_que_tienen_datos(
    app, seed_data, asignacion_ejemplo
):
    locacion = seed_data["locaciones"][0]
    con_datos = db.session.get(Aula, asignacion_ejemplo.id_aula)
    vacia = Aula(
        nombre="Aula vacia",
        id_locacion=locacion.id_locacion,
        capacidad=20,
    )
    db.session.add(vacia)
    db.session.commit()

    eliminadas = _eliminar_aulas_vacias([con_datos, vacia], vacia.id_aula)

    assert eliminadas == 0
    assert db.session.get(Aula, con_datos.id_aula) is not None
    assert db.session.get(Aula, vacia.id_aula) is not None
