"""Tests para el parser de Excel (modulos/programacion/parser_excel.py).

Cubre todas las funciones del parser:
    - normalizar_texto
    - mapear_columnas
    - parsear_horario
    - parsear_dia
    - normalizar_locacion
    - extraer_anio_plan
    - extraer_metadata
"""

from unittest.mock import MagicMock

import pytest

from core.utilidades import normalizar_texto
from modulos.programacion.parser_excel import (
    detectar_modalidad,
    extraer_anio_plan,
    extraer_metadata,
    limpiar_nombre_materia,
    mapear_columnas,
    normalizar_locacion,
    normalizar_modalidad,
    normalizar_valor_celda,
    parsear_dia,
    parsear_excel,
    parsear_horario,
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
        headers = [
            "CÓDIGO",
            "MATERIA",
            "RÉGIMEN",
            "COMISIÓN",
            "DÍA",
            "LUGAR",
            "AULA",
            "HORARIO",
            "CUPO",
            "DOCENTE",
            "AUXILIAR",
            "PROMOCIONA",
        ]
        mapeo = mapear_columnas(headers)
        assert "codigo" in mapeo
        assert "materia" in mapeo
        assert "dia" in mapeo
        assert "horario" in mapeo
        assert mapeo["codigo"] == 0
        assert mapeo["materia"] == 1

    def test_headers_computacion_sin_regimen(self):
        headers = [
            "Código",
            "Materia",
            "Comisión",
            "Día",
            "Lugar",
            "Aula",
            "Horario",
            "Cupo",
            "Docente",
        ]
        mapeo = mapear_columnas(headers)
        assert "regimen" not in mapeo
        assert "codigo" in mapeo
        assert "materia" in mapeo

    def test_headers_itel_con_asignatura(self):
        headers = [
            "ASIGNATURA",
            "CÓDIGO SIU",
            "RÉGIMEN",
            "TEOR/PRAC",
            "DÍA",
            "LUGAR",
            "AULA",
            "HORA",
            "PROFESOR",
            "AUXILIAR",
        ]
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


class TestExtraerAnioPlan:
    """Tests para extraer_anio_plan()."""

    def test_primer_anio(self):
        assert extraer_anio_plan("1° AÑO") == 1

    def test_segundo_anio(self):
        assert extraer_anio_plan("2° AÑO") == 2

    def test_primer_anio_con_ordinal(self):
        assert extraer_anio_plan("1º AÑO") == 1

    def test_segundo_anio_con_ordinal(self):
        assert extraer_anio_plan("2º AÑO") == 2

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
        hoja = self._crear_hoja_mock(
            "INGENIERIA AMBIENTAL", "2° CUATRIMESTRE 2025"
        )
        metadata = extraer_metadata(hoja)
        assert metadata["carrera"] == "INGENIERIA AMBIENTAL"
        assert metadata["periodo"]["cuatrimestre"] == 2
        assert metadata["periodo"]["anio"] == 2025
        assert metadata["periodo"]["nombre"] == "2° cuatrimestre 2025"

    def test_segundo_cuatrimestre_2025_con_do(self):
        hoja = self._crear_hoja_mock(
            "LICENCIATURA EN DISENO", "2do CUATRIMESTRE 2025"
        )
        metadata = extraer_metadata(hoja)
        assert metadata["periodo"]["cuatrimestre"] == 2
        assert metadata["periodo"]["anio"] == 2025

    def test_segundo_cuatrimestre_2025_con_ordinal(self):
        hoja = self._crear_hoja_mock(
            "INGENIERIA EN COMPUTACION", "2º CUATRIMESTRE 2025"
        )
        metadata = extraer_metadata(hoja)
        assert metadata["periodo"]["cuatrimestre"] == 2
        assert metadata["periodo"]["anio"] == 2025

    def test_primer_cuatrimestre_2025(self):
        hoja = self._crear_hoja_mock(
            "INGENIERIA EN COMPUTACION", "1° CUATRIMESTRE 2025"
        )
        metadata = extraer_metadata(hoja)
        assert metadata["periodo"]["cuatrimestre"] == 1
        assert metadata["periodo"]["anio"] == 2025
        assert metadata["periodo"]["nombre"] == "1° cuatrimestre 2025"

    def test_primer_cuatrimestre_2021_con_er(self):
        hoja = self._crear_hoja_mock(
            "TECNICATURA EN VIVEROS", "1er CUATRIMESTRE 2021"
        )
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


class TestModalidad:
    """Tests para normalizar y detectar la modalidad."""

    def test_virtual_exacto(self):
        assert normalizar_modalidad("Virtual") == "virtual"

    def test_hibrida_con_tilde(self):
        assert normalizar_modalidad("Híbrida") == "hibrida"

    def test_mixta_es_hibrida(self):
        assert normalizar_modalidad("Modalidad mixta") == "hibrida"

    def test_presencial(self):
        assert normalizar_modalidad("PRESENCIAL") == "presencial"

    def test_lugar_real_no_es_modalidad(self):
        assert normalizar_modalidad("Anasagasti") is None

    def test_detectar_desde_lugar(self):
        assert detectar_modalidad("Virtual", None, None) == "virtual"

    def test_detectar_hibrida_desde_lugar(self):
        assert detectar_modalidad("Híbrida", None, None) == "hibrida"

    def test_detectar_desde_nombre_mayusculas(self):
        assert (
            detectar_modalidad(None, None, "Cultura Visual - HIBRIDA")
            == "hibrida"
        )

    def test_detectar_presencial_por_defecto(self):
        assert (
            detectar_modalidad("San Martin", "7", "Programación I")
            == "presencial"
        )

    def test_nombre_con_virtual_no_se_confunde(self):
        assert (
            detectar_modalidad(None, None, "Realidad Virtual") == "presencial"
        )

    def test_limpiar_sufijo_con_guion(self):
        assert (
            limpiar_nombre_materia("Cultura Visual - HIBRIDA")
            == "Cultura Visual"
        )

    def test_limpiar_sufijo_sin_guion(self):
        assert (
            limpiar_nombre_materia("Comunicación y Semiótica PRESENCIAL")
            == "Comunicación y Semiótica"
        )

    def test_limpiar_no_rompe_nombre_legitimo(self):
        assert limpiar_nombre_materia("Realidad Virtual") == "Realidad Virtual"


class TestParsearExcelModalidad:
    """Tests de integracion del parser con modalidad y legajo."""

    def _crear_planilla(self, tmp_path, filas, con_legajo=True):
        from openpyxl import Workbook

        libro = Workbook()
        hoja = libro.active
        hoja.cell(row=2, column=1, value="LICENCIATURA EN DISEÑO AUDIOVISUAL")
        hoja.cell(row=4, column=1, value="2do CUATRIMESTRE 2025")

        headers = [
            "ASIGNATURA",
            "CÓDIGO",
            "RÉGIMEN",
            "TEOR/PRAC COMISIÓN",
            "DÍA",
            "LUGAR/MODALIDAD",
            "AULA",
            "HORARIO",
            "PROFESOR",
            "AUXILIAR",
            "PROMOCIONA",
            "CUPO",
        ]
        if con_legajo:
            headers.append("LEGAJO")

        for columna, header in enumerate(headers, 1):
            hoja.cell(row=7, column=columna, value=header)

        for numeroFila, fila in enumerate(filas, 8):
            for columna, valor in enumerate(fila, 1):
                hoja.cell(row=numeroFila, column=columna, value=valor)

        ruta = tmp_path / "planilla.xlsx"
        libro.save(ruta)
        return str(ruta)

    def _assert_modalidades(self, datos, comisiones):
        """Verifica nombres de materias y modalidades detectadas."""
        assert [m["nombre"] for m in datos["materias"]] == [
            "Comunicación y Semiótica",
            "Cultura Visual",
            "Arte Contemporáneo",
        ]
        assert [c["modalidad"] for c in comisiones] == [
            "presencial",
            "hibrida",
            "virtual",
        ]
        assert comisiones[0]["locacion"] == "San Martin"
        assert comisiones[1]["locacion"] is None
        assert comisiones[2]["locacion"] is None

    def _assert_aulas_y_legajos(self, comisiones):
        """Verifica aulas, indices, legajos y links detectados."""
        assert [c["aula"] for c in comisiones] == ["7", None, None]
        assert [c["indice"] for c in comisiones] == [1, 2, 3]
        assert comisiones[0]["legajo"] == "1001"
        assert comisiones[1]["legajo"] is None
        assert all(c["linkVirtual"] is None for c in comisiones)

    def test_separa_modalidad_de_locacion(self, tmp_path):
        ruta = self._crear_planilla(
            tmp_path,
            [
                [
                    "Comunicación y Semiótica PRESENCIAL",
                    "EL553",
                    "C",
                    "1",
                    "Viernes",
                    "San Martin",
                    "7",
                    "14 a 18",
                    "Docente Uno",
                    "Auxiliar Uno",
                    "NO",
                    40,
                    "1001",
                ],
                [
                    "Cultura Visual - HIBRIDA",
                    "EL554",
                    "C",
                    "1",
                    "Lunes",
                    "Híbrida",
                    None,
                    "10 a 12",
                    "Docente Dos",
                    "",
                    "NO",
                    30,
                    None,
                ],
                [
                    "Arte Contemporáneo VIRTUAL",
                    "EL555",
                    "C",
                    "1",
                    "Martes",
                    "Virtual",
                    None,
                    "10 a 12",
                    "Docente Tres",
                    "",
                    "NO",
                    20,
                    None,
                ],
            ],
        )

        datos = parsear_excel(ruta)
        comisiones = [
            comision
            for materia in datos["materias"]
            for comision in materia["comisiones"]
        ]

        self._assert_modalidades(datos, comisiones)
        self._assert_aulas_y_legajos(comisiones)

    def test_sin_columna_legajo_no_falla(self, tmp_path):
        ruta = self._crear_planilla(
            tmp_path,
            [
                [
                    "Programación I",
                    "B1234",
                    "C",
                    "1",
                    "Lunes",
                    "Anasagasti",
                    "B103",
                    "10 a 12",
                    "Docente",
                    "",
                    "NO",
                    30,
                ],
            ],
            con_legajo=False,
        )

        datos = parsear_excel(ruta)
        comision = datos["materias"][0]["comisiones"][0]
        assert comision["legajo"] is None
        assert comision["modalidad"] == "presencial"

    def test_anio_plan_toma_encabezado_previo(self, tmp_path):
        from openpyxl import Workbook

        libro = Workbook()
        hoja = libro.active
        hoja.cell(row=2, column=1, value="LICENCIATURA EN DISENO")
        hoja.cell(row=4, column=1, value="2º CUATRIMESTRE 2025")
        hoja.cell(row=6, column=1, value="1º AÑO")

        headers = ["CÓDIGO", "MATERIA", "DÍA", "LUGAR", "AULA", "HORARIO"]
        for columna, header in enumerate(headers, 1):
            hoja.cell(row=7, column=columna, value=header)

        fila = [
            "B1234",
            "Programación I",
            "Lunes",
            "Anasagasti",
            "B103",
            "10 a 12",
        ]
        for columna, valor in enumerate(fila, 1):
            hoja.cell(row=8, column=columna, value=valor)

        ruta = tmp_path / "anio_plan.xlsx"
        libro.save(ruta)

        datos = parsear_excel(str(ruta))
        assert datos["materias"][0]["anioPlan"] == 1


def test_parsear_excel_rechaza_archivo_corrupto(tmp_path):
    ruta = tmp_path / "corrupto.xlsx"
    ruta.write_bytes(b"no es un excel")

    with pytest.raises(ValueError, match="Excel"):
        parsear_excel(str(ruta))


def test_parsear_excel_detecta_planilla_de_docentes(tmp_path):
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    for columna, encabezado in enumerate(
        ["Nombre", "Legajo", "Email", "Telefono", "Activo"], 1
    ):
        hoja.cell(row=1, column=columna, value=encabezado)
    ruta = tmp_path / "docentes.xlsx"
    libro.save(ruta)

    with pytest.raises(ValueError, match="docentes"):
        parsear_excel(str(ruta))


def test_parser_registra_nombres_alternativos_para_codigo_repetido(tmp_path):
    ruta = TestParsearExcelModalidad()._crear_planilla(
        tmp_path,
        [
            [
                "Materia Original",
                "DUP101",
                "Cuatrimestral",
                "T-P",
                "Lunes",
                "Anasagasti",
                "B103",
                "08:00 a 10:00",
                "Ana Pérez",
                None,
                "NO",
                30,
                "1001",
            ],
            [
                "Materia Duplicada",
                "DUP101",
                "Cuatrimestral",
                "Teo",
                "Miércoles",
                "Tacuarí",
                "B202-A",
                "10:00 a 12:00",
                "Bruno Gómez",
                None,
                "NO",
                30,
                "1002",
            ],
        ],
    )

    datos = parsear_excel(ruta)
    materia = datos["materias"][0]

    assert materia["nombres_alternativos"] == ["Materia Duplicada"]
    assert len(materia["comisiones"]) == 2
