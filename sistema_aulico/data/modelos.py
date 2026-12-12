"""Modelos de base de datos del Sistema de Gestion Aulica."""

from __future__ import annotations

from data.modelos_academicos import (
    Carrera,
    DictadoMateria,
    DisponibilidadDocente,
    Docente,
    DocenteHorarioPreferido,
    Materia,
    Periodo,
    docente_aula_preferida,
    docente_carrera,
    docente_materia,
    materia_auxiliar,
)
from data.modelos_admin import (
    AuditoriaBackup,
    Reporte,
)
from data.modelos_base import (
    DIAS_SEMANA,
    ESPERA_SQLITE_MS,
    configurar_sqlite,
    db,
)
from data.modelos_espacios import (
    Aula,
    AulaEquipamiento,
    Equipamiento,
    HorarioLocacion,
    Locacion,
)
from data.modelos_programacion import (
    Asignacion,
    AsignacionEquipamientoRequerido,
    ExcepcionAsignacion,
)

__all__ = [
    "DIAS_SEMANA",
    "ESPERA_SQLITE_MS",
    "configurar_sqlite",
    "db",
    "Locacion",
    "HorarioLocacion",
    "Equipamiento",
    "AulaEquipamiento",
    "Aula",
    "Asignacion",
    "ExcepcionAsignacion",
    "AsignacionEquipamientoRequerido",
    "Carrera",
    "Materia",
    "DictadoMateria",
    "Periodo",
    "docente_materia",
    "materia_auxiliar",
    "docente_carrera",
    "docente_aula_preferida",
    "Docente",
    "DisponibilidadDocente",
    "DocenteHorarioPreferido",
    "AuditoriaBackup",
    "Reporte",
]
