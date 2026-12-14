"""Reglas de disponibilidad, capacidad y sugerencia de aulas."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any

from sqlalchemy.orm import selectinload

from core.utilidades import hora_a_minutos
from data.modelos import (
    Asignacion,
    Aula,
    AulaEquipamiento,
    Equipamiento,
    HorarioLocacion,
    db,
)
from modulos.programacion.reglas.tiempo import (
    _fechas_se_superponen,
    _recurrencias_se_superponen,
    horarios_se_superponen,
)

UMBRAL_AULA_SUBUTILIZADA = 0.5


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
    tipo_uso: str | None = None,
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
        tipo_uso: Tipo de uso de la asignacion, para descartar aulas de
            posgrado en clases de otro tipo.

    Returns:
        bool: ``True`` si el aula puede sugerirse.
    """
    return (
        _motivo_descarte(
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
            tipo_uso=tipo_uso,
        )
        is None
    )


MOTIVO_CONTADOR_AULA = {
    "ocupada": "ocupadas en la franja horaria",
    "horario": "fuera del horario de la locación",
    "capacidad": "con capacidad insuficiente",
    "equipamiento": "sin el equipamiento requerido",
    "posgrado": "de posgrado para una clase de otro tipo",
}


def _motivo_descarte(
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
    tipo_uso: str | None = None,
) -> str | None:
    """Indica por que un aula no puede sugerirse.

    La verificacion sigue el mismo orden que la sugerencia: ocupacion,
    horario de locacion, tipo de posgrado, capacidad y equipamiento.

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
        tipo_uso: Tipo de uso de la asignacion.

    Returns:
        str | None: Motivo del descarte, o ``None`` si el aula cumple.
    """
    if not _aula_sin_conflicto(
        aula, incompatibles, ocupadas, hora_inicio, hora_fin
    ):
        return "ocupada"
    if not _aula_en_horario(aula, horarios, inicio, fin):
        return "horario"
    if tipo_uso and tipo_uso != "posgrado" and aula.esPosgrado:
        return "posgrado"
    if _capacidad_efectiva(aula) < cantidad_asistentes:
        return "capacidad"
    if not equipamientos_requeridos:
        return None
    equipamiento = verificar_equipamiento(
        aula.id_aula, equipamientos_requeridos
    )
    if equipamiento["advertencia"]:
        return "equipamiento"
    return None


def sugerir_aulas_motivos(
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    cantidad_asistentes: int,
    equipamientos_requeridos: list[dict[str, Any]] | None = None,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
    tipo_uso: str | None = None,
    id_aula_excluida: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Sugiere aulas libres e informa los motivos de cada descarte.

    Args:
        dia_semana: Dia de la semana (1 a 7).
        hora_inicio: Hora de inicio (HH:MM).
        hora_fin: Hora de fin (HH:MM).
        cantidad_asistentes: Cantidad de asistentes esperados.
        equipamientos_requeridos: Equipamiento necesario, si corresponde.
        fecha_inicio: Inicio del rango de fechas.
        fecha_fin: Fin del rango de fechas.
        tipo_uso: Tipo de uso de la asignacion.
        id_aula_excluida: Aula actual de la asignacion, que no se sugiere.

    Returns:
        tuple: Aulas sugeridas en formato ``Aula.to_dict()`` y contador de
            aulas descartadas por motivo.
    """
    todas = _aulas_ordenadas()
    ocupadas = _ocupacion_por_aula(dia_semana, fecha_inicio, fecha_fin)
    horarios = _horarios_por_locacion(dia_semana)
    incompatibles = _incompatibles_por_aula(todas)
    inicio = hora_a_minutos(hora_inicio)
    fin = hora_a_minutos(hora_fin)

    sugeridas = []
    descartadas: dict[str, int] = {}
    for aula in todas:
        if aula.id_aula == id_aula_excluida:
            continue
        motivo = _motivo_descarte(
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
            tipo_uso=tipo_uso,
        )
        if motivo is None:
            sugeridas.append(aula.to_dict())
            continue
        descartadas[motivo] = descartadas.get(motivo, 0) + 1

    return sugeridas, descartadas


def sugerir_aulas(
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    cantidad_asistentes: int,
    equipamientos_requeridos: list[dict[str, Any]] | None = None,
    fecha_inicio: date | None = None,
    fecha_fin: date | None = None,
    tipo_uso: str | None = None,
    id_aula_excluida: int | None = None,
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
        tipo_uso: Tipo de uso de la asignacion.
        id_aula_excluida: Aula que no se sugiere como alternativa.

    Returns:
        list: Aulas sugeridas en formato ``Aula.to_dict()``.
    """
    sugeridas, _ = sugerir_aulas_motivos(
        dia_semana,
        hora_inicio,
        hora_fin,
        cantidad_asistentes,
        equipamientos_requeridos=equipamientos_requeridos,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        tipo_uso=tipo_uso,
        id_aula_excluida=id_aula_excluida,
    )
    return sugeridas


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
