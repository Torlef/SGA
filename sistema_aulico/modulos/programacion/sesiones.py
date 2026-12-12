"""Sesiones multiples de asignaciones."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from flask import flash, redirect, render_template, request, url_for
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.constantes import CUPO_MAXIMO, MAXIMO_SESIONES, TIPOS_USO_VALIDOS
from core.utilidades import (
    DatoInvalido,
    _entero_formulario,
    _entero_opcional,
    _texto_opcional,
    normalizar_hora,
)
from data.modelos import Asignacion, Aula, Docente, Periodo, db
from modulos.academico.academia import _materia_por_siu
from modulos.academico.dictados import _vincular_dictado
from modulos.programacion.logica import (
    horarios_se_superponen,
    ocupa_aula,
)
from modulos.programacion.validacion import (
    _actualizar_materia,
    _contexto_asignacion,
    _ejecutar_validacion,
    _errores_formulario_asignacion,
    _nombre_docente_seleccionado,
)


def _datos_comunes_sesiones() -> dict[str, Any]:
    """Lee los datos compartidos por todas las sesiones.

    Returns:
        dict: Datos comunes para crear varias asignaciones.
    """
    asistentes = request.form.get("cantidad_asistentes", "").strip()
    promociona = _texto_opcional("promociona")
    tipoUso = request.form.get("tipo_uso", "")
    datos = {
        "tipo_uso": tipoUso,
        "materia_codigo": _texto_opcional("materia_codigo"),
        "idMateria": _entero_opcional(request.form.get("idMateria")),
        "evento_codigo": _texto_opcional("evento_codigo"),
        "docente_responsable": _nombre_docente_seleccionado(
            "id_docente", _texto_opcional("docente_responsable")
        ),
        "id_docente": _entero_formulario("id_docente"),
        "idPeriodo": _entero_formulario("idPeriodo"),
        "cantidad_asistentes": int(asistentes) if asistentes.isdigit() else 0,
        "prioridad_secretaria": "prioridad_secretaria" in request.form,
        "cupo": _entero_opcional(request.form.get("cupo")),
        "auxiliar": _nombre_docente_seleccionado(
            "id_auxiliar", _texto_opcional("auxiliar")
        ),
        "promociona": promociona,
        "nota": _texto_opcional("nota") if promociona == "SI" else None,
        "tipoComision": _texto_opcional("tipoComision"),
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
        "hora_inicio": normalizar_hora(inicio) or inicio.strip(),
        "hora_fin": normalizar_hora(fin) or fin.strip(),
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
        _actualizar_materia(
            asignacion, datos["materia_codigo"], datos.get("idMateria")
        )
        _vincular_dictado(asignacion)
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
            "scheduling/asignaciones_multiple.html", sesiones=[], **contexto
        )
    try:
        comunes = _datos_comunes_sesiones()
    except DatoInvalido as error:
        flash(str(error), "error")
        contexto["valores"] = request.form
        return render_template(
            "scheduling/asignaciones_multiple.html",
            sesiones=[],
            **contexto,
        )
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
        contexto["valores"] = request.form
        return render_template(
            "scheduling/asignaciones_multiple.html",
            sesiones=sesiones,
            **contexto,
        )
    _crear_asignaciones_sesiones(datosSesiones)
    flash(
        f"{len(datosSesiones)} sesiones creadas correctamente.",
        "success",
    )
    return redirect(url_for("main.asignaciones"))
