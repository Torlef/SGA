import io
from datetime import date
from types import SimpleNamespace

from core import utilidades as comun
from data.modelos import (
    Asignacion,
    Carrera,
    Docente,
    Materia,
    Periodo,
    db,
)
from modulos.academico import (
    academia,
    docentes,
)
from modulos.academico import (
    periodos as periodos_academicos,
)
from modulos.programacion import calendario
from modulos.programacion import utilidades as utilidades_programacion


def crear_asignacion(periodo, aula, **cambios):
    datos = {
        "id_aula": aula.id_aula if aula else None,
        "tipo_uso": "grado",
        "materia_codigo": "COB01",
        "dia_semana": 1,
        "hora_inicio": "10:00",
        "hora_fin": "12:00",
        "fecha_inicio": date(2025, 8, 4),
        "fecha_fin": date(2025, 8, 4),
        "cantidad_asistentes": 10,
        "idPeriodo": periodo.idPeriodo,
        "modalidad": "presencial",
    }
    datos.update(cambios)
    asignacion = Asignacion(**datos)
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


def test_error_legajo_sin_legajo_devuelve_none(app):
    assert docentes._error_legajo(None) is None


def test_fusionar_franjas_separadas_las_conserva():
    franjas = [(1, "08:00", "10:00"), (1, "11:00", "12:00")]
    assert docentes._fusionar_franjas(franjas) == franjas


def test_error_franjas_rechaza_formato_invalido():
    error = docentes._error_franjas([(1, "xx", "12:00")], "disponibilidad")
    assert "formato" in error


def test_listado_docentes_filtra_por_nombre(client, app):
    db.session.add_all([Docente(nombre="Alpha"), Docente(nombre="Beta")])
    db.session.commit()

    html = client.get("/docentes?q=Alpha").get_data(as_text=True)

    assert "Alpha" in html
    assert "Beta" not in html


def test_planilla_sin_archivo_redirige(client):
    response = client.post("/docentes/planilla")

    assert response.status_code == 302


def test_planilla_con_extension_invalida_redirige(client):
    response = client.post(
        "/docentes/planilla",
        data={"archivo": (io.BytesIO(b"x"), "docentes.txt")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302


def test_planilla_con_error_de_importacion_redirige(client, monkeypatch):
    def fallar(ruta):
        raise ValueError("planilla rota")

    monkeypatch.setattr(docentes, "importar_planilla_docentes", fallar)

    response = client.post(
        "/docentes/planilla",
        data={"archivo": (io.BytesIO(b"x"), "docentes.xlsx")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302


def test_nuevo_docente_sin_nombre(client):
    response = client.post("/docentes/nuevo", data={"nombre": "  "})

    assert response.status_code == 200
    assert "obligatorio" in response.get_data(as_text=True)


def test_editar_docente_sin_nombre(client, app):
    docente = Docente(nombre="Original")
    db.session.add(docente)
    db.session.commit()

    response = client.post(
        f"/docentes/{docente.id_docente}/editar", data={"nombre": ""}
    )

    assert response.status_code == 200
    assert "obligatorio" in response.get_data(as_text=True)


def test_editar_docente_rechaza_legajo_duplicado(client, app):
    db.session.add_all(
        [
            Docente(nombre="Uno", legajo="1"),
            Docente(nombre="Dos", legajo="2"),
        ]
    )
    db.session.commit()
    segundo = Docente.query.filter_by(nombre="Dos").one()

    response = client.post(
        f"/docentes/{segundo.id_docente}/editar",
        data={"nombre": "Dos", "legajo": "1"},
    )

    assert response.status_code == 200
    assert "legajo" in response.get_data(as_text=True).lower()


def test_editar_docente_fusiona_franjas(client, app):
    docente = Docente(nombre="Fusion")
    db.session.add(docente)
    db.session.commit()

    response = client.post(
        f"/docentes/{docente.id_docente}/editar",
        data={
            "nombre": "Fusion Docente",
            "disponibilidad_dia[]": ["1", "1"],
            "disponibilidad_inicio[]": ["08:00", "09:00"],
            "disponibilidad_fin[]": ["10:00", "11:00"],
            "fusionar_franjas": "on",
        },
    )

    assert response.status_code == 302
    assert (
        docentes.DisponibilidadDocente.query.filter_by(
            id_docente=docente.id_docente
        ).count()
        == 1
    )


def test_editar_docente_rechaza_franjas_superpuestas(client, app):
    docente = Docente(nombre="Superpuesto")
    db.session.add(docente)
    db.session.commit()

    response = client.post(
        f"/docentes/{docente.id_docente}/editar",
        data={
            "nombre": "Superpuesto",
            "disponibilidad_dia[]": ["1", "1"],
            "disponibilidad_inicio[]": ["08:00", "09:00"],
            "disponibilidad_fin[]": ["10:00", "11:00"],
        },
    )

    assert response.status_code == 200
    assert "superpuestas" in response.get_data(as_text=True)


def test_error_materia_permite_codigo_vacio(app):
    assert (
        academia._error_materia(None, "Materia", modalidad="presencial") is None
    )


def test_error_materia_exige_nombre():
    assert "nombre" in academia._error_materia("X1001", "")


def test_error_periodo_exige_nombre():
    datos = {
        "nombre": "",
        "cuatrimestre": 1,
        "anio": 2025,
        "fecha_inicio": date(2025, 1, 1),
        "fecha_fin": date(2025, 6, 30),
    }

    assert "nombre" in periodos_academicos._error_periodo(datos)


def test_error_periodo_exige_anio():
    datos = {
        "nombre": "Periodo",
        "cuatrimestre": 1,
        "anio": None,
        "fecha_inicio": date(2025, 1, 1),
        "fecha_fin": date(2025, 6, 30),
    }

    assert "año" in periodos_academicos._error_periodo(datos)


def test_error_periodo_exige_fechas():
    datos = {
        "nombre": "Periodo",
        "cuatrimestre": 1,
        "anio": 2025,
        "fecha_inicio": None,
        "fecha_fin": None,
    }

    assert "fechas" in periodos_academicos._error_periodo(datos)


def test_fechas_periodo_sin_periodo_usa_hoy():
    inicio, fin = periodos_academicos._fechas_periodo(None)

    assert inicio == date.today()
    assert fin == date.today()


def test_listado_materias_filtra_por_carrera(client, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]

    response = client.get(f"/materias?carrera={carrera.idCarrera}")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Programación I" in html


def test_nueva_materia_exige_carrera(client):
    response = client.post(
        "/materias/nueva",
        data={
            "codigoSiu": "SC1001",
            "nombre": "Materia sin carrera",
            "modalidad": "presencial",
        },
    )

    assert response.status_code == 200
    assert "carrera" in response.get_data(as_text=True).lower()


def test_editar_materia_exige_carrera(client, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]

    response = client.post(
        f"/materias/{materia.idMateria}/editar",
        data={
            "codigoSiu": materia.codigoSiu,
            "nombre": materia.nombre,
            "modalidad": "presencial",
        },
    )

    assert response.status_code == 200
    assert "carrera" in response.get_data(as_text=True).lower()


def test_formulario_editar_materia(client, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]

    response = client.get(f"/materias/{materia.idMateria}/editar")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert materia.nombre in html


def test_editar_periodo_rechaza_datos_invalidos(client, app):
    periodo = Periodo(nombre="Periodo", anio=2025, cuatrimestre=1)
    db.session.add(periodo)
    db.session.commit()

    response = client.post(
        f"/periodos/{periodo.idPeriodo}/editar", data={"nombre": ""}
    )

    assert response.status_code == 302


def test_reasignar_sin_seleccion_redirige(client):
    response = client.post("/materias/reasignar-carrera", data={})

    assert response.status_code == 302


def test_reasignar_cancela_si_falla_el_respaldo(client, app, monkeypatch):
    carrera_sin = Carrera(nombre="Sin carrera", codigo="SIN")
    destino = Carrera(nombre="Destino", codigo="DEST")
    db.session.add_all([carrera_sin, destino])
    db.session.flush()
    materia = Materia(
        codigoSiu="SIN1099",
        nombre="Materia huerfana",
        idCarrera=carrera_sin.idCarrera,
    )
    db.session.add(materia)
    db.session.commit()

    monkeypatch.setattr(academia, "_crear_respaldo", lambda nombre: False)
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///respaldo_cob.db"
    try:
        response = client.post(
            "/materias/reasignar-carrera",
            data={
                "ids": [str(materia.idMateria)],
                "idCarreraDestino": str(destino.idCarrera),
                "confirmar": "1",
            },
        )
    finally:
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"

    assert response.status_code == 302
    assert (
        db.session.get(Materia, materia.idMateria).idCarrera
        == carrera_sin.idCarrera
    )


def test_csrf_deshabilitado_permite_post(app, client):
    app.config["TESTING"] = False
    app.config["CSRF_ENABLED"] = False
    try:
        response = client.post(
            "/equipamientos/nuevo", data={"nombre": "Equipo CSRF"}
        )
    finally:
        app.config["TESTING"] = True
        app.config["CSRF_ENABLED"] = True

    assert response.status_code == 302


def test_csrf_invalido_aborta_400(app, client):
    app.config["TESTING"] = False
    app.config["CSRF_ENABLED"] = True
    try:
        response = client.post(
            "/equipamientos/nuevo", data={"nombre": "Equipo CSRF"}
        )
    finally:
        app.config["TESTING"] = True

    assert response.status_code == 400


def test_api_usa_color_de_materia_y_aula_sin_asignar(
    client, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]
    materia.color = "#123456"
    crear_asignacion(
        periodo,
        None,
        tipo_uso="evento",
        materia_codigo=materia.codigoSiu,
        idMateria=materia.idMateria,
    )

    data = client.get("/api/asignaciones/json").get_json()

    evento = data["eventos"][0]
    assert evento["backgroundColor"] == "#123456"
    assert evento["extendedProps"]["aula"] == "Sin aula"


def test_api_omite_eventos_no_presenciales_de_conflictos(
    client, asignacion_ejemplo, carrera_materia_periodo
):
    crear_asignacion(
        carrera_materia_periodo["periodo"],
        asignacion_ejemplo.aula,
        materia_codigo="VIR101",
        modalidad="virtual",
    )

    data = client.get("/api/asignaciones/json").get_json()

    assert data["conflictos"] == []


def test_eventos_asignacion_sin_fecha_inicio_devuelve_vacio():
    asignacion = SimpleNamespace(
        idMateria=None,
        tipo_uso="evento",
        evento_codigo="EVT01",
        materia_codigo=None,
        fecha_inicio=None,
        fecha_fin=date(2025, 8, 4),
    )

    assert calendario._eventos_asignacion(asignacion, {}) == []


def evento_calendario(id_evento, codigo, inicio, fin, materia="Materia"):
    return {
        "id": id_evento,
        "start": inicio,
        "end": fin,
        "extendedProps": {"codigo": codigo, "materia": materia},
    }


def test_conflictos_dia_ignora_eventos_sin_superposicion():
    eventos = [
        evento_calendario(
            "a", "C1", "2025-08-04T08:00:00", "2025-08-04T09:00:00"
        ),
        evento_calendario(
            "b", "C2", "2025-08-04T10:00:00", "2025-08-04T11:00:00"
        ),
    ]

    conflictos = calendario._conflictos_dia(
        "Aula", "2025-08-04", eventos, set()
    )

    assert conflictos == []


def test_conflictos_dia_omite_pares_ya_reportados():
    eventos = [
        evento_calendario(
            "7-2025-08-04",
            "C1",
            "2025-08-04T08:00:00",
            "2025-08-04T09:00:00",
        ),
        evento_calendario(
            "5-2025-08-04",
            "C2",
            "2025-08-04T08:30:00",
            "2025-08-04T09:30:00",
        ),
    ]
    pares = {(5, 7)}

    conflictos = calendario._conflictos_dia(
        "Aula", "2025-08-04", eventos, pares
    )

    assert conflictos == []


def test_conflictos_dia_omite_misma_materia_y_horario():
    eventos = [
        evento_calendario(
            "a", "C1", "2025-08-04T08:00:00", "2025-08-04T09:00:00"
        ),
        evento_calendario(
            "b", "C1", "2025-08-04T08:00:00", "2025-08-04T09:00:00"
        ),
    ]

    conflictos = calendario._conflictos_dia(
        "Aula", "2025-08-04", eventos, set()
    )

    assert conflictos == []


def test_entero_opcional_invalido_devuelve_menos_uno():
    assert comun._entero_opcional("abc") == -1


def test_fecha_opcional_invalida_devuelve_none(app):
    with app.test_request_context(
        "/", method="POST", data={"fecha": "no-es-fecha"}
    ):
        assert comun._fecha_opcional("fecha") is None


def test_horas_superpuestas_con_formato_invalido_devuelve_false():
    assert (
        utilidades_programacion._horas_superpuestas(
            "xx", "10:00", "09:00", "11:00"
        )
        is False
    )


def test_texto_opcional_devuelve_texto_limpio(app):
    contexto = app.test_request_context(
        "/", method="POST", data={"campo": " hola "}
    )
    with contexto:
        assert comun._texto_opcional("campo") == "hola"


def test_fecha_formulario_convierte_fecha(app):
    contexto = app.test_request_context(
        "/", method="POST", data={"fecha": "2025-08-04"}
    )
    with contexto:
        assert comun._fecha_formulario("fecha") == date(2025, 8, 4)


def test_fecha_opcional_vacia_devuelve_none(app):
    contexto = app.test_request_context("/", method="POST", data={})
    with contexto:
        assert comun._fecha_opcional("fecha") is None


def test_link_virtual_valido_acepta_vacio_y_http():
    assert comun._link_virtual_valido(None) is True
    assert comun._link_virtual_valido("https://ejemplo") is True
    assert comun._link_virtual_valido("ftp://ejemplo") is False


def test_error_legajo_disponible_devuelve_none(app):
    assert docentes._error_legajo("NUEVO-1") is None


def test_error_franjas_rechaza_hora_fin_anterior():
    error = docentes._error_franjas([(1, "12:00", "08:00")], "disponibilidad")

    assert "posterior" in error


def test_error_franjas_rechaza_franja_repetida():
    franjas = [(1, "08:00", "10:00"), (1, "08:00", "10:00")]

    assert "repetida" in docentes._error_franjas(franjas, "disponibilidad")


def test_descarga_planilla_docentes(client, app):
    db.session.add(Docente(nombre="Planilla"))
    db.session.commit()

    response = client.get("/docentes/planilla")

    assert response.status_code == 200
    assert response.mimetype == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )


def test_importa_planilla_docentes(client, monkeypatch):
    def importar(ruta):
        return {"creados": 1, "actualizados": 0, "advertencias": ["aviso"]}

    monkeypatch.setattr(docentes, "importar_planilla_docentes", importar)

    response = client.post(
        "/docentes/planilla",
        data={"archivo": (io.BytesIO(b"x"), "docentes.xlsx")},
        content_type="multipart/form-data",
    )

    assert response.status_code == 302


def test_nuevo_docente_minimo_se_crea(client):
    response = client.post("/docentes/nuevo", data={"nombre": "Nuevo Docente"})

    assert response.status_code == 302
    assert Docente.query.filter_by(nombre="Nuevo Docente").one()


def test_formulario_editar_docente(client, app):
    docente = Docente(nombre="Editable")
    db.session.add(docente)
    db.session.commit()

    response = client.get(f"/docentes/{docente.id_docente}/editar")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Editable" in html


def test_eliminar_docente(client, app):
    docente = Docente(nombre="Borrar")
    db.session.add(docente)
    db.session.commit()

    response = client.post(f"/docentes/{docente.id_docente}/eliminar")

    assert response.status_code == 302
    assert db.session.get(Docente, docente.id_docente) is None


def test_materia_por_siu_filtra_por_carrera(carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]
    carrera = carrera_materia_periodo["carrera"]

    assert academia._materia_por_siu(materia.codigoSiu) is materia
    assert (
        academia._materia_por_siu(materia.codigoSiu, carrera.idCarrera)
        is materia
    )
    assert academia._materia_por_siu("NOEXISTE") is None


def test_error_materia_exige_modalidad():
    error = academia._error_materia("X1001", "Materia", modalidad="rara")

    assert "modalidad" in error


def test_error_materia_valida_cupo():
    error = academia._error_materia(
        "X1001", "Materia", cupo=0, modalidad="presencial"
    )

    assert "cupo" in error


def test_error_materia_rechaza_codigo_duplicado(carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]

    error = academia._error_materia(
        materia.codigoSiu, "Otro nombre", modalidad="presencial"
    )

    assert "código" in error


def test_error_materia_rechaza_nombre_duplicado(carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]

    error = academia._error_materia(
        "OTR199", materia.nombre, modalidad="presencial"
    )

    assert "nombre" in error


def test_error_periodo_exige_cuatrimestre():
    datos = {
        "nombre": "Periodo",
        "cuatrimestre": 3,
        "anio": 2025,
        "fecha_inicio": date(2025, 1, 1),
        "fecha_fin": date(2025, 6, 30),
    }

    assert "cuatrimestre" in periodos_academicos._error_periodo(datos)


def test_error_periodo_rechaza_fechas_invertidas():
    datos = {
        "nombre": "Periodo",
        "cuatrimestre": 1,
        "anio": 2026,
        "fecha_inicio": date(2026, 6, 30),
        "fecha_fin": date(2026, 1, 1),
    }

    assert "anterior" in periodos_academicos._error_periodo(datos)


def test_error_periodo_rechaza_nombre_duplicado(carrera_materia_periodo):
    periodo = Periodo(nombre="2do cuatrimestre 2026", anio=2026, cuatrimestre=2)
    db.session.add(periodo)
    db.session.commit()
    datos = {
        "nombre": periodo.nombre,
        "cuatrimestre": 2,
        "anio": 2026,
        "fecha_inicio": date(2026, 7, 1),
        "fecha_fin": date(2026, 12, 31),
    }

    assert "Ya existe" in periodos_academicos._error_periodo(datos)


def test_fechas_cuatrimestre_primer_y_segundo():
    inicio, fin = periodos_academicos._fechas_cuatrimestre(2025, 1)
    assert inicio == date(2025, 1, 1)
    assert fin == date(2025, 6, 30)

    inicio, fin = periodos_academicos._fechas_cuatrimestre(2025, 2)
    assert inicio == date(2025, 7, 1)
    assert fin == date(2025, 12, 31)


def test_fechas_periodo_usa_fechas_reales_y_calculo():
    conFechas = Periodo(
        nombre="Con fechas",
        anio=2025,
        cuatrimestre=1,
        fecha_inicio=date(2025, 2, 1),
        fecha_fin=date(2025, 5, 1),
    )
    assert periodos_academicos._fechas_periodo(conFechas) == (
        date(2025, 2, 1),
        date(2025, 5, 1),
    )

    sinFechas = Periodo(nombre="Sin fechas", anio=2025, cuatrimestre=1)
    assert periodos_academicos._fechas_periodo(sinFechas) == (
        periodos_academicos._fechas_cuatrimestre(2025, 1)
    )


def test_materias_por_ids_vacio_devuelve_dict_vacio():
    assert academia._materias_por_ids(set()) == {}


def test_listado_materias_filtra_por_anio_plan(client, carrera_materia_periodo):
    response = client.get("/materias?anioPlan=2025")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Materias" in html


def test_nueva_materia_con_docente(client, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    docente = Docente(nombre="Docente Materia")
    db.session.add(docente)
    db.session.commit()

    response = client.post(
        "/materias/nueva",
        data={
            "codigoSiu": "NUE101",
            "nombre": "Materia Nueva",
            "idCarrera": str(carrera.idCarrera),
            "modalidad": "presencial",
            "docentes": [str(docente.id_docente)],
        },
    )

    assert response.status_code == 302
    nueva = Materia.query.filter_by(codigoSiu="NUE101").one()
    assert [d.id_docente for d in nueva.docentes] == [docente.id_docente]


def test_editar_materia_actualiza_codigo_y_carrera(
    client, carrera_materia_periodo
):
    materia = carrera_materia_periodo["materia"]
    otra = Carrera(nombre="Otra carrera", codigo="OTR")
    db.session.add(otra)
    db.session.commit()

    response = client.post(
        f"/materias/{materia.idMateria}/editar",
        data={
            "codigoSiu": "CAM101",
            "nombre": "Materia Cambiada",
            "idCarrera": str(otra.idCarrera),
            "modalidad": "presencial",
        },
    )

    assert response.status_code == 302
    actualizada = db.session.get(Materia, materia.idMateria)
    assert actualizada.codigoSiu == "CAM101"
    assert actualizada.idCarrera == otra.idCarrera


def test_listado_periodos(client, carrera_materia_periodo):
    response = client.get("/periodos")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "2do cuatrimestre 2025" in html


def test_nuevo_periodo_valido(client):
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
    assert Periodo.query.filter_by(nombre="1er cuatrimestre 2026").one()


def test_nuevo_periodo_anual(client):
    response = client.post(
        "/periodos",
        data={
            "anio": "2026",
            "tipo": "0",
            "fecha_inicio": "2026-01-01",
            "fecha_fin": "2026-12-31",
        },
    )

    assert response.status_code == 302
    assert Periodo.query.filter_by(nombre="Anual 2026").one()


def test_editar_periodo_valido(client, app):
    periodo = Periodo(nombre="Editable", anio=2026, cuatrimestre=1)
    db.session.add(periodo)
    db.session.commit()

    response = client.post(
        f"/periodos/{periodo.idPeriodo}/editar",
        data={
            "anio": "2026",
            "tipo": "2",
            "fecha_inicio": "2026-07-01",
            "fecha_fin": "2026-12-31",
        },
    )

    assert response.status_code == 302
    assert (
        db.session.get(Periodo, periodo.idPeriodo).nombre
        == "2do cuatrimestre 2026"
    )


def test_listado_materias_sin_carrera(client, app):
    carrera_sin = Carrera(nombre="Sin carrera", codigo="SIN")
    destino = Carrera(nombre="Destino", codigo="DEST")
    db.session.add_all([carrera_sin, destino])
    db.session.flush()
    materia = Materia(
        codigoSiu="SIN1077",
        nombre="Materia Huerfana",
        idCarrera=carrera_sin.idCarrera,
    )
    db.session.add(materia)
    db.session.commit()

    response = client.get("/materias/sin-carrera")

    assert response.status_code == 200
    assert "Materia Huerfana" in response.get_data(as_text=True)


def test_reasignar_rechaza_carrera_sin(client, app):
    carrera_sin = Carrera(nombre="Sin carrera", codigo="SIN")
    db.session.add(carrera_sin)
    db.session.flush()
    materia = Materia(
        codigoSiu="SIN1088",
        nombre="Materia Otra",
        idCarrera=carrera_sin.idCarrera,
    )
    db.session.add(materia)
    db.session.commit()

    response = client.post(
        "/materias/reasignar-carrera",
        data={
            "ids": [str(materia.idMateria)],
            "idCarreraDestino": str(carrera_sin.idCarrera),
        },
    )

    assert response.status_code == 302


def test_reasignar_muestra_previsualizacion(client, app):
    carrera_sin = Carrera(nombre="Sin carrera", codigo="SIN")
    destino = Carrera(nombre="Destino", codigo="DEST")
    db.session.add_all([carrera_sin, destino])
    db.session.flush()
    materia = Materia(
        codigoSiu="SIN1066",
        nombre="Materia Preview",
        idCarrera=carrera_sin.idCarrera,
    )
    db.session.add(materia)
    db.session.commit()

    response = client.post(
        "/materias/reasignar-carrera",
        data={
            "ids": [str(materia.idMateria)],
            "idCarreraDestino": str(destino.idCarrera),
        },
    )

    assert response.status_code == 200
    assert "Mover a la carrera destino" in response.get_data(as_text=True)


def test_reasignar_aplica_cambios(client, app):
    carrera_sin = Carrera(nombre="Sin carrera", codigo="SIN")
    destino = Carrera(nombre="Destino", codigo="DEST")
    db.session.add_all([carrera_sin, destino])
    db.session.flush()
    materia = Materia(
        codigoSiu="SIN1055",
        nombre="Materia Aplicar",
        idCarrera=carrera_sin.idCarrera,
    )
    db.session.add(materia)
    db.session.commit()

    response = client.post(
        "/materias/reasignar-carrera",
        data={
            "ids": [str(materia.idMateria)],
            "idCarreraDestino": str(destino.idCarrera),
            "confirmar": "1",
        },
    )

    assert response.status_code == 302
    assert (
        db.session.get(Materia, materia.idMateria).idCarrera
        == destino.idCarrera
    )


def test_listado_docentes_pagina_conserva_filtros(client, app):
    nombres = [f"Docente {indice}" for indice in range(3)]
    db.session.add_all([Docente(nombre=nombre) for nombre in nombres])
    db.session.commit()

    response = client.get("/docentes?per_page=1&q=Docente")

    assert response.status_code == 200
    assert "page=2" in response.get_data(as_text=True)


def test_calendario_renderiza(client, carrera_materia_periodo):
    response = client.get("/calendario")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Calendario" in html


def test_api_filtra_sin_aula(client, carrera_materia_periodo):
    crear_asignacion(
        carrera_materia_periodo["periodo"],
        None,
        materia_codigo="SINAULA",
    )

    data = client.get("/api/asignaciones/json?sin_aula=1").get_json()

    codigos = {evento["extendedProps"]["codigo"] for evento in data["eventos"]}
    assert "SINAULA" in codigos


def test_api_filtra_por_locacion(client, asignacion_ejemplo):
    locacion = asignacion_ejemplo.aula.id_locacion

    data = client.get(f"/api/asignaciones/json?locacion={locacion}").get_json()

    assert data["eventos"]


def test_api_filtra_por_periodo(
    client, asignacion_ejemplo, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]

    data = client.get(
        f"/api/asignaciones/json?periodo={periodo.idPeriodo}"
    ).get_json()

    assert data["eventos"]


def test_error_dia_invalido():
    asignacion = SimpleNamespace(dia_semana=9, id_asignacion=1)

    error = calendario._error_dia(asignacion)

    assert error["tipo"] == "dia_invalido"


def test_error_fecha_invalida():
    asignacion = SimpleNamespace(
        fecha_inicio=date(2025, 11, 1),
        fecha_fin=date(2025, 8, 1),
        id_asignacion=2,
    )

    error = calendario._error_fecha(asignacion)

    assert error["tipo"] == "fecha_invalida"


def test_evento_virtual_sin_aula(client, carrera_materia_periodo):
    crear_asignacion(
        carrera_materia_periodo["periodo"],
        None,
        materia_codigo="VIRTUAL",
        modalidad="virtual",
    )

    data = client.get("/api/asignaciones/json").get_json()

    aulas = {evento["extendedProps"]["aula"] for evento in data["eventos"]}
    assert "Virtual (sin aula)" in aulas


def test_conflictos_dia_reporta_superposicion():
    eventos = [
        evento_calendario(
            "a", "C1", "2025-08-04T08:00:00", "2025-08-04T09:00:00"
        ),
        evento_calendario(
            "b", "C2", "2025-08-04T08:30:00", "2025-08-04T09:30:00"
        ),
    ]

    conflictos = calendario._conflictos_dia(
        "Aula", "2025-08-04", eventos, set()
    )

    assert len(conflictos) == 1
    assert conflictos[0]["aula"] == "Aula"


def test_api_reporta_dia_invalido(client, carrera_materia_periodo):
    crear_asignacion(
        carrera_materia_periodo["periodo"],
        None,
        materia_codigo="DIAX",
        dia_semana=9,
    )

    data = client.get("/api/asignaciones/json").get_json()

    tipos = {error["tipo"] for error in data["errores"]}
    assert "dia_invalido" in tipos


def test_api_reporta_fecha_invalida(client, carrera_materia_periodo):
    crear_asignacion(
        carrera_materia_periodo["periodo"],
        None,
        materia_codigo="FECHAX",
        fecha_inicio=date(2025, 11, 1),
        fecha_fin=date(2025, 8, 1),
    )

    data = client.get("/api/asignaciones/json").get_json()

    tipos = {error["tipo"] for error in data["errores"]}
    assert "fecha_invalida" in tipos


def test_color_materia_valido(client, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]

    response = client.post(
        f"/api/materia/{materia.idMateria}/color",
        json={"color": "#AABBCC"},
    )

    assert response.status_code == 200
    assert response.get_json()["color"] == "#AABBCC"


def test_color_materia_no_texto(client, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]

    response = client.post(
        f"/api/materia/{materia.idMateria}/color", json={"color": 1}
    )

    assert response.status_code == 400


def test_color_materia_invalido(client, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]

    response = client.post(
        f"/api/materia/{materia.idMateria}/color", json={"color": "rojo"}
    )

    assert response.status_code == 400


def test_color_materia_inexistente(client):
    response = client.post("/api/materia/9999/color", json={"color": "#aabbcc"})

    assert response.status_code == 404


def test_formulario_nueva_materia(client, app):
    response = client.get("/materias/nueva")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'name="nombre"' in html


def test_nuevo_periodo_invalido_redirige(client):
    response = client.post("/periodos", data={"nombre": ""})

    assert response.status_code == 302


def test_nuevo_docente_rechaza_legajo_duplicado(client, app):
    db.session.add(Docente(nombre="Existente", legajo="90001"))
    db.session.commit()

    response = client.post(
        "/docentes/nuevo", data={"nombre": "Otro", "legajo": "90001"}
    )

    assert response.status_code == 200
    assert "legajo" in response.get_data(as_text=True).lower()
    assert Docente.query.count() == 1


def test_nuevo_docente_fusiona_franjas(client, app):
    response = client.post(
        "/docentes/nuevo",
        data={
            "nombre": "Fusion Nuevo",
            "disponibilidad_dia[]": ["1", "1"],
            "disponibilidad_inicio[]": ["08:00", "09:00"],
            "disponibilidad_fin[]": ["10:00", "11:00"],
            "fusionar_franjas": "on",
        },
    )

    assert response.status_code == 302
    docente = Docente.query.filter_by(nombre="Fusion Nuevo").one()
    assert (
        docentes.DisponibilidadDocente.query.filter_by(
            id_docente=docente.id_docente
        ).count()
        == 1
    )


def test_nuevo_docente_rechaza_franjas_superpuestas(client, app):
    response = client.post(
        "/docentes/nuevo",
        data={
            "nombre": "Superpuesto Nuevo",
            "disponibilidad_dia[]": ["1", "1"],
            "disponibilidad_inicio[]": ["08:00", "09:00"],
            "disponibilidad_fin[]": ["10:00", "11:00"],
        },
    )

    assert response.status_code == 200
    assert "superpuestas" in response.get_data(as_text=True)
    assert Docente.query.count() == 0


def test_formulario_nuevo_docente(client, app):
    response = client.get("/docentes/nuevo")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'name="nombre"' in html
