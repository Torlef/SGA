"""Rutas de materias, carreras y reasignacion de "Sin carrera"."""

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
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from core.blueprint import bp
from core.colores import color_para_codigo, es_color_valido
from core.constantes import CUPO_MAXIMO, MODALIDADES_VALIDAS
from core.utilidades import (
    _entero_opcional,
    _ids_formulario,
)
from data.modelos import (
    Asignacion,
    Carrera,
    Docente,
    Materia,
    db,
)
from data.respaldos import _crear_respaldo
from modulos.academico.materias import (
    aplicar_reasignacion,
    planificar_reasignacion,
)

CODIGO_SIN_CARRERA = "SIN"
MAX_DOCENTES_MATERIA = 5
MAX_AUXILIARES_MATERIA = 5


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
        "color": request.form.get("color", "").strip() or None,
    }


def _color_materia(
    datos: dict[str, Any],
    materia: Materia | None = None,
) -> str:
    """Resuelve el color del formulario o genera uno válido.

    Args:
        datos: Datos leídos del formulario.
        materia: Materia en edición, o None para alta.

    Returns:
        str: Color hexadecimal válido.
    """
    color = datos.get("color")
    if color:
        return color
    if materia is not None and es_color_valido(materia.color):
        return materia.color
    return color_para_codigo(datos["codigoSiu"] or datos["nombre"])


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
    """Asigna los docentes y auxiliares seleccionados a una materia.

    Args:
        materia: Instancia de Materia.
    """
    ids = _ids_formulario("docentes")
    materia.docentes = (
        Docente.query.filter(Docente.id_docente.in_(ids)).all() if ids else []
    )
    idsAuxiliares = _ids_formulario("auxiliares")
    materia.auxiliares = (
        Docente.query.filter(Docente.id_docente.in_(idsAuxiliares)).all()
        if idsAuxiliares
        else []
    )


def _error_docentes_materia() -> str | None:
    """Valida la cantidad y separacion de docentes y auxiliares.

    Returns:
        str | None: Mensaje de error, o ``None`` si es valido.
    """
    docentes = set(_ids_formulario("docentes"))
    auxiliares = set(_ids_formulario("auxiliares"))
    if len(docentes) > MAX_DOCENTES_MATERIA:
        return (
            "Una materia admite como máximo "
            f"{MAX_DOCENTES_MATERIA} docentes."
        )
    if len(auxiliares) > MAX_AUXILIARES_MATERIA:
        return (
            "Una materia admite como máximo "
            f"{MAX_AUXILIARES_MATERIA} auxiliares."
        )
    if docentes & auxiliares:
        return "Un docente no puede estar como docente y auxiliar a la vez."
    return None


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


def _conteos_carreras() -> tuple[dict[int, int], dict[int, int]]:
    """Cuenta materias y asignaciones agrupadas por carrera.

    Returns:
        tuple: Mapa de materias por carrera y mapa de asignaciones por carrera.
    """
    materias = dict(
        db.session.query(Materia.idCarrera, func.count(Materia.idMateria))
        .group_by(Materia.idCarrera)
        .all()
    )
    asignaciones = dict(
        db.session.query(
            Asignacion.idCarrera, func.count(Asignacion.id_asignacion)
        )
        .filter(Asignacion.idCarrera.isnot(None))
        .group_by(Asignacion.idCarrera)
        .all()
    )
    return materias, asignaciones


def _datos_formulario_carrera() -> dict[str, str | None]:
    """Lee y normaliza los campos del formulario de carrera.

    Returns:
        dict: Nombre y codigo de la carrera.
    """
    return {
        "nombre": request.form.get("nombre", "").strip(),
        "codigo": request.form.get("codigo", "").strip() or None,
    }


def _error_carrera(
    nombre: str,
    codigo: str | None,
    id_carrera: int | None = None,
) -> str | None:
    """Valida el nombre y el codigo unico de una carrera.

    Args:
        nombre: Nombre propuesto.
        codigo: Codigo propuesto, opcional.
        id_carrera: ID a excluir cuando se edita una carrera existente.

    Returns:
        str | None: Mensaje de error, o ``None`` si los datos son validos.
    """
    if not nombre:
        return "El nombre de la carrera es obligatorio."
    consultaNombre = Carrera.query.filter(
        func.lower(Carrera.nombre) == nombre.lower()
    )
    if id_carrera is not None:
        consultaNombre = consultaNombre.filter(Carrera.idCarrera != id_carrera)
    if consultaNombre.first():
        return "Ya existe una carrera con ese nombre."
    if codigo:
        consultaCodigo = Carrera.query.filter(
            func.lower(Carrera.codigo) == codigo.lower()
        )
        if id_carrera is not None:
            consultaCodigo = consultaCodigo.filter(
                Carrera.idCarrera != id_carrera
            )
        if consultaCodigo.first():
            return "Ya existe una carrera con ese código."
    return None


def _carrera_sin_asignar() -> Carrera:
    """Obtiene o crea la carrera "Sin carrera".

    Returns:
        Carrera: Carrera usada para materias sin asignar.
    """
    carrera = Carrera.query.filter(
        db.or_(
            Carrera.codigo == CODIGO_SIN_CARRERA,
            Carrera.nombre == "Sin carrera",
        )
    ).first()
    if carrera:
        return carrera
    carrera = Carrera(nombre="Sin carrera", codigo=CODIGO_SIN_CARRERA)
    db.session.add(carrera)
    db.session.flush()
    return carrera


def _asignar_materias_carrera(carrera: Carrera) -> None:
    """Mueve las materias seleccionadas a la carrera editada.

    Las materias que ya pertenecian a la carrera y se desmarcaron se mueven a
    "Sin carrera".

    Args:
        carrera: Carrera destino de las materias seleccionadas.
    """
    ids = set(_ids_formulario("materias"))
    for materia in Materia.query.all():
        if materia.idMateria in ids:
            materia.idCarrera = carrera.idCarrera
        elif materia.idCarrera == carrera.idCarrera:
            materia.idCarrera = _carrera_sin_asignar().idCarrera


def _contexto_formulario_carrera(
    carrera: Carrera | None,
    datos: dict[str, str | None],
) -> dict[str, Any]:
    """Arma el contexto del formulario de carrera.

    Args:
        carrera: Carrera en edicion, o None para alta.
        datos: Valores actuales del formulario.

    Returns:
        dict: Contexto para ``carrera_form.html``.
    """
    return {
        "carrera": carrera,
        "datos": datos,
        "materias": Materia.query.order_by(Materia.nombre).all(),
    }


@bp.route("/carreras")
def carreras() -> ResponseReturnValue:
    """Lista las carreras con sus materias y asignaciones.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    lista = Carrera.query.order_by(Carrera.nombre).all()
    materias, asignaciones = _conteos_carreras()
    return render_template(
        "academic/carreras.html",
        carreras=lista,
        materias_por_carrera=materias,
        asignaciones_por_carrera=asignaciones,
    )


@bp.route("/carreras/nueva", methods=["GET", "POST"])
def nueva_carrera() -> ResponseReturnValue:
    """Crea una carrera con nombre y codigo unicos.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    datos: dict[str, str | None] = {"nombre": "", "codigo": ""}
    if request.method == "POST":
        datos = _datos_formulario_carrera()
        error = _error_carrera(datos["nombre"], datos["codigo"])
        if error:
            flash(error, "error")
            return render_template(
                "academic/carrera_form.html",
                **_contexto_formulario_carrera(None, datos),
            )
        carrera = Carrera(nombre=datos["nombre"], codigo=datos["codigo"])
        db.session.add(carrera)
        db.session.flush()
        _asignar_materias_carrera(carrera)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Ya existe una carrera con ese nombre o código.", "error")
            return render_template(
                "academic/carrera_form.html",
                **_contexto_formulario_carrera(None, datos),
            )
        flash(f"Carrera '{carrera.nombre}' creada.", "success")
        return redirect(url_for("main.carreras"))
    return render_template(
        "academic/carrera_form.html",
        **_contexto_formulario_carrera(None, datos),
    )


@bp.route("/carreras/<int:id>/editar", methods=["GET", "POST"])
def editar_carrera(id: int) -> ResponseReturnValue:
    """Renombra o cambia el codigo de una carrera.

    Args:
        id: ID de la carrera.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    carrera = db.get_or_404(Carrera, id)
    datos: dict[str, str | None] = {
        "nombre": carrera.nombre,
        "codigo": carrera.codigo or "",
    }
    if request.method == "POST":
        datos = _datos_formulario_carrera()
        error = _error_carrera(datos["nombre"], datos["codigo"], id_carrera=id)
        if error:
            flash(error, "error")
            return render_template(
                "academic/carrera_form.html",
                **_contexto_formulario_carrera(carrera, datos),
            )
        carrera.nombre = datos["nombre"]
        carrera.codigo = datos["codigo"]
        _asignar_materias_carrera(carrera)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("Ya existe una carrera con ese nombre o código.", "error")
            return render_template(
                "academic/carrera_form.html",
                **_contexto_formulario_carrera(carrera, datos),
            )
        flash("Carrera actualizada.", "success")
        return redirect(url_for("main.carreras"))
    return render_template(
        "academic/carrera_form.html",
        **_contexto_formulario_carrera(carrera, datos),
    )


@bp.route("/carreras/<int:id>/eliminar", methods=["POST"])
def eliminar_carrera(id: int) -> ResponseReturnValue:
    """Elimina una carrera vacia y sin asignaciones.

    Args:
        id: ID de la carrera.

    Returns:
        ResponseReturnValue: Redireccion al listado.
    """
    carrera = db.get_or_404(Carrera, id)
    if carrera.codigo == CODIGO_SIN_CARRERA:
        flash("No se puede eliminar la carrera 'Sin carrera'.", "error")
        return redirect(url_for("main.carreras"))
    if carrera.materias:
        flash(
            "No se puede eliminar: la carrera tiene materias asociadas. "
            "Reasigná sus materias antes de eliminarla.",
            "error",
        )
        return redirect(url_for("main.carreras"))
    nombre = carrera.nombre
    _crear_respaldo(
        f"carrera_{id}", detalle=f"Antes de eliminar la carrera '{nombre}'"
    )
    db.session.delete(carrera)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("No se pudo eliminar la carrera.", "error")
        return redirect(url_for("main.carreras"))
    flash(f"Carrera '{nombre}' eliminada.", "success")
    return redirect(url_for("main.carreras"))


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
        "academic/materias.html",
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
        datos["color"] = _color_materia(datos)
        error = _error_materia(
            datos["codigoSiu"],
            datos["nombre"],
            cupo=datos["cupo"],
            modalidad=datos["modalidad"],
        )
        if not es_color_valido(datos["color"]):
            error = "El color debe ser hexadecimal (#RRGGBB)."
        if not datos["idCarrera"]:
            error = "Debés seleccionar una carrera."
        error = error or _error_docentes_materia()
        if error:
            flash(error, "error")
            return render_template(
                "academic/materia_form.html", **_contexto_formulario_materia()
            )
        materia = Materia(**datos)
        db.session.add(materia)
        _asignar_docentes_materia(materia)
        db.session.commit()
        flash(f"Materia '{materia.nombre}' creada.", "success")
        return redirect(url_for("main.materias"))
    return render_template(
        "academic/materia_form.html", **_contexto_formulario_materia()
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
        datos["color"] = _color_materia(datos, materia)
        error = _error_materia(
            datos["codigoSiu"],
            datos["nombre"],
            id_materia=id,
            cupo=datos["cupo"],
            modalidad=datos["modalidad"],
        )
        if not es_color_valido(datos["color"]):
            error = "El color debe ser hexadecimal (#RRGGBB)."
        if not datos["idCarrera"]:
            error = "Debés seleccionar una carrera."
        error = error or _error_docentes_materia()
        if error:
            flash(error, "error")
            return render_template(
                "academic/materia_form.html",
                **_contexto_formulario_materia(materia),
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
        "academic/materia_form.html", **_contexto_formulario_materia(materia)
    )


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
        "academic/materias_sin_carrera.html",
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
            "academic/materias_reasignar_preview.html",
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
