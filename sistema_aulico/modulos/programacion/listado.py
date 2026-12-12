"""Listado, filtros y paginacion de asignaciones."""

from __future__ import annotations

from typing import Any

from flask import render_template, request
from flask.typing import ResponseReturnValue
from sqlalchemy.orm import selectinload

from core.blueprint import bp
from core.constantes import (
    MODALIDADES_VALIDAS,
    PAGINACION_MAXIMA,
    PAGINACION_POR_DEFECTO,
)
from data.modelos import (
    Asignacion,
    Aula,
    Carrera,
    Docente,
    Locacion,
    Materia,
    Periodo,
    db,
)

ORDENES_ASIGNACIONES = {
    "dia": (Asignacion.dia_semana, Asignacion.hora_inicio),
    "materia": (Asignacion.materia_codigo,),
    "docente": (Asignacion.docente_responsable,),
    "aula": (Asignacion.id_aula,),
    "carrera": (Asignacion.idCarrera,),
}

CAMPOS_FILTRO_ASIGNACION = (
    ("tipo", Asignacion.tipo_uso),
    ("dia", Asignacion.dia_semana),
    ("carrera", Asignacion.idCarrera),
    ("docente", Asignacion.id_docente),
    ("modalidad", Asignacion.modalidad),
    ("periodo", Asignacion.idPeriodo),
    ("materia", Asignacion.idMateria),
)


def _filtros_listado() -> dict[str, Any]:
    """Lee los filtros del listado de asignaciones.

    Returns:
        dict: Filtros normalizados.
    """
    modalidad = request.args.get("modalidad")
    if modalidad not in MODALIDADES_VALIDAS:
        modalidad = None
    return {
        "locacion": request.args.get("locacion", type=int),
        "tipo": request.args.get("tipo"),
        "dia": request.args.get("dia", type=int),
        "q": request.args.get("q", "").strip(),
        "sin_aula": request.args.get("sin_aula") == "1",
        "carrera": request.args.get("carrera", type=int),
        "docente": request.args.get("docente", type=int),
        "modalidad": modalidad,
        "periodo": request.args.get("periodo", type=int),
        "materia": request.args.get("materia", type=int),
        "anio_plan": request.args.get("anioPlan", type=int),
        "sin_docente": request.args.get("sin_docente") == "1",
        "orden": request.args.get("orden", "dia"),
        "dir": request.args.get("dir") == "desc",
    }


def _query_ubicacion(query: Any, filtros: dict[str, Any]) -> Any:
    """Aplica el filtro de aula o locacion a la consulta.

    Args:
        query: Consulta SQLAlchemy.
        filtros: Filtros del listado.

    Returns:
        Any: Consulta filtrada.
    """
    if filtros["sin_aula"]:
        return query.filter(Asignacion.id_aula.is_(None))
    if filtros["locacion"]:
        return query.join(Aula).filter(Aula.id_locacion == filtros["locacion"])
    return query


def _query_filtros_simples(query: Any, filtros: dict[str, Any]) -> Any:
    """Aplica los filtros de igualdad a la consulta.

    Args:
        query: Consulta SQLAlchemy.
        filtros: Filtros del listado.

    Returns:
        Any: Consulta filtrada.
    """
    for clave, columna in CAMPOS_FILTRO_ASIGNACION:
        valor = filtros[clave]
        if valor:
            query = query.filter(columna == valor)
    return query


def _query_busqueda(query: Any, texto: str) -> Any:
    """Aplica la busqueda de texto a la consulta.

    Args:
        query: Consulta SQLAlchemy.
        texto: Texto a buscar.

    Returns:
        Any: Consulta filtrada.
    """
    if not texto:
        return query
    patron = f"%{texto}%"
    return query.filter(
        db.or_(
            Asignacion.materia_codigo.ilike(patron),
            Asignacion.evento_codigo.ilike(patron),
            Asignacion.docente_responsable.ilike(patron),
            Asignacion.materia.has(
                db.or_(
                    Materia.nombre.ilike(patron),
                    Materia.codigoSiu.ilike(patron),
                    Materia.carrera.has(Carrera.nombre.ilike(patron)),
                )
            ),
            Asignacion.aula.has(
                db.or_(
                    Aula.nombre.ilike(patron),
                    Aula.locacion.has(Locacion.nombre.ilike(patron)),
                )
            ),
            Asignacion.docente.has(Docente.nombre.ilike(patron)),
        )
    )


def _query_listado(filtros: dict[str, Any]) -> Any:
    """Arma la consulta completa del listado de asignaciones.

    Args:
        filtros: Filtros del listado.

    Returns:
        Any: Consulta con todos los filtros aplicados.
    """
    query = Asignacion.query.options(
        selectinload(Asignacion.aula).selectinload(Aula.locacion),
        selectinload(Asignacion.docente),
        selectinload(Asignacion.materia).selectinload(Materia.carrera),
        selectinload(Asignacion.materia).selectinload(Materia.periodo_dictado),
        selectinload(Asignacion.dictado),
    )
    query = _query_ubicacion(query, filtros)
    query = _query_filtros_simples(query, filtros)
    if filtros["anio_plan"]:
        query = query.filter(
            Asignacion.materia.has(Materia.anioPlan == filtros["anio_plan"])
        )
    if filtros["sin_docente"]:
        query = query.filter(Asignacion.id_docente.is_(None))
    return _query_busqueda(query, filtros["q"])


def _texto_filtro(valor: Any) -> Any:
    """Convierte un filtro vacio en cadena vacia.

    Args:
        valor: Valor del filtro.

    Returns:
        Any: Valor original o cadena vacia.
    """
    return valor or ""


def _filtros_url(filtros: dict[str, Any]) -> dict[str, Any]:
    """Prepara los filtros para conservarlos en la paginacion.

    Args:
        filtros: Filtros del listado.

    Returns:
        dict: Filtros serializables.
    """
    return {
        "locacion": _texto_filtro(filtros["locacion"]),
        "tipo": _texto_filtro(filtros["tipo"]),
        "dia": _texto_filtro(filtros["dia"]),
        "q": filtros["q"],
        "sin_aula": filtros["sin_aula"],
        "carrera": _texto_filtro(filtros["carrera"]),
        "docente": _texto_filtro(filtros["docente"]),
        "modalidad": _texto_filtro(filtros["modalidad"]),
        "periodo": _texto_filtro(filtros["periodo"]),
        "materia": _texto_filtro(filtros["materia"]),
        "anioPlan": _texto_filtro(filtros["anio_plan"]),
        "sin_docente": filtros["sin_docente"],
        "orden": filtros["orden"],
        "dir": "desc" if filtros["dir"] else "asc",
    }


def _ordenar_asignaciones(
    query: Any,
    orden: str,
    descendente: bool,
) -> Any:
    """Aplica el orden elegido a la consulta de asignaciones.

    Args:
        query: Consulta SQLAlchemy.
        orden: Campo de orden solicitado.
        descendente: Si es verdadero, ordena de mayor a menor.

    Returns:
        Any: Consulta ordenada.
    """
    columnas = ORDENES_ASIGNACIONES.get(orden, ORDENES_ASIGNACIONES["dia"])
    if descendente:
        columnas = tuple(columna.desc() for columna in columnas)
    return query.order_by(*columnas)


@bp.route("/asignaciones")
def asignaciones() -> ResponseReturnValue:
    """Lista las asignaciones con filtros y paginacion.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    filtros = _filtros_listado()
    perPage = min(
        max(
            request.args.get("per_page", PAGINACION_POR_DEFECTO, type=int),
            1,
        ),
        PAGINACION_MAXIMA,
    )
    pagina = _ordenar_asignaciones(
        _query_listado(filtros),
        filtros["orden"],
        filtros["dir"],
    ).paginate(
        page=request.args.get("page", 1, type=int),
        per_page=perPage,
        error_out=False,
    )
    return render_template(
        "scheduling/asignaciones.html",
        asignaciones=pagina.items,
        locaciones=Locacion.query.order_by(Locacion.nombre).all(),
        carreras=Carrera.query.order_by(Carrera.nombre).all(),
        docentes=Docente.query.order_by(Docente.nombre).all(),
        materias=Materia.query.order_by(Materia.codigoSiu).all(),
        periodos=Periodo.query.order_by(
            Periodo.anio.desc(), Periodo.cuatrimestre.desc()
        ).all(),
        aulas=Aula.query.order_by(Aula.nombre).all(),
        filtro_locacion=filtros["locacion"],
        filtro_tipo=filtros["tipo"],
        filtro_dia=filtros["dia"],
        filtro_q=filtros["q"],
        filtro_sin_aula=filtros["sin_aula"],
        filtro_carrera=filtros["carrera"],
        filtro_docente=filtros["docente"],
        filtro_modalidad=filtros["modalidad"],
        filtro_periodo=filtros["periodo"],
        filtro_materia=filtros["materia"],
        filtro_anio_plan=filtros["anio_plan"],
        filtro_sin_docente=filtros["sin_docente"],
        anios_plan=[
            fila[0]
            for fila in db.session.query(Materia.anioPlan)
            .filter(Materia.anioPlan.isnot(None))
            .distinct()
            .order_by(Materia.anioPlan)
            .all()
        ],
        filtro_orden=filtros["orden"],
        filtro_dir="desc" if filtros["dir"] else "asc",
        paginacion=pagina,
        total=pagina.total,
        filtros=_filtros_url(filtros),
    )
