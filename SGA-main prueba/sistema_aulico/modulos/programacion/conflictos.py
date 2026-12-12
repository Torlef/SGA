"""Rutas de conflictos horarios y reubicacion de clases."""

from __future__ import annotations

import time
from datetime import datetime

from flask import (
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from data.modelos import DIAS_SEMANA, Asignacion, Periodo, db
from modulos.programacion.logica import (
    detectar_advertencias_disponibilidad,
    detectar_conflictos_periodo,
    obtener_alternativas_conflicto,
    sugerir_horarios,
    validar_asignacion,
)

TTL_CONFLICTOS_DEFECTO = 60
CACHE_CONFLICTOS = {"total": None, "expira": 0, "app_id": None}


def invalidar_cache_conflictos() -> None:
    """Invalida el conteo cacheado de conflictos del dashboard."""
    CACHE_CONFLICTOS["total"] = None
    CACHE_CONFLICTOS["expira"] = 0


def contar_conflictos_periodos() -> int:
    """Cuenta conflictos de todos los periodos con cache corta.

    Returns:
        int: Cantidad de conflictos del periodo.
    """
    appId = id(current_app._get_current_object())
    if CACHE_CONFLICTOS.get("app_id") != appId:
        CACHE_CONFLICTOS.update(total=None, expira=0, app_id=appId)
    ahora = time.time()
    ttl = current_app.config.get("CACHE_CONFLICTOS_TTL", TTL_CONFLICTOS_DEFECTO)
    if (
        CACHE_CONFLICTOS["total"] is not None
        and CACHE_CONFLICTOS["expira"] > ahora
    ):
        return CACHE_CONFLICTOS["total"]
    total = sum(
        len(detectar_conflictos_periodo(periodo.idPeriodo))
        for periodo in Periodo.query.all()
    )
    CACHE_CONFLICTOS["total"] = total
    CACHE_CONFLICTOS["expira"] = ahora + ttl
    return total


@bp.route("/conflictos")
def conflictos() -> ResponseReturnValue:
    """Muestra todos los conflictos horarios del periodo seleccionado.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    filtroPeriodo = request.args.get("periodo", type=int)
    periodos = Periodo.query.order_by(
        Periodo.anio.desc(), Periodo.cuatrimestre
    ).all()
    listaConflictos = []
    alternativas = {}
    horarios = {}
    advertenciasDisponibilidad = []
    if filtroPeriodo:
        listaConflictos = detectar_conflictos_periodo(filtroPeriodo)
        advertenciasDisponibilidad = detectar_advertencias_disponibilidad(
            filtroPeriodo
        )
    else:
        for periodo in periodos:
            listaConflictos.extend(
                detectar_conflictos_periodo(periodo.idPeriodo)
            )
            advertenciasDisponibilidad.extend(
                detectar_advertencias_disponibilidad(periodo.idPeriodo)
            )
    for conflicto in listaConflictos:
        idA = conflicto["asignacionA"].id_asignacion
        idB = conflicto["asignacionB"].id_asignacion
        if idA not in alternativas:
            alternativas[idA] = obtener_alternativas_conflicto(idA)
        if idB not in alternativas:
            alternativas[idB] = obtener_alternativas_conflicto(idB)
        if idA not in horarios:
            horarios[idA] = sugerir_horarios(idA)
        if idB not in horarios:
            horarios[idB] = sugerir_horarios(idB)
    return render_template(
        "scheduling/conflictos.html",
        conflictos=listaConflictos,
        periodos=periodos,
        filtroPeriodo=filtroPeriodo,
        dias=DIAS_SEMANA,
        alternativas=alternativas,
        horarios=horarios,
        advertencias_disponibilidad=advertenciasDisponibilidad,
    )


@bp.route("/asignaciones/<int:id>/reasignar", methods=["POST"])
def reasignar(id: int) -> ResponseReturnValue:
    """Reasigna una asignacion a un aula diferente.

    Args:
        id: ID de la asignacion a reasignar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    asignacion = db.get_or_404(Asignacion, id)
    idAulaNueva = request.form.get("id_aula_nueva")
    if not idAulaNueva:
        flash("Debes seleccionar un aula alternativa.", "error")
        return redirect(url_for("main.conflictos"))
    idAulaNueva = int(idAulaNueva)
    resultado = validar_asignacion(
        idAulaNueva,
        asignacion.dia_semana,
        asignacion.hora_inicio,
        asignacion.hora_fin,
        asignacion.cantidad_asistentes,
        excluir_id=id,
        tipo_uso=asignacion.tipo_uso,
        fecha_inicio=asignacion.fecha_inicio,
        fecha_fin=asignacion.fecha_fin,
        id_docente=asignacion.id_docente,
        omitir_aula=asignacion.modalidad == "virtual",
    )
    if not resultado["valido"]:
        for error in resultado["errores"]:
            flash(error, "error")
        return redirect(url_for("main.conflictos"))
    asignacion.id_aula = idAulaNueva
    db.session.commit()
    for advertencia in resultado["advertencias"]:
        flash(advertencia, "warning")
    flash(f"Asignacion reasignada a {asignacion.aula.nombre}.", "success")
    return redirect(url_for("main.conflictos"))


@bp.route("/asignaciones/<int:id>/mover_horario", methods=["POST"])
def mover_horario(id: int) -> ResponseReturnValue:
    """Mueve una asignacion a otro horario del mismo dia y aula.

    El nuevo horario debe conservar la duracion de la clase y pasar las
    validaciones de disponibilidad y horario de locacion.

    Args:
        id: ID de la asignacion a mover.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    asignacion = db.get_or_404(Asignacion, id)
    horario = request.form.get("horario", "")
    if "|" not in horario:
        flash("Debes seleccionar un horario alternativo.", "error")
        return redirect(url_for("main.conflictos"))
    if asignacion.id_aula is None:
        flash(
            "La asignación no tiene aula física; no se puede mover el horario.",
            "error",
        )
        return redirect(url_for("main.conflictos"))
    horaInicio, horaFin = horario.split("|", 1)
    try:
        nuevoInicio = datetime.strptime(horaInicio, "%H:%M")
        nuevoFin = datetime.strptime(horaFin, "%H:%M")
        inicioActual = datetime.strptime(asignacion.hora_inicio, "%H:%M")
        finActual = datetime.strptime(asignacion.hora_fin, "%H:%M")
    except ValueError:
        flash("El horario seleccionado no es válido.", "error")
        return redirect(url_for("main.conflictos"))
    if nuevoFin - nuevoInicio != finActual - inicioActual:
        flash(
            "El nuevo horario debe conservar la duración de la clase.", "error"
        )
        return redirect(url_for("main.conflictos"))
    resultado = validar_asignacion(
        asignacion.id_aula,
        asignacion.dia_semana,
        horaInicio,
        horaFin,
        asignacion.cantidad_asistentes,
        excluir_id=id,
        tipo_uso=asignacion.tipo_uso,
        fecha_inicio=asignacion.fecha_inicio,
        fecha_fin=asignacion.fecha_fin,
        id_docente=asignacion.id_docente,
        omitir_aula=asignacion.modalidad == "virtual",
    )
    if not resultado["valido"]:
        for error in resultado["errores"]:
            flash(error, "error")
        return redirect(url_for("main.conflictos"))
    asignacion.hora_inicio = horaInicio
    asignacion.hora_fin = horaFin
    db.session.commit()
    for advertencia in resultado["advertencias"]:
        flash(advertencia, "warning")
    flash(f"Asignación movida a {horaInicio}-{horaFin}.", "success")
    return redirect(url_for("main.conflictos"))
