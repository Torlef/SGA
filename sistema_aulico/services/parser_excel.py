"""Parser flexible para archivos Excel de programacion academica.

Este modulo permite parsear archivos Excel con distintas estructuras de
columnas, normalizando los datos para su carga automatica en el sistema de
gestion aulica.

Soporta variaciones en:
    - Orden y nombre de columnas
    - Formatos de horario (con/sin minutos, distintos separadores)
    - Nombres de locaciones y aulas
    - Deteccion automatica de materias virtuales
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.worksheet.worksheet import Worksheet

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

PALABRAS_MODALIDAD: dict[str, str] = {
    "virtual": "virtual",
    "presencial": "presencial",
    "hibrida": "hibrida",
    "hibrido": "hibrida",
    "mixta": "hibrida",
    "mixto": "hibrida",
}

PATRON_SUFIJO_MODALIDAD = re.compile(
    r"\s*[-\u2013]?\s*"
    r"(VIRTUAL|HIBRIDA|HÍBRIDA|HIBRIDO|HÍBRIDO|PRESENCIAL|MIXTA|MIXTO)"
    r"\s*$"
)

ALIASES_LOCACION: dict[str, str] = {
    "anasagasti 2": "Anasagasti",
    "anasagasti": "Anasagasti",
    "tacuari 150": "Tacuari",
    "tacuari": "Tacuari",
    "san martin": "San Martin",
    "escuelas": "Escuelas",
}

MAPEO_DIAS: dict[str, int] = {
    "lunes": 1,
    "martes": 2,
    "miercoles": 3,
    "jueves": 4,
    "viernes": 5,
    "sabado": 6,
    "domingo": 7,
}

FILAS_ENCABEZADO_MAXIMAS = 20
MINIMO_COINCIDENCIAS_ENCABEZADO = 4
MINIMO_CELDAS_FILA = 2
LONGITUD_MINIMA_MATERIA = 3
FILA_CARRERA_METADATA = 2
FILA_PERIODO_METADATA = 4


def normalizar_texto(texto: object) -> str:
    """Normaliza un texto quitando acentos y espacios extra.

    Args:
        texto: Valor a normalizar.

    Returns:
        str: Texto en minusculas, sin acentos ni espacios extra. Retorna
            una cadena vacia si el valor no es un string.
    """
    if not texto or not isinstance(texto, str):
        return ""
    texto = texto.strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(
        caracter for caracter in texto if not unicodedata.combining(caracter)
    )
    return re.sub(r"\s+", " ", texto)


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


def parsear_horario(textoHorario: object) -> tuple[str | None, str | None]:
    """Parsea un rango horario escrito en formato flexible.

    Soporta formatos como ``"14 a 18"``, ``"15:00 A 17:00"`` y
    ``"09:00 a 13:00"``.

    Args:
        textoHorario: Texto del rango horario a parsear.

    Returns:
        tuple: Hora de inicio y de fin en formato ``"HH:MM"``. Ambos
            valores son ``None`` si no se puede parsear.
    """
    if not textoHorario or not isinstance(textoHorario, str):
        return None, None

    patron = r"(\d{1,2})(?::(\d{2}))?\s*[aA]\s*(\d{1,2})(?::(\d{2}))?"
    coincidencia = re.search(patron, textoHorario.strip())

    if not coincidencia:
        return None, None

    horaInicioNum = int(coincidencia.group(1))
    minutoInicio = coincidencia.group(2) or "00"
    horaFinNum = int(coincidencia.group(3))
    minutoFin = coincidencia.group(4) or "00"

    horaInicio = f"{horaInicioNum:02d}:{minutoInicio}"
    horaFin = f"{horaFinNum:02d}:{minutoFin}"

    return horaInicio, horaFin


def parsear_dia(textoDia: object) -> int | None:
    """Convierte el nombre de un dia a su numero correspondiente.

    Args:
        textoDia: Nombre del dia en espanol (sin distinguir mayusculas).

    Returns:
        int | None: Numero del dia (1=Lunes, ..., 7=Domingo), o ``None``
            si no se reconoce.
    """
    if not textoDia or not isinstance(textoDia, str):
        return None
    diaNormalizado = normalizar_texto(textoDia)
    return MAPEO_DIAS.get(diaNormalizado)


def normalizar_locacion(textoLugar: object) -> str | None:
    """Normaliza el nombre de una locacion usando aliases conocidos.

    Args:
        textoLugar: Nombre de la locacion tal como aparece en el Excel.

    Returns:
        str | None: Nombre normalizado de la locacion. Si no hay
            coincidencia con los aliases, retorna el texto en title case.
            Retorna ``None`` si el valor no es un string.
    """
    if not textoLugar or not isinstance(textoLugar, str):
        return None
    lugarNormalizado = normalizar_texto(textoLugar)
    for alias, nombreReal in ALIASES_LOCACION.items():
        if alias in lugarNormalizado:
            return nombreReal
    return textoLugar.strip().title()


def normalizar_valor_celda(valor: object) -> str | None:
    """Normaliza un valor de celda a texto.

    Convierte los floats enteros a int para evitar valores como ``"7.0"``.

    Args:
        valor: Valor de la celda del Excel.

    Returns:
        str | None: Valor como texto sin espacios extremos, o ``None`` si
            esta vacio.
    """
    if valor is None:
        return None
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    resultado = str(valor).strip()
    return resultado if resultado else None


def normalizar_modalidad(texto: object) -> str | None:
    """Convierte un texto de modalidad en presencial, virtual o hibrida.

    Args:
        texto: Valor de una columna de modalidad o de lugar.

    Returns:
        str | None: Modalidad normalizada, o ``None`` si el texto no es
            una modalidad reconocible.
    """
    normalizado = normalizar_texto(texto)
    if not normalizado:
        return None
    for palabra, modalidad in PALABRAS_MODALIDAD.items():
        if re.search(rf"\b{palabra}\b", normalizado):
            return modalidad
    return None


def detectar_modalidad(
    textoLugar: object,
    textoAula: object,
    nombreMateria: object,
) -> str:
    """Detecta la modalidad de una comision a partir de sus campos.

    La columna de lugar o modalidad tiene prioridad, despues el aula y por
    ultimo un sufijo en mayusculas del nombre de la materia. Ese sufijo es
    habitual en las planillas ITEL (``"MATERIA VIRTUAL"``,
    ``"MATERIA - HIBRIDA"``).

    Args:
        textoLugar: Valor de la columna lugar o modalidad.
        textoAula: Valor de la columna aula.
        nombreMateria: Nombre de la materia tal como aparece en la planilla.

    Returns:
        str: ``"presencial"``, ``"virtual"`` o ``"hibrida"``.
    """
    for campo in (textoLugar, textoAula):
        modalidad = normalizar_modalidad(campo)
        if modalidad:
            return modalidad

    if isinstance(nombreMateria, str):
        coincidencia = PATRON_SUFIJO_MODALIDAD.search(nombreMateria)
        if coincidencia:
            return PALABRAS_MODALIDAD.get(
                normalizar_texto(coincidencia.group(1)), "presencial"
            )

    return "presencial"


def limpiar_nombre_materia(nombre: object) -> object:
    """Quita el sufijo de modalidad en mayusculas del nombre de la materia.

    Solo elimina sufijos escritos en mayusculas para no romper nombres
    legitimos como ``"Realidad Virtual"``.

    Args:
        nombre: Nombre de la materia.

    Returns:
        object: Nombre sin el sufijo de modalidad, o el valor original si
            no es un string o el resultado es demasiado corto.
    """
    if not isinstance(nombre, str):
        return nombre
    limpio = PATRON_SUFIJO_MODALIDAD.sub("", nombre).strip()
    return limpio if len(limpio) >= LONGITUD_MINIMA_MATERIA else nombre.strip()


def detectar_virtual(
    textoLugar: object,
    textoAula: object,
    nombreMateria: object,
) -> bool:
    """Detecta si una materia es virtual basandose en sus campos.

    Args:
        textoLugar: Valor de la columna lugar/modalidad.
        textoAula: Valor de la columna aula.
        nombreMateria: Nombre de la materia.

    Returns:
        bool: ``True`` si alguno de los campos contiene la palabra
            ``"virtual"``, ``False`` en caso contrario.
    """
    campos = [textoLugar, textoAula, nombreMateria]
    for campo in campos:
        if (
            campo
            and isinstance(campo, str)
            and "virtual" in normalizar_texto(campo)
        ):
            return True
    return False


def _texto_limpio(valor: object) -> str | None:
    """Retorna un texto sin espacios extremos.

    Args:
        valor: Valor de la celda.

    Returns:
        str | None: Texto normalizado, o ``None`` si no es un string.
    """
    if not isinstance(valor, str):
        return None
    return valor.strip()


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


def _normalizar_regimen(valor: object) -> str:
    """Normaliza el regimen de una materia.

    Args:
        valor: Valor de la columna regimen.

    Returns:
        str: ``"anual"`` o ``"cuatrimestral"``.
    """
    if valor and isinstance(valor, str) and "anual" in normalizar_texto(valor):
        return "anual"
    return "cuatrimestral"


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


def _texto_celda(valor: object) -> str | None:
    """Convierte una celda en texto sin espacios extremos.

    Args:
        valor: Valor de la celda.

    Returns:
        str | None: Texto de la celda, o ``None`` si esta vacia.
    """
    if not valor:
        return None
    return str(valor).strip()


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
        if not _fila_tiene_datos(filaValores):
            continue
        if _es_fila_encabezado(filaValores):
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
        materia = materias.setdefault(
            codigoActual,
            {
                "codigoSiu": codigoActual,
                "nombre": nombreActual,
                "regimen": regimenActual,
                "anioPlan": anioPlanActual,
                "comisiones": [],
            },
        )
        materia["comisiones"].append(comision)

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
