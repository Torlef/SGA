"""Mapeo de columnas y deteccion de encabezados del Excel."""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from openpyxl.worksheet.worksheet import Worksheet

from core.utilidades import normalizar_texto

PATRONES_COLUMNAS: dict[str, list[str]] = {
    "codigo": ["codigo", "cod", "siu"],
    "materia": ["materia", "asignatura"],
    "regimen": ["regimen", "cuatrimestral", "anual"],
    "comision": ["teor", "prac", "comision"],
    "dia": ["dia"],
    "lugar": ["lugar"],
    "modalidad": ["modalidad"],
    "aula": ["aula"],
    "horario": ["hora", "horario"],
    "cupo": ["cupo"],
    "docente": ["docente", "profesor"],
    "auxiliar": ["auxiliar"],
    "promociona": ["promoc"],
    "nota": ["nota", "calificacion"],
    "legajo": ["legajo"],
}

FILAS_ENCABEZADO_MAXIMAS = 20

MINIMO_COINCIDENCIAS_ENCABEZADO = 4

MINIMO_CELDAS_FILA = 2


def es_planilla_docentes(hoja: Worksheet) -> bool:
    """Indica si la primera fila parece una planilla de docentes.

    Args:
        hoja: Hoja de Excel a revisar.

    Returns:
        bool: ``True`` si tiene columnas de legajo, email y telefono.
    """
    columnas = {
        normalizar_texto(str(celda.value)) for celda in hoja[1] if celda.value
    }
    return {"legajo", "email", "telefono"} <= columnas


def mapear_columnas(filaHeaders: Iterable[object]) -> dict[str, int]:
    """Mapea las columnas del Excel a campos semanticos.

    Recorre cada celda del header, la normaliza y busca coincidencias con
    las keywords definidas en ``PATRONES_COLUMNAS``.

    Args:
        filaHeaders: Valores de la fila de headers del Excel.

    Returns:
        dict: Mapeo de campo a indice de columna. Solo incluye los campos
            detectados.
    """
    mapeo: dict[str, int] = {}
    for indiceCelda, valorCelda in enumerate(filaHeaders):
        textoNormalizado = normalizar_texto(
            str(valorCelda) if valorCelda else ""
        )
        if not textoNormalizado:
            continue
        for nombreCampo, keywords in PATRONES_COLUMNAS.items():
            if nombreCampo in mapeo:
                continue
            for keyword in keywords:
                if keyword in textoNormalizado:
                    mapeo[nombreCampo] = indiceCelda
                    break
    return mapeo


def encontrar_fila_headers(
    hoja: Worksheet,
) -> tuple[int | None, dict[str, int] | None]:
    """Encuentra la fila de headers en la hoja de Excel.

    Escanea las primeras 20 filas buscando la que contenga al menos 4
    coincidencias con las keywords de columnas.

    Args:
        hoja: Hoja de openpyxl a analizar.

    Returns:
        tuple: Numero de fila de headers (1-based) y mapeo de columnas.
            Ambos son ``None`` si no se encuentra una fila valida.
    """
    maximoFilas = hoja.max_row or FILAS_ENCABEZADO_MAXIMAS
    for numeroFila in range(
        1, min(FILAS_ENCABEZADO_MAXIMAS + 1, maximoFilas + 1)
    ):
        filaValores = [celda.value for celda in hoja[numeroFila]]
        mapeo = mapear_columnas(filaValores)
        if len(mapeo) >= MINIMO_COINCIDENCIAS_ENCABEZADO:
            return numeroFila, mapeo
    return None, None


def _fila_tiene_datos(filaValores: Sequence[object]) -> bool:
    """Indica si una fila tiene al menos dos valores cargados.

    Args:
        filaValores: Valores de la fila del Excel.

    Returns:
        bool: ``True`` si hay dos o mas celdas no vacias.
    """
    return (
        sum(1 for valor in filaValores if valor is not None)
        >= MINIMO_CELDAS_FILA
    )


def _es_fila_encabezado(filaValores: Sequence[object]) -> bool:
    """Detecta filas que repiten los encabezados dentro del cuerpo.

    Args:
        filaValores: Valores de la fila del Excel.

    Returns:
        bool: ``True`` si la fila parece un encabezado de columnas.
    """
    for valorCelda in filaValores:
        if not valorCelda or not isinstance(valorCelda, str):
            continue
        textoNormalizado = normalizar_texto(valorCelda)
        if "codigo" in textoNormalizado and "materia" in textoNormalizado:
            return True
        if "asignatura" in textoNormalizado and "dia" in textoNormalizado:
            return True
    return False
