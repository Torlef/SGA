"""Lectura de filas y parseo principal del Excel."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.worksheet import Worksheet

from modulos.programacion.parser_excel_columnas import (
    _es_fila_encabezado,
    _fila_tiene_datos,
    encontrar_fila_headers,
    es_planilla_docentes,
)
from modulos.programacion.parser_excel_metadata import (
    _anio_plan_encabezado,
    _detectar_anio_fila,
    _obtener_valor_fila,
    extraer_metadata,
)
from modulos.programacion.parser_excel_valores import (
    _normalizar_regimen,
    _texto_celda,
    detectar_modalidad,
    limpiar_nombre_materia,
    normalizar_locacion,
    normalizar_modalidad,
    normalizar_valor_celda,
    parsear_dia,
    parsear_horario,
)


def _leer_datos_materia(
    filaValores: Sequence[object],
    mapeoColumnas: dict[str, int],
) -> tuple[str, object, str | None, str] | None:
    """Lee codigo, nombre y regimen de una fila de materia.

    Args:
        filaValores: Valores de la fila del Excel.
        mapeoColumnas: Diccionario de campo a indice de columna.

    Returns:
        tuple | None: Codigo, nombre limpio, nombre crudo y regimen.
            Retorna ``None`` si la fila no trae un codigo de materia.
    """
    codigoValor = _obtener_valor_fila(filaValores, mapeoColumnas, "codigo")
    if not (
        codigoValor and isinstance(codigoValor, str) and codigoValor.strip()
    ):
        return None

    nombreCrudo = _obtener_valor_fila(filaValores, mapeoColumnas, "materia")
    if nombreCrudo and isinstance(nombreCrudo, str):
        nombreCrudo = nombreCrudo.strip()
        nombreActual = limpiar_nombre_materia(nombreCrudo)
    else:
        nombreCrudo = None
        nombreActual = None

    regimen = _normalizar_regimen(
        _obtener_valor_fila(filaValores, mapeoColumnas, "regimen")
    )
    return codigoValor.strip(), nombreActual, nombreCrudo, regimen


def _leer_horario(
    filaValores: Sequence[object],
    mapeoColumnas: dict[str, int],
) -> tuple[str, str] | None:
    """Lee y valida el horario de una fila.

    Args:
        filaValores: Valores de la fila del Excel.
        mapeoColumnas: Diccionario de campo a indice de columna.

    Returns:
        tuple | None: Hora de inicio y fin, o ``None`` si no son validas.
    """
    horarioValor = _obtener_valor_fila(filaValores, mapeoColumnas, "horario")
    if not horarioValor:
        return None
    horaInicio, horaFin = parsear_horario(horarioValor)
    if not horaInicio or not horaFin:
        return None
    return horaInicio, horaFin


def _leer_lugar_modalidad(
    filaValores: Sequence[object],
    mapeoColumnas: dict[str, int],
) -> tuple[object, str | None]:
    """Separa los valores de lugar y modalidad de una fila.

    Args:
        filaValores: Valores de la fila del Excel.
        mapeoColumnas: Diccionario de campo a indice de columna.

    Returns:
        tuple: Valor de lugar y modalidad detectada en la columna.
    """
    indiceLugar = mapeoColumnas.get("lugar")
    indiceModalidad = mapeoColumnas.get("modalidad")
    if indiceLugar is not None and indiceLugar == indiceModalidad:
        valorCombinado = _obtener_valor_fila(
            filaValores, mapeoColumnas, "lugar"
        )
        modalidad = normalizar_modalidad(valorCombinado)
        lugar = None if modalidad else valorCombinado
        return lugar, modalidad
    lugar = _obtener_valor_fila(filaValores, mapeoColumnas, "lugar")
    modalidad = normalizar_modalidad(
        _obtener_valor_fila(filaValores, mapeoColumnas, "modalidad")
    )
    return lugar, modalidad


def _leer_cupo(
    filaValores: Sequence[object],
    mapeoColumnas: dict[str, int],
) -> int | None:
    """Lee el cupo numerico de una fila.

    Args:
        filaValores: Valores de la fila del Excel.
        mapeoColumnas: Diccionario de campo a indice de columna.

    Returns:
        int | None: Cupo como entero, o ``None`` si no es numerico.
    """
    cupoValor = _obtener_valor_fila(filaValores, mapeoColumnas, "cupo")
    if cupoValor and isinstance(cupoValor, (int, float)):
        return int(cupoValor)
    return None


def _parsear_comision(
    filaValores: Sequence[object],
    mapeoColumnas: dict[str, int],
    nombreCrudo: str | None,
) -> dict[str, Any] | None:
    """Construye la comision de una fila a partir de sus columnas.

    Args:
        filaValores: Valores de la fila del Excel.
        mapeoColumnas: Diccionario de campo a indice de columna.
        nombreCrudo: Nombre de materia sin limpiar, para detectar modalidad.

    Returns:
        dict | None: Datos de la comision, o ``None`` si la fila no tiene
            dia u horario validos.
    """
    diaValor = _obtener_valor_fila(filaValores, mapeoColumnas, "dia")
    diaNumero = parsear_dia(diaValor) if diaValor else None
    if not diaNumero:
        return None

    horario = _leer_horario(filaValores, mapeoColumnas)
    if not horario:
        return None
    horaInicio, horaFin = horario

    lugarValor, modalidadColumna = _leer_lugar_modalidad(
        filaValores, mapeoColumnas
    )
    aulaValor = _obtener_valor_fila(filaValores, mapeoColumnas, "aula")
    aulaNombre = normalizar_valor_celda(aulaValor)

    modalidad = modalidadColumna or detectar_modalidad(
        lugarValor, aulaValor, nombreCrudo
    )
    locacion = normalizar_locacion(lugarValor) if lugarValor else None
    if modalidad == "virtual":
        locacion = None
        aulaNombre = None

    notaValor = _obtener_valor_fila(filaValores, mapeoColumnas, "nota")
    nota = normalizar_valor_celda(notaValor) if notaValor else None

    return {
        "tipo": normalizar_valor_celda(
            _obtener_valor_fila(filaValores, mapeoColumnas, "comision")
        ),
        "dia": diaNumero,
        "locacion": locacion,
        "aula": aulaNombre,
        "horaInicio": horaInicio,
        "horaFin": horaFin,
        "cupo": _leer_cupo(filaValores, mapeoColumnas),
        "docente": _texto_celda(
            _obtener_valor_fila(filaValores, mapeoColumnas, "docente")
        ),
        "auxiliar": _texto_celda(
            _obtener_valor_fila(filaValores, mapeoColumnas, "auxiliar")
        ),
        "promociona": _texto_celda(
            _obtener_valor_fila(filaValores, mapeoColumnas, "promociona")
        ),
        "nota": nota,
        "legajo": normalizar_valor_celda(
            _obtener_valor_fila(filaValores, mapeoColumnas, "legajo")
        ),
        "modalidad": modalidad,
        "linkVirtual": None,
        "esVirtual": modalidad == "virtual",
    }


def _fila_procesable(filaValores: list[object]) -> bool:
    """Indica si una fila puede contener una comision.

    Args:
        filaValores: Valores de la fila.

    Returns:
        bool: ``True`` si tiene datos y no es un encabezado.
    """
    return _fila_tiene_datos(filaValores) and not _es_fila_encabezado(
        filaValores
    )


def _agregar_comision(
    materias: dict[str, dict[str, Any]],
    codigo: str,
    nombre: object,
    regimen: str | None,
    anio_plan: int | None,
    comision: dict[str, Any],
) -> None:
    """Agrega una comision a su materia y registra nombres alternativos.

    Args:
        materias: Materias agrupadas por codigo.
        codigo: Codigo de la materia.
        nombre: Nombre de la materia.
        regimen: Regimen de la materia.
        anio_plan: Anio de plan detectado.
        comision: Comision normalizada.
    """
    materia = materias.setdefault(
        codigo,
        {
            "codigoSiu": codigo,
            "nombre": nombre,
            "regimen": regimen,
            "anioPlan": anio_plan,
            "comisiones": [],
        },
    )
    if nombre and materia["nombre"] != nombre:
        materia.setdefault("nombres_alternativos", []).append(nombre)
    materia["comisiones"].append(comision)


def _procesar_filas_materias(
    hoja: Worksheet,
    numeroFilaHeaders: int,
    mapeoColumnas: dict[str, int],
) -> list[dict[str, Any]]:
    """Recorre las filas del Excel y agrupa comisiones por materia.

    Args:
        hoja: Hoja de openpyxl a analizar.
        numeroFilaHeaders: Fila donde comienzan los datos.
        mapeoColumnas: Diccionario de campo a indice de columna.

    Returns:
        list: Materias con sus comisiones.
    """
    materias: dict[str, dict[str, Any]] = {}
    codigoActual: str | None = None
    nombreActual: object = None
    nombreCrudo: str | None = None
    regimenActual: str | None = None
    anioPlanActual = _anio_plan_encabezado(hoja, numeroFilaHeaders)
    indiceComision = 0
    maximoFilas = hoja.max_row or 0

    for numeroFila in range(numeroFilaHeaders + 1, maximoFilas + 1):
        filaValores = [celda.value for celda in hoja[numeroFila]]

        anioPlanDetectado = _detectar_anio_fila(filaValores)
        if anioPlanDetectado:
            anioPlanActual = anioPlanDetectado
            continue
        if not _fila_procesable(filaValores):
            continue

        datosMateria = _leer_datos_materia(filaValores, mapeoColumnas)
        if datosMateria:
            codigoActual, nombreActual, nombreCrudo, regimenActual = (
                datosMateria
            )

        if not codigoActual:
            continue

        comision = _parsear_comision(filaValores, mapeoColumnas, nombreCrudo)
        if not comision:
            continue

        indiceComision += 1
        comision["indice"] = indiceComision
        _agregar_comision(
            materias,
            codigoActual,
            nombreActual,
            regimenActual,
            anioPlanActual,
            comision,
        )

    return list(materias.values())


def _abrir_excel(rutaArchivo: str | Path) -> Workbook:
    """Abre un workbook y valida que sea un .xlsx legible.

    Args:
        rutaArchivo: Ruta absoluta o relativa al archivo ``.xlsx``.

    Returns:
        Workbook: Libro abierto con al menos una hoja.

    Raises:
        ValueError: Si el archivo no es un .xlsx valido o no tiene hojas.
    """
    try:
        workbook = load_workbook(rutaArchivo, data_only=True)
    except (
        BadZipFile,
        InvalidFileException,
        KeyError,
        OSError,
        ValueError,
    ) as error:
        raise ValueError("El archivo no es un Excel .xlsx válido.") from error
    if not workbook.sheetnames or workbook.active is None:
        workbook.close()
        raise ValueError("El archivo no contiene hojas.")
    return workbook


def parsear_excel(rutaArchivo: str | Path) -> dict[str, Any]:
    """Parsea un archivo Excel de programacion academica.

    Orquesta el parseo completo: abre el workbook, extrae la metadata,
    encuentra los headers, agrupa por codigo de materia y arma cada
    comision con dia, horario, locacion, aula y docentes.

    Args:
        rutaArchivo: Ruta absoluta o relativa al archivo ``.xlsx``.

    Returns:
        dict: Estructura con ``"carrera"``, ``"periodo"`` y la lista de
            ``"materias"`` con sus comisiones.

    Raises:
        ValueError: Si el archivo no es valido o no tiene la fila de
            headers.
    """
    workbook = _abrir_excel(rutaArchivo)
    try:
        hoja = workbook.active
        if es_planilla_docentes(hoja):
            raise ValueError(
                "Esta planilla es de docentes. Importala desde "
                "Docentes > Planilla."
            )
        metadata = extraer_metadata(hoja)
        numeroFilaHeaders, mapeoColumnas = encontrar_fila_headers(hoja)
        if not numeroFilaHeaders or not mapeoColumnas:
            raise ValueError(
                "No se pudo encontrar la fila de headers en el Excel."
            )

        materias = _procesar_filas_materias(
            hoja, numeroFilaHeaders, mapeoColumnas
        )

        return {
            "carrera": metadata["carrera"],
            "periodo": metadata["periodo"],
            "materias": materias,
        }
    finally:
        workbook.close()
