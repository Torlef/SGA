"""Base de SQLAlchemy y configuracion de SQLite."""

from __future__ import annotations

from typing import Any

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event

db = SQLAlchemy()

ESPERA_SQLITE_MS = 5000


def configurar_sqlite(engine: Any) -> None:
    """Configura SQLite para concurrencia, espera e integridad referencial.

    Args:
        engine: Motor SQLAlchemy sobre el que se registran los PRAGMA.
    """
    if not event.contains(engine, "connect", _configurar_conexion_sqlite):
        event.listen(engine, "connect", _configurar_conexion_sqlite)


def _configurar_conexion_sqlite(
    dbapi_connection: Any, _connection_record: Any
) -> None:
    """Aplica los PRAGMA de SQLite a cada conexion nueva."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute(f"PRAGMA busy_timeout={ESPERA_SQLITE_MS}")
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


DIAS_SEMANA = {
    1: "Lunes",
    2: "Martes",
    3: "Miércoles",
    4: "Jueves",
    5: "Viernes",
    6: "Sábado",
    7: "Domingo",
}
