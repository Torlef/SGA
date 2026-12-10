"""Blueprint principal compartido por los modulos del SGA."""

from __future__ import annotations

from flask import Blueprint

bp = Blueprint("main", __name__)
