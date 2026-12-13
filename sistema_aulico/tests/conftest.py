"""Configuracion de fixtures para tests del Sistema de Gestion Aulica.

Proporciona fixtures reutilizables para:
    - Aplicacion Flask con SQLite en memoria
    - Cliente de pruebas HTTP
    - Base de datos con seed data
    - Datos de prueba comunes
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import date

from flask import Flask, template_rendered

from data.modelos import (
    Asignacion,
    Aula,
    AulaEquipamiento,
    Carrera,
    Equipamiento,
    HorarioLocacion,
    Locacion,
    Materia,
    Periodo,
    db,
)

BASE_DIR = os.path.join(os.path.dirname(__file__), "..")


@pytest.fixture(scope="session", autouse=True)
def plantillas_renderizadas():
    """Registra las plantillas renderizadas durante la sesion.

    Yields:
        set: Nombres de plantillas renderizadas por la suite.
    """
    nombres: set[str] = set()

    def _registrar(sender, template, context, **extra):
        nombres.add(template.name)

    template_rendered.connect(_registrar)
    yield nombres
    template_rendered.disconnect(_registrar)


def pytest_collection_modifyitems(config, items):
    """Ejecuta las pruebas de plantillas al final de la sesion.

    Args:
        config: Configuracion de pytest.
        items: Pruebas recolectadas.
    """
    modulo = "tests.test_plantillas"
    propias = [item for item in items if item.module.__name__ == modulo]
    if not propias:
        return
    resto = [item for item in items if item.module.__name__ != modulo]
    items[:] = resto + propias


@pytest.fixture
def app():
    """Crea una aplicacion Flask con SQLite en memoria para tests.

    Returns:
        Flask: Instancia configurada con BD en memoria.
    """
    app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"))
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = "test-secret-key"
    app.config["TESTING"] = True

    db.init_app(app)

    from modulos import bp

    app.register_blueprint(bp)

    with app.app_context():
        db.session.configure(expire_on_commit=False)
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """Cliente HTTP de pruebas Flask.

    Args:
        app: Fixture de aplicacion Flask.

    Returns:
        FlaskClient: Cliente para hacer requests.
    """
    return app.test_client()


@pytest.fixture
def seed_data(app):
    """Carga datos base: locaciones, horarios y equipamientos.

    Args:
        app: Fixture de aplicacion Flask.

    Returns:
        dict: Datos creados con keys "locaciones", "equipamientos".
    """
    proyector = Equipamiento(nombre="Proyector")
    pcs = Equipamiento(nombre="Computadoras")
    pizarron = Equipamiento(nombre="Pizarrón")
    db.session.add_all([proyector, pcs, pizarron])
    db.session.flush()

    loc1 = Locacion(
        nombre="Anasagasti",
        direccion="Anasagasti 1463",
        preferencia_uso="Ingenierías",
    )
    loc2 = Locacion(nombre="Tacuarí", direccion="Tacuarí 170")
    db.session.add_all([loc1, loc2])
    db.session.flush()

    for loc in [loc1, loc2]:
        for dia in range(1, 6):
            db.session.add(
                HorarioLocacion(
                    id_locacion=loc.id_locacion,
                    dia_semana=dia,
                    hora_apertura="08:00",
                    hora_cierre="22:00",
                )
            )
        db.session.add(
            HorarioLocacion(
                id_locacion=loc.id_locacion,
                dia_semana=6,
                hora_apertura="08:00",
                hora_cierre="14:00",
            )
        )
    db.session.flush()
    db.session.commit()

    return {
        "locaciones": [loc1, loc2],
        "equipamientos": [proyector, pcs, pizarron],
    }


@pytest.fixture
def aula_con_equipamiento(app, seed_data):
    """Crea un aula con equipamiento para tests.

    Args:
        app: Fixture de aplicacion Flask.
        seed_data: Fixture con datos base.

    Returns:
        dict: Aula creada con su equipamiento.
    """
    locacion = seed_data["locaciones"][0]
    proyector = seed_data["equipamientos"][0]

    aula = Aula(
        nombre="B103",
        id_locacion=locacion.id_locacion,
        capacidad=40,
        esPosgrado=False,
    )
    db.session.add(aula)
    db.session.flush()

    aula_equip = AulaEquipamiento(
        id_aula=aula.id_aula,
        id_equipamiento=proyector.id_equipamiento,
        cantidad=1,
    )
    db.session.add(aula_equip)
    db.session.commit()

    return {"aula": aula, "locacion": locacion, "equipamiento": proyector}


@pytest.fixture
def aula_posgrado(app, seed_data):
    """Crea un aula de posgrado para tests.

    Args:
        app: Fixture de aplicacion Flask.
        seed_data: Fixture con datos base.

    Returns:
        Aula: Aula de posgrado creada.
    """
    locacion = seed_data["locaciones"][0]
    aula = Aula(
        nombre="Sala Posgrado",
        id_locacion=locacion.id_locacion,
        capacidad=20,
        esPosgrado=True,
    )
    db.session.add(aula)
    db.session.commit()
    return aula


@pytest.fixture
def carrera_materia_periodo(app):
    """Crea carrera, materia y periodo de prueba.

    Args:
        app: Fixture de aplicacion Flask.

    Returns:
        dict: Objetos creados.
    """
    carrera = Carrera(nombre="Ingeniería en Computación", codigo="IC")
    db.session.add(carrera)
    db.session.flush()

    materia = Materia(
        codigoSiu="B1234",
        nombre="Programación I",
        idCarrera=carrera.idCarrera,
        regimen="cuatrimestral",
    )
    db.session.add(materia)
    db.session.flush()

    periodo = Periodo(nombre="2do cuatrimestre 2025", anio=2025, cuatrimestre=2)
    db.session.add(periodo)
    db.session.commit()

    return {"carrera": carrera, "materia": materia, "periodo": periodo}


@pytest.fixture
def asignacion_ejemplo(app, aula_con_equipamiento, carrera_materia_periodo):
    """Crea una asignacion de ejemplo para tests.

    Args:
        app: Fixture de aplicacion Flask.
        aula_con_equipamiento: Fixture con aula.
        carrera_materia_periodo: Fixture con carrera/materia/periodo.

    Returns:
        Asignacion: Asignacion creada.
    """
    aula = aula_con_equipamiento["aula"]
    carrera = carrera_materia_periodo["carrera"]
    materia = carrera_materia_periodo["materia"]
    periodo = carrera_materia_periodo["periodo"]

    asignacion = Asignacion(
        id_aula=aula.id_aula,
        tipo_uso="grado",
        materia_codigo=materia.codigoSiu,
        docente_responsable="Dr. Test",
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=30,
        idCarrera=carrera.idCarrera,
        idMateria=materia.idMateria,
        idPeriodo=periodo.idPeriodo,
        tipoComision="Teórico",
        cupo=40,
    )
    db.session.add(asignacion)
    db.session.commit()
    return asignacion
