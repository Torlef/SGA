"""Reglas temporales y de recurrencia de las asignaciones."""

from __future__ import annotations

from datetime import date, timedelta

from core.constantes import MINUTOS_POR_HORA
from core.utilidades import hora_a_minutos
from data.modelos import Asignacion, ExcepcionAsignacion


def _minutos_a_hora(minutos: int) -> str:
    """Convierte minutos desde medianoche a una hora en formato HH:MM.

    Args:
        minutos: Cantidad de minutos desde medianoche.

    Returns:
        str: Hora en formato HH:MM.
    """
    return (
        f"{minutos // MINUTOS_POR_HORA:02d}:"
        f"{minutos % MINUTOS_POR_HORA:02d}"
    )


def _fechas_se_superponen(
    inicio1: date | None,
    fin1: date | None,
    inicio2: date | None,
    fin2: date | None,
) -> bool:
    """Indica si dos rangos de fechas se superponen.

    Si falta alguna fecha, se considera que los rangos pueden superponerse
    y la comparacion queda a cargo de las horas.

    Args:
        inicio1: Fecha de inicio del primer rango.
        fin1: Fecha de fin del primer rango.
        inicio2: Fecha de inicio del segundo rango.
        fin2: Fecha de fin del segundo rango.

    Returns:
        bool: ``True`` si los rangos comparten al menos un dia.
    """
    if not (inicio1 and fin1 and inicio2 and fin2):
        return True
    return inicio1 <= fin2 and inicio2 <= fin1


def _ocurrencias_semanales(
    fecha_inicio: date | None,
    fecha_fin: date | None,
    dia_semana: int,
    frecuencia_semanas: int,
) -> set[date] | None:
    """Genera las fechas en las que se dicta una clase.

    Args:
        fecha_inicio: Inicio del rango.
        fecha_fin: Fin del rango.
        dia_semana: Dia de la semana (1 a 7).
        frecuencia_semanas: Cada cuantas semanas se repite.

    Returns:
        set | None: Fechas de la clase, o None si faltan datos.
    """
    if not (fecha_inicio and fecha_fin):
        return None
    fecha = fecha_inicio + timedelta(
        days=(dia_semana - fecha_inicio.weekday() - 1) % 7
    )
    frecuencia = max(frecuencia_semanas or 1, 1)
    fechas = set()
    while fecha <= fecha_fin:
        fechas.add(fecha)
        fecha += timedelta(days=7 * frecuencia)
    return fechas


def _recurrencias_se_superponen(
    inicio1: date | None,
    fin1: date | None,
    dia1: int,
    frecuencia1: int,
    inicio2: date | None,
    fin2: date | None,
    dia2: int,
    frecuencia2: int,
) -> bool:
    """Indica si dos clases comparten al menos una fecha.

    Args:
        inicio1: Inicio de la primera clase.
        fin1: Fin de la primera clase.
        dia1: Dia de la primera clase.
        frecuencia1: Frecuencia de la primera clase.
        inicio2: Inicio de la segunda clase.
        fin2: Fin de la segunda clase.
        dia2: Dia de la segunda clase.
        frecuencia2: Frecuencia de la segunda clase.

    Returns:
        bool: True si comparten alguna fecha.
    """
    if dia1 != dia2:
        return False
    fechas1 = _ocurrencias_semanales(inicio1, fin1, dia1, frecuencia1)
    fechas2 = _ocurrencias_semanales(inicio2, fin2, dia2, frecuencia2)
    if fechas1 is None or fechas2 is None:
        return _fechas_se_superponen(inicio1, fin1, inicio2, fin2)
    return bool(fechas1 & fechas2)


def _ocurrencia_efectiva(
    asignacion: Asignacion,
    fecha: date,
) -> dict[str, object] | None:
    """Obtiene el aula y horario efectivos de una ocurrencia.

    Args:
        asignacion: Asignacion recurrente.
        fecha: Fecha de la ocurrencia.

    Returns:
        dict | None: Aula y horario efectivos, o ``None`` si se cancela.
    """
    excepcion = ExcepcionAsignacion.query.filter_by(
        id_asignacion=asignacion.id_asignacion,
        fecha=fecha,
    ).first()
    if not excepcion:
        return {
            "id_aula": asignacion.id_aula,
            "hora_inicio": asignacion.hora_inicio,
            "hora_fin": asignacion.hora_fin,
        }
    if excepcion.tipo == "cancelada":
        return None
    return {
        "id_aula": excepcion.id_aula or asignacion.id_aula,
        "hora_inicio": excepcion.hora_inicio or asignacion.hora_inicio,
        "hora_fin": excepcion.hora_fin or asignacion.hora_fin,
    }


def _fechas_compartidas(
    asignacion_a: Asignacion,
    asignacion_b: Asignacion,
) -> set[date] | None:
    """Obtiene las fechas en que dos asignaciones coinciden.

    Args:
        asignacion_a: Primera asignacion.
        asignacion_b: Segunda asignacion.

    Returns:
        set | None: Fechas compartidas, o ``None`` si faltan datos.
    """
    fechas_a = _ocurrencias_semanales(
        asignacion_a.fecha_inicio,
        asignacion_a.fecha_fin,
        asignacion_a.dia_semana,
        asignacion_a.frecuencia_semanas or 1,
    )
    fechas_b = _ocurrencias_semanales(
        asignacion_b.fecha_inicio,
        asignacion_b.fecha_fin,
        asignacion_b.dia_semana,
        asignacion_b.frecuencia_semanas or 1,
    )
    if fechas_a is None or fechas_b is None:
        return None
    return fechas_a & fechas_b


def _ocurrencias_siguen_chocando(
    ocurrencia_a: dict[str, object] | None,
    ocurrencia_b: dict[str, object] | None,
    tipo: str,
) -> bool:
    """Indica si dos ocurrencias efectivas siguen en conflicto.

    Args:
        ocurrencia_a: Aula y horario efectivos de la primera.
        ocurrencia_b: Aula y horario efectivos de la segunda.
        tipo: ``aula`` o ``docente``.

    Returns:
        bool: ``True`` si el conflicto persiste en esa fecha.
    """
    if ocurrencia_a is None or ocurrencia_b is None:
        return False
    if not horarios_se_superponen(
        ocurrencia_a["hora_inicio"],
        ocurrencia_a["hora_fin"],
        ocurrencia_b["hora_inicio"],
        ocurrencia_b["hora_fin"],
    ):
        return False
    if tipo == "docente":
        return True
    return ocurrencia_a["id_aula"] == ocurrencia_b["id_aula"]


def _excepcion_resuelve(
    asignacion_a: Asignacion,
    asignacion_b: Asignacion,
    tipo: str,
) -> bool:
    """Indica si las excepciones eliminan un conflicto entre dos clases.

    Args:
        asignacion_a: Primera asignacion.
        asignacion_b: Segunda asignacion.
        tipo: ``aula`` o ``docente``.

    Returns:
        bool: ``True`` si todas las ocurrencias compartidas quedan resueltas.
    """
    compartidas = _fechas_compartidas(asignacion_a, asignacion_b)
    if not compartidas:
        return False
    for fecha in compartidas:
        if _ocurrencias_siguen_chocando(
            _ocurrencia_efectiva(asignacion_a, fecha),
            _ocurrencia_efectiva(asignacion_b, fecha),
            tipo,
        ):
            return False
    return True


def horarios_se_superponen(
    inicio1: str,
    fin1: str,
    inicio2: str,
    fin2: str,
) -> bool:
    """Verifica si dos rangos horarios se superponen.

    Args:
        inicio1: Hora de inicio del primer rango (HH:MM).
        fin1: Hora de fin del primer rango (HH:MM).
        inicio2: Hora de inicio del segundo rango (HH:MM).
        fin2: Hora de fin del segundo rango (HH:MM).

    Returns:
        bool: ``True`` si los rangos se superponen, ``False`` en caso
            contrario.
    """
    i1, f1 = hora_a_minutos(inicio1), hora_a_minutos(fin1)
    i2, f2 = hora_a_minutos(inicio2), hora_a_minutos(fin2)
    return i1 < f2 and i2 < f1
