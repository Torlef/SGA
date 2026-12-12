"""Sugerencia de horarios alternativos para una asignacion."""

from __future__ import annotations

from core.utilidades import hora_a_minutos
from data.modelos import (
    Asignacion,
    Aula,
    DisponibilidadDocente,
    HorarioLocacion,
    db,
)
from modulos.programacion.reglas.aulas import _ids_incompatibles
from modulos.programacion.reglas.tiempo import (
    _minutos_a_hora,
    _recurrencias_se_superponen,
    horarios_se_superponen,
)

INTERVALO_SUGERENCIA_MINUTOS = 30


def _duracion_asignacion(asignacion: Asignacion) -> int:
    """Calcula la duracion de una asignacion en minutos.

    Args:
        asignacion: Asignacion a medir.

    Returns:
        int: Duracion en minutos; puede ser cero o negativa si es invalida.
    """
    return hora_a_minutos(asignacion.hora_fin) - hora_a_minutos(
        asignacion.hora_inicio
    )


def _horario_de_aula(
    aula: Aula,
    dia_semana: int,
) -> HorarioLocacion | None:
    """Obtiene el horario de apertura de la locacion de un aula.

    Args:
        aula: Aula a consultar.
        dia_semana: Dia de la semana (1 a 7).

    Returns:
        HorarioLocacion | None: Horario del dia, o ``None`` si no existe.
    """
    return HorarioLocacion.query.filter_by(
        id_locacion=aula.id_locacion,
        dia_semana=dia_semana,
    ).first()


def _ocupadas_en_aula(
    asignacion: Asignacion,
    aula: Aula,
) -> list[Asignacion]:
    """Lista las clases que ocupan el aula o sus combinaciones.

    Args:
        asignacion: Asignacion que se quiere mover.
        aula: Aula de la asignacion.

    Returns:
        list: Asignaciones superpuestas en aulas incompatibles.
    """
    return [
        otra
        for otra in Asignacion.query.filter(
            Asignacion.id_aula.in_(_ids_incompatibles(aula)),
            Asignacion.dia_semana == asignacion.dia_semana,
            Asignacion.virtualizada.is_(False),
            Asignacion.id_asignacion != asignacion.id_asignacion,
        ).all()
        if _recurrencias_se_superponen(
            asignacion.fecha_inicio,
            asignacion.fecha_fin,
            asignacion.dia_semana,
            asignacion.frecuencia_semanas or 1,
            otra.fecha_inicio,
            otra.fecha_fin,
            otra.dia_semana,
            otra.frecuencia_semanas or 1,
        )
    ]


def _ocupacion_docente(
    asignacion: Asignacion,
) -> tuple[list[Asignacion], list[DisponibilidadDocente]]:
    """Obtiene las clases y franjas del docente de una asignacion.

    Args:
        asignacion: Asignacion a analizar.

    Returns:
        tuple: Otras clases superpuestas y franjas del dia.
    """
    if not asignacion.id_docente:
        return [], []
    otras = [
        otra
        for otra in Asignacion.query.filter(
            Asignacion.id_docente == asignacion.id_docente,
            Asignacion.dia_semana == asignacion.dia_semana,
            Asignacion.id_asignacion != asignacion.id_asignacion,
        ).all()
        if _recurrencias_se_superponen(
            asignacion.fecha_inicio,
            asignacion.fecha_fin,
            asignacion.dia_semana,
            asignacion.frecuencia_semanas or 1,
            otra.fecha_inicio,
            otra.fecha_fin,
            otra.dia_semana,
            otra.frecuencia_semanas or 1,
        )
    ]
    franjas = []
    if asignacion.docente and asignacion.docente.disponibilidades:
        franjas = [
            franja
            for franja in asignacion.docente.disponibilidades
            if franja.dia_semana == asignacion.dia_semana
        ]
    return otras, franjas


def _choca_con(
    otras: list[Asignacion],
    hora_inicio: str,
    hora_fin: str,
) -> bool:
    """Indica si un rango choca con alguna de las asignaciones.

    Args:
        otras: Asignaciones a comparar.
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).

    Returns:
        bool: ``True`` si hay superposicion.
    """
    return any(
        horarios_se_superponen(
            hora_inicio,
            hora_fin,
            otra.hora_inicio,
            otra.hora_fin,
        )
        for otra in otras
    )


def _en_franjas(
    inicio: int,
    duracion: int,
    franjas: list[DisponibilidadDocente],
) -> bool:
    """Indica si el horario entra en alguna franja docente.

    Args:
        inicio: Minutos de inicio desde medianoche.
        duracion: Duracion de la clase en minutos.
        franjas: Franjas de disponibilidad del dia.

    Returns:
        bool: ``True`` si el horario cabe en una franja.
    """
    return any(
        hora_a_minutos(franja.hora_inicio) <= inicio
        and inicio + duracion <= hora_a_minutos(franja.hora_fin)
        for franja in franjas
    )


def _sugerencia_valida(
    inicio: int,
    duracion: int,
    asignacion: Asignacion,
    ocupadas: list[Asignacion],
    otras_docente: list[Asignacion],
    franjas: list[DisponibilidadDocente],
) -> bool:
    """Verifica si un horario sugerido esta libre.

    Args:
        inicio: Minutos de inicio desde medianoche.
        duracion: Duracion de la clase en minutos.
        asignacion: Asignacion original.
        ocupadas: Clases que ocupan el aula.
        otras_docente: Otras clases del docente.
        franjas: Franjas de disponibilidad del docente.

    Returns:
        bool: ``True`` si el horario puede sugerirse.
    """
    horaInicio = _minutos_a_hora(inicio)
    horaFin = _minutos_a_hora(inicio + duracion)
    if horaInicio == asignacion.hora_inicio and horaFin == asignacion.hora_fin:
        return False
    if _choca_con(ocupadas, horaInicio, horaFin):
        return False
    if _choca_con(otras_docente, horaInicio, horaFin):
        return False
    if franjas:
        return _en_franjas(inicio, duracion, franjas)
    return True


def sugerir_horarios(idAsignacion: int) -> list[dict[str, str]]:
    """Sugiere horarios libres conservando la duracion de la clase.

    Recorre la ventana de apertura de la locacion en intervalos de 30
    minutos y devuelve solo los horarios en los que el aula esta libre,
    dentro de las mismas fechas de la asignacion.

    Args:
        idAsignacion: ID de la asignacion a reubicar.

    Returns:
        list: Diccionarios con ``"hora_inicio"`` y ``"hora_fin"``.
    """
    asignacion = db.session.get(Asignacion, idAsignacion)
    if not asignacion or asignacion.id_aula is None:
        return []

    duracion = _duracion_asignacion(asignacion)
    if duracion <= 0:
        return []

    aula = db.session.get(Aula, asignacion.id_aula)
    if not aula:
        return []

    horario = _horario_de_aula(aula, asignacion.dia_semana)
    if not horario:
        return []

    inicioLocacion = hora_a_minutos(horario.hora_apertura)
    finLocacion = hora_a_minutos(horario.hora_cierre)
    ocupadas = _ocupadas_en_aula(asignacion, aula)
    otrasDocente, franjas = _ocupacion_docente(asignacion)

    sugeridos = []
    for inicio in range(
        inicioLocacion,
        finLocacion - duracion + 1,
        INTERVALO_SUGERENCIA_MINUTOS,
    ):
        if not _sugerencia_valida(
            inicio,
            duracion,
            asignacion,
            ocupadas,
            otrasDocente,
            franjas,
        ):
            continue
        sugeridos.append(
            {
                "hora_inicio": _minutos_a_hora(inicio),
                "hora_fin": _minutos_a_hora(inicio + duracion),
            }
        )

    return sugeridos
