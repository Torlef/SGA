"""Tests de nombres automaticos y validacion de periodos."""

from datetime import date

from data.modelos import Periodo, db
from modulos.academico import periodos


def test_nombre_periodo_generado():
    assert periodos._nombre_periodo(2025, 0) == "Anual 2025"
    assert periodos._nombre_periodo(2025, 1) == "1er cuatrimestre 2025"
    assert periodos._nombre_periodo(2025, 2) == "2do cuatrimestre 2025"


def test_nombre_periodo_invalido():
    assert periodos._nombre_periodo(None, 1) == ""
    assert periodos._nombre_periodo(2025, 3) == ""


def test_tipo_periodo_acepta_tipo_y_cuatrimestre(app):
    with app.test_request_context(
        "/periodos", method="POST", data={"tipo": "2"}
    ):
        assert periodos._tipo_periodo() == 2
    with app.test_request_context(
        "/periodos", method="POST", data={"cuatrimestre": "1"}
    ):
        assert periodos._tipo_periodo() == 1
    with app.test_request_context(
        "/periodos", method="POST", data={"tipo": "x"}
    ):
        assert periodos._tipo_periodo() == -1
    with app.test_request_context("/periodos", method="POST", data={}):
        assert periodos._tipo_periodo() is None


def test_error_periodo_rechaza_duplicado_por_anio_y_tipo(app):
    db.session.add(
        Periodo(nombre="2do cuatrimestre 2026", anio=2026, cuatrimestre=2)
    )
    db.session.commit()
    datos = {
        "nombre": "2do cuatrimestre 2026",
        "anio": 2026,
        "cuatrimestre": 2,
        "fecha_inicio": date(2026, 7, 1),
        "fecha_fin": date(2026, 12, 31),
    }

    assert "año y tipo" in periodos._error_periodo(datos)


def test_error_periodo_rechaza_nombre_de_otro_anio(app):
    db.session.add(Periodo(nombre="Anual 2026", anio=2024, cuatrimestre=1))
    db.session.commit()
    datos = {
        "nombre": "Anual 2026",
        "anio": 2026,
        "cuatrimestre": 0,
        "fecha_inicio": date(2026, 1, 1),
        "fecha_fin": date(2026, 12, 31),
    }

    assert "nombre" in periodos._error_periodo(datos)


def test_error_periodo_rechaza_anio_anterior_a_2026(app):
    datos = {
        "nombre": "Anual 2025",
        "anio": 2025,
        "cuatrimestre": 0,
        "fecha_inicio": date(2025, 1, 1),
        "fecha_fin": date(2025, 12, 31),
    }

    assert "2026 o posterior" in periodos._error_periodo(datos)


def test_error_periodo_rechaza_fechas_de_otro_anio(app):
    datos = {
        "nombre": "1er cuatrimestre 2026",
        "anio": 2026,
        "cuatrimestre": 1,
        "fecha_inicio": date(2027, 3, 3),
        "fecha_fin": date(2027, 6, 30),
    }

    assert "fecha de inicio" in periodos._error_periodo(datos)


def test_error_periodo_rechaza_fin_de_otro_anio(app):
    datos = {
        "nombre": "1er cuatrimestre 2026",
        "anio": 2026,
        "cuatrimestre": 1,
        "fecha_inicio": date(2026, 3, 3),
        "fecha_fin": date(2030, 6, 30),
    }

    assert "fecha de fin" in periodos._error_periodo(datos)


def test_fechas_cuatrimestre_anual():
    inicio, fin = periodos._fechas_cuatrimestre(2025, 0)

    assert inicio == date(2025, 1, 1)
    assert fin == date(2025, 12, 31)


def test_periodos_ui_usa_tipo_y_nombre_generado(client):
    html = client.get("/periodos").get_data(as_text=True)

    assert 'name="tipo"' in html
    assert "Anual" in html
    assert "1er cuatrimestre" in html
    assert "2do cuatrimestre" in html
    assert 'name="nombre"' not in html


def test_periodos_ui_preselecciona_anio_sugerido(client):
    html = client.get("/periodos?anio=2028").get_data(as_text=True)

    assert '<option value="2028" selected>' in html


def test_nuevo_periodo_tipo_invalido(client, app):
    response = client.post(
        "/periodos",
        data={
            "anio": "2026",
            "tipo": "3",
            "fecha_inicio": "2026-01-01",
            "fecha_fin": "2026-12-31",
        },
    )

    assert response.status_code == 302
    assert Periodo.query.count() == 0


def test_nuevo_periodo_duplicado(client, app):
    db.session.add(
        Periodo(nombre="1er cuatrimestre 2026", anio=2026, cuatrimestre=1)
    )
    db.session.commit()

    response = client.post(
        "/periodos",
        data={
            "anio": "2026",
            "tipo": "1",
            "fecha_inicio": "2026-01-01",
            "fecha_fin": "2026-06-30",
        },
    )

    assert response.status_code == 302
    assert Periodo.query.count() == 1


def test_nuevo_periodo_anio_invalido_no_da_500(client, app):
    response = client.post(
        "/periodos",
        data={
            "anio": "abc",
            "tipo": "1",
            "fecha_inicio": "2026-01-01",
            "fecha_fin": "2026-06-30",
        },
    )

    assert response.status_code == 302
    assert Periodo.query.count() == 0


def test_nuevo_periodo_fecha_invalida_no_da_500(client, app):
    response = client.post(
        "/periodos",
        data={
            "anio": "2026",
            "tipo": "1",
            "fecha_inicio": "31/12/2026",
            "fecha_fin": "2026-06-30",
        },
    )

    assert response.status_code == 302
    assert Periodo.query.count() == 0
