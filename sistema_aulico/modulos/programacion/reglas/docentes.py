"""Reglas de disponibilidad y horarios de docentes."""

from __future__ import annotations

from datetime import date
from typing import Any

from core.utilidades import hora_a_minutos
from data.modelos import DIAS_SEMANA, Asignacion, Docente, db
from modulos.programacion.reglas.tiempo import (
    _recurrencias_se_superponen,
    horarios_se_superponen,
)


def verificar_disponibilidad_docente(
    id_docente: int | None,
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    excluir_id: int | None = None,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
    frecuencia_semanas: int = 1,
) -> dict[str, Any]:
    """Verifica que el docente no tenga otra clase en el mismo horario.

    Args:
        id_docente: ID del docente (``None`` para no validar).
        dia_semana: Dia de la semana.
        hora_inicio: Hora de inicio.
        hora_fin: Hora de fin.
        excluir_id: ID de asignacion a excluir (para edicion).
        fecha_inicio: Inicio del rango de fechas.
        fecha_fin: Fin del rango de fechas.
        frecuencia_semanas: Cada cuantas semanas se repite la clase.

    Returns:
        dict: ``{"ok": bool, "mensaje": str}`` con el resultado.
    """
    if not id_docente:
        return {"ok": True}

    query = Asignacion.query.filter_by(
        id_docente=id_docente,
        dia_semana=dia_semana,
    )
    if excluir_id:
        query = query.filter(Asignacion.id_asignacion != excluir_id)

    for otra in query.all():
        if not _recurrencias_se_superponen(
            fecha_inicio,
            fecha_fin,
            dia_semana,
            frecuencia_semanas,
            otra.fecha_inicio,
            otra.fecha_fin,
            otra.dia_semana,
            otra.frecuencia_semanas or 1,
        ):
            continue
        if horarios_se_superponen(
            hora_inicio, hora_fin, otra.hora_inicio, otra.hora_fin
        ):
            clase = otra.materia_codigo or otra.evento_codigo or "sin código"
            return {
                "ok": False,
                "mensaje": (
                    f"El docente ya tiene una clase de {otra.hora_inicio} a "
                    f"{otra.hora_fin} ({clase})."
                ),
            }

    return {"ok": True}


def verificar_horario_docente(
    id_docente: int | None,
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
) -> dict[str, Any]:
    """Advierte si la clase queda fuera de la disponibilidad del docente.

    Si el docente no tiene franjas cargadas, no se emite advertencia.

    Args:
        id_docente: ID del docente (``None`` para no validar).
        dia_semana: Dia de la semana.
        hora_inicio: Hora de inicio.
        hora_fin: Hora de fin.

    Returns:
        dict: ``{"advertencia": bool, "mensaje": str}``.
    """
    if not id_docente:
        return {"advertencia": False}

    docente = db.session.get(Docente, id_docente)
    if not docente or not docente.disponibilidades:
        return {"advertencia": False}

    franjas = [
        franja
        for franja in docente.disponibilidades
        if franja.dia_semana == dia_semana
    ]
    if not franjas:
        return {
            "advertencia": True,
            "mensaje": (
                f"{docente.nombre} no tiene disponibilidad cargada para "
                f"{DIAS_SEMANA.get(dia_semana, dia_semana)}."
            ),
        }

    inicio = hora_a_minutos(hora_inicio)
    fin = hora_a_minutos(hora_fin)
    for franja in franjas:
        if hora_a_minutos(
            franja.hora_inicio
        ) <= inicio and fin <= hora_a_minutos(franja.hora_fin):
            return {"advertencia": False}

    return {
        "advertencia": True,
        "mensaje": (
            f"{docente.nombre} no está disponible en ese horario según sus "
            "franjas cargadas."
        ),
    }


def detectar_advertencias_disponibilidad(
    idPeriodo: int,
) -> list[dict[str, Any]]:
    """Lista clases del periodo fuera de la disponibilidad docente.

    No bloquea; sirve para revisar datos ya cargados.

    Args:
        idPeriodo: ID del periodo a revisar.

    Returns:
        list: Advertencias con asignacion, docente y mensaje.
    """
    asignaciones = (
        Asignacion.query.filter_by(idPeriodo=idPeriodo)
        .filter(Asignacion.id_docente.isnot(None))
        .all()
    )

    advertencias = []
    for asignacion in asignaciones:
        resultado = verificar_horario_docente(
            asignacion.id_docente,
            asignacion.dia_semana,
            asignacion.hora_inicio,
            asignacion.hora_fin,
        )
        if resultado.get("advertencia"):
            advertencias.append(
                {
                    "asignacion": asignacion,
                    "docente": asignacion.docente,
                    "mensaje": resultado["mensaje"],
                }
            )
    return advertencias
