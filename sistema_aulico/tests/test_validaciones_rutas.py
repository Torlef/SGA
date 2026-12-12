"""Pruebas de validaciones aplicadas en las rutas academicas."""

from datetime import date

from data.modelos import Asignacion, Docente, Materia, db
from modulos.academico.academia import _errores_campos_materia


def _datos_materia(carrera, **cambios):
    datos = {
        "codigoSiu": "INF301",
        "nombre": "Materia de prueba",
        "idCarrera": str(carrera.idCarrera),
        "regimen": "cuatrimestral",
        "modalidad": "presencial",
    }
    datos.update(cambios)
    return datos


def _datos_docente(**cambios):
    datos = {
        "nombre": "Juan Pérez",
        "email": "juan@unrn.edu.ar",
        "telefono": "+54 9 294 462-3333",
        "legajo": "12345",
        "activo": "on",
    }
    datos.update(cambios)
    return datos


class TestValidacionMateria:
    def test_rechaza_codigo_con_formato_invalido(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        response = client.post(
            "/materias/nueva",
            data=_datos_materia(carrera, codigoSiu="INF30"),
        )

        assert response.status_code == 200
        assert "1 a 3 letras" in response.get_data(as_text=True)
        assert Materia.query.filter_by(codigoSiu="INF30").first() is None

    def test_normaliza_codigo_a_mayusculas(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        response = client.post(
            "/materias/nueva",
            data=_datos_materia(carrera, codigoSiu=" inf301 "),
        )

        assert response.status_code == 302
        assert Materia.query.filter_by(codigoSiu="INF301").one()

    def test_guarda_plan_y_periodo_de_dictado(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        periodo = carrera_materia_periodo["periodo"]
        response = client.post(
            "/materias/nueva",
            data=_datos_materia(
                carrera,
                codigoSiu="PLA101",
                anioPlan="2",
                cuatrimestrePlan="1",
                idPeriodoDictado=str(periodo.idPeriodo),
            ),
        )

        assert response.status_code == 302
        materia = Materia.query.filter_by(codigoSiu="PLA101").one()
        assert materia.anioPlan == 2
        assert materia.cuatrimestrePlan == 1
        assert materia.idPeriodoDictado == periodo.idPeriodo

    def test_rechaza_anio_de_plan_fuera_de_rango(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        response = client.post(
            "/materias/nueva",
            data=_datos_materia(carrera, anioPlan="99"),
        )

        assert response.status_code == 200
        assert "año del plan" in response.get_data(as_text=True)

    def test_rechaza_cuatrimestre_invalido(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        response = client.post(
            "/materias/nueva",
            data=_datos_materia(carrera, cuatrimestrePlan="9"),
        )

        assert response.status_code == 200
        assert "cuatrimestre del plan" in response.get_data(as_text=True)

    def test_rechaza_periodo_de_dictado_inexistente(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        response = client.post(
            "/materias/nueva",
            data=_datos_materia(carrera, idPeriodoDictado="9999"),
        )

        assert response.status_code == 200
        assert "período de dictado" in response.get_data(as_text=True)

    def test_mapea_errores_de_materia(self):
        assert _errores_campos_materia(None) == {}
        assert _errores_campos_materia("otro error") == {}
        assert "cuatrimestrePlan" in _errores_campos_materia(
            "El cuatrimestre del plan no es válido."
        )
        assert "idPeriodoDictado" in _errores_campos_materia(
            "El período de dictado seleccionado no existe."
        )


class TestCreacionAsignacion:
    def test_vincula_materia_y_carrera(
        self,
        client,
        seed_data,
        carrera_materia_periodo,
        aula_con_equipamiento,
    ):
        materia = carrera_materia_periodo["materia"]
        periodo = carrera_materia_periodo["periodo"]
        aula = aula_con_equipamiento["aula"]
        response = client.post(
            "/asignaciones/nueva",
            data={
                "tipo_uso": "grado",
                "materia_codigo": materia.codigoSiu,
                "idPeriodo": str(periodo.idPeriodo),
                "fecha_inicio": "2025-08-04",
                "fecha_fin": "2025-11-28",
                "modalidad": "presencial",
                "id_aula": str(aula.id_aula),
                "dia_semana": "1",
                "hora_inicio": "10:00",
                "hora_fin": "12:00",
                "cantidad_asistentes": "20",
                "frecuencia_semanas": "1",
            },
        )

        assert response.status_code == 302
        asignacion = Asignacion.query.one()
        assert asignacion.idMateria == materia.idMateria
        assert asignacion.idCarrera == materia.idCarrera

    def test_advertencia_materia_inexistente(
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
            data={
                "tipo_uso": "grado",
                "materia_codigo": "NOX101",
                "idPeriodo": str(periodo.idPeriodo),
                "fecha_inicio": "2025-08-04",
                "fecha_fin": "2025-11-28",
                "modalidad": "presencial",
                "id_aula": str(aula.id_aula),
                "dia_semana": "1",
                "hora_inicio": "10:00",
                "hora_fin": "12:00",
                "cantidad_asistentes": "20",
                "frecuencia_semanas": "1",
            },
            follow_redirects=True,
        )

        assert "no existe" in response.get_data(as_text=True)
        assert Asignacion.query.count() == 0


class TestValidacionDocente:
    def test_rechaza_nombre_de_una_palabra(self, client, seed_data):
        response = client.post(
            "/docentes/nuevo", data=_datos_docente(nombre="Juan")
        )

        assert response.status_code == 200
        assert "nombre y apellido" in response.get_data(as_text=True)
        assert Docente.query.count() == 0

    def test_rechaza_legajo_con_letras(self, client, seed_data):
        response = client.post(
            "/docentes/nuevo", data=_datos_docente(legajo="ABC")
        )

        assert response.status_code == 200
        assert "1 y 5" in response.get_data(as_text=True)

    def test_rechaza_email_invalido(self, client, seed_data):
        response = client.post(
            "/docentes/nuevo", data=_datos_docente(email="juan")
        )

        assert response.status_code == 200
        assert "correo válido" in response.get_data(as_text=True)

    def test_rechaza_telefono_invalido(self, client, seed_data):
        response = client.post(
            "/docentes/nuevo", data=_datos_docente(telefono="123")
        )

        assert response.status_code == 200
        assert "teléfono" in response.get_data(as_text=True)

    def test_acepta_datos_validos(self, client, seed_data):
        response = client.post("/docentes/nuevo", data=_datos_docente())

        assert response.status_code == 302
        docente = Docente.query.one()
        assert docente.nombre == "Juan Pérez"
        assert docente.legajo == "12345"
        assert docente.email == "juan@unrn.edu.ar"
        assert docente.telefono == "+54 9 294 462-3333"


def test_acepta_materia_sin_codigo_por_id(
    client,
    seed_data,
    carrera_materia_periodo,
    aula_con_equipamiento,
):
    carrera = carrera_materia_periodo["carrera"]
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]
    materia = Materia(
        codigoSiu=None,
        nombre="Materia sin código",
        idCarrera=carrera.idCarrera,
        modalidad="presencial",
    )
    db.session.add(materia)
    db.session.commit()

    response = client.post(
        "/asignaciones/nueva",
        data={
            "tipo_uso": "grado",
            "materia_codigo": "",
            "idMateria": str(materia.idMateria),
            "idPeriodo": str(periodo.idPeriodo),
            "fecha_inicio": "2025-08-05",
            "fecha_fin": "2025-11-25",
            "modalidad": "presencial",
            "id_aula": str(aula.id_aula),
            "dia_semana": str(date(2025, 8, 5).isoweekday()),
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "cantidad_asistentes": "20",
            "frecuencia_semanas": "1",
        },
    )

    assert response.status_code == 302
    asignacion = Asignacion.query.one()
    assert asignacion.idMateria == materia.idMateria
    assert asignacion.materia_codigo is None
    assert asignacion.idCarrera == carrera.idCarrera


def test_rechaza_id_materia_inexistente(
    client,
    seed_data,
    carrera_materia_periodo,
    aula_con_equipamiento,
):
    periodo = carrera_materia_periodo["periodo"]
    aula = aula_con_equipamiento["aula"]

    response = client.post(
        "/asignaciones/nueva",
        data={
            "tipo_uso": "grado",
            "materia_codigo": "",
            "idMateria": "999999",
            "idPeriodo": str(periodo.idPeriodo),
            "fecha_inicio": "2025-08-05",
            "fecha_fin": "2025-11-25",
            "modalidad": "presencial",
            "id_aula": str(aula.id_aula),
            "dia_semana": "2",
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "cantidad_asistentes": "20",
            "frecuencia_semanas": "1",
        },
    )

    assert response.status_code == 200
    assert "La materia seleccionada no existe" in response.get_data(
        as_text=True
    )
    assert Asignacion.query.count() == 0


def test_crea_materia_sin_codigo(
    client,
    seed_data,
    carrera_materia_periodo,
):
    carrera = carrera_materia_periodo["carrera"]

    response = client.post(
        "/materias/nueva",
        data=_datos_materia(
            carrera, codigoSiu="", nombre="Materia sin código manual"
        ),
    )

    assert response.status_code == 302
    materia = Materia.query.filter_by(nombre="Materia sin código manual").one()
    assert materia.codigoSiu is None
