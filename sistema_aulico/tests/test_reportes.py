"""Tests para el generador de reportes Excel (services/reportes.py).

Cubre las funciones:
    - generar_reporte_excel
    - generar_reporte_completo
"""

import os
import tempfile

from models.database import Reporte
from services.reportes import generar_reporte_completo, generar_reporte_excel


class TestGenerarReporteExcel:
    """Tests para generar_reporte_excel()."""

    def test_genera_reporte_con_datos(
        self, app, asignacion_ejemplo, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_excel(
                periodo.idPeriodo, locacion.id_locacion, tmpdir
            )
            assert resultado is not None
            assert "rutaArchivo" in resultado
            assert "nombreHoja" in resultado
            assert resultado["totalFilas"] >= 1
            assert os.path.exists(resultado["rutaArchivo"])

    def test_retorna_none_sin_datos(
        self, app, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][1]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_excel(
                periodo.idPeriodo, locacion.id_locacion, tmpdir
            )
            assert resultado is None

    def test_retorna_none_periodo_invalido(self, app, seed_data):
        locacion = seed_data["locaciones"][0]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_excel(
                9999, locacion.id_locacion, tmpdir
            )
            assert resultado is None

    def test_retorna_none_locacion_invalida(self, app, carrera_materia_periodo):
        periodo = carrera_materia_periodo["periodo"]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_excel(periodo.idPeriodo, 9999, tmpdir)
            assert resultado is None

    def test_crea_registro_en_bd(
        self, app, asignacion_ejemplo, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]
        reportes_antes = Reporte.query.count()

        with tempfile.TemporaryDirectory() as tmpdir:
            generar_reporte_excel(
                periodo.idPeriodo, locacion.id_locacion, tmpdir
            )
            reportes_despues = Reporte.query.count()
            assert reportes_despues == reportes_antes + 1

    def test_incluye_hibrida_en_hoja_virtuales(
        self,
        app,
        asignacion_ejemplo,
        seed_data,
        carrera_materia_periodo,
        aula_con_equipamiento,
    ):
        from datetime import date

        from openpyxl import load_workbook

        from models.database import Asignacion, db

        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]
        aula = aula_con_equipamiento["aula"]

        hibrida = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo="HIB01",
            dia_semana=3,
            hora_inicio="16:00",
            hora_fin="18:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=25,
            virtualizada=True,
            modalidad="hibrida",
            idPeriodo=periodo.idPeriodo,
        )
        db.session.add(hibrida)
        db.session.commit()

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_excel(
                periodo.idPeriodo, locacion.id_locacion, tmpdir
            )
            libro = load_workbook(resultado["rutaArchivo"])
            hoja = libro["Virtuales"]
            valores = [
                str(celda.value)
                for fila in hoja.iter_rows(min_row=2)
                for celda in fila
                if celda.value is not None
            ]

        assert "HIB01" in valores
        assert "Híbrida" in valores

    def test_nombre_hoja_formato_correcto(
        self, app, asignacion_ejemplo, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_excel(
                periodo.idPeriodo, locacion.id_locacion, tmpdir
            )
            assert "2do" in resultado["nombreHoja"]
            assert "2025" in resultado["nombreHoja"]
            assert "Anasagasti" in resultado["nombreHoja"]


class TestGenerarReporteCompleto:
    """Tests para generar_reporte_completo()."""

    def test_genera_con_multiples_locaciones(
        self, app, asignacion_ejemplo, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        ids_locaciones = [loc.id_locacion for loc in seed_data["locaciones"]]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_completo(
                periodo.idPeriodo, ids_locaciones, tmpdir
            )
            assert resultado is not None
            assert "rutaArchivo" in resultado
            assert "hojas" in resultado
            assert os.path.exists(resultado["rutaArchivo"])

    def test_retorna_none_sin_datos(
        self, app, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        ids_locaciones = [seed_data["locaciones"][1].id_locacion]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_completo(
                periodo.idPeriodo, ids_locaciones, tmpdir
            )
            assert resultado is None

    def test_retorna_none_periodo_invalido(self, app, seed_data):
        ids_locaciones = [seed_data["locaciones"][0].id_locacion]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_completo(9999, ids_locaciones, tmpdir)
            assert resultado is None

    def test_ignora_locaciones_inexistentes(
        self, app, asignacion_ejemplo, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        ids_locaciones = [seed_data["locaciones"][0].id_locacion, 9999]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_completo(
                periodo.idPeriodo, ids_locaciones, tmpdir
            )
            assert resultado is not None

    def test_total_filas_correcto(
        self, app, asignacion_ejemplo, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        ids_locaciones = [seed_data["locaciones"][0].id_locacion]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_completo(
                periodo.idPeriodo, ids_locaciones, tmpdir
            )
            assert resultado["totalFilas"] >= 1

    def test_crea_registros_en_bd(
        self, app, asignacion_ejemplo, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        ids_locaciones = [seed_data["locaciones"][0].id_locacion]
        reportes_antes = Reporte.query.count()

        with tempfile.TemporaryDirectory() as tmpdir:
            generar_reporte_completo(periodo.idPeriodo, ids_locaciones, tmpdir)
            reportes_despues = Reporte.query.count()
            assert reportes_despues > reportes_antes
