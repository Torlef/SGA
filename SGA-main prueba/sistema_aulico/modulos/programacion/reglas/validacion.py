"""Validacion integral de asignaciones."""

from __future__ import annotations

from datetime import date
from typing import Any

from modulos.programacion.reglas.aulas import (
    verificar_capacidad,
    verificar_disponibilidad,
    verificar_equipamiento,
    verificar_horario_locacion,
    verificar_posgrado,
)
from modulos.programacion.reglas.docentes import (
    verificar_disponibilidad_docente,
    verificar_horario_docente,
)


def _errores_aula(
    id_aula: int,
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    excluir_id: int | None,
    fecha_inicio: date | None,
    fecha_fin: date | None,
    frecuencia_semanas: int = 1,
) -> list[str]:
    """Valida la disponibilidad fisica del aula.

    Args:
        id_aula: ID del aula asignada.
        dia_semana: Dia de la semana (1 a 7).
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).
        excluir_id: ID de asignacion a excluir (para edicion).
        fecha_inicio: Inicio del rango de fechas.
        fecha_fin: Fin del rango de fechas.
        frecuencia_semanas: Cada cuantas semanas se repite la clase.

    Returns:
        list: Mensajes de error bloqueantes.
    """
    errores = []
    disponibilidad = verificar_disponibilidad(
        id_aula,
        dia_semana,
        hora_inicio,
        hora_fin,
        excluir_id,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        frecuencia_semanas=frecuencia_semanas,
    )
    if not disponibilidad["ok"]:
        errores.append(disponibilidad["mensaje"])
    horario = verificar_horario_locacion(
        id_aula, dia_semana, hora_inicio, hora_fin
    )
    if not horario["ok"]:
        errores.append(horario["mensaje"])
    return errores


def _errores_docente(
    id_docente: int | None,
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    excluir_id: int | None,
    fecha_inicio: date | None,
    fecha_fin: date | None,
    frecuencia_semanas: int = 1,
) -> tuple[list[str], list[str]]:
    """Valida la disponibilidad del docente.

    Args:
        id_docente: ID del docente a cargo, si corresponde.
        dia_semana: Dia de la semana (1 a 7).
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).
        excluir_id: ID de asignacion a excluir (para edicion).
        fecha_inicio: Inicio del rango de fechas.
        fecha_fin: Fin del rango de fechas.
        frecuencia_semanas: Cada cuantas semanas se repite la clase.

    Returns:
        tuple: Errores bloqueantes y advertencias no bloqueantes.
    """
    errores = []
    advertencias = []
    disponibilidad = verificar_disponibilidad_docente(
        id_docente,
        dia_semana,
        hora_inicio,
        hora_fin,
        excluir_id=excluir_id,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        frecuencia_semanas=frecuencia_semanas,
    )
    if not disponibilidad["ok"]:
        errores.append(disponibilidad["mensaje"])
    horario = verificar_horario_docente(
        id_docente, dia_semana, hora_inicio, hora_fin
    )
    if horario.get("advertencia"):
        advertencias.append(horario["mensaje"])
    return errores, advertencias


def _advertencias_aula(
    id_aula: int,
    cantidad_asistentes: int,
    equipamientos_requeridos: list[dict[str, Any]] | None,
    tipo_uso: str,
) -> list[str]:
    """Reune las advertencias fisicas del aula.

    Args:
        id_aula: ID del aula asignada.
        cantidad_asistentes: Cantidad de asistentes esperados.
        equipamientos_requeridos: Equipamiento necesario, si corresponde.
        tipo_uso: Tipo de uso (``"grado"``, ``"posgrado"``, ``"evento"``).

    Returns:
        list: Mensajes de advertencia no bloqueantes.
    """
    advertencias = []
    capacidad = verificar_capacidad(id_aula, cantidad_asistentes)
    if capacidad.get("advertencia"):
        advertencias.append(capacidad["mensaje"])
    if equipamientos_requeridos:
        equipamiento = verificar_equipamiento(id_aula, equipamientos_requeridos)
        if equipamiento.get("advertencia"):
            advertencias.append(equipamiento["mensaje"])
    posgrado = verificar_posgrado(id_aula, tipo_uso)
    if posgrado.get("advertencia"):
        advertencias.append(posgrado["mensaje"])
    return advertencias


def _resultado_validacion(
    errores: list[str],
    advertencias: list[str],
) -> dict[str, Any]:
    """Arma el resultado de una validacion de asignacion.

    Args:
        errores: Mensajes bloqueantes.
        advertencias: Mensajes no bloqueantes.

    Returns:
        dict: Resultado con ``"valido"``, ``"errores"`` y
            ``"advertencias"``.
    """
    return {
        "valido": len(errores) == 0,
        "errores": errores,
        "advertencias": advertencias,
    }


def validar_asignacion(
    id_aula: int,
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    cantidad_asistentes: int,
    equipamientos_requeridos: list[dict[str, Any]] | None = None,
    excluir_id: int | None = None,
    tipo_uso: str = "grado",
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
    id_docente: int | None = None,
    omitir_aula: bool = False,
    frecuencia_semanas: int = 1,
) -> dict[str, Any]:
    """Ejecuta todas las validaciones del SRS para una asignacion.

    Retorna un diccionario con errores (bloquean) y advertencias (no
    bloquean). ``omitir_aula=True`` se usa para clases virtuales que no
    ocupan el aula.

    Args:
        id_aula: ID del aula asignada.
        dia_semana: Dia de la semana (1 a 7).
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).
        cantidad_asistentes: Cantidad de asistentes esperados.
        equipamientos_requeridos: Equipamiento necesario, si corresponde.
        excluir_id: ID de asignacion a excluir (para edicion).
        tipo_uso: Tipo de uso (``"grado"``, ``"posgrado"``, ``"evento"``).
        fecha_inicio: Inicio del rango de fechas.
        fecha_fin: Fin del rango de fechas.
        id_docente: ID del docente a cargo, si corresponde.
        omitir_aula: Omite las validaciones fisicas del aula.
        frecuencia_semanas: Cada cuantas semanas se repite la clase.

    Returns:
        dict: ``{"valido": bool, "errores": list, "advertencias": list}``.
    """
    errores: list[str] = []
    advertencias: list[str] = []

    if not omitir_aula:
        errores.extend(
            _errores_aula(
                id_aula,
                dia_semana,
                hora_inicio,
                hora_fin,
                excluir_id,
                fecha_inicio,
                fecha_fin,
                frecuencia_semanas,
            )
        )

    erroresDocente, advertenciasDocente = _errores_docente(
        id_docente,
        dia_semana,
        hora_inicio,
        hora_fin,
        excluir_id,
        fecha_inicio,
        fecha_fin,
        frecuencia_semanas,
    )
    errores.extend(erroresDocente)
    advertencias.extend(advertenciasDocente)

    if omitir_aula:
        return _resultado_validacion(errores, advertencias)

    advertencias.extend(
        _advertencias_aula(
            id_aula,
            cantidad_asistentes,
            equipamientos_requeridos,
            tipo_uso,
        )
    )
    return _resultado_validacion(errores, advertencias)
