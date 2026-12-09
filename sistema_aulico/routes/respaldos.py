"""Respaldos, restauracion y auditoria de la base SQLite del SGA."""

from __future__ import annotations

import contextlib
import os
import sqlite3
import time
from datetime import datetime
from typing import Any

from flask import (
    current_app,
    flash,
    g,
    has_request_context,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask.typing import ResponseReturnValue

from models.database import AuditoriaBackup, Usuario, db
from paths import get_data_path
from routes.comun import (
    ESPERA_BLOQUEO_BASE,
    RESPALDOS_A_CONSERVAR,
    RESPALDOS_A_MOSTRAR,
    SEGUNDOS_POR_HORA,
    bp,
)
from services.registro import obtener_logger

LOGGER = obtener_logger()
HORAS_RESPALDO_AUTOMATICO = 24


def _directorio_respaldos() -> str:
    """Retorna el directorio donde se guardan los respaldos.

    Si la base es un archivo, los respaldos quedan junto a ella. En una
    base en memoria se usa el directorio de datos de la aplicacion.

    Returns:
        str: Ruta absoluta del directorio de respaldos.
    """
    rutaDb = _ruta_db_archivo()
    base = os.path.dirname(rutaDb) if rutaDb else get_data_path()
    ruta = os.path.join(base, "backups")
    os.makedirs(ruta, exist_ok=True)
    return ruta


def _listar_respaldos() -> list[dict[str, Any]]:
    """Lista los respaldos disponibles, del mas nuevo al mas viejo.

    Returns:
        list: Respaldos con nombre, fecha y tamano.
    """
    ruta = _directorio_respaldos()
    respaldos = []
    for nombre in os.listdir(ruta):
        if not (nombre.startswith("backup_") and nombre.endswith(".db")):
            continue
        camino = os.path.join(ruta, nombre)
        if not os.path.isfile(camino):
            continue
        respaldos.append(
            {
                "nombre": nombre,
                "tamano": os.path.getsize(camino),
                "fecha": datetime.fromtimestamp(os.path.getmtime(camino)),
            }
        )
    return sorted(
        respaldos, key=lambda respaldo: respaldo["fecha"], reverse=True
    )


def _registrar_auditoria_backup(
    accion: str, archivo: str, detalle: str | None = None
) -> None:
    """Registra en la base una accion sobre respaldos.

    Args:
        accion: crear, automatico o restaurar.
        archivo: Nombre del archivo de respaldo.
        detalle: Texto adicional opcional.
    """
    usuario = None
    if has_request_context():
        usuario = getattr(g, "usuario", None)
        if not usuario and session.get("usuario_id"):
            usuario = db.session.get(Usuario, session["usuario_id"])
    registro = AuditoriaBackup(
        id_usuario=usuario.id_usuario if usuario else None,
        usuario_nombre=usuario.nombre if usuario else "sistema",
        accion=accion,
        archivo=archivo,
        detalle=detalle,
    )
    db.session.add(registro)
    db.session.commit()


def _base_bloqueada(ruta: str) -> bool:
    """Indica si otro proceso mantiene bloqueada la base.

    La API de backup de SQLite reintenta indefinidamente cuando la base
    esta bloqueada. Antes de copiar se intenta un bloqueo de escritura
    acotado para detectar ese caso y fallar rapido.

    Args:
        ruta: Ruta del archivo SQLite.

    Returns:
        bool: ``True`` si la base esta bloqueada por otro proceso.
    """
    try:
        conexion = sqlite3.connect(ruta, timeout=ESPERA_BLOQUEO_BASE)
        try:
            conexion.execute("BEGIN IMMEDIATE")
            conexion.rollback()
        finally:
            conexion.close()
    except sqlite3.Error as error:
        mensaje = str(error).lower()
        return "locked" in mensaje or "busy" in mensaje
    return False


def _copiar_base_sqlite(origen: str, destino: str) -> tuple[bool, str | None]:
    """Copia una base SQLite con la API de backup.

    Args:
        origen: Ruta de la base de origen.
        destino: Ruta de la base de destino.

    Returns:
        tuple: (ok, mensaje de error o None).
    """
    if _base_bloqueada(origen):
        return (False, "La base está bloqueada por otro proceso.")
    try:
        conexionOrigen = sqlite3.connect(origen)
        conexionDestino = sqlite3.connect(destino)
        try:
            conexionOrigen.backup(conexionDestino)
        finally:
            conexionOrigen.close()
            conexionDestino.close()
    except sqlite3.Error as error:
        return (False, str(error))
    return (True, None)


def _verificar_base_sqlite(ruta: str) -> bool:
    """Verifica la integridad de una base SQLite.

    Args:
        ruta: Ruta del archivo de base.

    Returns:
        bool: True si `PRAGMA integrity_check` devuelve "ok".
    """
    try:
        conexion = sqlite3.connect(ruta)
        try:
            resultado = conexion.execute("PRAGMA integrity_check").fetchone()
        finally:
            conexion.close()
    except sqlite3.Error:
        return False
    return bool(resultado and resultado[0] == "ok")


def _ruta_db_archivo() -> str | None:
    """Obtiene la ruta de la base SQLite si es un archivo existente.

    Returns:
        str | None: Ruta del archivo de base, o ``None`` si es memoria.
    """
    uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if not uri.startswith("sqlite:///") or ":memory:" in uri:
        return None
    ruta = uri.replace("sqlite:///", "", 1)
    if not os.path.exists(ruta):
        return None
    return ruta


def _archivos_respaldo(directorio: str) -> list[str]:
    """Lista los respaldos de un directorio ordenados por fecha.

    Args:
        directorio: Directorio donde se guardan los respaldos.

    Returns:
        list: Rutas de respaldos de mas viejo a mas nuevo.
    """
    return sorted(
        (
            os.path.join(directorio, nombre)
            for nombre in os.listdir(directorio)
            if nombre.startswith("backup_") and nombre.endswith(".db")
        ),
        key=os.path.getmtime,
    )


def _purgar_respaldos(directorio: str, proteger: str | None) -> None:
    """Elimina los respaldos mas viejos conservando el maximo configurado.

    Args:
        directorio: Directorio donde se guardan los respaldos.
        proteger: Ruta de un respaldo que no debe eliminarse.
    """
    respaldos = _archivos_respaldo(directorio)
    for viejo in respaldos[:-RESPALDOS_A_CONSERVAR]:
        if proteger and os.path.abspath(viejo) == os.path.abspath(proteger):
            continue
        with contextlib.suppress(OSError):
            os.remove(viejo)


def _descartar_respaldo(destino: str, error: str | None) -> None:
    """Informa y elimina un respaldo que no se pudo crear.

    Args:
        destino: Ruta del respaldo incompleto.
        error: Detalle del error de copia.
    """
    LOGGER.warning("[BACKUP] No se pudo crear el respaldo: %s", error)
    if os.path.exists(destino):
        with contextlib.suppress(OSError):
            os.remove(destino)


def _crear_respaldo(
    motivo: str,
    proteger: str | None = None,
    accion: str = "automatico",
    detalle: str | None = None,
) -> str | None:
    """Copia la base SQLite antes de una operacion destructiva.

    Args:
        motivo: Texto corto para identificar el respaldo.
        proteger: Ruta de un respaldo que no debe eliminarse al purgar.
        accion: Accion registrada en auditoria.
        detalle: Texto adicional para auditoria.

    Returns:
        str | None: Ruta del respaldo creado, o None si no se pudo.
    """
    rutaDb = _ruta_db_archivo()
    if not rutaDb:
        return None
    directorio = _directorio_respaldos()
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    destino = os.path.join(directorio, f"backup_{marca}_{motivo}.db")
    ok, error = _copiar_base_sqlite(rutaDb, destino)
    if not ok:
        _descartar_respaldo(destino, error)
        return None
    _purgar_respaldos(directorio, proteger)
    LOGGER.info("[BACKUP] Respaldo creado: %s", destino)
    _registrar_auditoria_backup(
        accion, os.path.basename(destino), detalle or motivo
    )
    return destino


def _ultimo_respaldo_reciente(
    horas: int = HORAS_RESPALDO_AUTOMATICO,
) -> bool:
    """Indica si existe un respaldo dentro del intervalo indicado.

    Args:
        horas: Horas de antiguedad maxima del ultimo respaldo.

    Returns:
        bool: ``True`` si el ultimo respaldo es reciente.
    """
    respaldos = _archivos_respaldo(_directorio_respaldos())
    if not respaldos:
        return False
    edad = time.time() - os.path.getmtime(respaldos[-1])
    return edad < horas * SEGUNDOS_POR_HORA


def respaldar_al_iniciar(
    horas: int = HORAS_RESPALDO_AUTOMATICO,
) -> str | None:
    """Crea un respaldo automatico si el ultimo tiene mas de horas.

    Args:
        horas: Horas de antiguedad maxima permitida.

    Returns:
        str | None: Ruta del respaldo creado, o ``None`` si no corresponde.
    """
    if _ultimo_respaldo_reciente(horas):
        return None
    return _crear_respaldo("inicio")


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
        "backups.html", respaldos=_listar_respaldos(), auditoria=auditoria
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
