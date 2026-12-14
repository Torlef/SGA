"""Validacion y helpers compartidos de asignaciones."""

from __future__ import annotations

from datetime import date
from typing import Any

from flask import has_request_context, request
from sqlalchemy.orm import selectinload

from core.constantes import (
    CUPO_MAXIMO,
    DIAS_POR_SEMANA,
    FRECUENCIAS_VALIDAS,
    MAX_EQUIPAMIENTO_ITEM,
    MODALIDADES_VALIDAS,
    TIPOS_USO_VALIDOS,
)
from core.utilidades import (
    DatoInvalido,
    _entero_formulario,
    _fecha_opcional,
    _link_virtual_valido,
    hora_a_minutos,
    normalizar_hora,
)
from data.modelos import (
    Asignacion,
    AsignacionEquipamientoRequerido,
    Aula,
    DictadoMateria,
    Docente,
    Equipamiento,
    Materia,
    Periodo,
    db,
)
from modulos.academico.academia import _materia_por_siu
from modulos.academico.periodos import _fechas_periodo
from modulos.programacion.logica import ocupa_aula, validar_asignacion


def _errores_horas(hora_inicio: str, hora_fin: str) -> list[str]:
    """Valida el formato y el orden de un par de horas.

    Args:
        hora_inicio: Hora de inicio, esperada como ``HH:MM``.
        hora_fin: Hora de fin, esperada como ``HH:MM``.

    Returns:
        list: Mensajes de error, vacia si las horas son validas.
    """
    inicio = normalizar_hora(hora_inicio)
    fin = normalizar_hora(hora_fin)
    errores = []
    if not inicio:
        errores.append(
            "La hora de inicio no es válida. Usá el formato HH:MM "
            "(por ejemplo 08:30)."
        )
    if not fin:
        errores.append(
            "La hora de fin no es válida. Usá el formato HH:MM "
            "(por ejemplo 10:00)."
        )
    if inicio and fin and hora_a_minutos(fin) <= hora_a_minutos(inicio):
        errores.append("La hora de fin debe ser posterior a la hora de inicio.")
    return errores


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
    errores.extend(_errores_horas(hora_inicio, hora_fin))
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
        if not str(idEquipamiento).isdigit():
            return (None, "El equipamiento seleccionado no es válido.")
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


def _nombre_docente_seleccionado(
    campo: str, texto_libre: str | None
) -> str | None:
    """Obtiene el nombre del docente vinculado o el texto libre.

    Args:
        campo: Nombre del campo con el ID del docente.
        texto_libre: Nombre escrito para un docente no registrado.

    Returns:
        str | None: Nombre que se guarda como docente responsable.
    """
    valor = request.form.get(campo)
    if valor and valor.isdigit():
        docente = db.session.get(Docente, int(valor))
        if docente:
            return docente.nombre
    return texto_libre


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


def _errores_basicos_asignacion(datos: dict[str, Any]) -> list[str]:
    """Valida link, tipo, modalidad, frecuencia y cupo.

    Args:
        datos: Datos normalizados del formulario.

    Returns:
        list: Mensajes de error bloqueantes.
    """
    errores = []
    if not _link_virtual_valido(datos["linkVirtual"]):
        errores.append("El link virtual debe comenzar con http:// o https://.")
    if datos["modalidad"] not in MODALIDADES_VALIDAS:
        errores.append("La modalidad no es válida.")
    if datos.get("frecuencia_semanas") not in FRECUENCIAS_VALIDAS:
        errores.append(
            "La frecuencia debe ser semanal, bisemanal, trisemanal "
            "o cada cuatro semanas."
        )
    if datos["cupo"] is not None and (not 1 <= datos["cupo"] <= CUPO_MAXIMO):
        errores.append(f"El cupo debe ser un número entre 1 y {CUPO_MAXIMO}.")
    return errores


def _errores_aula_asignacion(datos: dict[str, Any]) -> list[str]:
    """Valida la combinacion de modalidad y aula.

    Args:
        datos: Datos normalizados del formulario.

    Returns:
        list: Mensajes de error bloqueantes.
    """
    errores = []
    idAula = datos.get("id_aula")
    if datos["modalidad"] == "presencial" and not idAula:
        errores.append(
            "La modalidad presencial requiere un aula. Si la clase es "
            "virtual, cambiá la modalidad."
        )
    if idAula and not db.session.get(Aula, idAula):
        errores.append(
            "El aula seleccionada no existe. Creá el aula o revisá el nombre."
        )
    return errores


def _errores_docentes_asignacion(datos: dict[str, Any]) -> list[str]:
    """Valida el docente responsable y el auxiliar.

    Args:
        datos: Datos normalizados del formulario.

    Returns:
        list: Mensajes de error bloqueantes.
    """
    errores = []
    idDocente = datos.get("id_docente")
    if idDocente and not db.session.get(Docente, idDocente):
        errores.append("El docente seleccionado no existe.")
    try:
        idAuxiliar = (
            _entero_formulario("id_auxiliar") if has_request_context() else None
        )
    except DatoInvalido:
        errores.append("El auxiliar seleccionado no es válido.")
        idAuxiliar = None
    if idAuxiliar:
        if not db.session.get(Docente, idAuxiliar):
            errores.append("El auxiliar seleccionado no existe.")
        elif idAuxiliar == idDocente:
            errores.append(
                "El auxiliar no puede ser la misma persona que el docente "
                "responsable."
            )
    return errores


def _errores_periodo_asignacion(datos: dict[str, Any]) -> list[str]:
    """Valida el periodo de la asignacion.

    Args:
        datos: Datos normalizados del formulario.

    Returns:
        list: Mensajes de error bloqueantes.
    """
    if not datos.get("idPeriodo"):
        return ["Debés seleccionar un período."]
    periodo = db.session.get(Periodo, datos["idPeriodo"])
    if not periodo:
        return ["El período seleccionado no existe."]
    return _errores_fechas_periodo(datos, periodo)


def _errores_fechas_periodo(
    datos: dict[str, Any],
    periodo: Periodo,
) -> list[str]:
    """Valida que las fechas de la asignacion caigan dentro del periodo.

    Solo se controla cuando el periodo tiene fechas reales cargadas. Los
    eventos quedan exentos porque pueden ocurrir fuera de la cursada.

    Args:
        datos: Datos normalizados del formulario.
        periodo: Periodo seleccionado.

    Returns:
        list: Mensajes de error bloqueantes.
    """
    if datos.get("tipo_uso") == "evento":
        return []
    if not (periodo.fecha_inicio and periodo.fecha_fin):
        return []
    inicio, fin = datos.get("fecha_inicio"), datos.get("fecha_fin")
    if not (inicio and fin):
        return []
    if inicio < periodo.fecha_inicio or fin > periodo.fecha_fin:
        return [
            "Las fechas de la asignación deben estar dentro del período "
            f"{periodo.nombre} ("
            f"{periodo.fecha_inicio.strftime('%d/%m/%Y')} al "
            f"{periodo.fecha_fin.strftime('%d/%m/%Y')})."
        ]
    return []


def _errores_campos_asignacion(datos: dict[str, Any]) -> list[str]:
    """Valida link, tipo, modalidad, frecuencia, periodo, aula y docentes.

    Args:
        datos: Datos normalizados del formulario.

    Returns:
        list: Mensajes de error bloqueantes.
    """
    errores = _errores_basicos_asignacion(datos)
    errores.extend(_errores_aula_asignacion(datos))
    errores.extend(_errores_docentes_asignacion(datos))
    errores.extend(_errores_periodo_asignacion(datos))
    return errores


def _error_materia_inexistente(datos: dict[str, Any]) -> str | None:
    """Bloquea una materia inexistente en asignaciones academicas.

    Los eventos institucionales pueden no tener materia o codigo. Para las
    clases de grado o posgrado, un codigo no vacio debe existir en el catalogo.

    Args:
        datos: Datos normalizados del formulario.

    Returns:
        str | None: Mensaje de error, o ``None`` si la materia es valida.
    """
    codigo = datos.get("materia_codigo")
    idMateria = datos.get("idMateria")
    if idMateria:
        if db.session.get(Materia, idMateria):
            return None
        return "La materia seleccionada no existe."
    if datos.get("tipo_uso") == "evento" or not codigo:
        return None
    if _materia_por_siu(codigo) is None:
        return (
            f'La materia "{codigo}" no existe en el catálogo. '
            "Elegí una de la lista, creala o usá el tipo Evento."
        )
    return None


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
    errorMateria = _error_materia_inexistente(datos)
    if datos.get("tipo_uso") not in TIPOS_USO_VALIDOS:
        return ["El tipo de uso no es válido."]
    if errorMateria:
        return [errorMateria]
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


def _periodos_contexto() -> list[dict[str, Any]]:
    """Arma la lista de periodos con sus fechas para el formulario."""
    return [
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


def _materias_busqueda(
    materias: list[Materia],
) -> list[dict[str, Any]]:
    """Arma los datos de materias que consume el buscador."""
    return [
        {
            "idMateria": materia.idMateria,
            "codigo": materia.codigoSiu,
            "nombre": materia.nombre,
            "carrera": (
                materia.carrera.nombre if materia.carrera else "Sin carrera"
            ),
            "anioPlan": materia.anioPlan,
            "periodo": (
                materia.periodo_dictado.nombre
                if materia.periodo_dictado
                else ""
            ),
            "periodoId": materia.idPeriodoDictado,
            "modalidad": materia.modalidad,
        }
        for materia in materias
    ]


def _aulas_por_locacion(
    aulas: list[Aula],
) -> list[dict[str, Any]]:
    """Agrupa las aulas del formulario por su locacion.

    Args:
        aulas: Aulas ordenadas disponibles para el formulario.

    Returns:
        list: Grupos con la locacion y sus aulas, ordenados por nombre de
            locacion.
    """
    grupos: dict[int, dict[str, Any]] = {}
    for aula in aulas:
        locacion = aula.locacion
        clave = locacion.id_locacion if locacion else 0
        grupo = grupos.setdefault(
            clave,
            {
                "locacion": locacion,
                "nombre": locacion.nombre if locacion else "Sin locación",
                "aulas": [],
            },
        )
        grupo["aulas"].append(aula)
    return sorted(grupos.values(), key=lambda grupo: grupo["nombre"].lower())


def _contexto_asignacion(
    aulas: list[Aula],
    equipamientos: list[Equipamiento],
    docentes: list[Docente],
    asignacion: Asignacion | None,
    requerimientos: list[dict[str, Any]] | None,
    valores: Any = None,
    extras: list[dict[str, Any]] | None = None,
    errores: dict[str, str] | None = None,
    resumen: list[str] | None = None,
) -> dict[str, Any]:
    """Arma el contexto de la plantilla de asignaciones.

    Args:
        aulas: Aulas disponibles.
        equipamientos: Equipamientos disponibles.
        docentes: Docentes disponibles.
        asignacion: Asignacion en edicion, o ``None`` para alta.
        requerimientos: Equipamientos requeridos.
        valores: Valores enviados para repintar el formulario.
        extras: Dias adicionales enviados para repintar el formulario.
        errores: Errores asociados a campos del formulario.
        resumen: Mensajes de error para el resumen superior.

    Returns:
        dict: Contexto para ``asignacion_form.html``.
    """
    periodos = _periodos_contexto()
    materias = (
        Materia.query.options(
            selectinload(Materia.carrera),
            selectinload(Materia.periodo_dictado),
        )
        .order_by(Materia.nombre)
        .all()
    )
    comisiones = {"Única", "Teórico", "Práctico", "T-P"}
    comisiones.update(
        fila[0]
        for fila in db.session.query(DictadoMateria.comision).distinct().all()
    )
    materiasBusqueda = _materias_busqueda(materias)
    dictados = [
        {
            "idMateria": dictado.idMateria,
            "idPeriodo": dictado.idPeriodo,
            "comision": dictado.comision,
        }
        for dictado in DictadoMateria.query.order_by(
            DictadoMateria.idMateria, DictadoMateria.idPeriodo
        ).all()
    ]
    aulasPorLocacion = _aulas_por_locacion(aulas)
    return {
        "asignacion": asignacion,
        "aulas": aulas,
        "aulas_por_locacion": aulasPorLocacion,
        "equipamientos": equipamientos,
        "docentes": docentes,
        "materias": materias,
        "materias_busqueda": materiasBusqueda,
        "dictados": dictados,
        "comisiones_dictado": sorted(comisiones),
        "periodos": periodos,
        "requerimientos": requerimientos or [],
        "valores": valores,
        "dias_extra": extras or [],
        "errores_campos": errores or {},
        "errores_resumen": resumen or [],
        "dias_semana": [
            (1, "Lunes"),
            (2, "Martes"),
            (3, "Miércoles"),
            (4, "Jueves"),
            (5, "Viernes"),
            (6, "Sábado"),
            (7, "Domingo"),
        ],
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


def _validar_sesiones(
    datos: dict[str, Any],
    extras: list[dict[str, Any]],
    requerimientos: list[dict[str, Any]] | None,
    excluir_id: int | None = None,
) -> tuple[list[str], list[str]]:
    """Valida la sesion principal y los dias adicionales.

    Args:
        datos: Datos de la sesion principal.
        extras: Dias adicionales normalizados.
        requerimientos: Equipamientos requeridos.
        excluir_id: ID de asignacion a excluir (para edicion).

    Returns:
        tuple: Errores y advertencias de todas las sesiones.
    """
    resultado = _ejecutar_validacion(
        datos, requerimientos, excluir_id=excluir_id
    )
    errores = list(resultado["errores"])
    advertencias = list(resultado["advertencias"])
    for indice, extra in enumerate(extras, 1):
        datosExtra = {**datos, **extra}
        resultadoExtra = _ejecutar_validacion(
            datosExtra, requerimientos, excluir_id=None
        )
        errores.extend(
            f"Día adicional {indice}: {error}"
            for error in resultadoExtra["errores"]
        )
        advertencias.extend(
            f"Día adicional {indice}: {advertencia}"
            for advertencia in resultadoExtra["advertencias"]
        )
    return errores, list(dict.fromkeys(advertencias))


def _crear_asignacion_sesion(
    datos: dict[str, Any],
    requerimientos: list[dict[str, Any]] | None,
) -> Asignacion:
    """Crea una asignacion a partir de una sesion normalizada.

    Args:
        datos: Datos de la sesion.
        requerimientos: Equipamientos requeridos.

    Returns:
        Asignacion: Instancia creada y agregada a la sesion.
    """
    esVirtual = not ocupa_aula(datos["modalidad"])
    asig = Asignacion(
        **datos,
        virtualizada=esVirtual,
        fecha_virtualizacion=date.today() if esVirtual else None,
    )
    db.session.add(asig)
    db.session.flush()
    _guardar_equipamientos_requeridos(asig.id_asignacion, requerimientos or [])
    return asig


def _actualizar_materia(
    asig: Asignacion,
    codigo: str | None,
    id_materia: int | None = None,
) -> None:
    """Vincula la asignacion con una materia por ID o codigo SIU.

    Al vincular una materia se descarta el color propio de la asignacion para
    que el color de la materia gobierne todas sus clases.

    Args:
        asig: Asignacion en edicion.
        codigo: Codigo SIU de la materia, si corresponde.
        id_materia: ID de la materia cuando no tiene codigo o ya fue elegida.
    """
    materia = None
    if id_materia:
        materia = db.session.get(Materia, id_materia)
    elif codigo:
        materia = _materia_por_siu(codigo)
    if materia is None:
        asig.idMateria = None
        asig.idCarrera = None
        return
    asig.idMateria = materia.idMateria
    asig.idCarrera = materia.idCarrera
    asig.color = None
