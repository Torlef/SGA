"""Horarios de apertura por defecto para locaciones nuevas."""

from __future__ import annotations

from models.database import HorarioLocacion, db

HORARIOS_DEFAULT: tuple[tuple[int, str, str], ...] = (
    (1, "08:00", "22:00"),
    (2, "08:00", "22:00"),
    (3, "08:00", "22:00"),
    (4, "08:00", "22:00"),
    (5, "08:00", "22:00"),
    (6, "08:00", "14:00"),
)


def agregar_horarios_default(id_locacion: int) -> None:
    """Agrega los horarios de apertura y cierre por defecto a una locacion.

    Args:
        id_locacion: ID de la locacion a la que pertenecen los horarios.
    """
    for dia, apertura, cierre in HORARIOS_DEFAULT:
        db.session.add(
            HorarioLocacion(
                id_locacion=id_locacion,
                dia_semana=dia,
                hora_apertura=apertura,
                hora_cierre=cierre,
            )
        )
