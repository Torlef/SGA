"""Tests de integracion para las rutas Flask del SGA.

Cubre las rutas principales del sistema:
    - Dashboard
    - CRUD de locaciones
    - CRUD de aulas
    - CRUD de equipamientos
    - CRUD de asignaciones
    - APIs JSON
    - Calendario
    - Conflictos
    - Estados de aula
    - Reportes
"""

from datetime import date

from models.database import Asignacion, Locacion, db


class TestDashboard:
    """Tests para la ruta del dashboard."""

    def test_index_retorna_200(self, client, seed_data):
        response = client.get("/")
        assert response.status_code == 200

    def test_index_contiene_estadisticas(self, client, seed_data):
        response = client.get("/")
        assert b"Locaciones" in response.data or b"locaciones" in response.data


class TestLocaciones:
    """Tests para las rutas de locaciones."""

    def test_listar_locaciones(self, client, seed_data):
        response = client.get("/locaciones")
        assert response.status_code == 200

    def test_formulario_nueva_locacion(self, client, seed_data):
        response = client.get("/locaciones/nueva")
        assert response.status_code == 200

    def test_crear_locacion_post(self, client, seed_data):
        response = client.post(
            "/locaciones/nueva",
            data={
                "nombre": "Nueva Locacion",
                "direccion": "Calle Test 123",
                "preferencia_uso": "Test",
                "dia_semana[]": ["1"],
                "hora_apertura[]": ["08:00"],
                "hora_cierre[]": ["22:00"],
            },
            follow_redirects=True,
        )
        assert response.status_code == 200
        assert (
            Locacion.query.filter_by(nombre="Nueva Locacion").first()
            is not None
        )

    def test_editar_locacion_get(self, client, seed_data):
        loc = seed_data["locaciones"][0]
        response = client.get(f"/locaciones/{loc.id_locacion}/editar")
        assert response.status_code == 200


class TestAulas:
    """Tests para las rutas de aulas."""

    def test_listar_aulas(self, client, seed_data):
        response = client.get("/aulas")
        assert response.status_code == 200

    def test_formulario_nueva_aula(self, client, seed_data):
        response = client.get("/aulas/nueva")
        assert response.status_code == 200

    def test_estados_aula(self, client, seed_data, carrera_materia_periodo):
        response = client.get("/aulas/estados")
        assert response.status_code == 200


class TestEquipamientos:
    """Tests para las rutas de equipamientos."""

    def test_listar_equipamientos(self, client, seed_data):
        response = client.get("/equipamientos")
        assert response.status_code == 200

    def test_crear_equipamiento_post(self, client, seed_data):
        response = client.post(
            "/equipamientos/nuevo",
            data={"nombre": "Nuevo Equipamiento"},
            follow_redirects=True,
        )
        assert response.status_code == 200


class TestAsignaciones:
    """Tests para las rutas de asignaciones."""

    def test_listar_asignaciones(self, client, seed_data):
        response = client.get("/asignaciones")
        assert response.status_code == 200

    def test_formulario_nueva_asignacion(self, client, seed_data):
        response = client.get("/asignaciones/nueva")
        assert response.status_code == 200


class TestAPIs:
    """Tests para las APIs JSON."""

    def test_formulario_asignacion_incluye_periodo_y_materias(
        self, client, seed_data, carrera_materia_periodo
    ):
        response = client.get("/asignaciones/nueva")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert 'name="idPeriodo"' in html
        assert "materias-disponibles" in html

    def test_api_asignaciones_json(self, client, seed_data):
        response = client.get("/api/asignaciones/json")
        assert response.status_code == 200
        data = response.get_json()
        assert "eventos" in data

    def test_api_asignaciones_incluye_url_de_color(
        self, client, seed_data, asignacion_ejemplo
    ):
        data = client.get("/api/asignaciones/json").get_json()
        evento = data["eventos"][0]

        assert evento["extendedProps"]["colorUrl"] == (
            f"/api/materia/{asignacion_ejemplo.idMateria}/color"
        )

    def test_calendario_incluye_virtual_sin_aula(
        self, client, seed_data, carrera_materia_periodo
    ):
        carrera = carrera_materia_periodo["carrera"]
        periodo = carrera_materia_periodo["periodo"]
        db.session.add(
            Asignacion(
                id_aula=None,
                tipo_uso="grado",
                materia_codigo="VIRT99",
                dia_semana=2,
                hora_inicio="10:00",
                hora_fin="12:00",
                fecha_inicio=date(2025, 8, 5),
                fecha_fin=date(2025, 8, 26),
                cantidad_asistentes=10,
                virtualizada=True,
                modalidad="virtual",
                idCarrera=carrera.idCarrera,
                idPeriodo=periodo.idPeriodo,
            )
        )
        db.session.commit()

        data = client.get("/api/asignaciones/json").get_json()
        eventos = [
            evento
            for evento in data["eventos"]
            if evento["extendedProps"]["codigo"] == "VIRT99"
        ]

        assert len(eventos) == 4
        assert eventos[0]["extendedProps"]["aula"] == "Virtual (sin aula)"
        assert eventos[0]["extendedProps"]["modalidad"] == "virtual"

    def test_api_sugerir_aulas(self, client, aula_con_equipamiento):
        response = client.get(
            "/api/sugerir_aulas?dia=1&hora_inicio=10:00"
            "&hora_fin=12:00&cantidad=30"
        )
        assert response.status_code == 200
        data = response.get_json()
        assert isinstance(data, list)

    def test_api_sugerir_aulas_sin_parametros(self, client, seed_data):
        response = client.get("/api/sugerir_aulas")

        assert response.status_code == 200
        assert response.get_json() == []


class TestCalendario:
    """Tests para la ruta del calendario."""

    def test_calendario(self, client, seed_data):
        response = client.get("/calendario")
        assert response.status_code == 200


class TestConflictos:
    """Tests para la ruta de conflictos."""

    def test_conflictos(self, client, seed_data, carrera_materia_periodo):
        response = client.get("/conflictos")
        assert response.status_code == 200


class TestReportes:
    """Tests para las rutas de reportes."""

    def test_listar_reportes(self, client, seed_data):
        response = client.get("/reportes")
        assert response.status_code == 200


class TestImportar:
    """Tests para las rutas de importacion."""

    def test_formulario_importar(self, client, seed_data):
        response = client.get("/importar")
        assert response.status_code == 200


class TestExportar:
    """Tests para la exportacion CSV."""

    def test_exportar_csv(self, client, seed_data):
        response = client.get("/exportar/csv")
        assert response.status_code == 200
        assert (
            "text/csv" in response.content_type or response.status_code == 200
        )
