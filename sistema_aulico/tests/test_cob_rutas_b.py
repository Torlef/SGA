import io
import time
from datetime import date
from types import SimpleNamespace

import pytest
from werkzeug.exceptions import Forbidden

from core import utilidades as comun
from data.modelos import (
    Asignacion,
    Carrera,
    Docente,
    Materia,
    Periodo,
    Usuario,
    db,
)
from modulos.academico import (
    academia,
    docentes,
)
from modulos.academico import (
    periodos as periodos_academicos,
)
from modulos.autenticacion import rutas as autenticacion
from modulos.programacion import calendario
from modulos.programacion import utilidades as utilidades_programacion


def crear_usuario(nombre, password, rol):
    usuario = Usuario(nombre=nombre, rol=rol, activo=True)
    usuario.set_password(password)
    db.session.add(usuario)
    db.session.commit()
    return usuario


def iniciar_sesion(client, nombre, password):
    return client.post("/login", data={"nombre": nombre, "password": password})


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
            Docente(nombre="Uno", legajo="L1"),
            Docente(nombre="Dos", legajo="L2"),
        ]
    )
    db.session.commit()
    segundo = Docente.query.filter_by(nombre="Dos").one()

    response = client.post(
        f"/docentes/{segundo.id_docente}/editar",
        data={"nombre": "Dos", "legajo": "L1"},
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
            "nombre": "Fusion",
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


def test_error_materia_exige_codigo():
    assert "código" in academia._error_materia(None, "Materia")


def test_error_materia_exige_nombre():
    assert "nombre" in academia._error_materia("X1", "")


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

    assert response.status_code == 200


def test_nueva_materia_exige_carrera(client):
    response = client.post(
        "/materias/nueva",
        data={
            "codigoSiu": "SC01",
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

    assert response.status_code == 200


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
        codigoSiu="SIN99",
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
            "/login", data={"nombre": "nadie", "password": "nada"}
        )
    finally:
        app.config["TESTING"] = True
        app.config["CSRF_ENABLED"] = True

    assert response.status_code == 401


def test_rol_invalido_en_sesion_da_403(app, client):
    crear_usuario("raro", "clave-segura", "visitante")
    app.config["AUTH_ENABLED"] = True
    try:
        iniciar_sesion(client, "raro", "clave-segura")
        response = client.get("/")
    finally:
        app.config["AUTH_ENABLED"] = False

    assert response.status_code == 403


def test_api_sin_sesion_devuelve_401(app, client):
    app.config["AUTH_ENABLED"] = True
    try:
        response = client.get("/api/asignaciones/json")
    finally:
        app.config["AUTH_ENABLED"] = False

    assert response.status_code == 401


def test_login_con_sesion_activa_redirige(client, app):
    crear_usuario("sesion_activa", "clave-segura", "direccion")
    iniciar_sesion(client, "sesion_activa", "clave-segura")

    response = client.get("/login")

    assert response.status_code == 302
    assert response.headers["Location"] == "/"


def test_perfil_sin_sesion_redirige(client):
    response = client.get("/perfil")

    assert response.status_code == 302


def test_perfil_con_sesion_renderiza(client, app):
    crear_usuario("perfil_ok", "clave-segura", "direccion")
    iniciar_sesion(client, "perfil_ok", "clave-segura")

    response = client.get("/perfil")

    assert response.status_code == 200


def test_perfil_rechaza_password_corta(client, app):
    crear_usuario("perfil_corta", "clave-segura", "direccion")
    iniciar_sesion(client, "perfil_corta", "clave-segura")

    response = client.post(
        "/perfil",
        data={
            "password_actual": "clave-segura",
            "password_nueva": "corta",
            "password_confirmacion": "corta",
        },
        follow_redirects=True,
    )

    assert "al menos" in response.get_data(as_text=True)


def test_perfil_rechaza_password_igual(client, app):
    crear_usuario("perfil_igual", "clave-segura", "direccion")
    iniciar_sesion(client, "perfil_igual", "clave-segura")

    response = client.post(
        "/perfil",
        data={
            "password_actual": "clave-segura",
            "password_nueva": "clave-segura",
            "password_confirmacion": "clave-segura",
        },
        follow_redirects=True,
    )

    assert "distinta" in response.get_data(as_text=True)


def test_nuevo_usuario_exige_nombre_y_password(client):
    response = client.post(
        "/usuarios/nuevo", data={"nombre": "", "password": ""}
    )

    assert response.status_code == 200
    assert "obligatorios" in response.get_data(as_text=True)


def test_nuevo_usuario_rechaza_duplicado(client, app):
    crear_usuario("usuario_dup", "clave-segura", "docente")

    response = client.post(
        "/usuarios/nuevo",
        data={
            "nombre": "usuario_dup",
            "password": "otra-clave",
            "rol": "docente",
        },
    )

    assert response.status_code == 200
    assert "Ya existe" in response.get_data(as_text=True)


def test_nuevo_usuario_rechaza_rol_invalido(client):
    response = client.post(
        "/usuarios/nuevo",
        data={
            "nombre": "usuario_raro",
            "password": "clave-segura",
            "rol": "otro",
        },
    )

    assert response.status_code == 200
    assert "Rol inválido" in response.get_data(as_text=True)


def test_editar_usuario_exige_nombre(client, app):
    usuario = crear_usuario("editar_vacio", "clave-segura", "docente")

    response = client.post(
        f"/usuarios/{usuario.id_usuario}/editar", data={"nombre": ""}
    )

    assert response.status_code == 200
    assert "obligatorio" in response.get_data(as_text=True)


def test_editar_usuario_rechaza_rol_invalido(client, app):
    usuario = crear_usuario("editar_rol", "clave-segura", "docente")

    response = client.post(
        f"/usuarios/{usuario.id_usuario}/editar",
        data={"nombre": "editar_rol", "rol": "otro"},
    )

    assert response.status_code == 200
    assert "Rol inválido" in response.get_data(as_text=True)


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
        materia_codigo="VIRT01",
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
            "b", "C1", "2025-08-04T08:00:00", "2025-08-04T09:00:00"
        ),
        evento_calendario(
            "a", "C2", "2025-08-04T08:30:00", "2025-08-04T09:30:00"
        ),
    ]
    pares = {("a", "b")}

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

    assert response.status_code == 200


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
    error = academia._error_materia("X1", "Materia", modalidad="rara")

    assert "modalidad" in error


def test_error_materia_valida_cupo():
    error = academia._error_materia(
        "X1", "Materia", cupo=0, modalidad="presencial"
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
        "OTRO99", materia.nombre, modalidad="presencial"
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

    assert response.status_code == 200


def test_nueva_materia_con_docente(client, carrera_materia_periodo):
    carrera = carrera_materia_periodo["carrera"]
    docente = Docente(nombre="Docente Materia")
    db.session.add(docente)
    db.session.commit()

    response = client.post(
        "/materias/nueva",
        data={
            "codigoSiu": "NUEVA1",
            "nombre": "Materia Nueva",
            "idCarrera": str(carrera.idCarrera),
            "modalidad": "presencial",
            "docentes": [str(docente.id_docente)],
        },
    )

    assert response.status_code == 302
    nueva = Materia.query.filter_by(codigoSiu="NUEVA1").one()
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
            "codigoSiu": "CAMB01",
            "nombre": "Materia Cambiada",
            "idCarrera": str(otra.idCarrera),
            "modalidad": "presencial",
        },
    )

    assert response.status_code == 302
    actualizada = db.session.get(Materia, materia.idMateria)
    assert actualizada.codigoSiu == "CAMB01"
    assert actualizada.idCarrera == otra.idCarrera


def test_listado_periodos(client, carrera_materia_periodo):
    response = client.get("/periodos")

    assert response.status_code == 200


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
        codigoSiu="SIN77",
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
        codigoSiu="SIN88",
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
        codigoSiu="SIN66",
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
        codigoSiu="SIN55",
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


def test_login_bloqueado_devuelve_429(app, client):
    autenticacion.INTENTOS_LOGIN["127.0.0.1"] = {
        "fallos": [],
        "bloqueado_hasta": time.time() + 60,
    }
    try:
        response = client.post("/login", data={"nombre": "x", "password": "y"})
    finally:
        autenticacion.INTENTOS_LOGIN.clear()

    assert response.status_code == 429


def test_registrar_fallo_bloquea_al_llegar_al_maximo(app, client):
    app.config["LOGIN_MAX_INTENTOS"] = 1
    autenticacion.INTENTOS_LOGIN.clear()
    try:
        response = client.post("/login", data={"nombre": "x", "password": "y"})
    finally:
        autenticacion.INTENTOS_LOGIN.clear()
        app.config["LOGIN_MAX_INTENTOS"] = 5

    assert response.status_code == 401


def test_csrf_invalido_aborta_400(app, client):
    app.config["TESTING"] = False
    app.config["CSRF_ENABLED"] = True
    try:
        response = client.post("/login", data={"nombre": "x"})
    finally:
        app.config["TESTING"] = True

    assert response.status_code == 400


def test_es_endpoint_direccion_reconoce_prefijos():
    for endpoint in (
        "main.usuarios",
        "main.backups",
        "main.crear_backup",
        "main.restaurar",
    ):
        assert autenticacion._es_endpoint_direccion(endpoint) is True
    assert autenticacion._es_endpoint_direccion("main.index") is False


def test_lectura_permitida_solo_en_get(app):
    with app.test_request_context("/", method="GET"):
        assert autenticacion._lectura_permitida("main.index") is True
        assert autenticacion._lectura_permitida("main.aulas") is False
    with app.test_request_context("/", method="POST"):
        assert autenticacion._lectura_permitida("main.index") is False


def test_autorizar_rol_permite_perfil(app):
    usuario = crear_usuario("rol_perfil", "clave-segura", "docente")

    autenticacion._autorizar_rol(usuario, "main.perfil")


def test_autorizar_rol_bloquea_docente_en_post(app):
    usuario = crear_usuario("rol_docente", "clave-segura", "docente")

    with app.test_request_context("/", method="GET"), pytest.raises(Forbidden):
        autenticacion._autorizar_rol(usuario, "main.aulas")


def test_autorizar_rol_bloquea_secretaria_en_usuarios(app):
    usuario = crear_usuario("rol_secretaria", "clave-segura", "secretaria")

    with pytest.raises(Forbidden):
        autenticacion._autorizar_rol(usuario, "main.usuarios")


def test_auth_redirige_al_login_sin_sesion(app, client):
    app.config["AUTH_ENABLED"] = True
    try:
        response = client.get("/")
    finally:
        app.config["AUTH_ENABLED"] = False

    assert response.status_code == 302


def test_listado_docentes_pagina_conserva_filtros(client, app):
    nombres = [f"Docente {indice}" for indice in range(3)]
    db.session.add_all([Docente(nombre=nombre) for nombre in nombres])
    db.session.commit()

    response = client.get("/docentes?per_page=1&q=Docente")

    assert response.status_code == 200
    assert "page=2" in response.get_data(as_text=True)


def test_login_get_renderiza(client):
    response = client.get("/login")

    assert response.status_code == 200


def test_logout_cierra_sesion(client):
    response = client.get("/logout")

    assert response.status_code == 302


def test_perfil_cambia_password(client, app):
    usuario = crear_usuario("perfil_cambia", "clave-vieja", "direccion")
    iniciar_sesion(client, "perfil_cambia", "clave-vieja")

    response = client.post(
        "/perfil",
        data={
            "password_actual": "clave-vieja",
            "password_nueva": "clave-nueva",
            "password_confirmacion": "clave-nueva",
        },
    )

    assert response.status_code == 302
    db.session.expire_all()
    actualizado = db.session.get(Usuario, usuario.id_usuario)
    assert actualizado.check_password("clave-nueva") is True


def test_perfil_rechaza_password_actual_incorrecta(client, app):
    crear_usuario("perfil_actual", "clave-vieja", "direccion")
    iniciar_sesion(client, "perfil_actual", "clave-vieja")

    response = client.post(
        "/perfil",
        data={
            "password_actual": "incorrecta",
            "password_nueva": "clave-nueva",
            "password_confirmacion": "clave-nueva",
        },
        follow_redirects=True,
    )

    assert "actual no es correcta" in response.get_data(as_text=True)


def test_perfil_rechaza_confirmacion_distinta(client, app):
    crear_usuario("perfil_confirma", "clave-vieja", "direccion")
    iniciar_sesion(client, "perfil_confirma", "clave-vieja")

    response = client.post(
        "/perfil",
        data={
            "password_actual": "clave-vieja",
            "password_nueva": "clave-nueva",
            "password_confirmacion": "otra-clave",
        },
        follow_redirects=True,
    )

    assert "no coinciden" in response.get_data(as_text=True)


def test_formulario_nuevo_usuario(client):
    response = client.get("/usuarios/nuevo")

    assert response.status_code == 200


def test_nuevo_usuario_crea(client, app):
    response = client.post(
        "/usuarios/nuevo",
        data={
            "nombre": "usuario_nuevo",
            "password": "clave-segura",
            "rol": "docente",
        },
    )

    assert response.status_code == 302
    assert Usuario.query.filter_by(nombre="usuario_nuevo").one()


def test_editar_usuario_rechaza_duplicado(client, app):
    usuario = crear_usuario("edit_dup", "clave-segura", "docente")
    crear_usuario("existente", "clave-segura", "docente")

    response = client.post(
        f"/usuarios/{usuario.id_usuario}/editar",
        data={"nombre": "existente", "rol": "docente"},
    )

    assert response.status_code == 200
    assert "Ya existe" in response.get_data(as_text=True)


def test_editar_usuario_actualiza(client, app):
    usuario = crear_usuario("edit_ok", "clave-vieja", "docente")

    response = client.post(
        f"/usuarios/{usuario.id_usuario}/editar",
        data={
            "nombre": "edit_ok",
            "rol": "secretaria",
            "activo": "on",
            "password": "clave-nueva",
        },
    )

    assert response.status_code == 302
    db.session.expire_all()
    actualizado = db.session.get(Usuario, usuario.id_usuario)
    assert actualizado.rol == "secretaria"
    assert actualizado.check_password("clave-nueva") is True


def test_eliminar_usuario_borra(client, app):
    usuario = crear_usuario("usuario_borrar", "clave-segura", "docente")

    response = client.post(f"/usuarios/{usuario.id_usuario}/eliminar")

    assert response.status_code == 302
    assert db.session.get(Usuario, usuario.id_usuario) is None


def test_calendario_renderiza(client, carrera_materia_periodo):
    response = client.get("/calendario")

    assert response.status_code == 200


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


def test_color_materia_sin_datos(client, carrera_materia_periodo):
    materia = carrera_materia_periodo["materia"]

    response = client.post(f"/api/materia/{materia.idMateria}/color", json={})

    assert response.status_code == 400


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

    assert response.status_code == 200


def test_nuevo_periodo_invalido_redirige(client):
    response = client.post("/periodos", data={"nombre": ""})

    assert response.status_code == 302


def test_listado_usuarios(client, app):
    crear_usuario("usuario_lista", "clave-segura", "docente")

    response = client.get("/usuarios")

    assert response.status_code == 200
    assert "usuario_lista" in response.get_data(as_text=True)


def test_formulario_editar_usuario(client, app):
    usuario = crear_usuario("usuario_form", "clave-segura", "docente")

    response = client.get(f"/usuarios/{usuario.id_usuario}/editar")

    assert response.status_code == 200


def test_no_puede_eliminar_su_propio_usuario(client, app):
    usuario = crear_usuario("usuario_propio", "clave-segura", "direccion")
    iniciar_sesion(client, "usuario_propio", "clave-segura")

    response = client.post(
        f"/usuarios/{usuario.id_usuario}/eliminar", follow_redirects=True
    )

    assert "propio usuario" in response.get_data(as_text=True)
    assert db.session.get(Usuario, usuario.id_usuario) is not None


def test_nuevo_docente_rechaza_legajo_duplicado(client, app):
    db.session.add(Docente(nombre="Existente", legajo="DUP1"))
    db.session.commit()

    response = client.post(
        "/docentes/nuevo", data={"nombre": "Otro", "legajo": "DUP1"}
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

    assert response.status_code == 200
