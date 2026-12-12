"""Utilidades de color para materias y calendario."""

from __future__ import annotations

import colorsys
import hashlib
import re

COLOR_HEX_VALIDO = re.compile(r"^#[0-9a-fA-F]{6}$")
COLOR_POR_DEFECTO = "#b32626"
HUSOS_TONO = 360
LUMINOSIDAD_COLOR = 0.45
SATURACION_COLOR = 0.65
MAXIMO_CANAL_RGB = 255
LONGITUD_HEX_TONO = 8
TEXTO_CLARO = "#ffffff"
TEXTO_OSCURO = "#1a1a1a"
UMBRAL_LUMINANCIA = 0.179
UMBRAL_CANAL_LINEAL = 0.03928
DIVISOR_CANAL_BAJO = 12.92
PESO_ROJO = 0.2126
PESO_VERDE = 0.7152
PESO_AZUL = 0.0722


def es_color_valido(color: str | None) -> bool:
    """Indica si un color tiene formato hexadecimal ``#rrggbb``.

    Args:
        color: Color a validar. Puede ser ``None``.

    Returns:
        bool: ``True`` si el color tiene el formato esperado.
    """
    return bool(color and COLOR_HEX_VALIDO.match(color))


def color_para_codigo(codigo: str | None) -> str:
    """Genera un color hexadecimal estable a partir de un codigo.

    Args:
        codigo: Codigo SIU o identificador de la materia. Si esta vacio se
            devuelve el color institucional por defecto.

    Returns:
        str: Color hexadecimal determinista, igual entre reinicios.
    """
    if not codigo:
        return COLOR_POR_DEFECTO

    digest = hashlib.sha1(codigo.encode()).hexdigest()
    tono = int(digest[:LONGITUD_HEX_TONO], 16) % HUSOS_TONO
    rojo, verde, azul = colorsys.hls_to_rgb(
        tono / HUSOS_TONO,
        LUMINOSIDAD_COLOR,
        SATURACION_COLOR,
    )
    rojoInt = int(rojo * MAXIMO_CANAL_RGB)
    verdeInt = int(verde * MAXIMO_CANAL_RGB)
    azulInt = int(azul * MAXIMO_CANAL_RGB)
    return f"#{rojoInt:02x}{verdeInt:02x}{azulInt:02x}"


def normalizar_color(color: str | None, codigo: str | None) -> str:
    """Devuelve un color hexadecimal valido.

    Si el color existente ya es hexadecimal, se conserva. En caso contrario
    se recalcula a partir del codigo de la materia.

    Args:
        color: Color actual, posiblemente en formato HSL o vacio.
        codigo: Codigo SIU o nombre de la materia.

    Returns:
        str: Color hexadecimal valido.
    """
    if color and es_color_valido(color):
        return color.lower()
    return color_para_codigo(codigo)


def _canal_lineal(valor: int) -> float:
    """Convierte un canal RGB a luminancia lineal.

    Args:
        valor: Canal entre 0 y 255.

    Returns:
        float: Canal normalizado y corregido por gamma.
    """
    canal = valor / MAXIMO_CANAL_RGB
    if canal <= UMBRAL_CANAL_LINEAL:
        return canal / DIVISOR_CANAL_BAJO
    return ((canal + 0.055) / 1.055) ** 2.4


def color_texto_contraste(color: str | None) -> str:
    """Devuelve un color de texto legible sobre un fondo hexadecimal.

    Usa la luminancia relativa del fondo para elegir entre texto blanco o
    texto oscuro. Si el color no es valido, devuelve texto blanco.

    Args:
        color: Color de fondo en formato ``#rrggbb``.

    Returns:
        str: Color de texto con mejor contraste sobre el fondo.
    """
    if not es_color_valido(color):
        return TEXTO_CLARO
    rojo = _canal_lineal(int(color[1:3], 16))
    verde = _canal_lineal(int(color[3:5], 16))
    azul = _canal_lineal(int(color[5:7], 16))
    luminancia = PESO_ROJO * rojo + PESO_VERDE * verde + PESO_AZUL * azul
    if luminancia > UMBRAL_LUMINANCIA:
        return TEXTO_OSCURO
    return TEXTO_CLARO
