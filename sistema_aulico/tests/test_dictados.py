"""Pruebas de dictados de materia y su vínculo con asignaciones."""

from datetime import date

from data.modelos import (
    Asignacion,
    DictadoMateria,
    Docente,
    db,
)
from modulos.academico.dictados import (
    _aplicar_propagacion,
    _error_dictado,
    _vincular_dictado,
)


def _docente(nombre="Juan Pérez", legajo="12345"):
    docente = Docente(nombre=nombre, legajo=legajo)
    db.session.add(docente)
    db.session.commit()
    return docente


def _dictado(materia, periodo, docente=None, comision="A"):
    dictado = DictadoMateria(
        idMateria=materia.idMateria,
        idPeriodo=periodo.idPeriodo,
        id_docente=docente.id_docente if docente else None,
        comision=comision,
        cupo=30,
        modalidad="presencial",
    )
    db.session.add(dictado)
    db.session.commit()
    return dictado


def _datos_dictado(materia, periodo, docente, **cambios):
    datos = {
        "idMateria": str(materia.idMateria),
        "idPeriodo": str(periodo.idPeriodo),
        "id_docente": str(docente.id_docente),
        "comision": "A",
        "cupo": "30",
        "modalidad": "presencial",
        "activo": "on",
    }
    datos.update(cambios)
    return datos


def test_crea_y_lista_dictado(client, app, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    docente = _docente()

    response = client.post(
        "/dictados/nuevo",
        data=_datos_dictado(materia, periodo, docente),
        follow_redirects=True,
    )

    assert response.status_code == 200
    dictado = DictadoMateria.query.one()
    assert dictado.idMateria == materia.idMateria
    assert dictado.idPeriodo == periodo.idPeriodo
    assert dictado.id_docente == docente.id_docente
    assert "Dictados" in response.get_data(as_text=True)
    assert "Comisión" in response.get_data(as_text=True)


def test_rechaza_dictado_duplicado(client, app, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    docente = _docente()
    _dictado(materia, periodo, docente)

    response = client.post(
        "/dictados/nuevo",
        data=_datos_dictado(materia, periodo, docente),
    )

    assert response.status_code == 200
    assert "Ya existe un dictado" in response.get_data(as_text=True)
    assert DictadoMateria.query.count() == 1


def test_edita_dictado_y_propaga_datos(client, app, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    docente = _docente()
    otro = _docente("Ana Gómez", "54321")
    dictado = _dictado(materia, periodo, docente)
    asignacion = Asignacion(
        tipo_uso="grado",
        materia_codigo=materia.codigoSiu,
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=date(2026, 3, 2),
        fecha_fin=date(2026, 6, 30),
        cantidad_asistentes=20,
        idMateria=materia.idMateria,
        idCarrera=materia.idCarrera,
        idPeriodo=periodo.idPeriodo,
        idDictado=dictado.idDictado,
    )
    db.session.add(asignacion)
    db.session.commit()

    response = client.post(
        f"/dictados/{dictado.idDictado}/editar",
        data={
            "idMateria": str(materia.idMateria),
            "idPeriodo": str(periodo.idPeriodo),
            "id_docente": str(otro.id_docente),
            "comision": "A",
            "cupo": "45",
            "modalidad": "hibrida",
            "activo": "on",
            "propagar_docente": "on",
            "propagar_cupo": "on",
            "propagar_modalidad": "on",
        },
    )

    assert response.status_code == 302
    db.session.refresh(dictado)
    db.session.refresh(asignacion)
    assert dictado.id_docente == otro.id_docente
    assert asignacion.id_docente == otro.id_docente
    assert asignacion.cupo == 45
    assert asignacion.modalidad == "hibrida"


def test_elimina_dictado_vacio_y_bloquea_con_clases(
    client, app, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    dictado = _dictado(materia, periodo)
    response = client.post(f"/dictados/{dictado.idDictado}/eliminar")
    assert response.status_code == 302
    assert DictadoMateria.query.count() == 0

    dictado = _dictado(materia, periodo, comision="B")
    db.session.add(
        Asignacion(
            tipo_uso="grado",
            materia_codigo=materia.codigoSiu,
            dia_semana=2,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2026, 3, 2),
            fecha_fin=date(2026, 6, 30),
            cantidad_asistentes=20,
            idMateria=materia.idMateria,
            idPeriodo=periodo.idPeriodo,
            idDictado=dictado.idDictado,
        )
    )
    db.session.commit()
    response = client.post(
        f"/dictados/{dictado.idDictado}/eliminar", follow_redirects=True
    )
    assert "No se puede eliminar" in response.get_data(as_text=True)


def test_asignacion_crea_y_reutiliza_dictado(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    datos = {
        "tipo_uso": "grado",
        "materia_codigo": materia.codigoSiu,
        "idPeriodo": str(periodo.idPeriodo),
        "fecha_inicio": "2026-03-02",
        "fecha_fin": "2026-06-30",
        "modalidad": "presencial",
        "id_aula": str(aula.id_aula),
        "dia_semana": "1",
        "hora_inicio": "10:00",
        "hora_fin": "12:00",
        "cantidad_asistentes": "20",
        "frecuencia_semanas": "1",
        "tipoComision": "Teórico",
    }

    client.post("/asignaciones/nueva", data=datos)
    client.post("/asignaciones/nueva", data={**datos, "dia_semana": "2"})

    asignaciones = Asignacion.query.all()
    assert len(asignaciones) == 2
    assert {a.idDictado for a in asignaciones} == {
        DictadoMateria.query.one().idDictado
    }
    assert DictadoMateria.query.one().comision == "Teórico"


def test_asignacion_usa_dictado_con_comision_existente(
    client, app, carrera_materia_periodo, aula_con_equipamiento
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    docente = _docente()
    dictado = _dictado(materia, periodo, docente, comision="A")

    client.post(
        "/asignaciones/nueva",
        data={
            "tipo_uso": "grado",
            "materia_codigo": materia.codigoSiu,
            "idPeriodo": str(periodo.idPeriodo),
            "fecha_inicio": "2026-03-02",
            "fecha_fin": "2026-06-30",
            "modalidad": "presencial",
            "id_aula": str(aula.id_aula),
            "dia_semana": "1",
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "cantidad_asistentes": "20",
            "frecuencia_semanas": "1",
            "tipoComision": "A",
        },
    )

    asignacion = Asignacion.query.one()
    assert asignacion.idDictado == dictado.idDictado


def test_dictado_to_dict_y_errores_de_formulario(
    client, app, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    dictado = _dictado(materia, periodo)
    datos = dictado.to_dict()
    assert datos["comision"] == "A"
    assert datos["materiaNombre"] == materia.nombre
    assert "DictadoMateria" in repr(dictado)

    response = client.post(
        "/dictados/nuevo",
        data={
            "idMateria": "",
            "idPeriodo": "",
            "comision": "A",
            "modalidad": "invalida",
        },
    )
    assert "seleccionar una materia" in response.get_data(as_text=True)


def test_formulario_dictado_muestra_filtros_por_carrera(
    client, app, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    dictado = _dictado(materia, periodo)
    _docente()

    formulario = client.get("/dictados/nuevo").get_data(as_text=True)
    assert 'data-id-carrera="' in formulario
    assert 'data-carreras="' in formulario
    assert 'id="aviso-docente-dictado"' in formulario
    assert 'id="aviso-auxiliar-dictado"' in formulario
    assert 'list="dictado-comisiones"' in formulario
    assert "filtrarDocentesDictado" in formulario
    assert (
        client.get(f"/dictados/{dictado.idDictado}/editar").status_code == 200
    )


def test_listado_dictados_filtra_por_materia_y_periodo(
    client, app, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    dictado = _dictado(materia, periodo)

    html = client.get(
        f"/dictados?materia={materia.idMateria}"
        f"&periodo={periodo.idPeriodo}&activo=1"
    ).get_data(as_text=True)
    assert dictado.comision in html
    assert client.get("/dictados?activo=0").status_code == 200

    response = client.post(
        f"/dictados/{dictado.idDictado}/editar",
        data={
            "idMateria": str(materia.idMateria),
            "idPeriodo": "",
            "comision": "A",
            "modalidad": "presencial",
        },
    )
    assert "seleccionar un período" in response.get_data(as_text=True)


def test_errores_especificos_de_dictado(app, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    docente = _docente()
    base = {
        "idMateria": materia.idMateria,
        "idPeriodo": periodo.idPeriodo,
        "id_docente": docente.id_docente,
        "id_auxiliar": None,
        "comision": "A",
        "cupo": 30,
        "modalidad": "presencial",
    }
    assert "período" in _error_dictado({**base, "idPeriodo": None})
    assert "modalidad" in _error_dictado({**base, "modalidad": "invalida"})
    assert "cupo" in _error_dictado({**base, "cupo": 0})
    assert "docente" in _error_dictado({**base, "id_docente": 9999})
    assert "auxiliar" in _error_dictado({**base, "id_auxiliar": 9999})
    assert "misma persona" in _error_dictado(
        {**base, "id_auxiliar": docente.id_docente}
    )


def test_vincular_dictado_completa_valores_faltantes(
    app, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    docente = _docente()
    dictado = _dictado(materia, periodo, comision="Teórico")
    dictado.id_docente = None
    dictado.cupo = None
    db.session.commit()
    asignacion = Asignacion(
        tipo_uso="grado",
        materia_codigo=materia.codigoSiu,
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=date(2026, 3, 2),
        fecha_fin=date(2026, 6, 30),
        cantidad_asistentes=20,
        idMateria=materia.idMateria,
        idPeriodo=periodo.idPeriodo,
        id_docente=docente.id_docente,
        cupo=40,
        tipoComision="Teórico",
    )

    _vincular_dictado(asignacion)

    assert asignacion.idDictado == dictado.idDictado
    assert dictado.id_docente == docente.id_docente
    assert dictado.cupo == 40


def test_propagacion_sin_flags_no_modifica_la_clase(
    app, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    docente = _docente()
    dictado = _dictado(materia, periodo, docente)
    asignacion = Asignacion(
        tipo_uso="grado",
        materia_codigo=materia.codigoSiu,
        docente_responsable="Docente original",
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=date(2026, 3, 2),
        fecha_fin=date(2026, 6, 30),
        cantidad_asistentes=20,
        cupo=10,
        modalidad="presencial",
        idMateria=materia.idMateria,
        idCarrera=materia.idCarrera,
        idPeriodo=periodo.idPeriodo,
        idDictado=dictado.idDictado,
    )
    db.session.add(asignacion)
    db.session.commit()

    _aplicar_propagacion(dictado, docente=False, cupo=False, modalidad=False)
    db.session.refresh(asignacion)

    assert asignacion.docente_responsable == "Docente original"
    assert asignacion.cupo == 10
    assert asignacion.modalidad == "presencial"
