"""Validaciones de datos academicos compartidas."""

from __future__ import annotations

import re

PATRON_CODIGO_MATERIA = re.compile(r"^[A-Z]{1,3}[0-9]{3,4}$")
PATRON_LEGAJO = re.compile(r"^[0-9]{1,5}$")
PATRON_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
PATRON_TELEFONO = re.compile(r"^\+?[0-9\s().-]+$")

MAX_LARGO_EMAIL = 150
MAX_LARGO_TELEFONO = 50
MIN_DIGITOS_TELEFONO = 8
MAX_DIGITOS_TELEFONO = 15
MIN_LETRAS_PALABRA = 2
MIN_PALABRAS_NOMBRE = 2


def normalizar_codigo_materia(codigo: str | None) -> str | None:
    """Normaliza el codigo de una materia.

    Args:
        codigo: Codigo ingresado o ``None``.

    Returns:
        str | None: Codigo sin espacios exteriores y en mayusculas, o
            ``None`` si queda vacio.
    """
    valor = (codigo or "").strip().upper()
    return valor or None


def error_codigo_materia(codigo: str | None) -> str | None:
    """Valida el formato del codigo de una materia.

    Args:
        codigo: Codigo ya normalizado.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valido.
    """
    if not codigo:
        return "El código de materia es obligatorio."
    if not PATRON_CODIGO_MATERIA.fullmatch(codigo):
        return (
            "El código debe tener 1 a 3 letras mayúsculas seguidas de 3 o 4 "
            "números. Ejemplo: INF301."
        )
    return None


def normalizar_nombre_docente(nombre: str | None) -> str:
    """Normaliza espacios repetidos en el nombre de un docente.

    Args:
        nombre: Nombre ingresado o ``None``.

    Returns:
        str: Nombre sin espacios exteriores ni repetidos.
    """
    return re.sub(r"\s+", " ", (nombre or "").strip())


def error_nombre_docente(nombre: str | None) -> str | None:
    """Valida que el nombre tenga al menos nombre y apellido.

    Args:
        nombre: Nombre del docente.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valido.
    """
    valor = normalizar_nombre_docente(nombre)
    if not valor:
        return "El nombre del docente es obligatorio."
    palabras = valor.split(" ")
    if len(palabras) < MIN_PALABRAS_NOMBRE:
        return "Ingresá nombre y apellido, por ejemplo: Juan Pérez."
    for palabra in palabras:
        letras = palabra.replace("'", "").replace("-", "")
        if len(letras) < MIN_LETRAS_PALABRA or not letras.isalpha():
            return "Ingresá nombre y apellido, por ejemplo: Juan Pérez."
    return None


def normalizar_legajo(legajo: str | None) -> str | None:
    """Normaliza el legajo quitando espacios exteriores.

    Args:
        legajo: Legajo ingresado o ``None``.

    Returns:
        str | None: Legajo limpio, o ``None`` si queda vacio.
    """
    valor = (legajo or "").strip()
    return valor or None


def error_legajo(legajo: str | None) -> str | None:
    """Valida el formato del legajo docente.

    Args:
        legajo: Legajo ya normalizado.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valido.
    """
    if not legajo:
        return None
    if not PATRON_LEGAJO.fullmatch(legajo):
        return "El legajo debe tener entre 1 y 5 números. Ejemplo: 12345."
    return None


def normalizar_email(email: str | None) -> str | None:
    """Normaliza el correo electronico.

    Args:
        email: Correo ingresado o ``None``.

    Returns:
        str | None: Correo sin espacios exteriores y en minusculas, o
            ``None`` si queda vacio.
    """
    valor = (email or "").strip().lower()
    return valor or None


def error_email(email: str | None) -> str | None:
    """Valida el formato general del correo electronico.

    Args:
        email: Correo ya normalizado.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valido.
    """
    if not email:
        return None
    if len(email) > MAX_LARGO_EMAIL or not PATRON_EMAIL.fullmatch(email):
        return (
            "Ingresá un correo válido, por ejemplo: "
            "nombre.apellido@unrn.edu.ar."
        )
    return None


def normalizar_telefono(telefono: str | None) -> str | None:
    """Normaliza los espacios exteriores del telefono.

    Args:
        telefono: Telefono ingresado o ``None``.

    Returns:
        str | None: Telefono limpio, o ``None`` si queda vacio.
    """
    valor = (telefono or "").strip()
    return valor or None


def error_telefono(telefono: str | None) -> str | None:
    """Valida el formato numerico del telefono.

    Args:
        telefono: Telefono ya normalizado.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valido.
    """
    if not telefono:
        return None
    if len(telefono) > MAX_LARGO_TELEFONO or not PATRON_TELEFONO.fullmatch(
        telefono
    ):
        return "Ingresá un teléfono válido, por ejemplo: " "+54 9 294 462-3333."
    digitos = sum(caracter.isdigit() for caracter in telefono)
    if not MIN_DIGITOS_TELEFONO <= digitos <= MAX_DIGITOS_TELEFONO:
        return "El teléfono debe tener entre 8 y 15 números."
    return None
