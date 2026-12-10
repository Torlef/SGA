"""Paginas de error propias para los codigos HTTP del SGA."""

from __future__ import annotations

from flask import render_template
from flask.typing import ResponseReturnValue
from werkzeug.exceptions import HTTPException

from core.blueprint import bp
from core.constantes import LIMITE_SUBIDA_MB
from core.registro import obtener_logger

LOGGER = obtener_logger()


def _pagina_error(codigo: int, titulo: str, mensaje: str) -> tuple[str, int]:
    """Renderiza la pagina de error con el codigo indicado.

    Args:
        codigo: Codigo HTTP de la respuesta.
        titulo: Titulo visible de la pagina.
        mensaje: Texto explicativo para el usuario.

    Returns:
        tuple: Contenido HTML y codigo HTTP.
    """
    return (
        render_template(
            "error.html",
            codigo=codigo,
            titulo=titulo,
            mensaje=mensaje,
        ),
        codigo,
    )


@bp.app_errorhandler(400)
def _error_400(_error: HTTPException) -> ResponseReturnValue:
    """Muestra la pagina de solicitud invalida."""
    return _pagina_error(
        400,
        "Solicitud inválida",
        "La solicitud no es válida o el token de seguridad expiró.",
    )


@bp.app_errorhandler(403)
def _error_403(_error: HTTPException) -> ResponseReturnValue:
    """Muestra la pagina de acceso denegado."""
    return _pagina_error(
        403,
        "Acceso denegado",
        "No tenés permisos para acceder a esta página.",
    )


@bp.app_errorhandler(404)
def _error_404(_error: HTTPException) -> ResponseReturnValue:
    """Muestra la pagina de recurso no encontrado."""
    return _pagina_error(
        404,
        "Página no encontrada",
        "La página que buscás no existe o fue movida.",
    )


@bp.app_errorhandler(413)
def _error_413(_error: HTTPException) -> ResponseReturnValue:
    """Muestra la pagina de archivo demasiado grande."""
    return _pagina_error(
        413,
        "Archivo demasiado grande",
        f"El archivo supera el límite de {LIMITE_SUBIDA_MB} MB.",
    )


@bp.app_errorhandler(500)
def _error_500(_error: HTTPException) -> ResponseReturnValue:
    """Registra el error y muestra la pagina de error interno."""
    LOGGER.exception("Error interno no controlado.")
    return _pagina_error(
        500,
        "Error interno",
        "Ocurrió un error inesperado. Intentá nuevamente en unos minutos.",
    )
