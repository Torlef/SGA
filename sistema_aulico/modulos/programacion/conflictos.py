"""Rutas de conflictos horarios y reubicacion de clases."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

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
from data.modelos import DIAS_SEMANA, Asignacion, Carrera, Periodo, db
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


def _conflicto_coincide(
    conflicto: dict[str, Any],
    filtro_carrera: int | None,
    filtro_tipo: str | None,
    filtro_modalidad: str | None,
) -> bool:
    """Indica si un conflicto coincide con los filtros academicos.

    Args:
        conflicto: Conflicto con sus dos asignaciones.
        filtro_carrera: Carrera solicitada.
        filtro_tipo: Tipo de uso solicitado.
        filtro_modalidad: Modalidad solicitada.

    Returns:
        bool: ``True`` si alguna asignacion del conflicto coincide.
    """
    for asignacion in (conflicto["asignacionA"], conflicto["asignacionB"]):
        if filtro_carrera and asignacion.idCarrera != filtro_carrera:
            continue
        if filtro_tipo and asignacion.tipo_uso != filtro_tipo:
            continue
        if filtro_modalidad and asignacion.modalidad != filtro_modalidad:
            continue
        return True
    return False


def _cargar_conflictos(
    filtro_periodo: int | None,
    periodos: list[Periodo],
) -> tuple[list[dict[str, Any]], list[Any]]:
    """Carga conflictos y advertencias del periodo o de todos los periodos.

    Args:
        filtro_periodo: Periodo solicitado.
        periodos: Periodos disponibles.

    Returns:
        tuple: Conflictos y advertencias de disponibilidad.
    """
    if filtro_periodo:
        return (
            detectar_conflictos_periodo(filtro_periodo),
            detectar_advertencias_disponibilidad(filtro_periodo),
        )
    conflictos: list[dict[str, Any]] = []
    advertencias: list[Any] = []
    for periodo in periodos:
        conflictos.extend(detectar_conflictos_periodo(periodo.idPeriodo))
        advertencias.extend(
            detectar_advertencias_disponibilidad(periodo.idPeriodo)
        )
    return conflictos, advertencias


def _filtrar_conflictos(
    conflictos: list[dict[str, Any]],
    filtro_carrera: int | None,
    filtro_tipo: str | None,
    filtro_modalidad: str | None,
) -> list[dict[str, Any]]:
    """Filtra los conflictos por carrera, tipo y modalidad.

    Args:
        conflictos: Conflictos detectados.
        filtro_carrera: Carrera solicitada.
        filtro_tipo: Tipo de uso solicitado.
        filtro_modalidad: Modalidad solicitada.

    Returns:
        list: Conflictos que coinciden con los filtros.
    """
    if not (filtro_carrera or filtro_tipo or filtro_modalidad):
        return conflictos
    return [
        conflicto
        for conflicto in conflictos
        if _conflicto_coincide(
            conflicto,
            filtro_carrera,
            filtro_tipo,
            filtro_modalidad,
        )
    ]


def _preparar_alternativas(
    conflictos: list[dict[str, Any]],
) -> tuple[dict[int, Any], dict[int, Any]]:
    """Calcula alternativas de aula y horario para cada asignacion.

    Args:
        conflictos: Conflictos detectados.

    Returns:
        tuple: Alternativas de aula y horarios sugeridos.
    """
    alternativas: dict[int, Any] = {}
    horarios: dict[int, Any] = {}
    for conflicto in conflictos:
        for asignacion in (
            conflicto["asignacionA"],
            conflicto["asignacionB"],
        ):
            idAsignacion = asignacion.id_asignacion
            if idAsignacion not in alternativas:
                alternativas[idAsignacion] = obtener_alternativas_conflicto(
                    idAsignacion
                )
            if idAsignacion not in horarios:
                horarios[idAsignacion] = sugerir_horarios(idAsignacion)
    return alternativas, horarios


@bp.route("/conflictos")
def conflictos() -> ResponseReturnValue:
    """Muestra todos los conflictos horarios del periodo seleccionado.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    filtroPeriodo = request.args.get("periodo", type=int)
    filtroCarrera = request.args.get("carrera", type=int)
    filtroTipo = request.args.get("tipo")
    filtroModalidad = request.args.get("modalidad")
    periodos = Periodo.query.order_by(
        Periodo.anio.desc(), Periodo.cuatrimestre
    ).all()
    listaConflictos, advertenciasDisponibilidad = _cargar_conflictos(
        filtroPeriodo, periodos
    )
    listaConflictos = _filtrar_conflictos(
        listaConflictos,
        filtroCarrera,
        filtroTipo,
        filtroModalidad,
    )
    alternativas, horarios = _preparar_alternativas(listaConflictos)
    return render_template(
        "scheduling/conflictos.html",
        conflictos=listaConflictos,
        total=len(listaConflictos),
        periodos=periodos,
        carreras=Carrera.query.order_by(Carrera.nombre).all(),
        filtroPeriodo=filtroPeriodo,
        filtroCarrera=filtroCarrera,
        filtroTipo=filtroTipo,
        filtroModalidad=filtroModalidad,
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
