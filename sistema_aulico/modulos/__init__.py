"""Registro de los modulos de rutas del Sistema de Gestion Aulica."""

from core.blueprint import bp
from core.seguridad import registrar_csrf
from core.utilidades import registrar_contexto_plantillas
from modulos.academico import academia, dictados, docentes, periodos
from modulos.admin import ayuda, errores, panel, respaldos, salud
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

registrar_csrf()
registrar_contexto_plantillas()

__all__ = [
    "academia",
    "api_sugerencias",
    "asignaciones",
    "aulas",
    "ayuda",
    "bp",
    "calendario",
    "conflictos",
    "diagnostico",
    "dictados",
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
