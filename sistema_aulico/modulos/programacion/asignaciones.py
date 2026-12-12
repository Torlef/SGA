"""Rutas de asignaciones, sesiones multiples y operaciones masivas."""

from __future__ import annotations

import unicodedata
from datetime import date
from typing import Any

from flask import (
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.constantes import (
    DIAS_POR_SEMANA,
    MODALIDADES_VALIDAS,
)
from core.utilidades import (
    DatoInvalido,
    _entero_formulario,
    _entero_opcional,
    _entero_requerido,
    _fecha_formulario,
    _fecha_opcional,
    _hora_formulario,
    _texto_opcional,
    hora_a_minutos,
    normalizar_hora,
)
from data.modelos import (
    DIAS_SEMANA,
    Asignacion,
    Aula,
    Docente,
    Equipamiento,
    db,
)
from modulos.academico.dictados import _vincular_dictado
from modulos.programacion.logica import (
    deshacer_virtualizacion,
    horarios_se_superponen,
    ocupa_aula,
    virtualizar_asignacion,
)
from modulos.programacion.validacion import (
    _actualizar_materia,
    _contexto_asignacion,
    _crear_asignacion_sesion,
    _errores_formulario_asignacion,
    _guardar_equipamientos_requeridos,
    _leer_equipamientos_requeridos,
    _nombre_docente_seleccionado,
    _validar_sesiones,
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


def _dias_virtuales_formulario(modalidad: str) -> str | None:
    """Lee los dias virtuales marcados para una cursada hibrida.

    Args:
        modalidad: Modalidad seleccionada.

    Returns:
        str | None: Dias ordenados y separados por coma, o None.
    """
    if modalidad != "hibrida":
        return None
    dias = set()
    for valor in request.form.getlist("dias_virtuales"):
        try:
            numero = int(valor)
        except (TypeError, ValueError):
            continue
        if 1 <= numero <= DIAS_POR_SEMANA:
            dias.add(numero)
    return ",".join(str(dia) for dia in sorted(dias)) if dias else None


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
        fechaInicio = _fecha_formulario("fecha_inicio", "La fecha de inicio")
        fechaFin = _fecha_formulario("fecha_fin", "La fecha de fin")
        diaSemana = _entero_requerido("dia_semana", "El día de la semana")
        frecuenciaSemanas = _entero_formulario("frecuencia_semanas") or 1
    modalidad = _modalidad_formulario(idAulaRaw)
    idAula = _entero_formulario("id_aula")
    if modalidad == "virtual":
        idAula = None
    idDocente = _entero_formulario("id_docente")
    promociona = _texto_opcional("promociona")
    nota = _texto_opcional("nota") if promociona == "SI" else None
    datos = {
        "id_aula": idAula,
        "id_docente": idDocente,
        "tipo_uso": tipoUso,
        "materia_codigo": _texto_opcional("materia_codigo"),
        "idMateria": _entero_opcional(request.form.get("idMateria")),
        "evento_codigo": _texto_opcional("evento_codigo"),
        "docente_responsable": _nombre_docente_seleccionado(
            "id_docente", _texto_opcional("docente_responsable")
        ),
        "dia_semana": diaSemana,
        "hora_inicio": _hora_formulario("hora_inicio"),
        "hora_fin": _hora_formulario("hora_fin"),
        "fecha_inicio": fechaInicio,
        "fecha_fin": fechaFin,
        "idPeriodo": _entero_formulario("idPeriodo"),
        "cantidad_asistentes": _entero_requerido(
            "cantidad_asistentes", "La cantidad de asistentes"
        ),
        "prioridad_secretaria": "prioridad_secretaria" in request.form,
        "linkVirtual": _texto_opcional("linkVirtual"),
        "cupo": _entero_opcional(request.form.get("cupo")),
        "auxiliar": _nombre_docente_seleccionado(
            "id_auxiliar", _texto_opcional("auxiliar")
        ),
        "promociona": promociona,
        "nota": nota,
        "modalidad": modalidad,
        "frecuencia_semanas": frecuenciaSemanas,
        "tipoComision": _texto_opcional("tipoComision"),
        "dias_virtuales": _dias_virtuales_formulario(modalidad),
    }
    if tipoUso == "evento":
        datos.update(
            {
                "materia_codigo": None,
                "tipoComision": None,
                "cupo": None,
                "auxiliar": None,
                "promociona": None,
                "nota": None,
            }
        )
    else:
        datos["evento_codigo"] = None
    return datos


def _horas_dia_extra(
    inicio: str,
    fin: str,
    numero: int,
) -> tuple[dict[str, str] | None, str | None]:
    """Valida y normaliza las horas de un dia adicional.

    Args:
        inicio: Hora de inicio.
        fin: Hora de fin.
        numero: Numero de fila para el mensaje.

    Returns:
        tuple: Horas normalizadas o None, y mensaje de error o None.
    """
    horaInicio = normalizar_hora(inicio)
    horaFin = normalizar_hora(fin)
    if not (horaInicio and horaFin):
        return None, (
            f"Día adicional {numero}: las horas deben tener el formato "
            "HH:MM (por ejemplo 08:30)."
        )
    if hora_a_minutos(horaFin) <= hora_a_minutos(horaInicio):
        return None, (
            f"Día adicional {numero}: la hora de fin debe ser posterior "
            "a la de inicio."
        )
    return {"hora_inicio": horaInicio, "hora_fin": horaFin}, None


def _normalizar_dia_extra(
    dia: str, inicio: str, fin: str, numero: int
) -> tuple[dict[str, Any] | None, str | None]:
    """Valida y normaliza una fila de dia adicional.

    Args:
        dia: Dia de la semana como texto.
        inicio: Hora de inicio.
        fin: Hora de fin.
        numero: Numero de fila para el mensaje.

    Returns:
        tuple: Dia normalizado o None, y mensaje de error o None.
    """
    if not any((dia, inicio, fin)):
        return None, None
    if not (dia and inicio and fin):
        return None, (
            f"Día adicional {numero}: completá día, hora de inicio y "
            "hora de fin."
        )
    try:
        diaSemana = int(dia)
    except (TypeError, ValueError):
        return None, f"Día adicional {numero}: el día no es válido."
    if diaSemana < 1 or diaSemana > DIAS_POR_SEMANA:
        return None, f"Día adicional {numero}: el día debe estar entre 1 y 7."
    horas, error = _horas_dia_extra(inicio, fin, numero)
    if error:
        return None, error
    return {"dia_semana": diaSemana, **(horas or {})}, None


def _leer_dias_extra() -> tuple[list[dict[str, Any]], list[str]]:
    """Lee las filas de dias adicionales del formulario.

    Returns:
        tuple: Dias adicionales normalizados y errores de formato.
    """
    dias = request.form.getlist("dia_semana_extra[]")
    inicios = request.form.getlist("hora_inicio_extra[]")
    fines = request.form.getlist("hora_fin_extra[]")
    total = max(len(dias), len(inicios), len(fines))
    extras = []
    errores = []
    for indice in range(total):
        dia = dias[indice] if indice < len(dias) else ""
        inicio = inicios[indice] if indice < len(inicios) else ""
        fin = fines[indice] if indice < len(fines) else ""
        extra, error = _normalizar_dia_extra(dia, inicio, fin, indice + 1)
        if error:
            errores.append(error)
        elif extra:
            extras.append(extra)
    return extras, errores


def _dias_extra_formulario() -> list[dict[str, str]]:
    """Devuelve los dias adicionales crudos para repintar el formulario.

    Returns:
        list: Filas con día, hora de inicio y hora de fin como texto.
    """
    dias = request.form.getlist("dia_semana_extra[]")
    inicios = request.form.getlist("hora_inicio_extra[]")
    fines = request.form.getlist("hora_fin_extra[]")
    total = max(len(dias), len(inicios), len(fines))
    return [
        {
            "dia_semana": dias[indice] if indice < len(dias) else "",
            "hora_inicio": inicios[indice] if indice < len(inicios) else "",
            "hora_fin": fines[indice] if indice < len(fines) else "",
        }
        for indice in range(total)
    ]


def _errores_par_sesiones(
    primera: dict[str, Any], segunda: dict[str, Any]
) -> list[str]:
    """Detecta choques entre dos sesiones del mismo dia.

    Args:
        primera: Primera sesion.
        segunda: Segunda sesion.

    Returns:
        list: Errores bloqueantes del par.
    """
    if primera["dia_semana"] != segunda["dia_semana"]:
        return []
    if not horarios_se_superponen(
        primera["hora_inicio"],
        primera["hora_fin"],
        segunda["hora_inicio"],
        segunda["hora_fin"],
    ):
        return []
    dia = DIAS_SEMANA.get(primera["dia_semana"], primera["dia_semana"])
    errores = []
    if (
        ocupa_aula(primera["modalidad"])
        and ocupa_aula(segunda["modalidad"])
        and primera["id_aula"] == segunda["id_aula"]
    ):
        errores.append(f"Las sesiones del {dia} se superponen en el aula.")
    if primera["id_docente"] and primera["id_docente"] == segunda["id_docente"]:
        errores.append(f"El docente tiene dos sesiones superpuestas el {dia}.")
    return errores


def _errores_entre_sesiones(
    datos: dict[str, Any], extras: list[dict[str, Any]]
) -> list[str]:
    """Detecta dias adicionales que se pisan con la sesion principal.

    Args:
        datos: Datos de la sesion principal.
        extras: Dias adicionales cargados.

    Returns:
        list: Errores bloqueantes.
    """
    sesiones = [datos, *({**datos, **extra} for extra in extras)]
    errores = []
    for indice in range(len(sesiones)):
        for otro in range(indice + 1, len(sesiones)):
            errores.extend(
                _errores_par_sesiones(sesiones[indice], sesiones[otro])
            )
    return errores


def _errores_sesiones_condicional(
    datos: dict[str, Any],
    extras: list[dict[str, Any]],
    errores_previos: list[str],
) -> list[str]:
    """Valida entre sesiones solo si no hay errores previos.

    Args:
        datos: Datos de la sesion principal.
        extras: Dias adicionales cargados.
        errores_previos: Errores detectados antes de esta validacion.

    Returns:
        list: Errores bloqueantes, o lista vacia si ya habia errores.
    """
    if errores_previos:
        return []
    return _errores_entre_sesiones(datos, extras)


PALABRAS_CAMPO_ASIGNACION = (
    ("dia adicional", ("dias_extra",)),
    ("dia", ("dia_semana",)),
    ("hora", ("hora_inicio", "hora_fin")),
    ("fecha", ("fecha_inicio", "fecha_fin")),
    ("asistente", ("cantidad_asistentes",)),
    ("aula", ("id_aula",)),
    ("docente", ("id_docente",)),
    ("auxiliar", ("id_auxiliar",)),
    ("periodo", ("idPeriodo",)),
    ("link", ("linkVirtual",)),
    ("modalidad", ("modalidad",)),
    ("frecuencia", ("frecuencia_semanas",)),
    ("cupo", ("cupo",)),
    ("equipamiento", ("equipamiento",)),
    ("evento", ("fecha_evento",)),
    ("tipo de uso", ("tipo_uso",)),
)


def _texto_sin_acentos(texto: str) -> str:
    """Normaliza un texto para buscar palabras clave sin tildes.

    Args:
        texto: Texto original.

    Returns:
        str: Texto en minusculas y sin acentos.
    """
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(caracter)
    ).lower()


def _errores_campos(
    errores: list[str],
) -> dict[str, str]:
    """Asocia los mensajes de error con los campos del formulario.

    Args:
        errores: Mensajes bloqueantes del formulario.

    Returns:
        dict: Primer mensaje asociado a cada campo.
    """
    campos: dict[str, str] = {}
    for mensaje in errores:
        texto = _texto_sin_acentos(mensaje)
        for palabra, nombres in PALABRAS_CAMPO_ASIGNACION:
            if palabra not in texto:
                continue
            for nombre in nombres:
                campos.setdefault(nombre, mensaje)
    return campos


def _formulario_dato_invalido(
    error: DatoInvalido,
    asignacion: Asignacion | None,
) -> ResponseReturnValue:
    """Repinta el formulario cuando un dato no se pudo interpretar.

    Args:
        error: Error de formato con mensaje para el usuario.
        asignacion: Asignacion en edicion, o ``None`` para alta.

    Returns:
        ResponseReturnValue: Formulario con el error y los valores enviados.
    """
    mensaje = str(error)
    contexto = _contexto_asignacion(
        Aula.query.order_by(Aula.nombre).all(),
        Equipamiento.query.order_by(Equipamiento.nombre).all(),
        Docente.query.order_by(Docente.nombre).all(),
        asignacion,
        [],
        valores=request.form,
        extras=_dias_extra_formulario(),
        errores=_errores_campos([mensaje]),
        resumen=[mensaje],
    )
    return render_template("scheduling/asignacion_form.html", **contexto)


def _crear_sesiones(
    datos: dict[str, Any],
    extras: list[dict[str, Any]],
    requerimientos: list[dict[str, Any]] | None,
) -> list[Asignacion]:
    """Crea la sesion principal y sus dias adicionales.

    Args:
        datos: Datos de la sesion principal.
        extras: Dias adicionales normalizados.
        requerimientos: Equipamientos requeridos.

    Returns:
        list: Asignaciones creadas.
    """
    creadas = [_crear_asignacion_sesion(datos, requerimientos)]
    for extra in extras:
        creadas.append(
            _crear_asignacion_sesion({**datos, **extra}, requerimientos)
        )
    return creadas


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
    if datos["modalidad"] == "hibrida" and not datos.get("dias_virtuales"):
        flash(
            "La clase híbrida no tiene días virtuales marcados. "
            "Indicá qué días se dictan a distancia.",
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
        return render_template("scheduling/asignacion_form.html", **contexto)
    try:
        datos = _datos_formulario_asignacion()
    except DatoInvalido as error:
        return _formulario_dato_invalido(error, None)
    extras, erroresExtras = _leer_dias_extra()
    requerimientos, errorEquipamiento = _leer_equipamientos_requeridos()
    errores = _errores_formulario_asignacion(datos, errorEquipamiento)
    errores.extend(erroresExtras)
    errores.extend(_errores_sesiones_condicional(datos, extras, errores))
    if errores:
        contexto = _contexto_asignacion(
            aulas,
            equipamientos,
            docentes,
            None,
            requerimientos,
            valores=request.form,
            extras=_dias_extra_formulario(),
            errores=_errores_campos(errores),
            resumen=errores,
        )
        return render_template("scheduling/asignacion_form.html", **contexto)
    erroresValidacion, advertencias = _validar_sesiones(
        datos, extras, requerimientos
    )
    if erroresValidacion:
        contexto = _contexto_asignacion(
            aulas,
            equipamientos,
            docentes,
            None,
            requerimientos,
            valores=request.form,
            extras=_dias_extra_formulario(),
            errores=_errores_campos(erroresValidacion),
            resumen=erroresValidacion,
        )
        return render_template("scheduling/asignacion_form.html", **contexto)
    creadas = _crear_sesiones(datos, extras, requerimientos)
    for creada in creadas:
        _actualizar_materia(
            creada, creada.materia_codigo, datos.get("idMateria")
        )
        _vincular_dictado(creada)
    db.session.commit()
    for advertencia in advertencias:
        flash(advertencia, "warning")
    if len(creadas) == 1:
        flash("Asignación creada correctamente.", "success")
    else:
        flash(
            f"{len(creadas)} sesiones creadas correctamente.",
            "success",
        )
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
        return render_template("scheduling/asignacion_form.html", **contexto)
    try:
        datos = _datos_formulario_asignacion()
    except DatoInvalido as error:
        return _formulario_dato_invalido(error, asig)
    datos["modalidad"] = request.form.get("modalidad") or _modalidad_actual(
        asig
    )
    extras, erroresExtras = _leer_dias_extra()
    requerimientos, errorEquipamiento = _leer_equipamientos_requeridos()
    errores = _errores_formulario_asignacion(datos, errorEquipamiento)
    errores.extend(erroresExtras)
    errores.extend(_errores_sesiones_condicional(datos, extras, errores))
    if errores:
        contexto = _contexto_asignacion(
            aulas,
            equipamientos,
            docentes,
            asig,
            requerimientos,
            valores=request.form,
            extras=_dias_extra_formulario(),
            errores=_errores_campos(errores),
            resumen=errores,
        )
        return render_template("scheduling/asignacion_form.html", **contexto)
    erroresValidacion, advertencias = _validar_sesiones(
        datos, extras, requerimientos, excluir_id=id
    )
    if erroresValidacion:
        contexto = _contexto_asignacion(
            aulas,
            equipamientos,
            docentes,
            asig,
            requerimientos,
            valores=request.form,
            extras=_dias_extra_formulario(),
            errores=_errores_campos(erroresValidacion),
            resumen=erroresValidacion,
        )
        return render_template("scheduling/asignacion_form.html", **contexto)
    for campo, valor in datos.items():
        setattr(asig, campo, valor)
    _actualizar_virtualizacion(asig, datos)
    _actualizar_materia(asig, datos["materia_codigo"], datos.get("idMateria"))
    _vincular_dictado(asig)
    _guardar_equipamientos_requeridos(id, requerimientos)
    for extra in extras:
        creada = _crear_asignacion_sesion({**datos, **extra}, requerimientos)
        _actualizar_materia(
            creada, creada.materia_codigo, datos.get("idMateria")
        )
        _vincular_dictado(creada)
    db.session.commit()
    for advertencia in advertencias:
        flash(advertencia, "warning")
    flash("Asignación actualizada.", "success")
    if extras:
        flash(
            f"Se agregaron {len(extras)} días adicionales a la cursada.",
            "success",
        )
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
