"""Reporte Excel de carga horaria por docente."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy.orm import selectinload

from data.modelos import (
    DIAS_SEMANA,
    Asignacion,
    Aula,
    Materia,
    Periodo,
    db,
)
from modulos.reportes.reportes import (
    COLOR_HEADER,
    FUENTE_HEADER,
    _ajustar_anchos,
    _cargar_materias,
    _nombre_modalidad,
)

HEADERS_DOCENTES: list[str] = [
    "Docente",
    "Legajo",
    "Carrera",
    "Materia",
    "Comisión",
    "Modalidad",
    "Día",
    "Horario",
    "Aula",
    "Locación",
    "Horas semanales",
]

CARACTERES_INVALIDOS_HOJA = set("[]:*?/\\")
LONGITUD_MAXIMA_HOJA = 31
FILA_INICIAL_DATOS = 2
MINUTOS_POR_HORA = 60.0
FUENTE_TOTAL = Font(bold=True)


def _horas_semanales(asignacion: Asignacion) -> float:
    """Calcula las horas semanales de una asignacion.

    Args:
        asignacion: Asignacion con hora de inicio y fin.

    Returns:
        float: Horas semanales, o ``0.0`` si el horario no es valido.
    """
    try:
        inicio = datetime.strptime(asignacion.hora_inicio, "%H:%M")
        fin = datetime.strptime(asignacion.hora_fin, "%H:%M")
    except (TypeError, ValueError):
        return 0.0
    minutos = (fin - inicio).total_seconds() / 60
    return round(max(minutos, 0) / MINUTOS_POR_HORA, 2)


def _nombre_hoja_docente(nombre: str, usados: set[str]) -> str:
    """Genera un nombre de hoja unico y valido para Excel.

    Args:
        nombre: Nombre del docente.
        usados: Nombres de hoja ya utilizados, en minusculas.

    Returns:
        str: Nombre de hoja de hasta 31 caracteres, sin repetir.
    """
    limpio = "".join(
        caracter
        for caracter in nombre
        if caracter not in CARACTERES_INVALIDOS_HOJA
    ).strip()
    base = (limpio or "Docente")[:LONGITUD_MAXIMA_HOJA]
    nombreHoja = base
    contador = 2
    while nombreHoja.lower() in usados:
        sufijo = f" ({contador})"
        nombreHoja = base[: LONGITUD_MAXIMA_HOJA - len(sufijo)] + sufijo
        contador += 1
    usados.add(nombreHoja.lower())
    return nombreHoja


def _clave_docente(asignacion: Asignacion) -> tuple[str, object] | None:
    """Agrupa una asignacion por docente registrado o por nombre.

    Args:
        asignacion: Asignacion a clasificar.

    Returns:
        tuple | None: Clave del grupo, o ``None`` si no tiene docente.
    """
    if asignacion.id_docente:
        return ("id", asignacion.id_docente)
    nombre = (asignacion.docente_responsable or "").strip()
    if nombre:
        return ("nombre", nombre.lower())
    return None


def _agrupar_por_docente(
    asignaciones: list[Asignacion],
) -> dict[tuple[str, object], dict[str, Any]]:
    """Agrupa las asignaciones por docente.

    Args:
        asignaciones: Asignaciones del periodo.

    Returns:
        dict: Grupos con nombre, legajo y lista de asignaciones.
    """
    grupos: dict[tuple[str, object], dict[str, Any]] = {}
    for asignacion in asignaciones:
        clave = _clave_docente(asignacion)
        if clave is None:
            continue
        grupo = grupos.setdefault(
            clave,
            {
                "nombre": "",
                "legajo": "",
                "asignaciones": [],
            },
        )
        if not grupo["asignaciones"]:
            grupo["nombre"] = (
                asignacion.docente.nombre
                if asignacion.docente
                else (asignacion.docente_responsable or "").strip()
            )
            grupo["legajo"] = (
                asignacion.docente.legajo or "" if asignacion.docente else ""
            )
        grupo["asignaciones"].append(asignacion)
    return grupos


def _materia_docente(
    asignacion: Asignacion,
    materias: dict[int, Materia],
) -> tuple[Materia | None, str, str]:
    """Obtiene materia, carrera y nombre visible de una asignacion.

    Args:
        asignacion: Asignacion consultada.
        materias: Materias indexadas por ID.

    Returns:
        tuple: Materia, nombre de carrera y nombre visible.
    """
    materia = materias.get(asignacion.idMateria)
    carrera = materia.carrera.nombre if materia and materia.carrera else ""
    nombre = materia.nombre if materia else (asignacion.materia_codigo or "")
    return materia, carrera, nombre


def _aula_locacion_docente(asignacion: Asignacion) -> tuple[str, str]:
    """Obtiene el aula y la locacion visibles de una asignacion.

    Args:
        asignacion: Asignacion consultada.

    Returns:
        tuple: Nombre del aula y nombre de la locacion.
    """
    if not asignacion.aula:
        return "Virtual", ""
    locacion = (
        asignacion.aula.locacion.nombre if asignacion.aula.locacion else ""
    )
    return asignacion.aula.nombre, locacion


def _modalidad_docente(
    asignacion: Asignacion,
    materia: Materia | None,
) -> str:
    """Obtiene la modalidad visible de una asignacion.

    Args:
        asignacion: Asignacion consultada.
        materia: Materia asociada, si existe.

    Returns:
        str: Modalidad en texto.
    """
    modalidad = asignacion.modalidad or (
        materia.modalidad if materia else "presencial"
    )
    return _nombre_modalidad(modalidad)


def _valores_fila_docente(
    asignacion: Asignacion,
    materias: dict[int, Materia],
) -> list[object]:
    """Arma los valores de una fila del reporte docente.

    Args:
        asignacion: Asignacion a volcar.
        materias: Materias indexadas por ID.

    Returns:
        list: Valores ordenados segun ``HEADERS_DOCENTES``.
    """
    materia, carrera, materiaNombre = _materia_docente(asignacion, materias)
    aulaNombre, locacionNombre = _aula_locacion_docente(asignacion)
    return [
        (
            asignacion.docente.nombre
            if asignacion.docente
            else (asignacion.docente_responsable or "")
        ),
        asignacion.docente.legajo if asignacion.docente else "",
        carrera,
        materiaNombre,
        asignacion.tipoComision or "",
        _modalidad_docente(asignacion, materia),
        DIAS_SEMANA.get(asignacion.dia_semana, ""),
        f"{asignacion.hora_inicio} - {asignacion.hora_fin}",
        aulaNombre,
        locacionNombre,
        _horas_semanales(asignacion),
    ]


def _escribir_hoja_docente(
    hoja: Worksheet,
    grupo: dict[str, Any],
    materias: dict[int, Materia],
) -> int:
    """Escribe la hoja de un docente y su total de horas.

    Args:
        hoja: Hoja de openpyxl.
        grupo: Grupo con nombre, legajo y asignaciones.
        materias: Materias indexadas por ID.

    Returns:
        int: Cantidad de filas de datos escritas.
    """
    for columna, header in enumerate(HEADERS_DOCENTES, 1):
        celda = hoja.cell(row=1, column=columna, value=header)
        celda.fill = COLOR_HEADER
        celda.font = FUENTE_HEADER
    numeroFila = FILA_INICIAL_DATOS
    totalHoras = 0.0
    for asignacion in grupo["asignaciones"]:
        valores = _valores_fila_docente(asignacion, materias)
        for columna, valor in enumerate(valores, 1):
            hoja.cell(row=numeroFila, column=columna, value=valor)
        totalHoras += valores[-1]
        numeroFila += 1
    hoja.cell(row=numeroFila, column=1, value="Total").font = FUENTE_TOTAL
    hoja.cell(
        row=numeroFila, column=len(HEADERS_DOCENTES), value=round(totalHoras, 2)
    ).font = FUENTE_TOTAL
    _ajustar_anchos(hoja)
    return numeroFila - FILA_INICIAL_DATOS


def generar_reporte_docentes(
    idPeriodo: int,
    directorioBase: str,
    carrera: int | None = None,
    anio_plan: int | None = None,
    tipo: str | None = None,
) -> dict[str, Any] | None:
    """Genera un Excel con una hoja por docente y su carga horaria.

    Args:
        idPeriodo: ID del periodo a reportar.
        directorioBase: Directorio donde guardar el archivo.
        carrera: Carrera opcional para acotar el reporte.
        anio_plan: Año de plan opcional.
        tipo: Tipo de uso opcional.

    Returns:
        dict | None: Ruta, hojas y totales, o ``None`` si no hay datos.
    """
    periodo = db.session.get(Periodo, idPeriodo)
    if not periodo:
        return None
    consulta = Asignacion.query.options(
        selectinload(Asignacion.aula).selectinload(Aula.locacion),
        selectinload(Asignacion.docente),
    ).filter(Asignacion.idPeriodo == idPeriodo)
    if carrera:
        consulta = consulta.filter(Asignacion.idCarrera == carrera)
    if anio_plan:
        consulta = consulta.filter(
            Asignacion.materia.has(Materia.anioPlan == anio_plan)
        )
    if tipo:
        consulta = consulta.filter(Asignacion.tipo_uso == tipo)
    asignaciones = consulta.order_by(
        Asignacion.dia_semana, Asignacion.hora_inicio
    ).all()
    grupos = _agrupar_por_docente(asignaciones)
    if not grupos:
        return None

    materias = _cargar_materias(asignaciones)
    workbook = Workbook()
    workbook.remove(workbook.active)
    usados: set[str] = set()
    hojas = []
    totalFilas = 0
    for clave in sorted(grupos, key=lambda item: grupos[item]["nombre"]):
        grupo = grupos[clave]
        hoja = workbook.create_sheet(
            _nombre_hoja_docente(grupo["nombre"], usados)
        )
        totalFilas += _escribir_hoja_docente(hoja, grupo, materias)
        hojas.append(hoja.title)

    directorioReportes = os.path.join(directorioBase, "reportes")
    os.makedirs(directorioReportes, exist_ok=True)
    nombreArchivo = (
        f"reporte_docentes_{periodo.anio}_{periodo.cuatrimestre}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    )
    rutaArchivo = os.path.join(directorioReportes, nombreArchivo)
    workbook.save(rutaArchivo)
    return {
        "rutaArchivo": rutaArchivo,
        "hojas": hojas,
        "totalFilas": totalFilas,
        "docentes": len(hojas),
    }
