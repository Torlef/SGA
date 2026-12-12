"""Pruebas de validaciones academicas compartidas."""

from modulos.academico.validaciones import (
    error_codigo_materia,
    error_email,
    error_legajo,
    error_nombre_docente,
    error_telefono,
    normalizar_codigo_materia,
    normalizar_email,
    normalizar_legajo,
    normalizar_nombre_docente,
    normalizar_telefono,
)


class TestCodigoMateria:
    def test_normaliza_mayusculas_y_espacios(self):
        assert normalizar_codigo_materia(" inf301 ") == "INF301"

    def test_normaliza_vacio_a_none(self):
        assert normalizar_codigo_materia("   ") is None
        assert normalizar_codigo_materia(None) is None

    def test_acepta_codigo_vacio(self):
        assert error_codigo_materia(None) is None
        assert error_codigo_materia("") is None

    def test_acepta_formatos_validos(self):
        assert error_codigo_materia("M101") is None
        assert error_codigo_materia("INF301") is None
        assert error_codigo_materia("ABC1234") is None

    def test_rechaza_formatos_invalidos(self):
        for codigo in (
            "INF30",
            "INF30111",
            "ABCD123",
            "INF-301",
            "INF 301",
            "301INF",
        ):
            assert error_codigo_materia(codigo)


class TestNombreDocente:
    def test_normaliza_espacios(self):
        assert normalizar_nombre_docente("  Juan   Pérez  ") == "Juan Pérez"

    def test_rechaza_nombre_vacio(self):
        assert "obligatorio" in error_nombre_docente(None)

    def test_rechaza_una_sola_palabra(self):
        assert "nombre y apellido" in error_nombre_docente("Juan")

    def test_rechaza_numeros(self):
        assert "nombre y apellido" in error_nombre_docente("Juan 123")

    def test_rechaza_palabra_corta(self):
        assert "nombre y apellido" in error_nombre_docente("Juan P")

    def test_acepta_nombres_compuestos(self):
        assert error_nombre_docente("Juan Pérez") is None
        assert error_nombre_docente("Juan Sebastián Pérez Fidalgo") is None
        assert error_nombre_docente("Ana María O'Connor") is None
        assert error_nombre_docente("Jean-Pierre Dupont") is None


class TestLegajo:
    def test_normaliza_espacios(self):
        assert normalizar_legajo(" 12345 ") == "12345"

    def test_vacio_es_opcional(self):
        assert normalizar_legajo(" ") is None
        assert error_legajo(None) is None

    def test_acepta_uno_a_cinco_digitos(self):
        assert error_legajo("1") is None
        assert error_legajo("12345") is None

    def test_rechaza_formatos_invalidos(self):
        for legajo in ("123456", "L-001", "12A", "-12"):
            assert error_legajo(legajo)


class TestEmail:
    def test_normaliza_a_minusculas(self):
        assert normalizar_email(" Juan@UNRN.edu.ar ") == "juan@unrn.edu.ar"

    def test_vacio_es_opcional(self):
        assert normalizar_email(" ") is None
        assert error_email(None) is None

    def test_acepta_dominios_validos(self):
        for email in (
            "juan@unrn.edu.ar",
            "juan@example.com",
            "juan@example.com.ar",
            "juan@example.org",
        ):
            assert error_email(email) is None

    def test_rechaza_formatos_invalidos(self):
        for email in (
            "juan",
            "juan@",
            "juan@unrn",
            "juan@unrn.c",
            "juan @unrn.edu.ar",
        ):
            assert error_email(email)

    def test_rechaza_email_demasiado_largo(self):
        assert error_email("a" * 150 + "@example.com")


class TestTelefono:
    def test_normaliza_espacios(self):
        assert normalizar_telefono(" +54 9 294 462-3333 ") == (
            "+54 9 294 462-3333"
        )

    def test_vacio_es_opcional(self):
        assert normalizar_telefono(" ") is None
        assert error_telefono(None) is None

    def test_acepta_formatos_validos(self):
        for telefono in (
            "+54 9 294 462-3333",
            "294 123 4567",
            "(0294) 462-3333",
            "0294-462-3333",
        ):
            assert error_telefono(telefono) is None

    def test_rechaza_letras(self):
        assert error_telefono("294 ABC 4567")

    def test_rechaza_pocos_o_muchos_digitos(self):
        assert error_telefono("1234567")
        assert error_telefono("1" * 16)

    def test_rechaza_demasiado_largo(self):
        assert error_telefono("9" * 51)
