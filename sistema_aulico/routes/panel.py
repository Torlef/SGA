"""Dashboard y cache de conflictos del SGA."""

from __future__ import annotations

import time

from flask import current_app, render_template, request
from flask.typing import ResponseReturnValue

from models.database import Asignacion, Aula, Locacion, Periodo
from routes.comun import bp
from services.logica import detectar_conflictos_periodo

TTL_CONFLICTOS_DEFECTO = 60
CACHE_CONFLICTOS = {"total": None, "expira": 0, "app_id": None}


def _invalidar_cache_conflictos() -> None:
    """Invalida el conteo cacheado de conflictos del dashboard."""
    CACHE_CONFLICTOS["total"] = None
    CACHE_CONFLICTOS["expira"] = 0


def _total_conflictos_cacheado() -> int:
    """Retorna el total de conflictos con cache de corta duracion.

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
        "index.html",
        total_locaciones=totalLocaciones,
        total_aulas=totalAulas,
        total_asignaciones=totalAsignaciones,
        total_virtualizadas=totalVirtualizadas,
        total_conflictos=totalConflictos,
    )
