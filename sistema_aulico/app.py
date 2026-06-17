"""
app.py - Punto de entrada del Sistema de Gestión Áulica
UNRN - Ingeniería en Computación
"""

from flask import Flask
from models.database import db
from routes.rutas import bp
import os
import sys
import argparse
import webbrowser
import threading


def get_base_path():
    """Retorna el path base de la aplicación.
    
    Cuando se ejecuta desde PyInstaller, los archivos están en sys._MEIPASS.
    Cuando se ejecuta normalmente, usa el directorio del script.
    """
    if getattr(sys, 'frozen', False):
        return sys._MEIPASS
    return os.path.abspath(os.path.dirname(__file__))


def get_data_path():
    """Retorna el path para archivos de datos (BD, reportes).
    
    Los archivos de datos deben estar en un directorio escribible,
    no dentro del bundle de PyInstaller.
    """
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.dirname(__file__))


def create_app():
    """Crea y configura la aplicacion Flask.
    
    Configura la base de datos SQLite, registra el blueprint de rutas
    y ejecuta la carga inicial de datos si la base esta vacia.
    
    Returns:
        Flask: Instancia configurada de la aplicacion.
    """
    base_path = get_base_path()
    data_path = get_data_path()
    
    app = Flask(__name__, template_folder=os.path.join(base_path, 'templates'))

    db_path = os.path.join(data_path, 'gestion_aulica.db')
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = "clave-secreta-unrn-2026"

    reportes_path = os.path.join(data_path, 'reportes')
    if not os.path.exists(reportes_path):
        os.makedirs(reportes_path)

    db.init_app(app)

    app.register_blueprint(bp)

    with app.app_context():
        db.create_all()
        _migrate_db()
        _seed_data()

    return app


def _migrate_db():
    """Agrega columnas faltantes a tablas existentes en la base de datos.

    Compara las columnas definidas en los modelos SQLAlchemy con las existentes
    en la base de datos y ejecuta ALTER TABLE para agregar las que faltan.
    Esto permite evolucionar el schema sin necesidad de migraciones manuales.
    """
    from sqlalchemy import text, inspect

    inspector = inspect(db.engine)
    tablas_existentes = inspector.get_table_names()

    for tabla in db.metadata.tables.values():
        if tabla.name not in tablas_existentes:
            continue

        columnas_existentes = [columna["name"] for columna in inspector.get_columns(tabla.name)]

        for columna in tabla.columns:
            if columna.name not in columnas_existentes:
                tipo_sql = columna.type.compile(db.engine.dialect)
                nullable = "" if columna.nullable else " DEFAULT NULL"
                sql = f'ALTER TABLE {tabla.name} ADD COLUMN "{columna.name}" {tipo_sql}{nullable}'
                print(f"[MIGRATE] Agregando columna faltante: {tabla.name}.{columna.name}")
                db.session.execute(text(sql))

    db.session.commit()


def _seed_data():
    """Carga datos iniciales si la base de datos esta vacia.
    
    Crea equipamientos base, locaciones con sus horarios de apertura
    y cierre. No crea aulas, estas se cargan via importacion de Excel.
    """
    from models.database import Locacion, HorarioLocacion, Aula, Equipamiento, AulaEquipamiento

    if Locacion.query.count() > 0:
        return

    proyector = Equipamiento(nombre="Proyector")
    pcs = Equipamiento(nombre="Computadoras")
    aire = Equipamiento(nombre="Aire acondicionado")
    pizarron = Equipamiento(nombre="Pizarrón")
    db.session.add_all([proyector, pcs, aire, pizarron])
    db.session.flush()

    loc1 = Locacion(nombre="Anasagasti", direccion="Anasagasti 1463, Bariloche",
                    preferencia_uso="Ingenierías")
    loc2 = Locacion(nombre="Tacuarí", direccion="Tacuarí 170, Bariloche",
                    preferencia_uso="Ciencias Sociales")
    loc3 = Locacion(nombre="Escuelas", direccion="Beschtedt 750, Bariloche")
    db.session.add_all([loc1, loc2, loc3])
    db.session.flush()

    for loc in [loc1, loc2, loc3]:
        for dia in range(1, 6):
            db.session.add(HorarioLocacion(
                id_locacion=loc.id_locacion,
                dia_semana=dia,
                hora_apertura="08:00",
                hora_cierre="22:00"
            ))
        db.session.add(HorarioLocacion(
            id_locacion=loc.id_locacion,
            dia_semana=6,
            hora_apertura="08:00",
            hora_cierre="14:00"
        ))
    db.session.flush()

    db.session.commit()
    print("[OK] Locaciones y equipamientos base cargados. Las aulas se cargan via importacion.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sistema de Gestion Aulica - UNRN")
    parser.add_argument("--debug", action="store_true", help="Habilita logs en consola")
    parser.add_argument("--port", type=int, default=5000, help="Puerto del servidor (default: 5000)")
    args = parser.parse_args()

    app = create_app()
    
    print("[INICIO] Sistema de Gestion Aulica - UNRN")
    print(f"[SERVIDOR] Servidor iniciado en http://127.0.0.1:{args.port}")
    
    threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{args.port}")).start()
    
    if not args.debug:
        import logging
        log = logging.getLogger('werkzeug')
        log.setLevel(logging.ERROR)
        app.logger.setLevel(logging.ERROR)
    
    app.run(debug=args.debug, port=args.port, use_reloader=False)
