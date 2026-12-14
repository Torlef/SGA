"""Punto de entrada del Sistema de Gestion Aulica.

UNRN - Ingenieria en Computacion.
"""

from __future__ import annotations

import argparse
import os
import secrets
import sqlite3
import threading
import webbrowser
from datetime import datetime

from flask import Flask

from core.constantes import LIMITE_SUBIDA_MB
from core.paths import get_base_path, get_data_path
from core.registro import configurar_logging, obtener_logger
from core.seguridad import configurar_cookies, registrar_cabeceras
from data.modelos import configurar_sqlite, db
from data.semillas import agregar_horarios_default
from modulos import bp

LOGGER = obtener_logger()
LIMITE_SUBIDA_BYTES = LIMITE_SUBIDA_MB * 1024 * 1024
HOST_SERVIDOR = "127.0.0.1"
HILOS_SERVIDOR = 4
REVISION_INICIAL = "340218fe79b2"
REVISION_ACTUAL = "d1a2b3c4e5f6"
LONGITUD_CLAVE_SECRETA = 32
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
    app.config["MAX_CONTENT_LENGTH"] = LIMITE_SUBIDA_BYTES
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
        _respaldar_pre_migracion(dbPath)
        _prevalidar_migracion(dbPath)
        _run_migrations(dbPath)
        _normalizar_colores_materias()
        _seed_data()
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


def _respaldar_pre_migracion(db_path: str) -> None:
    """Copia la base antes de aplicar migraciones pendientes.

    La copia es a nivel de archivo para no depender de tablas que pueden no
    existir en una base vieja. Si la base ya esta en la revision actual, no
    crea una copia adicional.

    Args:
        db_path: Ruta absoluta al archivo SQLite.
    """
    if not os.path.exists(db_path):
        return
    try:
        with sqlite3.connect(db_path) as conexion:
            fila = conexion.execute(
                "SELECT version_num FROM alembic_version"
            ).fetchone()
            version = fila[0] if fila else None
    except sqlite3.Error:
        version = None
    if version == REVISION_ACTUAL:
        return
    directorio = os.path.join(get_data_path(), "backups")
    os.makedirs(directorio, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    destino = os.path.join(
        directorio, f"gestion_aulica_pre_migracion_{marca}.db"
    )
    try:
        with (
            sqlite3.connect(db_path) as origen,
            sqlite3.connect(destino) as copia,
        ):
            origen.backup(copia)
    except sqlite3.Error:
        LOGGER.exception("No se pudo respaldar la base antes de migrar.")
        return
    LOGGER.info(
        "[BACKUP] Respaldo previo a migraciones: %s", os.path.basename(destino)
    )


def _columnas_migracion(inspector: object, tabla: str) -> set[str]:
    """Obtiene las columnas de una tabla de la base.

    Args:
        inspector: Inspector de SQLAlchemy.
        tabla: Nombre de la tabla.

    Returns:
        set: Nombres de columnas de la tabla.
    """
    return {columna["name"] for columna in inspector.get_columns(tabla)}


def _duplicados_migracion(
    conexion: object,
    tabla: str,
    columna: str,
) -> list[str]:
    """Busca valores repetidos en una columna.

    Args:
        conexion: Conexion de SQLAlchemy.
        tabla: Tabla a consultar.
        columna: Columna a agrupar.

    Returns:
        list: Valores que aparecen mas de una vez.
    """
    from sqlalchemy import text

    consulta = text(
        f"SELECT {columna} FROM {tabla} "
        f"WHERE {columna} IS NOT NULL "
        f"GROUP BY {columna} HAVING COUNT(*) > 1"
    )
    return [fila[0] for fila in conexion.execute(consulta).fetchall()]


def _detalle_duplicados(
    codigos: list[str],
    legajos: list[str],
) -> list[str]:
    """Arma el detalle legible de los duplicados encontrados."""
    detalle = []
    if codigos:
        detalle.append(
            "codigos de materia: " + ", ".join(map(str, codigos[:10]))
        )
    if legajos:
        detalle.append("legajos: " + ", ".join(map(str, legajos[:10])))
    return detalle


def _prevalidar_migracion(db_path: str) -> None:
    """Detecta duplicados antes de aplicar las restricciones unicas.

    La migracion crea indices unicos de codigo de materia y legajo. Si la base
    ya tiene duplicados, se detiene la ejecucion con un mensaje claro. El
    respaldo se crea antes de esta comprobacion.

    Args:
        db_path: Ruta absoluta al archivo SQLite.

    Raises:
        RuntimeError: Si hay codigos o legajos duplicados.
    """
    from sqlalchemy import inspect

    inspector = inspect(db.engine)
    tablas = set(inspector.get_table_names())
    if "materia" not in tablas or "docente" not in tablas:
        return
    columnasMateria = _columnas_migracion(inspector, "materia")
    columnasDocente = _columnas_migracion(inspector, "docente")
    duplicadosCodigo: list[str] = []
    duplicadosLegajo: list[str] = []
    with db.engine.connect() as conexion:
        if "codigoSiu" in columnasMateria:
            duplicadosCodigo = _duplicados_migracion(
                conexion, "materia", "codigoSiu"
            )
        if "legajo" in columnasDocente:
            duplicadosLegajo = _duplicados_migracion(
                conexion, "docente", "legajo"
            )
    if not duplicadosCodigo and not duplicadosLegajo:
        return
    detalle = _detalle_duplicados(duplicadosCodigo, duplicadosLegajo)
    raise RuntimeError(
        "Hay datos duplicados que impiden crear los indices unicos. "
        "Se creo un respaldo en backups/ antes de detener el arranque. "
        "Corregilos y volve a iniciar. "
        + " | ".join(detalle)
        + f" (base: {os.path.basename(db_path)})"
    )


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
        "script_location", os.path.join(basePath, "data", "migrations")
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
    from core.colores import normalizar_color
    from data.modelos import Materia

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


def _advertir_duplicados() -> None:
    """Avisa en el registro si hay horarios o aulas duplicadas.

    No bloquea el arranque ni modifica datos. La revision manual y la
    limpieza se hacen desde ``/diagnostico``.
    """
    from sqlalchemy import func

    from data.modelos import Aula, HorarioLocacion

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
    from data.modelos import Equipamiento, Locacion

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
    from data.respaldos import respaldar_al_iniciar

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
