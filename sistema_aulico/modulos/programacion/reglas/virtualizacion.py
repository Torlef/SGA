"""Reglas de virtualizacion y reversion de asignaciones."""

from __future__ import annotations

from datetime import date
from typing import Any

from data.modelos import Asignacion, db
from modulos.programacion.reglas.aulas import verificar_disponibilidad


def virtualizar_asignacion(id_asignacion: int) -> dict[str, Any]:
    """Marca una asignacion como virtualizada, liberando el aula (RN-07).

    Args:
        id_asignacion: ID de la asignacion a virtualizar.

    Returns:
        dict: ``{"ok": bool, "mensaje": str}`` con el resultado.
    """
    asig = db.session.get(Asignacion, id_asignacion)
    if not asig:
        return {"ok": False, "mensaje": "Asignación no encontrada."}
    if asig.virtualizada:
        return {
            "ok": False,
            "mensaje": "La asignación ya está virtualizada.",
        }

    asig.virtualizada = True
    asig.modalidad = "virtual"
    asig.fecha_virtualizacion = date.today()
    db.session.commit()
    return {
        "ok": True,
        "mensaje": "Asignación virtualizada correctamente. Aula liberada.",
    }


def deshacer_virtualizacion(id_asignacion: int) -> dict[str, Any]:
    """Revierte la virtualizacion de una asignacion (RF-23).

    Args:
        id_asignacion: ID de la asignacion a revertir.

    Returns:
        dict: ``{"ok": bool, "mensaje": str}`` con el resultado.
    """
    asig = db.session.get(Asignacion, id_asignacion)
    if not asig:
        return {"ok": False, "mensaje": "Asignación no encontrada."}
    if not asig.virtualizada:
        return {
            "ok": False,
            "mensaje": "La asignación no está virtualizada.",
        }
    if asig.id_aula is None:
        return {
            "ok": False,
            "mensaje": (
                "La asignación no tiene aula física; no se puede marcar "
                "como presencial."
            ),
        }

    conflicto = verificar_disponibilidad(
        asig.id_aula,
        asig.dia_semana,
        asig.hora_inicio,
        asig.hora_fin,
        excluir_id=id_asignacion,
        fecha_inicio=asig.fecha_inicio,
        fecha_fin=asig.fecha_fin,
    )
    if not conflicto["ok"]:
        return {
            "ok": False,
            "mensaje": f"No se puede revertir: {conflicto['mensaje']}",
        }

    asig.virtualizada = False
    asig.modalidad = "presencial"
    asig.fecha_virtualizacion = None
    db.session.commit()
    return {
        "ok": True,
        "mensaje": (
            "Virtualización revertida. El aula vuelve a estar ocupada."
        ),
    }
