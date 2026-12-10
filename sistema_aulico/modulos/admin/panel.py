"""Dashboard y cache de conflictos del SGA."""

from __future__ import annotations

from flask import render_template, request
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from data.modelos import Asignacion, Aula, Locacion
from modulos.programacion.conflictos import (
    CACHE_CONFLICTOS,
    contar_conflictos_periodos,
    invalidar_cache_conflictos,
)

__all__ = [
    "CACHE_CONFLICTOS",
    "_invalidar_cache",
    "_invalidar_cache_conflictos",
    "_total_conflictos_cacheado",
    "index",
]

_invalidar_cache_conflictos = invalidar_cache_conflictos
_total_conflictos_cacheado = contar_conflictos_periodos


@bp.before_app_request
def _invalidar_cache() -> None:
    """Invalida el conteo de conflictos ante cualquier POST."""
    if request.method not in ("GET", "HEAD", "OPTIONS", "TRACE"):
        _invalidar_cache_conflictos()


@bp.route("/")
def index() -> ResponseReturnValue:
    """Muestra el dashboard con las estadisticas generales.

    Returns:
        ResponseReturnValue: Pagina del dashboard.
    """
    totalLocaciones = Locacion.query.count()
    totalAulas = Aula.query.count()
    totalAsignaciones = Asignacion.query.filter_by(virtualizada=False).count()
    totalVirtualizadas = Asignacion.query.filter_by(virtualizada=True).count()
    totalConflictos = _total_conflictos_cacheado()
    return render_template(
        "admin/index.html",
        total_locaciones=totalLocaciones,
        total_aulas=totalAulas,
        total_asignaciones=totalAsignaciones,
        total_virtualizadas=totalVirtualizadas,
        total_conflictos=totalConflictos,
    )
