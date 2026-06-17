"""Tests para el parser de Excel (services/parser_excel.py).

Cubre todas las funciones del parser:
    - normalizar_texto
    - mapear_columnas
    - parsear_horario
    - parsear_dia
    - normalizar_locacion
    - detectar_virtual
    - extraer_anio_plan
    - extraer_metadata
"""

import pytest
from unittest.mock import MagicMock
from services.parser_excel import (
    normalizar_texto,
    mapear_columnas,
    parsear_horario,
    parsear_dia,
    normalizar_locacion,
    detectar_virtual,
    extraer_anio_plan,
    extraer_metadata,
    normalizar_valor_celda,
)


class TestNormalizarTexto:
    """Tests para normalizar_texto()."""

    def test_none_retorna_vacio(self):
        assert normalizar_texto(None) == ""

    def test_no_string_retorna_vacio(self):
        assert normalizar_texto(123) == ""

    def test_string_vacio(self):
        assert normalizar_texto("") == ""

    def test_minusculas(self):
        assert normalizar_texto("HOLA") == "hola"

    def test_quita_acentos(self):
        assert normalizar_texto("código") == "codigo"
        assert normalizar_texto("Miércoles") == "miercoles"

    def test_quita_espacios_extra(self):
        assert normalizar_texto("  hola   mundo  ") == "hola mundo"

    def test_combinado(self):
        assert normalizar_texto("  CÓDIGO SIU  ") == "codigo siu"


class TestMapearColumnas:
    """Tests para mapear_columnas()."""

    def test_headers_electronica(self):
        headers = ["CÓDIGO", "MATERIA", "RÉGIMEN", "COMISIÓN", "DÍA", "LUGAR", "AULA", "HORARIO", "CUPO", "DOCENTE", "AUXILIAR", "PROMOCIONA"]
        mapeo = mapear_columnas(headers)
        assert "codigo" in mapeo
        assert "materia" in mapeo
        assert "dia" in mapeo
        assert "horario" in mapeo
        assert mapeo["codigo"] == 0
        assert mapeo["materia"] == 1

    def test_headers_computacion_sin_regimen(self):
        headers = ["Código", "Materia", "Comisión", "Día", "Lugar", "Aula", "Horario", "Cupo", "Docente"]
        mapeo = mapear_columnas(headers)
        assert "regimen" not in mapeo
        assert "codigo" in mapeo
        assert "materia" in mapeo

    def test_headers_itel_con_asignatura(self):
        headers = ["ASIGNATURA", "CÓDIGO SIU", "RÉGIMEN", "TEOR/PRAC", "DÍA", "LUGAR", "AULA", "HORA", "PROFESOR", "AUXILIAR"]
        mapeo = mapear_columnas(headers)
        assert "materia" in mapeo
        assert "codigo" in mapeo
        assert "docente" in mapeo

    def test_headers_incompletos_retorna_parcial(self):
        headers = ["CÓDIGO", "MATERIA", "OTRO"]
        mapeo = mapear_columnas(headers)
        assert "codigo" in mapeo
        assert "materia" in mapeo
        assert len(mapeo) == 2

    def test_headers_vacios(self):
        headers = [None, "", None]
        mapeo = mapear_columnas(headers)
        assert len(mapeo) == 0

    def test_no_duplica_campos(self):
        headers = ["CÓDIGO", "CÓDIGO SIU", "MATERIA"]
        mapeo = mapear_columnas(headers)
        assert mapeo["codigo"] == 0


class TestParsearHorario:
    """Tests para parsear_horario()."""

    def test_formato_simple(self):
        inicio, fin = parsear_horario("14 a 18")
        assert inicio == "14:00"
        assert fin == "18:00"

    def test_formato_con_minutos(self):
        inicio, fin = parsear_horario("15:30 a 17:45")
        assert inicio == "15:30"
        assert fin == "17:45"

    def test_formato_con_a_mayuscula(self):
        inicio, fin = parsear_horario("09:00 A 13:00")
        assert inicio == "09:00"
        assert fin == "13:00"

    def test_formato_mixto(self):
        inicio, fin = parsear_horario("8 a 12:30")
        assert inicio == "08:00"
        assert fin == "12:30"

    def test_none_retorna_none(self):
        inicio, fin = parsear_horario(None)
        assert inicio is None
        assert fin is None

    def test_string_vacio_retorna_none(self):
        inicio, fin = parsear_horario("")
        assert inicio is None
        assert fin is None

    def test_no_string_retorna_none(self):
        inicio, fin = parsear_horario(12345)
        assert inicio is None
        assert fin is None

    def test_formato_invalido_retorna_none(self):
        inicio, fin = parsear_horario("horario invalido")
        assert inicio is None
        assert fin is None

    def test_un_solo_numero_retorna_none(self):
        inicio, fin = parsear_horario("14")
        assert inicio is None
        assert fin is None


class TestParsearDia:
    """Tests para parsear_dia()."""

    def test_lunes(self):
        assert parsear_dia("lunes") == 1

    def test_martes(self):
        assert parsear_dia("martes") == 2

    def test_miercoles_con_acento(self):
        assert parsear_dia("miércoles") == 3

    def test_jueves(self):
        assert parsear_dia("jueves") == 4

    def test_viernes(self):
        assert parsear_dia("viernes") == 5

    def test_sabado_con_acento(self):
        assert parsear_dia("sábado") == 6

    def test_domingo(self):
        assert parsear_dia("domingo") == 7

    def test_mayusculas(self):
        assert parsear_dia("LUNES") == 1

    def test_con_espacios(self):
        assert parsear_dia("  martes  ") == 2

    def test_none_retorna_none(self):
        assert parsear_dia(None) is None

    def test_string_vacio_retorna_none(self):
        assert parsear_dia("") is None

    def test_dia_invalido_retorna_none(self):
        assert parsear_dia("nodia") is None

    def test_no_string_retorna_none(self):
        assert parsear_dia(123) is None


class TestNormalizarLocacion:
    """Tests para normalizar_locacion()."""

    def test_anasagasti_exacto(self):
        assert normalizar_locacion("anasagasti") == "Anasagasti"

    def test_anasagasti_2(self):
        assert normalizar_locacion("ANASAGASTI 2") == "Anasagasti"

    def test_tacuari_exacto(self):
        assert normalizar_locacion("tacuari") == "Tacuari"

    def test_tacuari_150(self):
        assert normalizar_locacion("Tacuari 150") == "Tacuari"

    def test_san_martin(self):
        assert normalizar_locacion("san martin") == "San Martin"

    def test_escuelas(self):
        assert normalizar_locacion("escuelas") == "Escuelas"

    def test_locacion_desconocida_retorna_title(self):
        assert normalizar_locacion("otro lugar") == "Otro Lugar"

    def test_none_retorna_none(self):
        assert normalizar_locacion(None) is None

    def test_string_vacio_retorna_none(self):
        assert normalizar_locacion("") is None

    def test_no_string_retorna_none(self):
        assert normalizar_locacion(123) is None

    def test_con_espacios_extra(self):
        assert normalizar_locacion("  anasagasti  ") == "Anasagasti"


class TestDetectarVirtual:
    """Tests para detectar_virtual()."""

    def test_virtual_en_lugar(self):
        assert detectar_virtual("VIRTUAL", None, None) is True

    def test_virtual_en_aula(self):
        assert detectar_virtual(None, "Aula Virtual", None) is True

    def test_virtual_en_materia(self):
        assert detectar_virtual(None, None, "Seminario Virtual") is True

    def test_no_virtual(self):
        assert detectar_virtual("Anasagasti", "B103", "Programación I") is False

    def test_todos_none(self):
        assert detectar_virtual(None, None, None) is False

    def test_virtual_minusculas(self):
        assert detectar_virtual("virtual", None, None) is True

    def test_virtual_mayusculas(self):
        assert detectar_virtual("VIRTUAL", None, None) is True

    def test_no_string_ignorado(self):
        assert detectar_virtual(123, 456, 789) is False


class TestExtraerAnioPlan:
    """Tests para extraer_anio_plan()."""

    def test_primer_anio(self):
        assert extraer_anio_plan("1° AÑO") == 1

    def test_segundo_anio(self):
        assert extraer_anio_plan("2° AÑO") == 2

    def test_tercer_anio_con_er(self):
        assert extraer_anio_plan("3er AÑO") == 3

    def test_anio_sin_grado(self):
        assert extraer_anio_plan("2 AÑO") == 2

    def test_anio_con_tilde(self):
        assert extraer_anio_plan("1° año") == 1

    def test_none_retorna_none(self):
        assert extraer_anio_plan(None) is None

    def test_string_vacio_retorna_none(self):
        assert extraer_anio_plan("") is None

    def test_no_string_retorna_none(self):
        assert extraer_anio_plan(123) is None

    def test_sin_patron_retorna_none(self):
        assert extraer_anio_plan("texto sin año") is None

    def test_numero_solo_retorna_none(self):
        assert extraer_anio_plan("123") is None

    def test_con_espacios(self):
        assert extraer_anio_plan("  2° AÑO  ") == 2


class TestExtraerMetadata:
    """Tests para extraer_metadata()."""

    def _crear_hoja_mock(self, row2_value, row4_value, max_row=10):
        hoja = MagicMock()
        hoja.max_row = max_row
        def cell_side_effect(row, column):
            mock_cell = MagicMock()
            if row == 2 and column == 1:
                mock_cell.value = row2_value
            elif row == 4 and column == 1:
                mock_cell.value = row4_value
            else:
                mock_cell.value = None
            return mock_cell
        hoja.cell = MagicMock(side_effect=cell_side_effect)
        return hoja

    def test_segundo_cuatrimestre_2025(self):
        hoja = self._crear_hoja_mock("INGENIERIA AMBIENTAL", "2° CUATRIMESTRE 2025")
        metadata = extraer_metadata(hoja)
        assert metadata["carrera"] == "INGENIERIA AMBIENTAL"
        assert metadata["periodo"]["cuatrimestre"] == 2
        assert metadata["periodo"]["anio"] == 2025
        assert metadata["periodo"]["nombre"] == "2° cuatrimestre 2025"

    def test_segundo_cuatrimestre_2025_con_do(self):
        hoja = self._crear_hoja_mock("LICENCIATURA EN DISENO", "2do CUATRIMESTRE 2025")
        metadata = extraer_metadata(hoja)
        assert metadata["periodo"]["cuatrimestre"] == 2
        assert metadata["periodo"]["anio"] == 2025

    def test_primer_cuatrimestre_2025(self):
        hoja = self._crear_hoja_mock("INGENIERIA EN COMPUTACION", "1° CUATRIMESTRE 2025")
        metadata = extraer_metadata(hoja)
        assert metadata["periodo"]["cuatrimestre"] == 1
        assert metadata["periodo"]["anio"] == 2025
        assert metadata["periodo"]["nombre"] == "1° cuatrimestre 2025"

    def test_primer_cuatrimestre_2021_con_er(self):
        hoja = self._crear_hoja_mock("TECNICATURA EN VIVEROS", "1er CUATRIMESTRE 2021")
        metadata = extraer_metadata(hoja)
        assert metadata["periodo"]["cuatrimestre"] == 1
        assert metadata["periodo"]["anio"] == 2021

    def test_segundo_cuatrimestre_2021(self):
        hoja = self._crear_hoja_mock("INGENIERIA", "2° CUATRIMESTRE 2021")
        metadata = extraer_metadata(hoja)
        assert metadata["periodo"]["cuatrimestre"] == 2
        assert metadata["periodo"]["anio"] == 2021

    def test_carrera_none(self):
        hoja = self._crear_hoja_mock(None, "2° CUATRIMESTRE 2025")
        metadata = extraer_metadata(hoja)
        assert metadata["carrera"] is None
        assert metadata["periodo"]["cuatrimestre"] == 2

    def test_periodo_none_sin_cuatrimestre(self):
        hoja = self._crear_hoja_mock("INGENIERIA", "TEXTO SIN CUATRIMESTRE")
        metadata = extraer_metadata(hoja)
        assert metadata["periodo"] is None

    def test_hoja_vacia(self):
        hoja = self._crear_hoja_mock(None, None, max_row=1)
        metadata = extraer_metadata(hoja)
        assert metadata["carrera"] is None
        assert metadata["periodo"] is None


class TestNormalizarValorCelda:
    """Tests para normalizar_valor_celda()."""

    def test_none_retorna_none(self):
        assert normalizar_valor_celda(None) is None

    def test_string_normal(self):
        assert normalizar_valor_celda("B103") == "B103"

    def test_string_con_espacios(self):
        assert normalizar_valor_celda("  AULA 1  ") == "AULA 1"

    def test_string_vacio_retorna_none(self):
        assert normalizar_valor_celda("") is None

    def test_string_espacios_retorna_none(self):
        assert normalizar_valor_celda("   ") is None

    def test_float_entero_se_convierte_a_int(self):
        assert normalizar_valor_celda(7.0) == "7"

    def test_float_entero_aula(self):
        assert normalizar_valor_celda(2.0) == "2"

    def test_float_con_decimales(self):
        assert normalizar_valor_celda(7.5) == "7.5"

    def test_int_se_mantiene(self):
        assert normalizar_valor_celda(7) == "7"

    def test_float_comision(self):
        assert normalizar_valor_celda(1.0) == "1"

    def test_float_comision_2(self):
        assert normalizar_valor_celda(2.0) == "2"
