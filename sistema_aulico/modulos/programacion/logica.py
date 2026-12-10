"""Capa de servicios y logica de negocio del Sistema de Gestion Aulica.

Implementa las Reglas de Negocio (RN) del SRS.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from itertools import combinations
from typing import Any

from sqlalchemy.orm import selectinload

from data.modelos import (
    DIAS_SEMANA,
    Asignacion,
    Aula,
    AulaEquipamiento,
    DisponibilidadDocente,
    Docente,
    Equipamiento,
    ExcepcionAsignacion,
    HorarioLocacion,
    db,
)

MINUTOS_POR_HORA = 60
INTERVALO_SUGERENCIA_MINUTOS = 30
UMBRAL_AULA_SUBUTILIZADA = 0.5


def hora_a_minutos(hora_str: str) -> int:
    """Convierte una hora en formato HH:MM a minutos desde medianoche.

    Args:
        hora_str: Hora en formato HH:MM (por ejemplo, ``"14:30"``).

    Returns:
        int: Cantidad de minutos desde medianoche.
    """
    horas, minutos = map(int, hora_str.split(":"))
    return horas * MINUTOS_POR_HORA + minutos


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


def _ids_incompatibles(aula: Aula) -> set[int]:
    """Retorna las aulas que no pueden usarse junto con esta.

    Incluye la propia aula, sus adyacentes si es abrible, y las aulas
    combinadas que la incluyen como adyacente.

    Args:
        aula: Instancia de Aula.

    Returns:
        set: IDs de aulas incompatibles.
    """
    ids = {aula.id_aula}

    if aula.abrible:
        for adyacente in (aula.id_aula_adyacente, aula.id_aula_adyacente2):
            if adyacente:
                ids.add(adyacente)

    padres = Aula.query.filter(
        db.or_(
            Aula.id_aula_adyacente == aula.id_aula,
            Aula.id_aula_adyacente2 == aula.id_aula,
        )
    ).all()
    for padre in padres:
        ids.add(padre.id_aula)

    return ids


def _capacidad_efectiva(aula: Aula) -> int:
    """Suma la capacidad del aula y sus adyacentes si es abrible.

    Args:
        aula: Instancia de Aula.

    Returns:
        int: Capacidad total utilizable.
    """
    total = aula.capacidad or 0
    if aula.abrible:
        for idAdyacente in (
            aula.id_aula_adyacente,
            aula.id_aula_adyacente2,
        ):
            if not idAdyacente:
                continue
            adyacente = db.session.get(Aula, idAdyacente)
            if adyacente:
                total += adyacente.capacidad or 0
    return total


def verificar_disponibilidad(
    id_aula: int,
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    excluir_id: int | None = None,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
    frecuencia_semanas: int = 1,
) -> dict[str, Any]:
    """Verifica que el aula este libre en el rango horario (RN-01).

    Solo compara asignaciones cuyas fechas tambien se superponen. Las
    aulas virtuales no ocupan disponibilidad fisica.

    Args:
        id_aula: ID del aula a verificar.
        dia_semana: Dia de la semana (1 a 7).
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).
        excluir_id: ID de asignacion a excluir (para edicion).
        fecha_inicio: Inicio del rango de fechas.
        fecha_fin: Fin del rango de fechas.
        frecuencia_semanas: Cada cuantas semanas se repite la clase.

    Returns:
        dict: ``{"ok": True}`` o ``{"ok": False, "mensaje": str}``.
    """
    if not id_aula:
        return {"ok": False, "mensaje": "Aula no encontrada."}
    aula = db.session.get(Aula, id_aula)
    if not aula:
        return {"ok": False, "mensaje": "Aula no encontrada."}

    query = Asignacion.query.filter(
        Asignacion.id_aula.in_(_ids_incompatibles(aula)),
        Asignacion.dia_semana == dia_semana,
        Asignacion.virtualizada.is_(False),
    )
    if excluir_id:
        query = query.filter(Asignacion.id_asignacion != excluir_id)

    for asig in query.all():
        if not _recurrencias_se_superponen(
            fecha_inicio,
            fecha_fin,
            dia_semana,
            frecuencia_semanas,
            asig.fecha_inicio,
            asig.fecha_fin,
            asig.dia_semana,
            asig.frecuencia_semanas or 1,
        ):
            continue
        if horarios_se_superponen(
            hora_inicio, hora_fin, asig.hora_inicio, asig.hora_fin
        ):
            nombre = asig.aula.nombre if asig.aula else "otra aula"
            return {
                "ok": False,
                "mensaje": (
                    f"El aula ya está ocupada de {asig.hora_inicio} a "
                    f"{asig.hora_fin} por "
                    f"'{asig.materia_codigo or asig.evento_codigo}' "
                    f"({nombre})."
                ),
            }
    return {"ok": True}


def verificar_horario_locacion(
    id_aula: int,
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
) -> dict[str, Any]:
    """Verifica que la asignacion este dentro del horario de la locacion.

    Implementa la regla RN-02.

    Args:
        id_aula: ID del aula a verificar.
        dia_semana: Dia de la semana (1 a 7).
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).

    Returns:
        dict: ``{"ok": True}`` o ``{"ok": False, "mensaje": str}``.
    """
    if not id_aula:
        return {"ok": False, "mensaje": "Aula no encontrada."}
    aula = db.session.get(Aula, id_aula)
    if not aula:
        return {"ok": False, "mensaje": "Aula no encontrada."}

    horario = HorarioLocacion.query.filter_by(
        id_locacion=aula.id_locacion,
        dia_semana=dia_semana,
    ).first()

    if not horario:
        return {
            "ok": False,
            "mensaje": "La locación no tiene horario definido para ese día.",
        }

    iniAsig = hora_a_minutos(hora_inicio)
    finAsig = hora_a_minutos(hora_fin)
    iniLoc = hora_a_minutos(horario.hora_apertura)
    finLoc = hora_a_minutos(horario.hora_cierre)

    if iniAsig < iniLoc or finAsig > finLoc:
        return {
            "ok": False,
            "mensaje": (
                f"El horario solicitado ({hora_inicio}–{hora_fin}) está "
                "fuera del horario de la locación "
                f"({horario.hora_apertura}–{horario.hora_cierre})."
            ),
        }
    return {"ok": True}


def verificar_disponibilidad_docente(
    id_docente: int | None,
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    excluir_id: int | None = None,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
    frecuencia_semanas: int = 1,
) -> dict[str, Any]:
    """Verifica que el docente no tenga otra clase en el mismo horario.

    Args:
        id_docente: ID del docente (``None`` para no validar).
        dia_semana: Dia de la semana.
        hora_inicio: Hora de inicio.
        hora_fin: Hora de fin.
        excluir_id: ID de asignacion a excluir (para edicion).
        fecha_inicio: Inicio del rango de fechas.
        fecha_fin: Fin del rango de fechas.
        frecuencia_semanas: Cada cuantas semanas se repite la clase.

    Returns:
        dict: ``{"ok": bool, "mensaje": str}`` con el resultado.
    """
    if not id_docente:
        return {"ok": True}

    query = Asignacion.query.filter_by(
        id_docente=id_docente,
        dia_semana=dia_semana,
    )
    if excluir_id:
        query = query.filter(Asignacion.id_asignacion != excluir_id)

    for otra in query.all():
        if not _recurrencias_se_superponen(
            fecha_inicio,
            fecha_fin,
            dia_semana,
            frecuencia_semanas,
            otra.fecha_inicio,
            otra.fecha_fin,
            otra.dia_semana,
            otra.frecuencia_semanas or 1,
        ):
            continue
        if horarios_se_superponen(
            hora_inicio, hora_fin, otra.hora_inicio, otra.hora_fin
        ):
            clase = otra.materia_codigo or otra.evento_codigo or "sin código"
            return {
                "ok": False,
                "mensaje": (
                    f"El docente ya tiene una clase de {otra.hora_inicio} a "
                    f"{otra.hora_fin} ({clase})."
                ),
            }

    return {"ok": True}


def verificar_horario_docente(
    id_docente: int | None,
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
) -> dict[str, Any]:
    """Advierte si la clase queda fuera de la disponibilidad del docente.

    Si el docente no tiene franjas cargadas, no se emite advertencia.

    Args:
        id_docente: ID del docente (``None`` para no validar).
        dia_semana: Dia de la semana.
        hora_inicio: Hora de inicio.
        hora_fin: Hora de fin.

    Returns:
        dict: ``{"advertencia": bool, "mensaje": str}``.
    """
    if not id_docente:
        return {"advertencia": False}

    docente = db.session.get(Docente, id_docente)
    if not docente or not docente.disponibilidades:
        return {"advertencia": False}

    franjas = [
        franja
        for franja in docente.disponibilidades
        if franja.dia_semana == dia_semana
    ]
    if not franjas:
        return {
            "advertencia": True,
            "mensaje": (
                f"{docente.nombre} no tiene disponibilidad cargada para "
                f"{DIAS_SEMANA.get(dia_semana, dia_semana)}."
            ),
        }

    inicio = hora_a_minutos(hora_inicio)
    fin = hora_a_minutos(hora_fin)
    for franja in franjas:
        if hora_a_minutos(
            franja.hora_inicio
        ) <= inicio and fin <= hora_a_minutos(franja.hora_fin):
            return {"advertencia": False}

    return {
        "advertencia": True,
        "mensaje": (
            f"{docente.nombre} no está disponible en ese horario según sus "
            "franjas cargadas."
        ),
    }


def verificar_capacidad(
    id_aula: int,
    cantidad_asistentes: int,
) -> dict[str, Any]:
    """Retorna una advertencia si la capacidad no es acorde (RN-03).

    No bloquea la asignacion, solo advierte.

    Args:
        id_aula: ID del aula a verificar.
        cantidad_asistentes: Cantidad de asistentes esperados.

    Returns:
        dict: ``{"advertencia": bool, "mensaje": str}``.
    """
    if not id_aula:
        return {"advertencia": False}
    aula = db.session.get(Aula, id_aula)
    if not aula:
        return {"advertencia": False}

    capacidad = _capacidad_efectiva(aula)
    diferencia = capacidad - cantidad_asistentes

    if diferencia < 0:
        return {
            "advertencia": True,
            "mensaje": (
                f"[ADVERTENCIA] El aula tiene capacidad para {capacidad} "
                f"personas, pero se esperan {cantidad_asistentes} "
                f"asistentes ({abs(diferencia)} personas de exceso)."
            ),
        }
    if diferencia > capacidad * UMBRAL_AULA_SUBUTILIZADA:
        return {
            "advertencia": True,
            "mensaje": (
                f"[ADVERTENCIA] El aula tiene capacidad para {capacidad} "
                f"personas, pero solo se esperan {cantidad_asistentes} "
                "asistentes. El aula puede ser demasiado grande."
            ),
        }
    return {"advertencia": False}


def verificar_equipamiento(
    id_aula: int,
    equipamientos_requeridos: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Advierte si el aula no cuenta con el equipamiento requerido (RF-16).

    Args:
        id_aula: ID del aula a verificar.
        equipamientos_requeridos: Lista de requerimientos con las claves
            ``"id_equipamiento"`` y ``"cantidad"``.

    Returns:
        dict: ``{"advertencia": bool, "mensaje": str}``.
    """
    if not equipamientos_requeridos:
        return {"advertencia": False}

    aulaEquip = {
        ae.id_equipamiento: ae.cantidad
        for ae in AulaEquipamiento.query.filter_by(id_aula=id_aula).all()
    }

    faltantes = []
    for req in equipamientos_requeridos:
        idEq = req.get("id_equipamiento")
        cantReq = req.get("cantidad", 1)
        cantDisp = aulaEquip.get(idEq, 0)
        if cantDisp < cantReq:
            equip = db.session.get(Equipamiento, idEq)
            nombre = equip.nombre if equip else f"ID {idEq}"
            faltantes.append(
                f"{nombre} (requerido: {cantReq}, " f"disponible: {cantDisp})"
            )

    if faltantes:
        return {
            "advertencia": True,
            "mensaje": (
                "[ADVERTENCIA] Equipamiento insuficiente: "
                + ", ".join(faltantes)
            ),
        }
    return {"advertencia": False}


def _aulas_ordenadas() -> list[Aula]:
    """Carga las aulas ordenadas por capacidad descendente.

    Returns:
        list: Aulas con su locacion y equipamiento precargados.
    """
    return (
        Aula.query.options(
            selectinload(Aula.locacion),
            selectinload(Aula.equipamientos).selectinload(
                AulaEquipamiento.equipamiento
            ),
        )
        .order_by(Aula.capacidad.desc())
        .all()
    )


def _ocupacion_por_aula(
    dia_semana: int,
    fecha_inicio: date | None,
    fecha_fin: date | None,
) -> dict[int, list[Asignacion]]:
    """Agrupa las asignaciones presenciales por aula y fechas.

    Args:
        dia_semana: Dia de la semana (1 a 7).
        fecha_inicio: Inicio del rango de fechas.
        fecha_fin: Fin del rango de fechas.

    Returns:
        dict: Asignaciones superpuestas indexadas por ID de aula.
    """
    asignaciones = (
        Asignacion.query.filter_by(
            dia_semana=dia_semana,
            virtualizada=False,
        )
        .filter(Asignacion.id_aula.isnot(None))
        .all()
    )
    ocupadas = defaultdict(list)
    for asignacion in asignaciones:
        if _fechas_se_superponen(
            fecha_inicio,
            fecha_fin,
            asignacion.fecha_inicio,
            asignacion.fecha_fin,
        ):
            ocupadas[asignacion.id_aula].append(asignacion)
    return ocupadas


def _horarios_por_locacion(dia_semana: int) -> dict[int, HorarioLocacion]:
    """Indexa los horarios de apertura por locacion.

    Args:
        dia_semana: Dia de la semana (1 a 7).

    Returns:
        dict: Horarios de apertura indexados por ID de locacion.
    """
    return {
        horario.id_locacion: horario
        for horario in HorarioLocacion.query.filter_by(
            dia_semana=dia_semana
        ).all()
    }


def _incompatibles_por_aula(aulas: list[Aula]) -> dict[int, set[int]]:
    """Calcula las aulas que no pueden usarse en simultaneo.

    Args:
        aulas: Aulas a analizar.

    Returns:
        dict: IDs incompatibles indexados por ID de aula.
    """
    incompatibles = {aula.id_aula: {aula.id_aula} for aula in aulas}
    for aula in aulas:
        adyacentes = (aula.id_aula_adyacente, aula.id_aula_adyacente2)
        for adyacente in adyacentes:
            if not adyacente or adyacente not in incompatibles:
                continue
            if aula.abrible:
                incompatibles[aula.id_aula].add(adyacente)
            incompatibles[adyacente].add(aula.id_aula)
    return incompatibles


def _aula_sin_conflicto(
    aula: Aula,
    incompatibles: dict[int, set[int]],
    ocupadas: dict[int, list[Asignacion]],
    hora_inicio: str,
    hora_fin: str,
) -> bool:
    """Indica si el aula y sus combinaciones estan libres.

    Args:
        aula: Aula a verificar.
        incompatibles: IDs incompatibles indexados por aula.
        ocupadas: Asignaciones ocupadas indexadas por aula.
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).

    Returns:
        bool: ``True`` si no hay superposicion en aulas incompatibles.
    """
    ids = incompatibles.get(aula.id_aula, {aula.id_aula})
    return not any(
        horarios_se_superponen(
            hora_inicio,
            hora_fin,
            asignacion.hora_inicio,
            asignacion.hora_fin,
        )
        for idIncompatible in ids
        for asignacion in ocupadas.get(idIncompatible, [])
    )


def _aula_en_horario(
    aula: Aula,
    horarios: dict[int, HorarioLocacion],
    inicio: int,
    fin: int,
) -> bool:
    """Indica si el aula esta abierta en el rango solicitado.

    Args:
        aula: Aula a verificar.
        horarios: Horarios de apertura indexados por locacion.
        inicio: Minutos de inicio desde medianoche.
        fin: Minutos de fin desde medianoche.

    Returns:
        bool: ``True`` si el rango entra en el horario de la locacion.
    """
    horario = horarios.get(aula.id_locacion)
    if not horario:
        return False
    return inicio >= hora_a_minutos(
        horario.hora_apertura
    ) and fin <= hora_a_minutos(horario.hora_cierre)


def _aula_cumple(
    aula: Aula,
    incompatibles: dict[int, set[int]],
    ocupadas: dict[int, list[Asignacion]],
    horarios: dict[int, HorarioLocacion],
    hora_inicio: str,
    hora_fin: str,
    inicio: int,
    fin: int,
    cantidad_asistentes: int,
    equipamientos_requeridos: list[dict[str, Any]] | None,
) -> bool:
    """Verifica si un aula cumple las condiciones de sugerencia.

    Args:
        aula: Aula a evaluar.
        incompatibles: IDs incompatibles indexados por aula.
        ocupadas: Asignaciones ocupadas indexadas por aula.
        horarios: Horarios de apertura indexados por locacion.
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).
        inicio: Minutos de inicio desde medianoche.
        fin: Minutos de fin desde medianoche.
        cantidad_asistentes: Cantidad de asistentes esperados.
        equipamientos_requeridos: Equipamiento necesario, si corresponde.

    Returns:
        bool: ``True`` si el aula puede sugerirse.
    """
    if not _aula_sin_conflicto(
        aula, incompatibles, ocupadas, hora_inicio, hora_fin
    ):
        return False
    if not _aula_en_horario(aula, horarios, inicio, fin):
        return False
    if _capacidad_efectiva(aula) < cantidad_asistentes:
        return False
    if not equipamientos_requeridos:
        return True
    equipamiento = verificar_equipamiento(
        aula.id_aula, equipamientos_requeridos
    )
    return not equipamiento["advertencia"]


def sugerir_aulas(
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    cantidad_asistentes: int,
    equipamientos_requeridos: list[dict[str, Any]] | None = None,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
) -> list[dict[str, Any]]:
    """Sugiere aulas disponibles ordenadas por mayor capacidad (RF-17).

    Solo considera aulas libres en las fechas indicadas.

    Args:
        dia_semana: Dia de la semana (1 a 7).
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).
        cantidad_asistentes: Cantidad de asistentes esperados.
        equipamientos_requeridos: Equipamiento necesario, si corresponde.
        fecha_inicio: Inicio del rango de fechas.
        fecha_fin: Fin del rango de fechas.

    Returns:
        list: Aulas sugeridas en formato ``Aula.to_dict()``.
    """
    todas = _aulas_ordenadas()
    ocupadas = _ocupacion_por_aula(dia_semana, fecha_inicio, fecha_fin)
    horarios = _horarios_por_locacion(dia_semana)
    incompatibles = _incompatibles_por_aula(todas)
    inicio = hora_a_minutos(hora_inicio)
    fin = hora_a_minutos(hora_fin)

    sugeridas = []
    for aula in todas:
        if _aula_cumple(
            aula,
            incompatibles,
            ocupadas,
            horarios,
            hora_inicio,
            hora_fin,
            inicio,
            fin,
            cantidad_asistentes,
            equipamientos_requeridos,
        ):
            sugeridas.append(aula.to_dict())

    return sugeridas


def virtualizar_asignacion(id_asignacion: int) -> dict[str, Any]:
    """Marca una asignacion como virtualizada, liberando el aula (RN-07).

    Args:
        id_asignacion: ID de la asignacion a virtualizar.

    Returns:
        dict: ``{"ok": bool, "mensaje": str}`` con el resultado.
    """
    asig = db.session.get(Asignacion, id_asignacion)
    if not asig:
        return {"ok": False, "mensaje": "Asignación no encontrada."}
    if asig.virtualizada:
        return {
            "ok": False,
            "mensaje": "La asignación ya está virtualizada.",
        }

    asig.virtualizada = True
    asig.modalidad = "virtual"
    asig.fecha_virtualizacion = date.today()
    db.session.commit()
    return {
        "ok": True,
        "mensaje": "Asignación virtualizada correctamente. Aula liberada.",
    }


def deshacer_virtualizacion(id_asignacion: int) -> dict[str, Any]:
    """Revierte la virtualizacion de una asignacion (RF-23).

    Args:
        id_asignacion: ID de la asignacion a revertir.

    Returns:
        dict: ``{"ok": bool, "mensaje": str}`` con el resultado.
    """
    asig = db.session.get(Asignacion, id_asignacion)
    if not asig:
        return {"ok": False, "mensaje": "Asignación no encontrada."}
    if not asig.virtualizada:
        return {
            "ok": False,
            "mensaje": "La asignación no está virtualizada.",
        }
    if asig.id_aula is None:
        return {
            "ok": False,
            "mensaje": (
                "La asignación no tiene aula física; no se puede marcar "
                "como presencial."
            ),
        }

    conflicto = verificar_disponibilidad(
        asig.id_aula,
        asig.dia_semana,
        asig.hora_inicio,
        asig.hora_fin,
        excluir_id=id_asignacion,
        fecha_inicio=asig.fecha_inicio,
        fecha_fin=asig.fecha_fin,
    )
    if not conflicto["ok"]:
        return {
            "ok": False,
            "mensaje": f"No se puede revertir: {conflicto['mensaje']}",
        }

    asig.virtualizada = False
    asig.modalidad = "presencial"
    asig.fecha_virtualizacion = None
    db.session.commit()
    return {
        "ok": True,
        "mensaje": (
            "Virtualización revertida. El aula vuelve a estar ocupada."
        ),
    }


def ocupa_aula(modalidad: str | None) -> bool:
    """Indica si una modalidad reserva disponibilidad fisica de aula.

    Las clases presenciales ocupan el aula. Las virtuales y las hibridas
    solo registran el aula de referencia y no bloquean el espacio.

    Args:
        modalidad: ``"presencial"``, ``"virtual"``, ``"hibrida"`` o
            ``None``.

    Returns:
        bool: ``True`` solo para modalidad presencial.
    """
    return (modalidad or "presencial") == "presencial"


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


def detectar_advertencias_disponibilidad(
    idPeriodo: int,
) -> list[dict[str, Any]]:
    """Lista clases del periodo fuera de la disponibilidad docente.

    No bloquea; sirve para revisar datos ya cargados.

    Args:
        idPeriodo: ID del periodo a revisar.

    Returns:
        list: Advertencias con asignacion, docente y mensaje.
    """
    asignaciones = (
        Asignacion.query.filter_by(idPeriodo=idPeriodo)
        .filter(Asignacion.id_docente.isnot(None))
        .all()
    )

    advertencias = []
    for asignacion in asignaciones:
        resultado = verificar_horario_docente(
            asignacion.id_docente,
            asignacion.dia_semana,
            asignacion.hora_inicio,
            asignacion.hora_fin,
        )
        if resultado.get("advertencia"):
            advertencias.append(
                {
                    "asignacion": asignacion,
                    "docente": asignacion.docente,
                    "mensaje": resultado["mensaje"],
                }
            )
    return advertencias


def _es_misma_clase(
    asignacion_a: Asignacion,
    asignacion_b: Asignacion,
) -> bool:
    """Indica si dos filas representan la misma comision duplicada.

    Args:
        asignacion_a: Primera asignacion.
        asignacion_b: Segunda asignacion.

    Returns:
        bool: ``True`` si comparten materia y horario exactos.
    """
    return (
        asignacion_a.idMateria is not None
        and asignacion_a.idMateria == asignacion_b.idMateria
        and asignacion_a.hora_inicio == asignacion_b.hora_inicio
        and asignacion_a.hora_fin == asignacion_b.hora_fin
    )


def _superponen(
    asignacion_a: Asignacion,
    asignacion_b: Asignacion,
) -> bool:
    """Indica si dos asignaciones chocan en fecha y horario.

    Args:
        asignacion_a: Primera asignacion.
        asignacion_b: Segunda asignacion.

    Returns:
        bool: ``True`` si se superponen y no son la misma comision.
    """
    if not _recurrencias_se_superponen(
        asignacion_a.fecha_inicio,
        asignacion_a.fecha_fin,
        asignacion_a.dia_semana,
        asignacion_a.frecuencia_semanas or 1,
        asignacion_b.fecha_inicio,
        asignacion_b.fecha_fin,
        asignacion_b.dia_semana,
        asignacion_b.frecuencia_semanas or 1,
    ):
        return False
    if not horarios_se_superponen(
        asignacion_a.hora_inicio,
        asignacion_a.hora_fin,
        asignacion_b.hora_inicio,
        asignacion_b.hora_fin,
    ):
        return False
    return not _es_misma_clase(asignacion_a, asignacion_b)


def codigo_asignacion(asignacion: Asignacion) -> str:
    """Obtiene el codigo visible de una asignacion.

    Args:
        asignacion: Asignacion a consultar.

    Returns:
        str: Codigo de materia, de evento o ``"Sin código"``.
    """
    return asignacion.materia_codigo or asignacion.evento_codigo or "Sin código"


def _nombre_dia(dia_semana: int) -> str:
    """Traduce un dia numerico a su nombre visible.

    Args:
        dia_semana: Dia de la semana (1 a 7).

    Returns:
        str: Nombre del dia o el numero como texto si no esta mapeado.
    """
    return DIAS_SEMANA.get(dia_semana, str(dia_semana))


def _par_asignaciones(
    asignacion_a: Asignacion,
    asignacion_b: Asignacion,
) -> frozenset[int]:
    """Identifica un par de asignaciones sin importar el orden.

    Args:
        asignacion_a: Primera asignacion.
        asignacion_b: Segunda asignacion.

    Returns:
        frozenset: IDs de ambas asignaciones.
    """
    return frozenset((asignacion_a.id_asignacion, asignacion_b.id_asignacion))


def _conflicto_aula(
    asignacion_a: Asignacion,
    asignacion_b: Asignacion,
) -> dict[str, Any]:
    """Arma un conflicto entre dos clases de la misma aula.

    Args:
        asignacion_a: Primera asignacion.
        asignacion_b: Segunda asignacion.

    Returns:
        dict: Conflicto con aula, dia y mensaje.
    """
    locacion = (
        asignacion_a.aula.locacion.nombre if asignacion_a.aula.locacion else ""
    )
    codigoA = codigo_asignacion(asignacion_a)
    codigoB = codigo_asignacion(asignacion_b)
    dia = _nombre_dia(asignacion_a.dia_semana)
    return {
        "asignacionA": asignacion_a,
        "asignacionB": asignacion_b,
        "aula": asignacion_a.aula,
        "tipo": "aula",
        "dia": asignacion_a.dia_semana,
        "mensaje": (
            f"Conflicto en {asignacion_a.aula.nombre} "
            f"({locacion}) el {dia}: "
            f"{codigoA} "
            f"({asignacion_a.hora_inicio}-"
            f"{asignacion_a.hora_fin}) se superpone con "
            f"{codigoB} "
            f"({asignacion_b.hora_inicio}-"
            f"{asignacion_b.hora_fin})"
        ),
    }


def _conflicto_combinada(
    asignacion_a: Asignacion,
    asignacion_b: Asignacion,
    aula: Aula,
    aula_b: Aula,
    dia_semana: int,
) -> dict[str, Any]:
    """Arma un conflicto entre aulas combinadas.

    Args:
        asignacion_a: Asignacion en el aula principal.
        asignacion_b: Asignacion en el aula adyacente.
        aula: Aula principal.
        aula_b: Aula adyacente.
        dia_semana: Dia de la semana.

    Returns:
        dict: Conflicto con ambas aulas y el mensaje.
    """
    codigoA = codigo_asignacion(asignacion_a)
    codigoB = codigo_asignacion(asignacion_b)
    dia = _nombre_dia(dia_semana)
    return {
        "asignacionA": asignacion_a,
        "asignacionB": asignacion_b,
        "aula": aula,
        "aulaB": aula_b,
        "tipo": "combinada",
        "dia": dia_semana,
        "mensaje": (
            "Conflicto entre aulas combinadas el "
            f"{dia}: {codigoA} en "
            f"{aula.nombre} "
            f"({asignacion_a.hora_inicio}-"
            f"{asignacion_a.hora_fin}) se superpone "
            f"con {codigoB} en {aula_b.nombre} "
            f"({asignacion_b.hora_inicio}-"
            f"{asignacion_b.hora_fin})"
        ),
    }


def _conflicto_docente(
    asignacion_a: Asignacion,
    asignacion_b: Asignacion,
) -> dict[str, Any]:
    """Arma un conflicto entre dos clases de un mismo docente.

    Args:
        asignacion_a: Primera asignacion.
        asignacion_b: Segunda asignacion.

    Returns:
        dict: Conflicto con docente, dia y mensaje.
    """
    docente = asignacion_a.docente
    codigoA = codigo_asignacion(asignacion_a)
    codigoB = codigo_asignacion(asignacion_b)
    dia = _nombre_dia(asignacion_a.dia_semana)
    nombreDocente = docente.nombre if docente else "sin nombre"
    return {
        "asignacionA": asignacion_a,
        "asignacionB": asignacion_b,
        "aula": asignacion_a.aula,
        "docente": docente,
        "tipo": "docente",
        "dia": asignacion_a.dia_semana,
        "mensaje": (
            "Conflicto del docente "
            f"{nombreDocente} "
            f"el {dia}: {codigoA} "
            f"({asignacion_a.hora_inicio}-"
            f"{asignacion_a.hora_fin}) se superpone con "
            f"{codigoB} "
            f"({asignacion_b.hora_inicio}-"
            f"{asignacion_b.hora_fin})"
        ),
    }


def _asignaciones_con_aula(id_periodo: int) -> list[Asignacion]:
    """Carga las asignaciones presenciales con aula de un periodo.

    Args:
        id_periodo: ID del periodo a analizar.

    Returns:
        list: Asignaciones no virtualizadas con aula.
    """
    return (
        Asignacion.query.filter_by(
            idPeriodo=id_periodo,
            virtualizada=False,
        )
        .filter(Asignacion.id_aula.isnot(None))
        .all()
    )


def _asignaciones_con_docente(id_periodo: int) -> list[Asignacion]:
    """Carga las asignaciones con docente de un periodo.

    Args:
        id_periodo: ID del periodo a analizar.

    Returns:
        list: Asignaciones que tienen un docente asociado.
    """
    return (
        Asignacion.query.filter_by(idPeriodo=id_periodo)
        .filter(Asignacion.id_docente.isnot(None))
        .all()
    )


def _grupos_por_campo(
    asignaciones: list[Asignacion],
    campo: str,
) -> dict[tuple[int, int], list[Asignacion]]:
    """Agrupa asignaciones por un campo y dia.

    Args:
        asignaciones: Asignaciones a agrupar.
        campo: Campo de la asignacion que define el grupo (aula o docente).

    Returns:
        dict: Grupos indexados por ``(valor_del_campo, dia_semana)``.
    """
    grupos = defaultdict(list)
    for asignacion in asignaciones:
        clave = (getattr(asignacion, campo), asignacion.dia_semana)
        grupos[clave].append(asignacion)
    return grupos


def _conflictos_aula(
    grupos: dict[tuple[int, int], list[Asignacion]],
) -> tuple[list[dict[str, Any]], set[frozenset[int]]]:
    """Detecta conflictos entre clases de una misma aula.

    Args:
        grupos: Asignaciones agrupadas por aula y dia.

    Returns:
        tuple: Conflictos detectados y pares ya reportados.
    """
    conflictos = []
    pares = set()
    for grupo in grupos.values():
        for asignacionA, asignacionB in combinations(grupo, 2):
            if not _superponen(asignacionA, asignacionB):
                continue
            if _excepcion_resuelve(asignacionA, asignacionB, "aula"):
                continue
            conflictos.append(_conflicto_aula(asignacionA, asignacionB))
            pares.add(_par_asignaciones(asignacionA, asignacionB))
    return conflictos, pares


def _conflictos_combinadas(
    grupos: dict[tuple[int, int], list[Asignacion]],
    pares: set[frozenset[int]],
) -> list[dict[str, Any]]:
    """Detecta choques entre aulas abribles y sus adyacentes.

    Args:
        grupos: Asignaciones agrupadas por aula y dia.
        pares: Pares de asignaciones ya reportados.

    Returns:
        list: Conflictos entre aulas combinadas.
    """
    conflictos = []
    for (idAula, diaSemana), grupo in list(grupos.items()):
        aula = db.session.get(Aula, idAula)
        if not aula or not aula.abrible:
            continue
        for idAdyacente in (
            aula.id_aula_adyacente,
            aula.id_aula_adyacente2,
        ):
            if not idAdyacente:
                continue
            adyacente = db.session.get(Aula, idAdyacente)
            if not adyacente:
                continue
            grupoAdyacente = grupos.get((idAdyacente, diaSemana), [])
            conflictos.extend(
                _conflictos_entre_grupos(
                    grupo,
                    grupoAdyacente,
                    aula,
                    adyacente,
                    diaSemana,
                    pares,
                )
            )
    return conflictos


def _conflictos_entre_grupos(
    grupo_a: list[Asignacion],
    grupo_b: list[Asignacion],
    aula: Aula,
    aula_b: Aula,
    dia_semana: int,
    pares: set[frozenset[int]],
) -> list[dict[str, Any]]:
    """Compara dos grupos de aulas combinadas.

    Args:
        grupo_a: Asignaciones del aula principal.
        grupo_b: Asignaciones del aula adyacente.
        aula: Aula principal.
        aula_b: Aula adyacente.
        dia_semana: Dia de la semana.
        pares: Pares de asignaciones ya reportados.

    Returns:
        list: Conflictos entre las asignaciones de ambos grupos.
    """
    conflictos = []
    for asignacionA in grupo_a:
        for asignacionB in grupo_b:
            par = _par_asignaciones(asignacionA, asignacionB)
            if par in pares or not _superponen(asignacionA, asignacionB):
                continue
            conflictos.append(
                _conflicto_combinada(
                    asignacionA,
                    asignacionB,
                    aula,
                    aula_b,
                    dia_semana,
                )
            )
            pares.add(par)
    return conflictos


def _conflictos_docente(
    id_periodo: int,
    pares: set[frozenset[int]],
) -> list[dict[str, Any]]:
    """Detecta choques de un docente en el periodo.

    Args:
        id_periodo: ID del periodo a analizar.
        pares: Pares de asignaciones ya reportados por aula.

    Returns:
        list: Conflictos de docente.
    """
    grupos = _grupos_por_campo(
        _asignaciones_con_docente(id_periodo),
        "id_docente",
    )
    conflictos = []
    for grupo in grupos.values():
        for asignacionA, asignacionB in combinations(grupo, 2):
            par = _par_asignaciones(asignacionA, asignacionB)
            if par in pares or not _superponen(asignacionA, asignacionB):
                continue
            if _excepcion_resuelve(asignacionA, asignacionB, "docente"):
                continue
            conflictos.append(_conflicto_docente(asignacionA, asignacionB))
    return conflictos


def detectar_conflictos_periodo(idPeriodo: int) -> list[dict[str, Any]]:
    """Detecta todas las superposiciones horarias en un periodo.

    Busca pares de asignaciones que comparten aula, dia y tienen horarios
    que se superponen, excluyendo las virtualizadas.

    Args:
        idPeriodo: ID del periodo a analizar.

    Returns:
        list: Conflictos con las claves ``"asignacionA"``,
            ``"asignacionB"``, ``"aula"``, ``"dia"`` y ``"mensaje"``.
    """
    grupos = _grupos_por_campo(
        _asignaciones_con_aula(idPeriodo),
        "id_aula",
    )
    conflictos, pares = _conflictos_aula(grupos)
    conflictos.extend(_conflictos_combinadas(grupos, pares))
    conflictos.extend(_conflictos_docente(idPeriodo, pares))
    return conflictos


def obtener_alternativas_conflicto(
    idAsignacion: int,
) -> list[dict[str, Any]]:
    """Obtiene aulas alternativas para una asignacion conflictiva.

    Usa ``sugerir_aulas()`` con los datos de la asignacion para encontrar
    aulas que no tengan conflicto de horario.

    Args:
        idAsignacion: ID de la asignacion que necesita reubicacion.

    Returns:
        list: Aulas disponibles en formato ``Aula.to_dict()``.
    """
    asignacion = db.session.get(Asignacion, idAsignacion)
    if not asignacion:
        return []

    return sugerir_aulas(
        asignacion.dia_semana,
        asignacion.hora_inicio,
        asignacion.hora_fin,
        asignacion.cantidad_asistentes,
        fecha_inicio=asignacion.fecha_inicio,
        fecha_fin=asignacion.fecha_fin,
    )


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


def verificar_posgrado(idAula: int, tipoUso: str) -> dict[str, Any]:
    """Verifica si se asigna una materia de grado a un aula de posgrado.

    Args:
        idAula: ID del aula a verificar.
        tipoUso: Tipo de uso de la asignacion (grado, posgrado, evento).

    Returns:
        dict: ``{"advertencia": True, "mensaje": str}`` si el aula es de
            posgrado y el tipo no lo es; si no, ``{"advertencia": False}``.
    """
    if not idAula:
        return {"advertencia": False}
    aula = db.session.get(Aula, idAula)
    if not aula or not aula.esPosgrado:
        return {"advertencia": False}

    if tipoUso != "posgrado":
        return {
            "advertencia": True,
            "mensaje": (
                f"El aula {aula.nombre} es de posgrado. "
                f"Se esta asignando a una materia de {tipoUso}."
            ),
        }

    return {"advertencia": False}
