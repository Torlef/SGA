"""Rutas de locaciones y sus horarios de apertura."""

from __future__ import annotations

from flask import flash, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue
from sqlalchemy.exc import IntegrityError

from core.blueprint import bp
from core.utilidades import hora_a_minutos, normalizar_texto
from data.modelos import (
    DIAS_SEMANA,
    Asignacion,
    Aula,
    Docente,
    HorarioLocacion,
    Locacion,
    Reporte,
    db,
)
from data.respaldos import _crear_respaldo


def _render_formulario_locacion(
    locacion: Locacion | None,
    errores: dict[str, str] | None = None,
) -> ResponseReturnValue:
    """Renderiza el formulario de locacion con errores por campo.

    Args:
        locacion: Locacion en edicion, o None para alta.
        errores: Mensajes de error por campo.

    Returns:
        ResponseReturnValue: Formulario renderizado.
    """
    erroresCampos = errores or {}
    return render_template(
        "spaces/locacion_form.html",
        locacion=locacion,
        errores_campos=erroresCampos,
        errores_resumen=list(dict.fromkeys(erroresCampos.values())),
    )


def _error_horarios_formulario() -> str | None:
    """Valida los horarios cargados en el formulario de locacion.

    Returns:
        str | None: Mensaje de error, o None si los horarios son validos.
    """
    dias = request.form.getlist("dia_semana[]")
    aperturas = request.form.getlist("hora_apertura[]")
    cierres = request.form.getlist("hora_cierre[]")
    diasCargados = [dia for dia in dias if dia]
    if len(diasCargados) != len(set(diasCargados)):
        return (
            "No se puede cargar el mismo día más de una vez "
            "en la misma locación."
        )
    for dia, apertura, cierre in zip(dias, aperturas, cierres, strict=False):
        if not (dia and apertura and cierre):
            continue
        try:
            inicio = hora_a_minutos(apertura)
            fin = hora_a_minutos(cierre)
        except (ValueError, IndexError):
            return "Los horarios deben tener el formato HH:MM."
        if inicio >= fin:
            nombreDia = DIAS_SEMANA.get(int(dia), dia)
            return (
                "El horario de cierre debe ser posterior a la apertura "
                f"({nombreDia})."
            )
    return None


def _guardar_horarios_locacion(id_locacion: int) -> None:
    """Agrega los horarios de apertura y cierre cargados en el formulario.

    Args:
        id_locacion: ID de la locacion a la que pertenecen los horarios.
    """
    dias = request.form.getlist("dia_semana[]")
    aperturas = request.form.getlist("hora_apertura[]")
    cierres = request.form.getlist("hora_cierre[]")
    for dia, apertura, cierre in zip(dias, aperturas, cierres, strict=False):
        if dia and apertura and cierre:
            db.session.add(
                HorarioLocacion(
                    id_locacion=id_locacion,
                    dia_semana=int(dia),
                    hora_apertura=apertura,
                    hora_cierre=cierre,
                )
            )


def _locacion_duplicada(
    nombre: str,
    id_excluido: int | None = None,
) -> Locacion | None:
    """Busca una locacion con un nombre equivalente al propuesto.

    Compara ignorando tildes y mayusculas, de modo que ``Tacuarí`` impide
    crear ``tacuari`` o ``TACUARI``. Un sufijo distinto (por ejemplo
    ``Anasagasti 2``) se considera un nombre diferente.

    Args:
        nombre: Nombre propuesto.
        id_excluido: ID de la locacion en edicion, para no compararse a
            si misma.

    Returns:
        Locacion | None: Locacion en conflicto, o ``None`` si no existe.
    """
    objetivo = normalizar_texto(nombre)
    for candidata in Locacion.query.all():
        if id_excluido is not None and candidata.id_locacion == id_excluido:
            continue
        if normalizar_texto(candidata.nombre) == objetivo:
            return candidata
    return None


@bp.route("/locaciones")
def locaciones() -> ResponseReturnValue:
    """Lista todas las locaciones registradas.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    todas = Locacion.query.order_by(Locacion.nombre).all()
    return render_template("spaces/locaciones.html", locaciones=todas)


@bp.route("/locaciones/nueva", methods=["GET", "POST"])
def nueva_locacion() -> ResponseReturnValue:
    """Crea una locacion con sus horarios de apertura.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        direccion = request.form["direccion"].strip()
        preferenciaUso = request.form.get("preferencia_uso", "").strip()
        if _locacion_duplicada(nombre):
            return _render_formulario_locacion(
                None,
                {
                    "nombre": (
                        "Ya existe una locación con un nombre igual o "
                        "similar (sin distinguir tildes ni mayúsculas). "
                        "Cambiá el nombre."
                    )
                },
            )
        errorHorarios = _error_horarios_formulario()
        if errorHorarios:
            return _render_formulario_locacion(
                None, {"horarios": errorHorarios}
            )
        loc = Locacion(
            nombre=nombre,
            direccion=direccion,
            preferencia_uso=preferenciaUso or None,
        )
        db.session.add(loc)
        db.session.flush()
        _guardar_horarios_locacion(loc.id_locacion)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return _render_formulario_locacion(
                None,
                {
                    "horarios": (
                        "No se pudo crear la locación: revisá los horarios "
                        "cargados."
                    )
                },
            )
        flash(f"Locación '{nombre}' creada correctamente.", "success")
        return redirect(url_for("main.locaciones"))
    return _render_formulario_locacion(None)


@bp.route("/locaciones/<int:id>/editar", methods=["GET", "POST"])
def editar_locacion(id: int) -> ResponseReturnValue:
    """Edita los datos y horarios de una locacion.

    Args:
        id: ID de la locacion a editar.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    loc = db.get_or_404(Locacion, id)
    if request.method == "POST":
        nombre = request.form["nombre"].strip()
        duplicada = _locacion_duplicada(nombre, id_excluido=id)
        if duplicada:
            return _render_formulario_locacion(
                loc,
                {
                    "nombre": (
                        "Ya existe otra locación con un nombre igual o "
                        "similar (sin distinguir tildes ni mayúsculas). "
                        "Cambiá el nombre."
                    )
                },
            )
        errorHorarios = _error_horarios_formulario()
        if errorHorarios:
            return _render_formulario_locacion(loc, {"horarios": errorHorarios})
        loc.nombre = nombre
        loc.direccion = request.form["direccion"].strip()
        loc.preferencia_uso = (
            request.form.get("preferencia_uso", "").strip() or None
        )
        HorarioLocacion.query.filter_by(id_locacion=id).delete()
        _guardar_horarios_locacion(id)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return _render_formulario_locacion(
                loc,
                {
                    "horarios": (
                        "No se pudo actualizar la locación: revisá los "
                        "horarios cargados."
                    )
                },
            )
        flash("Locación actualizada.", "success")
        return redirect(url_for("main.locaciones"))
    return _render_formulario_locacion(loc)


@bp.route("/locaciones/<int:id>/eliminar", methods=["GET", "POST"])
def eliminar_locacion(id: int) -> ResponseReturnValue:
    """Muestra el alcance del borrado y la eliminacion con confirmacion.

    Args:
        id: ID de la locacion a eliminar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    loc = db.get_or_404(Locacion, id)
    aulas = loc.aulas
    idsAulas = [aula.id_aula for aula in aulas]
    asignaciones = (
        Asignacion.query.filter(Asignacion.id_aula.in_(idsAulas)).all()
        if idsAulas
        else []
    )
    docentes = (
        Docente.query.filter(
            Docente.aulas_preferidas.any(Aula.id_aula.in_(idsAulas))
        ).all()
        if idsAulas
        else []
    )
    adyacentes = (
        Aula.query.filter(
            db.or_(
                Aula.id_aula_adyacente.in_(idsAulas),
                Aula.id_aula_adyacente2.in_(idsAulas),
            )
        ).all()
        if idsAulas
        else []
    )
    if request.method == "POST":
        if request.form.get("confirmar") != "si":
            flash("Debes confirmar la eliminación.", "error")
            return redirect(url_for("main.eliminar_locacion", id=id))
        _crear_respaldo(
            f"locacion_{id}",
            detalle=f"Antes de eliminar locación '{loc.nombre}'",
        )
        if idsAulas:
            Aula.query.filter(Aula.id_aula_adyacente.in_(idsAulas)).update(
                {"id_aula_adyacente": None}, synchronize_session=False
            )
            Aula.query.filter(Aula.id_aula_adyacente2.in_(idsAulas)).update(
                {"id_aula_adyacente2": None}, synchronize_session=False
            )
        Reporte.query.filter_by(idLocacion=id).delete(synchronize_session=False)
        db.session.delete(loc)
        db.session.commit()
        flash(f"Locación '{loc.nombre}' eliminada.", "success")
        return redirect(url_for("main.locaciones"))
    return render_template(
        "spaces/confirmar_eliminacion.html",
        tipo="locación",
        nombre=loc.nombre,
        aulas=aulas,
        asignaciones=asignaciones,
        horarios=loc.horarios,
        docentes=docentes,
        adyacentes=adyacentes,
        dias=DIAS_SEMANA,
        accion_url=url_for("main.eliminar_locacion", id=id),
        volver_url=url_for("main.locaciones"),
    )
