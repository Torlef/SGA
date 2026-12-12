"""Servidor temporal con 300 materias y 300 docentes para revisar la UI."""

import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

SGA_DIR = Path(__file__).resolve().parents[2]
CANTIDAD_MATERIAS = 300
CANTIDAD_DOCENTES = 300
CANTIDAD_AULAS = 20
CANTIDAD_ASIGNACIONES = 120

NOMBRES = [
    "Ana",
    "Bruno",
    "Carla",
    "Diego",
    "Elena",
    "Fabián",
    "Gabriela",
    "Hernán",
    "Inés",
    "Julián",
]
APELLIDOS = [
    "Pérez",
    "Gómez",
    "Díaz",
    "Ruiz",
    "Soto",
    "López",
    "Martínez",
    "Fernández",
    "Romero",
    "Silva",
]


def _crear_periodo(anio: int):
    """Crea el periodo de prueba."""
    from data.modelos import Periodo, db

    periodo = Periodo.query.filter_by(anio=anio, cuatrimestre=1).first()
    if periodo:
        return periodo
    periodo = Periodo(
        nombre=f"1er cuatrimestre {anio}",
        anio=anio,
        cuatrimestre=1,
        fecha_inicio=date(anio, 3, 1),
        fecha_fin=date(anio, 7, 31),
    )
    db.session.add(periodo)
    db.session.flush()
    return periodo


def _crear_carreras() -> list:
    """Crea las carreras de prueba."""
    from data.modelos import Carrera, db

    carreras = []
    for indice in range(5):
        carrera = Carrera(
            nombre=f"Carrera de prueba {indice + 1}",
            codigo=f"CP{indice + 1}",
        )
        db.session.add(carrera)
        carreras.append(carrera)
    db.session.flush()
    return carreras


def _crear_aulas() -> list:
    """Crea las aulas de prueba."""
    from data.modelos import Aula, Locacion, db

    locaciones = Locacion.query.order_by(Locacion.id_locacion).all()
    aulas = []
    for indice in range(CANTIDAD_AULAS):
        locacion = locaciones[indice % len(locaciones)]
        aula = Aula(
            nombre=f"Aula escala {indice + 1:02d}",
            id_locacion=locacion.id_locacion,
            capacidad=20 + (indice % 6) * 10,
        )
        db.session.add(aula)
        aulas.append(aula)
    db.session.flush()
    return aulas


def _crear_docentes(carreras: list) -> list:
    """Crea los docentes de prueba."""
    from data.modelos import Docente, db

    docentes = []
    for indice in range(CANTIDAD_DOCENTES):
        nombre = (
            f"{NOMBRES[indice % len(NOMBRES)]} "
            f"{APELLIDOS[(indice // len(NOMBRES)) % len(APELLIDOS)]} "
            f"{APELLIDOS[(indice // 100) % len(APELLIDOS)]}"
        )
        docente = Docente(
            nombre=nombre,
            legajo=f"{10000 + indice:05d}",
            email=f"docente{indice + 1}@unrn.edu.ar",
            telefono=f"+54 9 294 462-{indice + 1:04d}",
            activo=True,
        )
        docente.carreras = [carreras[indice % len(carreras)]]
        db.session.add(docente)
        docentes.append(docente)
    db.session.flush()
    return docentes


def _crear_materias(
    carreras: list,
    docentes: list,
    periodo,
) -> list:
    """Crea las materias de prueba."""
    from data.modelos import Materia, db

    materias = []
    for indice in range(CANTIDAD_MATERIAS):
        materia = Materia(
            codigoSiu=f"INF{indice + 1:03d}",
            nombre=f"Materia de prueba {indice + 1}",
            idCarrera=carreras[indice % len(carreras)].idCarrera,
            regimen="anual" if indice % 8 == 0 else "cuatrimestral",
            modalidad=(
                "virtual"
                if indice % 7 == 0
                else "hibrida" if indice % 11 == 0 else "presencial"
            ),
            anioPlan=(indice % 5) + 1,
            cuatrimestrePlan=0 if indice % 8 == 0 else (indice % 2) + 1,
            idPeriodoDictado=periodo.idPeriodo,
            cupo=30,
        )
        materia.docentes = [
            docentes[indice % len(docentes)],
            docentes[(indice + 7) % len(docentes)],
        ]
        db.session.add(materia)
        materias.append(materia)
    db.session.flush()
    return materias


def _crear_asignaciones(
    materias: list,
    aulas: list,
    periodo,
) -> None:
    """Crea asignaciones de prueba alrededor de la fecha actual."""
    from data.modelos import Asignacion, db

    hoy = date.today()
    inicio = hoy - timedelta(days=30)
    fin = hoy + timedelta(days=60)
    from modulos.academico.dictados import _vincular_dictado

    for indice in range(CANTIDAD_ASIGNACIONES):
        materia = materias[indice % len(materias)]
        aula = aulas[indice % len(aulas)]
        asignacion = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo=materia.codigoSiu,
            docente_responsable=materia.docentes[0].nombre,
            dia_semana=(indice % 5) + 1,
            hora_inicio=f"{8 + (indice % 8):02d}:00",
            hora_fin=f"{9 + (indice % 8):02d}:00",
            fecha_inicio=inicio,
            fecha_fin=fin,
            cantidad_asistentes=25,
            idCarrera=materia.idCarrera,
            idMateria=materia.idMateria,
            idPeriodo=periodo.idPeriodo,
            id_docente=materia.docentes[0].id_docente,
            modalidad="presencial",
            frecuencia_semanas=1,
        )
        _vincular_dictado(asignacion)
        db.session.add(asignacion)


def _sembrar(flask_app) -> None:
    """Crea carreras, docentes, materias, aulas y asignaciones de prueba."""
    from data.modelos import db

    with flask_app.app_context():
        anio = date.today().year
        periodo = _crear_periodo(anio)
        carreras = _crear_carreras()
        aulas = _crear_aulas()
        docentes = _crear_docentes(carreras)
        materias = _crear_materias(carreras, docentes, periodo)
        _crear_asignaciones(materias, aulas, periodo)
        db.session.commit()


def main() -> None:
    """Crea la aplicación, siembra los datos y levanta el servidor."""
    sys.path.insert(0, str(SGA_DIR))
    import app as app_module
    from modulos.programacion import importacion

    directorio = tempfile.mkdtemp(prefix="sga_escala_")
    app_module.get_data_path = lambda: directorio
    importacion.get_data_path = lambda: directorio
    flask_app = app_module.create_app()
    _sembrar(flask_app)

    puerto = int(os.environ.get("SGA_E2E_PORT", "5058"))
    print(f"[ESCALA] datos temporales: {directorio}", flush=True)
    print(f"[ESCALA] servidor: http://127.0.0.1:{puerto}", flush=True)
    flask_app.run(
        host="127.0.0.1",
        port=puerto,
        debug=False,
        use_reloader=False,
    )


if __name__ == "__main__":
    main()
