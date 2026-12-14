"""Tests de la API JSON del calendario y del color de materias."""

from datetime import date

from data.modelos import Asignacion, Aula, Materia, Periodo, db


class TestColorMateria:
    """Actualizacion del color de una materia desde el calendario."""

    def test_color_valido_se_guarda_en_minusculas(
        self, client, carrera_materia_periodo
    ):
        materia = carrera_materia_periodo["materia"]

        response = client.post(
            f"/api/materia/{materia.idMateria}/color",
            json={"color": "#ABCDEF"},
        )

        assert response.status_code == 200
        assert response.get_json()["ok"] is True
        db.session.expire_all()
        assert db.session.get(Materia, materia.idMateria).color == "#abcdef"

    def test_color_invalido_no_modifica_la_materia(
        self, client, carrera_materia_periodo
    ):
        materia = carrera_materia_periodo["materia"]
        materia.color = "#112233"
        db.session.commit()

        response = client.post(
            f"/api/materia/{materia.idMateria}/color",
            json={"color": "rojo"},
        )

        assert response.status_code == 400
        assert response.get_json()["ok"] is False
        db.session.expire_all()
        assert db.session.get(Materia, materia.idMateria).color == "#112233"

    def test_color_no_texto_es_rechazado(self, client, carrera_materia_periodo):
        materia = carrera_materia_periodo["materia"]

        response = client.post(
            f"/api/materia/{materia.idMateria}/color",
            json={"color": 123},
        )

        assert response.status_code == 400
        assert response.get_json()["ok"] is False

    def test_color_sin_campo_es_rechazado(
        self, client, carrera_materia_periodo
    ):
        materia = carrera_materia_periodo["materia"]

        response = client.post(
            f"/api/materia/{materia.idMateria}/color",
            json={},
        )

        assert response.status_code == 400

    def test_color_de_materia_inexistente(self, client, seed_data):
        response = client.post(
            "/api/materia/9999/color",
            json={"color": "#aabbcc"},
        )

        assert response.status_code == 404


def _crear_asignacion(periodo, aula, **cambios):
    """Crea una asignacion presencial en el aula indicada."""
    datos = {
        "id_aula": aula.id_aula,
        "tipo_uso": "grado",
        "materia_codigo": "OTRA01",
        "dia_semana": 1,
        "hora_inicio": "11:00",
        "hora_fin": "13:00",
        "fecha_inicio": date(2025, 8, 4),
        "fecha_fin": date(2025, 9, 1),
        "cantidad_asistentes": 20,
        "idPeriodo": periodo.idPeriodo,
        "modalidad": "presencial",
    }
    datos.update(cambios)
    asignacion = Asignacion(**datos)
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


class TestConflictosCalendario:
    """Deteccion de conflictos y errores en la API del calendario."""

    def test_api_reporta_conflictos_de_aula(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        _crear_asignacion(
            carrera_materia_periodo["periodo"],
            asignacion_ejemplo.aula,
        )

        data = client.get("/api/asignaciones/json").get_json()

        assert data["conflictos"]
        conflicto = data["conflictos"][0]
        assert conflicto["aula"] == asignacion_ejemplo.aula.nombre
        assert conflicto["fecha"]
        assert conflicto["mensaje"]

    def test_api_reporta_dia_invalido(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        _crear_asignacion(
            carrera_materia_periodo["periodo"],
            asignacion_ejemplo.aula,
            materia_codigo="DIA-MAL",
            dia_semana=9,
        )

        data = client.get("/api/asignaciones/json").get_json()

        tipos = {error["tipo"] for error in data["errores"]}
        assert "dia_invalido" in tipos
        codigos = {
            evento["extendedProps"]["codigo"] for evento in data["eventos"]
        }
        assert "DIA-MAL" not in codigos

    def test_api_deduplica_el_conflicto_del_mismo_par(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        _crear_asignacion(
            carrera_materia_periodo["periodo"],
            asignacion_ejemplo.aula,
            materia_codigo="REPET01",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 8, 25),
        )

        data = client.get("/api/asignaciones/json").get_json()

        conflictos = data["conflictos"]
        assert len(conflictos) == 1
        conflicto = conflictos[0]
        materias = conflicto["materia1"] + " " + conflicto["materia2"]
        assert conflicto["aula"] == asignacion_ejemplo.aula.nombre
        assert "Programación I" in materias
        assert "REPET01" in materias
        horarios = {conflicto["horario1"], conflicto["horario2"]}
        assert horarios == {"10:00-12:00", "11:00-13:00"}

    def test_id_asignacion_evento_ignora_identificadores_invalidos(self):
        from modulos.programacion.calendario import _id_asignacion_evento

        assert _id_asignacion_evento({"id": "7-2025-08-04"}) == 7
        assert _id_asignacion_evento({"id": "abc-2025-08-04"}) == 0
        assert _id_asignacion_evento({"id": None}) == 0
        assert _id_asignacion_evento({}) == 0

    def test_api_reporta_fechas_invertidas(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        _crear_asignacion(
            carrera_materia_periodo["periodo"],
            asignacion_ejemplo.aula,
            materia_codigo="FECHA-MAL",
            fecha_inicio=date(2025, 11, 28),
            fecha_fin=date(2025, 8, 4),
        )

        data = client.get("/api/asignaciones/json").get_json()

        tipos = {error["tipo"] for error in data["errores"]}
        assert "fecha_invalida" in tipos
        codigos = {
            evento["extendedProps"]["codigo"] for evento in data["eventos"]
        }
        assert "FECHA-MAL" not in codigos


def _crear_aula(locacion, nombre):
    """Crea un aula en la locacion indicada."""
    aula = Aula(
        nombre=nombre,
        id_locacion=locacion.id_locacion,
        capacidad=20,
    )
    db.session.add(aula)
    db.session.commit()
    return aula


def test_api_filtra_por_locacion(
    client, asignacion_ejemplo, seed_data, carrera_materia_periodo
):
    locacion = seed_data["locaciones"][1]
    aula = _crear_aula(locacion, "A200")
    _crear_asignacion(
        carrera_materia_periodo["periodo"],
        aula,
        materia_codigo="OTRA-LOC",
    )

    data = client.get(
        "/api/asignaciones/json"
        f"?locacion={asignacion_ejemplo.aula.id_locacion}"
    ).get_json()

    codigos = {evento["extendedProps"]["codigo"] for evento in data["eventos"]}
    assert "B1234" in codigos
    assert "OTRA-LOC" not in codigos


def test_api_filtra_por_periodo(
    client, asignacion_ejemplo, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    otroPeriodo = Periodo(nombre="Otro periodo", anio=2026, cuatrimestre=1)
    db.session.add(otroPeriodo)
    db.session.commit()
    _crear_asignacion(
        otroPeriodo,
        asignacion_ejemplo.aula,
        materia_codigo="OTRO-PER",
    )

    data = client.get(
        f"/api/asignaciones/json?periodo={periodo.idPeriodo}"
    ).get_json()

    codigos = {evento["extendedProps"]["codigo"] for evento in data["eventos"]}
    assert "B1234" in codigos
    assert "OTRO-PER" not in codigos


def test_exportar_calendario_ics(client, asignacion_ejemplo):
    response = client.get("/calendario/exportar.ics")

    assert response.status_code == 200
    assert response.mimetype == "text/calendar"
    assert "attachment" in response.headers["Content-Disposition"]
    texto = response.get_data(as_text=True)
    assert "BEGIN:VCALENDAR" in texto
    assert "BEGIN:VEVENT" in texto
    assert "SUMMARY:" in texto
    assert "DTSTART:" in texto
    assert "B1234" in texto


def test_exportar_calendario_ics_omite_asignaciones_invalidas(
    client, asignacion_ejemplo, carrera_materia_periodo
):
    _crear_asignacion(
        carrera_materia_periodo["periodo"],
        asignacion_ejemplo.aula,
        materia_codigo="DIA-MAL-ICS",
        dia_semana=9,
    )

    texto = client.get("/calendario/exportar.ics").get_data(as_text=True)

    assert "DIA-MAL-ICS" not in texto


def test_helpers_ics_escapan_y_doblan_texto():
    from modulos.programacion.calendario import _ics_doblar, _ics_escapar

    assert _ics_escapar(None) == ""
    assert _ics_escapar("a,b;c\\nd") == "a\\,b\\;c\\\\nd"
    assert _ics_doblar("x" * 10) == "x" * 10
    doblada = _ics_doblar("x" * 100)
    assert "\r\n " in doblada
    assert doblada.replace("\r\n ", "") == "x" * 100


class TestColorAsignacion:
    """Color propio de eventos y asignaciones sin materia."""

    def test_color_de_asignacion_sin_materia_se_guarda(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        asignacion = _crear_asignacion(
            carrera_materia_periodo["periodo"],
            asignacion_ejemplo.aula,
            materia_codigo=None,
            tipo_uso="evento",
            evento_codigo="EVT-COLOR",
        )

        response = client.post(
            f"/api/asignacion/{asignacion.id_asignacion}/color",
            json={"color": "#AABBCC"},
        )

        assert response.status_code == 200
        assert response.get_json()["ok"] is True
        db.session.expire_all()
        guardada = db.session.get(Asignacion, asignacion.id_asignacion)
        assert guardada.color == "#aabbcc"

    def test_color_invalido_no_modifica_la_asignacion(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        asignacion = _crear_asignacion(
            carrera_materia_periodo["periodo"],
            asignacion_ejemplo.aula,
            materia_codigo=None,
            tipo_uso="evento",
            evento_codigo="EVT-COLOR",
            color="#112233",
        )

        response = client.post(
            f"/api/asignacion/{asignacion.id_asignacion}/color",
            json={"color": "rojo"},
        )

        assert response.status_code == 400
        db.session.expire_all()
        guardada = db.session.get(Asignacion, asignacion.id_asignacion)
        assert guardada.color == "#112233"

    def test_color_no_texto_es_rechazado(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        asignacion = _crear_asignacion(
            carrera_materia_periodo["periodo"],
            asignacion_ejemplo.aula,
            materia_codigo=None,
            tipo_uso="evento",
            evento_codigo="EVT-COLOR",
        )

        response = client.post(
            f"/api/asignacion/{asignacion.id_asignacion}/color",
            json={"color": 123},
        )

        assert response.status_code == 400

    def test_color_sin_campo_es_rechazado(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        asignacion = _crear_asignacion(
            carrera_materia_periodo["periodo"],
            asignacion_ejemplo.aula,
            materia_codigo=None,
            tipo_uso="evento",
            evento_codigo="EVT-COLOR",
        )

        response = client.post(
            f"/api/asignacion/{asignacion.id_asignacion}/color",
            json={},
        )

        assert response.status_code == 400

    def test_asignacion_con_materia_no_permite_color_propio(
        self, client, asignacion_ejemplo
    ):
        response = client.post(
            f"/api/asignacion/{asignacion_ejemplo.id_asignacion}/color",
            json={"color": "#aabbcc"},
        )

        assert response.status_code == 400
        db.session.expire_all()
        guardada = db.session.get(Asignacion, asignacion_ejemplo.id_asignacion)
        assert guardada.color is None

    def test_color_de_asignacion_inexistente(self, client, seed_data):
        response = client.post(
            "/api/asignacion/9999/color",
            json={"color": "#aabbcc"},
        )

        assert response.status_code == 404

    def test_api_prioriza_color_propio_sobre_el_de_materia(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        asignacion_ejemplo.color = "#123456"
        materia = db.session.get(
            Materia, carrera_materia_periodo["materia"].idMateria
        )
        materia.color = "#abcdef"
        db.session.commit()

        data = client.get("/api/asignaciones/json").get_json()
        evento = next(
            evento
            for evento in data["eventos"]
            if evento["extendedProps"]["codigo"] == "B1234"
        )

        assert evento["backgroundColor"] == "#123456"

    def test_api_usa_color_de_materia_sin_color_propio(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        materia = db.session.get(
            Materia, carrera_materia_periodo["materia"].idMateria
        )
        materia.color = "#abcdef"
        db.session.commit()

        data = client.get("/api/asignaciones/json").get_json()
        evento = next(
            evento
            for evento in data["eventos"]
            if evento["extendedProps"]["codigo"] == "B1234"
        )

        assert evento["backgroundColor"] == "#abcdef"

    def test_api_incluye_url_de_color_de_asignacion_sin_materia(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        asignacion = _crear_asignacion(
            carrera_materia_periodo["periodo"],
            asignacion_ejemplo.aula,
            materia_codigo=None,
            tipo_uso="evento",
            evento_codigo="EVT-COLOR",
        )

        data = client.get("/api/asignaciones/json").get_json()
        evento = next(
            evento
            for evento in data["eventos"]
            if evento["extendedProps"]["codigo"] == "EVT-COLOR"
        )

        assert evento["extendedProps"]["colorUrl"] == (
            f"/api/asignacion/{asignacion.id_asignacion}/color"
        )

    def test_vincular_materia_limpia_el_color_propio(
        self, app, asignacion_ejemplo
    ):
        from modulos.programacion.validacion import _actualizar_materia

        asignacion_ejemplo.idMateria = None
        asignacion_ejemplo.color = "#123456"
        db.session.commit()

        _actualizar_materia(asignacion_ejemplo, "B1234")
        db.session.commit()

        assert asignacion_ejemplo.idMateria is not None
        assert asignacion_ejemplo.color is None


def test_calendario_acepta_modalidad_valida(client, seed_data):
    response = client.get("/calendario?modalidad=presencial")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Calendario" in html
