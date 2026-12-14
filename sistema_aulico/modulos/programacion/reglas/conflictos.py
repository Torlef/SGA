"""Deteccion de conflictos y alternativas de reubicacion."""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations
from typing import Any

from data.modelos import DIAS_SEMANA, Asignacion, Aula, db
from modulos.programacion.reglas.aulas import (
    MOTIVO_CONTADOR_AULA,
    sugerir_aulas_motivos,
)
from modulos.programacion.reglas.tiempo import (
    _excepcion_resuelve,
    _recurrencias_se_superponen,
    horarios_se_superponen,
)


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


def _motivo_sin_alternativas(motivos: dict[str, int]) -> str:
    """Arma el mensaje que explica por que no hay aulas alternativas.

    Args:
        motivos: Contador de aulas descartadas por motivo.

    Returns:
        str: Resumen legible de los descartes o el caso sin aulas cargadas.
    """
    if not motivos:
        return "Sin alternativas: no hay aulas cargadas para ese día y horario."
    partes = []
    for clave, frase in MOTIVO_CONTADOR_AULA.items():
        cantidad = motivos.get(clave)
        if not cantidad:
            continue
        palabra = "aula" if cantidad == 1 else "aulas"
        partes.append(f"{cantidad} {palabra} {frase}")
    return "Sin alternativas: " + ", ".join(partes) + "."


def obtener_alternativas_conflicto(
    idAsignacion: int,
) -> dict[str, Any]:
    """Obtiene aulas alternativas para una asignacion conflictiva.

    Usa ``sugerir_aulas()`` con los datos reales de la asignacion, incluido
    el tipo de uso y el equipamiento requerido, y excluye el aula actual.
    Cuando no hay alternativas, devuelve el motivo del descarte para
    mostrarlo en la tarjeta del conflicto en lugar de un selector vacio.

    Args:
        idAsignacion: ID de la asignacion que necesita reubicacion.

    Returns:
        dict: ``aulas`` disponibles en formato ``Aula.to_dict()`` y
            ``motivo`` con la explicacion cuando la lista queda vacia.
    """
    asignacion = db.session.get(Asignacion, idAsignacion)
    if not asignacion:
        return {
            "aulas": [],
            "motivo": "La asignación no existe.",
        }

    requerimientos = [
        {
            "id_equipamiento": requerimiento.id_equipamiento,
            "cantidad": requerimiento.cantidad_requerida,
        }
        for requerimiento in asignacion.equipamientos_requeridos
    ]

    sugeridas, motivos = sugerir_aulas_motivos(
        asignacion.dia_semana,
        asignacion.hora_inicio,
        asignacion.hora_fin,
        asignacion.cantidad_asistentes,
        equipamientos_requeridos=requerimientos,
        fecha_inicio=asignacion.fecha_inicio,
        fecha_fin=asignacion.fecha_fin,
        tipo_uso=asignacion.tipo_uso,
        id_aula_excluida=asignacion.id_aula,
    )
    if sugeridas:
        return {"aulas": sugeridas, "motivo": None}
    return {
        "aulas": [],
        "motivo": _motivo_sin_alternativas(motivos),
    }
