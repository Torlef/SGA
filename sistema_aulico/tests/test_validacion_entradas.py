"""Tests de validacion de horas, fechas y datos mal formados."""

from datetime import date

import pytest

from core.utilidades import normalizar_hora
from data.modelos import Asignacion, ExcepcionAsignacion, db
from modulos.programacion.validacion import _errores_fechas_periodo


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("08:30", "08:30"),
        ("8:30", "08:30"),
        (" 23:59 ", "23:59"),
        ("00:00", "00:00"),
        ("24:00", None),
        ("25:00", None),
        ("10:60", None),
        ("abc", None),
        ("", None),
        ("10", None),
        (None, None),
        (830, None),
    ],
)
def test_normalizar_hora(texto, esperado):
    assert normalizar_hora(texto) == esperado


def _periodo_con_fechas(carrera_materia_periodo):
    periodo = carrera_materia_periodo["periodo"]
    periodo.fecha_inicio = date(2026, 3, 2)
    periodo.fecha_fin = date(2026, 7, 31)
    db.session.commit()
    return periodo


def _datos(periodo, **cambios):
    datos = {
        "tipo_uso": "grado",
        "materia_codigo": "B1234",
        "modalidad": "virtual",
        "dia_semana": "1",
        "hora_inicio": "08:00",
        "hora_fin": "10:00",
        "fecha_inicio": "2026-03-02",
        "fecha_fin": "2026-06-30",
        "cantidad_asistentes": "20",
        "idPeriodo": str(periodo.idPeriodo),
    }
    datos.update(cambios)
    return datos


@pytest.fixture
def periodo(app, carrera_materia_periodo):
    return _periodo_con_fechas(carrera_materia_periodo)


def test_alta_valida_se_guarda(client, periodo):
    respuesta = client.post("/asignaciones/nueva", data=_datos(periodo))

    assert respuesta.status_code == 302
    assert Asignacion.query.count() == 1


def test_hora_sin_cero_se_guarda_normalizada(client, periodo):
    datos = _datos(periodo, hora_inicio="9:00", hora_fin="10:30")

    respuesta = client.post("/asignaciones/nueva", data=datos)

    assert respuesta.status_code == 302
    asignacion = Asignacion.query.one()
    assert (asignacion.hora_inicio, asignacion.hora_fin) == ("09:00", "10:30")


@pytest.mark.parametrize(
    "cambios",
    [
        {"hora_inicio": "abc", "hora_fin": "zzz"},
        {"hora_inicio": "25:00", "hora_fin": "26:99"},
        {"hora_inicio": "08:00", "hora_fin": ""},
        {"hora_inicio": "10:00", "hora_fin": "09:00"},
        {"hora_inicio": "9:00", "hora_fin": "09:00"},
    ],
)
def test_horas_invalidas_no_se_guardan(client, periodo, cambios):
    respuesta = client.post(
        "/asignaciones/nueva", data=_datos(periodo, **cambios)
    )

    assert respuesta.status_code == 200
    assert Asignacion.query.count() == 0


@pytest.mark.parametrize("modalidad", ["virtual", "presencial"])
def test_hora_basura_no_da_error_500(client, periodo, modalidad):
    datos = _datos(periodo, modalidad=modalidad, hora_inicio="abc")

    respuesta = client.post("/asignaciones/nueva", data=datos)

    assert respuesta.status_code == 200
    assert Asignacion.query.count() == 0


@pytest.mark.parametrize(
    "cambios",
    [
        {"dia_semana": "abc"},
        {"dia_semana": ""},
        {"cantidad_asistentes": "x"},
        {"cantidad_asistentes": ""},
        {"fecha_inicio": "31/12/2026"},
        {"fecha_fin": ""},
        {"id_aula": "x"},
        {"id_docente": "x"},
        {"id_auxiliar": "x"},
        {"idPeriodo": "x"},
        {"frecuencia_semanas": "x"},
    ],
)
def test_datos_mal_formados_no_dan_error_500(client, periodo, cambios):
    respuesta = client.post(
        "/asignaciones/nueva", data=_datos(periodo, **cambios)
    )

    assert respuesta.status_code == 200
    assert Asignacion.query.count() == 0


def test_dato_mal_formado_muestra_mensaje(client, periodo):
    respuesta = client.post(
        "/asignaciones/nueva", data=_datos(periodo, dia_semana="abc")
    )

    assert "día de la semana" in respuesta.get_data(as_text=True)


def test_dia_adicional_con_hora_invalida_no_se_guarda(client, periodo):
    datos = _datos(periodo)
    datos["dia_semana_extra[]"] = "1"
    datos["hora_inicio_extra[]"] = "abc"
    datos["hora_fin_extra[]"] = "zzz"

    respuesta = client.post("/asignaciones/nueva", data=datos)

    assert respuesta.status_code == 200
    assert Asignacion.query.count() == 0


def test_dia_adicional_valido_normaliza_horas(client, periodo):
    datos = _datos(periodo)
    datos["dia_semana_extra[]"] = "3"
    datos["hora_inicio_extra[]"] = "9:00"
    datos["hora_fin_extra[]"] = "11:00"

    respuesta = client.post("/asignaciones/nueva", data=datos)

    assert respuesta.status_code == 302
    extra = Asignacion.query.filter_by(dia_semana=3).one()
    assert (extra.hora_inicio, extra.hora_fin) == ("09:00", "11:00")


def test_equipamiento_con_id_invalido_no_da_error_500(client, periodo):
    datos = _datos(periodo)
    datos["equip_req_id[]"] = "x"
    datos["equip_req_cantidad[]"] = "1"

    respuesta = client.post("/asignaciones/nueva", data=datos)

    assert respuesta.status_code == 200
    assert Asignacion.query.count() == 0


@pytest.mark.parametrize(
    "cambios",
    [
        {"fecha_inicio": "2026-02-01"},
        {"fecha_fin": "2026-08-15"},
        {"fecha_inicio": "2030-03-02", "fecha_fin": "2030-06-30"},
    ],
)
def test_fechas_fuera_del_periodo_se_rechazan(client, periodo, cambios):
    respuesta = client.post(
        "/asignaciones/nueva", data=_datos(periodo, **cambios)
    )

    assert respuesta.status_code == 200
    assert "dentro del período" in respuesta.get_data(as_text=True)
    assert Asignacion.query.count() == 0


def test_fechas_en_los_bordes_del_periodo_se_aceptan(client, periodo):
    datos = _datos(periodo, fecha_inicio="2026-03-02", fecha_fin="2026-07-31")

    respuesta = client.post("/asignaciones/nueva", data=datos)

    assert respuesta.status_code == 302


def test_evento_puede_estar_fuera_del_periodo(client, periodo):
    datos = _datos(
        periodo,
        tipo_uso="evento",
        evento_codigo="JORN",
        materia_codigo="",
        fecha_inicio="2026-12-01",
        fecha_fin="2026-12-01",
    )

    respuesta = client.post("/asignaciones/nueva", data=datos)

    assert respuesta.status_code == 302


def test_periodo_sin_fechas_no_restringe(client, carrera_materia_periodo):
    periodo = carrera_materia_periodo["periodo"]
    periodo.fecha_inicio = None
    periodo.fecha_fin = None
    db.session.commit()
    datos = _datos(periodo, fecha_inicio="2030-03-02", fecha_fin="2030-06-30")

    respuesta = client.post("/asignaciones/nueva", data=datos)

    assert respuesta.status_code == 302


def test_edicion_con_dato_mal_formado_no_da_error_500(client, periodo):
    client.post("/asignaciones/nueva", data=_datos(periodo))
    asignacion = Asignacion.query.one()

    respuesta = client.post(
        f"/asignaciones/{asignacion.id_asignacion}/editar",
        data=_datos(periodo, dia_semana="abc"),
    )

    assert respuesta.status_code == 200
    db.session.expire_all()
    assert db.session.get(Asignacion, asignacion.id_asignacion).dia_semana == 1


def test_edicion_con_hora_invalida_no_modifica(client, periodo):
    client.post("/asignaciones/nueva", data=_datos(periodo))
    asignacion = Asignacion.query.one()

    respuesta = client.post(
        f"/asignaciones/{asignacion.id_asignacion}/editar",
        data=_datos(periodo, hora_inicio="abc"),
    )

    assert respuesta.status_code == 200
    db.session.expire_all()
    guardada = db.session.get(Asignacion, asignacion.id_asignacion)
    assert guardada.hora_inicio == "08:00"


def test_excepcion_con_hora_invalida_se_rechaza(client, periodo):
    client.post("/asignaciones/nueva", data=_datos(periodo))
    asignacion = Asignacion.query.one()

    respuesta = client.post(
        f"/asignaciones/{asignacion.id_asignacion}/excepciones",
        data={
            "fecha": "2026-03-09",
            "tipo": "reubicada",
            "hora_inicio": "abc",
            "hora_fin": "zzz",
        },
    )

    assert respuesta.status_code == 302
    assert ExcepcionAsignacion.query.count() == 0


def test_excepcion_con_hora_sin_cero_se_normaliza(client, periodo):
    client.post("/asignaciones/nueva", data=_datos(periodo))
    asignacion = Asignacion.query.one()

    client.post(
        f"/asignaciones/{asignacion.id_asignacion}/excepciones",
        data={
            "fecha": "2026-03-09",
            "tipo": "reubicada",
            "hora_inicio": "9:00",
            "hora_fin": "11:00",
        },
    )

    excepcion = ExcepcionAsignacion.query.one()
    assert (excepcion.hora_inicio, excepcion.hora_fin) == ("09:00", "11:00")


def test_sesiones_multiples_con_hora_invalida_se_rechazan(client, periodo):
    datos = {
        "tipo_uso": "grado",
        "materia_codigo": "B1234",
        "idPeriodo": str(periodo.idPeriodo),
        "cantidad_asistentes": "20",
        "dia_semana[]": ["1"],
        "hora_inicio[]": ["abc"],
        "hora_fin[]": ["zzz"],
        "modalidad[]": ["virtual"],
        "id_aula[]": [""],
        "frecuencia_semanas[]": ["1"],
        "fecha_inicio[]": ["2026-03-02"],
        "fecha_fin[]": ["2026-06-30"],
        "linkVirtual[]": [""],
    }

    respuesta = client.post("/asignaciones/nueva-multiple", data=datos)

    assert respuesta.status_code == 200
    assert Asignacion.query.count() == 0


def test_sesiones_multiples_con_docente_invalido_no_dan_500(client, periodo):
    datos = {
        "tipo_uso": "grado",
        "idPeriodo": str(periodo.idPeriodo),
        "cantidad_asistentes": "20",
        "id_docente": "x",
        "dia_semana[]": ["1"],
        "hora_inicio[]": ["08:00"],
        "hora_fin[]": ["10:00"],
        "modalidad[]": ["virtual"],
        "id_aula[]": [""],
        "frecuencia_semanas[]": ["1"],
        "fecha_inicio[]": ["2026-03-02"],
        "fecha_fin[]": ["2026-06-30"],
        "linkVirtual[]": [""],
    }

    respuesta = client.post("/asignaciones/nueva-multiple", data=datos)

    assert respuesta.status_code == 200
    assert Asignacion.query.count() == 0


def test_sesiones_multiples_fuera_del_periodo_se_rechazan(client, periodo):
    datos = {
        "tipo_uso": "grado",
        "materia_codigo": "B1234",
        "idPeriodo": str(periodo.idPeriodo),
        "cantidad_asistentes": "20",
        "dia_semana[]": ["1"],
        "hora_inicio[]": ["08:00"],
        "hora_fin[]": ["10:00"],
        "modalidad[]": ["virtual"],
        "id_aula[]": [""],
        "frecuencia_semanas[]": ["1"],
        "fecha_inicio[]": ["2030-03-02"],
        "fecha_fin[]": ["2030-06-30"],
        "linkVirtual[]": [""],
    }

    respuesta = client.post("/asignaciones/nueva-multiple", data=datos)

    assert respuesta.status_code == 200
    assert Asignacion.query.count() == 0


def test_hora_basura_en_aula_presencial_no_da_error_500(
    client, periodo, aula_con_equipamiento
):
    datos = _datos(
        periodo,
        modalidad="presencial",
        id_aula=str(aula_con_equipamiento["aula"].id_aula),
        hora_inicio="abc",
        hora_fin="zzz",
    )

    respuesta = client.post("/asignaciones/nueva", data=datos)

    assert respuesta.status_code == 200
    assert "formato HH:MM" in respuesta.get_data(as_text=True)
    assert Asignacion.query.count() == 0


def test_fechas_periodo_sin_fechas_de_asignacion(periodo):
    datos = {
        "tipo_uso": "grado",
        "fecha_inicio": None,
        "fecha_fin": None,
    }

    assert _errores_fechas_periodo(datos, periodo) == []
