"""Excepciones de ocurrencias de asignaciones recurrentes."""

from __future__ import annotations

from datetime import date

from flask import flash, redirect, request, url_for
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.utilidades import (
    _fecha_opcional,
    _texto_opcional,
    hora_a_minutos,
    normalizar_hora,
)
from data.modelos import Asignacion, ExcepcionAsignacion, db

TIPOS_EXCEPCION = {"cancelada", "reubicada"}


def _error_fecha_excepcion(
    asignacion: Asignacion,
    fecha: date | None,
) -> str | None:
    """Valida la fecha de una excepcion.

    Args:
        asignacion: Asignacion afectada.
        fecha: Fecha de la ocurrencia.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valida.
    """
    if not fecha:
        return "Elegí una fecha para la excepción."
    if fecha < asignacion.fecha_inicio or fecha > asignacion.fecha_fin:
        return "La fecha debe estar dentro del rango de la asignación."
    return None


def _error_tipo_excepcion(
    tipo: str,
    id_aula: int | None,
    hora_inicio: str | None,
    hora_fin: str | None,
) -> str | None:
    """Valida el tipo y los datos minimos de una excepcion.

    Args:
        tipo: Tipo de excepcion.
        id_aula: Aula alternativa.
        hora_inicio: Hora de inicio alternativa.
        hora_fin: Hora de fin alternativa.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valida.
    """
    if tipo not in TIPOS_EXCEPCION:
        return "Tipo de excepción inválido."
    if tipo == "reubicada" and not (id_aula or hora_inicio or hora_fin):
        return "Indicá un aula u horario para la excepción."
    return None


def _error_horario_excepcion(
    hora_inicio: str | None,
    hora_fin: str | None,
) -> str | None:
    """Valida el horario alternativo de una excepcion.

    Args:
        hora_inicio: Hora de inicio alternativa.
        hora_fin: Hora de fin alternativa.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valido.
    """
    if bool(hora_inicio) != bool(hora_fin):
        return "Completá la hora de inicio y la de fin."
    for hora in (hora_inicio, hora_fin):
        if hora and not normalizar_hora(hora):
            return "Las horas deben tener el formato HH:MM (por ejemplo 08:30)."
    if (
        hora_inicio
        and hora_fin
        and hora_a_minutos(hora_fin) <= hora_a_minutos(hora_inicio)
    ):
        return "La hora de inicio debe ser anterior a la de fin."
    return None


def _error_excepcion(
    asignacion: Asignacion,
    fecha: date | None,
    tipo: str,
    id_aula: int | None,
    hora_inicio: str | None,
    hora_fin: str | None,
) -> str | None:
    """Valida los datos de una excepcion de ocurrencia.

    Args:
        asignacion: Asignacion afectada.
        fecha: Fecha de la ocurrencia.
        tipo: Tipo de excepcion.
        id_aula: Aula alternativa.
        hora_inicio: Hora de inicio alternativa.
        hora_fin: Hora de fin alternativa.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valida.
    """
    error = _error_fecha_excepcion(asignacion, fecha)
    if error:
        return error
    error = _error_tipo_excepcion(tipo, id_aula, hora_inicio, hora_fin)
    if error:
        return error
    return _error_horario_excepcion(hora_inicio, hora_fin)


def _hora_o_none(campo: str) -> str | None:
    """Lee una hora opcional del formulario, normalizada si es valida.

    Args:
        campo: Nombre del campo en ``request.form``.

    Returns:
        str | None: Hora ``HH:MM``, el texto original si es invalido, o
            ``None`` si el campo esta vacio.
    """
    texto = request.form.get(campo, "").strip()
    return (normalizar_hora(texto) or texto) or None


@bp.route("/asignaciones/<int:id>/excepciones", methods=["POST"])
def agregar_excepcion(id: int) -> ResponseReturnValue:
    """Agrega o actualiza una excepcion de una ocurrencia recurrente.

    Args:
        id: ID de la asignacion.

    Returns:
        ResponseReturnValue: Redireccion al formulario de edicion.
    """
    asignacion = db.get_or_404(Asignacion, id)
    fecha = _fecha_opcional("fecha")
    tipo = request.form.get("tipo", "reubicada")
    idAula = request.form.get("id_aula", type=int)
    horaInicio = _hora_o_none("hora_inicio")
    horaFin = _hora_o_none("hora_fin")
    error = _error_excepcion(
        asignacion, fecha, tipo, idAula, horaInicio, horaFin
    )
    if error:
        flash(error, "error")
        return redirect(url_for("main.editar_asignacion", id=id))
    excepcion = ExcepcionAsignacion.query.filter_by(
        id_asignacion=id,
        fecha=fecha,
    ).first()
    if not excepcion:
        excepcion = ExcepcionAsignacion(id_asignacion=id, fecha=fecha)
        db.session.add(excepcion)
    excepcion.tipo = tipo
    excepcion.id_aula = idAula
    excepcion.hora_inicio = horaInicio
    excepcion.hora_fin = horaFin
    excepcion.motivo = _texto_opcional("motivo")
    db.session.commit()
    flash("Excepción guardada.", "success")
    return redirect(url_for("main.editar_asignacion", id=id))


@bp.route("/asignaciones/excepciones/<int:id>/eliminar", methods=["POST"])
def eliminar_excepcion(id: int) -> ResponseReturnValue:
    """Elimina una excepcion de una ocurrencia recurrente.

    Args:
        id: ID de la excepcion.

    Returns:
        ResponseReturnValue: Redireccion al formulario de edicion.
    """
    excepcion = db.get_or_404(ExcepcionAsignacion, id)
    idAsignacion = excepcion.id_asignacion
    db.session.delete(excepcion)
    db.session.commit()
    flash("Excepción eliminada.", "success")
    return redirect(url_for("main.editar_asignacion", id=idAsignacion))
