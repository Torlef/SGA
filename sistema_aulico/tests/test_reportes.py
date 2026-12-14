"""Tests para el generador de reportes Excel (modulos/reportes/reportes.py).

Cubre la funcion:
    - generar_reporte_completo
"""

import os
import tempfile

from openpyxl import Workbook

from data.modelos import Docente, Reporte, db
from modulos.reportes.reportes import (
    _ajustar_anchos,
    _crear_reporte_virtual,
    generar_reporte_completo,
)


def test_ajustar_anchos_limita_a_60_y_activa_wrap():
    libro = Workbook()
    hoja = libro.active
    hoja["A1"] = "Encabezado"
    hoja["A2"] = "X" * 75

    _ajustar_anchos(hoja)

    assert hoja.column_dimensions["A"].width == 60
    assert hoja["A2"].alignment.wrap_text is True


def test_ajustar_anchos_no_toca_columnas_cortas():
    libro = Workbook()
    hoja = libro.active
    hoja["A1"] = "Corto"

    _ajustar_anchos(hoja)

    assert hoja.column_dimensions["A"].width == len("Corto") + 2
    assert hoja["A1"].alignment.wrap_text is not True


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

    def test_genera_con_filtros_academicos(
        self, app, asignacion_ejemplo, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        materia.anioPlan = 1
        docente = Docente(nombre="Juan Pérez", legajo="12345")
        db.session.add(docente)
        db.session.flush()
        asignacion_ejemplo.id_docente = docente.id_docente
        db.session.commit()
        ids_locaciones = [seed_data["locaciones"][0].id_locacion]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_completo(
                periodo.idPeriodo,
                ids_locaciones,
                tmpdir,
                {
                    "carrera": carrera.idCarrera,
                    "anio_plan": 1,
                    "tipo": "grado",
                    "docente": docente.id_docente,
                    "modalidad": "presencial",
                },
            )
            assert resultado is not None

    def test_filtros_sin_coincidencias_devuelve_none(
        self, app, asignacion_ejemplo, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]
        ids_locaciones = [seed_data["locaciones"][0].id_locacion]

        with tempfile.TemporaryDirectory() as tmpdir:
            resultado = generar_reporte_completo(
                periodo.idPeriodo,
                ids_locaciones,
                tmpdir,
                {"carrera": 9999},
            )
            assert resultado is None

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

        from data.modelos import Asignacion, db

        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]
        aula = aula_con_equipamiento["aula"]

        hibrida = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo="HIB101",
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
            resultado = generar_reporte_completo(
                periodo.idPeriodo, [locacion.id_locacion], tmpdir
            )
            libro = load_workbook(resultado["rutaArchivo"])
            hoja = libro["Virtuales"]
            valores = [
                str(celda.value)
                for fila in hoja.iter_rows(min_row=2)
                for celda in fila
                if celda.value is not None
            ]

        assert "HIB101" in valores
        assert "Híbrida" in valores


def test_crear_reporte_virtual_sin_locaciones_no_crea_nada(app):
    reportes = []

    _crear_reporte_virtual(1, [], reportes)

    assert reportes == []
