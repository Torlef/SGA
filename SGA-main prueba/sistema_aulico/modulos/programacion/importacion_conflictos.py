"""Deteccion de conflictos de la importacion."""

from __future__ import annotations

from typing import Any

from data.modelos import Asignacion, Aula, Locacion, Periodo
from modulos.programacion.importacion_comisiones import (
    _docente_por_nombre,
    _modalidad_comision,
)
from modulos.programacion.logica import codigo_asignacion, ocupa_aula
from modulos.programacion.utilidades import _horas_superpuestas


def _comision_conflicto(
    materia: dict[str, Any],
    comision: dict[str, Any],
) -> dict[str, Any]:
    """Resume una comision para detectar conflictos de importacion.

    Args:
        materia: Materia parseada del Excel.
        comision: Comision de la materia.

    Returns:
        dict: Datos minimos de la comision.
    """
    return {
        "codigo": materia.get("codigoSiu") or "Sin código",
        "nombre": materia.get("nombre") or "",
        "dia": comision.get("dia"),
        "inicio": comision.get("horaInicio"),
        "fin": comision.get("horaFin"),
        "locacion": comision.get("locacion"),
        "aula": comision.get("aula"),
        "docente": (comision.get("docente") or "").strip(),
        "legajo": comision.get("legajo"),
        "modalidad": _modalidad_comision(comision),
    }


def _comisiones_conflicto(
    datos: dict[str, Any],
) -> list[dict[str, Any]]:
    """Extrae las comisiones que se comparan al importar.

    Args:
        datos: Diccionario parseado por ``parsear_excel``.

    Returns:
        list: Comisiones resumidas para detectar choques.
    """
    comisiones = []
    for materia in datos.get("materias", []):
        for comision in materia.get("comisiones", []):
            comisiones.append(_comision_conflicto(materia, comision))
    return comisiones


def _periodo_importacion(datos: dict[str, Any]) -> Periodo | None:
    """Obtiene el periodo existente que coincide con la planilla.

    Args:
        datos: Diccionario parseado por ``parsear_excel``.

    Returns:
        Periodo | None: Periodo encontrado, o ``None`` si no hay datos.
    """
    if not datos.get("periodo"):
        return None
    return Periodo.query.filter_by(nombre=datos["periodo"]["nombre"]).first()


def _aula_de_comision(comision: dict[str, Any]) -> Aula | None:
    """Busca el aula fisica asociada a una comision.

    Args:
        comision: Comision resumida del Excel.

    Returns:
        Aula | None: Aula encontrada, o ``None`` si no existe.
    """
    locacion = None
    if comision["locacion"]:
        locacion = Locacion.query.filter_by(nombre=comision["locacion"]).first()
    if locacion and comision["aula"]:
        return Aula.query.filter_by(
            nombre=comision["aula"],
            id_locacion=locacion.id_locacion,
        ).first()
    return None


def _comision_choca_con(
    comision: dict[str, Any],
    asignacion: Asignacion,
    campo: str,
    valor: int,
) -> bool:
    """Indica si una comision choca con una asignacion en dia y horario.

    Args:
        comision: Comision resumida del Excel.
        asignacion: Asignacion existente.
        campo: Campo de la asignacion que se compara (aula o docente).
        valor: Valor esperado para ese campo.

    Returns:
        bool: ``True`` si comparten el campo, dia y horario.
    """
    return (
        getattr(asignacion, campo) == valor
        and asignacion.dia_semana == comision["dia"]
        and _horas_superpuestas(
            comision["inicio"],
            comision["fin"],
            asignacion.hora_inicio,
            asignacion.hora_fin,
        )
    )


def _conflictos_aula_existente(
    comision: dict[str, Any],
    existentes: list[Asignacion],
) -> list[str]:
    """Detecta choques de una comision con aulas ya ocupadas.

    Args:
        comision: Comision resumida del Excel.
        existentes: Asignaciones del mismo periodo.

    Returns:
        list: Mensajes de conflicto de aula.
    """
    if not ocupa_aula(comision["modalidad"]):
        return []
    aula = _aula_de_comision(comision)
    if not aula:
        return []
    mensajes = []
    for asignacion in existentes:
        if not _comision_choca_con(
            comision, asignacion, "id_aula", aula.id_aula
        ):
            continue
        mensajes.append(
            f"'{comision['codigo']}' choca con la asignación "
            f"existente '{codigo_asignacion(asignacion)}' en {aula.nombre} "
            f"el día {comision['dia']} "
            f"({comision['inicio']}-{comision['fin']})."
        )
    return mensajes


def _conflictos_docente_existente(
    comision: dict[str, Any],
    existentes: list[Asignacion],
) -> list[str]:
    """Detecta choques de una comision con clases del docente.

    Args:
        comision: Comision resumida del Excel.
        existentes: Asignaciones del mismo periodo.

    Returns:
        list: Mensajes de conflicto de docente.
    """
    docente = _docente_por_nombre(comision["docente"], comision.get("legajo"))
    if not docente:
        return []
    mensajes = []
    for asignacion in existentes:
        if not _comision_choca_con(
            comision, asignacion, "id_docente", docente.id_docente
        ):
            continue
        mensajes.append(
            f"'{comision['codigo']}' choca con el docente "
            f"{docente.nombre} que ya tiene "
            f"'{codigo_asignacion(asignacion)}' "
            f"el día {comision['dia']}."
        )
    return mensajes


def _se_superponen_comisiones(
    comision_a: dict[str, Any],
    comision_b: dict[str, Any],
) -> bool:
    """Indica si dos comisiones comparten dia y horario.

    Args:
        comision_a: Primera comision.
        comision_b: Segunda comision.

    Returns:
        bool: ``True`` si se superponen.
    """
    if comision_a["dia"] != comision_b["dia"]:
        return False
    return _horas_superpuestas(
        comision_a["inicio"],
        comision_a["fin"],
        comision_b["inicio"],
        comision_b["fin"],
    )


def _misma_aula_comisiones(
    comision_a: dict[str, Any],
    comision_b: dict[str, Any],
) -> bool:
    """Indica si dos comisiones presenciales comparten locacion y aula.

    Args:
        comision_a: Primera comision.
        comision_b: Segunda comision.

    Returns:
        bool: ``True`` si ocupan la misma aula fisica.
    """
    return (
        ocupa_aula(comision_a["modalidad"])
        and ocupa_aula(comision_b["modalidad"])
        and comision_a["locacion"] == comision_b["locacion"]
        and comision_a["aula"] == comision_b["aula"]
    )


def _conflictos_par_comisiones(
    comision_a: dict[str, Any],
    comision_b: dict[str, Any],
) -> list[str]:
    """Detecta choques entre dos comisiones de la planilla.

    Args:
        comision_a: Primera comision.
        comision_b: Segunda comision.

    Returns:
        list: Mensajes de conflicto entre ambas.
    """
    if not _se_superponen_comisiones(comision_a, comision_b):
        return []
    mensajes = []
    if _misma_aula_comisiones(comision_a, comision_b):
        mensajes.append(
            f"'{comision_a['codigo']}' y '{comision_b['codigo']}' "
            f"se superponen en {comision_a['aula']} "
            f"el día {comision_a['dia']}."
        )
    if (
        comision_a["docente"]
        and comision_a["docente"].lower() == comision_b["docente"].lower()
    ):
        mensajes.append(
            f"El docente {comision_a['docente']} tiene "
            f"'{comision_a['codigo']}' y '{comision_b['codigo']}' "
            f"superpuestas el día {comision_a['dia']}."
        )
    return mensajes


def _conflictos_entre_comisiones(
    comisiones: list[dict[str, Any]],
) -> list[str]:
    """Detecta choques entre todas las comisiones de la planilla.

    Args:
        comisiones: Comisiones resumidas del Excel.

    Returns:
        list: Mensajes de conflicto entre comisiones.
    """
    mensajes = []
    for indice, comisionA in enumerate(comisiones):
        for comisionB in comisiones[indice + 1 :]:
            mensajes.extend(_conflictos_par_comisiones(comisionA, comisionB))
    return mensajes


def _conflictos_unicos(mensajes: list[str]) -> list[dict[str, str]]:
    """Elimina mensajes repetidos conservando el orden.

    Args:
        mensajes: Mensajes de conflicto.

    Returns:
        list: Conflictos con una clave ``"mensaje"``.
    """
    vistos = set()
    conflictos = []
    for mensaje in mensajes:
        if mensaje in vistos:
            continue
        vistos.add(mensaje)
        conflictos.append({"mensaje": mensaje})
    return conflictos


def _detectar_conflictos_importacion(
    datos: dict[str, Any],
) -> list[dict[str, str]]:
    """Detecta choques entre la planilla y las asignaciones existentes.

    Args:
        datos: Diccionario parseado por ``parsear_excel``.

    Returns:
        list: Conflictos con una clave ``"mensaje"``.
    """
    periodo = _periodo_importacion(datos)
    existentes = (
        Asignacion.query.filter_by(idPeriodo=periodo.idPeriodo).all()
        if periodo
        else []
    )
    comisiones = _comisiones_conflicto(datos)
    mensajes = []
    for comision in comisiones:
        mensajes.extend(_conflictos_aula_existente(comision, existentes))
        mensajes.extend(_conflictos_docente_existente(comision, existentes))
    mensajes.extend(_conflictos_entre_comisiones(comisiones))
    return _conflictos_unicos(mensajes)
