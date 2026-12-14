"""Exportacion CSV de asignaciones."""

from __future__ import annotations

import csv
import io
from typing import Any

from flask import Response
from flask.typing import ResponseReturnValue
from sqlalchemy.orm import selectinload

from core.blueprint import bp
from data.modelos import DIAS_SEMANA, Asignacion, Aula, Materia
from modulos.academico.academia import _materias_por_ids


def _texto_materia_csv(
    asignacion: Asignacion,
    materias: dict[int, Materia],
) -> str:
    """Compone el texto de materia o evento de una fila CSV.

    Args:
        asignacion: Asignacion exportada.
        materias: Materias indexadas por ID.

    Returns:
        str: Texto de materia o evento.
    """
    materia = (
        materias.get(asignacion.idMateria) if asignacion.idMateria else None
    )
    if materia:
        return f"{asignacion.materia_codigo} - {materia.nombre}"
    return asignacion.materia_codigo or asignacion.evento_codigo or ""


def _aula_csv(asignacion: Asignacion) -> str:
    """Obtiene el nombre del aula para el CSV.

    Args:
        asignacion: Asignacion exportada.

    Returns:
        str: Nombre del aula o cadena vacia.
    """
    return asignacion.aula.nombre if asignacion.aula else ""


def _locacion_csv(asignacion: Asignacion) -> str:
    """Obtiene el nombre de la locacion para el CSV.

    Args:
        asignacion: Asignacion exportada.

    Returns:
        str: Nombre de la locacion o cadena vacia.
    """
    if asignacion.aula and asignacion.aula.locacion:
        return asignacion.aula.locacion.nombre
    return ""


def _fila_csv(
    asignacion: Asignacion,
    materias: dict[int, Materia],
) -> list[Any]:
    """Arma una fila del CSV de asignaciones.

    Args:
        asignacion: Asignacion exportada.
        materias: Materias indexadas por ID.

    Returns:
        list: Valores de la fila.
    """
    return [
        asignacion.id_asignacion,
        _aula_csv(asignacion),
        _locacion_csv(asignacion),
        asignacion.tipo_uso,
        _texto_materia_csv(asignacion, materias),
        asignacion.docente_responsable or "",
        DIAS_SEMANA.get(asignacion.dia_semana, ""),
        asignacion.hora_inicio,
        asignacion.hora_fin,
        asignacion.fecha_inicio,
        asignacion.fecha_fin,
        asignacion.cantidad_asistentes,
        "Sí" if asignacion.prioridad_secretaria else "No",
        "Sí" if asignacion.virtualizada else "No",
    ]


@bp.route("/exportar/csv")
def exportar_csv() -> ResponseReturnValue:
    """Exporta todas las asignaciones en formato CSV.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    asignaciones = Asignacion.query.options(
        selectinload(Asignacion.aula).selectinload(Aula.locacion)
    ).all()
    idsMaterias = {a.idMateria for a in asignaciones if a.idMateria}
    materias = _materias_por_ids(idsMaterias)
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(
        [
            "ID",
            "Aula",
            "Locacion",
            "Tipo",
            "Materia/Evento",
            "Docente",
            "Día",
            "Hora Inicio",
            "Hora Fin",
            "Fecha Inicio",
            "Fecha Fin",
            "Asistentes",
            "Prioridad Secretaria",
            "Virtualizada",
        ]
    )
    for asignacion in asignaciones:
        writer.writerow(_fila_csv(asignacion, materias))
    return Response(
        output.getvalue().encode("utf-8-sig"),
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=asignaciones.csv"
        },
    )
