"""Utilidades compartidas del modulo de programacion academica."""

from __future__ import annotations

from core.constantes import FIN_HORA_ISO, INICIO_HORA_ISO
from modulos.programacion.logica import horarios_se_superponen


def _hora_desde_iso(marca: str) -> str:
    """Extrae la hora HH:MM de una marca temporal ISO 8601.

    Args:
        marca: Marca temporal en formato ISO, por ejemplo
            ``2025-08-04T15:00:00``.

    Returns:
        str: Hora en formato HH:MM.
    """
    return marca[INICIO_HORA_ISO:FIN_HORA_ISO]


def _horas_superpuestas(
    inicio_a: str, fin_a: str, inicio_b: str, fin_b: str
) -> bool:
    """Indica si dos rangos HH:MM se superponen.

    Args:
        inicio_a: Hora de inicio del primer rango.
        fin_a: Hora de fin del primer rango.
        inicio_b: Hora de inicio del segundo rango.
        fin_b: Hora de fin del segundo rango.

    Returns:
        bool: True si los rangos se superponen.
    """
    try:
        return horarios_se_superponen(inicio_a, fin_a, inicio_b, fin_b)
    except (TypeError, ValueError):
        return False
