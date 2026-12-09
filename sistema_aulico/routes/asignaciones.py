"""Rutas de asignaciones, sesiones multiples y exportacion CSV."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta
from typing import Any

from flask import (
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.typing import ResponseReturnValue
from sqlalchemy.orm import selectinload

from models.database import (
    DIAS_SEMANA,
    Asignacion,
    AsignacionEquipamientoRequerido,
    Aula,
    Docente,
    Equipamiento,
    Locacion,
    Materia,
    Periodo,
    db,
)
from routes.academia import _fechas_periodo, _materia_por_siu, _materias_por_ids
from routes.comun import (
    CUPO_MAXIMO,
    DIAS_POR_SEMANA,
    FRECUENCIAS_VALIDAS,
    MAX_EQUIPAMIENTO_ITEM,
    MAXIMO_SESIONES,
    MODALIDADES_VALIDAS,
    PAGINACION_MAXIMA,
    PAGINACION_POR_DEFECTO,
    TIPOS_USO_VALIDOS,
    _entero_formulario,
    _entero_opcional,
    _fecha_formulario,
    _fecha_opcional,
    _link_virtual_valido,
    _texto_opcional,
    bp,
)
from services.logica import (
    deshacer_virtualizacion,
    horarios_se_superponen,
    ocupa_aula,
    sugerir_aulas,
    validar_asignacion,
    virtualizar_asignacion,
)


def _errores_datos_asignacion(
    dia_semana: int,
    hora_inicio: str,
    hora_fin: str,
    fecha_inicio: date,
    fecha_fin: date,
    cantidad: int,
) -> list[str]:
    """Valida en servidor los datos basicos del formulario de asignacion.

    Args:
        dia_semana: Dia de la semana como entero (1 a 7).
        hora_inicio: Hora de inicio en formato "HH:MM".
        hora_fin: Hora de fin en formato "HH:MM".
        fecha_inicio: Fecha de inicio de la asignacion.
        fecha_fin: Fecha de fin de la asignacion.
        cantidad: Cantidad de asistentes estimada.

    Returns:
        list: Mensajes de error encontrados, vacia si los datos son validos.
    """
    errores = []
    if dia_semana < 1 or dia_semana > DIAS_POR_SEMANA:
        errores.append("El día de la semana debe estar entre 1 y 7.")
    if hora_fin <= hora_inicio:
        errores.append("La hora de fin debe ser posterior a la hora de inicio.")
    if fecha_fin < fecha_inicio:
        errores.append(
            "La fecha de fin no puede ser anterior a la fecha de inicio."
        )
    if cantidad <= 0:
        errores.append("La cantidad de asistentes debe ser mayor que cero.")
    if cantidad > CUPO_MAXIMO:
        errores.append(
            f"La cantidad de asistentes no puede superar {CUPO_MAXIMO}."
        )
    return errores


def _leer_equipamientos_requeridos() -> (
    tuple[list[dict[str, int]] | None, str | None]
):
    """Lee y valida los equipamientos requeridos del formulario.

    Returns:
        tuple: (lista de requerimientos, mensaje de error o None).
    """
    ids = request.form.getlist("equip_req_id[]")
    cantidades = request.form.getlist("equip_req_cantidad[]")
    requerimientos = []
    vistos = set()
    for idEquipamiento, cantidad in zip(ids, cantidades, strict=False):
        if not idEquipamiento:
            continue
        if not cantidad:
            return (
                None,
                "Cada equipamiento requerido debe tener una cantidad.",
            )
        try:
            cantidad = int(cantidad)
        except ValueError:
            return (
                None,
                "La cantidad de equipamiento debe ser un número entero.",
            )
        if cantidad < 1 or cantidad > MAX_EQUIPAMIENTO_ITEM:
            return (
                None,
                "La cantidad de equipamiento debe estar entre 1 y 20.",
            )
        if idEquipamiento in vistos:
            return (
                None,
                "No se puede repetir el mismo equipamiento requerido.",
            )
        vistos.add(idEquipamiento)
        requerimientos.append(
            {"id_equipamiento": int(idEquipamiento), "cantidad": cantidad}
        )
    return (requerimientos, None)


def _guardar_equipamientos_requeridos(
    id_asignacion: int, requerimientos: list[dict[str, int]]
) -> None:
    """Reemplaza los equipamientos requeridos de una asignacion.

    Args:
        id_asignacion: ID de la asignacion.
        requerimientos: Lista de requerimientos a guardar.
    """
    AsignacionEquipamientoRequerido.query.filter_by(
        id_asignacion=id_asignacion
    ).delete()
    for requerimiento in requerimientos:
        db.session.add(
            AsignacionEquipamientoRequerido(
                id_asignacion=id_asignacion,
                id_equipamiento=requerimiento["id_equipamiento"],
                cantidad_requerida=requerimiento["cantidad"],
            )
        )


def _modalidad_formulario(id_aula_raw: str | None) -> str:
    """Lee la modalidad del formulario y la valida.

    Si el campo no existe o es invalido, usa virtual cuando no hay aula y
    presencial en caso contrario.

    Args:
        id_aula_raw: Valor crudo del select de aula.

    Returns:
        str: Modalidad valida.
    """
    modalidad = request.form.get("modalidad", "").strip()
    if modalidad in MODALIDADES_VALIDAS:
        return modalidad
    return "virtual" if id_aula_raw is None else "presencial"


def _datos_formulario_asignacion() -> dict[str, Any]:
    """Lee y normaliza los campos del formulario de asignacion.

    Returns:
        dict: Datos listos para crear o actualizar una instancia de Asignacion.
    """
    idAulaRaw = request.form.get("id_aula")
    tipoUso = request.form.get("tipo_uso", "")
    esEventoUnico = (
        tipoUso == "evento"
        and request.form.get("evento_dia_especifico") == "on"
    )
    fechaEvento = _fecha_opcional("fecha_evento") if esEventoUnico else None
    if fechaEvento:
        fechaInicio = fechaEvento
        fechaFin = fechaEvento
        diaSemana = fechaEvento.isoweekday()
        frecuenciaSemanas = 1
    else:
        fechaInicio = _fecha_formulario("fecha_inicio")
        fechaFin = _fecha_formulario("fecha_fin")
        diaSemana = int(request.form["dia_semana"])
        frecuenciaSemanas = _entero_formulario("frecuencia_semanas") or 1
    return {
        "id_aula": _entero_formulario("id_aula"),
        "id_docente": _entero_formulario("id_docente"),
        "tipo_uso": tipoUso,
        "materia_codigo": _texto_opcional("materia_codigo"),
        "evento_codigo": _texto_opcional("evento_codigo"),
        "docente_responsable": _texto_opcional("docente_responsable"),
        "dia_semana": diaSemana,
        "hora_inicio": request.form["hora_inicio"],
        "hora_fin": request.form["hora_fin"],
        "fecha_inicio": fechaInicio,
        "fecha_fin": fechaFin,
        "idPeriodo": _entero_formulario("idPeriodo"),
        "cantidad_asistentes": int(request.form["cantidad_asistentes"]),
        "prioridad_secretaria": "prioridad_secretaria" in request.form,
        "linkVirtual": _texto_opcional("linkVirtual"),
        "cupo": _entero_opcional(request.form.get("cupo")),
        "auxiliar": _texto_opcional("auxiliar"),
        "promociona": _texto_opcional("promociona"),
        "nota": _texto_opcional("nota"),
        "modalidad": _modalidad_formulario(idAulaRaw),
        "frecuencia_semanas": frecuenciaSemanas,
        "tipoComision": _texto_opcional("tipoComision"),
    }


def _datos_comunes_sesiones() -> dict[str, Any]:
    """Lee los datos compartidos por todas las sesiones.

    Returns:
        dict: Datos comunes para crear varias asignaciones.
    """
    asistentes = request.form.get("cantidad_asistentes", "").strip()
    return {
        "tipo_uso": request.form.get("tipo_uso", ""),
        "materia_codigo": _texto_opcional("materia_codigo"),
        "evento_codigo": _texto_opcional("evento_codigo"),
        "docente_responsable": _texto_opcional("docente_responsable"),
        "id_docente": _entero_formulario("id_docente"),
        "idPeriodo": _entero_formulario("idPeriodo"),
        "cantidad_asistentes": int(asistentes) if asistentes.isdigit() else 0,
        "prioridad_secretaria": "prioridad_secretaria" in request.form,
        "cupo": _entero_opcional(request.form.get("cupo")),
        "auxiliar": _texto_opcional("auxiliar"),
        "promociona": _texto_opcional("promociona"),
        "nota": _texto_opcional("nota"),
        "tipoComision": _texto_opcional("tipoComision"),
    }


def _entero_lista(valores: list[str], indice: int) -> int | None:
    """Convierte un valor de una lista del formulario a entero.

    Args:
        valores: Valores del campo.
        indice: Posicion de la sesion.

    Returns:
        int | None: Valor convertido o None.
    """
    if indice >= len(valores) or not valores[indice]:
        return None
    return int(valores[indice])


def _valor_lista(
    listas: dict[str, list[str]],
    campo: str,
    indice: int,
) -> str:
    """Obtiene un valor de una lista del formulario sin salir de rango.

    Args:
        listas: Campos del formulario.
        campo: Nombre del campo.
        indice: Posicion de la sesion.

    Returns:
        str: Valor encontrado o cadena vacia.
    """
    valores = listas.get(campo, [])
    return valores[indice] if indice < len(valores) else ""


def _sesion_desde_listas(
    listas: dict[str, list[str]],
    indice: int,
) -> dict[str, Any] | None:
    """Convierte una fila del formulario multiple en una sesion.

    Args:
        listas: Campos del formulario.
        indice: Posicion de la sesion.

    Returns:
        dict | None: Sesion normalizada o None si la fila esta vacia.
    """
    dia = _valor_lista(listas, "dia_semana", indice)
    inicio = _valor_lista(listas, "hora_inicio", indice)
    fin = _valor_lista(listas, "hora_fin", indice)
    if not any((dia, inicio, fin)):
        return None
    fechaInicio = datetime.strptime(
        _valor_lista(listas, "fecha_inicio", indice), "%Y-%m-%d"
    ).date()
    fechaFin = datetime.strptime(
        _valor_lista(listas, "fecha_fin", indice), "%Y-%m-%d"
    ).date()
    return {
        "dia_semana": int(dia),
        "hora_inicio": inicio,
        "hora_fin": fin,
        "modalidad": _valor_lista(listas, "modalidad", indice),
        "id_aula": _entero_lista(listas.get("id_aula", []), indice),
        "frecuencia_semanas": _entero_lista(
            listas.get("frecuencia_semanas", []), indice
        )
        or 1,
        "fecha_inicio": fechaInicio,
        "fecha_fin": fechaFin,
        "linkVirtual": _valor_lista(listas, "linkVirtual", indice).strip()
        or None,
    }


def _sesiones_formulario_multiple() -> tuple[list[dict[str, Any]], list[str]]:
    """Lee las sesiones del formulario multiple.

    Returns:
        tuple: Sesiones normalizadas y errores de formato.
    """
    campos = (
        "dia_semana",
        "hora_inicio",
        "hora_fin",
        "modalidad",
        "id_aula",
        "frecuencia_semanas",
        "fecha_inicio",
        "fecha_fin",
        "linkVirtual",
    )
    listas = {campo: request.form.getlist(f"{campo}[]") for campo in campos}
    cantidad = max((len(valores) for valores in listas.values()), default=0)
    sesiones = []
    errores = []
    for indice in range(min(cantidad, MAXIMO_SESIONES)):
        try:
            sesion = _sesion_desde_listas(listas, indice)
        except (ValueError, IndexError):
            errores.append(
                f"Sesión {indice + 1}: revisá el día, las horas y las fechas."
            )
            continue
        if sesion:
            sesiones.append(sesion)
    if cantidad > MAXIMO_SESIONES:
        errores.append(f"Se permiten hasta {MAXIMO_SESIONES} sesiones por vez.")
    if not sesiones and not errores:
        errores.append("Agregá al menos una sesión.")
    return sesiones, errores


def _ocurrencias_sesion(datos: dict[str, Any]) -> set[date]:
    """Calcula las fechas de una sesión según su frecuencia.

    Args:
        datos: Datos normalizados de la sesión.

    Returns:
        set: Fechas en las que se dicta la clase.
    """
    fecha = datos["fecha_inicio"] + timedelta(
        days=(datos["dia_semana"] - datos["fecha_inicio"].weekday() - 1) % 7
    )
    frecuencia = max(datos.get("frecuencia_semanas") or 1, 1)
    fechas = set()
    while fecha <= datos["fecha_fin"]:
        fechas.add(fecha)
        fecha += timedelta(days=7 * frecuencia)
    return fechas


def _sesiones_se_pisan(
    sesion_a: dict[str, Any],
    sesion_b: dict[str, Any],
) -> bool:
    """Indica si dos sesiones presenciales comparten aula y fecha.

    Args:
        sesion_a: Primera sesión.
        sesion_b: Segunda sesión.

    Returns:
        bool: True si se superponen en espacio, día y fecha.
    """
    if not (
        ocupa_aula(sesion_a["modalidad"]) and ocupa_aula(sesion_b["modalidad"])
    ):
        return False
    if sesion_a["id_aula"] != sesion_b["id_aula"]:
        return False
    if sesion_a["dia_semana"] != sesion_b["dia_semana"]:
        return False
    if not horarios_se_superponen(
        sesion_a["hora_inicio"],
        sesion_a["hora_fin"],
        sesion_b["hora_inicio"],
        sesion_b["hora_fin"],
    ):
        return False
    return bool(_ocurrencias_sesion(sesion_a) & _ocurrencias_sesion(sesion_b))


def _clave_sesion(datos: dict[str, Any]) -> tuple[Any, ...]:
    """Arma una clave para detectar sesiones duplicadas.

    Args:
        datos: Datos normalizados de la sesión.

    Returns:
        tuple: Clave comparable.
    """
    return (
        datos["dia_semana"],
        datos["hora_inicio"],
        datos["hora_fin"],
        datos["modalidad"],
        datos["id_aula"],
        datos["frecuencia_semanas"],
        datos["fecha_inicio"],
        datos["fecha_fin"],
    )


@bp.route("/asignaciones")
def asignaciones() -> ResponseReturnValue:
    """Lista las asignaciones con filtros y paginacion.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    idLoc = request.args.get("locacion", type=int)
    tipo = request.args.get("tipo")
    dia = request.args.get("dia", type=int)
    filtroQ = request.args.get("q", "").strip()
    sinAula = request.args.get("sin_aula") == "1"
    query = Asignacion.query.options(
        selectinload(Asignacion.aula).selectinload(Aula.locacion),
        selectinload(Asignacion.docente),
    )
    if sinAula:
        query = query.filter(Asignacion.id_aula.is_(None))
    elif idLoc:
        query = query.join(Aula).filter(Aula.id_locacion == idLoc)
    if tipo:
        query = query.filter(Asignacion.tipo_uso == tipo)
    if dia:
        query = query.filter(Asignacion.dia_semana == dia)
    if filtroQ:
        patron = f"%{filtroQ}%"
        query = query.filter(
            db.or_(
                Asignacion.materia_codigo.ilike(patron),
                Asignacion.evento_codigo.ilike(patron),
                Asignacion.docente_responsable.ilike(patron),
            )
        )
    perPage = min(
        max(
            request.args.get("per_page", PAGINACION_POR_DEFECTO, type=int),
            1,
        ),
        PAGINACION_MAXIMA,
    )
    pagina = query.order_by(
        Asignacion.dia_semana, Asignacion.hora_inicio
    ).paginate(
        page=request.args.get("page", 1, type=int),
        per_page=perPage,
        error_out=False,
    )
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    return render_template(
        "asignaciones.html",
        asignaciones=pagina.items,
        locaciones=locaciones,
        filtro_locacion=idLoc,
        filtro_tipo=tipo,
        filtro_dia=dia,
        filtro_q=filtroQ,
        filtro_sin_aula=sinAula,
        paginacion=pagina,
        filtros={
            "locacion": idLoc or "",
            "tipo": tipo or "",
            "dia": dia or "",
            "q": filtroQ,
            "sin_aula": sinAula,
        },
    )


def _error_evento_unico(datos: dict[str, Any]) -> str | None:
    """Valida que un evento de un solo dia tenga su fecha.

    Args:
        datos: Datos normalizados del formulario.

    Returns:
        str | None: Error, o None si es valido.
    """
    esEventoUnico = (
        datos.get("tipo_uso") == "evento"
        and request.form.get("evento_dia_especifico") == "on"
    )
    if esEventoUnico and not _fecha_opcional("fecha_evento"):
        return "Elegí la fecha del evento."
    return None


def _errores_campos_asignacion(datos: dict[str, Any]) -> list[str]:
    """Valida link, tipo, modalidad, frecuencia, periodo y cupo.

    Args:
        datos: Datos normalizados del formulario.

    Returns:
        list: Mensajes de error bloqueantes.
    """
    errores = []
    if not _link_virtual_valido(datos["linkVirtual"]):
        errores.append("El link virtual debe comenzar con http:// o https://.")
    if datos["tipo_uso"] not in TIPOS_USO_VALIDOS:
        errores.append("El tipo de uso no es válido.")
    if datos["modalidad"] not in MODALIDADES_VALIDAS:
        errores.append("La modalidad no es válida.")
    if datos.get("frecuencia_semanas") not in FRECUENCIAS_VALIDAS:
        errores.append(
            "La frecuencia debe ser semanal, bisemanal, trisemanal "
            "o cada cuatro semanas."
        )
    if not datos.get("idPeriodo"):
        errores.append("Debés seleccionar un período.")
    elif not db.session.get(Periodo, datos["idPeriodo"]):
        errores.append("El período seleccionado no existe.")
    if datos["cupo"] is not None and (not 1 <= datos["cupo"] <= CUPO_MAXIMO):
        errores.append(f"El cupo debe ser un número entre 1 y {CUPO_MAXIMO}.")
    return errores


def _errores_formulario_asignacion(
    datos: dict[str, Any],
    error_equipamiento: str | None,
) -> list[str]:
    """Valida los datos del formulario de asignacion.

    Args:
        datos: Datos normalizados del formulario.
        error_equipamiento: Error de lectura de equipamientos, si hay.

    Returns:
        list: Mensajes de error bloqueantes.
    """
    errorEvento = _error_evento_unico(datos)
    if errorEvento:
        return [errorEvento]
    errores = _errores_datos_asignacion(
        datos["dia_semana"],
        datos["hora_inicio"],
        datos["hora_fin"],
        datos["fecha_inicio"],
        datos["fecha_fin"],
        datos["cantidad_asistentes"],
    )
    if error_equipamiento:
        errores.append(error_equipamiento)
    errores.extend(_errores_campos_asignacion(datos))
    return errores


def _contexto_asignacion(
    aulas: list[Aula],
    equipamientos: list[Equipamiento],
    docentes: list[Docente],
    asignacion: Asignacion | None,
    requerimientos: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Arma el contexto de la plantilla de asignaciones.

    Args:
        aulas: Aulas disponibles.
        equipamientos: Equipamientos disponibles.
        docentes: Docentes disponibles.
        asignacion: Asignacion en edicion, o ``None`` para alta.
        requerimientos: Equipamientos requeridos.

    Returns:
        dict: Contexto para ``asignacion_form.html``.
    """
    periodos = [
        {
            "idPeriodo": periodo.idPeriodo,
            "nombre": periodo.nombre,
            "inicio": _fechas_periodo(periodo)[0].isoformat(),
            "fin": _fechas_periodo(periodo)[1].isoformat(),
        }
        for periodo in Periodo.query.order_by(
            Periodo.anio.desc(), Periodo.cuatrimestre.desc()
        ).all()
    ]
    return {
        "asignacion": asignacion,
        "aulas": aulas,
        "equipamientos": equipamientos,
        "docentes": docentes,
        "materias": Materia.query.order_by(Materia.nombre).all(),
        "periodos": periodos,
        "requerimientos": requerimientos or [],
    }


def _ejecutar_validacion(
    datos: dict[str, Any],
    requerimientos: list[dict[str, Any]] | None,
    excluir_id: int | None = None,
) -> dict[str, Any]:
    """Ejecuta las reglas de negocio sobre los datos del formulario.

    Args:
        datos: Datos normalizados del formulario.
        requerimientos: Equipamientos requeridos.
        excluir_id: ID de asignacion a excluir (para edicion).

    Returns:
        dict: Resultado con ``"valido"``, ``"errores"`` y
            ``"advertencias"``.
    """
    return validar_asignacion(
        datos["id_aula"],
        datos["dia_semana"],
        datos["hora_inicio"],
        datos["hora_fin"],
        datos["cantidad_asistentes"],
        equipamientos_requeridos=requerimientos,
        excluir_id=excluir_id,
        tipo_uso=datos["tipo_uso"],
        fecha_inicio=datos["fecha_inicio"],
        fecha_fin=datos["fecha_fin"],
        id_docente=datos["id_docente"],
        omitir_aula=not ocupa_aula(datos["modalidad"]),
        frecuencia_semanas=datos.get("frecuencia_semanas", 1),
    )


def _flashes_error(errores: list[str]) -> None:
    """Muestra los errores como mensajes flash.

    Args:
        errores: Mensajes de error.
    """
    for error in errores:
        flash(error, "error")


def _flashes_modalidad(datos: dict[str, Any]) -> None:
    """Advierte por clases virtuales o hibridas incompletas.

    Args:
        datos: Datos normalizados del formulario.
    """
    if datos["modalidad"] == "virtual" and (not datos["linkVirtual"]):
        flash(
            "La clase virtual quedó sin link. Cargalo cuando lo tengas.",
            "warning",
        )
    if datos["modalidad"] == "hibrida" and (not datos["id_aula"]):
        flash(
            "La clase híbrida quedó sin aula de referencia. "
            "Podés completarla cuando la tengas.",
            "warning",
        )


def _modalidad_actual(asig: Asignacion) -> str:
    """Obtiene la modalidad guardada de una asignacion.

    Args:
        asig: Asignacion en edicion.

    Returns:
        str: Modalidad virtual, la guardada o presencial por defecto.
    """
    if asig.virtualizada:
        return "virtual"
    return asig.modalidad or "presencial"


def _actualizar_virtualizacion(
    asig: Asignacion,
    datos: dict[str, Any],
) -> None:
    """Actualiza el estado de virtualizacion de una asignacion.

    Args:
        asig: Asignacion en edicion.
        datos: Datos normalizados del formulario.
    """
    if ocupa_aula(datos["modalidad"]):
        asig.virtualizada = False
        asig.fecha_virtualizacion = None
        return
    asig.virtualizada = True
    if not asig.fecha_virtualizacion:
        asig.fecha_virtualizacion = date.today()


def _actualizar_materia(asig: Asignacion, codigo: str | None) -> None:
    """Vincula la asignacion con la materia de su codigo SIU.

    Args:
        asig: Asignacion en edicion.
        codigo: Codigo SIU de la materia, si corresponde.
    """
    if not codigo:
        asig.idMateria = None
        return
    materia = _materia_por_siu(codigo, asig.idCarrera)
    asig.idMateria = materia.idMateria if materia else None


def _requerimientos_actuales(asig: Asignacion) -> list[dict[str, Any]]:
    """Obtiene los equipamientos requeridos de una asignacion.

    Args:
        asig: Asignacion consultada.

    Returns:
        list: Equipamientos con su cantidad requerida.
    """
    return [
        {
            "id_equipamiento": requerimiento.id_equipamiento,
            "cantidad": requerimiento.cantidad_requerida,
        }
        for requerimiento in asig.equipamientos_requeridos
    ]


def _contexto_sesiones() -> dict[str, Any]:
    """Arma el contexto del formulario de varias sesiones.

    Returns:
        dict: Contexto para la plantilla de sesiones multiples.
    """
    return _contexto_asignacion(
        Aula.query.order_by(Aula.nombre).all(),
        [],
        Docente.query.order_by(Docente.nombre).all(),
        None,
        [],
    )


def _errores_comunes_sesiones(comunes: dict[str, Any]) -> list[str]:
    """Valida los datos compartidos por las sesiones.

    Args:
        comunes: Datos comunes del formulario.

    Returns:
        list: Errores bloqueantes.
    """
    errores = []
    if comunes["tipo_uso"] not in TIPOS_USO_VALIDOS:
        errores.append("El tipo de uso no es válido.")
    if not comunes["idPeriodo"]:
        errores.append("Debés seleccionar un período.")
    elif not db.session.get(Periodo, comunes["idPeriodo"]):
        errores.append("El período seleccionado no existe.")
    if not 1 <= comunes["cantidad_asistentes"] <= CUPO_MAXIMO:
        errores.append(
            f"La cantidad de asistentes debe estar entre 1 y {CUPO_MAXIMO}."
        )
    return errores


def _errores_sesion(
    datos: dict[str, Any],
    indice: int,
) -> list[str]:
    """Valida una sesion y devuelve sus errores con el numero de fila.

    Args:
        datos: Datos completos de la sesión.
        indice: Número de sesión.

    Returns:
        list: Errores bloqueantes.
    """
    errores = _errores_formulario_asignacion(datos, None)
    if not errores:
        resultado = _ejecutar_validacion(datos, None)
        if not resultado["valido"]:
            errores = resultado["errores"]
    return [f"Sesión {indice}: {error}" for error in errores]


def _errores_duplicados_sesiones(
    datos_sesiones: list[dict[str, Any]],
) -> list[str]:
    """Detecta sesiones idénticas dentro del lote y contra la base.

    Args:
        datos_sesiones: Sesiones validadas.

    Returns:
        list: Errores de duplicados.
    """
    errores = []
    claves: dict[tuple[Any, ...], int] = {}
    for indice, datos in enumerate(datos_sesiones, 1):
        clave = _clave_sesion(datos)
        if clave in claves:
            errores.append(
                f"Las sesiones {claves[clave]} y {indice} son idénticas."
            )
        claves[clave] = indice
        existente = Asignacion.query.filter_by(
            idPeriodo=datos["idPeriodo"],
            materia_codigo=datos["materia_codigo"],
            dia_semana=datos["dia_semana"],
            hora_inicio=datos["hora_inicio"],
            hora_fin=datos["hora_fin"],
            modalidad=datos["modalidad"],
            frecuencia_semanas=datos["frecuencia_semanas"],
            fecha_inicio=datos["fecha_inicio"],
            fecha_fin=datos["fecha_fin"],
            id_aula=datos["id_aula"],
        ).first()
        if existente:
            errores.append(
                f"Sesión {indice}: ya existe una asignación idéntica."
            )
    return errores


def _errores_pisados_sesiones(
    datos_sesiones: list[dict[str, Any]],
) -> list[str]:
    """Detecta sesiones del lote que comparten aula y fecha.

    Args:
        datos_sesiones: Sesiones validadas.

    Returns:
        list: Errores de superposición.
    """
    errores = []
    for indice in range(len(datos_sesiones)):
        for otro in range(indice + 1, len(datos_sesiones)):
            if _sesiones_se_pisan(datos_sesiones[indice], datos_sesiones[otro]):
                errores.append(
                    f"Las sesiones {indice + 1} y {otro + 1} se pisan "
                    "en el aula."
                )
    return errores


def _crear_asignaciones_sesiones(
    datos_sesiones: list[dict[str, Any]],
) -> None:
    """Crea y guarda las asignaciones de un lote de sesiones.

    Args:
        datos_sesiones: Sesiones validadas.
    """
    for datos in datos_sesiones:
        esVirtual = not ocupa_aula(datos["modalidad"])
        asignacion = Asignacion(
            **datos,
            virtualizada=esVirtual,
            fecha_virtualizacion=date.today() if esVirtual else None,
        )
        _actualizar_materia(asignacion, datos["materia_codigo"])
        db.session.add(asignacion)
    db.session.commit()


@bp.route("/asignaciones/nueva-multiple", methods=["GET", "POST"])
def nueva_asignacion_multiple() -> ResponseReturnValue:
    """Crea varias sesiones de una misma materia en una sola operación.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    contexto = _contexto_sesiones()
    if request.method != "POST":
        return render_template(
            "asignaciones_multiple.html", sesiones=[], **contexto
        )
    comunes = _datos_comunes_sesiones()
    sesiones, errores = _sesiones_formulario_multiple()
    errores.extend(_errores_comunes_sesiones(comunes))
    if comunes["materia_codigo"]:
        materia = _materia_por_siu(comunes["materia_codigo"])
        if materia:
            comunes["idCarrera"] = materia.idCarrera
    datosSesiones = []
    for indice, sesion in enumerate(sesiones, 1):
        datos = {**comunes, **sesion}
        erroresSesion = _errores_sesion(datos, indice)
        if erroresSesion:
            errores.extend(erroresSesion)
            continue
        datosSesiones.append(datos)
    errores.extend(_errores_duplicados_sesiones(datosSesiones))
    errores.extend(_errores_pisados_sesiones(datosSesiones))
    if errores:
        for error in errores:
            flash(error, "error")
        return render_template(
            "asignaciones_multiple.html", sesiones=sesiones, **contexto
        )
    _crear_asignaciones_sesiones(datosSesiones)
    flash(
        f"{len(datosSesiones)} sesiones creadas correctamente.",
        "success",
    )
    return redirect(url_for("main.asignaciones"))


@bp.route("/asignaciones/nueva", methods=["GET", "POST"])
def nueva_asignacion() -> ResponseReturnValue:
    """Crea una asignacion validando las reglas de negocio.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    aulas = Aula.query.order_by(Aula.nombre).all()
    equipamientos = Equipamiento.query.order_by(Equipamiento.nombre).all()
    docentes = Docente.query.order_by(Docente.nombre).all()
    if request.method != "POST":
        contexto = _contexto_asignacion(
            aulas, equipamientos, docentes, None, []
        )
        return render_template("asignacion_form.html", **contexto)
    datos = _datos_formulario_asignacion()
    requerimientos, errorEquipamiento = _leer_equipamientos_requeridos()
    errores = _errores_formulario_asignacion(datos, errorEquipamiento)
    if errores:
        _flashes_error(errores)
        contexto = _contexto_asignacion(
            aulas, equipamientos, docentes, None, requerimientos
        )
        return render_template("asignacion_form.html", **contexto)
    resultado = _ejecutar_validacion(datos, requerimientos)
    if not resultado["valido"]:
        _flashes_error(resultado["errores"])
        contexto = _contexto_asignacion(
            aulas, equipamientos, docentes, None, requerimientos
        )
        return render_template("asignacion_form.html", **contexto)
    esVirtual = not ocupa_aula(datos["modalidad"])
    asig = Asignacion(
        **datos,
        virtualizada=esVirtual,
        fecha_virtualizacion=date.today() if esVirtual else None,
    )
    db.session.add(asig)
    db.session.flush()
    _guardar_equipamientos_requeridos(asig.id_asignacion, requerimientos)
    db.session.commit()
    for advertencia in resultado["advertencias"]:
        flash(advertencia, "warning")
    flash("Asignación creada correctamente.", "success")
    _flashes_modalidad(datos)
    return redirect(url_for("main.asignaciones"))


@bp.route("/asignaciones/<int:id>/editar", methods=["GET", "POST"])
def editar_asignacion(id: int) -> ResponseReturnValue:
    """Edita una asignacion validando las reglas de negocio.

    Args:
        id: ID de la asignacion a editar.

    Returns:
        ResponseReturnValue: Formulario o redireccion al listado.
    """
    asig = db.get_or_404(Asignacion, id)
    aulas = Aula.query.order_by(Aula.nombre).all()
    equipamientos = Equipamiento.query.order_by(Equipamiento.nombre).all()
    docentes = Docente.query.order_by(Docente.nombre).all()
    if request.method != "POST":
        contexto = _contexto_asignacion(
            aulas,
            equipamientos,
            docentes,
            asig,
            _requerimientos_actuales(asig),
        )
        return render_template("asignacion_form.html", **contexto)
    datos = _datos_formulario_asignacion()
    if "modalidad" not in request.form:
        datos["modalidad"] = _modalidad_actual(asig)
    requerimientos, errorEquipamiento = _leer_equipamientos_requeridos()
    errores = _errores_formulario_asignacion(datos, errorEquipamiento)
    if errores:
        _flashes_error(errores)
        contexto = _contexto_asignacion(
            aulas, equipamientos, docentes, asig, requerimientos
        )
        return render_template("asignacion_form.html", **contexto)
    resultado = _ejecutar_validacion(datos, requerimientos, excluir_id=id)
    if not resultado["valido"]:
        _flashes_error(resultado["errores"])
        contexto = _contexto_asignacion(
            aulas, equipamientos, docentes, asig, requerimientos
        )
        return render_template("asignacion_form.html", **contexto)
    for campo, valor in datos.items():
        setattr(asig, campo, valor)
    _actualizar_virtualizacion(asig, datos)
    _actualizar_materia(asig, datos["materia_codigo"])
    _guardar_equipamientos_requeridos(id, requerimientos)
    db.session.commit()
    for advertencia in resultado["advertencias"]:
        flash(advertencia, "warning")
    flash("Asignación actualizada.", "success")
    _flashes_modalidad(datos)
    return redirect(url_for("main.asignaciones"))


@bp.route("/asignaciones/<int:id>/eliminar", methods=["POST"])
def eliminar_asignacion(id: int) -> ResponseReturnValue:
    """Elimina una asignacion.

    Args:
        id: ID de la asignacion a eliminar.

    Returns:
        ResponseReturnValue: Redireccion al listado.
    """
    asig = db.get_or_404(Asignacion, id)
    db.session.delete(asig)
    db.session.commit()
    flash("Asignación eliminada.", "success")
    return redirect(url_for("main.asignaciones"))


@bp.route("/asignaciones/<int:id>/virtualizar", methods=["POST"])
def virtualizar(id: int) -> ResponseReturnValue:
    """Marca una asignacion como virtual.

    Args:
        id: ID de la asignacion a virtualizar.

    Returns:
        ResponseReturnValue: Redireccion al listado.
    """
    resultado = virtualizar_asignacion(id)
    flash(resultado["mensaje"], "success" if resultado["ok"] else "error")
    return redirect(url_for("main.asignaciones"))


@bp.route("/asignaciones/<int:id>/deshacer_virtualizacion", methods=["POST"])
def deshacer_virt(id: int) -> ResponseReturnValue:
    """Revierte la virtualizacion de una asignacion.

    Args:
        id: ID de la asignacion a desvirtualizar.

    Returns:
        ResponseReturnValue: Redireccion al listado.
    """
    resultado = deshacer_virtualizacion(id)
    flash(resultado["mensaje"], "success" if resultado["ok"] else "error")
    return redirect(url_for("main.asignaciones"))


def _texto_materia_csv(
    asignacion: Asignacion,
    materias: dict[int, Materia],
) -> str:
    """Compone el texto de materia o evento de una fila CSV.

    Args:
        asignacion: Asignacion exportada.
        materias: Materias indexadas por ID.

    Returns:
        str: Texto de materia o evento.
    """
    materia = (
        materias.get(asignacion.idMateria) if asignacion.idMateria else None
    )
    if materia:
        return f"{asignacion.materia_codigo} - {materia.nombre}"
    return asignacion.materia_codigo or asignacion.evento_codigo or ""


def _aula_csv(asignacion: Asignacion) -> str:
    """Obtiene el nombre del aula para el CSV.

    Args:
        asignacion: Asignacion exportada.

    Returns:
        str: Nombre del aula o cadena vacia.
    """
    return asignacion.aula.nombre if asignacion.aula else ""


def _locacion_csv(asignacion: Asignacion) -> str:
    """Obtiene el nombre de la locacion para el CSV.

    Args:
        asignacion: Asignacion exportada.

    Returns:
        str: Nombre de la locacion o cadena vacia.
    """
    if asignacion.aula and asignacion.aula.locacion:
        return asignacion.aula.locacion.nombre
    return ""


def _fila_csv(
    asignacion: Asignacion,
    materias: dict[int, Materia],
) -> list[Any]:
    """Arma una fila del CSV de asignaciones.

    Args:
        asignacion: Asignacion exportada.
        materias: Materias indexadas por ID.

    Returns:
        list: Valores de la fila.
    """
    return [
        asignacion.id_asignacion,
        _aula_csv(asignacion),
        _locacion_csv(asignacion),
        asignacion.tipo_uso,
        _texto_materia_csv(asignacion, materias),
        asignacion.docente_responsable or "",
        DIAS_SEMANA.get(asignacion.dia_semana, ""),
        asignacion.hora_inicio,
        asignacion.hora_fin,
        asignacion.fecha_inicio,
        asignacion.fecha_fin,
        asignacion.cantidad_asistentes,
        "Sí" if asignacion.prioridad_secretaria else "No",
        "Sí" if asignacion.virtualizada else "No",
    ]


@bp.route("/exportar/csv")
def exportar_csv() -> ResponseReturnValue:
    """Exporta todas las asignaciones en formato CSV.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    asignaciones = Asignacion.query.options(
        selectinload(Asignacion.aula).selectinload(Aula.locacion)
    ).all()
    idsMaterias = {a.idMateria for a in asignaciones if a.idMateria}
    materias = _materias_por_ids(idsMaterias)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "ID",
            "Aula",
            "Locacion",
            "Tipo",
            "Materia/Evento",
            "Docente",
            "Dia",
            "Hora Inicio",
            "Hora Fin",
            "Fecha Inicio",
            "Fecha Fin",
            "Asistentes",
            "Prioridad Secretaria",
            "Virtualizada",
        ]
    )
    for asignacion in asignaciones:
        writer.writerow(_fila_csv(asignacion, materias))
    return Response(
        output.getvalue().encode("utf-8-sig"),
        mimetype="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=asignaciones.csv"
        },
    )


@bp.route("/api/sugerir_aulas")
def api_sugerir_aulas() -> ResponseReturnValue:
    """Sugiere aulas disponibles para un dia y horario.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    dia = request.args.get("dia", type=int)
    horaInicio = request.args.get("hora_inicio")
    horaFin = request.args.get("hora_fin")
    cantidad = request.args.get("cantidad", type=int, default=1)
    if not (dia and horaInicio and horaFin):
        return jsonify([])
    sugeridas = sugerir_aulas(dia, horaInicio, horaFin, cantidad)
    return jsonify(sugeridas)
