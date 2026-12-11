"""Normalizacion y parseo de valores del Excel."""

from __future__ import annotations

import re

from core.utilidades import normalizar_texto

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

LONGITUD_MINIMA_MATERIA = 3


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
