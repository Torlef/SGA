"""Rutas de materias, periodos y reasignacion de "Sin carrera"."""

from __future__ import annotations

from datetime import date, datetime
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
from sqlalchemy.orm import selectinload

from models.database import (
    Asignacion,
    Carrera,
    Docente,
    Materia,
    Periodo,
    db,
)
from routes.comun import (
    CUPO_MAXIMO,
    FIN_PRIMER_CUATRIMESTRE,
    FIN_SEGUNDO_CUATRIMESTRE,
    MESES_POR_CUATRIMESTRE,
    MODALIDADES_VALIDAS,
    _entero_formulario,
    _entero_opcional,
    _ids_formulario,
    bp,
)
from routes.respaldos import _crear_respaldo
from services.materias import aplicar_reasignacion, planificar_reasignacion


def _materia_por_siu(
    codigo_siu: str | None, id_carrera: int | None = None
) -> Materia | None:
    """Busca una materia por codigo SIU y, opcionalmente, por carrera.

    Args:
        codigo_siu: Codigo SIU de la materia.
        id_carrera: ID de la carrera para acotar la busqueda.

    Returns:
        Materia | None: La materia encontrada o None.
    """
    consulta = Materia.query.filter_by(codigoSiu=codigo_siu)
    if id_carrera:
        consulta = consulta.filter_by(idCarrera=id_carrera)
    return consulta.first()


def _datos_formulario_materia() -> dict[str, Any]:
    """Lee y normaliza los campos del formulario de materia.

    Returns:
        dict: Datos listos para crear o actualizar una Materia.
    """
    idCarrera = request.form.get("idCarrera")
    modalidad = request.form.get("modalidad", "").strip()
    return {
        "codigoSiu": request.form.get("codigoSiu", "").strip() or None,
        "nombre": request.form.get("nombre", "").strip(),
        "idCarrera": int(idCarrera) if idCarrera else None,
        "regimen": request.form.get("regimen", "cuatrimestral"),
        "modalidad": modalidad,
        "esVirtual": modalidad == "virtual",
        "cupo": _entero_opcional(request.form.get("cupo")),
    }


def _error_materia(
    codigo: str | None,
    nombre: str,
    id_materia: int | None = None,
    cupo: int | None = None,
    modalidad: str | None = None,
) -> str | None:
    """Valida codigo, nombre, cupo, modalidad y unicidad de una materia.

    Args:
        codigo: Codigo SIU de la materia.
        nombre: Nombre de la materia.
        id_materia: ID de la materia en edicion, para excluirse.
        cupo: Cupo de alumnos (puede ser None).
        modalidad: Modalidad declarada de la materia.

    Returns:
        str | None: Mensaje de error, o None si es valida.
    """
    if not codigo:
        return "El código de materia es obligatorio."
    if not nombre:
        return "El nombre de materia es obligatorio."
    if modalidad not in MODALIDADES_VALIDAS:
        return "Debés seleccionar la modalidad de la materia."
    if cupo is not None and (not 1 <= cupo <= CUPO_MAXIMO):
        return f"El cupo de la materia debe estar entre 1 y {CUPO_MAXIMO}."
    consultaCodigo = Materia.query.filter(
        db.func.lower(Materia.codigoSiu) == codigo.lower()
    )
    if id_materia:
        consultaCodigo = consultaCodigo.filter(Materia.idMateria != id_materia)
    if consultaCodigo.first():
        return f"Ya existe una materia con el código '{codigo}'."
    consultaNombre = Materia.query.filter(
        db.func.lower(Materia.nombre) == nombre.lower()
    )
    if id_materia:
        consultaNombre = consultaNombre.filter(Materia.idMateria != id_materia)
    if consultaNombre.first():
        return f"Ya existe una materia con el nombre '{nombre}'."
    return None


def _asignar_docentes_materia(materia: Materia) -> None:
    """Asigna los docentes seleccionados a una materia.

    Args:
        materia: Instancia de Materia.
    """
    ids = _ids_formulario("docentes")
    materia.docentes = (
        Docente.query.filter(Docente.id_docente.in_(ids)).all() if ids else []
    )


def _contexto_formulario_materia(
    materia: Materia | None = None,
) -> dict[str, Any]:
    """Arma el contexto para alta y edicion de materias.

    Args:
        materia: Materia en edicion, o None para alta.

    Returns:
        dict[str, Any]: Contexto para materia_form.html.
    """
    return {
        "materia": materia,
        "carreras": Carrera.query.order_by(Carrera.nombre).all(),
        "docentes": Docente.query.order_by(Docente.nombre).all(),
    }


def _datos_formulario_periodo() -> dict[str, Any]:
    """Lee y normaliza los campos del formulario de periodo.

    Returns:
        dict: Datos listos para crear o actualizar un Periodo.
    """
    inicio = request.form.get("fecha_inicio", "").strip()
    fin = request.form.get("fecha_fin", "").strip()
    return {
        "nombre": request.form.get("nombre", "").strip(),
        "anio": _entero_formulario("anio"),
        "cuatrimestre": _entero_formulario("cuatrimestre"),
        "fecha_inicio": (
            datetime.strptime(inicio, "%Y-%m-%d").date() if inicio else None
        ),
        "fecha_fin": (
            datetime.strptime(fin, "%Y-%m-%d").date() if fin else None
        ),
    }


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
        return "El nombre del período es obligatorio."
    if datos["cuatrimestre"] not in (1, 2):
        return "El cuatrimestre debe ser 1 o 2."
    if not datos.get("anio"):
        return "El año del período es obligatorio."
    if not datos.get("fecha_inicio") or not datos.get("fecha_fin"):
        return "Las fechas de inicio y fin son obligatorias."
    if datos["fecha_fin"] < datos["fecha_inicio"]:
        return "La fecha de fin no puede ser anterior a la de inicio."
    consulta = Periodo.query.filter_by(nombre=datos["nombre"])
    if id_periodo:
        consulta = consulta.filter(Periodo.idPeriodo != id_periodo)
    if consulta.first():
        return "Ya existe un período con ese nombre."
    return None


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


def _materias_por_ids(ids: set[int]) -> dict[int, Materia]:
    """Carga las materias indicadas e indexa por ID.

    Args:
        ids: IDs de materias a cargar.

    Returns:
        dict: Materias indexadas por ID.
    """
    if not ids:
        return {}
    return {
        materia.idMateria: materia
        for materia in Materia.query.filter(Materia.idMateria.in_(ids)).all()
    }


@bp.route("/materias")
def materias() -> ResponseReturnValue:
    """Lista las materias con avisos de datos incompletos.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    from sqlalchemy import func

    filtroCarrera = request.args.get("carrera", type=int)
    filtroAnioPlan = request.args.get("anioPlan", type=int)
    query = Materia.query.options(
        selectinload(Materia.carrera), selectinload(Materia.docentes)
    )
    if filtroCarrera:
        query = query.filter(Materia.idCarrera == filtroCarrera)
    if filtroAnioPlan:
        query = query.filter(Materia.anioPlan == filtroAnioPlan)
    lista = query.order_by(Materia.nombre).all()
    sinDocentes = [materia for materia in lista if not materia.docentes]
    sinCodigo = [materia for materia in lista if not materia.codigoSiu]
    sinCarrera = [
        materia
        for materia in lista
        if materia.carrera and materia.carrera.codigo == "SIN"
    ]
    codigosDuplicados = (
        db.session.query(Materia.codigoSiu, func.count().label("cantidad"))
        .filter(Materia.codigoSiu.isnot(None))
        .group_by(Materia.codigoSiu)
        .having(func.count() > 1)
        .all()
    )
    nombresDuplicados = (
        db.session.query(Materia.nombre, func.count().label("cantidad"))
        .group_by(Materia.nombre)
        .having(func.count() > 1)
        .all()
    )
    aniosPlan = [
        fila[0]
        for fila in db.session.query(Materia.anioPlan)
        .filter(Materia.anioPlan.isnot(None))
        .distinct()
        .order_by(Materia.anioPlan)
        .all()
    ]
    return render_template(
        "materias.html",
        materias=lista,
        carreras=Carrera.query.order_by(Carrera.nombre).all(),
        anios_plan=aniosPlan,
        filtro_carrera=filtroCarrera,
        filtro_anio_plan=filtroAnioPlan,
        sin_docentes=sinDocentes,
        sin_codigo=sinCodigo,
        sin_carrera=sinCarrera,
        codigos_duplicados=codigosDuplicados,
        nombres_duplicados=nombresDuplicados,
    )


@bp.route("/materias/nueva", methods=["GET", "POST"])
def nueva_materia() -> ResponseReturnValue:
    """Crea una materia con codigo, nombre, carrera y docentes.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    if request.method == "POST":
        datos = _datos_formulario_materia()
        error = _error_materia(
            datos["codigoSiu"],
            datos["nombre"],
            cupo=datos["cupo"],
            modalidad=datos["modalidad"],
        )
        if not datos["idCarrera"]:
            error = "Debés seleccionar una carrera."
        if error:
            flash(error, "error")
            return render_template(
                "materia_form.html", **_contexto_formulario_materia()
            )
        materia = Materia(**datos)
        _asignar_docentes_materia(materia)
        db.session.add(materia)
        db.session.commit()
        flash(f"Materia '{materia.nombre}' creada.", "success")
        return redirect(url_for("main.materias"))
    return render_template(
        "materia_form.html", **_contexto_formulario_materia()
    )


@bp.route("/materias/<int:id>/editar", methods=["GET", "POST"])
def editar_materia(id: int) -> ResponseReturnValue:
    """Edita una materia y sincroniza sus asignaciones.

    Args:
        id: ID de la materia a editar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    materia = db.get_or_404(Materia, id)
    if request.method == "POST":
        datos = _datos_formulario_materia()
        error = _error_materia(
            datos["codigoSiu"],
            datos["nombre"],
            id_materia=id,
            cupo=datos["cupo"],
            modalidad=datos["modalidad"],
        )
        if not datos["idCarrera"]:
            error = "Debés seleccionar una carrera."
        if error:
            flash(error, "error")
            return render_template(
                "materia_form.html", **_contexto_formulario_materia(materia)
            )
        codigoAnterior = materia.codigoSiu
        carreraAnterior = materia.idCarrera
        for campo, valor in datos.items():
            setattr(materia, campo, valor)
        _asignar_docentes_materia(materia)
        if codigoAnterior != materia.codigoSiu:
            Asignacion.query.filter_by(idMateria=id).update(
                {"materia_codigo": materia.codigoSiu},
                synchronize_session="fetch",
            )
        if carreraAnterior != materia.idCarrera:
            Asignacion.query.filter_by(idMateria=id).update(
                {"idCarrera": materia.idCarrera}, synchronize_session="fetch"
            )
        db.session.commit()
        flash("Materia actualizada.", "success")
        return redirect(url_for("main.materias"))
    return render_template(
        "materia_form.html", **_contexto_formulario_materia(materia)
    )


@bp.route("/periodos")
def periodos() -> ResponseReturnValue:
    """Lista los periodos y permite editar sus fechas.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    lista = Periodo.query.order_by(
        Periodo.anio.desc(), Periodo.cuatrimestre.desc()
    ).all()
    return render_template("periodos.html", periodos=lista)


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


@bp.route("/materias/sin-carrera")
def materias_sin_carrera() -> ResponseReturnValue:
    """Lista las materias de "Sin carrera" para reasignarlas.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    carreraSin = Carrera.query.filter_by(codigo="SIN").first()
    materias = (
        Materia.query.filter_by(idCarrera=carreraSin.idCarrera)
        .order_by(Materia.nombre)
        .all()
        if carreraSin
        else []
    )
    carreras = (
        Carrera.query.filter(
            db.or_(Carrera.codigo.is_(None), Carrera.codigo != "SIN")
        )
        .order_by(Carrera.nombre)
        .all()
    )
    conteos = {
        materia.idMateria: Asignacion.query.filter_by(
            idMateria=materia.idMateria
        ).count()
        for materia in materias
    }
    return render_template(
        "materias_sin_carrera.html",
        materias=materias,
        carreras=carreras,
        conteos=conteos,
    )


@bp.route("/materias/reasignar-carrera", methods=["POST"])
def reasignar_materias_carrera() -> ResponseReturnValue:
    """Previsualiza o aplica la reasignacion de materias a otra carrera.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    ids = request.form.getlist("ids")
    idDestino = request.form.get("idCarreraDestino", type=int)
    if not ids or not idDestino:
        flash("Seleccioná al menos una materia y una carrera destino.", "error")
        return redirect(url_for("main.materias_sin_carrera"))
    try:
        plan = planificar_reasignacion(ids, idDestino)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("main.materias_sin_carrera"))
    if request.form.get("confirmar") != "1":
        return render_template(
            "materias_reasignar_preview.html",
            plan=plan,
            ids=ids,
            id_destino=idDestino,
        )
    uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    if (
        uri.startswith("sqlite:///")
        and ":memory:" not in uri
        and not _crear_respaldo("antes_de_reasignar_carrera")
    ):
        flash(
            "No se pudo crear el respaldo previo. La reasignación se canceló.",
            "error",
        )
        return redirect(url_for("main.materias_sin_carrera"))
    resumen = aplicar_reasignacion(plan)
    flash(
        f"Reasignación completada: {resumen['movidas']} materia(s) "
        f"movida(s), {resumen['fusionadas']} fusionada(s) y "
        f"{resumen['omitidas']} omitida(s).",
        "success",
    )
    return redirect(url_for("main.materias"))
