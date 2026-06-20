"""Parser flexible para archivos Excel de programacion academica.

Este modulo permite parsear archivos Excel con distintas estructuras de columnas,
normalizando los datos para su carga automatica en el sistema de gestion aulica.

Soporta variaciones en:
    - Orden y nombre de columnas
    - Formatos de horario (con/sin minutos, distintos separadores)
    - Nombres de locaciones y aulas
    - Deteccion automatica de materias virtuales
"""

import re
import unicodedata
from openpyxl import load_workbook


PATRONES_COLUMNAS = {
    "codigo": ["codigo", "cod", "siu"],
    "materia": ["materia", "asignatura"],
    "regimen": ["regimen", "cuatrimestral", "anual"],
    "comision": ["teor", "prac", "comision"],
    "dia": ["dia"],
    "lugar": ["lugar", "modalidad"],
    "aula": ["aula"],
    "horario": ["hora", "horario"],
    "cupo": ["cupo"],
    "docente": ["docente", "profesor"],
    "auxiliar": ["auxiliar"],
    "promociona": ["promoc"],
}

ALIASES_LOCACION = {
    "anasagasti 2": "Anasagasti",
    "anasagasti": "Anasagasti",
    "tacuari 150": "Tacuari",
    "tacuari": "Tacuari",
    "san martin": "San Martin",
    "escuelas": "Escuelas",
}

MAPEO_DIAS = {
    "lunes": 1,
    "martes": 2,
    "miercoles": 3,
    "jueves": 4,
    "viernes": 5,
    "sabado": 6,
    "domingo": 7,
}


def normalizar_texto(texto):
    """Normaliza un string quitando acentos, convirtiendo a minusculas y eliminando espacios extra.

    Args:
        texto: String a normalizar.

    Returns:
        str: Texto normalizado en minusculas, sin acentos ni espacios extra.
            Retorna string vacio si el input es None o no es string.
    """
    if not texto or not isinstance(texto, str):
        return ""
    texto = texto.strip().lower()
    texto = unicodedata.normalize('NFKD', texto)
    texto = ''.join(char for char in texto if not unicodedata.combining(char))
    texto = re.sub(r'\s+', ' ', texto)
    return texto


def mapear_columnas(filaHeaders):
    """Mapea las columnas del Excel a campos semanticos usando deteccion fuzzy.

    Recorre cada celda del header, la normaliza y busca coincidencias con
    las keywords definidas en PATRONES_COLUMNAS.

    Args:
        filaHeaders: Lista de valores de la fila de headers del Excel.

    Returns:
        dict: Diccionario con el mapeo de campo a indice de columna.
            Ejemplo: {"codigo": 0, "materia": 1, "dia": 4, ...}
            Solo incluye los campos que fueron detectados.
    """
    mapeo = {}
    for indiceCelda, valorCelda in enumerate(filaHeaders):
        textoNormalizado = normalizar_texto(str(valorCelda) if valorCelda else "")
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


def encontrar_fila_headers(hoja):
    """Encuentra la fila de headers en la hoja de Excel.

    Escanea las primeras 20 filas buscando la que contenga al menos 4
    coincidencias con las keywords de columnas.

    Args:
        hoja: Objeto worksheet de openpyxl.

    Returns:
        tuple: (numeroFila, mapeoColumnas) donde numeroFila es el indice
            de la fila de headers (1-based) y mapeoColumnas es el dict
            retornado por mapear_columnas(). Retorna (None, None) si no
            se encuentra una fila valida.
    """
    maximoFilas = hoja.max_row or 20
    for numeroFila in range(1, min(21, maximoFilas + 1)):
        filaValores = [celda.value for celda in hoja[numeroFila]]
        mapeo = mapear_columnas(filaValores)
        if len(mapeo) >= 4:
            return numeroFila, mapeo
    return None, None


def parsear_horario(textoHorario):
    """Parsea un string de horario en formato flexible a horas normalizadas.

    Soporta formatos como:
        - "14 a 18" -> ("14:00", "18:00")
        - "15:00 A 17:00" -> ("15:00", "17:00")
        - "09:00 a 13:00" -> ("09:00", "13:00")

    Args:
        textoHorario: String con el rango horario a parsear.

    Returns:
        tuple: (horaInicio, horaFin) en formato "HH:MM".
            Retorna (None, None) si no se puede parsear.
    """
    if not textoHorario or not isinstance(textoHorario, str):
        return None, None

    patron = r'(\d{1,2})(?::(\d{2}))?\s*[aA]\s*(\d{1,2})(?::(\d{2}))?'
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


def parsear_dia(textoDia):
    """Convierte el nombre de un dia a su numero correspondiente.

    Args:
        textoDia: Nombre del dia en espanol (case-insensitive).

    Returns:
        int: Numero del dia (1=Lunes, 2=Martes, ..., 7=Domingo).
            Retorna None si no se reconoce el dia.
    """
    if not textoDia or not isinstance(textoDia, str):
        return None
    diaNormalizado = normalizar_texto(textoDia)
    return MAPEO_DIAS.get(diaNormalizado)


def normalizar_locacion(textoLugar):
    """Normaliza el nombre de una locacion usando aliases conocidos.

    Args:
        textoLugar: Nombre de la locacion tal como aparece en el Excel.

    Returns:
        str: Nombre normalizado de la locacion. Si no hay coincidencia
            con los aliases, retorna el texto en title case.
    """
    if not textoLugar or not isinstance(textoLugar, str):
        return None
    lugarNormalizado = normalizar_texto(textoLugar)
    for alias, nombreReal in ALIASES_LOCACION.items():
        if alias in lugarNormalizado:
            return nombreReal
    return textoLugar.strip().title()


def normalizar_valor_celda(valor):
    """Normaliza un valor de celda a string, convirtiendo floats enteros a int.

    Args:
        valor: Valor de la celda del Excel.

    Returns:
        str: Valor como string normalizado. Si es un float con parte decimal
            cero (ej: 7.0), se convierte a int primero para evitar "7.0".
            Retorna None si el valor es None o vacío.
    """
    if valor is None:
        return None
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    resultado = str(valor).strip()
    return resultado if resultado else None


def detectar_virtual(textoLugar, textoAula, nombreMateria):
    """Detecta si una materia es virtual basandose en sus campos.

    Args:
        textoLugar: Valor de la columna lugar/modalidad.
        textoAula: Valor de la columna aula.
        nombreMateria: Nombre de la materia.

    Returns:
        bool: True si alguno de los campos contiene "virtual"
            (case-insensitive), False en caso contrario.
    """
    campos = [textoLugar, textoAula, nombreMateria]
    for campo in campos:
        if campo and isinstance(campo, str):
            if "virtual" in normalizar_texto(campo):
                return True
    return False


def extraer_metadata(hoja):
    """Extrae metadata del encabezado del Excel (carrera y periodo).

    Busca en las primeras filas:
        - Row 2: Nombre de la carrera
        - Row 4: Cuatrimestre y ano del periodo

    Args:
        hoja: Objeto worksheet de openpyxl.

    Returns:
        dict: Diccionario con keys "carrera" (str) y "periodo" (dict con
            "nombre", "anio", "cuatrimestre"). Los valores pueden ser None
            si no se encuentran.
    """
    metadata = {"carrera": None, "periodo": None}
    maximoFilas = hoja.max_row or 0

    if maximoFilas >= 2:
        valorCarrera = hoja.cell(row=2, column=1).value
        if valorCarrera and isinstance(valorCarrera, str):
            metadata["carrera"] = valorCarrera.strip()

    if maximoFilas >= 4:
        valorPeriodo = hoja.cell(row=4, column=1).value
        if valorPeriodo and isinstance(valorPeriodo, str):
            textoPeriodo = valorPeriodo.strip()

            patronAnio = r'(\d{4})'
            coincidenciaAnio = re.search(patronAnio, textoPeriodo)
            anio = int(coincidenciaAnio.group(1)) if coincidenciaAnio else None

            cuatrimestre = None
            textoNorm = normalizar_texto(textoPeriodo)
            coincidenciaCuatri = re.search(r'(\d)\s*(?:°|er|do|ro)?\s*cuatri', textoNorm)
            if coincidenciaCuatri:
                cuatrimestre = int(coincidenciaCuatri.group(1))

            if anio and cuatrimestre:
                nombrePeriodo = f"{cuatrimestre}° cuatrimestre {anio}"
                metadata["periodo"] = {
                    "nombre": nombrePeriodo,
                    "anio": anio,
                    "cuatrimestre": cuatrimestre,
                }

    return metadata


def extraer_anio_plan(valorCelda):
    """Extrae el ano del plan de estudios de una celda.

    Busca patrones como "1° ANO", "2 ANO", "3er ANO", etc.

    Args:
        valorCelda: Valor de la celda a analizar.

    Returns:
        int: Numero de ano (1, 2, 3, etc.) o None si no se detecta.
    """
    if not valorCelda or not isinstance(valorCelda, str):
        return None
    textoNormalizado = normalizar_texto(valorCelda)
    patron = r'(\d+)\s*(?:°|er|do|ro)?\s*(?:ano|año)'
    coincidencia = re.search(patron, textoNormalizado)
    if coincidencia:
        return int(coincidencia.group(1))
    return None


def parsear_excel(rutaArchivo):
    """Parsea un archivo Excel de programacion academica.

    Funcion principal que orquesta el parseo completo del archivo:
    1. Abre el workbook con openpyxl
    2. Extrae metadata (carrera, periodo)
    3. Encuentra la fila de headers y mapea columnas
    4. Itera las filas de datos, agrupando por codigo de materia
    5. Para cada fila extrae: dia, horario, locacion, aula, docente, etc.
    6. Detecta materias virtuales
    7. Detecta el ano del plan cuando cambia la seccion

    Args:
        rutaArchivo: Ruta absoluta o relativa al archivo .xlsx.

    Returns:
        dict: Estructura con los datos parseados:
            {
                "carrera": str,
                "periodo": {"nombre": str, "anio": int, "cuatrimestre": int},
                "materias": [
                    {
                        "codigoSiu": str,
                        "nombre": str,
                        "regimen": str,
                        "anioPlan": int,
                        "comisiones": [
                            {
                                "tipo": str,
                                "dia": int,
                                "locacion": str,
                                "aula": str,
                                "horaInicio": str,
                                "horaFin": str,
                                "cupo": int,
                                "docente": str,
                                "auxiliar": str,
                                "promociona": str,
                                "esVirtual": bool,
                            }
                        ]
                    }
                ]
            }

    Raises:
        ValueError: Si no se puede encontrar la fila de headers en el Excel.
    """
    workbook = load_workbook(rutaArchivo, data_only=True)
    hoja = workbook.active

    metadata = extraer_metadata(hoja)

    numeroFilaHeaders, mapeoColumnas = encontrar_fila_headers(hoja)
    if not numeroFilaHeaders or not mapeoColumnas:
        raise ValueError("No se pudo encontrar la fila de headers en el Excel.")

    materias = {}
    codigoActual = None
    nombreActual = None
    regimenActual = None
    anioPlanActual = None

    maximoFilas = hoja.max_row or 0
    for numeroFila in range(numeroFilaHeaders + 1, maximoFilas + 1):
        filaValores = [celda.value for celda in hoja[numeroFila]]

        anioPlanDetectado = None
        for valorCelda in filaValores:
            anioDetectado = extraer_anio_plan(valorCelda)
            if anioDetectado:
                anioPlanDetectado = anioDetectado
                break
        if anioPlanDetectado:
            anioPlanActual = anioPlanDetectado
            continue

        valoresRelevantes = [v for v in filaValores if v is not None]
        if len(valoresRelevantes) < 2:
            continue

        filaEsHeader = False
        for valorCelda in filaValores:
            if valorCelda and isinstance(valorCelda, str):
                textoNormalizado = normalizar_texto(valorCelda)
                if "codigo" in textoNormalizado and "materia" in textoNormalizado:
                    filaEsHeader = True
                    break
                if "asignatura" in textoNormalizado and "dia" in textoNormalizado:
                    filaEsHeader = True
                    break
        if filaEsHeader:
            continue

        def obtener_valor(campo):
            indice = mapeoColumnas.get(campo)
            if indice is not None and indice < len(filaValores):
                return filaValores[indice]
            return None

        codigoFila = obtener_valor("codigo")
        if codigoFila and isinstance(codigoFila, str) and codigoFila.strip():
            codigoActual = codigoFila.strip()
            nombreActual = obtener_valor("materia")
            if nombreActual and isinstance(nombreActual, str):
                nombreActual = nombreActual.strip()
            regimenValor = obtener_valor("regimen")
            if regimenValor and isinstance(regimenValor, str):
                regimenNormalizado = normalizar_texto(regimenValor)
                if "anual" in regimenNormalizado:
                    regimenActual = "anual"
                else:
                    regimenActual = "cuatrimestral"
            else:
                regimenActual = "cuatrimestral"

        if not codigoActual:
            continue

        diaValor = obtener_valor("dia")
        diaNumero = parsear_dia(diaValor) if diaValor else None
        if not diaNumero:
            continue

        horarioValor = obtener_valor("horario")
        horaInicio, horaFin = parsear_horario(horarioValor) if horarioValor else (None, None)
        if not horaInicio or not horaFin:
            continue

        lugarValor = obtener_valor("lugar")
        locacion = normalizar_locacion(lugarValor) if lugarValor else None

        aulaValor = obtener_valor("aula")
        aulaNombre = normalizar_valor_celda(aulaValor)

        esVirtual = detectar_virtual(lugarValor, aulaValor, nombreActual)

        comisionValor = obtener_valor("comision")
        tipoComision = normalizar_valor_celda(comisionValor)

        cupoValor = obtener_valor("cupo")
        cupoNumero = int(cupoValor) if cupoValor and isinstance(cupoValor, (int, float)) else None

        docenteValor = obtener_valor("docente")
        docente = str(docenteValor).strip() if docenteValor else None

        auxiliarValor = obtener_valor("auxiliar")
        auxiliar = str(auxiliarValor).strip() if auxiliarValor else None

        promocionaValor = obtener_valor("promociona")
        promociona = str(promocionaValor).strip() if promocionaValor else None

        comision = {
            "tipo": tipoComision,
            "dia": diaNumero,
            "locacion": locacion,
            "aula": aulaNombre,
            "horaInicio": horaInicio,
            "horaFin": horaFin,
            "cupo": cupoNumero,
            "docente": docente,
            "auxiliar": auxiliar,
            "promociona": promociona,
            "esVirtual": esVirtual,
        }

        if codigoActual not in materias:
            materias[codigoActual] = {
                "codigoSiu": codigoActual,
                "nombre": nombreActual,
                "regimen": regimenActual,
                "anioPlan": anioPlanActual,
                "comisiones": [],
            }

        materias[codigoActual]["comisiones"].append(comision)

    workbook.close()

    resultado = {
        "carrera": metadata["carrera"],
        "periodo": metadata["periodo"],
        "materias": list(materias.values()),
    }

    return resultado
