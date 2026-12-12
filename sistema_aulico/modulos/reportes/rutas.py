"""Generacion y descarga de reportes Excel del SGA."""

from __future__ import annotations

import os

from flask import flash, redirect, render_template, request, send_file, url_for
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.paths import get_data_path
from data.modelos import (
    Carrera,
    Docente,
    Locacion,
    Materia,
    Periodo,
    Reporte,
    db,
)
from modulos.reportes.reportes import generar_reporte_completo
from modulos.reportes.reportes_docentes import generar_reporte_docentes


@bp.route("/reportes")
def reportes() -> ResponseReturnValue:
    """Muestra la pagina de gestion de reportes.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    periodos = Periodo.query.order_by(
        Periodo.anio.desc(), Periodo.cuatrimestre
    ).all()
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    listaReportes = Reporte.query.order_by(Reporte.fechaGeneracion.desc()).all()
    aniosPlan = [
        fila[0]
        for fila in db.session.query(Materia.anioPlan)
        .filter(Materia.anioPlan.isnot(None))
        .distinct()
        .order_by(Materia.anioPlan)
        .all()
    ]
    return render_template(
        "reporting/reportes.html",
        periodos=periodos,
        locaciones=locaciones,
        carreras=Carrera.query.order_by(Carrera.nombre).all(),
        docentes=Docente.query.order_by(Docente.nombre).all(),
        anios_plan=aniosPlan,
        reportes=listaReportes,
    )


@bp.route("/reportes/generar", methods=["POST"])
def generar_reporte() -> ResponseReturnValue:
    """Genera un reporte Excel con las locaciones seleccionadas.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    idPeriodo = request.form.get("idPeriodo", type=int)
    idsLocaciones = request.form.getlist("locaciones")
    if not idPeriodo:
        flash("Debes seleccionar un periodo.", "error")
        return redirect(url_for("main.reportes"))
    if not idsLocaciones:
        flash("Debes seleccionar al menos una locacion.", "error")
        return redirect(url_for("main.reportes"))
    idsLocacionesInt = [int(idLoc) for idLoc in idsLocaciones]
    directorioBase = get_data_path()
    filtros = {
        "carrera": request.form.get("carrera", type=int),
        "anio_plan": request.form.get("anioPlan", type=int),
        "tipo": request.form.get("tipo") or None,
        "docente": request.form.get("docente", type=int),
        "modalidad": request.form.get("modalidad") or None,
    }
    resultado = generar_reporte_completo(
        idPeriodo, idsLocacionesInt, directorioBase, filtros
    )
    if not resultado:
        flash(
            "No hay datos para generar el reporte con los filtros "
            "seleccionados.",
            "warning",
        )
        return redirect(url_for("main.reportes"))
    flash(f"Reporte generado: {resultado['totalFilas']} filas.", "success")
    return redirect(url_for("main.reportes"))


@bp.route("/reportes/docentes")
def reporte_docentes() -> ResponseReturnValue:
    """Genera y descarga el reporte de carga horaria por docente.

    Returns:
        ResponseReturnValue: Archivo Excel o redireccion con aviso.
    """
    idPeriodo = request.args.get("idPeriodo", type=int)
    carrera = request.args.get("carrera", type=int)
    anioPlan = request.args.get("anioPlan", type=int)
    tipo = request.args.get("tipo") or None
    if not idPeriodo:
        flash("Debes seleccionar un período.", "error")
        return redirect(url_for("main.reportes"))
    resultado = generar_reporte_docentes(
        idPeriodo, get_data_path(), carrera, anioPlan, tipo
    )
    if not resultado:
        flash(
            "No hay asignaciones con docente para ese período.",
            "warning",
        )
        return redirect(url_for("main.reportes"))
    return send_file(
        resultado["rutaArchivo"],
        as_attachment=True,
        download_name=os.path.basename(resultado["rutaArchivo"]),
    )


@bp.route("/reportes/<int:id>/descargar")
def descargar_reporte(id: int) -> ResponseReturnValue:
    """Descarga un reporte Excel generado.

    Args:
        id: ID del reporte a descargar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    reporte = db.get_or_404(Reporte, id)
    if not os.path.exists(reporte.rutaArchivo):
        flash("El archivo del reporte no existe.", "error")
        return redirect(url_for("main.reportes"))
    return send_file(
        reporte.rutaArchivo,
        as_attachment=True,
        download_name=os.path.basename(reporte.rutaArchivo),
    )
