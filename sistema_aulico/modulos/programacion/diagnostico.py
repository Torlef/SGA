"""Rutas de diagnostico y resolucion de duplicados."""

from __future__ import annotations

from typing import Any

from flask import (
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.colores import es_color_valido
from core.constantes import (
    DIAS_POR_SEMANA,
    MINIMO_DUPLICADOS,
)
from core.utilidades import normalizar_texto
from data.modelos import (
    DIAS_SEMANA,
    Asignacion,
    Aula,
    Docente,
    HorarioLocacion,
    Locacion,
    Materia,
    db,
)
from data.respaldos import _crear_respaldo
from modulos.academico.validaciones import (
    error_codigo_materia,
    error_email,
    error_legajo,
    error_nombre_docente,
    error_telefono,
    normalizar_codigo_materia,
    normalizar_email,
    normalizar_legajo,
    normalizar_nombre_docente,
    normalizar_telefono,
)


def _locaciones_por_id() -> dict[int, Locacion]:
    """Indexa las locaciones por su ID.

    Returns:
        dict: Locaciones indexadas por ID.
    """
    return {locacion.id_locacion: locacion for locacion in Locacion.query.all()}


def _horarios_duplicados(
    locaciones: dict[int, Locacion],
) -> list[dict[str, Any]]:
    """Lista los horarios repetidos por locacion y dia.

    Args:
        locaciones: Locaciones indexadas por ID.

    Returns:
        list: Filas con locacion, dia y cantidad de horarios.
    """
    from sqlalchemy import func

    filas = (
        db.session.query(
            HorarioLocacion.id_locacion,
            HorarioLocacion.dia_semana,
            func.count().label("cantidad"),
        )
        .group_by(HorarioLocacion.id_locacion, HorarioLocacion.dia_semana)
        .having(func.count() > 1)
        .all()
    )
    return [
        {
            "locacion": locaciones.get(fila.id_locacion),
            "id_locacion": fila.id_locacion,
            "dia_semana": fila.dia_semana,
            "cantidad": fila.cantidad,
        }
        for fila in filas
    ]


def _aulas_duplicadas(
    locaciones: dict[int, Locacion],
) -> list[dict[str, Any]]:
    """Lista las aulas repetidas por locacion y nombre.

    Args:
        locaciones: Locaciones indexadas por ID.

    Returns:
        list: Filas con locacion, nombre y cantidad de aulas.
    """
    from sqlalchemy import func

    filas = (
        db.session.query(
            Aula.id_locacion, Aula.nombre, func.count().label("cantidad")
        )
        .group_by(Aula.id_locacion, Aula.nombre)
        .having(func.count() > 1)
        .all()
    )
    return [
        {
            "locacion": locaciones.get(fila.id_locacion),
            "id_locacion": fila.id_locacion,
            "nombre": fila.nombre,
            "cantidad": fila.cantidad,
        }
        for fila in filas
    ]


def _materias_sin_color() -> list[Materia]:
    """Lista las materias con un color invalido.

    Returns:
        list: Materias cuyo color no es hexadecimal.
    """
    return [
        materia
        for materia in Materia.query.all()
        if not es_color_valido(materia.color)
    ]


def _materias_sin_asignaciones() -> list[Materia]:
    """Lista las materias que no tienen ninguna asignacion programada.

    Returns:
        list: Materias sin asignaciones, ordenadas por nombre.
    """
    ids = {
        fila[0]
        for fila in db.session.query(Asignacion.idMateria)
        .filter(Asignacion.idMateria.isnot(None))
        .all()
    }
    return [
        materia
        for materia in Materia.query.order_by(Materia.nombre).all()
        if materia.idMateria not in ids
    ]


def _asignaciones_sin_materia() -> list[Asignacion]:
    """Lista las clases sin materia vinculada.

    Los eventos institucionales se excluyen porque no pertenecen al catalogo
    de materias. Las clases de grado o posgrado sin materia no pueden usar el
    color de la materia en el calendario.

    Returns:
        list: Asignaciones academicas sin materia, ordenadas por ID.
    """
    return (
        Asignacion.query.filter(
            Asignacion.idMateria.is_(None),
            Asignacion.tipo_uso != "evento",
        )
        .order_by(Asignacion.id_asignacion)
        .all()
    )


def _asignacion_invalida(asignacion: Asignacion) -> bool:
    """Indica si una asignacion tiene dias o fechas inconsistentes.

    Args:
        asignacion: Asignacion a revisar.

    Returns:
        bool: ``True`` si el dia o las fechas son invalidas.
    """
    if asignacion.dia_semana < 1 or asignacion.dia_semana > DIAS_POR_SEMANA:
        return True
    if not asignacion.fecha_inicio or not asignacion.fecha_fin:
        return False
    return asignacion.fecha_inicio > asignacion.fecha_fin


def _asignaciones_invalidas() -> list[Asignacion]:
    """Lista las asignaciones con dias o fechas invalidas.

    Returns:
        list: Asignaciones inconsistentes.
    """
    return [
        asignacion
        for asignacion in Asignacion.query.all()
        if _asignacion_invalida(asignacion)
    ]


def _docentes_sin_disponibilidad() -> list[Docente]:
    """Lista los docentes activos sin franjas cargadas.

    Returns:
        list: Docentes sin disponibilidad.
    """
    return [
        docente
        for docente in Docente.query.filter_by(activo=True).all()
        if not docente.disponibilidades
    ]


def _virtuales_sin_link() -> list[Asignacion]:
    """Lista las clases virtuales que no tienen link.

    Returns:
        list: Asignaciones virtuales sin URL.
    """
    return Asignacion.query.filter(
        db.or_(
            Asignacion.modalidad == "virtual",
            db.and_(
                Asignacion.modalidad.is_(None),
                Asignacion.virtualizada.is_(True),
            ),
        ),
        db.or_(Asignacion.linkVirtual.is_(None), Asignacion.linkVirtual == ""),
    ).all()


def _academico_invalido() -> dict[str, list[Any]]:
    """Lista datos academicos que no cumplen las validaciones actuales.

    Returns:
        dict: Listas de materias, docentes y asignaciones a revisar.
    """
    materias = Materia.query.all()
    docentes = Docente.query.all()
    return {
        "codigos": [
            materia
            for materia in materias
            if error_codigo_materia(
                normalizar_codigo_materia(materia.codigoSiu)
            )
            and materia.codigoSiu
        ],
        "sin_codigo": [
            materia for materia in materias if not materia.codigoSiu
        ],
        "sin_plan": [
            materia for materia in materias if materia.anioPlan is None
        ],
        "sin_periodo": [
            materia for materia in materias if materia.idPeriodoDictado is None
        ],
        "nombres": [
            docente
            for docente in docentes
            if error_nombre_docente(docente.nombre)
        ],
        "legajos": [
            docente for docente in docentes if error_legajo(docente.legajo)
        ],
        "emails": [
            docente for docente in docentes if error_email(docente.email)
        ],
        "telefonos": [
            docente for docente in docentes if error_telefono(docente.telefono)
        ],
        "asignaciones_sin_carrera": Asignacion.query.filter(
            Asignacion.idCarrera.is_(None),
            Asignacion.tipo_uso != "evento",
        ).all(),
    }


def _normalizar_academico() -> int:
    """Normaliza espacios, mayúsculas y correos de materias y docentes.

    Returns:
        int: Cantidad de campos modificados.
    """
    cambios = 0
    for materia in Materia.query.all():
        codigo = normalizar_codigo_materia(materia.codigoSiu)
        nombre = " ".join((materia.nombre or "").split())
        if codigo != materia.codigoSiu:
            materia.codigoSiu = codigo
            cambios += 1
        if nombre != materia.nombre:
            materia.nombre = nombre
            cambios += 1
    for docente in Docente.query.all():
        valores = {
            "nombre": normalizar_nombre_docente(docente.nombre),
            "email": normalizar_email(docente.email),
            "telefono": normalizar_telefono(docente.telefono),
            "legajo": normalizar_legajo(docente.legajo),
        }
        for campo, valor in valores.items():
            if getattr(docente, campo) != valor:
                setattr(docente, campo, valor)
                cambios += 1
    return cambios


@bp.route("/diagnostico/normalizar-academico", methods=["POST"])
def normalizar_academico() -> ResponseReturnValue:
    """Normaliza datos académicos seguros y conserva un respaldo.

    Returns:
        ResponseReturnValue: Redirección al diagnóstico.
    """
    if not _respaldar_diagnostico("normalizar_datos_academicos"):
        flash(
            "No se pudo crear el respaldo. La normalización se canceló.",
            "error",
        )
        return redirect(url_for("main.diagnostico"))
    cambios = _normalizar_academico()
    db.session.commit()
    flash(f"{cambios} dato(s) académicos normalizados.", "success")
    return redirect(url_for("main.diagnostico"))


@bp.route("/diagnostico")
def diagnostico() -> ResponseReturnValue:
    """Muestra inconsistencias de datos para revisión manual.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    locaciones = _locaciones_por_id()
    return render_template(
        "scheduling/diagnostico.html",
        horarios_duplicados=_horarios_duplicados(locaciones),
        aulas_duplicadas=_aulas_duplicadas(locaciones),
        materias_sin_color=_materias_sin_color(),
        materias_sin_asignaciones=_materias_sin_asignaciones(),
        asignaciones_sin_materia=_asignaciones_sin_materia(),
        asignaciones_sin_periodo=Asignacion.query.filter(
            Asignacion.idPeriodo.is_(None)
        ).all(),
        asignaciones_invalidas=_asignaciones_invalidas(),
        sin_aula_presencial=Asignacion.query.filter(
            Asignacion.id_aula.is_(None),
            Asignacion.virtualizada.is_(False),
        ).all(),
        docentes_sin_disponibilidad=_docentes_sin_disponibilidad(),
        virtuales_sin_link=_virtuales_sin_link(),
        academico=_academico_invalido(),
        dias=DIAS_SEMANA,
    )


def _respaldar_diagnostico(motivo: str) -> bool:
    """Crea un respaldo antes de resolver duplicados en bases de archivo.

    Args:
        motivo: Texto corto que identifica la operacion.

    Returns:
        bool: True si se creo el respaldo o si la base es en memoria.
    """
    uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if not uri.startswith("sqlite:///") or ":memory:" in uri:
        return True
    return bool(_crear_respaldo(motivo))


def _fusionar_horarios(
    horarios: list[HorarioLocacion],
) -> HorarioLocacion:
    """Fusiona varios horarios en la ventana mas amplia.

    Args:
        horarios: Horarios duplicados de una locacion y dia.

    Returns:
        HorarioLocacion: Horario conservado.
    """
    mantener = horarios[0]
    mantener.hora_apertura = min(horario.hora_apertura for horario in horarios)
    mantener.hora_cierre = max(horario.hora_cierre for horario in horarios)
    for horario in horarios[1:]:
        db.session.delete(horario)
    db.session.commit()
    return mantener


def _conservar_horario(
    horarios: list[HorarioLocacion],
    id_conservar: int,
) -> None:
    """Elimina los horarios distintos al elegido.

    Args:
        horarios: Horarios duplicados de una locacion y dia.
        id_conservar: ID del horario a conservar.
    """
    for horario in horarios:
        if horario.id_horario != id_conservar:
            db.session.delete(horario)
    db.session.commit()


def _id_horario_conservar(
    horarios: list[HorarioLocacion],
) -> int | None:
    """Lee y valida el horario elegido para conservar.

    Args:
        horarios: Horarios duplicados disponibles.

    Returns:
        int | None: ID valido, o ``None`` si no se eligio uno correcto.
    """
    valor = request.form.get("id_horario", type=int)
    validos = {horario.id_horario for horario in horarios}
    if valor and valor in validos:
        return valor
    return None


def _resolver_horarios_post(
    horarios: list[HorarioLocacion],
    id_locacion: int,
    dia_semana: int,
) -> ResponseReturnValue:
    """Procesa la fusion o conservacion de horarios duplicados.

    Args:
        horarios: Horarios duplicados de una locacion y dia.
        id_locacion: ID de la locacion.
        dia_semana: Dia de la semana.

    Returns:
        ResponseReturnValue: Redireccion al diagnostico.
    """
    if len(horarios) < MINIMO_DUPLICADOS:
        flash("Ya no hay horarios duplicados para ese día.", "success")
        return redirect(url_for("main.diagnostico"))
    if not _respaldar_diagnostico("antes_de_resolver_horarios"):
        flash(
            "No se pudo crear el respaldo previo. No se modificó nada.",
            "error",
        )
        return redirect(url_for("main.diagnostico"))
    if request.form.get("accion", "conservar") == "fusionar":
        mantener = _fusionar_horarios(horarios)
        flash(
            "Horarios fusionados en una sola ventana "
            f"({mantener.hora_apertura}–{mantener.hora_cierre}).",
            "success",
        )
        return redirect(url_for("main.diagnostico"))
    idConservar = _id_horario_conservar(horarios)
    if not idConservar:
        flash("Seleccioná el horario que querés conservar.", "error")
        return redirect(
            url_for(
                "main.resolver_horarios_duplicados",
                locacion=id_locacion,
                dia=dia_semana,
            )
        )
    _conservar_horario(horarios, idConservar)
    flash("Horario duplicado resuelto.", "success")
    return redirect(url_for("main.diagnostico"))


@bp.route("/diagnostico/horarios-duplicados", methods=["GET", "POST"])
def resolver_horarios_duplicados() -> ResponseReturnValue:
    """Muestra y resuelve horarios duplicados de una locacion y dia.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    idLocacion = request.values.get("locacion", type=int)
    diaSemana = request.values.get("dia", type=int)
    locacion = db.session.get(Locacion, idLocacion) if idLocacion else None
    if not locacion or not diaSemana:
        flash("Locación o día inválido.", "error")
        return redirect(url_for("main.diagnostico"))
    horarios = (
        HorarioLocacion.query.filter_by(
            id_locacion=idLocacion, dia_semana=diaSemana
        )
        .order_by(HorarioLocacion.id_horario)
        .all()
    )
    if request.method == "POST":
        return _resolver_horarios_post(horarios, idLocacion, diaSemana)
    return render_template(
        "scheduling/diagnostico_horarios.html",
        locacion=locacion,
        dia_semana=diaSemana,
        dia_nombre=DIAS_SEMANA.get(diaSemana, diaSemana),
        horarios=horarios,
    )


def _id_aula_conservar(aulas: list[Aula]) -> int:
    """Lee y valida el aula elegida para conservar.

    Args:
        aulas: Aulas duplicadas disponibles.

    Returns:
        int: ID valido o el ID del primer aula.
    """
    valor = request.form.get("id_aula_conservar", type=int)
    validos = {aula.id_aula for aula in aulas}
    if valor and valor in validos:
        return valor
    return aulas[0].id_aula


def _eliminar_aulas_vacias(
    aulas: list[Aula],
    conservar: int,
) -> int:
    """Elimina las aulas duplicadas sin datos.

    Args:
        aulas: Aulas duplicadas.
        conservar: ID del aula que no debe eliminarse.

    Returns:
        int: Cantidad de aulas eliminadas.
    """
    eliminadas = 0
    for aula in aulas:
        if aula.id_aula == conservar:
            continue
        if not aula.asignaciones and not aula.equipamientos:
            db.session.delete(aula)
            eliminadas += 1
    db.session.commit()
    return eliminadas


def _accion_eliminar_vacias(aulas: list[Aula]) -> ResponseReturnValue:
    """Elimina las aulas duplicadas vacias y redirige.

    Args:
        aulas: Aulas duplicadas.

    Returns:
        ResponseReturnValue: Redireccion al diagnostico.
    """
    conservar = _id_aula_conservar(aulas)
    eliminadas = _eliminar_aulas_vacias(aulas, conservar)
    flash(
        f"Aulas duplicadas vacías eliminadas: {eliminadas}. "
        "Las que tienen datos se conservaron.",
        "success",
    )
    return redirect(url_for("main.diagnostico"))


def _nombres_usados(id_locacion: int, aulas: list[Aula]) -> set[str]:
    """Obtiene los nombres ya usados por otras aulas de la locacion.

    Args:
        id_locacion: ID de la locacion.
        aulas: Aulas duplicadas que se estan renombrando.

    Returns:
        set: Nombres normalizados de las demas aulas.
    """
    ids = [aula.id_aula for aula in aulas]
    return {
        normalizar_texto(aula.nombre)
        for aula in Aula.query.filter(
            Aula.id_locacion == id_locacion,
            Aula.id_aula.notin_(ids),
        ).all()
    }


def _nombre_propuesto(
    aula: Aula,
    nombre: str,
    id_conservar: int,
) -> str:
    """Obtiene el nombre nuevo de un aula duplicada.

    Args:
        aula: Aula a renombrar.
        nombre: Nombre original del grupo.
        id_conservar: ID del aula que conserva el nombre original.

    Returns:
        str: Nombre propuesto para el aula.
    """
    if aula.id_aula == id_conservar:
        return nombre
    return (
        request.form.get(f"nombre_{aula.id_aula}", "").strip()
        or f"{nombre} ({aula.id_aula})"
    )


def _renombrar_aulas(
    aulas: list[Aula],
    nombre: str,
    id_conservar: int,
    id_locacion: int,
) -> str | None:
    """Aplica los nombres nuevos a las aulas duplicadas.

    Args:
        aulas: Aulas duplicadas.
        nombre: Nombre original del grupo.
        id_conservar: ID del aula que conserva el nombre original.
        id_locacion: ID de la locacion.

    Returns:
        str | None: Mensaje de error, o ``None`` si el renombrado es valido.
    """
    nombresFuera = _nombres_usados(id_locacion, aulas)
    propuestos = set()
    for aula in aulas:
        propuesto = _nombre_propuesto(aula, nombre, id_conservar)
        clave = normalizar_texto(propuesto)
        if not clave:
            return "Los nombres no pueden quedar vacíos."
        if clave in nombresFuera or clave in propuestos:
            return f"El nombre '{propuesto}' ya está en uso en la locación."
        propuestos.add(clave)
        aula.nombre = propuesto
    return None


def _accion_renombrar(
    aulas: list[Aula],
    nombre: str,
    id_locacion: int,
) -> ResponseReturnValue:
    """Renombra las aulas duplicadas y redirige.

    Args:
        aulas: Aulas duplicadas.
        nombre: Nombre original del grupo.
        id_locacion: ID de la locacion.

    Returns:
        ResponseReturnValue: Redireccion al diagnostico o al formulario.
    """
    idConservar = _id_aula_conservar(aulas)
    error = _renombrar_aulas(aulas, nombre, idConservar, id_locacion)
    if error:
        db.session.rollback()
        flash(error, "error")
        return redirect(
            url_for(
                "main.resolver_aulas_duplicadas",
                locacion=id_locacion,
                nombre=nombre,
            )
        )
    db.session.commit()
    flash("Nombres de aulas duplicadas actualizados.", "success")
    return redirect(url_for("main.diagnostico"))


def _resolver_aulas_post(
    aulas: list[Aula],
    nombre: str,
    id_locacion: int,
) -> ResponseReturnValue:
    """Procesa la resolucion de aulas duplicadas.

    Args:
        aulas: Aulas duplicadas.
        nombre: Nombre original del grupo.
        id_locacion: ID de la locacion.

    Returns:
        ResponseReturnValue: Redireccion con el resultado.
    """
    if len(aulas) < MINIMO_DUPLICADOS:
        flash("Ya no hay aulas duplicadas con ese nombre.", "success")
        return redirect(url_for("main.diagnostico"))
    if not _respaldar_diagnostico("antes_de_resolver_aulas"):
        flash(
            "No se pudo crear el respaldo previo. No se modificó nada.",
            "error",
        )
        return redirect(url_for("main.diagnostico"))
    if request.form.get("accion", "renombrar") == "eliminar_vacias":
        return _accion_eliminar_vacias(aulas)
    return _accion_renombrar(aulas, nombre, id_locacion)


@bp.route("/diagnostico/aulas-duplicadas", methods=["GET", "POST"])
def resolver_aulas_duplicadas() -> ResponseReturnValue:
    """Muestra y resuelve aulas con el mismo nombre en una locacion.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    idLocacion = request.values.get("locacion", type=int)
    nombre = (request.values.get("nombre") or "").strip()
    locacion = db.session.get(Locacion, idLocacion) if idLocacion else None
    if not locacion or not nombre:
        flash("Locación o aula inválida.", "error")
        return redirect(url_for("main.diagnostico"))
    aulas = (
        Aula.query.filter_by(id_locacion=idLocacion, nombre=nombre)
        .order_by(Aula.id_aula)
        .all()
    )
    if request.method == "POST":
        return _resolver_aulas_post(aulas, nombre, idLocacion)
    conteos = {
        aula.id_aula: Asignacion.query.filter_by(id_aula=aula.id_aula).count()
        for aula in aulas
    }
    equipamientos = {aula.id_aula: len(aula.equipamientos) for aula in aulas}
    nombresSugeridos = {
        aula.id_aula: nombre if indice == 0 else f"{nombre} ({indice + 1})"
        for indice, aula in enumerate(aulas)
    }
    return render_template(
        "scheduling/diagnostico_aulas.html",
        locacion=locacion,
        nombre=nombre,
        aulas=aulas,
        conteos=conteos,
        equipamientos=equipamientos,
        nombres_sugeridos=nombresSugeridos,
    )
