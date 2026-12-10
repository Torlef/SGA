"""Endpoint de salud del Sistema de Gestion Aulica."""

from __future__ import annotations

from flask import jsonify
from flask.typing import ResponseReturnValue
from sqlalchemy import text

from core.blueprint import bp
from core.constantes import VERSION_PRODUCTO
from data.modelos import db


@bp.route("/health")
def health() -> ResponseReturnValue:
    """Informa el estado de la aplicacion y de la base de datos.

    Se usa para monitoreo local o para verificar la entrega despues de
    descomprimir el ejecutable. No requiere sesion iniciada.

    Returns:
        ResponseReturnValue: JSON con estado, version y base. Responde 200
            si la base responde y 503 si no se puede consultar.
    """
    disponible = _base_disponible()
    estado = "ok" if disponible else "error"
    codigo = 200 if disponible else 503
    return (
        jsonify(
            {
                "estado": estado,
                "version": VERSION_PRODUCTO,
                "base": "ok" if disponible else "error",
            }
        ),
        codigo,
    )


def _base_disponible() -> bool:
    """Verifica que SQLite acepte una consulta simple.

    Returns:
        bool: ``True`` si la base responde ``SELECT 1``.
    """
    try:
        with db.engine.connect() as conexion:
            conexion.execute(text("SELECT 1"))
    except Exception:
        return False
    return True
