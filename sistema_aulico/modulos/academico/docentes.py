"""Rutas de docentes y planilla Excel."""

from __future__ import annotations

import io
import os
import tempfile
from typing import Any

from flask import flash, redirect, render_template, request, send_file, url_for
from flask.typing import ResponseReturnValue
from sqlalchemy.orm import selectinload

from core.blueprint import bp
from core.constantes import (
    PAGINACION_MAXIMA,
    PAGINACION_POR_DEFECTO,
)
from core.registro import obtener_logger
from core.utilidades import _ids_formulario, hora_a_minutos
from data.modelos import (
    DIAS_SEMANA,
    Aula,
    Carrera,
    DisponibilidadDocente,
    Docente,
    DocenteHorarioPreferido,
    Materia,
    db,
)
from modulos.academico.docentes_excel import (
    generar_planilla_docentes,
    importar_planilla_docentes,
)
from modulos.academico.validaciones import (
    error_email,
    error_legajo,
    error_nombre_docente,
    error_telefono,
    normalizar_email,
    normalizar_legajo,
    normalizar_nombre_docente,
    normalizar_telefono,
)

LOGGER = obtener_logger()


def _datos_formulario_docente() -> dict[str, Any]:
    """Lee y normaliza los campos basicos del formulario de docente.

    Returns:
        dict: Datos listos para crear o actualizar una instancia de Docente.
    """
    return {
        "nombre": normalizar_nombre_docente(request.form.get("nombre")),
        "email": normalizar_email(request.form.get("email")),
        "telefono": normalizar_telefono(request.form.get("telefono")),
        "legajo": normalizar_legajo(request.form.get("legajo")),
        "activo": "activo" in request.form,
        "observaciones": request.form.get("observaciones", "").strip() or None,
    }


def _error_legajo(
    legajo: str | None, id_docente: int | None = None
) -> str | None:
    """Valida que el legajo no este repetido.

    Args:
        legajo: Numero de legajo (puede ser None).
        id_docente: ID del docente en edicion, para excluirse.

    Returns:
        str | None: Mensaje de error, o None si es valido.
    """
    if not legajo:
        return None
    consulta = Docente.query.filter(
        db.func.lower(Docente.legajo) == legajo.lower()
    )
    if id_docente:
        consulta = consulta.filter(Docente.id_docente != id_docente)
    if consulta.first():
        return f"Ya existe un docente con el legajo '{legajo}'."
    return None


def _errores_formulario_docente(
    datos: dict[str, Any],
    id_docente: int | None = None,
) -> dict[str, str]:
    """Valida los datos basicos del formulario de docente.

    Args:
        datos: Datos normalizados del formulario.
        id_docente: ID del docente en edicion, para excluirse.

    Returns:
        dict[str, str]: Errores indexados por campo.
    """
    errores: dict[str, str] = {}
    validaciones = (
        ("nombre", error_nombre_docente(datos["nombre"])),
        ("email", error_email(datos["email"])),
        ("telefono", error_telefono(datos["telefono"])),
        ("legajo", error_legajo(datos["legajo"])),
    )
    for campo, mensaje in validaciones:
        if mensaje:
            errores[campo] = mensaje
    errorLegajo = _error_legajo(datos["legajo"], id_docente=id_docente)
    if errorLegajo and "legajo" not in errores:
        errores["legajo"] = errorLegajo
    return errores


def _leer_franjas(prefijo: str) -> list[tuple[int, str, str]]:
    """Lee las franjas horarias cargadas en el formulario de docente.

    Args:
        prefijo: Prefijo de los campos (por ejemplo "disponibilidad").

    Returns:
        list: Tuplas (dia_semana, hora_inicio, hora_fin).
    """
    dias = request.form.getlist(f"{prefijo}_dia[]")
    inicios = request.form.getlist(f"{prefijo}_inicio[]")
    fines = request.form.getlist(f"{prefijo}_fin[]")
    franjas = []
    for dia, inicio, fin in zip(dias, inicios, fines, strict=False):
        if dia and inicio and fin:
            franjas.append((int(dia), inicio, fin))
    return franjas


def _fusionar_franjas(
    franjas: list[tuple[int, str, str]],
) -> list[tuple[int, str, str]]:
    """Fusiona franjas superpuestas o contiguas del mismo dia.

    Args:
        franjas: Lista de tuplas (dia_semana, hora_inicio, hora_fin).

    Returns:
        list: Franjas ordenadas y fusionadas.
    """
    porDia = {}
    for dia, inicio, fin in franjas:
        porDia.setdefault(dia, []).append((inicio, fin))
    fusionadas = []
    for dia in sorted(porDia):
        rangos = sorted(
            porDia[dia],
            key=lambda rango: hora_a_minutos(rango[0]),
        )
        inicioActual, finActual = rangos[0]
        for inicio, fin in rangos[1:]:
            finActualMin = hora_a_minutos(finActual)
            inicioMin = hora_a_minutos(inicio)
            if inicioMin <= finActualMin:
                finActual = max(finActual, fin)
            else:
                fusionadas.append((dia, inicioActual, finActual))
                inicioActual, finActual = (inicio, fin)
        fusionadas.append((dia, inicioActual, finActual))
    return fusionadas


def _error_franjas(
    franjas: list[tuple[int, str, str]], etiqueta: str
) -> str | None:
    """Valida formato, orden, duplicados y superposiciones de franjas.

    Args:
        franjas: Lista de tuplas (dia_semana, hora_inicio, hora_fin).
        etiqueta: Nombre de la seccion, para el mensaje de error.

    Returns:
        str | None: Mensaje de error, o None si las franjas son validas.
    """
    vistas = set()
    porDia = {}
    for dia, inicio, fin in franjas:
        try:
            minutosInicio = hora_a_minutos(inicio)
            minutosFin = hora_a_minutos(fin)
        except (ValueError, IndexError):
            return f"Las horas de {etiqueta} deben tener el formato HH:MM."
        if minutosInicio >= minutosFin:
            nombreDia = DIAS_SEMANA.get(dia, dia)
            return (
                f"En {etiqueta}, la hora de fin debe ser posterior a la de "
                f"inicio ({nombreDia})."
            )
        clave = (dia, inicio, fin)
        if clave in vistas:
            return f"Hay una franja repetida en {etiqueta}."
        vistas.add(clave)
        porDia.setdefault(dia, []).append((minutosInicio, minutosFin))
    for dia, rangos in porDia.items():
        rangos.sort()
        for anterior, siguiente in zip(rangos, rangos[1:], strict=False):
            if siguiente[0] < anterior[1]:
                nombreDia = DIAS_SEMANA.get(dia, dia)
                return (
                    f"Hay franjas superpuestas en {etiqueta} ({nombreDia}). "
                    "Marcá 'fusionar automáticamente' o corregilas."
                )
    return None


def _asignar_relaciones_docente(docente: Docente) -> None:
    """Asigna carreras, materias y aulas preferidas al docente.

    Toda materia guardada debe pertenecer a alguna de las carreras del
    docente. Si una materia pertenece a una carrera no seleccionada, la
    carrera se agrega de forma automatica y se registra en el log.

    Args:
        docente: Instancia de Docente a completar.
    """
    idsCarreras = _ids_formulario("carreras")
    idsMaterias = _ids_formulario("materias")
    idsAulas = _ids_formulario("aulas_preferidas")
    carreras = (
        Carrera.query.filter(Carrera.idCarrera.in_(idsCarreras)).all()
        if idsCarreras
        else []
    )
    materias = (
        Materia.query.filter(Materia.idMateria.in_(idsMaterias)).all()
        if idsMaterias
        else []
    )
    idsCarrerasActuales = {carrera.idCarrera for carrera in carreras}
    for materia in materias:
        if materia.idCarrera and materia.idCarrera not in idsCarrerasActuales:
            carreras.append(materia.carrera)
            idsCarrerasActuales.add(materia.idCarrera)
            LOGGER.info(
                "[DOCENTE] Carrera '%s' agregada de forma automatica por la "
                "materia '%s' del docente %s.",
                materia.carrera.nombre,
                materia.nombre,
                docente.id_docente or docente.nombre,
            )
    docente.carreras = carreras
    docente.materias = materias
    docente.aulas_preferidas = (
        Aula.query.filter(Aula.id_aula.in_(idsAulas)).all() if idsAulas else []
    )


def _reemplazar_franjas(
    id_docente: int, modelo: Any, franjas: list[tuple[int, str, str]]
) -> None:
    """Reemplaza las franjas horarias de un docente.

    Args:
        id_docente: ID del docente.
        modelo: Modelo de franja (DisponibilidadDocente o
            DocenteHorarioPreferido).
        franjas: Lista de tuplas (dia_semana, hora_inicio, hora_fin).
    """
    modelo.query.filter_by(id_docente=id_docente).delete()
    db.session.flush()
    for dia, inicio, fin in franjas:
        db.session.add(
            modelo(
                id_docente=id_docente,
                dia_semana=dia,
                hora_inicio=inicio,
                hora_fin=fin,
            )
        )


def _contexto_formulario_docente(
    docente: Docente | None = None,
    errores: dict[str, str] | None = None,
    carrera_sugerida: int | None = None,
) -> dict[str, Any]:
    """Arma el contexto comun para alta y edicion de docentes.

    Args:
        docente: Docente en edicion, o None para alta.
        errores: Errores por campo del formulario.
        carrera_sugerida: Carrera preseleccionada al crear el docente.

    Returns:
        dict: Contexto para renderizar docente_form.html.
    """
    erroresCampos = errores or {}
    return {
        "docente": docente,
        "carreras": Carrera.query.order_by(Carrera.nombre).all(),
        "materias": Materia.query.order_by(Materia.nombre).all(),
        "aulas": Aula.query.order_by(Aula.nombre).all(),
        "carrera_sugerida": carrera_sugerida,
        "errores_campos": erroresCampos,
        "errores_resumen": list(dict.fromkeys(erroresCampos.values())),
    }


@bp.route("/docentes")
def docentes() -> ResponseReturnValue:
    """Lista los docentes registrados, con filtro opcional por nombre.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    filtroQ = request.args.get("q", "").strip()
    filtroCarrera = request.args.get("carrera", type=int)
    filtroMateria = request.args.get("materia", type=int)
    filtroActivo = request.args.get("activo", "").strip()
    query = Docente.query.options(
        selectinload(Docente.carreras),
        selectinload(Docente.materias),
        selectinload(Docente.aulas_preferidas).selectinload(Aula.locacion),
        selectinload(Docente.disponibilidades),
        selectinload(Docente.horarios_preferidos),
    )
    if filtroQ:
        patron = f"%{filtroQ}%"
        query = query.filter(
            db.or_(
                Docente.nombre.ilike(patron),
                Docente.email.ilike(patron),
                Docente.legajo.ilike(patron),
            )
        )
    if filtroCarrera:
        query = query.filter(Docente.carreras.any(idCarrera=filtroCarrera))
    if filtroMateria:
        query = query.filter(Docente.materias.any(idMateria=filtroMateria))
    if filtroActivo == "1":
        query = query.filter(Docente.activo.is_(True))
    elif filtroActivo == "0":
        query = query.filter(Docente.activo.is_(False))
    perPage = min(
        max(
            request.args.get("per_page", PAGINACION_POR_DEFECTO, type=int),
            1,
        ),
        PAGINACION_MAXIMA,
    )
    pagina = query.order_by(Docente.nombre).paginate(
        page=request.args.get("page", 1, type=int),
        per_page=perPage,
        error_out=False,
    )
    lista = pagina.items
    return render_template(
        "academic/docentes.html",
        docentes=lista,
        carreras=Carrera.query.order_by(Carrera.nombre).all(),
        materias=Materia.query.order_by(Materia.nombre).all(),
        filtro_q=filtroQ,
        filtro_carrera=filtroCarrera,
        filtro_materia=filtroMateria,
        filtro_activo=filtroActivo,
        paginacion=pagina,
        total=pagina.total,
        filtros={
            "q": filtroQ,
            "carrera": filtroCarrera or "",
            "materia": filtroMateria or "",
            "activo": filtroActivo,
        },
        dias=DIAS_SEMANA,
    )


@bp.route("/docentes/planilla", methods=["GET", "POST"])
def planilla_docentes() -> ResponseReturnValue:
    """Descarga o importa la planilla Excel de docentes.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    if request.method == "POST":
        archivo = request.files.get("archivo")
        if not archivo or not archivo.filename:
            flash("Seleccioná una planilla .xlsx.", "error")
            return redirect(url_for("main.docentes"))
        if not archivo.filename.lower().endswith(".xlsx"):
            flash("La planilla debe ser formato .xlsx.", "error")
            return redirect(url_for("main.docentes"))
        descriptor, ruta = tempfile.mkstemp(suffix=".xlsx")
        os.close(descriptor)
        archivo.save(ruta)
        try:
            resumen = importar_planilla_docentes(ruta)
        except Exception as error:
            db.session.rollback()
            flash(f"No se pudo importar la planilla: {error}", "error")
            return redirect(url_for("main.docentes"))
        finally:
            if os.path.exists(ruta):
                os.remove(ruta)
        flash(
            f"Planilla procesada: {resumen['creados']} docente(s) creado(s) "
            f"y {resumen['actualizados']} actualizado(s).",
            "success",
        )
        for advertencia in resumen["advertencias"]:
            flash(advertencia, "warning")
        return redirect(url_for("main.docentes"))
    docentesLista = (
        Docente.query.options(
            selectinload(Docente.carreras), selectinload(Docente.materias)
        )
        .order_by(Docente.nombre)
        .all()
    )
    libro = generar_planilla_docentes(docentesLista)
    buffer = io.BytesIO()
    libro.save(buffer)
    buffer.seek(0)
    return send_file(
        buffer,
        as_attachment=True,
        download_name="docentes.xlsx",
        mimetype=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )


@bp.route("/docentes/nuevo", methods=["GET", "POST"])
def nuevo_docente() -> ResponseReturnValue:
    """Crea un docente con sus carreras, materias, aulas y franjas.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    carreraSugerida = request.args.get("carrera", type=int)
    if request.method == "POST":
        datos = _datos_formulario_docente()
        erroresDatos = _errores_formulario_docente(datos)
        if erroresDatos:
            return render_template(
                "academic/docente_form.html",
                **_contexto_formulario_docente(
                    errores=erroresDatos,
                    carrera_sugerida=carreraSugerida,
                ),
            )
        disponibilidades = _leer_franjas("disponibilidad")
        preferidos = _leer_franjas("preferido")
        if "fusionar_franjas" in request.form:
            disponibilidades = _fusionar_franjas(disponibilidades)
            preferidos = _fusionar_franjas(preferidos)
        erroresFranjas = {}
        errorDisponibilidad = _error_franjas(disponibilidades, "disponibilidad")
        errorPreferidos = _error_franjas(preferidos, "horarios preferidos")
        if errorDisponibilidad:
            erroresFranjas["disponibilidad"] = errorDisponibilidad
        if errorPreferidos:
            erroresFranjas["preferido"] = errorPreferidos
        if erroresFranjas:
            return render_template(
                "academic/docente_form.html",
                **_contexto_formulario_docente(
                    errores=erroresFranjas,
                    carrera_sugerida=carreraSugerida,
                ),
            )
        docente = Docente(**datos)
        db.session.add(docente)
        db.session.flush()
        _asignar_relaciones_docente(docente)
        db.session.flush()
        _reemplazar_franjas(
            docente.id_docente, DisponibilidadDocente, disponibilidades
        )
        _reemplazar_franjas(
            docente.id_docente, DocenteHorarioPreferido, preferidos
        )
        db.session.commit()
        flash(f"Docente '{docente.nombre}' creado.", "success")
        return redirect(url_for("main.docentes"))
    return render_template(
        "academic/docente_form.html",
        **_contexto_formulario_docente(carrera_sugerida=carreraSugerida),
    )


@bp.route("/docentes/<int:id>/editar", methods=["GET", "POST"])
def editar_docente(id: int) -> ResponseReturnValue:
    """Edita un docente y reemplaza sus franjas horarias.

    Args:
        id: ID del docente a editar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    docente = db.get_or_404(Docente, id)
    if request.method == "POST":
        datos = _datos_formulario_docente()
        erroresDatos = _errores_formulario_docente(datos, id_docente=id)
        if erroresDatos:
            return render_template(
                "academic/docente_form.html",
                **_contexto_formulario_docente(docente, errores=erroresDatos),
            )
        disponibilidades = _leer_franjas("disponibilidad")
        preferidos = _leer_franjas("preferido")
        if "fusionar_franjas" in request.form:
            disponibilidades = _fusionar_franjas(disponibilidades)
            preferidos = _fusionar_franjas(preferidos)
        erroresFranjas = {}
        errorDisponibilidad = _error_franjas(disponibilidades, "disponibilidad")
        errorPreferidos = _error_franjas(preferidos, "horarios preferidos")
        if errorDisponibilidad:
            erroresFranjas["disponibilidad"] = errorDisponibilidad
        if errorPreferidos:
            erroresFranjas["preferido"] = errorPreferidos
        if erroresFranjas:
            return render_template(
                "academic/docente_form.html",
                **_contexto_formulario_docente(docente, errores=erroresFranjas),
            )
        for campo, valor in datos.items():
            setattr(docente, campo, valor)
        _asignar_relaciones_docente(docente)
        _reemplazar_franjas(
            docente.id_docente, DisponibilidadDocente, disponibilidades
        )
        _reemplazar_franjas(
            docente.id_docente, DocenteHorarioPreferido, preferidos
        )
        db.session.commit()
        flash("Docente actualizado.", "success")
        return redirect(url_for("main.docentes"))
    return render_template(
        "academic/docente_form.html", **_contexto_formulario_docente(docente)
    )


@bp.route("/docentes/<int:id>/eliminar", methods=["POST"])
def eliminar_docente(id: int) -> ResponseReturnValue:
    """Elimina un docente y sus franjas horarias asociadas.

    Args:
        id: ID del docente a eliminar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    docente = db.get_or_404(Docente, id)
    db.session.delete(docente)
    db.session.commit()
    flash("Docente eliminado.", "success")
    return redirect(url_for("main.docentes"))
