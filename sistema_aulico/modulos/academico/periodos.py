"""Rutas y validaciones de periodos academicos."""

from __future__ import annotations

from datetime import date
from typing import Any

from flask import flash, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.constantes import (
    FIN_PRIMER_CUATRIMESTRE,
    FIN_SEGUNDO_CUATRIMESTRE,
    MESES_POR_CUATRIMESTRE,
)
from core.utilidades import DatoInvalido, _entero_formulario, _fecha_formulario
from data.modelos import Periodo, db

ANIO_MINIMO_PERIODO = 2026
ANIOS_FUTUROS_PERIODO = 10
TIPOS_PERIODO = {
    0: "Anual",
    1: "1er cuatrimestre",
    2: "2do cuatrimestre",
}


def _tipo_periodo() -> int | None:
    """Lee el tipo de periodo del formulario.

    Acepta ``tipo`` y, por compatibilidad, ``cuatrimestre``.

    Returns:
        int | None: Tipo de periodo, ``-1`` si es invalido o ``None`` si falta.
    """
    valor = request.form.get("tipo")
    if valor is None:
        valor = request.form.get("cuatrimestre")
    if valor is None or valor == "":
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        return -1


def _nombre_periodo(anio: int | None, tipo: int | None) -> str:
    """Genera el nombre visible de un periodo.

    Args:
        anio: Año del periodo.
        tipo: 0 para anual, 1 o 2 para cuatrimestre.

    Returns:
        str: Nombre generado, o cadena vacía si faltan datos.
    """
    if not anio or tipo not in TIPOS_PERIODO:
        return ""
    return f"{TIPOS_PERIODO[tipo]} {anio}"


def _datos_formulario_periodo() -> dict[str, Any]:
    """Lee y normaliza los campos del formulario de periodo.

    Returns:
        dict: Datos listos para crear o actualizar un Periodo.
    """
    inicio = request.form.get("fecha_inicio", "").strip()
    fin = request.form.get("fecha_fin", "").strip()
    try:
        anio = _entero_formulario("anio")
    except DatoInvalido:
        anio = None
    try:
        fechaInicio = _fecha_formulario("fecha_inicio") if inicio else None
        fechaFin = _fecha_formulario("fecha_fin") if fin else None
    except DatoInvalido:
        fechaInicio = None
        fechaFin = None
    tipo = _tipo_periodo()
    return {
        "nombre": _nombre_periodo(anio, tipo),
        "anio": anio,
        "cuatrimestre": tipo,
        "fecha_inicio": fechaInicio,
        "fecha_fin": fechaFin,
    }


def _error_fechas_periodo(datos: dict[str, Any]) -> str | None:
    """Valida el año y las fechas de un periodo.

    Args:
        datos: Datos normalizados del formulario.

    Returns:
        str | None: Mensaje de error, o None si es valido.
    """
    anio = datos.get("anio")
    if not anio:
        return "El año del período es obligatorio."
    if not datos.get("fecha_inicio") or not datos.get("fecha_fin"):
        return "Las fechas de inicio y fin son obligatorias."
    if anio < ANIO_MINIMO_PERIODO:
        return f"El año del período debe ser {ANIO_MINIMO_PERIODO} o posterior."
    if datos["fecha_inicio"].year != anio:
        return f"La fecha de inicio debe pertenecer al año {anio}."
    if datos["fecha_fin"].year != anio:
        return f"La fecha de fin debe pertenecer al año {anio}."
    if datos["fecha_fin"] < datos["fecha_inicio"]:
        return "La fecha de fin no puede ser anterior a la de inicio."
    return None


def _error_duplicado_periodo(
    anio: int,
    cuatrimestre: int,
    nombre: str,
    id_periodo: int | None,
) -> str | None:
    """Valida que no exista otro periodo con el mismo año/tipo o nombre.

    Args:
        anio: Año del periodo.
        cuatrimestre: Tipo de periodo.
        nombre: Nombre generado.
        id_periodo: ID del periodo en edicion, para excluirse.

    Returns:
        str | None: Mensaje de error, o None si es valido.
    """
    consulta = Periodo.query.filter_by(
        anio=anio,
        cuatrimestre=cuatrimestre,
    )
    if id_periodo:
        consulta = consulta.filter(Periodo.idPeriodo != id_periodo)
    if consulta.first():
        return "Ya existe un período para ese año y tipo."
    consultaNombre = Periodo.query.filter_by(nombre=nombre)
    if id_periodo:
        consultaNombre = consultaNombre.filter(Periodo.idPeriodo != id_periodo)
    if consultaNombre.first():
        return "Ya existe un período con ese nombre."
    return None


def _error_periodo(
    datos: dict[str, Any],
    id_periodo: int | None = None,
) -> str | None:
    """Valida los datos de un periodo.

    Args:
        datos: Datos normalizados del formulario.
        id_periodo: ID del periodo en edicion, para excluirse.

    Returns:
        str | None: Mensaje de error, o None si es valido.
    """
    if not datos["nombre"]:
        return "No se pudo generar el nombre del período."
    if datos["cuatrimestre"] not in TIPOS_PERIODO:
        return (
            "El tipo de período debe ser Anual, 1er cuatrimestre o "
            "2do cuatrimestre."
        )
    error = _error_fechas_periodo(datos)
    if error:
        return error
    return _error_duplicado_periodo(
        datos["anio"],
        datos["cuatrimestre"],
        datos["nombre"],
        id_periodo,
    )


def _fechas_cuatrimestre(
    anio: int,
    cuatrimestre: int,
) -> tuple[date, date]:
    """Calcula fechas genericas para un cuatrimestre.

    Args:
        anio: Ano del periodo.
        cuatrimestre: Numero de cuatrimestre (1 o 2).

    Returns:
        tuple: Fecha de inicio y fecha de fin.
    """
    if cuatrimestre == 0:
        return date(anio, 1, 1), date(
            anio,
            MESES_POR_CUATRIMESTRE * 2,
            FIN_SEGUNDO_CUATRIMESTRE,
        )
    inicio = date(
        anio,
        (cuatrimestre - 1) * MESES_POR_CUATRIMESTRE + 1,
        1,
    )
    if cuatrimestre == 1:
        fin = date(anio, MESES_POR_CUATRIMESTRE, FIN_PRIMER_CUATRIMESTRE)
    else:
        fin = date(
            anio,
            MESES_POR_CUATRIMESTRE * 2,
            FIN_SEGUNDO_CUATRIMESTRE,
        )
    return inicio, fin


def _fechas_periodo(periodo: Periodo | None) -> tuple[date, date]:
    """Calcula las fechas de inicio y fin de un periodo.

    Usa las fechas reales del periodo cuando estan cargadas y, si no,
    cae en un calculo generico por cuatrimestre.

    Args:
        periodo: Periodo consultado.

    Returns:
        tuple: Fecha de inicio y fecha de fin.
    """
    if not periodo:
        return date.today(), date.today()
    if periodo.fecha_inicio and periodo.fecha_fin:
        return periodo.fecha_inicio, periodo.fecha_fin
    return _fechas_cuatrimestre(periodo.anio, periodo.cuatrimestre)


@bp.route("/periodos")
def periodos() -> ResponseReturnValue:
    """Lista los periodos y permite editar sus fechas.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    lista = Periodo.query.order_by(
        Periodo.anio.desc(), Periodo.cuatrimestre.desc()
    ).all()
    anioTope = max(
        date.today().year + ANIOS_FUTUROS_PERIODO,
        ANIO_MINIMO_PERIODO + ANIOS_FUTUROS_PERIODO,
    )
    anios = list(range(ANIO_MINIMO_PERIODO, anioTope + 1))
    anioSugerido = request.args.get("anio", type=int)
    if anioSugerido not in anios:
        anioSugerido = anios[0]
    return render_template(
        "academic/periodos.html",
        periodos=lista,
        tipos_periodo=TIPOS_PERIODO,
        anios=anios,
        anio_sugerido=anioSugerido,
        anio_minimo=ANIO_MINIMO_PERIODO,
    )


@bp.route("/periodos", methods=["POST"])
def nuevo_periodo() -> ResponseReturnValue:
    """Crea un periodo con fechas reales.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    datos = _datos_formulario_periodo()
    error = _error_periodo(datos)
    if error:
        flash(error, "error")
        return redirect(url_for("main.periodos"))
    periodo = Periodo(**datos)
    db.session.add(periodo)
    db.session.commit()
    flash(f"Período '{periodo.nombre}' creado.", "success")
    return redirect(url_for("main.periodos"))


@bp.route("/periodos/<int:id>/editar", methods=["POST"])
def editar_periodo(id: int) -> ResponseReturnValue:
    """Actualiza las fechas de un periodo existente.

    Args:
        id: ID del periodo a editar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    periodo = db.get_or_404(Periodo, id)
    datos = _datos_formulario_periodo()
    error = _error_periodo(datos, id_periodo=id)
    if error:
        flash(error, "error")
        return redirect(url_for("main.periodos"))
    for campo, valor in datos.items():
        setattr(periodo, campo, valor)
    db.session.commit()
    flash("Período actualizado.", "success")
    return redirect(url_for("main.periodos"))
