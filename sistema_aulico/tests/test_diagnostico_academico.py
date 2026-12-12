"""Pruebas del diagnostico de datos academicos."""

from datetime import date

from data.modelos import Asignacion, Docente, Materia, db
from modulos.programacion import diagnostico


def test_diagnostico_muestra_datos_academicos_invalidos(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]
    valida = carrera_materia_periodo["materia"]
    valida.anioPlan = 1
    valida.idPeriodoDictado = periodo.idPeriodo
    db.session.add_all(
        [
            Materia(
                codigoSiu="BAD",
                nombre="Materia con código inválido",
                idCarrera=carrera.idCarrera,
                modalidad="presencial",
            ),
            Materia(
                codigoSiu=None,
                nombre="Materia sin código",
                idCarrera=carrera.idCarrera,
                modalidad="presencial",
            ),
            Docente(
                nombre="Ana",
                legajo="L-1",
                email="correo",
                telefono="123",
            ),
            Docente(
                nombre="Juan Pérez",
                legajo="12345",
                email="juan@unrn.edu.ar",
                telefono="+54 9 294 462-3333",
            ),
        ]
    )
    db.session.add(
        Asignacion(
            tipo_uso="grado",
            materia_codigo="BAD",
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2026, 3, 2),
            fecha_fin=date(2026, 6, 30),
            cantidad_asistentes=20,
            idPeriodo=periodo.idPeriodo,
        )
    )
    db.session.commit()

    html = client.get("/diagnostico").get_data(as_text=True)

    for texto in (
        "Datos académicos para revisar",
        "código fuera de formato",
        "sin año de plan",
        "sin período de dictado",
        "nombre incompleto",
        "legajo fuera de formato",
        "email inválido",
        "teléfono inválido",
        "sin código",
        "sin carrera",
        "Normalizar datos seguros",
    ):
        assert texto in html


def test_normaliza_datos_academicos_seguros(
    client, app, carrera_materia_periodo
):
    carrera = carrera_materia_periodo["carrera"]
    materia = Materia(
        codigoSiu=" inf301 ",
        nombre="  Materia   con   espacios ",
        idCarrera=carrera.idCarrera,
        modalidad="presencial",
    )
    docente = Docente(
        nombre="  Juan   Pérez ",
        email=" JUAN@UNRN.EDU.AR ",
        telefono="  +54 9 294 462-3333 ",
        legajo=" 12345 ",
    )
    db.session.add_all([materia, docente])
    db.session.commit()

    response = client.post(
        "/diagnostico/normalizar-academico", follow_redirects=True
    )

    assert "normalizados" in response.get_data(as_text=True)
    assert materia.codigoSiu == "INF301"
    assert materia.nombre == "Materia con espacios"
    assert docente.nombre == "Juan Pérez"
    assert docente.email == "juan@unrn.edu.ar"
    assert docente.telefono == "+54 9 294 462-3333"
    assert docente.legajo == "12345"

    client.post("/diagnostico/normalizar-academico", follow_redirects=True)


def test_normalizacion_cancelada_sin_respaldo(client, app, monkeypatch):
    monkeypatch.setattr(
        diagnostico, "_respaldar_diagnostico", lambda motivo: False
    )

    response = client.post(
        "/diagnostico/normalizar-academico", follow_redirects=True
    )

    assert "se canceló" in response.get_data(as_text=True)
