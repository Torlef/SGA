"""Confirmacion y creacion de datos de la importacion."""

from __future__ import annotations

from datetime import date
from typing import Any

from flask import flash, request, session

from core.colores import color_para_codigo as _color_para_codigo
from core.constantes import (
    CAPACIDAD_AULA_PREDETERMINADA,
    CUPO_MAXIMO,
    CUPO_PREDETERMINADO,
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
from data.semillas import agregar_horarios_default
from modulos.academico.academia import _carrera_sin_asignar, _materia_por_siu
from modulos.academico.dictados import _vincular_dictado
from modulos.academico.periodos import _fechas_cuatrimestre, _fechas_periodo
from modulos.academico.validaciones import (
    error_codigo_materia,
    normalizar_codigo_materia,
)
from modulos.programacion.importacion_comisiones import (
    _docente_por_nombre,
)
from modulos.programacion.logica import ocupa_aula


def _carrera_por_nombre(nombre: str) -> Carrera:
    """Obtiene o crea una carrera por nombre.

    Args:
        nombre: Nombre de la carrera.

    Returns:
        Carrera: Carrera encontrada o creada.
    """
    carrera = Carrera.query.filter_by(nombre=nombre).first()
    if carrera:
        return carrera
    carrera = Carrera(nombre=nombre)
    db.session.add(carrera)
    db.session.flush()
    return carrera


def _carrera_seleccionada(seleccion: str | None) -> Carrera | None:
    """Resuelve la carrera elegida en el formulario.

    Args:
        seleccion: Valor del selector de carrera.

    Returns:
        Carrera | None: Carrera elegida, o ``None`` si no es valida.
    """
    if seleccion == "sin":
        return _carrera_sin_asignar()
    if not seleccion:
        return None
    try:
        return db.session.get(Carrera, int(seleccion))
    except (TypeError, ValueError):
        return None


def _carrera_importacion(datos: dict[str, Any]) -> Carrera | None:
    """Determina la carrera de la importacion.

    Args:
        datos: Diccionario parseado del Excel.

    Returns:
        Carrera | None: Carrera elegida o detectada, si existe.
    """
    seleccion = request.form.get("idCarrera") or session.get(
        "idCarreraSeleccionada"
    )
    carrera = _carrera_seleccionada(seleccion)
    if not carrera and datos["carrera"]:
        carrera = _carrera_por_nombre(datos["carrera"])
    return carrera


def _obtener_periodo_importacion(
    datos: dict[str, Any],
) -> Periodo | None:
    """Obtiene o crea el periodo de la importacion.

    Args:
        datos: Diccionario parseado del Excel.

    Returns:
        Periodo: Periodo del Excel, o el período genérico si no se informó.
    """
    if not datos["periodo"]:
        periodo = Periodo.query.filter_by(nombre="Sin período").first()
        if periodo:
            return periodo
        periodo = Periodo(
            nombre="Sin período",
            anio=date.today().year,
            cuatrimestre=1,
            fecha_inicio=date(date.today().year, 1, 1),
            fecha_fin=date(date.today().year, 12, 31),
        )
        db.session.add(periodo)
        db.session.flush()
        return periodo
    periodo = Periodo.query.filter_by(nombre=datos["periodo"]["nombre"]).first()
    if periodo:
        return periodo
    inicio, fin = _fechas_cuatrimestre(
        datos["periodo"]["anio"], datos["periodo"]["cuatrimestre"]
    )
    periodo = Periodo(
        nombre=datos["periodo"]["nombre"],
        anio=datos["periodo"]["anio"],
        cuatrimestre=datos["periodo"]["cuatrimestre"],
        fecha_inicio=inicio,
        fecha_fin=fin,
    )
    db.session.add(periodo)
    db.session.flush()
    return periodo


def _cupo_materia(comisiones: list[dict[str, Any]]) -> int | None:
    """Calcula el cupo de una materia a partir de sus comisiones.

    Args:
        comisiones: Comisiones de la materia.

    Returns:
        int | None: Cupo maximo acotado, o ``None`` si no hay cupos.
    """
    cupos = [
        comision.get("cupo") for comision in comisiones if comision.get("cupo")
    ]
    if not cupos:
        return None
    return min(max(cupos), CUPO_MAXIMO)


def _crear_materia_importacion(
    materia_data: dict[str, Any],
    carrera: Carrera,
) -> tuple[Materia, bool]:
    """Obtiene o crea la materia de una fila del Excel.

    Args:
        materia_data: Materia parseada del Excel.
        carrera: Carrera a la que pertenece.

    Returns:
        tuple: Materia resultante e indicador de creacion.
    """
    if materia_data["codigoSiu"]:
        materia = _materia_por_siu(materia_data["codigoSiu"], carrera.idCarrera)
        if materia:
            if materia.anioPlan is None and materia_data["anioPlan"]:
                materia.anioPlan = materia_data["anioPlan"]
            return materia, False
    modalidades = {
        comision["modalidad"] for comision in materia_data["comisiones"]
    }
    modalidad = "presencial"
    if len(modalidades) == 1:
        modalidad = next(iter(modalidades))
    elif modalidades:
        modalidad = "hibrida"
    materia = Materia(
        codigoSiu=materia_data["codigoSiu"],
        nombre=materia_data["nombre"],
        idCarrera=carrera.idCarrera,
        regimen=materia_data["regimen"],
        esVirtual=modalidad == "virtual",
        modalidad=modalidad,
        anioPlan=materia_data["anioPlan"],
        color=_color_para_codigo(materia_data["codigoSiu"]),
        cupo=_cupo_materia(materia_data["comisiones"]),
    )
    db.session.add(materia)
    db.session.flush()
    return materia, True


def _locacion_importacion(
    nombre: str,
) -> tuple[Locacion, bool]:
    """Obtiene o crea una locacion de la importacion.

    Args:
        nombre: Nombre de la locacion.

    Returns:
        tuple: Locacion resultante e indicador de creacion.
    """
    locacion = Locacion.query.filter_by(nombre=nombre).first()
    if locacion:
        return locacion, False
    locacion = Locacion(nombre=nombre, direccion=nombre)
    db.session.add(locacion)
    db.session.flush()
    agregar_horarios_default(locacion.id_locacion)
    db.session.flush()
    return locacion, True


def _aula_importacion(
    nombre: str,
    locacion: Locacion,
) -> tuple[Aula, bool]:
    """Obtiene o crea un aula de la importacion.

    Args:
        nombre: Nombre del aula.
        locacion: Locacion del aula.

    Returns:
        tuple: Aula resultante e indicador de creacion.
    """
    aula = Aula.query.filter_by(
        nombre=nombre, id_locacion=locacion.id_locacion
    ).first()
    if aula:
        return aula, False
    aula = Aula(
        nombre=nombre,
        id_locacion=locacion.id_locacion,
        capacidad=CAPACIDAD_AULA_PREDETERMINADA,
    )
    db.session.add(aula)
    db.session.flush()
    return aula, True


def _locacion_comision(
    comision_data: dict[str, Any],
) -> tuple[Locacion | None, bool]:
    """Obtiene o crea la locacion de una comision.

    Args:
        comision_data: Comision parseada del Excel.

    Returns:
        tuple: Locacion resultante e indicador de creacion.
    """
    if not comision_data["locacion"]:
        return None, False
    return _locacion_importacion(comision_data["locacion"])


def _aula_comision(
    comision_data: dict[str, Any],
    locacion: Locacion | None,
) -> tuple[Aula | None, bool]:
    """Obtiene o crea el aula de una comision.

    Args:
        comision_data: Comision parseada del Excel.
        locacion: Locacion de la comision.

    Returns:
        tuple: Aula resultante e indicador de creacion.
    """
    if not comision_data["aula"] or not locacion:
        return None, False
    return _aula_importacion(comision_data["aula"], locacion)


def _asignacion_existente(
    materia: Materia,
    periodo: Periodo,
    comision_data: dict[str, Any],
    aula: Aula | None,
    docente: Docente | None,
) -> Asignacion | None:
    """Busca una asignacion identica ya guardada.

    Args:
        materia: Materia de la comision.
        periodo: Periodo de la importacion.
        comision_data: Comision parseada del Excel.
        aula: Aula de la comision.
        docente: Docente de la comision.

    Returns:
        Asignacion | None: Asignacion identica, o ``None`` si no existe.
    """
    return Asignacion.query.filter_by(
        idMateria=materia.idMateria,
        idPeriodo=periodo.idPeriodo,
        dia_semana=comision_data["dia"],
        hora_inicio=comision_data["horaInicio"],
        hora_fin=comision_data["horaFin"],
        tipoComision=comision_data["tipo"],
        id_aula=aula.id_aula if aula else None,
        id_docente=docente.id_docente if docente else None,
    ).first()


def _crear_asignacion_importacion(
    materia_data: dict[str, Any],
    comision_data: dict[str, Any],
    materia: Materia,
    periodo: Periodo,
    aula: Aula | None,
    docente: Docente | None,
    carrera: Carrera,
) -> Asignacion:
    """Construye una asignacion a partir de una comision del Excel.

    Args:
        materia_data: Materia parseada del Excel.
        comision_data: Comision parseada del Excel.
        materia: Materia de la comision.
        periodo: Periodo de la importacion.
        aula: Aula de la comision.
        docente: Docente de la comision.
        carrera: Carrera de la materia.

    Returns:
        Asignacion: Asignacion lista para agregar a la sesion.
    """
    fechaInicio, fechaFin = _fechas_periodo(periodo)
    return Asignacion(
        id_aula=aula.id_aula if aula else None,
        tipo_uso="grado",
        materia_codigo=materia_data["codigoSiu"],
        docente_responsable=comision_data["docente"],
        id_docente=docente.id_docente if docente else None,
        dia_semana=comision_data["dia"],
        hora_inicio=comision_data["horaInicio"],
        hora_fin=comision_data["horaFin"],
        fecha_inicio=fechaInicio,
        fecha_fin=fechaFin,
        cantidad_asistentes=min(
            comision_data["cupo"] or CUPO_PREDETERMINADO, CUPO_MAXIMO
        ),
        virtualizada=not ocupa_aula(comision_data["modalidad"]),
        modalidad=comision_data["modalidad"],
        linkVirtual=comision_data.get("linkVirtual"),
        idCarrera=carrera.idCarrera,
        idMateria=materia.idMateria,
        idPeriodo=periodo.idPeriodo,
        tipoComision=comision_data["tipo"],
        cupo=(
            min(comision_data["cupo"], CUPO_MAXIMO)
            if comision_data["cupo"]
            else None
        ),
        auxiliar=comision_data["auxiliar"],
        promociona=comision_data["promociona"],
        nota=comision_data.get("nota"),
    )


def _importar_comisiones_materia(
    materia_data: dict[str, Any],
    materia: Materia,
    periodo: Periodo,
    carrera: Carrera,
) -> dict[str, int]:
    """Importa las comisiones de una materia.

    Args:
        materia_data: Materia parseada del Excel.
        materia: Materia de la comision.
        periodo: Periodo de la importacion.
        carrera: Carrera de la materia.

    Returns:
        dict: Conteos de comisiones creadas, omitidas, aulas y locaciones.
    """
    conteo = {"comisiones": 0, "omitidas": 0, "aulas": 0, "locaciones": 0}
    for comisionData in materia_data["comisiones"]:
        locacion, creadaLocacion = _locacion_comision(comisionData)
        if creadaLocacion:
            conteo["locaciones"] += 1
        aula, creadaAula = _aula_comision(comisionData, locacion)
        if creadaAula:
            conteo["aulas"] += 1
        docente = _docente_por_nombre(
            comisionData["docente"], comisionData.get("legajo")
        )
        existente = _asignacion_existente(
            materia, periodo, comisionData, aula, docente
        )
        if existente:
            conteo["omitidas"] += 1
            continue
        asignacion = _crear_asignacion_importacion(
            materia_data,
            comisionData,
            materia,
            periodo,
            aula,
            docente,
            carrera,
        )
        _vincular_dictado(asignacion)
        db.session.add(asignacion)
        conteo["comisiones"] += 1
    return conteo


def _importar_materias(
    datos: dict[str, Any],
    carrera: Carrera,
    periodo: Periodo,
) -> dict[str, int]:
    """Importa todas las materias y comisiones de la planilla.

    Args:
        datos: Diccionario parseado del Excel.
        carrera: Carrera de la importacion.
        periodo: Periodo de la importacion.

    Returns:
        dict: Totales de materias, comisiones, aulas y locaciones.
    """
    totales = {
        "materias": 0,
        "comisiones": 0,
        "omitidas": 0,
        "aulas": 0,
        "locaciones": 0,
        "codigos_invalidos": 0,
    }
    for materiaData in datos["materias"]:
        codigo = normalizar_codigo_materia(materiaData.get("codigoSiu"))
        if codigo:
            errorCodigo = error_codigo_materia(codigo)
            if errorCodigo:
                totales["codigos_invalidos"] += 1
                continue
        materiaData["codigoSiu"] = codigo
        materia, creada = _crear_materia_importacion(materiaData, carrera)
        if materia.idPeriodoDictado is None:
            materia.idPeriodoDictado = periodo.idPeriodo
        if materia.cuatrimestrePlan is None:
            materia.cuatrimestrePlan = periodo.cuatrimestre
        if creada:
            totales["materias"] += 1
        parcial = _importar_comisiones_materia(
            materiaData, materia, periodo, carrera
        )
        for clave, valor in parcial.items():
            totales[clave] += valor
    return totales


def _mensaje_importacion(totales: dict[str, int]) -> str:
    """Arma el resumen visible de la importacion.

    Args:
        totales: Totales de la importacion.

    Returns:
        str: Mensaje de resumen.
    """
    resumen = (
        f"Importacion completada: {totales['materias']} materias, "
        f"{totales['comisiones']} comisiones"
    )
    if totales["omitidas"] > 0:
        resumen += f", {totales['omitidas']} comisiones omitidas (duplicadas)"
    if totales["aulas"] > 0:
        resumen += f", {totales['aulas']} aulas nuevas"
    if totales["locaciones"] > 0:
        resumen += f", {totales['locaciones']} locaciones nuevas"
    if totales["codigos_invalidos"] > 0:
        resumen += (
            f", {totales['codigos_invalidos']} materias omitidas por "
            "código inválido"
        )
    return resumen


def _flashes_importacion(advertencias: dict[str, int]) -> None:
    """Muestra las advertencias de la importacion.

    Args:
        advertencias: Contadores de advertencias.
    """
    if advertencias["sin_link"]:
        flash(
            f"{advertencias['sin_link']} clase(s) virtual(es) "
            "quedaron sin link. Podés cargarlo desde la edición de cada "
            "asignación.",
            "warning",
        )
    if advertencias["link_invalido"]:
        flash(
            f"{advertencias['link_invalido']} link(s) "
            "virtual(es) no tenían formato http(s) y se omitieron.",
            "warning",
        )
    if advertencias["sin_locacion"]:
        flash(
            f"{advertencias['sin_locacion']} clase(s) quedaron "
            "sin locación. Podés completarlas desde la edición de cada "
            "asignación.",
            "warning",
        )
