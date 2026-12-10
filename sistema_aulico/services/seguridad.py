"""Configuracion de cookies y cabeceras de seguridad HTTP."""

from __future__ import annotations

import os

from flask import Flask, Response

VALORES_VERDADEROS = {"1", "true", "si", "sí", "yes", "on"}
POLITICA_CONTENIDO = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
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
