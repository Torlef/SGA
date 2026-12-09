"""Generador de reportes Excel para el sistema de gestion aulica.

Este modulo genera archivos Excel con reportes de asignaciones
organizadas por periodo y locacion, con una hoja por cada combinacion.
"""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy.orm import selectinload

from models.database import (
    DIAS_SEMANA,
    Asignacion,
    Aula,
    Locacion,
    Materia,
    Periodo,
    Reporte,
    db,
)

HEADERS_REPORTE: list[str] = [
    "Codigo",
    "Materia",
    "TEOR/PRACT - COMISION",
    "Dia",
    "Horario",
    "Aula",
    "Locacion",
    "Docente",
    "Auxiliar",
    "Cupo",
    "Modalidad",
    "Link",
    "Promociona",
]

COLOR_HEADER = PatternFill(
    start_color="8B1A1A",
    end_color="8B1A1A",
    fill_type="solid",
)
TAMANO_FUENTE_ENCABEZADO = 10
ANCHO_MAXIMO_COLUMNA = 40
ESPACIO_EXTRA_COLUMNA = 2
LONGITUD_MAXIMA_HOJA = 31
FILA_INICIAL_DATOS = 2
FUENTE_HEADER = Font(
    color="FFFFFF",
    bold=True,
    size=TAMANO_FUENTE_ENCABEZADO,
)
FUENTE_VIRTUAL = Font(color="1565C0", italic=True)


def _obtener_asignaciones(
    idPeriodo: int,
    idLocacion: int,
) -> list[Asignacion]:
    """Obtiene las asignaciones de un periodo y locacion ordenadas.

    Args:
        idPeriodo: ID del periodo academico.
        idLocacion: ID de la locacion.

    Returns:
        list: Asignaciones encontradas.
    """
    return (
        Asignacion.query.options(
            selectinload(Asignacion.aula).selectinload(Aula.locacion)
        )
        .join(Aula)
        .filter(
            Aula.id_locacion == idLocacion,
            Asignacion.idPeriodo == idPeriodo,
            Asignacion.virtualizada.is_(False),
            db.or_(
                Asignacion.modalidad.is_(None),
                Asignacion.modalidad == "presencial",
            ),
        )
        .order_by(Asignacion.dia_semana, Asignacion.hora_inicio)
        .all()
    )


def _obtener_virtuales(
    idPeriodo: int,
    idLocacion: int | None = None,
) -> list[Asignacion]:
    """Obtiene las asignaciones virtuales o hibridas del periodo.

    Args:
        idPeriodo: ID del periodo academico.
        idLocacion: Si se indica, limita las virtualizadas con aula a esa
            locacion. Las virtuales sin aula se incluyen siempre.

    Returns:
        list: Asignaciones virtualizadas, sin aula o en aula virtual.
    """
    consulta = (
        Asignacion.query.options(
            selectinload(Asignacion.aula).selectinload(Aula.locacion)
        )
        .outerjoin(Aula)
        .filter(
            Asignacion.idPeriodo == idPeriodo,
            db.or_(
                Asignacion.virtualizada.is_(True),
                Asignacion.id_aula.is_(None),
                Asignacion.modalidad.in_(["virtual", "hibrida"]),
            ),
        )
    )
    if idLocacion is not None:
        consulta = consulta.filter(
            db.or_(
                Asignacion.id_aula.is_(None),
                Aula.id_locacion == idLocacion,
            )
        )
    return consulta.order_by(
        Asignacion.dia_semana,
        Asignacion.hora_inicio,
    ).all()


def _nombre_hoja(periodo: Periodo, locacion: Locacion) -> str:
    """Genera el nombre de hoja a partir del periodo y la locacion.

    Args:
        periodo: Instancia de Periodo.
        locacion: Instancia de Locacion.

    Returns:
        str: Nombre de hoja sin truncar.
    """
    cuatriTexto = "1er" if periodo.cuatrimestre == 1 else "2do"
    return f"{cuatriTexto} cuatri {periodo.anio} {locacion.nombre}"


def _escribir_encabezados(hoja: Worksheet) -> None:
    """Escribe la fila de encabezados con el formato del reporte.

    Args:
        hoja: Hoja de openpyxl donde escribir.
    """
    for indiceColumna, header in enumerate(HEADERS_REPORTE, 1):
        celda = hoja.cell(row=1, column=indiceColumna, value=header)
        celda.fill = COLOR_HEADER
        celda.font = FUENTE_HEADER
        celda.alignment = Alignment(horizontal="center")


def _cargar_materias(
    asignaciones: list[Asignacion],
) -> dict[int, Materia]:
    """Carga en memoria las materias referenciadas por las asignaciones.

    Args:
        asignaciones: Asignaciones a reportar.

    Returns:
        dict: Materias indexadas por ID.
    """
    idsMaterias = {
        asignacion.idMateria
        for asignacion in asignaciones
        if asignacion.idMateria
    }
    if not idsMaterias:
        return {}
    return {
        materia.idMateria: materia
        for materia in Materia.query.filter(
            Materia.idMateria.in_(idsMaterias)
        ).all()
    }


def _modalidad_texto(asignacion: Asignacion) -> str:
    """Determina la modalidad visible de una asignacion.

    Args:
        asignacion: Asignacion a evaluar.

    Returns:
        str: ``"virtual"``, ``"hibrida"`` o ``"presencial"``.
    """
    if asignacion.modalidad in ("virtual", "hibrida"):
        return asignacion.modalidad
    if asignacion.virtualizada:
        return "virtual"
    return "presencial"


def _nombre_modalidad(modalidad: str) -> str:
    """Traduce la modalidad interna a su etiqueta del reporte.

    Args:
        modalidad: Modalidad interna de la asignacion.

    Returns:
        str: Etiqueta visible con mayuscula inicial.
    """
    return {
        "hibrida": "Híbrida",
        "virtual": "Virtual",
    }.get(modalidad, "Presencial")


def _aula_y_locacion(asignacion: Asignacion) -> tuple[str, str]:
    """Obtiene los nombres de aula y locacion de una asignacion.

    Args:
        asignacion: Asignacion a evaluar.

    Returns:
        tuple: Nombre del aula y nombre de la locacion.
    """
    aula = asignacion.aula
    if not aula:
        return "Sin aula", ""
    locacionNombre = aula.locacion.nombre if aula.locacion else ""
    return aula.nombre, locacionNombre


def _nombre_materia(
    asignacion: Asignacion,
    materias: dict[int, Materia],
) -> str:
    """Obtiene el nombre de materia o el codigo como respaldo.

    Args:
        asignacion: Asignacion a evaluar.
        materias: Materias indexadas por ID.

    Returns:
        str: Nombre de la materia o codigo si no esta registrada.
    """
    materia = materias.get(asignacion.idMateria)
    if materia:
        return materia.nombre
    return asignacion.materia_codigo or ""


def _valores_fila(
    asignacion: Asignacion,
    materias: dict[int, Materia],
    modalidad: str,
) -> list[object]:
    """Arma la lista de valores de una fila del reporte.

    Args:
        asignacion: Asignacion a volcar.
        materias: Materias indexadas por ID.
        modalidad: Modalidad visible de la asignacion.

    Returns:
        list: Valores ordenados segun ``HEADERS_REPORTE``.
    """
    aulaNombre, locacionNombre = _aula_y_locacion(asignacion)
    materiaNombre = _nombre_materia(asignacion, materias)
    return [
        asignacion.materia_codigo or "",
        materiaNombre,
        asignacion.tipoComision or "",
        DIAS_SEMANA.get(asignacion.dia_semana, ""),
        f"{asignacion.hora_inicio} - {asignacion.hora_fin}",
        aulaNombre,
        locacionNombre,
        asignacion.docente_responsable or "",
        asignacion.auxiliar or "",
        asignacion.cupo or asignacion.cantidad_asistentes,
        _nombre_modalidad(modalidad),
        asignacion.linkVirtual or "",
        asignacion.promociona or "",
    ]


def _escribir_filas(
    hoja: Worksheet,
    asignaciones: list[Asignacion],
    materias: dict[int, Materia],
) -> int:
    """Escribe las filas de datos de una hoja.

    Args:
        hoja: Hoja de openpyxl donde escribir.
        asignaciones: Asignaciones a volcar.
        materias: Materias indexadas por ID.

    Returns:
        int: Cantidad de filas de datos escritas.
    """
    numeroFila = FILA_INICIAL_DATOS
    for asignacion in asignaciones:
        modalidad = _modalidad_texto(asignacion)
        valoresFila = _valores_fila(asignacion, materias, modalidad)
        for indiceColumna, valor in enumerate(valoresFila, 1):
            celda = hoja.cell(
                row=numeroFila,
                column=indiceColumna,
                value=valor,
            )
            if asignacion.virtualizada or modalidad in ("virtual", "hibrida"):
                celda.font = FUENTE_VIRTUAL
        numeroFila += 1
    return numeroFila - FILA_INICIAL_DATOS


def _ajustar_anchos(hoja: Worksheet) -> None:
    """Ajusta el ancho de cada columna al contenido.

    Args:
        hoja: Hoja de openpyxl a ajustar.
    """
    for columna in hoja.columns:
        longitudMaxima = max(
            (len(str(celda.value)) for celda in columna if celda.value),
            default=0,
        )
        ancho = min(
            longitudMaxima + ESPACIO_EXTRA_COLUMNA,
            ANCHO_MAXIMO_COLUMNA,
        )
        hoja.column_dimensions[columna[0].column_letter].width = ancho


def _escribir_hoja(
    hoja: Worksheet,
    asignaciones: list[Asignacion],
) -> int:
    """Escribe encabezados y filas de asignaciones en una hoja Excel.

    Args:
        hoja: Hoja de openpyxl donde escribir.
        asignaciones: Lista de asignaciones a volcar.

    Returns:
        int: Cantidad de filas de datos escritas.
    """
    _escribir_encabezados(hoja)
    materias = _cargar_materias(asignaciones)
    totalFilas = _escribir_filas(hoja, asignaciones, materias)
    _ajustar_anchos(hoja)
    return totalFilas


def generar_reporte_excel(
    idPeriodo: int,
    idLocacion: int,
    directorioBase: str,
) -> dict[str, Any] | None:
    """Genera un reporte Excel para un periodo y locacion especificos.

    Args:
        idPeriodo: ID del periodo a reportar.
        idLocacion: ID de la locacion a reportar.
        directorioBase: Ruta del directorio donde guardar el archivo.

    Returns:
        dict: Informacion del reporte generado con las claves
            ``rutaArchivo``, ``nombreHoja`` y ``totalFilas``. Retorna
            ``None`` si no hay datos para reportar.
    """
    periodo = db.session.get(Periodo, idPeriodo)
    locacion = db.session.get(Locacion, idLocacion)

    if not periodo or not locacion:
        return None

    asignaciones = _obtener_asignaciones(idPeriodo, idLocacion)
    virtuales = _obtener_virtuales(idPeriodo, idLocacion)
    if not asignaciones and not virtuales:
        return None

    workbook = Workbook()
    primeraHoja = True
    nombreHoja = _nombre_hoja(periodo, locacion)
    totalFilas = 0

    if asignaciones:
        hoja = workbook.active
        primeraHoja = False
        hoja.title = nombreHoja[:LONGITUD_MAXIMA_HOJA]
        totalFilas += _escribir_hoja(hoja, asignaciones)

    if virtuales:
        if primeraHoja:
            hojaVirtual = workbook.active
        else:
            hojaVirtual = workbook.create_sheet()
        primeraHoja = False
        hojaVirtual.title = "Virtuales"
        totalFilas += _escribir_hoja(hojaVirtual, virtuales)
        if not asignaciones:
            nombreHoja = "Virtuales"

    directorioReportes = os.path.join(directorioBase, "reportes")
    os.makedirs(directorioReportes, exist_ok=True)

    nombreArchivo = (
        f"reporte_{periodo.anio}_{periodo.cuatrimestre}_{locacion.nombre}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    )
    rutaArchivo = os.path.join(directorioReportes, nombreArchivo)
    workbook.save(rutaArchivo)

    reporte = Reporte(
        idPeriodo=idPeriodo,
        idLocacion=idLocacion,
        nombreHoja=nombreHoja,
        rutaArchivo=rutaArchivo,
    )
    db.session.add(reporte)
    db.session.commit()

    return {
        "rutaArchivo": rutaArchivo,
        "nombreHoja": nombreHoja,
        "totalFilas": totalFilas,
    }


def _hoja_nueva(workbook: Workbook, primeraHoja: bool) -> Worksheet:
    """Obtiene la hoja activa o crea una nueva.

    Args:
        workbook: Libro de openpyxl.
        primeraHoja: Indica si aun no se creo ninguna hoja.

    Returns:
        Worksheet: Hoja lista para escribir.
    """
    if primeraHoja:
        return workbook.active
    return workbook.create_sheet()


def _guardar_workbook(
    workbook: Workbook,
    directorioBase: str,
    nombreArchivo: str,
) -> str:
    """Guarda el libro y retorna la ruta del archivo generado.

    Args:
        workbook: Libro de openpyxl a guardar.
        directorioBase: Ruta base donde crear el subdirectorio reportes.
        nombreArchivo: Nombre del archivo a guardar.

    Returns:
        str: Ruta completa del archivo guardado.
    """
    directorioReportes = os.path.join(directorioBase, "reportes")
    os.makedirs(directorioReportes, exist_ok=True)
    rutaArchivo = os.path.join(directorioReportes, nombreArchivo)
    workbook.save(rutaArchivo)
    return rutaArchivo


def _crear_reporte_virtual(
    idPeriodo: int,
    idsLocaciones: list[int],
    reportesCreados: list[Reporte],
) -> None:
    """Agrega un reporte asociado a la hoja de virtuales si falta.

    Args:
        idPeriodo: ID del periodo reportado.
        idsLocaciones: Locaciones solicitadas.
        reportesCreados: Reportes ya agregados a la sesion.
    """
    if reportesCreados:
        return
    for idLocacion in idsLocaciones:
        locacion = db.session.get(Locacion, idLocacion)
        if not locacion:
            continue
        reporte = Reporte(
            idPeriodo=idPeriodo,
            idLocacion=idLocacion,
            nombreHoja="Virtuales",
            rutaArchivo="",
        )
        reportesCreados.append(reporte)
        db.session.add(reporte)
        break


def generar_reporte_completo(
    idPeriodo: int,
    idsLocaciones: list[int],
    directorioBase: str,
) -> dict[str, Any] | None:
    """Genera un reporte Excel con multiples hojas (una por locacion).

    Args:
        idPeriodo: ID del periodo a reportar.
        idsLocaciones: Lista de IDs de locaciones a incluir.
        directorioBase: Ruta del directorio donde guardar el archivo.

    Returns:
        dict: Informacion del reporte generado con las claves
            ``rutaArchivo``, ``hojas`` y ``totalFilas``. Retorna ``None``
            si no hay datos para ninguna locacion.
    """
    periodo = db.session.get(Periodo, idPeriodo)
    if not periodo:
        return None

    workbook = Workbook()
    primeraHoja = True
    hojasCreadas = []
    reportesCreados = []
    totalFilas = 0

    for idLocacion in idsLocaciones:
        locacion = db.session.get(Locacion, idLocacion)
        if not locacion:
            continue

        asignaciones = _obtener_asignaciones(idPeriodo, idLocacion)
        if not asignaciones:
            continue

        hoja = _hoja_nueva(workbook, primeraHoja)
        primeraHoja = False
        nombreHoja = _nombre_hoja(periodo, locacion)
        hoja.title = nombreHoja[:LONGITUD_MAXIMA_HOJA]
        hojasCreadas.append(nombreHoja)

        totalFilas += _escribir_hoja(hoja, asignaciones)

        reporte = Reporte(
            idPeriodo=idPeriodo,
            idLocacion=idLocacion,
            nombreHoja=nombreHoja,
            rutaArchivo="",
        )
        db.session.add(reporte)
        reportesCreados.append(reporte)

    virtuales = _obtener_virtuales(idPeriodo)
    if virtuales:
        hoja = _hoja_nueva(workbook, primeraHoja)
        primeraHoja = False
        hoja.title = "Virtuales"
        hojasCreadas.append("Virtuales")
        totalFilas += _escribir_hoja(hoja, virtuales)
        _crear_reporte_virtual(idPeriodo, idsLocaciones, reportesCreados)

    if not hojasCreadas:
        return None

    nombreArchivo = (
        f"reporte_completo_{periodo.anio}_{periodo.cuatrimestre}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    )
    rutaArchivo = _guardar_workbook(workbook, directorioBase, nombreArchivo)

    for reporte in reportesCreados:
        reporte.rutaArchivo = rutaArchivo
    db.session.commit()

    return {
        "rutaArchivo": rutaArchivo,
        "hojas": hojasCreadas,
        "totalFilas": totalFilas,
    }
