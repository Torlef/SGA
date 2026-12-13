"""Tests de carga de varias sesiones y frecuencias."""

from datetime import date

from data.modelos import Asignacion, Periodo, db


def _payload_sesiones(aula, periodo, sesiones, materia="B1234"):
    """Arma el formulario de varias sesiones."""
    datos = {
        "tipo_uso": "grado",
        "materia_codigo": materia,
        "idPeriodo": str(periodo.idPeriodo),
        "cantidad_asistentes": "20",
        "dia_semana[]": [],
        "hora_inicio[]": [],
        "hora_fin[]": [],
        "modalidad[]": [],
        "id_aula[]": [],
        "frecuencia_semanas[]": [],
        "fecha_inicio[]": [],
        "fecha_fin[]": [],
        "linkVirtual[]": [],
    }
    for sesion in sesiones:
        datos["dia_semana[]"].append(str(sesion["dia"]))
        datos["hora_inicio[]"].append(sesion["inicio"])
        datos["hora_fin[]"].append(sesion["fin"])
        datos["modalidad[]"].append(sesion["modalidad"])
        datos["id_aula[]"].append(
            str(sesion["id_aula"]) if sesion.get("id_aula") else ""
        )
        datos["frecuencia_semanas[]"].append(str(sesion.get("frecuencia", 1)))
        datos["fecha_inicio[]"].append(sesion["desde"])
        datos["fecha_fin[]"].append(sesion["hasta"])
        datos["linkVirtual[]"].append(sesion.get("link", ""))
    return datos


class TestSesionesMultiples:
    """Carga de varias sesiones en una sola operación."""

    def test_crea_sesiones_virtual_y_presencial(
        self, client, seed_data, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        datos = _payload_sesiones(
            aula,
            periodo,
            [
                {
                    "dia": 2,
                    "inicio": "10:00",
                    "fin": "12:00",
                    "modalidad": "virtual",
                    "desde": "2025-08-05",
                    "hasta": "2025-11-25",
                },
                {
                    "dia": 4,
                    "inicio": "14:00",
                    "fin": "16:00",
                    "modalidad": "presencial",
                    "id_aula": aula.id_aula,
                    "desde": "2025-08-07",
                    "hasta": "2025-11-27",
                },
            ],
        )

        response = client.post("/asignaciones/nueva-multiple", data=datos)

        assert response.status_code == 302
        asignaciones = Asignacion.query.filter_by(materia_codigo="B1234").all()
        assert len(asignaciones) == 2
        virtual = next(
            item for item in asignaciones if item.modalidad == "virtual"
        )
        presencial = next(
            item for item in asignaciones if item.modalidad == "presencial"
        )
        assert virtual.virtualizada is True
        assert virtual.id_aula is None
        assert presencial.virtualizada is False
        assert presencial.id_aula == aula.id_aula
        assert presencial.idPeriodo == periodo.idPeriodo

    def test_rechaza_sesiones_identicas(
        self, client, seed_data, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        sesion = {
            "dia": 2,
            "inicio": "10:00",
            "fin": "12:00",
            "modalidad": "virtual",
            "desde": "2025-08-05",
            "hasta": "2025-11-25",
        }
        datos = _payload_sesiones(aula, periodo, [sesion, dict(sesion)])

        response = client.post("/asignaciones/nueva-multiple", data=datos)

        assert response.status_code == 200
        assert "idénticas" in response.get_data(as_text=True)
        assert Asignacion.query.filter_by(materia_codigo="B1234").count() == 0

    def test_rechaza_sesiones_presenciales_superpuestas(
        self, client, seed_data, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        datos = _payload_sesiones(
            aula,
            periodo,
            [
                {
                    "dia": 2,
                    "inicio": "10:00",
                    "fin": "12:00",
                    "modalidad": "presencial",
                    "id_aula": aula.id_aula,
                    "desde": "2025-08-05",
                    "hasta": "2025-11-25",
                },
                {
                    "dia": 2,
                    "inicio": "11:00",
                    "fin": "13:00",
                    "modalidad": "presencial",
                    "id_aula": aula.id_aula,
                    "desde": "2025-08-05",
                    "hasta": "2025-11-25",
                },
            ],
        )

        response = client.post("/asignaciones/nueva-multiple", data=datos)

        assert response.status_code == 200
        assert "se pisan" in response.get_data(as_text=True)
        assert Asignacion.query.filter_by(materia_codigo="B1234").count() == 0

    def test_bisemanal_no_choca_con_semana_alterna(
        self, client, seed_data, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        datos = _payload_sesiones(
            aula,
            periodo,
            [
                {
                    "dia": 2,
                    "inicio": "10:00",
                    "fin": "12:00",
                    "modalidad": "presencial",
                    "id_aula": aula.id_aula,
                    "frecuencia": 2,
                    "desde": "2025-08-05",
                    "hasta": "2025-11-25",
                },
                {
                    "dia": 2,
                    "inicio": "10:00",
                    "fin": "12:00",
                    "modalidad": "presencial",
                    "id_aula": aula.id_aula,
                    "frecuencia": 2,
                    "desde": "2025-08-12",
                    "hasta": "2025-11-25",
                },
            ],
        )

        response = client.post("/asignaciones/nueva-multiple", data=datos)

        assert response.status_code == 302
        assert Asignacion.query.filter_by(materia_codigo="B1234").count() == 2


class TestPeriodoObligatorio:
    """La base rechaza asignaciones sin período."""

    def test_base_rechaza_asignacion_sin_periodo(self, app, seed_data):
        import pytest
        from sqlalchemy.exc import IntegrityError

        asignacion = Asignacion(
            tipo_uso="grado",
            materia_codigo="SINPER",
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
        )
        db.session.add(asignacion)

        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


class TestPeriodos:
    """Fechas reales de los periodos."""

    def test_lista_periodos(self, client, seed_data):
        response = client.get("/periodos")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "Nuevo período" in html
        assert "Fecha inicio" in html

    def test_crear_y_editar_periodo(self, client, seed_data):
        response = client.post(
            "/periodos",
            data={
                "anio": "2026",
                "tipo": "1",
                "fecha_inicio": "2026-02-02",
                "fecha_fin": "2026-06-19",
            },
        )

        assert response.status_code == 302
        periodo = Periodo.query.filter_by(nombre="1er cuatrimestre 2026").one()
        assert periodo.fecha_inicio == date(2026, 2, 2)
        assert periodo.fecha_fin == date(2026, 6, 19)

        response = client.post(
            f"/periodos/{periodo.idPeriodo}/editar",
            data={
                "anio": "2026",
                "tipo": "1",
                "fecha_inicio": "2026-02-09",
                "fecha_fin": "2026-06-26",
            },
        )

        assert response.status_code == 302
        db.session.expire_all()
        actualizado = db.session.get(Periodo, periodo.idPeriodo)
        assert actualizado.fecha_inicio == date(2026, 2, 9)
        assert actualizado.fecha_fin == date(2026, 6, 26)

    def test_formulario_usa_fechas_del_periodo(
        self, client, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        periodo.fecha_inicio = date(2026, 2, 2)
        periodo.fecha_fin = date(2026, 6, 19)
        db.session.commit()

        html = client.get("/asignaciones/nueva").get_data(as_text=True)

        assert 'data-inicio="2026-02-02"' in html
        assert 'data-fin="2026-06-19"' in html


class TestConflictosConFrecuencia:
    """Los conflictos respetan la frecuencia de cada clase."""

    def test_bisemanales_alternas_no_conflictuan(
        self, app, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        from modulos.programacion.logica import detectar_conflictos_periodo

        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        base = {
            "id_aula": aula.id_aula,
            "tipo_uso": "grado",
            "dia_semana": 2,
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_fin": date(2025, 11, 25),
            "cantidad_asistentes": 20,
            "idPeriodo": periodo.idPeriodo,
            "frecuencia_semanas": 2,
        }
        db.session.add(
            Asignacion(
                **base,
                materia_codigo="ALT01",
                fecha_inicio=date(2025, 8, 5),
            )
        )
        db.session.add(
            Asignacion(
                **base,
                materia_codigo="ALT02",
                fecha_inicio=date(2025, 8, 12),
            )
        )
        db.session.commit()

        assert detectar_conflictos_periodo(periodo.idPeriodo) == []

    def test_bisemanales_que_coinciden_conflictuan(
        self, app, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):
        from modulos.programacion.logica import detectar_conflictos_periodo

        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        base = {
            "id_aula": aula.id_aula,
            "tipo_uso": "grado",
            "dia_semana": 2,
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": date(2025, 8, 5),
            "fecha_fin": date(2025, 11, 25),
            "cantidad_asistentes": 20,
            "idPeriodo": periodo.idPeriodo,
            "frecuencia_semanas": 2,
        }
        db.session.add(Asignacion(**base, materia_codigo="ALT03"))
        db.session.add(Asignacion(**base, materia_codigo="ALT04"))
        db.session.commit()

        assert len(detectar_conflictos_periodo(periodo.idPeriodo)) == 1


class TestFrecuenciaCalendario:
    """La frecuencia se refleja en los eventos del calendario."""

    def test_bisemanal_genera_eventos_cada_dos_semanas(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        periodo = carrera_materia_periodo["periodo"]
        db.session.add(
            Asignacion(
                tipo_uso="grado",
                materia_codigo="BIS01",
                dia_semana=2,
                hora_inicio="10:00",
                hora_fin="12:00",
                fecha_inicio=date(2025, 8, 5),
                fecha_fin=date(2025, 9, 30),
                cantidad_asistentes=20,
                virtualizada=True,
                modalidad="virtual",
                frecuencia_semanas=2,
                idCarrera=carrera.idCarrera,
                idPeriodo=periodo.idPeriodo,
            )
        )
        db.session.commit()

        data = client.get("/api/asignaciones/json").get_json()
        eventos = [
            evento
            for evento in data["eventos"]
            if evento["extendedProps"]["codigo"] == "BIS01"
        ]

        assert len(eventos) == 5
        assert eventos[0]["start"][:10] == "2025-08-05"
        assert eventos[1]["start"][:10] == "2025-08-19"
        assert eventos[0]["extendedProps"]["frecuencia_semanas"] == 2


def test_sesiones_rechaza_dia_no_numerico(
    client, seed_data, aula_con_equipamiento, carrera_materia_periodo
):
    aula = aula_con_equipamiento["aula"]
    periodo = carrera_materia_periodo["periodo"]
    datos = _payload_sesiones(
        aula,
        periodo,
        [
            {
                "dia": 2,
                "inicio": "10:00",
                "fin": "12:00",
                "modalidad": "virtual",
                "desde": "2025-08-05",
                "hasta": "2025-11-25",
            }
        ],
    )
    datos["dia_semana[]"] = ["abc"]

    response = client.post("/asignaciones/nueva-multiple", data=datos)

    assert response.status_code == 200
    assert "Sesión 1" in response.get_data(as_text=True)
    assert Asignacion.query.count() == 0


def test_materia_inexistente_no_rompe_el_lote(
    client, seed_data, carrera_materia_periodo
):
    periodo = carrera_materia_periodo["periodo"]
    datos = _payload_sesiones(
        None,
        periodo,
        [
            {
                "dia": 1,
                "inicio": "10:00",
                "fin": "12:00",
                "modalidad": "virtual",
                "desde": "2025-08-04",
                "hasta": "2025-11-24",
            }
        ],
        materia="NOEXISTE",
    )

    response = client.post("/asignaciones/nueva-multiple", data=datos)

    assert response.status_code == 200
    assert Asignacion.query.count() == 0
