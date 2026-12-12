"""Extraccion de metadata de las hojas del Excel."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from openpyxl.worksheet.worksheet import Worksheet

from core.utilidades import normalizar_texto
from modulos.programacion.parser_excel_valores import _texto_limpio

FILA_CARRERA_METADATA = 2

FILA_PERIODO_METADATA = 4


def _extraer_periodo(texto: object) -> dict[str, Any] | None:
    """Extrae el anio y el cuatrimestre del texto de periodo.

    Args:
        texto: Valor de la celda de periodo.

    Returns:
        dict | None: Periodo con nombre, anio y cuatrimestre. Retorna
            ``None`` si no se detectan ambos datos.
    """
    if not (texto and isinstance(texto, str)):
        return None
    textoPeriodo = texto.strip()

    coincidenciaAnio = re.search(r"(\d{4})", textoPeriodo)
    anio = int(coincidenciaAnio.group(1)) if coincidenciaAnio else None

    textoNorm = normalizar_texto(textoPeriodo)
    coincidenciaCuatri = re.search(
        r"(\d)\s*(?:°|º|o|er|do|ro)?\s*cuatri", textoNorm
    )
    cuatrimestre = (
        int(coincidenciaCuatri.group(1)) if coincidenciaCuatri else None
    )

    if not anio or not cuatrimestre:
        return None
    return {
        "nombre": f"{cuatrimestre}° cuatrimestre {anio}",
        "anio": anio,
        "cuatrimestre": cuatrimestre,
    }


def extraer_metadata(hoja: Worksheet) -> dict[str, Any]:
    """Extrae la carrera y el periodo del encabezado del Excel.

    Busca el nombre de la carrera en la fila 2 y el periodo en la fila 4.

    Args:
        hoja: Hoja de openpyxl a analizar.

    Returns:
        dict: Diccionario con las claves ``"carrera"`` y ``"periodo"``.
            Los valores pueden ser ``None`` si no se detectan.
    """
    metadata: dict[str, Any] = {"carrera": None, "periodo": None}
    maximoFilas = hoja.max_row or 0

    if maximoFilas >= FILA_CARRERA_METADATA:
        carrera = _texto_limpio(
            hoja.cell(row=FILA_CARRERA_METADATA, column=1).value
        )
        if carrera is not None:
            metadata["carrera"] = carrera

    if maximoFilas >= FILA_PERIODO_METADATA:
        metadata["periodo"] = _extraer_periodo(
            hoja.cell(row=FILA_PERIODO_METADATA, column=1).value
        )

    return metadata


def extraer_anio_plan(valorCelda: object) -> int | None:
    """Extrae el ano del plan de estudios de una celda.

    Busca patrones como ``"1° ANO"``, ``"2 ANO"`` o ``"3er ANO"``.

    Args:
        valorCelda: Valor de la celda a analizar.

    Returns:
        int | None: Numero de ano, o ``None`` si no se detecta.
    """
    if not valorCelda or not isinstance(valorCelda, str):
        return None
    textoNormalizado = normalizar_texto(valorCelda)
    patron = r"(\d+)\s*(?:°|º|o|er|do|ro)?\s*(?:ano|año)"
    coincidencia = re.search(patron, textoNormalizado)
    if coincidencia:
        return int(coincidencia.group(1))
    return None


def _obtener_valor_fila(
    filaValores: Sequence[object],
    mapeoColumnas: dict[str, int],
    campo: str,
) -> object:
    """Obtiene el valor de una columna mapeada dentro de una fila.

    Args:
        filaValores: Valores de la fila.
        mapeoColumnas: Diccionario de campo a indice de columna.
        campo: Nombre logico del campo.

    Returns:
        object: Valor de la celda, o ``None`` si la columna no existe o
            esta fuera del rango de la fila.
    """
    indice = mapeoColumnas.get(campo)
    if indice is not None and indice < len(filaValores):
        return filaValores[indice]
    return None


def _detectar_anio_fila(
    filaValores: Sequence[object],
) -> int | None:
    """Busca el ano de plan en una fila.

    Args:
        filaValores: Valores de la fila del Excel.

    Returns:
        int | None: Ano de plan detectado, o ``None`` si no aparece.
    """
    for valorCelda in filaValores:
        anioDetectado = extraer_anio_plan(valorCelda)
        if anioDetectado:
            return anioDetectado
    return None


def _anio_plan_encabezado(
    hoja: Worksheet,
    numeroFilaHeaders: int,
) -> int | None:
    """Busca el ano de plan en las filas previas a los encabezados.

    Args:
        hoja: Hoja de openpyxl.
        numeroFilaHeaders: Fila donde comienzan los encabezados.

    Returns:
        int | None: Ultimo ano de plan detectado antes de los datos.
    """
    anioPlan = None
    for numeroFila in range(1, numeroFilaHeaders + 1):
        filaValores = [celda.value for celda in hoja[numeroFila]]
        detectado = _detectar_anio_fila(filaValores)
        if detectado:
            anioPlan = detectado
    return anioPlan
