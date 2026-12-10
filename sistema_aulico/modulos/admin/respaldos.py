"""Rutas de respaldos, restauracion y auditoria."""

from __future__ import annotations

import os

from flask import (
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.constantes import RESPALDOS_A_MOSTRAR
from data.modelos import AuditoriaBackup, db
from data.respaldos import (
    HORAS_RESPALDO_AUTOMATICO,
    LOGGER,
    _archivos_respaldo,
    _base_bloqueada,
    _copiar_base_sqlite,
    _crear_respaldo,
    _descartar_respaldo,
    _directorio_respaldos,
    _listar_respaldos,
    _purgar_respaldos,
    _registrar_auditoria_backup,
    _ruta_db_archivo,
    _ultimo_respaldo_reciente,
    _verificar_base_sqlite,
    respaldar_al_iniciar,
)

__all__ = [
    "HORAS_RESPALDO_AUTOMATICO",
    "LOGGER",
    "_archivos_respaldo",
    "_base_bloqueada",
    "_copiar_base_sqlite",
    "_crear_respaldo",
    "_descartar_respaldo",
    "_directorio_respaldos",
    "_listar_respaldos",
    "_purgar_respaldos",
    "_registrar_auditoria_backup",
    "_ruta_db_archivo",
    "_ultimo_respaldo_reciente",
    "_verificar_base_sqlite",
    "backups",
    "crear_backup",
    "respaldar_al_iniciar",
    "restaurar_backup",
]


def _validar_origen(nombre: str) -> tuple[str | None, str]:
    """Valida el nombre de un respaldo y devuelve su ruta.

    Args:
        nombre: Nombre del archivo de respaldo.

    Returns:
        tuple: Ruta del respaldo y mensaje de error, si corresponde.
    """
    if not (nombre.startswith("backup_") and nombre.endswith(".db")):
        return None, "Nombre de respaldo inválido."
    origen = os.path.join(_directorio_respaldos(), nombre)
    if not os.path.isfile(origen):
        return None, "El respaldo no existe."
    return origen, ""


def _base_activa() -> tuple[str | None, str]:
    """Obtiene la ruta de la base activa si es un archivo SQLite.

    Returns:
        tuple: Ruta de la base y mensaje de error, si corresponde.
    """
    uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if not uri.startswith("sqlite:///") or ":memory:" in uri:
        return None, "La base activa no es un archivo SQLite."
    destino = uri.replace("sqlite:///", "", 1)
    if not os.path.exists(destino):
        return None, "No se encontró la base activa."
    return destino, ""


def _revertir_restauracion(
    nombre: str,
    respaldo_seguridad: str,
    destino: str,
) -> str:
    """Intenta recuperar el estado anterior tras una copia dañada.

    Args:
        nombre: Nombre del respaldo original.
        respaldo_seguridad: Ruta del respaldo de seguridad.
        destino: Ruta de la base activa.

    Returns:
        str: Mensaje de error para el usuario.
    """
    ok, error = _copiar_base_sqlite(respaldo_seguridad, destino)
    if not ok:
        return (
            "La restauración dejó la base dañada y no se pudo recuperar "
            f"el estado anterior: {error}"
        )
    _registrar_auditoria_backup(
        "restaurar_fallido",
        nombre,
        "Integridad inválida; se recuperó el respaldo previo",
    )
    return (
        "El respaldo no pasó la verificación de integridad. "
        "Se recuperó el estado anterior."
    )


def _restaurar_respaldo(nombre: str) -> tuple[bool, str]:
    """Restaura un respaldo sobre la base activa.

    Antes de restaurar se crea un respaldo del estado actual. La copia se
    hace con la API de backup de SQLite para no corromper la base abierta.

    Args:
        nombre: Nombre del archivo de respaldo.

    Returns:
        tuple: (ok, mensaje).
    """
    nombre = os.path.basename(nombre)
    origen, error = _validar_origen(nombre)
    if not origen:
        return (False, error)
    destino, error = _base_activa()
    if not destino:
        return (False, error)
    if not _verificar_base_sqlite(origen):
        return (False, "El respaldo está dañado y no se puede restaurar.")
    respaldoSeguridad = _crear_respaldo("antes_de_restaurar", proteger=origen)
    if not respaldoSeguridad:
        return (
            False,
            "No se pudo crear el respaldo de seguridad del estado actual. "
            "La restauración se canceló.",
        )
    ok, error = _copiar_base_sqlite(origen, destino)
    if not ok:
        return (False, f"No se pudo restaurar el respaldo: {error}")
    if not _verificar_base_sqlite(destino):
        return (
            False,
            _revertir_restauracion(nombre, respaldoSeguridad, destino),
        )
    db.session.remove()
    rutaEngine = getattr(db.engine.url, "database", None)
    if rutaEngine and os.path.abspath(rutaEngine) == os.path.abspath(destino):
        db.engine.dispose()
    _registrar_auditoria_backup(
        "restaurar", nombre, f"Base restaurada en {destino}"
    )
    return (True, f"Respaldo '{nombre}' restaurado correctamente.")


@bp.route("/backups")
def backups() -> ResponseReturnValue:
    """Lista los respaldos y la auditoria de respaldos.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    auditoria = (
        AuditoriaBackup.query.order_by(AuditoriaBackup.fecha.desc())
        .limit(RESPALDOS_A_MOSTRAR)
        .all()
    )
    return render_template(
        "admin/backups.html", respaldos=_listar_respaldos(), auditoria=auditoria
    )


@bp.route("/backups/crear", methods=["POST"])
def crear_backup() -> ResponseReturnValue:
    """Crea un respaldo manual con confirmacion.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    if request.form.get("confirmar") != "si":
        flash("Debes confirmar la creación del respaldo.", "error")
        return redirect(url_for("main.backups"))
    destino = _crear_respaldo(
        "manual", accion="crear", detalle="Respaldo manual solicitado"
    )
    if destino:
        flash("Respaldo creado correctamente.", "success")
    else:
        flash("No se pudo crear el respaldo.", "error")
    return redirect(url_for("main.backups"))


@bp.route("/backups/<nombre>/restaurar", methods=["POST"])
def restaurar_backup(nombre: str) -> ResponseReturnValue:
    """Restaura un respaldo despues de confirmar.

    Args:
        nombre: Nombre del archivo de respaldo.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    if request.form.get("confirmar") != "si":
        flash("Debes confirmar la restauración.", "error")
        return redirect(url_for("main.backups"))
    ok, mensaje = _restaurar_respaldo(nombre)
    flash(mensaje, "success" if ok else "error")
    return redirect(url_for("main.backups"))
