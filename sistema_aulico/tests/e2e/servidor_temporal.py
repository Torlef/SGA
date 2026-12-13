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
        from data.modelos import Aula, Locacion, Periodo, db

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
