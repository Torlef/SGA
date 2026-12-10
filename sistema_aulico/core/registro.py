"""Configuracion centralizada del registro de eventos del SGA."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler

NOMBRE_LOGGER = "sga"
NOMBRE_ARCHIVO_LOG = "sga.log"
TAMANO_MAXIMO_LOG = 1_000_000
LOGS_A_CONSERVAR = 3
FORMATO_LOG = "%(asctime)s %(levelname)s %(name)s: %(message)s"
NIVEL_LOG_PREDETERMINADO = logging.INFO
NIVELES_LOG = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
}


def _nivel_configurado() -> int:
    """Obtiene el nivel de log configurado por entorno.

    Returns:
        int: Nivel de logging valido.
    """
    nombre = os.environ.get("SGA_LOG_LEVEL", "").strip().upper()
    return NIVELES_LOG.get(nombre, NIVEL_LOG_PREDETERMINADO)


def configurar_logging(directorio: str) -> logging.Logger:
    """Configura el logger con archivo rotativo y salida por consola.

    Args:
        directorio: Directorio donde se escribe ``sga.log``.

    Returns:
        logging.Logger: Logger configurado de la aplicacion.
    """
    nivel = _nivel_configurado()
    logger = logging.getLogger(NOMBRE_LOGGER)
    logger.setLevel(nivel)
    logger.propagate = False

    for manejador in list(logger.handlers):
        logger.removeHandler(manejador)
        manejador.close()

    formato = logging.Formatter(FORMATO_LOG)
    os.makedirs(directorio, exist_ok=True)
    rutaLog = os.path.join(directorio, NOMBRE_ARCHIVO_LOG)
    archivo = RotatingFileHandler(
        rutaLog,
        maxBytes=TAMANO_MAXIMO_LOG,
        backupCount=LOGS_A_CONSERVAR,
        encoding="utf-8",
    )
    archivo.setFormatter(formato)
    archivo.setLevel(nivel)

    consola = logging.StreamHandler()
    consola.setFormatter(formato)
    consola.setLevel(nivel)

    logger.addHandler(archivo)
    logger.addHandler(consola)
    return logger


def obtener_logger() -> logging.Logger:
    """Retorna el logger compartido de la aplicacion.

    Returns:
        logging.Logger: Logger del SGA.
    """
    return logging.getLogger(NOMBRE_LOGGER)
