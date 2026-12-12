"""API de sugerencia de aulas disponibles."""

from __future__ import annotations

from flask import jsonify, request
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from modulos.programacion.logica import sugerir_aulas


@bp.route("/api/sugerir_aulas")
def api_sugerir_aulas() -> ResponseReturnValue:
    """Sugiere aulas disponibles para un dia y horario.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    dia = request.args.get("dia", type=int)
    horaInicio = request.args.get("hora_inicio")
    horaFin = request.args.get("hora_fin")
    cantidad = request.args.get("cantidad", type=int, default=1)
    if not (dia and horaInicio and horaFin):
        return jsonify([])
    sugeridas = sugerir_aulas(dia, horaInicio, horaFin, cantidad)
    return jsonify(sugeridas)
