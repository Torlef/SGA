"""Rutas de aulas, equipamientos y estados de ocupacion."""

from __future__ import annotations

from typing import Any

from flask import flash, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from core.blueprint import bp
from core.constantes import (
    CUPO_MAXIMO,
    MAX_EQUIPAMIENTO_ITEM,
    MAX_EQUIPAMIENTOS_DISTINTOS,
)
from data.modelos import (
    DIAS_SEMANA,
    Asignacion,
    AsignacionEquipamientoRequerido,
    Aula,
    AulaEquipamiento,
    Equipamiento,
    Locacion,
    Periodo,
    db,
)
from data.respaldos import _crear_respaldo


def _datos_formulario_aula() -> dict[str, Any]:
    """Lee y normaliza los campos del formulario de aula.

    Returns:
        dict: Datos listos para crear o actualizar una instancia de Aula.
    """
    idAdyacente = request.form.get("id_aula_adyacente") or None
    idAdyacente2 = request.form.get("id_aula_adyacente2") or None
    abrible = "abrible" in request.form
    return {
        "nombre": request.form["nombre"].strip(),
        "id_locacion": int(request.form["id_locacion"]),
        "capacidad": int(request.form["capacidad"]),
        "abrible": abrible,
        "id_aula_adyacente": (
            int(idAdyacente) if abrible and idAdyacente else None
        ),
        "id_aula_adyacente2": (
            int(idAdyacente2) if abrible and idAdyacente2 else None
        ),
        "esPosgrado": "esPosgrado" in request.form,
    }


def _error_aulas_adyacentes(
    datos: dict[str, Any], id_aula: int | None = None
) -> str | None:
    """Valida las aulas adyacentes de un aula abrible.

    Args:
        datos: Diccionario del formulario de aula.
        id_aula: ID del aula en edicion, para no seleccionarse a si misma.

    Returns:
        str | None: Mensaje de error, o None si es valido.
    """
    primera = datos.get("id_aula_adyacente")
    segunda = datos.get("id_aula_adyacente2")
    if primera and segunda and (primera == segunda):
        return "Las dos aulas adyacentes deben ser distintas."
    if id_aula and id_aula in (primera, segunda):
        return "Un aula no puede ser adyacente de sí misma."
    return None


def _render_formulario_aula(
    aula: Aula | None,
    locaciones: list[Locacion],
    equipamientos: list[Equipamiento],
    todas_aulas: list[Aula],
    errores: dict[str, str] | None = None,
) -> ResponseReturnValue:
    """Renderiza el formulario de aula con errores por campo.

    Args:
        aula: Aula en edicion, o None para alta.
        locaciones: Locaciones disponibles.
        equipamientos: Equipamientos disponibles.
        todas_aulas: Aulas candidatas a adyacentes.
        errores: Mensajes de error por campo.

    Returns:
        ResponseReturnValue: Formulario renderizado.
    """
    erroresCampos = errores or {}
    return render_template(
        "spaces/aula_form.html",
        aula=aula,
        locaciones=locaciones,
        equipamientos=equipamientos,
        todas_aulas=todas_aulas,
        errores_campos=erroresCampos,
        errores_resumen=list(dict.fromkeys(erroresCampos.values())),
    )


def _guardar_equipamientos_aula(id_aula: int) -> bool:
    """Guarda los equipamientos cargados en el formulario de aula.

    Args:
        id_aula: ID del aula a la que pertenecen los equipamientos.

    Returns:
        bool: False si repite un equipamiento, supera el maximo de distintos
            o la cantidad no es valida.
    """
    idsEquip = request.form.getlist("equip_id[]")
    cantidades = request.form.getlist("equip_cantidad[]")
    idsFiltrados = [eid for eid in idsEquip if eid]
    if len(idsFiltrados) != len(set(idsFiltrados)):
        return False
    if len(set(idsFiltrados)) > MAX_EQUIPAMIENTOS_DISTINTOS:
        return False
    for eid, cant in zip(idsEquip, cantidades, strict=False):
        if eid and cant:
            try:
                cantidad = int(cant)
            except (TypeError, ValueError):
                return False
            if cantidad < 1 or cantidad > MAX_EQUIPAMIENTO_ITEM:
                return False
            db.session.add(
                AulaEquipamiento(
                    id_aula=id_aula, id_equipamiento=int(eid), cantidad=cantidad
                )
            )
    return True


@bp.route("/aulas")
def aulas() -> ResponseReturnValue:
    """Lista las aulas con filtros por locacion y capacidad.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    idLoc = request.args.get("locacion", type=int)
    capacidadMin = request.args.get("capacidad_min", type=int)
    idEquipamiento = request.args.get("equipamiento", type=int)
    filtroAbrible = request.args.get("abrible") == "1"
    filtroPosgrado = request.args.get("posgrado") == "1"
    dia = request.args.get("dia", type=int)
    horaInicio = request.args.get("hora_inicio", "").strip()
    horaFin = request.args.get("hora_fin", "").strip()
    query = Aula.query.options(
        selectinload(Aula.locacion),
        selectinload(Aula.equipamientos).selectinload(
            AulaEquipamiento.equipamiento
        ),
    )
    if idLoc:
        query = query.filter_by(id_locacion=idLoc)
    if capacidadMin:
        query = query.filter(Aula.capacidad >= capacidadMin)
    if idEquipamiento:
        query = query.filter(
            Aula.equipamientos.any(id_equipamiento=idEquipamiento)
        )
    if filtroAbrible:
        query = query.filter(Aula.abrible.is_(True))
    if filtroPosgrado:
        query = query.filter(Aula.esPosgrado.is_(True))
    if dia and horaInicio and horaFin:
        ocupadas = db.session.query(Asignacion.id_aula).filter(
            Asignacion.id_aula.isnot(None),
            Asignacion.dia_semana == dia,
            Asignacion.hora_inicio < horaFin,
            Asignacion.hora_fin > horaInicio,
        )
        query = query.filter(~Aula.id_aula.in_(ocupadas))
    todas = query.order_by(Aula.nombre).all()
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    return render_template(
        "spaces/aulas.html",
        aulas=todas,
        locaciones=locaciones,
        equipamientos=Equipamiento.query.order_by(Equipamiento.nombre).all(),
        filtro_locacion=idLoc,
        filtro_capacidad=capacidadMin,
        filtro_equipamiento=idEquipamiento,
        filtro_abrible=filtroAbrible,
        filtro_posgrado=filtroPosgrado,
        filtro_dia=dia,
        filtro_hora_inicio=horaInicio,
        filtro_hora_fin=horaFin,
        total=len(todas),
    )


@bp.route("/aulas/nueva", methods=["GET", "POST"])
def nueva_aula() -> ResponseReturnValue:
    """Crea un aula con su equipamiento.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    equipamientos = Equipamiento.query.order_by(Equipamiento.nombre).all()
    todasAulas = Aula.query.order_by(Aula.nombre).all()
    if request.method == "POST":
        datos = _datos_formulario_aula()
        errorAdyacentes = _error_aulas_adyacentes(datos)
        if not 1 <= datos["capacidad"] <= CUPO_MAXIMO:
            return _render_formulario_aula(
                None,
                locaciones,
                equipamientos,
                todasAulas,
                {
                    "capacidad": (
                        "La capacidad del aula debe estar entre 1 y "
                        f"{CUPO_MAXIMO}."
                    )
                },
            )
        if errorAdyacentes:
            return _render_formulario_aula(
                None,
                locaciones,
                equipamientos,
                todasAulas,
                {
                    "id_aula_adyacente": errorAdyacentes,
                    "id_aula_adyacente2": errorAdyacentes,
                },
            )
        duplicada = Aula.query.filter_by(
            nombre=datos["nombre"], id_locacion=datos["id_locacion"]
        ).first()
        if duplicada:
            return _render_formulario_aula(
                None,
                locaciones,
                equipamientos,
                todasAulas,
                {"nombre": "Ya existe un aula con ese nombre en la locación."},
            )
        aula = Aula(**datos)
        db.session.add(aula)
        db.session.flush()
        if not _guardar_equipamientos_aula(aula.id_aula):
            db.session.rollback()
            return _render_formulario_aula(
                None,
                locaciones,
                equipamientos,
                todasAulas,
                {
                    "equipamiento": (
                        "Equipamiento inválido: revisá que no esté repetido, "
                        "que la cantidad esté entre 1 y 20 y que haya como "
                        "máximo 15 equipamientos distintos."
                    )
                },
            )
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return _render_formulario_aula(
                None,
                locaciones,
                equipamientos,
                todasAulas,
                {"nombre": "Ya existe un aula con ese nombre en la locación."},
            )
        flash(f"Aula '{datos['nombre']}' creada.", "success")
        return redirect(url_for("main.aulas"))
    return _render_formulario_aula(None, locaciones, equipamientos, todasAulas)


@bp.route("/aulas/<int:id>/editar", methods=["GET", "POST"])
def editar_aula(id: int) -> ResponseReturnValue:
    """Edita un aula y reemplaza su equipamiento.

    Args:
        id: ID del aula a editar.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    aula = db.get_or_404(Aula, id)
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    equipamientos = Equipamiento.query.order_by(Equipamiento.nombre).all()
    todasAulas = (
        Aula.query.filter(Aula.id_aula != id).order_by(Aula.nombre).all()
    )
    if request.method == "POST":
        datos = _datos_formulario_aula()
        errorAdyacentes = _error_aulas_adyacentes(datos, id_aula=id)
        if not 1 <= datos["capacidad"] <= CUPO_MAXIMO:
            return _render_formulario_aula(
                aula,
                locaciones,
                equipamientos,
                todasAulas,
                {
                    "capacidad": (
                        "La capacidad del aula debe estar entre 1 y "
                        f"{CUPO_MAXIMO}."
                    )
                },
            )
        if errorAdyacentes:
            return _render_formulario_aula(
                aula,
                locaciones,
                equipamientos,
                todasAulas,
                {
                    "id_aula_adyacente": errorAdyacentes,
                    "id_aula_adyacente2": errorAdyacentes,
                },
            )
        duplicada = Aula.query.filter(
            Aula.nombre == datos["nombre"],
            Aula.id_locacion == datos["id_locacion"],
            Aula.id_aula != id,
        ).first()
        if duplicada:
            return _render_formulario_aula(
                aula,
                locaciones,
                equipamientos,
                todasAulas,
                {"nombre": "Ya existe un aula con ese nombre en la locación."},
            )
        for campo, valor in datos.items():
            setattr(aula, campo, valor)
        AulaEquipamiento.query.filter_by(id_aula=id).delete()
        if not _guardar_equipamientos_aula(id):
            db.session.rollback()
            return _render_formulario_aula(
                aula,
                locaciones,
                equipamientos,
                todasAulas,
                {
                    "equipamiento": (
                        "Equipamiento inválido: revisá que no esté repetido, "
                        "que la cantidad esté entre 1 y 20 y que haya como "
                        "máximo 15 equipamientos distintos."
                    )
                },
            )
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return redirect(url_for("main.editar_aula", id=id))
        flash("Aula actualizada.", "success")
        return redirect(url_for("main.aulas"))
    return _render_formulario_aula(aula, locaciones, equipamientos, todasAulas)


@bp.route("/aulas/<int:id>/eliminar", methods=["GET", "POST"])
def eliminar_aula(id: int) -> ResponseReturnValue:
    """Muestra el alcance del borrado y elimina un aula con confirmacion.

    Args:
        id: ID del aula a eliminar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    aula = db.get_or_404(Aula, id)
    asignaciones = Asignacion.query.filter_by(id_aula=id).all()
    adyacentes = Aula.query.filter_by(id_aula_adyacente=id).all()
    docentes = list(aula.docentes)
    if request.method == "POST":
        if request.form.get("confirmar") != "si":
            flash("Debes confirmar la eliminación.", "error")
            return redirect(url_for("main.eliminar_aula", id=id))
        _crear_respaldo(
            f"aula_{id}", detalle=f"Antes de eliminar aula '{aula.nombre}'"
        )
        Aula.query.filter_by(id_aula_adyacente=id).update(
            {"id_aula_adyacente": None}, synchronize_session=False
        )
        Aula.query.filter_by(id_aula_adyacente2=id).update(
            {"id_aula_adyacente2": None}, synchronize_session=False
        )
        db.session.delete(aula)
        db.session.commit()
        flash(f"Aula '{aula.nombre}' eliminada.", "success")
        return redirect(url_for("main.aulas"))
    return render_template(
        "spaces/confirmar_eliminacion.html",
        tipo="aula",
        nombre=f"{aula.nombre} ({aula.locacion.nombre})",
        asignaciones=asignaciones,
        equipamientos=aula.equipamientos,
        adyacentes=adyacentes,
        docentes=docentes,
        dias=DIAS_SEMANA,
        accion_url=url_for("main.eliminar_aula", id=id),
        volver_url=url_for("main.aulas"),
    )


@bp.route("/aulas/estados")
def estados_aulas() -> ResponseReturnValue:
    """Muestra los estados de las aulas para un periodo seleccionado.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    filtroPeriodo = request.args.get("periodo", type=int)
    filtroLocacion = request.args.get("locacion", type=int)
    periodos = Periodo.query.order_by(
        Periodo.anio.desc(), Periodo.cuatrimestre
    ).all()
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    aulas = []
    if filtroPeriodo:
        queryAulas = Aula.query.options(selectinload(Aula.locacion))
        if filtroLocacion:
            queryAulas = queryAulas.filter_by(id_locacion=filtroLocacion)
        listaAulas = queryAulas.order_by(Aula.nombre).all()
        activasPorAula = {}
        totalPorAula = {}
        asignacionesPeriodo = Asignacion.query.filter_by(
            idPeriodo=filtroPeriodo
        ).all()
        for asignacion in asignacionesPeriodo:
            if asignacion.id_aula is None:
                continue
            totalPorAula[asignacion.id_aula] = (
                totalPorAula.get(asignacion.id_aula, 0) + 1
            )
            if not asignacion.virtualizada:
                activasPorAula.setdefault(asignacion.id_aula, []).append(
                    asignacion
                )
        for aula in listaAulas:
            activas = sorted(
                activasPorAula.get(aula.id_aula, []),
                key=lambda asignacion: (
                    asignacion.dia_semana,
                    asignacion.hora_inicio,
                ),
            )
            if activas:
                estado = "ocupada"
            elif totalPorAula.get(aula.id_aula, 0) > 0:
                estado = "disponible"
            else:
                estado = "no_asignada"
            aulas.append(
                {"aula": aula, "estado": estado, "asignaciones": activas}
            )
    return render_template(
        "spaces/aulas_estados.html",
        aulas=aulas,
        periodos=periodos,
        locaciones=locaciones,
        filtroPeriodo=filtroPeriodo,
        filtroLocacion=filtroLocacion,
    )


ORDENES_EQUIPAMIENTO = {
    "id": Equipamiento.id_equipamiento,
    "nombre": Equipamiento.nombre,
}


def _orden_equipamientos() -> tuple[str, str, Any]:
    """Lee el orden solicitado para el catalogo de equipamientos.

    Returns:
        tuple: Campo de orden, direccion y columna SQLAlchemy.
    """
    orden = request.args.get("orden", "id")
    if orden not in ORDENES_EQUIPAMIENTO:
        orden = "id"
    descendente = request.args.get("dir") == "desc"
    columna = ORDENES_EQUIPAMIENTO[orden]
    if descendente:
        columna = columna.desc()
    return orden, "desc" if descendente else "asc", columna


@bp.route("/equipamientos")
def equipamientos() -> ResponseReturnValue:
    """Lista el catalogo de equipamientos ordenado por ID o nombre.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    orden, direccion, columna = _orden_equipamientos()
    todos = Equipamiento.query.order_by(columna).all()
    return render_template(
        "spaces/equipamientos.html",
        equipamientos=todos,
        filtro_orden=orden,
        filtro_dir=direccion,
    )


@bp.route("/equipamientos/nuevo", methods=["POST"])
def nuevo_equipamiento() -> ResponseReturnValue:
    """Agrega un equipamiento al catalogo.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    nombre = request.form["nombre"].strip()
    if nombre:
        if not Equipamiento.query.filter_by(nombre=nombre).first():
            db.session.add(Equipamiento(nombre=nombre))
            db.session.commit()
            flash(f"Equipamiento '{nombre}' creado.", "success")
        else:
            flash("Ya existe ese equipamiento.", "error")
    return redirect(url_for("main.equipamientos"))


@bp.route("/equipamientos/<int:id>/eliminar", methods=["POST"])
def eliminar_equipamiento(id: int) -> ResponseReturnValue:
    """Elimina un equipamiento que no este asignado a un aula.

    Args:
        id: ID del equipamiento a eliminar.

    Returns:
        ResponseReturnValue: Redireccion al catalogo.
    """
    eq = db.get_or_404(Equipamiento, id)
    if AulaEquipamiento.query.filter_by(id_equipamiento=id).first():
        flash(
            "No se puede eliminar: el equipamiento está asignado a un aula.",
            "error",
        )
        return redirect(url_for("main.equipamientos"))
    if AsignacionEquipamientoRequerido.query.filter_by(
        id_equipamiento=id
    ).first():
        flash(
            "No se puede eliminar: el equipamiento está requerido por una "
            "asignación.",
            "error",
        )
        return redirect(url_for("main.equipamientos"))
    db.session.delete(eq)
    db.session.commit()
    flash("Equipamiento eliminado.", "success")
    return redirect(url_for("main.equipamientos"))
