"""Tests de mejoras del formulario de asignaciones."""

from data.modelos import Asignacion, Docente, Periodo, db
from modulos.programacion.asignaciones import (
    _dias_virtuales_formulario,
    _errores_par_sesiones,
)


def _crear_docentes():
    principal = Docente(nombre="Docente Registrado")
    auxiliar = Docente(nombre="Auxiliar Registrado")
    db.session.add_all([principal, auxiliar])
    db.session.commit()
    return principal, auxiliar


def _payload(aula, periodo, **cambios):
    datos = {
        "tipo_uso": "grado",
        "materia_codigo": "B1234",
        "evento_codigo": "",
        "id_docente": "",
        "docente_responsable": "",
        "idPeriodo": str(periodo.idPeriodo),
        "fecha_inicio": "2025-08-04",
        "fecha_fin": "2025-11-28",
        "modalidad": "presencial",
        "id_aula": str(aula.id_aula),
        "dia_semana": "1",
        "hora_inicio": "14:00",
        "hora_fin": "16:00",
        "cantidad_asistentes": "25",
        "frecuencia_semanas": "1",
        "promociona": "SI",
        "nota": "8",
        "linkVirtual": "",
        "cupo": "",
        "auxiliar": "",
    }
    datos.update(cambios)
    return datos


def test_crea_varios_dias_y_vincula_docentes(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    principal, auxiliar = _crear_docentes()

    datos = _payload(
        aula,
        periodo,
        id_docente=str(principal.id_docente),
        id_auxiliar=str(auxiliar.id_docente),
        promociona="NO",
        nota="8",
    )
    datos.update(
        {
            "dia_semana_extra[]": ["2"],
            "hora_inicio_extra[]": ["16:00"],
            "hora_fin_extra[]": ["18:00"],
        }
    )

    response = client.post("/asignaciones/nueva", data=datos)

    assert response.status_code == 302
    creadas = Asignacion.query.order_by(Asignacion.dia_semana).all()
    assert len(creadas) == 2
    assert creadas[0].docente_responsable == "Docente Registrado"
    assert creadas[0].auxiliar == "Auxiliar Registrado"
    assert creadas[0].nota is None
    assert creadas[1].dia_semana == 2
    assert creadas[1].hora_inicio == "16:00"


def test_modalidad_virtual_quita_el_aula(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]

    response = client.post(
        "/asignaciones/nueva",
        data=_payload(
            aula,
            periodo,
            modalidad="virtual",
            id_aula=str(aula.id_aula),
            linkVirtual="https://meet.example.com/clase",
        ),
    )

    assert response.status_code == 302
    creada = Asignacion.query.one()
    assert creada.id_aula is None
    assert creada.modalidad == "virtual"


def test_presencial_sin_aula_muestra_error_y_conserva_datos(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]

    response = client.post(
        "/asignaciones/nueva",
        data=_payload(
            aula,
            periodo,
            id_aula="",
            docente_responsable="Docente Libre",
            materia_codigo="B1234",
        ),
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "requiere un aula" in html
    assert 'value="Docente Libre"' in html
    assert 'value="B1234"' in html


def test_aula_inexistente_muestra_error_y_conserva_datos(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]

    response = client.post(
        "/asignaciones/nueva",
        data=_payload(aula, periodo, id_aula="9999"),
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "no existe" in html
    assert 'value="B1234"' in html


def test_hibrida_guarda_dias_virtuales(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]

    response = client.post(
        "/asignaciones/nueva",
        data=_payload(
            aula,
            periodo,
            modalidad="hibrida",
            linkVirtual="https://meet.example.com/clase",
            dias_virtuales=["3", "1"],
        ),
    )

    assert response.status_code == 302
    creada = Asignacion.query.one()
    assert creada.modalidad == "hibrida"
    assert creada.dias_virtuales == "1,3"


def test_auxiliar_no_puede_ser_el_docente_principal(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    principal, _ = _crear_docentes()

    response = client.post(
        "/asignaciones/nueva",
        data=_payload(
            aula,
            periodo,
            id_docente=str(principal.id_docente),
            id_auxiliar=str(principal.id_docente),
        ),
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "no puede ser la misma persona" in html
    assert Asignacion.query.count() == 0


def test_dias_adicionales_superpuestos_se_rechazan(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]

    datos = _payload(aula, periodo)
    datos.update(
        {
            "dia_semana_extra[]": ["1"],
            "hora_inicio_extra[]": ["15:00"],
            "hora_fin_extra[]": ["17:00"],
        }
    )

    response = client.post("/asignaciones/nueva", data=datos)

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "se superponen en el aula" in html
    assert Asignacion.query.count() == 0


def test_formulario_periodos_usa_desplegable_de_anio(client, seed_data):
    html = client.get("/periodos").get_data(as_text=True)

    assert 'name="anio"' in html
    assert "<select" in html
    assert "2026" in html


def test_formulario_asignacion_permite_agregar_otro_dia(
    client, seed_data, carrera_materia_periodo
):
    html = client.get("/asignaciones/nueva").get_data(as_text=True)

    assert "Agregar otro día" in html
    assert "dias_virtuales" in html
    assert "id_auxiliar" in html


def test_fechas_de_periodo_coinciden_con_el_anio(client, seed_data):
    response = client.post(
        "/periodos",
        data={
            "anio": "2026",
            "tipo": "1",
            "fecha_inicio": "2027-03-03",
            "fecha_fin": "2026-06-30",
        },
    )

    assert response.status_code == 302
    assert Periodo.query.count() == 0


def _payload_con_extras(aula, periodo, extras):
    datos = _payload(aula, periodo)
    for campo, valores in extras.items():
        datos[campo] = valores
    return datos


def test_dias_virtuales_invalidos_se_ignoran(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    datos = _payload(
        aula,
        periodo,
        modalidad="hibrida",
        linkVirtual="https://meet.example.com/clase",
        dias_virtuales=["x", "2"],
    )

    response = client.post("/asignaciones/nueva", data=datos)

    assert response.status_code == 302
    assert Asignacion.query.one().dias_virtuales == "2"


def test_fila_extra_vacia_se_ignora(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    datos = _payload_con_extras(
        aula,
        periodo,
        {
            "dia_semana_extra[]": [""],
            "hora_inicio_extra[]": [""],
            "hora_fin_extra[]": [""],
        },
    )

    response = client.post("/asignaciones/nueva", data=datos)

    assert response.status_code == 302
    assert Asignacion.query.count() == 1


def test_fila_extra_incompleta_se_rechaza(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    datos = _payload_con_extras(
        aula,
        periodo,
        {
            "dia_semana_extra[]": ["2"],
            "hora_inicio_extra[]": [""],
            "hora_fin_extra[]": [""],
        },
    )

    response = client.post("/asignaciones/nueva", data=datos)

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "completá día" in html


def test_fila_extra_con_dia_invalido_se_rechaza(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    datos = _payload_con_extras(
        aula,
        periodo,
        {
            "dia_semana_extra[]": ["x"],
            "hora_inicio_extra[]": ["16:00"],
            "hora_fin_extra[]": ["18:00"],
        },
    )

    response = client.post("/asignaciones/nueva", data=datos)

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "el día no es válido" in html


def test_fila_extra_con_dia_fuera_de_rango_se_rechaza(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    datos = _payload_con_extras(
        aula,
        periodo,
        {
            "dia_semana_extra[]": ["8"],
            "hora_inicio_extra[]": ["16:00"],
            "hora_fin_extra[]": ["18:00"],
        },
    )

    response = client.post("/asignaciones/nueva", data=datos)

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "debe estar entre 1 y 7" in html


def test_fila_extra_con_horario_invertido_se_rechaza(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    datos = _payload_con_extras(
        aula,
        periodo,
        {
            "dia_semana_extra[]": ["2"],
            "hora_inicio_extra[]": ["18:00"],
            "hora_fin_extra[]": ["16:00"],
        },
    )

    response = client.post("/asignaciones/nueva", data=datos)

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "debe ser posterior" in html


def test_dos_dias_mismo_dia_sin_superponerse_se_crean(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    datos = _payload_con_extras(
        aula,
        periodo,
        {
            "dia_semana_extra[]": ["1"],
            "hora_inicio_extra[]": ["16:00"],
            "hora_fin_extra[]": ["18:00"],
        },
    )

    response = client.post("/asignaciones/nueva", data=datos)

    assert response.status_code == 302
    assert Asignacion.query.count() == 2


def test_docente_superpuesto_en_dias_adicionales_se_rechaza(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    docente, _ = _crear_docentes()
    datos = _payload_con_extras(
        aula,
        periodo,
        {
            "id_docente": str(docente.id_docente),
            "dia_semana_extra[]": ["1"],
            "hora_inicio_extra[]": ["15:00"],
            "hora_fin_extra[]": ["17:00"],
        },
    )

    response = client.post("/asignaciones/nueva", data=datos)

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "docente tiene dos sesiones" in html
    assert Asignacion.query.count() == 0


def test_docente_inexistente_se_rechaza(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]

    response = client.post(
        "/asignaciones/nueva",
        data=_payload(aula, periodo, id_docente="9999"),
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "docente seleccionado no existe" in html


def test_auxiliar_inexistente_se_rechaza(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]

    response = client.post(
        "/asignaciones/nueva",
        data=_payload(aula, periodo, id_auxiliar="9999"),
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "auxiliar seleccionado no existe" in html


def test_asignacion_sin_periodo_se_rechaza(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]

    response = client.post(
        "/asignaciones/nueva",
        data=_payload(aula, periodo, idPeriodo=""),
    )

    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "seleccionar un período" in html


def test_funciones_de_logica_ignoran_aula_nula(app):
    from modulos.programacion.logica import (
        verificar_capacidad,
        verificar_disponibilidad,
        verificar_horario_locacion,
        verificar_posgrado,
    )

    assert verificar_disponibilidad(None, 1, "10:00", "12:00")["ok"] is False
    assert verificar_horario_locacion(None, 1, "10:00", "12:00")["ok"] is False
    assert verificar_capacidad(None, 10)["advertencia"] is False
    assert verificar_posgrado(None, "grado")["advertencia"] is False


def test_editar_asignacion_agrega_dia_adicional(client, asignacion_ejemplo):
    asignacion = asignacion_ejemplo
    datos = {
        "tipo_uso": "grado",
        "materia_codigo": asignacion.materia_codigo,
        "evento_codigo": "",
        "id_docente": "",
        "docente_responsable": "Dr. Test",
        "idPeriodo": str(asignacion.idPeriodo),
        "fecha_inicio": "2025-08-04",
        "fecha_fin": "2025-11-28",
        "modalidad": "presencial",
        "id_aula": str(asignacion.id_aula),
        "dia_semana": "1",
        "hora_inicio": "10:00",
        "hora_fin": "12:00",
        "cantidad_asistentes": "30",
        "frecuencia_semanas": "1",
        "promociona": "",
        "nota": "",
        "linkVirtual": "",
        "cupo": "40",
        "auxiliar": "",
        "dia_semana_extra[]": ["2"],
        "hora_inicio_extra[]": ["14:00"],
        "hora_fin_extra[]": ["16:00"],
    }

    response = client.post(
        f"/asignaciones/{asignacion.id_asignacion}/editar", data=datos
    )

    assert response.status_code == 302
    assert Asignacion.query.count() == 2
    extra = Asignacion.query.filter_by(dia_semana=2).one()
    assert extra.hora_inicio == "14:00"


def test_dias_virtuales_fuera_de_rango_se_ignoran(app):
    datos = {"dias_virtuales": ["0", "8", "3"]}

    with app.test_request_context("/", method="POST", data=datos):
        resultado = _dias_virtuales_formulario("hibrida")

    assert resultado == "3"


def test_sesiones_superpuestas_en_aulas_distintas_no_chocan():
    primera = {
        "dia_semana": 1,
        "hora_inicio": "10:00",
        "hora_fin": "12:00",
        "modalidad": "presencial",
        "id_aula": 1,
        "id_docente": None,
    }
    segunda = {**primera, "id_aula": 2}

    assert _errores_par_sesiones(primera, segunda) == []
