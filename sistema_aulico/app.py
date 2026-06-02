"""
app.py - Punto de entrada del Sistema de Gestión Áulica
UNRN - Ingeniería en Computación
"""

from flask import Flask
from models.database import db
from routes.rutas import bp
import os


def create_app():
    app = Flask(__name__)

    # Configuración
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{os.path.join(BASE_DIR, 'gestion_aulica.db')}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SECRET_KEY"] = "clave-secreta-unrn-2026"

    # Inicializar extensiones
    db.init_app(app)

    # Registrar rutas
    app.register_blueprint(bp)

    # Crear tablas si no existen
    with app.app_context():
        db.create_all()
        _seed_data()

    return app


def _seed_data():
    """Carga datos de ejemplo si la base está vacía."""
    from models.database import Locacion, HorarioLocacion, Aula, Equipamiento, AulaEquipamiento

    if Locacion.query.count() > 0:
        return  # Ya hay datos

    # Equipamientos base
    proyector = Equipamiento(nombre="Proyector")
    pcs = Equipamiento(nombre="Computadoras")
    aire = Equipamiento(nombre="Aire acondicionado")
    pizarron = Equipamiento(nombre="Pizarrón")
    db.session.add_all([proyector, pcs, aire, pizarron])
    db.session.flush()

    # Locaciones
    loc1 = Locacion(nombre="Anasagasti", direccion="Anasagasti 1463, Bariloche",
                    preferencia_uso="Ingenierías")
    loc2 = Locacion(nombre="Tacuarí", direccion="Tacuarí 170, Bariloche",
                    preferencia_uso="Ciencias Sociales")
    loc3 = Locacion(nombre="Escuelas", direccion="Beschtedt 750, Bariloche")
    db.session.add_all([loc1, loc2, loc3])
    db.session.flush()

    # Horarios (Lunes a Viernes, 8:00 - 22:00)
    for loc in [loc1, loc2, loc3]:
        for dia in range(1, 6):  # Lunes a Viernes
            db.session.add(HorarioLocacion(
                id_locacion=loc.id_locacion,
                dia_semana=dia,
                hora_apertura="08:00",
                hora_cierre="22:00"
            ))
        # Sábado 8:00 - 14:00
        db.session.add(HorarioLocacion(
            id_locacion=loc.id_locacion,
            dia_semana=6,
            hora_apertura="08:00",
            hora_cierre="14:00"
        ))
    db.session.flush()

    # Aulas de ejemplo
    aula1 = Aula(nombre="Aula 1", id_locacion=loc1.id_locacion, capacidad=40, abrible=True)
    aula2 = Aula(nombre="Aula 2", id_locacion=loc1.id_locacion, capacidad=40, abrible=True)
    aula3 = Aula(nombre="Laboratorio A", id_locacion=loc1.id_locacion, capacidad=25, abrible=False)
    aula4 = Aula(nombre="Aula 101", id_locacion=loc2.id_locacion, capacidad=60, abrible=False)
    aula5 = Aula(nombre="Aula 102", id_locacion=loc2.id_locacion, capacidad=30, abrible=False)
    db.session.add_all([aula1, aula2, aula3, aula4, aula5])
    db.session.flush()

    # Aulas 1 y 2 son adyacentes
    aula1.id_aula_adyacente = aula2.id_aula
    aula2.id_aula_adyacente = aula1.id_aula

    # Equipamiento de aulas
    db.session.add_all([
        AulaEquipamiento(id_aula=aula1.id_aula, id_equipamiento=proyector.id_equipamiento, cantidad=1),
        AulaEquipamiento(id_aula=aula1.id_aula, id_equipamiento=pizarron.id_equipamiento, cantidad=1),
        AulaEquipamiento(id_aula=aula2.id_aula, id_equipamiento=proyector.id_equipamiento, cantidad=1),
        AulaEquipamiento(id_aula=aula3.id_aula, id_equipamiento=pcs.id_equipamiento, cantidad=20),
        AulaEquipamiento(id_aula=aula3.id_aula, id_equipamiento=proyector.id_equipamiento, cantidad=1),
        AulaEquipamiento(id_aula=aula4.id_aula, id_equipamiento=proyector.id_equipamiento, cantidad=2),
        AulaEquipamiento(id_aula=aula4.id_aula, id_equipamiento=aire.id_equipamiento, cantidad=1),
    ])

    db.session.commit()
    print("✅ Datos de ejemplo cargados.")


if __name__ == "__main__":
    app = create_app()
    print("🚀 Sistema de Gestión Áulica - UNRN")
    print("📡 Servidor iniciado en http://127.0.0.1:5000")
    app.run(debug=True, port=5000)
