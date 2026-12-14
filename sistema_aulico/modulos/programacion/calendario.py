"""Rutas del calendario y su API JSON."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Any

from flask import Response, jsonify, render_template, request, url_for
from flask.typing import ResponseReturnValue
from sqlalchemy.orm import selectinload

from core.blueprint import bp
from core.colores import color_para_codigo as _color_para_codigo
from core.colores import color_texto_contraste, es_color_valido
from core.constantes import DIAS_POR_SEMANA, MODALIDADES_VALIDAS
from data.modelos import (
    Asignacion,
    Aula,
    Carrera,
    Docente,
    ExcepcionAsignacion,
    Locacion,
    Materia,
    Periodo,
    db,
)
from modulos.academico.academia import _materias_por_ids
from modulos.programacion.utilidades import _hora_desde_iso

LARGO_LINEA_ICS = 75


@bp.route("/calendario")
def calendario() -> ResponseReturnValue:
    """Muestra el calendario mensual interactivo de asignaciones.

    Utiliza FullCalendar.js para visualizar todas las asignaciones en vista
    mensual o semanal. Permite filtrar por locacion, periodo academico y
    clases sin aula.

    Returns:
        Renderiza template calendario.html con los filtros activos.
    """
    locaciones = Locacion.query.order_by(Locacion.nombre).all()
    periodos = Periodo.query.order_by(
        Periodo.anio.desc(), Periodo.cuatrimestre
    ).all()
    filtros = _filtros_calendario()
    filtrosUrl = {
        clave: valor
        for clave, valor in filtros.items()
        if valor not in (None, "")
    }
    return render_template(
        "scheduling/calendario.html",
        locaciones=locaciones,
        periodos=periodos,
        carreras=Carrera.query.order_by(Carrera.nombre).all(),
        docentes=Docente.query.order_by(Docente.nombre).all(),
        materias=Materia.query.order_by(Materia.codigoSiu).all(),
        anios_plan=[
            fila[0]
            for fila in db.session.query(Materia.anioPlan)
            .filter(Materia.anioPlan.isnot(None))
            .distinct()
            .order_by(Materia.anioPlan)
            .all()
        ],
        filtroLocacion=filtros["locacion"],
        filtroPeriodo=filtros["periodo"],
        filtroSinAula=filtros["sin_aula"],
        filtroCarrera=filtros["carrera"],
        filtroAnioPlan=filtros["anio_plan"],
        filtroTipo=filtros["tipo"],
        filtroModalidad=filtros["modalidad"],
        filtroDocente=filtros["docente"],
        filtroMateria=filtros["materia"],
        url_ics=url_for("main.exportar_calendario_ics", **filtrosUrl),
    )


def _filtros_calendario() -> dict[str, Any]:
    """Lee y normaliza los filtros del calendario.

    Returns:
        dict: Filtros normalizados.
    """
    modalidad = request.args.get("modalidad")
    if modalidad not in MODALIDADES_VALIDAS:
        modalidad = None
    return {
        "locacion": request.args.get("locacion", type=int),
        "periodo": request.args.get("periodo", type=int),
        "sin_aula": request.args.get("sin_aula") == "1",
        "carrera": request.args.get("carrera", type=int),
        "anio_plan": request.args.get("anioPlan", type=int),
        "tipo": request.args.get("tipo"),
        "modalidad": modalidad,
        "docente": request.args.get("docente", type=int),
        "materia": request.args.get("materia", type=int),
    }


def _asignaciones_json(filtros: dict[str, Any]) -> list[Asignacion]:
    """Carga las asignaciones del calendario.

    Incluye presenciales, virtuales e hibridas. El bloqueo del aula se
    decide por modalidad, no por la visibilidad en el calendario.

    Args:
        filtros: Filtros normalizados del calendario.

    Returns:
        list: Asignaciones con fecha de inicio.
    """
    query = Asignacion.query.options(
        selectinload(Asignacion.aula).selectinload(Aula.locacion),
        selectinload(Asignacion.materia).selectinload(Materia.carrera),
    )
    if filtros["sin_aula"]:
        query = query.filter(Asignacion.id_aula.is_(None))
    elif filtros["locacion"]:
        query = query.join(Aula).filter(Aula.id_locacion == filtros["locacion"])
    for clave, columna in (
        ("periodo", Asignacion.idPeriodo),
        ("carrera", Asignacion.idCarrera),
        ("tipo", Asignacion.tipo_uso),
        ("modalidad", Asignacion.modalidad),
        ("docente", Asignacion.id_docente),
        ("materia", Asignacion.idMateria),
    ):
        if filtros[clave]:
            query = query.filter(columna == filtros[clave])
    if filtros["anio_plan"]:
        query = query.filter(
            Asignacion.materia.has(Materia.anioPlan == filtros["anio_plan"])
        )
    return query.all()


def _error_dia(asignacion: Asignacion) -> dict[str, Any] | None:
    """Genera el error de dia invalido para el calendario.

    Args:
        asignacion: Asignacion a revisar.

    Returns:
        dict | None: Error de dia, o ``None`` si es valido.
    """
    if 1 <= asignacion.dia_semana <= DIAS_POR_SEMANA:
        return None
    return {
        "tipo": "dia_invalido",
        "mensaje": (
            f"Asignación {asignacion.id_asignacion}: día de "
            f"semana inválido ({asignacion.dia_semana})"
        ),
        "asignacion_id": asignacion.id_asignacion,
    }


def _error_fecha(asignacion: Asignacion) -> dict[str, Any] | None:
    """Genera el error de fechas inconsistentes para el calendario.

    Args:
        asignacion: Asignacion a revisar.

    Returns:
        dict | None: Error de fechas, o ``None`` si es valido.
    """
    if asignacion.fecha_inicio <= asignacion.fecha_fin:
        return None
    return {
        "tipo": "fecha_invalida",
        "mensaje": (
            f"Asignación {asignacion.id_asignacion}: fecha "
            "inicio es posterior a fecha fin"
        ),
        "asignacion_id": asignacion.id_asignacion,
    }


def _nombre_materia(
    asignacion: Asignacion,
    materia: Materia | None,
) -> str:
    """Obtiene el nombre visible de la materia o evento.

    Args:
        asignacion: Asignacion consultada.
        materia: Materia asociada, si existe.

    Returns:
        str: Nombre de la materia o el codigo.
    """
    if materia:
        return materia.nombre
    if asignacion.tipo_uso == "evento" and asignacion.evento_codigo:
        return asignacion.evento_codigo
    return (
        asignacion.materia_codigo or asignacion.evento_codigo or "Sin materia"
    )


def _color_asignacion(
    asignacion: Asignacion,
    materia: Materia | None,
) -> str:
    """Obtiene el color del evento del calendario.

    La prioridad es el color propio de la asignacion, luego el color de la
    materia y por ultimo el color generado por codigo o tipo de uso.

    Args:
        asignacion: Asignacion consultada.
        materia: Materia asociada, si existe.

    Returns:
        str: Color hexadecimal del evento.
    """
    if es_color_valido(asignacion.color):
        return asignacion.color
    if materia and es_color_valido(materia.color):
        return materia.color
    if asignacion.materia_codigo:
        return _color_para_codigo(asignacion.materia_codigo)
    mapa = {
        "grado": "#1976d2",
        "posgrado": "#6a1b9a",
        "evento": "#2e7d32",
    }
    return mapa.get(asignacion.tipo_uso, "#555")


def _texto(valor: Any) -> Any:
    """Convierte un valor vacio en cadena vacia.

    Args:
        valor: Valor a normalizar.

    Returns:
        Any: Valor original o cadena vacia.
    """
    return valor or ""


def _fecha_hora(fecha: date, hora: str) -> datetime:
    """Combina una fecha con una hora ``HH:MM``.

    Args:
        fecha: Fecha del evento.
        hora: Hora en formato ``HH:MM``.

    Returns:
        datetime: Fecha y hora combinadas.
    """
    partes = hora.split(":")
    return datetime.combine(fecha, datetime.min.time()).replace(
        hour=int(partes[0]), minute=int(partes[1]), second=0
    )


def _aula_horario_evento(
    asignacion: Asignacion,
    excepcion: ExcepcionAsignacion | None,
) -> tuple[Aula | None, str, str]:
    """Obtiene el aula y horario efectivos de un evento.

    Args:
        asignacion: Asignacion del evento.
        excepcion: Excepcion aplicada, si existe.

    Returns:
        tuple: Aula efectiva, hora de inicio y hora de fin.
    """
    aula = asignacion.aula
    hora_inicio = asignacion.hora_inicio
    hora_fin = asignacion.hora_fin
    if excepcion:
        if excepcion.id_aula:
            aula = db.session.get(Aula, excepcion.id_aula) or asignacion.aula
        hora_inicio = excepcion.hora_inicio or hora_inicio
        hora_fin = excepcion.hora_fin or hora_fin
    return aula, hora_inicio, hora_fin


def _referencia_aula(asignacion: Asignacion, aula: Aula | None) -> str:
    """Obtiene el texto de aula que se muestra en el evento.

    Args:
        asignacion: Asignacion del evento.
        aula: Aula efectiva.

    Returns:
        str: Nombre del aula o referencia virtual.
    """
    if aula:
        return aula.nombre
    if (asignacion.modalidad or "presencial") == "virtual":
        return "Virtual (sin aula)"
    return "Sin aula"


def _color_url_asignacion(asignacion: Asignacion) -> str:
    """Genera la URL para cambiar el color del evento.

    Si la asignacion tiene materia, el color se edita en la materia. En
    cualquier otro caso se edita el color propio de la asignacion.

    Args:
        asignacion: Asignacion del evento.

    Returns:
        str: URL de cambio de color.
    """
    if asignacion.idMateria:
        return url_for(
            "main.actualizar_color_materia",
            id=asignacion.idMateria,
        )
    return url_for(
        "main.actualizar_color_asignacion",
        id=asignacion.id_asignacion,
    )


def _evento_asignacion(
    asignacion: Asignacion,
    materia_nombre: str,
    color: str,
    fecha: date,
    excepcion: ExcepcionAsignacion | None = None,
) -> dict[str, Any]:
    """Construye un evento semanal para FullCalendar.

    Args:
        asignacion: Asignacion del evento.
        materia_nombre: Nombre visible de la materia.
        color: Color del evento.
        fecha: Fecha de la ocurrencia.
        excepcion: Excepcion aplicada a esa ocurrencia, si existe.

    Returns:
        dict: Evento en formato FullCalendar.
    """
    aula, hora_inicio, hora_fin = _aula_horario_evento(asignacion, excepcion)
    referenciaAula = _referencia_aula(asignacion, aula)
    inicio = _fecha_hora(fecha, hora_inicio)
    fin = _fecha_hora(fecha, hora_fin)
    return {
        "id": f"{asignacion.id_asignacion}-{fecha.isoformat()}",
        "title": (
            f"{materia_nombre} - {referenciaAula} "
            f"({hora_inicio}-{hora_fin})"
        ),
        "start": inicio.isoformat(),
        "end": fin.isoformat(),
        "backgroundColor": color,
        "borderColor": color,
        "textColor": color_texto_contraste(color),
        "extendedProps": {
            "materia": materia_nombre,
            "codigo": _texto(
                asignacion.materia_codigo or asignacion.evento_codigo
            ),
            "aula": referenciaAula,
            "tiene_aula": aula is not None,
            "locacion": aula.locacion.nombre if aula and aula.locacion else "",
            "docente": _texto(asignacion.docente_responsable),
            "auxiliar": _texto(asignacion.auxiliar),
            "capacidad": aula.capacidad if aula else None,
            "asistentes": asignacion.cantidad_asistentes,
            "tipo_uso": asignacion.tipo_uso,
            "modalidad": asignacion.modalidad or "presencial",
            "dias_virtuales": asignacion.dias_virtuales,
            "frecuencia_semanas": asignacion.frecuencia_semanas or 1,
            "tipoComision": _texto(asignacion.tipoComision),
            "cupo": _texto(asignacion.cupo),
            "promociona": _texto(asignacion.promociona),
            "prioridad_secretaria": asignacion.prioridad_secretaria,
            "excepcion": excepcion is not None,
            "excepcion_tipo": excepcion.tipo if excepcion else None,
            "editUrl": url_for(
                "main.editar_asignacion",
                id=asignacion.id_asignacion,
            ),
            "idMateria": asignacion.idMateria,
            "color": color,
            "colorUrl": _color_url_asignacion(asignacion),
        },
    }


def _eventos_asignacion(
    asignacion: Asignacion,
    materias: dict[int, Materia],
) -> list[dict[str, Any]]:
    """Genera todos los eventos semanales de una asignacion.

    Args:
        asignacion: Asignacion a expandir.
        materias: Materias indexadas por ID.

    Returns:
        list: Eventos generados en el rango de fechas.
    """
    materia = (
        materias.get(asignacion.idMateria) if asignacion.idMateria else None
    )
    nombre = _nombre_materia(asignacion, materia)
    if not asignacion.fecha_inicio:
        return []
    color = _color_asignacion(asignacion, materia)
    dias = (
        asignacion.dia_semana - asignacion.fecha_inicio.weekday() - 1
    ) % DIAS_POR_SEMANA
    fecha = asignacion.fecha_inicio + timedelta(days=dias)
    frecuencia = max(asignacion.frecuencia_semanas or 1, 1)
    excepciones = {
        excepcion.fecha: excepcion
        for excepcion in ExcepcionAsignacion.query.filter_by(
            id_asignacion=asignacion.id_asignacion
        ).all()
    }
    eventos = []
    while fecha <= asignacion.fecha_fin:
        excepcion = excepciones.get(fecha)
        if excepcion and excepcion.tipo == "cancelada":
            fecha += timedelta(days=7 * frecuencia)
            continue
        eventos.append(
            _evento_asignacion(asignacion, nombre, color, fecha, excepcion)
        )
        fecha += timedelta(days=7 * frecuencia)
    return eventos


def _ics_escapar(valor: Any) -> str:
    """Escapa un texto para una propiedad de iCalendar.

    Args:
        valor: Valor a escapar.

    Returns:
        str: Texto escapado.
    """
    texto = "" if valor is None else str(valor)
    return (
        texto.replace("\\", "\\\\")
        .replace("\r", "")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _ics_doblar(linea: str) -> str:
    """Divide una linea larga de iCalendar en lineas de 75 octetos.

    Args:
        linea: Linea completa.

    Returns:
        str: Linea doblada con CRLF cuando corresponde.
    """
    if len(linea) <= LARGO_LINEA_ICS:
        return linea
    partes = [linea[:LARGO_LINEA_ICS]]
    resto = linea[LARGO_LINEA_ICS:]
    while resto:
        partes.append(" " + resto[: LARGO_LINEA_ICS - 1])
        resto = resto[LARGO_LINEA_ICS - 1 :]
    return "\r\n".join(partes)


def _ics_evento(evento: dict[str, Any]) -> list[str]:
    """Convierte un evento del calendario a una lista de lineas ICS.

    Args:
        evento: Evento en formato FullCalendar.

    Returns:
        list: Lineas del VEVENT.
    """
    props = evento.get("extendedProps", {})
    inicio = datetime.fromisoformat(evento["start"]).strftime("%Y%m%dT%H%M%S")
    fin = datetime.fromisoformat(evento["end"]).strftime("%Y%m%dT%H%M%S")
    marca = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    descripcion = "\n".join(
        [
            f"Materia: {props.get('materia') or ''}",
            f"Codigo: {props.get('codigo') or ''}",
            f"Aula: {props.get('aula') or ''}",
            f"Docente: {props.get('docente') or ''}",
            f"Modalidad: {props.get('modalidad') or 'presencial'}",
        ]
    )
    ubicacion = " - ".join(
        valor for valor in (props.get("aula"), props.get("locacion")) if valor
    )
    return [
        "BEGIN:VEVENT",
        f"UID:{evento['id']}@sga.local",
        f"DTSTAMP:{marca}",
        f"DTSTART:{inicio}",
        f"DTEND:{fin}",
        f"SUMMARY:{_ics_escapar(evento.get('title'))}",
        f"LOCATION:{_ics_escapar(ubicacion)}",
        f"DESCRIPTION:{_ics_escapar(descripcion)}",
        f"CATEGORIES:{_ics_escapar(props.get('tipo_uso'))}",
        "END:VEVENT",
    ]


def _ics_calendario(eventos: list[dict[str, Any]]) -> str:
    """Genera el contenido completo de un calendario ICS.

    Args:
        eventos: Eventos del calendario.

    Returns:
        str: Documento iCalendar con CRLF.
    """
    lineas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SGA UNRN//Calendario//ES",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:Calendario SGA",
    ]
    for evento in eventos:
        lineas.extend(_ics_evento(evento))
    lineas.append("END:VCALENDAR")
    return "\r\n".join(_ics_doblar(linea) for linea in lineas) + "\r\n"


@bp.route("/calendario/exportar.ics")
def exportar_calendario_ics() -> ResponseReturnValue:
    """Exporta las asignaciones filtradas a un archivo iCalendar.

    Returns:
        ResponseReturnValue: Archivo `.ics` para descargar.
    """
    asignaciones = _asignaciones_json(_filtros_calendario())
    idsMaterias = {a.idMateria for a in asignaciones if a.idMateria}
    materias = _materias_por_ids(idsMaterias)
    eventos = []
    for asignacion in asignaciones:
        if _error_dia(asignacion) or _error_fecha(asignacion):
            continue
        eventos.extend(_eventos_asignacion(asignacion, materias))
    respuesta = Response(_ics_calendario(eventos), mimetype="text/calendar")
    respuesta.headers["Content-Disposition"] = (
        'attachment; filename="calendario-sga.ics"'
    )
    return respuesta


def _eventos_aula_dia(
    eventos: list[dict[str, Any]],
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Agrupa los eventos por aula y fecha.

    Args:
        eventos: Eventos del calendario.

    Returns:
        dict: Eventos indexados por ``(aula, fecha)``.
    """
    grupos = {}
    for evento in eventos:
        props = evento["extendedProps"]
        if not props.get("tiene_aula", True):
            continue
        if (props.get("modalidad") or "presencial") != "presencial":
            continue
        clave = (props["aula"], evento["start"][:10])
        grupos.setdefault(clave, []).append(evento)
    return grupos


def _se_superponen_eventos(
    evento_a: dict[str, Any],
    evento_b: dict[str, Any],
) -> bool:
    """Indica si dos eventos se superponen en el tiempo.

    Args:
        evento_a: Primer evento.
        evento_b: Segundo evento.

    Returns:
        bool: ``True`` si los rangos se cruzan.
    """
    return (
        evento_a["start"] < evento_b["end"]
        and evento_b["start"] < evento_a["end"]
    )


def _mismo_horario_materia(
    evento_a: dict[str, Any],
    evento_b: dict[str, Any],
) -> bool:
    """Indica si dos eventos son la misma clase duplicada.

    Args:
        evento_a: Primer evento.
        evento_b: Segundo evento.

    Returns:
        bool: ``True`` si comparten codigo y horario exacto.
    """
    codigo = evento_a["extendedProps"]["codigo"]
    return bool(
        codigo
        and codigo == evento_b["extendedProps"]["codigo"]
        and _hora_desde_iso(evento_a["start"])
        == _hora_desde_iso(evento_b["start"])
        and _hora_desde_iso(evento_a["end"]) == _hora_desde_iso(evento_b["end"])
    )


def _evento_conflicto(
    aula: str,
    fecha: str,
    evento_a: dict[str, Any],
    evento_b: dict[str, Any],
) -> dict[str, Any]:
    """Arma un conflicto entre dos eventos del calendario.

    Args:
        aula: Nombre del aula.
        fecha: Fecha del conflicto.
        evento_a: Primer evento.
        evento_b: Segundo evento.

    Returns:
        dict: Conflicto con materias, horarios y mensaje.
    """
    inicioA = _hora_desde_iso(evento_a["start"])
    finA = _hora_desde_iso(evento_a["end"])
    inicioB = _hora_desde_iso(evento_b["start"])
    finB = _hora_desde_iso(evento_b["end"])
    return {
        "aula": aula,
        "fecha": fecha,
        "materia1": evento_a["extendedProps"]["materia"],
        "horario1": f"{inicioA}-{finA}",
        "materia2": evento_b["extendedProps"]["materia"],
        "horario2": f"{inicioB}-{finB}",
        "mensaje": (
            f"Conflicto en {aula}: "
            f"{evento_a['extendedProps']['materia']} "
            f"({inicioA}-{finA}) "
            "se superpone con "
            f"{evento_b['extendedProps']['materia']} "
            f"({inicioB}-{finB})"
        ),
    }


def _id_asignacion_evento(evento: dict[str, Any]) -> int:
    """Extrae el ID de asignacion desde el identificador de un evento.

    El identificador del evento es ``id_asignacion-fecha``; se conserva la
    parte anterior al primer guion.

    Args:
        evento: Evento con identificador ``id-fecha``.

    Returns:
        int: ID de la asignacion, o ``0`` si el identificador no es valido.
    """
    try:
        return int(evento["id"].split("-", 1)[0])
    except (AttributeError, ValueError, TypeError, KeyError):
        return 0


def _conflictos_dia(
    aula: str,
    fecha: str,
    eventos_dia: list[dict[str, Any]],
    pares: set[tuple[int, int]],
) -> list[dict[str, Any]]:
    """Detecta conflictos entre los eventos de un aula y fecha.

    Deduplica por par de asignaciones: si el mismo par se superpone en
    varias semanas, se reporta una sola vez con la primera fecha vista.

    Args:
        aula: Nombre del aula.
        fecha: Fecha del grupo.
        eventos_dia: Eventos del aula en esa fecha.
        pares: Pares de asignaciones ya reportados.

    Returns:
        list: Conflictos del grupo.
    """
    conflictos = []
    for indice in range(len(eventos_dia)):
        for otro in range(indice + 1, len(eventos_dia)):
            eventoA = eventos_dia[indice]
            eventoB = eventos_dia[otro]
            if not _se_superponen_eventos(eventoA, eventoB):
                continue
            par = (
                min(
                    _id_asignacion_evento(eventoA),
                    _id_asignacion_evento(eventoB),
                ),
                max(
                    _id_asignacion_evento(eventoA),
                    _id_asignacion_evento(eventoB),
                ),
            )
            if par in pares:
                continue
            if _mismo_horario_materia(eventoA, eventoB):
                pares.add(par)
                continue
            pares.add(par)
            conflictos.append(_evento_conflicto(aula, fecha, eventoA, eventoB))
    return conflictos


def _conflictos_calendario(
    eventos: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Detecta conflictos de horario en los eventos del calendario.

    Los conflictos se deduplican por par de asignaciones, sin importar en
    cuantas semanas se repita la superposicion.

    Args:
        eventos: Eventos generados.

    Returns:
        list: Conflictos entre eventos del mismo aula y fecha, uno por par.
    """
    grupos = _eventos_aula_dia(eventos)
    pares: set[tuple[int, int]] = set()
    conflictos = []
    for (aula, fecha), eventosDia in grupos.items():
        conflictos.extend(_conflictos_dia(aula, fecha, eventosDia, pares))
    return conflictos


@bp.route("/api/asignaciones/json")
def api_asignaciones_json() -> ResponseReturnValue:
    """API que retorna asignaciones en formato JSON para FullCalendar.

    Genera eventos para cada ocurrencia semanal de las asignaciones dentro
    del rango de fechas (fecha_inicio a fecha_fin). Cada evento incluye
    informacion completa de la asignacion en extendedProps.

    Query params:
        locacion: ID de locacion para filtrar (opcional).
        periodo: ID de periodo para filtrar (opcional).

    Returns:
        JSON: Lista de eventos con formato FullCalendar, cada uno con:
            - id: ID de la asignacion
            - title: Texto mostrado en el evento
            - start/end: Fechas ISO con hora
            - backgroundColor/borderColor: Color segun tipo_uso
            - extendedProps: Datos completos (materia, aula, docente, etc.)
    """
    asignaciones = _asignaciones_json(_filtros_calendario())
    idsMaterias = {a.idMateria for a in asignaciones if a.idMateria}
    materias = _materias_por_ids(idsMaterias)
    eventos = []
    errores = []
    for asignacion in asignaciones:
        error = _error_dia(asignacion)
        if error:
            errores.append(error)
            continue
        error = _error_fecha(asignacion)
        if error:
            errores.append(error)
            continue
        eventos.extend(_eventos_asignacion(asignacion, materias))
    return jsonify(
        {
            "eventos": eventos,
            "errores": errores,
            "conflictos": _conflictos_calendario(eventos),
        }
    )


def _leer_color_solicitado() -> tuple[str | None, str | None]:
    """Lee y valida el color enviado en el cuerpo JSON.

    Returns:
        tuple: Color validado sin normalizar y mensaje de error, si
            corresponde.
    """
    data = request.get_json(silent=True)
    if not data or "color" not in data:
        return None, "Color no proporcionado"
    color = data.get("color")
    if not isinstance(color, str):
        return None, "Formato de color inválido"
    color = color.strip()
    if not es_color_valido(color):
        return None, "Formato de color inválido"
    return color, None


@bp.route("/api/materia/<int:id>/color", methods=["POST"])
def actualizar_color_materia(id: int) -> ResponseReturnValue:
    """Actualiza el color de una materia para visualizacion en calendario.

    Args:
        id: ID de la materia a actualizar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    materia = db.get_or_404(Materia, id)
    color, error = _leer_color_solicitado()
    if error:
        return jsonify({"ok": False, "mensaje": error}), 400
    materia.color = color.lower()
    db.session.commit()
    return jsonify({"ok": True, "color": color})


@bp.route("/api/asignacion/<int:id>/color", methods=["POST"])
def actualizar_color_asignacion(id: int) -> ResponseReturnValue:
    """Actualiza el color propio de una asignacion sin materia.

    Las asignaciones con materia vinculada toman el color de la materia para
    que el cambio siga afectando a todas sus clases.

    Args:
        id: ID de la asignacion a actualizar.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    asignacion = db.get_or_404(Asignacion, id)
    if asignacion.idMateria:
        return (
            jsonify(
                {
                    "ok": False,
                    "mensaje": (
                        "La asignación tiene materia vinculada; "
                        "editá el color de la materia."
                    ),
                }
            ),
            400,
        )
    color, error = _leer_color_solicitado()
    if error:
        return jsonify({"ok": False, "mensaje": error}), 400
    asignacion.color = color.lower()
    db.session.commit()
    return jsonify({"ok": True, "color": color})
