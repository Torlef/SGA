"""Punto de entrada del Sistema de Gestion Aulica.

UNRN - Ingenieria en Computacion.
"""

from __future__ import annotations

import argparse
import os
import secrets
import threading
import webbrowser

from flask import Flask

from models.database import configurar_sqlite, db
from paths import get_base_path, get_data_path
from routes import bp
from routes.comun import LIMITE_SUBIDA_MB
from services.horarios import agregar_horarios_default
from services.registro import configurar_logging, obtener_logger
from services.seguridad import configurar_cookies, registrar_cabeceras

LOGGER = obtener_logger()
LIMITE_SUBIDA_BYTES = LIMITE_SUBIDA_MB * 1024 * 1024
HOST_SERVIDOR = "127.0.0.1"
HILOS_SERVIDOR = 4
REVISION_INICIAL = "340218fe79b2"
LONGITUD_CLAVE_SECRETA = 32
LONGITUD_PASSWORD_ADMIN = 12
LOGIN_INTENTOS_DEFECTO = 5
LOGIN_VENTANA_SEGUNDOS = 300
LOGIN_BLOQUEO_SEGUNDOS = 300
CACHE_CONFLICTOS_TTL = 60
RETRASO_APERTURA_NAVEGADOR = 1.5
PUERTO_PREDETERMINADO = 5000


def create_app() -> Flask:
    """Crea y configura la aplicacion Flask.

    Configura la base de datos SQLite, ejecuta las migraciones Alembic,
    registra el blueprint de rutas y carga los datos iniciales si la base
    esta vacia.

    Returns:
        Flask: Instancia configurada de la aplicacion.
    """
    _cargar_env_local()
    basePath = get_base_path()
    dataPath = get_data_path()
    configurar_logging(dataPath)

    app = Flask(
        __name__,
        template_folder=os.path.join(basePath, "templates"),
    )

    dbPath = os.path.join(dataPath, "gestion_aulica.db")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{dbPath}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    secretKey = os.environ.get("SGA_SECRET_KEY")
    if not secretKey:
        secretKey = secrets.token_hex(LONGITUD_CLAVE_SECRETA)
        LOGGER.warning(
            "[WARN] SGA_SECRET_KEY no está definida. "
            "Se usa una clave aleatoria por ejecución."
        )
    app.config["SECRET_KEY"] = secretKey
    app.config["CSRF_ENABLED"] = True
    app.config["AUTH_ENABLED"] = True
    app.config["MAX_CONTENT_LENGTH"] = LIMITE_SUBIDA_BYTES
    app.config["LOGIN_MAX_INTENTOS"] = LOGIN_INTENTOS_DEFECTO
    app.config["LOGIN_VENTANA"] = LOGIN_VENTANA_SEGUNDOS
    app.config["LOGIN_BLOQUEO"] = LOGIN_BLOQUEO_SEGUNDOS
    app.config["CACHE_CONFLICTOS_TTL"] = CACHE_CONFLICTOS_TTL
    configurar_cookies(app)

    reportesPath = os.path.join(dataPath, "reportes")
    if not os.path.exists(reportesPath):
        os.makedirs(reportesPath)

    db.init_app(app)

    app.register_blueprint(bp)
    registrar_cabeceras(app)

    with app.app_context():
        configurar_sqlite(db.engine)
        _run_migrations(dbPath)
        _normalizar_colores_materias()
        _seed_data()
        _seed_admin()
        _advertir_duplicados()
        _respaldar_al_iniciar()

    return app


def _cargar_env_local() -> None:
    """Carga variables desde un archivo .env local si existe.

    No sobreescribe variables ya definidas en el entorno del sistema.
    """
    for directorio in (get_data_path(), get_base_path()):
        ruta = os.path.join(directorio, ".env")
        if not os.path.exists(ruta):
            continue

        with open(ruta, encoding="utf-8") as archivo:
            for linea in archivo:
                linea = linea.strip()
                if not linea or linea.startswith("#") or "=" not in linea:
                    continue
                clave, valor = linea.split("=", 1)
                clave = clave.strip()
                valor = valor.strip().strip('"').strip("'")
                if clave and clave not in os.environ:
                    os.environ[clave] = valor


def _run_migrations(db_path: str) -> None:
    """Aplica las migraciones Alembic sobre la base actual.

    Si la base ya tiene tablas pero no tiene tabla de versiones, se marca
    en la revision inicial y luego se aplican las migraciones nuevas.

    Args:
        db_path: Ruta absoluta al archivo SQLite.
    """
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import inspect

    basePath = get_base_path()
    config = Config(os.path.join(basePath, "alembic.ini"))
    config.set_main_option(
        "script_location", os.path.join(basePath, "migrations")
    )
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

    inspector = inspect(db.engine)
    tablas = inspector.get_table_names()

    if tablas and "alembic_version" not in tablas:
        command.stamp(config, REVISION_INICIAL)
        LOGGER.info("[MIGRATE] Base existente marcada en la revisión inicial.")

    command.upgrade(config, "head")


def _normalizar_colores_materias() -> None:
    """Convierte los colores de materias a hexadecimal valido.

    Las versiones anteriores podian guardar colores en formato HSL. Este
    paso los recalcula una vez al iniciar la aplicacion.
    """
    from models.database import Materia
    from services.colores import normalizar_color

    cambiados = 0
    for materia in Materia.query.all():
        colorNuevo = normalizar_color(
            materia.color, materia.codigoSiu or materia.nombre
        )
        if colorNuevo != materia.color:
            materia.color = colorNuevo
            cambiados += 1

    if cambiados:
        db.session.commit()
        LOGGER.info("[MIGRATE] Colores de materias normalizados: %s", cambiados)


def _seed_admin() -> None:
    """Crea un usuario inicial de direccion si no hay usuarios.

    La contrasena se toma de ``SGA_ADMIN_PASSWORD`` o se genera una
    aleatoria y se registra una sola vez al crear el usuario.
    """
    from models.database import Usuario

    if Usuario.query.count() > 0:
        return

    nombre = os.environ.get("SGA_ADMIN_USER", "admin")
    password = os.environ.get("SGA_ADMIN_PASSWORD")
    generada = False

    if not password:
        password = secrets.token_urlsafe(LONGITUD_PASSWORD_ADMIN)
        generada = True

    admin = Usuario(nombre=nombre, rol="direccion", activo=True)
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()

    LOGGER.info("[OK] Usuario inicial '%s' creado.", nombre)
    if generada:
        LOGGER.warning("[WARN] Contraseña inicial generada: %s", password)


def _advertir_duplicados() -> None:
    """Avisa en el registro si hay horarios o aulas duplicadas.

    No bloquea el arranque ni modifica datos. La revision manual y la
    limpieza se hacen desde ``/diagnostico``.
    """
    from sqlalchemy import func

    from models.database import Aula, HorarioLocacion

    horarios = (
        db.session.query(
            HorarioLocacion.id_locacion,
            HorarioLocacion.dia_semana,
        )
        .group_by(HorarioLocacion.id_locacion, HorarioLocacion.dia_semana)
        .having(func.count() > 1)
        .count()
    )
    aulas = (
        db.session.query(Aula.id_locacion, Aula.nombre)
        .group_by(Aula.id_locacion, Aula.nombre)
        .having(func.count() > 1)
        .count()
    )

    if horarios or aulas:
        LOGGER.warning(
            "[WARN] Datos duplicados: %s horario(s) y %s aula(s). "
            "Revisá /diagnostico antes de continuar.",
            horarios,
            aulas,
        )


def _seed_data() -> None:
    """Carga datos iniciales si la base de datos esta vacia.

    Crea equipamientos base, locaciones con sus horarios de apertura y
    cierre. No crea aulas, estas se cargan via importacion de Excel.
    """
    from models.database import Equipamiento, Locacion

    if Locacion.query.count() > 0:
        return

    proyector = Equipamiento(nombre="Proyector")
    pcs = Equipamiento(nombre="Computadoras")
    aire = Equipamiento(nombre="Aire acondicionado")
    pizarron = Equipamiento(nombre="Pizarrón")
    db.session.add_all([proyector, pcs, aire, pizarron])
    db.session.flush()

    loc1 = Locacion(
        nombre="Anasagasti",
        direccion="Anasagasti 1463, Bariloche",
        preferencia_uso="Ingenierías",
    )
    loc2 = Locacion(
        nombre="Tacuarí",
        direccion="Tacuarí 170, Bariloche",
        preferencia_uso="Ciencias Sociales",
    )
    loc3 = Locacion(
        nombre="Escuelas",
        direccion="Beschtedt 750, Bariloche",
    )
    db.session.add_all([loc1, loc2, loc3])
    db.session.flush()

    for loc in [loc1, loc2, loc3]:
        agregar_horarios_default(loc.id_locacion)
    db.session.flush()

    db.session.commit()
    LOGGER.info(
        "[OK] Locaciones y equipamientos base cargados. "
        "Las aulas se cargan via importacion."
    )


def _respaldar_al_iniciar() -> None:
    """Crea un respaldo automatico si el ultimo tiene mas de 24 horas."""
    from routes.respaldos import respaldar_al_iniciar

    try:
        ruta = respaldar_al_iniciar()
    except Exception:
        LOGGER.exception("No se pudo crear el respaldo automatico.")
        return
    if ruta:
        LOGGER.info(
            "[BACKUP] Respaldo automatico creado: %s", os.path.basename(ruta)
        )


def iniciar_servidor(app: Flask, puerto: int, debug: bool) -> None:
    """Inicia el servidor HTTP de la aplicacion.

    Args:
        app: Aplicacion Flask configurada.
        puerto: Puerto donde escucha el servidor.
        debug: Si es verdadero, usa el servidor de desarrollo de Flask.
    """
    if debug:
        app.run(debug=True, port=puerto, use_reloader=False)
        return

    from waitress import serve

    serve(
        app,
        host=HOST_SERVIDOR,
        port=puerto,
        threads=HILOS_SERVIDOR,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Sistema de Gestion Aulica - UNRN"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Habilita logs en consola",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=PUERTO_PREDETERMINADO,
        help=f"Puerto del servidor (default: {PUERTO_PREDETERMINADO})",
    )
    args = parser.parse_args()

    app = create_app()

    LOGGER.info("[INICIO] Sistema de Gestion Aulica - UNRN")
    LOGGER.info(
        "[SERVIDOR] Servidor iniciado en http://%s:%s",
        HOST_SERVIDOR,
        args.port,
    )

    threading.Timer(
        RETRASO_APERTURA_NAVEGADOR,
        lambda: webbrowser.open(f"http://{HOST_SERVIDOR}:{args.port}"),
    ).start()

    iniciar_servidor(app, args.port, args.debug)
