"""Ruta de la guia de ayuda integrada del sistema."""

from __future__ import annotations

from flask import render_template
from flask.typing import ResponseReturnValue

from core.blueprint import bp

__all__ = ["ayuda"]


@bp.route("/ayuda")
def ayuda() -> ResponseReturnValue:
    """Muestra la guia de uso general del sistema.

    Returns:
        ResponseReturnValue: Pagina de ayuda.
    """
    return render_template("admin/ayuda.html")
