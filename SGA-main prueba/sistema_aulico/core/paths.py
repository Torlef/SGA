"""Resolucion de rutas de la aplicacion.

Centraliza las rutas base y de datos para que funcionen igual en ejecucion
normal y en un ejecutable empaquetado con PyInstaller.
"""

from __future__ import annotations

import os
import sys


def get_base_path() -> str:
    """Retorna el path base de los recursos de la aplicacion.

    Returns:
        str: Directorio del bundle cuando esta empaquetada, o el directorio
            del codigo fuente en ejecucion normal.
    """
    if getattr(sys, "frozen", False):
        return sys._MEIPASS
    return os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))


def get_data_path() -> str:
    """Retorna el path escribible para la base de datos y los reportes.

    Returns:
        str: Directorio del ejecutable cuando esta empaquetada, o el
            directorio del codigo fuente en ejecucion normal.
    """
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
