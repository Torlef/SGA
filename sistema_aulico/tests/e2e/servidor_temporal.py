"""Levanta una instancia temporal del SGA para la prueba E2E.

Se ejecuta con el Python del entorno virtual del SGA. Usa un directorio
temporal para la base y crea un período y un aula de prueba.
"""

import os
import sys
import tempfile
from datetime import date
from pathlib import Path

SGA_DIR = Path(__file__).resolve().parents[2]


def main() -> None:
    """Crea la aplicación, siembra datos y levanta el servidor."""
    sys.path.insert(0, str(SGA_DIR))
    import app as app_module
    from modulos.programacion import importacion

    directorio = os.environ.get("SGA_E2E_DIR")
    if not directorio:
        directorio = tempfile.mkdtemp(prefix="sga_e2e_")
    app_module.get_data_path = lambda: directorio
    importacion.get_data_path = lambda: directorio

    flask_app = app_module.create_app()

    with flask_app.app_context():
        from data.modelos import (
            Aula,
            Carrera,
            Docente,
            Locacion,
            Materia,
            Periodo,
            db,
        )

        anio = date.today().year
        if not Periodo.query.filter_by(nombre="Período E2E").first():
            db.session.add(
                Periodo(
                    nombre="Período E2E",
                    anio=anio,
                    cuatrimestre=1,
                    fecha_inicio=date(anio, 1, 1),
                    fecha_fin=date(anio, 12, 31),
                )
            )
        locacion = Locacion.query.first()
        if locacion and not Aula.query.filter_by(nombre="Aula E2E").first():
            db.session.add(
                Aula(
                    nombre="Aula E2E",
                    id_locacion=locacion.id_locacion,
                    capacidad=30,
                )
            )
        if not Carrera.query.filter_by(nombre="Carrera E2E A").first():
            carreraA = Carrera(nombre="Carrera E2E A")
            carreraB = Carrera(nombre="Carrera E2E B")
            carreraC = Carrera(nombre="Carrera E2E C")
            db.session.add_all([carreraA, carreraB, carreraC])
            db.session.flush()
            materiaA = Materia(
                codigoSiu="EA101",
                nombre="Materia E2E A",
                idCarrera=carreraA.idCarrera,
                modalidad="presencial",
            )
            materiaB = Materia(
                codigoSiu="EB102",
                nombre="Materia E2E B",
                idCarrera=carreraB.idCarrera,
                modalidad="presencial",
            )
            materiaC = Materia(
                codigoSiu="EC103",
                nombre="Materia E2E C",
                idCarrera=carreraC.idCarrera,
                modalidad="presencial",
            )
            db.session.add_all([materiaA, materiaB, materiaC])
            docenteA = Docente(
                nombre="Docente Filtro E2E",
                legajo="99999",
                activo=True,
            )
            docenteA.carreras.append(carreraA)
            docenteA.materias.append(materiaA)
            docenteB = Docente(
                nombre="Docente E2E B",
                legajo="99998",
                activo=True,
            )
            docenteB.carreras.append(carreraB)
            db.session.add_all([docenteA, docenteB])
        db.session.commit()

    puerto = int(os.environ.get("SGA_E2E_PORT", "5057"))
    print(f"[E2E] datos temporales: {directorio}", flush=True)
    print(f"[E2E] servidor: http://127.0.0.1:{puerto}", flush=True)
    flask_app.run(
        host="127.0.0.1",
        port=puerto,
        debug=False,
        use_reloader=False,
    )


if __name__ == "__main__":
    main()
