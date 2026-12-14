"""Rutas y servicio de dictados de materias por periodo."""

from __future__ import annotations

from typing import Any

from flask import (
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.typing import ResponseReturnValue
from sqlalchemy.orm import selectinload

from core.blueprint import bp
from core.constantes import CUPO_MAXIMO, MODALIDADES_VALIDAS
from core.utilidades import _entero_opcional
from data.modelos import (
    Asignacion,
    DictadoMateria,
    Docente,
    Materia,
    Periodo,
    db,
)

COMISIONES_SUGERIDAS = ("1", "2", "3", "A", "B", "C", "Única")


def _datos_formulario_dictado() -> dict[str, Any]:
    """Lee y normaliza el formulario de un dictado.

    Returns:
        dict: Datos listos para crear o actualizar un dictado.
    """
    comision = request.form.get("comision", "").strip() or "Única"
    return {
        "idMateria": request.form.get("idMateria", type=int),
        "idPeriodo": request.form.get("idPeriodo", type=int),
        "id_docente": request.form.get("id_docente", type=int),
        "id_auxiliar": request.form.get("id_auxiliar", type=int),
        "comision": comision,
        "cupo": _entero_opcional(request.form.get("cupo")),
        "modalidad": request.form.get("modalidad", "presencial"),
        "activo": "activo" in request.form,
        "observaciones": (
            request.form.get("observaciones", "").strip() or None
        ),
    }


def _error_basico_dictado(datos: dict[str, Any]) -> str | None:
    """Valida modalidad y cupo de un dictado.

    Args:
        datos: Datos normalizados.

    Returns:
        str | None: Mensaje de error, o ``None`` si es válido.
    """
    if datos["modalidad"] not in MODALIDADES_VALIDAS:
        return "La modalidad del dictado no es válida."
    if datos["cupo"] is not None and not 1 <= datos["cupo"] <= CUPO_MAXIMO:
        return f"El cupo debe estar entre 1 y {CUPO_MAXIMO}."
    return None


def _error_personas_dictado(
    datos: dict[str, Any],
) -> str | None:
    """Valida docente y auxiliar de un dictado.

    Args:
        datos: Datos normalizados.

    Returns:
        str | None: Mensaje de error, o ``None`` si es válido.
    """
    docente = (
        db.session.get(Docente, datos["id_docente"])
        if datos["id_docente"]
        else None
    )
    auxiliar = (
        db.session.get(Docente, datos["id_auxiliar"])
        if datos["id_auxiliar"]
        else None
    )
    if datos["id_docente"] and not docente:
        return "El docente seleccionado no existe."
    if datos["id_auxiliar"] and not auxiliar:
        return "El auxiliar seleccionado no existe."
    if docente and auxiliar and docente.id_docente == auxiliar.id_docente:
        return "El auxiliar no puede ser la misma persona que el docente."
    return None


def _error_duplicado_dictado(
    datos: dict[str, Any],
    id_dictado: int | None,
) -> str | None:
    """Valida que no exista otro dictado con la misma clave.

    Args:
        datos: Datos normalizados.
        id_dictado: ID del dictado en edición.

    Returns:
        str | None: Mensaje de error, o ``None`` si no hay duplicado.
    """
    consulta = DictadoMateria.query.filter_by(
        idMateria=datos["idMateria"],
        idPeriodo=datos["idPeriodo"],
        comision=datos["comision"],
    )
    if id_dictado:
        consulta = consulta.filter(DictadoMateria.idDictado != id_dictado)
    if consulta.first():
        return "Ya existe un dictado para esa materia, período y comisión."
    return None


def _error_dictado(
    datos: dict[str, Any],
    id_dictado: int | None = None,
) -> str | None:
    """Valida los datos de un dictado.

    Args:
        datos: Datos normalizados.
        id_dictado: ID del dictado en edición.

    Returns:
        str | None: Mensaje de error, o ``None`` si es válido.
    """
    materia = (
        db.session.get(Materia, datos["idMateria"])
        if datos["idMateria"]
        else None
    )
    if not materia:
        return "Debés seleccionar una materia."
    periodo = (
        db.session.get(Periodo, datos["idPeriodo"])
        if datos["idPeriodo"]
        else None
    )
    if not periodo:
        return "Debés seleccionar un período."
    errorBasico = _error_basico_dictado(datos)
    if errorBasico:
        return errorBasico
    errorPersonas = _error_personas_dictado(datos)
    if errorPersonas:
        return errorPersonas
    return _error_duplicado_dictado(datos, id_dictado)


def _contexto_dictado(
    dictado: DictadoMateria | None = None,
    errores: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Arma el contexto del formulario de dictado.

    Args:
        dictado: Dictado en edición, o ``None`` para alta.
        errores: Errores por campo.

    Returns:
        dict: Contexto para la plantilla.
    """
    return {
        "dictado": dictado,
        "materias": Materia.query.options(selectinload(Materia.carrera))
        .order_by(Materia.nombre)
        .all(),
        "periodos": Periodo.query.order_by(
            Periodo.anio.desc(), Periodo.cuatrimestre
        ).all(),
        "docentes": Docente.query.options(selectinload(Docente.carreras))
        .order_by(Docente.nombre)
        .all(),
        "comisiones_sugeridas": COMISIONES_SUGERIDAS,
        "errores_campos": errores or {},
        "errores_resumen": list(dict.fromkeys((errores or {}).values())),
    }


def _dictado_de_asignacion(
    asignacion: Asignacion,
    comision: str,
) -> DictadoMateria:
    """Crea un dictado usando los valores por defecto de la asignación.

    Args:
        asignacion: Asignación de origen.
        comision: Comisión calculada.

    Returns:
        DictadoMateria: Dictado creado.
    """
    dictado = DictadoMateria(
        idMateria=asignacion.idMateria,
        idPeriodo=asignacion.idPeriodo,
        id_docente=asignacion.id_docente,
        comision=comision,
        cupo=asignacion.cupo,
        modalidad=asignacion.modalidad or "presencial",
        activo=True,
    )
    db.session.add(dictado)
    db.session.flush()
    return dictado


def _completar_dictado(
    dictado: DictadoMateria,
    asignacion: Asignacion,
) -> None:
    """Completa los valores vacíos del dictado desde la asignación.

    Args:
        dictado: Dictado existente.
        asignacion: Asignación de origen.
    """
    if dictado.id_docente is None and asignacion.id_docente:
        dictado.id_docente = asignacion.id_docente
    if dictado.cupo is None and asignacion.cupo:
        dictado.cupo = asignacion.cupo


def _vincular_dictado(asignacion: Asignacion) -> None:
    """Vincula una asignación con su dictado, creándolo si falta.

    Args:
        asignacion: Asignación ya vinculada a materia y período.
    """
    if not asignacion.idMateria or not asignacion.idPeriodo:
        asignacion.idDictado = None
        return
    comision = (asignacion.tipoComision or "").strip() or "Única"
    dictado = DictadoMateria.query.filter_by(
        idMateria=asignacion.idMateria,
        idPeriodo=asignacion.idPeriodo,
        comision=comision,
    ).first()
    if dictado is None:
        dictado = _dictado_de_asignacion(asignacion, comision)
    else:
        _completar_dictado(dictado, asignacion)
    asignacion.idDictado = dictado.idDictado


def _aplicar_propagacion(
    dictado: DictadoMateria,
    *,
    docente: bool,
    cupo: bool,
    modalidad: bool,
) -> None:
    """Propaga valores del dictado a sus asignaciones si se solicita.

    Args:
        dictado: Dictado con los valores actualizados.
        docente: Propagar el docente responsable.
        cupo: Propagar el cupo.
        modalidad: Propagar la modalidad.
    """
    for asignacion in dictado.asignaciones:
        if docente:
            asignacion.id_docente = dictado.id_docente
            asignacion.docente_responsable = (
                dictado.docente.nombre if dictado.docente else None
            )
        if cupo:
            asignacion.cupo = dictado.cupo
        if modalidad:
            asignacion.modalidad = dictado.modalidad


def _guardar_dictado(
    dictado: DictadoMateria | None,
    datos: dict[str, Any],
) -> DictadoMateria:
    """Crea o actualiza un dictado con los datos del formulario.

    Args:
        dictado: Dictado existente o ``None``.
        datos: Datos normalizados.

    Returns:
        DictadoMateria: Instancia guardada.
    """
    if dictado is None:
        dictado = DictadoMateria()
        db.session.add(dictado)
    for campo, valor in datos.items():
        setattr(dictado, campo, valor)
    db.session.flush()
    return dictado


@bp.route("/dictados")
def dictados() -> ResponseReturnValue:
    """Lista los dictados con filtros académicos.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    filtroMateria = request.args.get("materia", type=int)
    filtroPeriodo = request.args.get("periodo", type=int)
    filtroActivo = request.args.get("activo", "")
    query = DictadoMateria.query.options(
        selectinload(DictadoMateria.materia).selectinload(Materia.carrera),
        selectinload(DictadoMateria.periodo),
        selectinload(DictadoMateria.docente),
        selectinload(DictadoMateria.asignaciones),
    )
    if filtroMateria:
        query = query.filter(DictadoMateria.idMateria == filtroMateria)
    if filtroPeriodo:
        query = query.filter(DictadoMateria.idPeriodo == filtroPeriodo)
    if filtroActivo == "1":
        query = query.filter(DictadoMateria.activo.is_(True))
    elif filtroActivo == "0":
        query = query.filter(DictadoMateria.activo.is_(False))
    lista = query.order_by(
        DictadoMateria.activo.desc(), DictadoMateria.idDictado.desc()
    ).all()
    return render_template(
        "academic/dictados.html",
        dictados=lista,
        materias=Materia.query.order_by(Materia.nombre).all(),
        periodos=Periodo.query.order_by(
            Periodo.anio.desc(), Periodo.cuatrimestre
        ).all(),
        filtro_materia=filtroMateria,
        filtro_periodo=filtroPeriodo,
        filtro_activo=filtroActivo,
        total=len(lista),
    )


@bp.route("/dictados/nuevo", methods=["GET", "POST"])
def nuevo_dictado() -> ResponseReturnValue:
    """Crea un dictado de materia.

    Returns:
        ResponseReturnValue: Formulario o redirección.
    """
    if request.method != "POST":
        return render_template(
            "academic/dictado_form.html", **_contexto_dictado()
        )
    datos = _datos_formulario_dictado()
    error = _error_dictado(datos)
    if error:
        return render_template(
            "academic/dictado_form.html",
            **_contexto_dictado(errores={"general": error}),
        )
    dictado = _guardar_dictado(None, datos)
    db.session.commit()
    flash(f"Dictado de {dictado.materia.nombre} creado.", "success")
    return redirect(url_for("main.dictados"))


@bp.route("/dictados/<int:id>/editar", methods=["GET", "POST"])
def editar_dictado(id: int) -> ResponseReturnValue:
    """Edita un dictado y permite propagar sus datos.

    Args:
        id: ID del dictado.

    Returns:
        ResponseReturnValue: Formulario o redirección.
    """
    dictado = db.get_or_404(DictadoMateria, id)
    if request.method != "POST":
        return render_template(
            "academic/dictado_form.html",
            **_contexto_dictado(dictado=dictado),
        )
    datos = _datos_formulario_dictado()
    error = _error_dictado(datos, id_dictado=id)
    if error:
        return render_template(
            "academic/dictado_form.html",
            **_contexto_dictado(dictado, errores={"general": error}),
        )
    _guardar_dictado(dictado, datos)
    _aplicar_propagacion(
        dictado,
        docente="propagar_docente" in request.form,
        cupo="propagar_cupo" in request.form,
        modalidad="propagar_modalidad" in request.form,
    )
    db.session.commit()
    flash("Dictado actualizado.", "success")
    return redirect(url_for("main.dictados"))


@bp.route("/dictados/<int:id>/eliminar", methods=["POST"])
def eliminar_dictado(id: int) -> ResponseReturnValue:
    """Elimina un dictado vacío.

    Args:
        id: ID del dictado.

    Returns:
        ResponseReturnValue: Redirección al listado.
    """
    dictado = db.get_or_404(DictadoMateria, id)
    if dictado.asignaciones:
        flash(
            "No se puede eliminar: el dictado tiene asignaciones. "
            "Eliminá o reasigná sus clases primero.",
            "error",
        )
        return redirect(url_for("main.dictados"))
    db.session.delete(dictado)
    db.session.commit()
    flash("Dictado eliminado.", "success")
    return redirect(url_for("main.dictados"))
