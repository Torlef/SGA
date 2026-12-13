"""Tests de edicion y validacion de las rutas CRUD principales."""

from data.modelos import (
    Aula,
    AulaEquipamiento,
    HorarioLocacion,
    Locacion,
    Periodo,
    db,
)


class TestEditarAula:
    """Edicion de aulas y reemplazo de equipamiento."""

    def test_editar_aula_actualiza_datos_y_equipamiento(
        self, client, seed_data, aula_con_equipamiento
    ):
        aula = aula_con_equipamiento["aula"]
        locacion = aula_con_equipamiento["locacion"]
        equipamiento = seed_data["equipamientos"][1]

        response = client.post(
            f"/aulas/{aula.id_aula}/editar",
            data={
                "nombre": "B103 Editada",
                "id_locacion": str(locacion.id_locacion),
                "capacidad": "55",
                "equip_id[]": [str(equipamiento.id_equipamiento)],
                "equip_cantidad[]": ["3"],
            },
        )

        assert response.status_code == 302
        db.session.expire_all()
        actualizada = db.session.get(Aula, aula.id_aula)
        assert actualizada.nombre == "B103 Editada"
        assert actualizada.capacidad == 55
        relaciones = AulaEquipamiento.query.filter_by(
            id_aula=aula.id_aula
        ).all()
        assert len(relaciones) == 1
        assert relaciones[0].id_equipamiento == equipamiento.id_equipamiento
        assert relaciones[0].cantidad == 3

    def test_editar_aula_rechaza_nombre_duplicado(
        self, client, seed_data, aula_con_equipamiento
    ):
        aula = aula_con_equipamiento["aula"]
        locacion = aula_con_equipamiento["locacion"]
        db.session.add(
            Aula(
                nombre="B104",
                id_locacion=locacion.id_locacion,
                capacidad=20,
            )
        )
        db.session.commit()

        response = client.post(
            f"/aulas/{aula.id_aula}/editar",
            data={
                "nombre": "B104",
                "id_locacion": str(locacion.id_locacion),
                "capacidad": "40",
            },
        )

        assert response.status_code == 200
        db.session.expire_all()
        assert db.session.get(Aula, aula.id_aula).nombre == "B103"

    def test_editar_aula_rechaza_capacidad_fuera_de_rango(
        self, client, seed_data, aula_con_equipamiento
    ):
        aula = aula_con_equipamiento["aula"]
        locacion = aula_con_equipamiento["locacion"]

        response = client.post(
            f"/aulas/{aula.id_aula}/editar",
            data={
                "nombre": "B103",
                "id_locacion": str(locacion.id_locacion),
                "capacidad": "0",
            },
        )

        assert response.status_code == 200
        assert "capacidad" in response.get_data(as_text=True).lower()


class TestValidacionAulas:
    """Validaciones del formulario de aulas."""

    def _datos_aula(self, locacion, **cambios):
        datos = {
            "nombre": "Nueva Aula",
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "30",
        }
        datos.update(cambios)
        return datos

    def test_rechaza_equipamiento_repetido(self, client, seed_data):
        locacion = seed_data["locaciones"][0]
        equipamiento = seed_data["equipamientos"][0]

        response = client.post(
            "/aulas/nueva",
            data=self._datos_aula(
                locacion,
                **{
                    "equip_id[]": [
                        str(equipamiento.id_equipamiento),
                        str(equipamiento.id_equipamiento),
                    ],
                    "equip_cantidad[]": ["1", "1"],
                },
            ),
        )

        assert response.status_code == 200
        assert Aula.query.filter_by(nombre="Nueva Aula").first() is None

    def test_rechaza_cantidad_de_equipamiento_invalida(self, client, seed_data):
        locacion = seed_data["locaciones"][0]
        equipamiento = seed_data["equipamientos"][0]

        response = client.post(
            "/aulas/nueva",
            data=self._datos_aula(
                locacion,
                **{
                    "equip_id[]": [str(equipamiento.id_equipamiento)],
                    "equip_cantidad[]": ["0"],
                },
            ),
        )

        assert response.status_code == 200
        assert Aula.query.filter_by(nombre="Nueva Aula").first() is None

    def test_rechaza_adyacentes_repetidas(self, client, seed_data):
        locacion = seed_data["locaciones"][0]
        adyacente = Aula(
            nombre="B101",
            id_locacion=locacion.id_locacion,
            capacidad=20,
        )
        db.session.add(adyacente)
        db.session.commit()

        response = client.post(
            "/aulas/nueva",
            data=self._datos_aula(
                locacion,
                **{
                    "abrible": "on",
                    "id_aula_adyacente": str(adyacente.id_aula),
                    "id_aula_adyacente2": str(adyacente.id_aula),
                },
            ),
        )

        assert response.status_code == 200
        assert "deben ser distintas" in response.get_data(as_text=True)
        assert Aula.query.filter_by(nombre="Nueva Aula").first() is None

    def test_rechaza_adyacente_de_si_misma(
        self, client, seed_data, aula_con_equipamiento
    ):
        aula = aula_con_equipamiento["aula"]
        locacion = aula_con_equipamiento["locacion"]

        response = client.post(
            f"/aulas/{aula.id_aula}/editar",
            data=self._datos_aula(
                locacion,
                **{
                    "nombre": aula.nombre,
                    "capacidad": "40",
                    "abrible": "on",
                    "id_aula_adyacente": str(aula.id_aula),
                },
            ),
        )

        assert response.status_code == 200
        assert "adyacente de sí misma" in response.get_data(as_text=True)


class TestEditarLocacion:
    """Edicion de locaciones y sus horarios."""

    def test_editar_locacion_actualiza_datos_y_horarios(
        self, client, seed_data
    ):
        locacion = seed_data["locaciones"][0]

        response = client.post(
            f"/locaciones/{locacion.id_locacion}/editar",
            data={
                "nombre": "Anasagasti Renombrada",
                "direccion": "Nueva Direccion 123",
                "preferencia_uso": "Ingenierias",
                "dia_semana[]": ["1", "2"],
                "hora_apertura[]": ["09:00", "09:00"],
                "hora_cierre[]": ["20:00", "21:00"],
            },
        )

        assert response.status_code == 302
        db.session.expire_all()
        actualizada = db.session.get(Locacion, locacion.id_locacion)
        assert actualizada.nombre == "Anasagasti Renombrada"
        assert actualizada.direccion == "Nueva Direccion 123"
        horarios = HorarioLocacion.query.filter_by(
            id_locacion=locacion.id_locacion
        ).all()
        assert len(horarios) == 2
        assert {horario.dia_semana for horario in horarios} == {1, 2}

    def test_editar_locacion_rechaza_nombre_duplicado(self, client, seed_data):
        locacion = seed_data["locaciones"][0]
        nombre_original = locacion.nombre

        response = client.post(
            f"/locaciones/{locacion.id_locacion}/editar",
            data={
                "nombre": "Tacuarí",
                "direccion": "Otra direccion",
                "dia_semana[]": ["1"],
                "hora_apertura[]": ["08:00"],
                "hora_cierre[]": ["22:00"],
            },
        )

        assert response.status_code == 200
        assert "Ya existe otra locación" in response.get_data(as_text=True)
        db.session.expire_all()
        assert db.session.get(Locacion, locacion.id_locacion).nombre == (
            nombre_original
        )


class TestValidacionLocaciones:
    """Validaciones de los horarios de una locacion."""

    def _datos_locacion(self, **cambios):
        datos = {
            "nombre": "Locacion Nueva",
            "direccion": "Calle 1",
            "dia_semana[]": ["1"],
            "hora_apertura[]": ["08:00"],
            "hora_cierre[]": ["22:00"],
        }
        datos.update(cambios)
        return datos

    def test_rechaza_horario_con_cierre_anterior(self, client, seed_data):
        response = client.post(
            "/locaciones/nueva",
            data=self._datos_locacion(
                **{
                    "hora_apertura[]": ["18:00"],
                    "hora_cierre[]": ["10:00"],
                }
            ),
        )

        assert response.status_code == 200
        assert "posterior a la apertura" in response.get_data(as_text=True)
        assert Locacion.query.filter_by(nombre="Locacion Nueva").first() is None

    def test_rechaza_horario_con_formato_invalido(self, client, seed_data):
        response = client.post(
            "/locaciones/nueva",
            data=self._datos_locacion(
                **{
                    "hora_apertura[]": ["abc"],
                }
            ),
        )

        assert response.status_code == 200
        assert "formato HH:MM" in response.get_data(as_text=True)
        assert Locacion.query.filter_by(nombre="Locacion Nueva").first() is None


class TestValidacionPeriodos:
    """Validaciones del alta y edicion de periodos."""

    def test_periodo_rechaza_fechas_invertidas(self, client, seed_data):
        response = client.post(
            "/periodos",
            data={
                "nombre": "Periodo Invertido",
                "anio": "2026",
                "cuatrimestre": "1",
                "fecha_inicio": "2026-06-19",
                "fecha_fin": "2026-02-02",
            },
        )

        assert response.status_code == 302
        assert (
            Periodo.query.filter_by(nombre="Periodo Invertido").first() is None
        )

    def test_periodo_rechaza_nombre_duplicado(
        self, client, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]

        response = client.post(
            "/periodos",
            data={
                "nombre": periodo.nombre,
                "anio": "2025",
                "cuatrimestre": "2",
                "fecha_inicio": "2025-08-04",
                "fecha_fin": "2025-11-28",
            },
        )

        assert response.status_code == 302
        assert Periodo.query.filter_by(nombre=periodo.nombre).count() == 1

    def test_periodo_rechaza_cuatrimestre_invalido(self, client, seed_data):
        response = client.post(
            "/periodos",
            data={
                "nombre": "Periodo Invalido",
                "anio": "2026",
                "cuatrimestre": "3",
                "fecha_inicio": "2026-02-02",
                "fecha_fin": "2026-06-19",
            },
        )

        assert response.status_code == 302
        assert (
            Periodo.query.filter_by(nombre="Periodo Invalido").first() is None
        )


class TestFormulariosEdicion:
    """Formularios GET de edicion y alta."""

    def test_formulario_editar_aula(
        self, client, seed_data, aula_con_equipamiento
    ):
        aula = aula_con_equipamiento["aula"]

        response = client.get(f"/aulas/{aula.id_aula}/editar")

        assert response.status_code == 200
        assert aula.nombre in response.get_data(as_text=True)

    def test_formulario_editar_asignacion(self, client, asignacion_ejemplo):
        response = client.get(
            f"/asignaciones/{asignacion_ejemplo.id_asignacion}/editar"
        )
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert 'id="form-asignacion"' in html


class TestRutasInexistentes:
    """Las rutas con IDs inexistentes responden 404."""

    def test_edicion_de_registros_inexistentes(self, client, seed_data):
        rutas = [
            "/asignaciones/9999/editar",
            "/aulas/9999/editar",
            "/docentes/9999/editar",
            "/locaciones/9999/editar",
            "/materias/9999/editar",
        ]

        for ruta in rutas:
            assert client.get(ruta).status_code == 404

    def test_descarga_de_reporte_inexistente(self, client, seed_data):
        assert client.get("/reportes/9999/descargar").status_code == 404
