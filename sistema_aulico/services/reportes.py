"""Generador de reportes Excel para el sistema de gestion aulica.

Este modulo genera archivos Excel con reportes de asignaciones
organizadas por periodo y locacion, con una hoja por cada combinacion.
"""

import os
from datetime import datetime
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from models.database import Asignacion, Aula, Locacion, Periodo, Reporte, Materia, db


DIAS_SEMANA = {
    1: "Lunes", 2: "Martes", 3: "Miercoles",
    4: "Jueves", 5: "Viernes", 6: "Sabado", 7: "Domingo"
}

HEADERS_REPORTE = [
    "Codigo", "Materia", "TEOR/PRACT - COMISION", "Dia", "Horario",
    "Aula", "Locacion", "Docente", "Auxiliar", "Cupo",
    "Modalidad", "Link", "Promociona"
]

COLOR_HEADER = PatternFill(start_color="8B1A1A", end_color="8B1A1A", fill_type="solid")
FUENTE_HEADER = Font(color="FFFFFF", bold=True, size=10)
FUENTE_VIRTUAL = Font(color="1565C0", italic=True)


def generar_reporte_excel(idPeriodo, idLocacion, directorioBase):
    """Genera un reporte Excel para un periodo y locacion especificos.

    Args:
        idPeriodo: ID del periodo a reportar.
        idLocacion: ID de la locacion a reportar.
        directorioBase: Ruta del directorio donde guardar el archivo.

    Returns:
        dict: Informacion del reporte generado con keys:
            - "rutaArchivo": ruta absoluta al archivo generado
            - "nombreHoja": nombre de la hoja en el Excel
            - "totalFilas": cantidad de filas de datos escritas
            Retorna None si no hay datos para reportar.
    """
    periodo = Periodo.query.get(idPeriodo)
    locacion = Locacion.query.get(idLocacion)

    if not periodo or not locacion:
        return None

    asignaciones = Asignacion.query.join(Aula).filter(
        Aula.id_locacion == idLocacion,
        Asignacion.idPeriodo == idPeriodo
    ).order_by(Asignacion.dia_semana, Asignacion.hora_inicio).all()

    if not asignaciones:
        return None

    workbook = Workbook()
    hoja = workbook.active

    cuatriTexto = "1er" if periodo.cuatrimestre == 1 else "2do"
    nombreHoja = f"{cuatriTexto} cuatri {periodo.anio} {locacion.nombre}"
    hoja.title = nombreHoja[:31]

    for indiceColumna, header in enumerate(HEADERS_REPORTE, 1):
        celda = hoja.cell(row=1, column=indiceColumna, value=header)
        celda.fill = COLOR_HEADER
        celda.font = FUENTE_HEADER
        celda.alignment = Alignment(horizontal="center")

    numeroFila = 2
    for asignacion in asignaciones:
        modalidad = "Virtual" if asignacion.virtualizada else "Presencial"
        aulaNombre = asignacion.aula.nombre if asignacion.aula else "Sin aula"
        locacionNombre = asignacion.aula.locacion.nombre if asignacion.aula and asignacion.aula.locacion else ""
        
        materia = Materia.query.get(asignacion.idMateria) if asignacion.idMateria else None
        materiaNombre = materia.nombre if materia else (asignacion.materia_codigo or "")

        valoresFila = [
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
            modalidad,
            asignacion.linkVirtual or "",
            asignacion.promociona or "",
        ]

        for indiceColumna, valor in enumerate(valoresFila, 1):
            celda = hoja.cell(row=numeroFila, column=indiceColumna, value=valor)
            if asignacion.virtualizada:
                celda.font = FUENTE_VIRTUAL

        numeroFila += 1

    for columna in hoja.columns:
        longitudMaxima = 0
        for celda in columna:
            if celda.value:
                longitudMaxima = max(longitudMaxima, len(str(celda.value)))
        hoja.column_dimensions[columna[0].column_letter].width = min(longitudMaxima + 2, 40)

    directorioReportes = os.path.join(directorioBase, "reportes")
    os.makedirs(directorioReportes, exist_ok=True)

    nombreArchivo = f"reporte_{periodo.anio}_{periodo.cuatrimestre}_{locacion.nombre}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    rutaArchivo = os.path.join(directorioReportes, nombreArchivo)
    workbook.save(rutaArchivo)

    reporte = Reporte(
        idPeriodo=idPeriodo,
        idLocacion=idLocacion,
        nombreHoja=nombreHoja,
        rutaArchivo=rutaArchivo
    )
    db.session.add(reporte)
    db.session.commit()

    return {
        "rutaArchivo": rutaArchivo,
        "nombreHoja": nombreHoja,
        "totalFilas": numeroFila - 2,
    }


def generar_reporte_completo(idPeriodo, idsLocaciones, directorioBase):
    """Genera un reporte Excel con multiples hojas (una por locacion).

    Args:
        idPeriodo: ID del periodo a reportar.
        idsLocaciones: Lista de IDs de locaciones a incluir.
        directorioBase: Ruta del directorio donde guardar el archivo.

    Returns:
        dict: Informacion del reporte generado con keys:
            - "rutaArchivo": ruta absoluta al archivo generado
            - "hojas": lista de nombres de hojas creadas
            - "totalFilas": total de filas de datos en todas las hojas
            Retorna None si no hay datos para ninguna locacion.
    """
    periodo = Periodo.query.get(idPeriodo)
    if not periodo:
        return None

    workbook = Workbook()
    primeraHoja = True
    hojasCreadas = []
    totalFilas = 0

    for idLocacion in idsLocaciones:
        locacion = Locacion.query.get(idLocacion)
        if not locacion:
            continue

        asignaciones = Asignacion.query.join(Aula).filter(
            Aula.id_locacion == idLocacion,
            Asignacion.idPeriodo == idPeriodo
        ).order_by(Asignacion.dia_semana, Asignacion.hora_inicio).all()

        if not asignaciones:
            continue

        if primeraHoja:
            hoja = workbook.active
            primeraHoja = False
        else:
            hoja = workbook.create_sheet()

        cuatriTexto = "1er" if periodo.cuatrimestre == 1 else "2do"
        nombreHoja = f"{cuatriTexto} cuatri {periodo.anio} {locacion.nombre}"
        hoja.title = nombreHoja[:31]
        hojasCreadas.append(nombreHoja)

        for indiceColumna, header in enumerate(HEADERS_REPORTE, 1):
            celda = hoja.cell(row=1, column=indiceColumna, value=header)
            celda.fill = COLOR_HEADER
            celda.font = FUENTE_HEADER
            celda.alignment = Alignment(horizontal="center")

        numeroFila = 2
        for asignacion in asignaciones:
            modalidad = "Virtual" if asignacion.virtualizada else "Presencial"
            aulaNombre = asignacion.aula.nombre if asignacion.aula else "Sin aula"
            locacionNombre = asignacion.aula.locacion.nombre if asignacion.aula and asignacion.aula.locacion else ""
            
            materia = Materia.query.get(asignacion.idMateria) if asignacion.idMateria else None
            materiaNombre = materia.nombre if materia else (asignacion.materia_codigo or "")

            valoresFila = [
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
                modalidad,
                asignacion.linkVirtual or "",
                asignacion.promociona or "",
            ]

            for indiceColumna, valor in enumerate(valoresFila, 1):
                celda = hoja.cell(row=numeroFila, column=indiceColumna, value=valor)
                if asignacion.virtualizada:
                    celda.font = FUENTE_VIRTUAL

            numeroFila += 1

        totalFilas += numeroFila - 2

        for columna in hoja.columns:
            longitudMaxima = 0
            for celda in columna:
                if celda.value:
                    longitudMaxima = max(longitudMaxima, len(str(celda.value)))
            hoja.column_dimensions[columna[0].column_letter].width = min(longitudMaxima + 2, 40)

        reporte = Reporte(
            idPeriodo=idPeriodo,
            idLocacion=idLocacion,
            nombreHoja=nombreHoja,
            rutaArchivo=""
        )
        db.session.add(reporte)

    if not hojasCreadas:
        return None

    directorioReportes = os.path.join(directorioBase, "reportes")
    os.makedirs(directorioReportes, exist_ok=True)

    nombreArchivo = f"reporte_completo_{periodo.anio}_{periodo.cuatrimestre}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    rutaArchivo = os.path.join(directorioReportes, nombreArchivo)
    workbook.save(rutaArchivo)

    reportes = Reporte.query.filter_by(
        idPeriodo=idPeriodo,
        rutaArchivo=""
    ).all()
    for reporte in reportes:
        reporte.rutaArchivo = rutaArchivo
    db.session.commit()

    return {
        "rutaArchivo": rutaArchivo,
        "hojas": hojasCreadas,
        "totalFilas": totalFilas,
    }
