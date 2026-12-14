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
from core.constantes import (
    ANIO_PLAN_MAX,
    ANIO_PLAN_MIN,
    ANIOS_CARRERA_DEFECTO,
    ANIOS_CARRERA_MAX,
    ANIOS_CARRERA_MIN,
    CUATRIMESTRES_PLAN,
    CUPO_MAXIMO,
    ETIQUETAS_CUATRIMESTRE_PLAN,
    ETIQUETAS_REGIMEN_CARRERA,
    MODALIDADES_VALIDAS,
    PAGINACION_MAXIMA,
    PAGINACION_POR_DEFECTO,
    REGIMEN_CARRERA_DEFECTO,
    REGIMENES_CARRERA,
)
from core.utilidades import (
    _entero_opcional,
    _ids_formulario,
)
from data.modelos import (
    Asignacion,
    Carrera,
    Docente,
    Materia,
    Periodo,
    db,
)
from data.respaldos import _crear_respaldo
from modulos.academico.materias import (
    aplicar_reasignacion,
    planificar_reasignacion,
)
from modulos.academico.validaciones import (
    error_codigo_materia,
    normalizar_codigo_materia,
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
        "codigoSiu": normalizar_codigo_materia(request.form.get("codigoSiu")),
        "nombre": request.form.get("nombre", "").strip(),
        "idCarrera": int(idCarrera) if idCarrera else None,
        "regimen": request.form.get("regimen", "cuatrimestral"),
        "modalidad": modalidad,
        "esVirtual": modalidad == "virtual",
        "anioPlan": _entero_opcional(request.form.get("anioPlan")),
        "cuatrimestrePlan": _entero_opcional(
            request.form.get("cuatrimestrePlan")
        ),
        "idPeriodoDictado": _entero_opcional(
            request.form.get("idPeriodoDictado")
        ),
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


def _error_anio_carrera(
    anio_plan: int,
    id_carrera: int | None,
) -> str | None:
    """Valida el año del plan contra la duración de la carrera.

    Args:
        anio_plan: Año del plan de estudios propuesto.
        id_carrera: Carrera elegida para acotar el año del plan.

    Returns:
        str | None: Mensaje de error, o ``None`` si el año es válido.
    """
    if not id_carrera:
        return None
    carrera = db.session.get(Carrera, id_carrera)
    if not carrera or anio_plan <= carrera.anios:
        return None
    return (
        f"El año del plan {anio_plan} supera la cantidad de años de "
        f"la carrera seleccionada (máximo {carrera.anios})."
    )


def _error_plan_materia(
    anio_plan: int | None,
    cuatrimestre_plan: int | None,
    id_periodo_dictado: int | None,
    id_carrera: int | None = None,
) -> str | None:
    """Valida año, cuatrimestre y período de dictado de una materia.

    El año del plan no puede superar la cantidad de años de la carrera
    elegida; la plantilla sólo ofrece las opciones válidas y esta regla
    cubre los envíos fuera de ese rango.

    Args:
        anio_plan: Año del plan de estudios.
        cuatrimestre_plan: Cuatrimestre del plan.
        id_periodo_dictado: Período habitual de dictado.
        id_carrera: Carrera elegida para acotar el año del plan.

    Returns:
        str | None: Mensaje de error, o ``None`` si es válido.
    """
    if anio_plan is not None and not (
        ANIO_PLAN_MIN <= anio_plan <= ANIO_PLAN_MAX
    ):
        return (
            "El año del plan debe estar entre "
            f"{ANIO_PLAN_MIN} y {ANIO_PLAN_MAX}."
        )
    if anio_plan is not None:
        errorCarrera = _error_anio_carrera(anio_plan, id_carrera)
        if errorCarrera:
            return errorCarrera
    if (
        cuatrimestre_plan is not None
        and cuatrimestre_plan not in CUATRIMESTRES_PLAN
    ):
        return "El cuatrimestre del plan no es válido."
    if id_periodo_dictado and not db.session.get(Periodo, id_periodo_dictado):
        return "El período de dictado seleccionado no existe."
    return None


def _error_duplicado_materia(
    codigo: str | None,
    nombre: str,
    id_materia: int | None,
) -> str | None:
    """Valida que código y nombre no estén repetidos.

    Args:
        codigo: Código de la materia.
        nombre: Nombre de la materia.
        id_materia: ID de la materia en edición.

    Returns:
        str | None: Mensaje de error, o ``None`` si no hay duplicados.
    """
    consultaCodigo = None
    if codigo:
        consultaCodigo = Materia.query.filter(
            db.func.lower(Materia.codigoSiu) == codigo.lower()
        )
    consultaNombre = Materia.query.filter(
        db.func.lower(Materia.nombre) == nombre.lower()
    )
    if id_materia:
        if consultaCodigo is not None:
            consultaCodigo = consultaCodigo.filter(
                Materia.idMateria != id_materia
            )
        consultaNombre = consultaNombre.filter(Materia.idMateria != id_materia)
    if consultaCodigo is not None and consultaCodigo.first():
        return f"Ya existe una materia con el código '{codigo}'."
    if consultaNombre.first():
        return f"Ya existe una materia con el nombre '{nombre}'."
    return None


def _error_materia(
    codigo: str | None,
    nombre: str,
    id_materia: int | None = None,
    cupo: int | None = None,
    modalidad: str | None = None,
    anio_plan: int | None = None,
    cuatrimestre_plan: int | None = None,
    id_periodo_dictado: int | None = None,
    id_carrera: int | None = None,
) -> str | None:
    """Valida codigo, nombre, plan, cupo, modalidad y unicidad.

    Args:
        codigo: Codigo SIU de la materia.
        nombre: Nombre de la materia.
        id_materia: ID de la materia en edicion, para excluirse.
        cupo: Cupo de alumnos (puede ser None).
        modalidad: Modalidad declarada de la materia.
        anio_plan: Año del plan de estudios (puede ser None).
        cuatrimestre_plan: Cuatrimestre del plan (puede ser None).
        id_periodo_dictado: Periodo habitual de dictado.
        id_carrera: Carrera elegida para validar el año del plan.

    Returns:
        str | None: Mensaje de error, o None si es valida.
    """
    errorCodigo = error_codigo_materia(codigo)
    if errorCodigo:
        return errorCodigo
    if not nombre:
        return "El nombre de materia es obligatorio."
    if modalidad not in MODALIDADES_VALIDAS:
        return "Debés seleccionar la modalidad de la materia."
    errorPlan = _error_plan_materia(
        anio_plan,
        cuatrimestre_plan,
        id_periodo_dictado,
        id_carrera=id_carrera,
    )
    if errorPlan:
        return errorPlan
    if cupo is not None and (not 1 <= cupo <= CUPO_MAXIMO):
        return f"El cupo de la materia debe estar entre 1 y {CUPO_MAXIMO}."
    return _error_duplicado_materia(codigo, nombre, id_materia)


def _asignar_docentes_materia(materia: Materia) -> None:
    """Asigna los docentes y auxiliares seleccionados a una materia.

    Los docentes y auxiliares asignados se agregan a la carrera de la
    materia para mantener sincronizadas ambas relaciones.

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
    carrera = (
        db.session.get(Carrera, materia.idCarrera)
        if materia.idCarrera
        else None
    )
    if carrera and carrera.codigo != CODIGO_SIN_CARRERA:
        for docente in materia.docentes + materia.auxiliares:
            if carrera not in docente.carreras:
                docente.carreras.append(carrera)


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


def _errores_campos_materia(error: str | None) -> dict[str, str]:
    """Asocia un mensaje de materia con su campo del formulario.

    Args:
        error: Mensaje de error, o ``None``.

    Returns:
        dict[str, str]: Error indexado por nombre de campo.
    """
    if not error:
        return {}
    reglas = (
        ("código", "codigoSiu"),
        ("codigo", "codigoSiu"),
        ("nombre", "nombre"),
        ("año del plan", "anioPlan"),
        ("cuatrimestre del plan", "cuatrimestrePlan"),
        ("período de dictado", "idPeriodoDictado"),
        ("cupo", "cupo"),
        ("color", "color"),
        ("carrera", "idCarrera"),
        ("docente", "docentes"),
        ("auxiliar", "docentes"),
        ("modalidad", "modalidad"),
    )
    texto = error.lower()
    for clave, campo in reglas:
        if clave in texto:
            return {campo: error}
    return {}


def _contexto_formulario_materia(
    materia: Materia | None = None,
    errores: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Arma el contexto para alta y edicion de materias.

    Args:
        materia: Materia en edicion, o None para alta.
        errores: Errores por campo del formulario.

    Returns:
        dict[str, Any]: Contexto para materia_form.html.
    """
    erroresCampos = errores or {}
    return {
        "materia": materia,
        "carreras": Carrera.query.order_by(Carrera.nombre).all(),
        "docentes": Docente.query.options(selectinload(Docente.carreras))
        .order_by(Docente.nombre)
        .all(),
        "periodos": Periodo.query.order_by(
            Periodo.anio.desc(), Periodo.cuatrimestre
        ).all(),
        "anios_plan": range(ANIO_PLAN_MIN, ANIO_PLAN_MAX + 1),
        "etiquetas_cuatrimestre": ETIQUETAS_CUATRIMESTRE_PLAN,
        "errores_campos": erroresCampos,
        "errores_resumen": list(dict.fromkeys(erroresCampos.values())),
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


def _filtros_listado_materias() -> dict[str, Any]:
    """Lee los filtros del listado de materias.

    Returns:
        dict: Filtros normalizados.
    """
    return {
        "carrera": request.args.get("carrera", type=int),
        "anio_plan": request.args.get("anioPlan", type=int),
        "periodo": request.args.get("periodo", type=int),
        "docente": request.args.get("docente", type=int),
        "q": request.args.get("q", "").strip(),
        "estado": request.args.get("estado", "").strip(),
    }


def _query_materias(filtros: dict[str, Any]) -> Any:
    """Aplica los filtros al listado de materias.

    Args:
        filtros: Filtros normalizados.

    Returns:
        Any: Consulta de materias filtrada y ordenada.
    """
    query = Materia.query.options(
        selectinload(Materia.carrera),
        selectinload(Materia.docentes),
        selectinload(Materia.periodo_dictado),
    )
    for clave, columna in (
        ("carrera", Materia.idCarrera),
        ("anio_plan", Materia.anioPlan),
        ("periodo", Materia.idPeriodoDictado),
    ):
        if filtros[clave]:
            query = query.filter(columna == filtros[clave])
    if filtros["docente"]:
        query = query.filter(
            Materia.docentes.any(id_docente=filtros["docente"])
        )
    if filtros["q"]:
        patron = f"%{filtros['q']}%"
        query = query.filter(
            db.or_(
                Materia.nombre.ilike(patron),
                Materia.codigoSiu.ilike(patron),
            )
        )
    if filtros["estado"] == "sin_docentes":
        query = query.filter(~Materia.docentes.any())
    elif filtros["estado"] == "sin_codigo":
        query = query.filter(
            db.or_(Materia.codigoSiu.is_(None), Materia.codigoSiu == "")
        )
    elif filtros["estado"] == "sin_carrera":
        query = query.join(Carrera).filter(Carrera.codigo == "SIN")
    return query.order_by(Materia.nombre)


def _anios_plan_disponibles() -> list[int]:
    """Obtiene los años de plan usados por las materias.

    Returns:
        list: Años ordenados sin repetir.
    """
    return [
        fila[0]
        for fila in db.session.query(Materia.anioPlan)
        .filter(Materia.anioPlan.isnot(None))
        .distinct()
        .order_by(Materia.anioPlan)
        .all()
    ]


def _datos_formulario_carrera() -> dict[str, Any]:
    """Lee y normaliza los campos del formulario de carrera.

    Returns:
        dict: Nombre, codigo, cantidad de años y régimen de la carrera.
    """
    valorAnios = request.form.get("anios", "").strip()
    if not valorAnios:
        anios = ANIOS_CARRERA_DEFECTO
    else:
        try:
            anios = int(valorAnios)
        except ValueError:
            anios = 0
    regimen = request.form.get("regimen", "").strip() or (
        REGIMEN_CARRERA_DEFECTO
    )
    return {
        "nombre": request.form.get("nombre", "").strip(),
        "codigo": request.form.get("codigo", "").strip() or None,
        "anios": anios,
        "regimen": regimen,
    }


def _error_carrera(
    nombre: str,
    codigo: str | None,
    anios: int,
    regimen: str,
    id_carrera: int | None = None,
) -> str | None:
    """Valida nombre, codigo, años y régimen de una carrera.

    Args:
        nombre: Nombre propuesto.
        codigo: Codigo propuesto, opcional.
        anios: Cantidad de años del plan (1 a 8).
        regimen: Regimen de cursado.
        id_carrera: ID a excluir cuando se edita una carrera existente.

    Returns:
        str | None: Mensaje de error, o ``None`` si los datos son validos.
    """
    if not nombre:
        return "El nombre de la carrera es obligatorio."
    if not ANIOS_CARRERA_MIN <= anios <= ANIOS_CARRERA_MAX:
        return (
            "La cantidad de años de la carrera debe estar entre "
            f"{ANIOS_CARRERA_MIN} y {ANIOS_CARRERA_MAX}."
        )
    if regimen not in REGIMENES_CARRERA:
        return "El régimen debe ser cuatrimestral, semestral o anual."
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


def _materias_fuera_rango(
    carrera: Carrera,
    anios_nuevos: int,
) -> list[Materia]:
    """Lista las materias cuyo año supera la duración propuesta.

    Args:
        carrera: Carrera cuya duración se quiere cambiar.
        anios_nuevos: Cantidad de años propuesta.

    Returns:
        list: Materias con ``anioPlan`` mayor que ``anios_nuevos``.
    """
    return [
        materia
        for materia in carrera.materias
        if materia.anioPlan is not None and materia.anioPlan > anios_nuevos
    ]


def _detalle_materias_afectadas(materias: list[Materia]) -> str:
    """Arma el detalle legible de las materias fuera de rango.

    Args:
        materias: Materias afectadas por la reducción.

    Returns:
        str: Nombres de las primeras materias y el resto, si supera cinco.
    """
    nombres = ", ".join(materia.nombre for materia in materias[:5])
    restantes = max(len(materias) - 5, 0)
    if restantes:
        nombres += f" y {restantes} más"
    return nombres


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


def _asignar_docentes_carrera(carrera: Carrera) -> None:
    """Asigna los docentes seleccionados a una carrera.

    Args:
        carrera: Carrera que se esta editando.
    """
    ids = _ids_formulario("docentes")
    carrera.docentes = (
        Docente.query.filter(Docente.id_docente.in_(ids)).all() if ids else []
    )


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
        "docentes": Docente.query.order_by(Docente.nombre).all(),
        "anios_posibles": range(ANIOS_CARRERA_MIN, ANIOS_CARRERA_MAX + 1),
        "regimenes": ETIQUETAS_REGIMEN_CARRERA,
    }


@bp.route("/carreras")
def carreras() -> ResponseReturnValue:
    """Lista las carreras con sus materias y asignaciones.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    filtroQ = request.args.get("q", "").strip()
    filtroDocente = request.args.get("docente", type=int)
    query = Carrera.query.options(selectinload(Carrera.docentes))
    if filtroQ:
        patron = f"%{filtroQ}%"
        query = query.filter(
            db.or_(
                Carrera.nombre.ilike(patron),
                Carrera.codigo.ilike(patron),
            )
        )
    if filtroDocente:
        query = query.filter(Carrera.docentes.any(id_docente=filtroDocente))
    lista = query.order_by(Carrera.nombre).all()
    materias, asignaciones = _conteos_carreras()
    return render_template(
        "academic/carreras.html",
        carreras=lista,
        total=len(lista),
        docentes=Docente.query.order_by(Docente.nombre).all(),
        materias_por_carrera=materias,
        asignaciones_por_carrera=asignaciones,
        filtro_q=filtroQ,
        filtro_docente=filtroDocente,
        etiquetas_regimen=ETIQUETAS_REGIMEN_CARRERA,
    )


@bp.route("/carreras/nueva", methods=["GET", "POST"])
def nueva_carrera() -> ResponseReturnValue:
    """Crea una carrera con nombre, codigo, años y régimen.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    datos: dict[str, Any] = {
        "nombre": "",
        "codigo": "",
        "anios": ANIOS_CARRERA_DEFECTO,
        "regimen": REGIMEN_CARRERA_DEFECTO,
    }
    if request.method == "POST":
        datos = _datos_formulario_carrera()
        error = _error_carrera(
            datos["nombre"],
            datos["codigo"],
            datos["anios"],
            datos["regimen"],
        )
        if error:
            flash(error, "error")
            return render_template(
                "academic/carrera_form.html",
                **_contexto_formulario_carrera(None, datos),
            )
        carrera = Carrera(
            nombre=datos["nombre"],
            codigo=datos["codigo"],
            anios=datos["anios"],
            regimen=datos["regimen"],
        )
        db.session.add(carrera)
        db.session.flush()
        _asignar_materias_carrera(carrera)
        _asignar_docentes_carrera(carrera)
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
    """Renombra o cambia codigo, años y régimen de una carrera.

    Args:
        id: ID de la carrera.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    carrera = db.get_or_404(Carrera, id)
    datos: dict[str, Any] = {
        "nombre": carrera.nombre,
        "codigo": carrera.codigo or "",
        "anios": carrera.anios,
        "regimen": carrera.regimen,
    }
    if request.method == "POST":
        datos = _datos_formulario_carrera()
        error = _error_carrera(
            datos["nombre"],
            datos["codigo"],
            datos["anios"],
            datos["regimen"],
            id_carrera=id,
        )
        if error:
            flash(error, "error")
            return render_template(
                "academic/carrera_form.html",
                **_contexto_formulario_carrera(carrera, datos),
            )
        materiasAfectadas = _materias_fuera_rango(carrera, datos["anios"])
        if materiasAfectadas:
            detalle = _detalle_materias_afectadas(materiasAfectadas)
            flash(
                f"No se puede reducir la duración a {datos['anios']} años: "
                f"{len(materiasAfectadas)} materia(s) superan ese año "
                f"({detalle}).",
                "error",
            )
            return render_template(
                "academic/carrera_form.html",
                **_contexto_formulario_carrera(carrera, datos),
            )
        carrera.nombre = datos["nombre"]
        carrera.codigo = datos["codigo"]
        carrera.anios = datos["anios"]
        carrera.regimen = datos["regimen"]
        _asignar_materias_carrera(carrera)
        _asignar_docentes_carrera(carrera)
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
    filtros = _filtros_listado_materias()
    perPage = min(
        max(
            request.args.get("per_page", PAGINACION_POR_DEFECTO, type=int),
            1,
        ),
        PAGINACION_MAXIMA,
    )
    pagina = _query_materias(filtros).paginate(
        page=request.args.get("page", 1, type=int),
        per_page=perPage,
        error_out=False,
    )
    lista = pagina.items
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
    return render_template(
        "academic/materias.html",
        materias=lista,
        paginacion=pagina,
        total=pagina.total,
        carreras=Carrera.query.order_by(Carrera.nombre).all(),
        docentes=Docente.query.order_by(Docente.nombre).all(),
        periodos=Periodo.query.order_by(
            Periodo.anio.desc(), Periodo.cuatrimestre
        ).all(),
        anios_plan=_anios_plan_disponibles(),
        filtro_carrera=filtros["carrera"],
        filtro_anio_plan=filtros["anio_plan"],
        filtro_periodo=filtros["periodo"],
        filtro_docente=filtros["docente"],
        filtro_q=filtros["q"],
        filtro_estado=filtros["estado"],
        etiquetas_cuatrimestre=ETIQUETAS_CUATRIMESTRE_PLAN,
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
            anio_plan=datos["anioPlan"],
            cuatrimestre_plan=datos["cuatrimestrePlan"],
            id_periodo_dictado=datos["idPeriodoDictado"],
            id_carrera=datos["idCarrera"],
        )
        if not es_color_valido(datos["color"]):
            error = "El color debe ser hexadecimal (#RRGGBB)."
        if not datos["idCarrera"]:
            error = "Debés seleccionar una carrera."
        error = error or _error_docentes_materia()
        if error:
            return render_template(
                "academic/materia_form.html",
                **_contexto_formulario_materia(
                    errores=_errores_campos_materia(error)
                ),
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
            anio_plan=datos["anioPlan"],
            cuatrimestre_plan=datos["cuatrimestrePlan"],
            id_periodo_dictado=datos["idPeriodoDictado"],
            id_carrera=datos["idCarrera"],
        )
        if not es_color_valido(datos["color"]):
            error = "El color debe ser hexadecimal (#RRGGBB)."
        if not datos["idCarrera"]:
            error = "Debés seleccionar una carrera."
        error = error or _error_docentes_materia()
        if error:
            return render_template(
                "academic/materia_form.html",
                **_contexto_formulario_materia(
                    materia, errores=_errores_campos_materia(error)
                ),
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
