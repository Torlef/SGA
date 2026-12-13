"""Tests del armado de la aplicacion y de los datos iniciales."""

import os
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


def _crear_aplicacion(tmp_path, monkeypatch):
    """Crea la aplicacion con rutas temporales y credenciales de prueba."""
    import app as app_module

    monkeypatch.setattr(app_module, "get_base_path", lambda: str(RAIZ))
    monkeypatch.setattr(app_module, "get_data_path", lambda: str(tmp_path))
    monkeypatch.setattr(app_module, "_cargar_env_local", lambda: None)
    monkeypatch.setenv("SGA_SECRET_KEY", "clave-de-prueba")
    return app_module.create_app()


def test_create_app_configura_csrf_y_secret(tmp_path, monkeypatch):
    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)

    assert aplicacion.config["CSRF_ENABLED"] is True
    assert aplicacion.config["SECRET_KEY"] == "clave-de-prueba"
    assert os.path.exists(os.path.join(str(tmp_path), "gestion_aulica.db"))
    assert os.path.isdir(os.path.join(str(tmp_path), "reportes"))


def test_create_app_crea_seeds_idempotentes(tmp_path, monkeypatch):
    import app as app_module
    from data.modelos import Equipamiento, HorarioLocacion, Locacion

    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)

    with aplicacion.app_context():
        assert Locacion.query.count() == 3
        assert Equipamiento.query.count() == 4
        assert HorarioLocacion.query.count() == 18

        app_module._seed_data()

        assert Locacion.query.count() == 3
        assert Equipamiento.query.count() == 4


def test_create_app_configura_limite_y_cabeceras(tmp_path, monkeypatch):
    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)

    assert aplicacion.config["MAX_CONTENT_LENGTH"] == 10 * 1024 * 1024

    respuesta = aplicacion.test_client().get("/")
    assert respuesta.headers["X-Content-Type-Options"] == "nosniff"
    assert respuesta.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert "default-src 'self'" in respuesta.headers["Content-Security-Policy"]


def test_create_app_configura_cookies_de_sesion(tmp_path, monkeypatch):
    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)

    assert aplicacion.config["SESSION_COOKIE_HTTPONLY"] is True
    assert aplicacion.config["SESSION_COOKIE_SAMESITE"] == "Lax"
    assert aplicacion.config["SESSION_COOKIE_SECURE"] is False

    respuesta = aplicacion.test_client().get("/")
    cookies = respuesta.headers.getlist("Set-Cookie")
    assert any("HttpOnly" in cookie for cookie in cookies)
    assert any("SameSite=Lax" in cookie for cookie in cookies)


def test_create_app_usa_cookies_secure_con_https(tmp_path, monkeypatch):
    monkeypatch.setenv("SGA_COOKIE_SECURE", "1")

    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)

    assert aplicacion.config["SESSION_COOKIE_SECURE"] is True
    respuesta = aplicacion.test_client().get("/")
    cookies = respuesta.headers.getlist("Set-Cookie")
    assert any("Secure" in cookie for cookie in cookies)


def test_create_app_crea_respaldo_automatico(tmp_path, monkeypatch):
    from modulos.admin.respaldos import respaldar_al_iniciar

    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)
    directorio = os.path.join(str(tmp_path), "backups")
    respaldos = [
        nombre
        for nombre in os.listdir(directorio)
        if nombre.startswith("backup_") and nombre.endswith(".db")
    ]

    assert len(respaldos) == 1
    with aplicacion.app_context():
        assert respaldar_al_iniciar() is None


def test_create_app_genera_log_de_arranque(tmp_path, monkeypatch):
    _crear_aplicacion(tmp_path, monkeypatch)

    ruta = os.path.join(str(tmp_path), "sga.log")
    assert os.path.exists(ruta)
    with open(ruta, encoding="utf-8") as archivo:
        assert "Locaciones y equipamientos base cargados" in archivo.read()


def test_configurar_logging_usa_archivo_rotativo(tmp_path):
    from logging.handlers import RotatingFileHandler

    from core.registro import configurar_logging

    logger = configurar_logging(str(tmp_path))

    assert any(
        isinstance(manejador, RotatingFileHandler)
        for manejador in logger.handlers
    )


def test_configurar_logging_respeta_el_nivel(tmp_path, monkeypatch):
    import logging

    from core.registro import configurar_logging

    monkeypatch.setenv("SGA_LOG_LEVEL", "ERROR")

    logger = configurar_logging(str(tmp_path))

    assert logger.level == logging.ERROR


def test_configurar_sqlite_activa_wal_y_claves_foraneas(tmp_path):
    from sqlalchemy import create_engine, text

    from data.modelos import ESPERA_SQLITE_MS, configurar_sqlite

    engine = create_engine(f"sqlite:///{tmp_path / 'pragma.db'}")
    configurar_sqlite(engine)

    with engine.connect() as conexion:
        assert conexion.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert conexion.execute(text("PRAGMA foreign_keys")).scalar() == 1
        assert (
            conexion.execute(text("PRAGMA busy_timeout")).scalar()
            == ESPERA_SQLITE_MS
        )


def test_iniciar_servidor_usa_waitress(monkeypatch):
    import app as app_module

    llamada = {}

    def servir(aplicacion, **opciones):
        llamada["aplicacion"] = aplicacion
        llamada.update(opciones)

    monkeypatch.setattr("waitress.serve", servir)

    app_module.iniciar_servidor("aplicacion", 5050, False)

    assert llamada["aplicacion"] == "aplicacion"
    assert llamada["host"] == "127.0.0.1"
    assert llamada["port"] == 5050


def test_iniciar_servidor_debug_usa_flask(monkeypatch):
    from flask import Flask

    import app as app_module

    aplicacion = Flask(__name__)
    llamada = {}
    monkeypatch.setattr(
        aplicacion,
        "run",
        lambda **opciones: llamada.update(opciones),
    )

    app_module.iniciar_servidor(aplicacion, 5051, True)

    assert llamada["debug"] is True
    assert llamada["port"] == 5051


def _migrar_base(ruta, revision):
    """Aplica migraciones hasta una revision sobre un archivo SQLite."""
    from alembic import command
    from alembic.config import Config

    config = Config(str(RAIZ / "alembic.ini"))
    config.set_main_option("script_location", str(RAIZ / "data" / "migrations"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{ruta}")
    command.upgrade(config, revision)


def _columnas_asignacion(ruta):
    """Devuelve las columnas actuales de la tabla asignacion."""
    import sqlite3

    conexion = sqlite3.connect(ruta)
    try:
        columnas = conexion.execute("PRAGMA table_info(asignacion)")
        return [fila[1] for fila in columnas]
    finally:
        conexion.close()


def test_create_app_migra_una_base_en_la_revision_inicial(
    tmp_path, monkeypatch
):
    import sqlite3

    from app import REVISION_INICIAL

    ruta = tmp_path / "gestion_aulica.db"
    _migrar_base(ruta, REVISION_INICIAL)

    conexion = sqlite3.connect(ruta)
    conexion.execute(
        "INSERT INTO locacion (nombre, direccion) VALUES ('Legacy', 'Calle 1')"
    )
    conexion.commit()
    conexion.close()

    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)

    with aplicacion.app_context():
        from data.modelos import Locacion

        assert Locacion.query.filter_by(nombre="Legacy").count() == 1

    assert "id_docente" in _columnas_asignacion(ruta)


def test_create_app_estampa_una_base_sin_alembic_version(tmp_path, monkeypatch):
    import sqlite3

    from app import REVISION_INICIAL

    ruta = tmp_path / "gestion_aulica.db"
    _migrar_base(ruta, REVISION_INICIAL)

    conexion = sqlite3.connect(ruta)
    conexion.execute("DROP TABLE alembic_version")
    conexion.execute(
        "INSERT INTO locacion (nombre, direccion) "
        "VALUES ('Sin version', 'Calle 2')"
    )
    conexion.commit()
    conexion.close()

    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)

    with aplicacion.app_context():
        from data.modelos import Locacion

        assert Locacion.query.filter_by(nombre="Sin version").count() == 1

    assert "id_docente" in _columnas_asignacion(ruta)


def test_prevalidar_migracion_detecta_legajos_duplicados(tmp_path, monkeypatch):
    import app as app_module
    from data.modelos import Carrera, Docente, Materia, db

    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)
    with aplicacion.app_context():
        carrera = Carrera(nombre="Carrera duplicada", codigo="CD")
        db.session.add(carrera)
        db.session.commit()
        with db.engine.connect() as conexion:
            conexion.exec_driver_sql("DROP INDEX ux_docente_legajo")
            conexion.exec_driver_sql("DROP INDEX ux_materia_codigo")
            conexion.commit()
        db.session.add_all(
            [
                Docente(nombre="Docente Uno", legajo="12345"),
                Docente(nombre="Docente Dos", legajo="12345"),
                Materia(
                    codigoSiu="DUP101",
                    nombre="Materia Duplicada Uno",
                    idCarrera=carrera.idCarrera,
                    modalidad="presencial",
                ),
                Materia(
                    codigoSiu="DUP101",
                    nombre="Materia Duplicada Dos",
                    idCarrera=carrera.idCarrera,
                    modalidad="presencial",
                ),
            ]
        )
        db.session.commit()

        with pytest.raises(RuntimeError, match="duplicados"):
            app_module._prevalidar_migracion(
                os.path.join(str(tmp_path), "gestion_aulica.db")
            )


def test_respaldar_antes_de_migrar_omite_base_actual(tmp_path, monkeypatch):
    import app as app_module

    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)
    carpeta = tmp_path / "backups"
    antes = sorted(carpeta.glob("*.db")) if carpeta.exists() else []

    with aplicacion.app_context():
        app_module._respaldar_pre_migracion(
            os.path.join(str(tmp_path), "gestion_aulica.db")
        )

    despues = sorted(carpeta.glob("*.db")) if carpeta.exists() else []
    assert despues == antes


def test_respaldar_antes_de_migrar_no_interrumpe_si_falla(
    tmp_path, monkeypatch
):
    import sqlite3

    import app as app_module

    aplicacion = _crear_aplicacion(tmp_path, monkeypatch)
    carpeta = tmp_path / "backups"
    antes = sorted(carpeta.glob("*.db")) if carpeta.exists() else []

    with aplicacion.app_context():
        monkeypatch.setattr(
            app_module.sqlite3,
            "connect",
            lambda *args, **kwargs: (_ for _ in ()).throw(
                sqlite3.Error("sin acceso")
            ),
        )
        app_module._respaldar_pre_migracion(
            os.path.join(str(tmp_path), "gestion_aulica.db")
        )

    despues = sorted(carpeta.glob("*.db")) if carpeta.exists() else []
    assert despues == antes
