"""Tests de eventos con fecha específica."""

from datetime import date

from data.modelos import Asignacion


def _payload_evento(periodo, aula, **cambios):
    datos = {
        "tipo_uso": "evento",
        "evento_codigo": "EVT01",
        "docente_responsable": "Organizador",
        "dia_semana": "1",
        "hora_inicio": "10:00",
        "hora_fin": "12:00",
        "fecha_inicio": "2026-08-03",
        "fecha_fin": "2026-08-03",
        "idPeriodo": str(periodo.idPeriodo),
        "cantidad_asistentes": "20",
        "id_aula": str(aula.id_aula),
        "modalidad": "presencial",
        "evento_dia_especifico": "on",
        "fecha_evento": "2026-08-06",
    }
    datos.update(cambios)
    return datos


class TestEventoDiaEspecifico:
    """Un evento puede fijarse a una fecha concreta."""

    def test_crea_evento_en_fecha_especifica(
        self,
        client,
        seed_data,
        carrera_materia_periodo,
        aula_con_equipamiento,
    ):
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]

        response = client.post(
            "/asignaciones/nueva",
            data=_payload_evento(
                periodo,
                aula,
                materia_codigo="B1234",
                tipoComision="Teórico",
                cupo="30",
                promociona="SI",
                nota="8",
                auxiliar="Auxiliar de prueba",
            ),
        )

        assert response.status_code == 302
        evento = Asignacion.query.filter_by(evento_codigo="EVT01").one()
        assert evento.fecha_inicio == date(2026, 8, 6)
        assert evento.fecha_fin == date(2026, 8, 6)
        assert evento.dia_semana == 4
        assert evento.frecuencia_semanas == 1
        assert evento.id_aula == aula.id_aula
        for campo in (
            "materia_codigo",
            "idMateria",
            "idCarrera",
            "tipoComision",
            "cupo",
            "promociona",
            "nota",
            "auxiliar",
        ):
            assert getattr(evento, campo) is None

    def test_evento_multiple_limpia_campos_de_materia(
        self,
        client,
        seed_data,
        carrera_materia_periodo,
        aula_con_equipamiento,
    ):
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]

        response = client.post(
            "/asignaciones/nueva-multiple",
            data={
                "tipo_uso": "evento",
                "evento_codigo": "EVT-MULTI",
                "materia_codigo": "B1234",
                "tipoComision": "Teórico",
                "cupo": "30",
                "promociona": "SI",
                "nota": "8",
                "auxiliar": "Auxiliar de prueba",
                "idPeriodo": str(periodo.idPeriodo),
                "cantidad_asistentes": "20",
                "dia_semana[]": ["1"],
                "hora_inicio[]": ["10:00"],
                "hora_fin[]": ["12:00"],
                "modalidad[]": ["presencial"],
                "id_aula[]": [str(aula.id_aula)],
                "frecuencia_semanas[]": ["1"],
                "fecha_inicio[]": ["2026-08-03"],
                "fecha_fin[]": ["2026-08-31"],
                "linkVirtual[]": [""],
            },
        )

        assert response.status_code == 302
        evento = Asignacion.query.filter_by(evento_codigo="EVT-MULTI").one()
        for campo in (
            "materia_codigo",
            "idMateria",
            "idCarrera",
            "tipoComision",
            "cupo",
            "promociona",
            "nota",
            "auxiliar",
        ):
            assert getattr(evento, campo) is None

    def test_calendario_muestra_un_solo_evento(
        self,
        client,
        seed_data,
        carrera_materia_periodo,
        aula_con_equipamiento,
    ):
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]
        client.post("/asignaciones/nueva", data=_payload_evento(periodo, aula))

        data = client.get("/api/asignaciones/json").get_json()
        eventos = [
            evento
            for evento in data["eventos"]
            if evento["extendedProps"]["codigo"] == "EVT01"
            and evento["extendedProps"]["tipo_uso"] == "evento"
        ]

        assert len(eventos) == 1
        assert eventos[0]["start"][:10] == "2026-08-06"
        evento = Asignacion.query.filter_by(evento_codigo="EVT01").one()
        assert eventos[0]["extendedProps"]["colorUrl"] == (
            f"/api/asignacion/{evento.id_asignacion}/color"
        )

    def test_fecha_especifica_solo_aplica_a_eventos(
        self,
        client,
        seed_data,
        carrera_materia_periodo,
        aula_con_equipamiento,
    ):
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]
        materia = carrera_materia_periodo["materia"]
        datos = _payload_evento(
            periodo,
            aula,
            tipo_uso="grado",
            materia_codigo=materia.codigoSiu,
            evento_codigo="",
        )

        response = client.post("/asignaciones/nueva", data=datos)

        assert response.status_code == 302
        asignacion = Asignacion.query.filter_by(
            materia_codigo=materia.codigoSiu
        ).one()
        assert asignacion.fecha_inicio == date(2026, 8, 3)
        assert asignacion.fecha_fin == date(2026, 8, 3)
        assert asignacion.dia_semana == 1

    def test_rechaza_evento_especifico_sin_fecha(
        self,
        client,
        seed_data,
        carrera_materia_periodo,
        aula_con_equipamiento,
    ):
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]
        datos = _payload_evento(periodo, aula, fecha_evento="")

        response = client.post("/asignaciones/nueva", data=datos)

        assert response.status_code == 200
        assert "fecha del evento" in response.get_data(as_text=True).lower()
        assert Asignacion.query.filter_by(evento_codigo="EVT01").count() == 0

    def test_evento_permite_codigo_de_materia_inexistente(
        self,
        client,
        seed_data,
        carrera_materia_periodo,
        aula_con_equipamiento,
    ):
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]
        datos = _payload_evento(periodo, aula, materia_codigo="NOEXISTE")

        response = client.post("/asignaciones/nueva", data=datos)

        assert response.status_code == 302
        asignacion = Asignacion.query.filter_by(evento_codigo="EVT01").one()
        assert asignacion.materia_codigo is None
        assert asignacion.idMateria is None
