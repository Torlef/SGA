"""Generacion y descarga de reportes Excel del SGA."""

from __future__ import annotations

import os

from flask import flash, redirect, render_template, request, send_file, url_for
from flask.typing import ResponseReturnValue

from models.database import Locacion, Periodo, Reporte, db
from paths import get_data_path
from routes.comun import bp
from services.reportes import generar_reporte_completo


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
    return render_template(
        "reportes.html",
        periodos=periodos,
        locaciones=locaciones,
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
    resultado = generar_reporte_completo(
        idPeriodo, idsLocacionesInt, directorioBase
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
