"""Reglas de modalidad de las asignaciones."""

from __future__ import annotations


def ocupa_aula(modalidad: str | None) -> bool:
    """Indica si una modalidad reserva disponibilidad fisica de aula.

    Las clases presenciales ocupan el aula. Las virtuales y las hibridas
    solo registran el aula de referencia y no bloquean el espacio.

    Args:
        modalidad: ``"presencial"``, ``"virtual"``, ``"hibrida"`` o
            ``None``.

    Returns:
        bool: ``True`` solo para modalidad presencial.
    """
    return (modalidad or "presencial") == "presencial"
