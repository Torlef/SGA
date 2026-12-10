"""Registro de los modulos de rutas del Sistema de Gestion Aulica."""

from core.blueprint import bp
from modulos.academico import academia, docentes, periodos
from modulos.admin import errores, panel, respaldos, salud
from modulos.autenticacion import rutas as autenticacion_rutas
from modulos.espacios import aulas, locaciones
from modulos.programacion import (
    api_sugerencias,
    asignaciones,
    calendario,
    conflictos,
    diagnostico,
    excepciones,
    exportacion,
    importacion,
    listado,
    masivas,
    sesiones,
)
from modulos.reportes import rutas as reportes_rutas

__all__ = [
    "academia",
    "api_sugerencias",
    "asignaciones",
    "aulas",
    "autenticacion_rutas",
    "bp",
    "calendario",
    "conflictos",
    "diagnostico",
    "docentes",
    "errores",
    "excepciones",
    "exportacion",
    "importacion",
    "listado",
    "locaciones",
    "masivas",
    "panel",
    "periodos",
    "reportes_rutas",
    "respaldos",
    "salud",
    "sesiones",
]
