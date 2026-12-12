"""Helpers de comisiones y overrides de la importacion."""

from __future__ import annotations

from typing import Any

from flask import request

from core.constantes import MODALIDADES_VALIDAS
from core.utilidades import _link_virtual_valido
from data.modelos import Docente, Locacion, db


def _docente_por_nombre(
    nombre: str | None, legajo: str | None = None
) -> Docente | None:
    """Busca un docente registrado por legajo o por nombre.

    Args:
        nombre: Nombre del docente proveniente del Excel.
        legajo: Legajo opcional proveniente del Excel.

    Returns:
        Docente | None: El docente encontrado o None.
    """
    if legajo:
        porLegajo = Docente.query.filter(
            db.func.lower(Docente.legajo) == legajo.strip().lower()
        ).first()
        if porLegajo:
            return porLegajo
    if not nombre:
        return None
    return Docente.query.filter(
        db.func.lower(Docente.nombre) == nombre.strip().lower()
    ).first()


def _modalidad_comision(comision: dict[str, Any]) -> str:
    """Retorna la modalidad valida de una comision parseada.

    Args:
        comision: Comision parseada del Excel.

    Returns:
        str: Modalidad valida de la comision.
    """
    modalidad = comision.get("modalidad")
    if modalidad in MODALIDADES_VALIDAS:
        return modalidad
    return "virtual" if comision.get("esVirtual") else "presencial"


def _comisiones_importacion(datos: dict[str, Any]) -> list[dict[str, Any]]:
    """Aplana las comisiones parseadas para la previsualizacion.

    Args:
        datos: Diccionario parseado por `parsear_excel`.

    Returns:
        list[dict[str, Any]]: Comisiones listas para el preview.
    """
    comisiones = []
    for materia in datos.get("materias", []):
        for comision in materia.get("comisiones", []):
            comisiones.append(
                {
                    "indice": comision.get("indice"),
                    "codigo": materia.get("codigoSiu") or "Sin codigo",
                    "materia": materia.get("nombre") or "",
                    "regimen": materia.get("regimen") or "",
                    "dia": comision.get("dia"),
                    "horaInicio": comision.get("horaInicio"),
                    "horaFin": comision.get("horaFin"),
                    "locacion": comision.get("locacion"),
                    "aula": comision.get("aula"),
                    "docente": comision.get("docente"),
                    "legajo": comision.get("legajo"),
                    "cupo": comision.get("cupo"),
                    "modalidad": _modalidad_comision(comision),
                    "linkVirtual": comision.get("linkVirtual"),
                }
            )
    return comisiones


def _nombres_locaciones_importacion(
    comisiones: list[dict[str, Any]],
) -> list[str]:
    """Lista las locaciones existentes y las nuevas de la planilla.

    Args:
        comisiones: Comisiones parseadas del Excel.

    Returns:
        list[str]: Nombres de locaciones ordenados.
    """
    nombres = [
        locacion.nombre
        for locacion in Locacion.query.order_by(Locacion.nombre).all()
    ]
    for comision in comisiones:
        nombre = comision.get("locacion")
        if nombre and nombre not in nombres:
            nombres.append(nombre)
    return sorted(nombres)


def _docentes_no_registrados(comisiones: list[dict[str, Any]]) -> list[str]:
    """Lista los docentes de la planilla que no estan registrados.

    Args:
        comisiones: Comisiones parseadas del Excel.

    Returns:
        list[str]: Nombres de docentes faltantes.
    """
    faltantes = []
    for comision in comisiones:
        nombre = (comision.get("docente") or "").strip()
        if not nombre or nombre in faltantes:
            continue
        if not _docente_por_nombre(nombre, comision.get("legajo")):
            faltantes.append(nombre)
    return faltantes


def _valor_override(indice: Any, campo: str, actual: Any) -> Any:
    """Lee un override del formulario o conserva el valor parseado.

    Args:
        indice: Indice de la comision en el preview.
        campo: Prefijo del campo del formulario.
        actual: Valor actual de la comision.

    Returns:
        Any: Valor del formulario o el actual si no se envio.
    """
    valor = request.form.get(f"{campo}_{indice}")
    if valor is None:
        return actual
    return valor.strip() or None


def _modalidad_override(comision: dict[str, Any]) -> str:
    """Obtiene la modalidad elegida para una comision.

    Args:
        comision: Comision parseada del Excel.

    Returns:
        str: Modalidad valida elegida o la detectada por el parser.
    """
    indice = comision.get("indice")
    modalidad = (request.form.get(f"modalidad_{indice}") or "").strip()
    if modalidad in MODALIDADES_VALIDAS:
        return modalidad
    return _modalidad_comision(comision)


def _link_virtual_override(
    link: str | None,
    advertencias: dict[str, int],
) -> str | None:
    """Valida el link de una comision virtual.

    Args:
        link: Link virtual elegido.
        advertencias: Contadores a incrementar.

    Returns:
        str | None: Link valido, o ``None`` si falta o es invalido.
    """
    if not link:
        advertencias["sin_link"] += 1
        return None
    if _link_virtual_valido(link):
        return link
    advertencias["link_invalido"] += 1
    return None


def _link_presencial_override(
    comision: dict[str, Any],
    locacion: str | None,
    link: str | None,
    advertencias: dict[str, int],
) -> str | None:
    """Ajusta la locacion y el link de una comision presencial.

    Args:
        comision: Comision a modificar.
        locacion: Locacion elegida.
        link: Link virtual elegido.
        advertencias: Contadores a incrementar.

    Returns:
        str | None: Link definitivo.
    """
    if not locacion:
        comision["aula"] = None
        advertencias["sin_locacion"] += 1
        return link
    if link and not _link_virtual_valido(link):
        advertencias["link_invalido"] += 1
        return None
    return link


def _aplicar_comision(
    comision: dict[str, Any],
    advertencias: dict[str, int],
) -> None:
    """Aplica los overrides del preview a una comision.

    Args:
        comision: Comision a modificar en memoria.
        advertencias: Contadores a incrementar.
    """
    indice = comision.get("indice")
    modalidad = _modalidad_override(comision)
    locacion = _valor_override(indice, "locacion", comision.get("locacion"))
    link = _valor_override(indice, "link", comision.get("linkVirtual"))
    if modalidad == "virtual":
        comision["aula"] = None
        locacion = None
        link = _link_virtual_override(link, advertencias)
    else:
        link = _link_presencial_override(comision, locacion, link, advertencias)
    comision["modalidad"] = modalidad
    comision["locacion"] = locacion
    comision["linkVirtual"] = link
    comision["esVirtual"] = modalidad == "virtual"


def _aplicar_overrides_importacion(datos: dict[str, Any]) -> dict[str, int]:
    """Aplica modalidad, locacion y link elegidos en el preview.

    Args:
        datos: Diccionario parseado que se modifica en memoria.

    Returns:
        dict: Contadores de advertencias para informar al usuario.
    """
    advertencias = {"sin_link": 0, "link_invalido": 0, "sin_locacion": 0}
    for materia in datos.get("materias", []):
        for comision in materia.get("comisiones", []):
            _aplicar_comision(comision, advertencias)
    return advertencias
