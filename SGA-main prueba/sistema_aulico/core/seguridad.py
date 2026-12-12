"""Configuracion de cookies, cabeceras de seguridad y CSRF del SGA."""

from __future__ import annotations

import hmac
import os
import secrets
from typing import Any

from flask import Flask, Response, abort, current_app, request, session

from core.blueprint import bp
from core.constantes import LONGITUD_TOKEN_CSRF

VALORES_VERDADEROS = {"1", "true", "si", "sí", "yes", "on"}
POLITICA_CONTENIDO = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'self'"
)
CABECERAS_SEGURIDAD = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Content-Security-Policy": POLITICA_CONTENIDO,
}


def cookies_seguras() -> bool:
    """Indica si las cookies deben viajar solo por HTTPS.

    Returns:
        bool: ``True`` si ``SGA_COOKIE_SECURE`` esta activo.
    """
    valor = os.environ.get("SGA_COOKIE_SECURE", "")
    return valor.strip().lower() in VALORES_VERDADEROS


def configurar_cookies(app: Flask) -> None:
    """Aplica las opciones de seguridad a la cookie de sesion.

    Args:
        app: Aplicacion Flask a configurar.
    """
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = cookies_seguras()


def registrar_cabeceras(app: Flask) -> None:
    """Registra las cabeceras de seguridad en cada respuesta.

    Args:
        app: Aplicacion Flask a configurar.
    """

    @app.after_request
    def _agregar_cabeceras(respuesta: Response) -> Response:
        """Agrega las cabeceras configuradas a la respuesta."""
        for nombre, valor in CABECERAS_SEGURIDAD.items():
            respuesta.headers.setdefault(nombre, valor)
        return respuesta


def obtener_csrf_token() -> str:
    """Obtiene o crea el token CSRF de la sesion actual.

    Returns:
        str: Token CSRF vigente.
    """
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(LONGITUD_TOKEN_CSRF)
        session["_csrf_token"] = token
    return token


def registrar_csrf() -> None:
    """Registra la validacion CSRF y su helper de plantillas."""

    @bp.before_app_request
    def _verificar_csrf() -> None:
        """Rechaza POST sin token CSRF valido fuera de los tests."""
        if request.method in ("GET", "HEAD", "OPTIONS", "TRACE"):
            return
        if current_app.config.get("TESTING"):
            return
        if not current_app.config.get("CSRF_ENABLED", True):
            return
        tokenSesion = session.get("_csrf_token")
        tokenEnviado = request.form.get("_csrf_token") or request.headers.get(
            "X-CSRFToken"
        )
        if (
            not tokenSesion
            or not tokenEnviado
            or (not hmac.compare_digest(tokenSesion, tokenEnviado))
        ):
            abort(400, description="Token CSRF inválido o ausente.")

    @bp.app_context_processor
    def _inyectar_csrf_token() -> dict[str, Any]:
        """Expone csrf_token() a todas las plantillas.

        Returns:
            dict: Funcion auxiliar para las plantillas.
        """
        return {"csrf_token": obtener_csrf_token}
