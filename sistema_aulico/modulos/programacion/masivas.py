"""Operaciones masivas sobre asignaciones."""

from __future__ import annotations

from flask import flash, redirect, request, url_for
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.constantes import MODALIDADES_VALIDAS
from data.modelos import Asignacion, Aula, db
from data.respaldos import _crear_respaldo
from modulos.programacion.logica import ocupa_aula, verificar_disponibilidad


def _asignaciones_filtradas() -> list[Asignacion]:
    """Obtiene las asignaciones que coinciden con los filtros del listado.

    Returns:
        list: Asignaciones filtradas.
    """
    from modulos.programacion.listado import (
        _filtros_listado,
        _query_listado,
    )

    return _query_listado(_filtros_listado()).all()


def _asignaciones_seleccionadas() -> list[Asignacion]:
    """Obtiene las asignaciones marcadas en el formulario masivo.

    Returns:
        list: Asignaciones existentes para los IDs seleccionados o todas las
            filtradas cuando se eligio esa opcion.
    """
    if request.form.get("seleccionar_todo") == "1":
        return _asignaciones_filtradas()
    ids = [
        int(valor) for valor in request.form.getlist("ids") if valor.isdigit()
    ]
    if not ids:
        return []
    return Asignacion.query.filter(Asignacion.id_asignacion.in_(ids)).all()


def _errores_movimiento(
    asignaciones: list[Asignacion],
    aula: Aula,
) -> list[str]:
    """Valida la disponibilidad del aula destino para un lote.

    Args:
        asignaciones: Asignaciones a mover.
        aula: Aula de destino.

    Returns:
        list: Mensajes de conflicto encontrados.
    """
    errores = []
    for asignacion in asignaciones:
        if not ocupa_aula(asignacion.modalidad):
            continue
        resultado = verificar_disponibilidad(
            aula.id_aula,
            asignacion.dia_semana,
            asignacion.hora_inicio,
            asignacion.hora_fin,
            excluir_id=asignacion.id_asignacion,
            fecha_inicio=asignacion.fecha_inicio,
            fecha_fin=asignacion.fecha_fin,
            frecuencia_semanas=asignacion.frecuencia_semanas or 1,
        )
        if not resultado["ok"]:
            codigo = (
                asignacion.materia_codigo
                or asignacion.evento_codigo
                or "sin código"
            )
            errores.append(f"{codigo}: {resultado['mensaje']}")
    return errores


def _mover_asignaciones_masivo(
    asignaciones: list[Asignacion],
) -> ResponseReturnValue:
    """Mueve varias asignaciones a un aula si no hay conflictos.

    Args:
        asignaciones: Asignaciones seleccionadas.

    Returns:
        ResponseReturnValue: Redireccion al listado.
    """
    idAula = request.form.get("id_aula", type=int)
    aula = db.session.get(Aula, idAula) if idAula else None
    if not aula:
        flash("Elegí un aula de destino válida.", "error")
        return redirect(url_for("main.asignaciones"))
    errores = _errores_movimiento(asignaciones, aula)
    if errores:
        flash("No se movió nada. " + " ".join(errores[:3]), "error")
        return redirect(url_for("main.asignaciones"))
    _crear_respaldo(
        "masivo_mover",
        detalle=f"Mover {len(asignaciones)} asignaciones de aula",
    )
    for asignacion in asignaciones:
        asignacion.id_aula = aula.id_aula
    db.session.commit()
    flash(
        f"{len(asignaciones)} asignación(es) movidas a '{aula.nombre}'.",
        "success",
    )
    return redirect(url_for("main.asignaciones"))


def _cambiar_modalidad_masivo(
    asignaciones: list[Asignacion],
) -> ResponseReturnValue:
    """Cambia la modalidad de varias asignaciones.

    Args:
        asignaciones: Asignaciones seleccionadas.

    Returns:
        ResponseReturnValue: Redireccion al listado.
    """
    modalidad = request.form.get("modalidad")
    if modalidad not in MODALIDADES_VALIDAS:
        flash("Elegí una modalidad válida.", "error")
        return redirect(url_for("main.asignaciones"))
    _crear_respaldo(
        "masivo_modalidad",
        detalle=f"Cambiar modalidad de {len(asignaciones)} asignaciones",
    )
    for asignacion in asignaciones:
        asignacion.modalidad = modalidad
        asignacion.virtualizada = modalidad == "virtual"
    db.session.commit()
    flash(
        f"{len(asignaciones)} asignación(es) cambiadas a {modalidad}.",
        "success",
    )
    return redirect(url_for("main.asignaciones"))


def _eliminar_asignaciones_masivo(
    asignaciones: list[Asignacion],
) -> ResponseReturnValue:
    """Elimina varias asignaciones y crea un respaldo previo.

    Args:
        asignaciones: Asignaciones seleccionadas.

    Returns:
        ResponseReturnValue: Redireccion al listado.
    """
    _crear_respaldo(
        "masivo_eliminar",
        detalle=f"Eliminar {len(asignaciones)} asignaciones",
    )
    for asignacion in asignaciones:
        db.session.delete(asignacion)
    db.session.commit()
    flash(f"{len(asignaciones)} asignación(es) eliminadas.", "success")
    return redirect(url_for("main.asignaciones"))


@bp.route("/asignaciones/masivas", methods=["POST"])
def asignaciones_masivas() -> ResponseReturnValue:
    """Aplica una accion masiva sobre las asignaciones seleccionadas.

    Returns:
        ResponseReturnValue: Redireccion al listado.
    """
    asignaciones = _asignaciones_seleccionadas()
    if not asignaciones:
        flash("Seleccioná al menos una asignación.", "error")
        return redirect(url_for("main.asignaciones"))
    accion = request.form.get("accion")
    if accion == "mover":
        return _mover_asignaciones_masivo(asignaciones)
    if accion == "modalidad":
        return _cambiar_modalidad_masivo(asignaciones)
    if accion == "eliminar":
        return _eliminar_asignaciones_masivo(asignaciones)
    flash("Acción masiva inválida.", "error")
    return redirect(url_for("main.asignaciones"))
