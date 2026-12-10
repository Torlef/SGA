"""Rutas de importacion de planillas Excel."""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import tempfile
import time
from datetime import date
from typing import Any

from flask import flash, redirect, render_template, request, session, url_for
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.colores import color_para_codigo as _color_para_codigo
from core.constantes import (
    CAPACIDAD_AULA_PREDETERMINADA,
    CUPO_MAXIMO,
    CUPO_PREDETERMINADO,
    HORAS_RETENCION_IMPORTACIONES,
    LONGITUD_TOKEN_IMPORTACION,
    MODALIDADES_VALIDAS,
    SEGUNDOS_POR_HORA,
)
from core.paths import get_data_path
from core.utilidades import _link_virtual_valido
from data.modelos import (
    DIAS_SEMANA,
    Asignacion,
    Aula,
    Carrera,
    Docente,
    Locacion,
    Materia,
    Periodo,
    db,
)
from modulos.academico.academia import _carrera_sin_asignar, _materia_por_siu
from modulos.academico.periodos import _fechas_cuatrimestre, _fechas_periodo
from modulos.espacios.horarios import agregar_horarios_default
from modulos.programacion.logica import codigo_asignacion, ocupa_aula
from modulos.programacion.parser_excel import parsear_excel
from modulos.programacion.utilidades import _horas_superpuestas


def _docente_por_nombre(
    nombre: str | None, legajo: str | None = None
) -> Docente | None:
    """Busca un docente registrado por legajo o por nombre.

    Args:
        nombre: Nombre del docente proveniente del Excel.
        legajo: Legajo opcional proveniente del Excel.

    Returns:
        Docente | None: El docente encontrado o None.
    """
    if legajo:
        porLegajo = Docente.query.filter(
            db.func.lower(Docente.legajo) == legajo.strip().lower()
        ).first()
        if porLegajo:
            return porLegajo
    if not nombre:
        return None
    return Docente.query.filter(
        db.func.lower(Docente.nombre) == nombre.strip().lower()
    ).first()


def _modalidad_comision(comision: dict[str, Any]) -> str:
    """Retorna la modalidad valida de una comision parseada.

    Args:
        comision: Comision parseada del Excel.

    Returns:
        str: Modalidad valida de la comision.
    """
    modalidad = comision.get("modalidad")
    if modalidad in MODALIDADES_VALIDAS:
        return modalidad
    return "virtual" if comision.get("esVirtual") else "presencial"


def _comisiones_importacion(datos: dict[str, Any]) -> list[dict[str, Any]]:
    """Aplana las comisiones parseadas para la previsualizacion.

    Args:
        datos: Diccionario parseado por `parsear_excel`.

    Returns:
        list[dict[str, Any]]: Comisiones listas para el preview.
    """
    comisiones = []
    for materia in datos.get("materias", []):
        for comision in materia.get("comisiones", []):
            comisiones.append(
                {
                    "indice": comision.get("indice"),
                    "codigo": materia.get("codigoSiu") or "Sin codigo",
                    "materia": materia.get("nombre") or "",
                    "regimen": materia.get("regimen") or "",
                    "dia": comision.get("dia"),
                    "horaInicio": comision.get("horaInicio"),
                    "horaFin": comision.get("horaFin"),
                    "locacion": comision.get("locacion"),
                    "aula": comision.get("aula"),
                    "docente": comision.get("docente"),
                    "legajo": comision.get("legajo"),
                    "cupo": comision.get("cupo"),
                    "modalidad": _modalidad_comision(comision),
                    "linkVirtual": comision.get("linkVirtual"),
                }
            )
    return comisiones


def _nombres_locaciones_importacion(
    comisiones: list[dict[str, Any]],
) -> list[str]:
    """Lista las locaciones existentes y las nuevas de la planilla.

    Args:
        comisiones: Comisiones parseadas del Excel.

    Returns:
        list[str]: Nombres de locaciones ordenados.
    """
    nombres = [
        locacion.nombre
        for locacion in Locacion.query.order_by(Locacion.nombre).all()
    ]
    for comision in comisiones:
        nombre = comision.get("locacion")
        if nombre and nombre not in nombres:
            nombres.append(nombre)
    return sorted(nombres)


def _docentes_no_registrados(comisiones: list[dict[str, Any]]) -> list[str]:
    """Lista los docentes de la planilla que no estan registrados.

    Args:
        comisiones: Comisiones parseadas del Excel.

    Returns:
        list[str]: Nombres de docentes faltantes.
    """
    faltantes = []
    for comision in comisiones:
        nombre = (comision.get("docente") or "").strip()
        if not nombre or nombre in faltantes:
            continue
        if not _docente_por_nombre(nombre, comision.get("legajo")):
            faltantes.append(nombre)
    return faltantes


def _valor_override(indice: Any, campo: str, actual: Any) -> Any:
    """Lee un override del formulario o conserva el valor parseado.

    Args:
        indice: Indice de la comision en el preview.
        campo: Prefijo del campo del formulario.
        actual: Valor actual de la comision.

    Returns:
        Any: Valor del formulario o el actual si no se envio.
    """
    valor = request.form.get(f"{campo}_{indice}")
    if valor is None:
        return actual
    return valor.strip() or None


def _modalidad_override(comision: dict[str, Any]) -> str:
    """Obtiene la modalidad elegida para una comision.

    Args:
        comision: Comision parseada del Excel.

    Returns:
        str: Modalidad valida elegida o la detectada por el parser.
    """
    indice = comision.get("indice")
    modalidad = (request.form.get(f"modalidad_{indice}") or "").strip()
    if modalidad in MODALIDADES_VALIDAS:
        return modalidad
    return _modalidad_comision(comision)


def _link_virtual_override(
    link: str | None,
    advertencias: dict[str, int],
) -> str | None:
    """Valida el link de una comision virtual.

    Args:
        link: Link virtual elegido.
        advertencias: Contadores a incrementar.

    Returns:
        str | None: Link valido, o ``None`` si falta o es invalido.
    """
    if not link:
        advertencias["sin_link"] += 1
        return None
    if _link_virtual_valido(link):
        return link
    advertencias["link_invalido"] += 1
    return None


def _link_presencial_override(
    comision: dict[str, Any],
    locacion: str | None,
    link: str | None,
    advertencias: dict[str, int],
) -> str | None:
    """Ajusta la locacion y el link de una comision presencial.

    Args:
        comision: Comision a modificar.
        locacion: Locacion elegida.
        link: Link virtual elegido.
        advertencias: Contadores a incrementar.

    Returns:
        str | None: Link definitivo.
    """
    if not locacion:
        comision["aula"] = None
        advertencias["sin_locacion"] += 1
        return link
    if link and not _link_virtual_valido(link):
        advertencias["link_invalido"] += 1
        return None
    return link


def _aplicar_comision(
    comision: dict[str, Any],
    advertencias: dict[str, int],
) -> None:
    """Aplica los overrides del preview a una comision.

    Args:
        comision: Comision a modificar en memoria.
        advertencias: Contadores a incrementar.
    """
    indice = comision.get("indice")
    modalidad = _modalidad_override(comision)
    locacion = _valor_override(indice, "locacion", comision.get("locacion"))
    link = _valor_override(indice, "link", comision.get("linkVirtual"))
    if modalidad == "virtual":
        comision["aula"] = None
        locacion = None
        link = _link_virtual_override(link, advertencias)
    else:
        link = _link_presencial_override(comision, locacion, link, advertencias)
    comision["modalidad"] = modalidad
    comision["locacion"] = locacion
    comision["linkVirtual"] = link
    comision["esVirtual"] = modalidad == "virtual"


def _aplicar_overrides_importacion(datos: dict[str, Any]) -> dict[str, int]:
    """Aplica modalidad, locacion y link elegidos en el preview.

    Args:
        datos: Diccionario parseado que se modifica en memoria.

    Returns:
        dict: Contadores de advertencias para informar al usuario.
    """
    advertencias = {"sin_link": 0, "link_invalido": 0, "sin_locacion": 0}
    for materia in datos.get("materias", []):
        for comision in materia.get("comisiones", []):
            _aplicar_comision(comision, advertencias)
    return advertencias


def _comision_conflicto(
    materia: dict[str, Any],
    comision: dict[str, Any],
) -> dict[str, Any]:
    """Resume una comision para detectar conflictos de importacion.

    Args:
        materia: Materia parseada del Excel.
        comision: Comision de la materia.

    Returns:
        dict: Datos minimos de la comision.
    """
    return {
        "codigo": materia.get("codigoSiu") or "Sin código",
        "nombre": materia.get("nombre") or "",
        "dia": comision.get("dia"),
        "inicio": comision.get("horaInicio"),
        "fin": comision.get("horaFin"),
        "locacion": comision.get("locacion"),
        "aula": comision.get("aula"),
        "docente": (comision.get("docente") or "").strip(),
        "legajo": comision.get("legajo"),
        "modalidad": _modalidad_comision(comision),
    }


def _comisiones_conflicto(
    datos: dict[str, Any],
) -> list[dict[str, Any]]:
    """Extrae las comisiones que se comparan al importar.

    Args:
        datos: Diccionario parseado por ``parsear_excel``.

    Returns:
        list: Comisiones resumidas para detectar choques.
    """
    comisiones = []
    for materia in datos.get("materias", []):
        for comision in materia.get("comisiones", []):
            comisiones.append(_comision_conflicto(materia, comision))
    return comisiones


def _periodo_importacion(datos: dict[str, Any]) -> Periodo | None:
    """Obtiene el periodo existente que coincide con la planilla.

    Args:
        datos: Diccionario parseado por ``parsear_excel``.

    Returns:
        Periodo | None: Periodo encontrado, o ``None`` si no hay datos.
    """
    if not datos.get("periodo"):
        return None
    return Periodo.query.filter_by(nombre=datos["periodo"]["nombre"]).first()


def _aula_de_comision(comision: dict[str, Any]) -> Aula | None:
    """Busca el aula fisica asociada a una comision.

    Args:
        comision: Comision resumida del Excel.

    Returns:
        Aula | None: Aula encontrada, o ``None`` si no existe.
    """
    locacion = None
    if comision["locacion"]:
        locacion = Locacion.query.filter_by(nombre=comision["locacion"]).first()
    if locacion and comision["aula"]:
        return Aula.query.filter_by(
            nombre=comision["aula"],
            id_locacion=locacion.id_locacion,
        ).first()
    return None


def _comision_choca_con(
    comision: dict[str, Any],
    asignacion: Asignacion,
    campo: str,
    valor: int,
) -> bool:
    """Indica si una comision choca con una asignacion en dia y horario.

    Args:
        comision: Comision resumida del Excel.
        asignacion: Asignacion existente.
        campo: Campo de la asignacion que se compara (aula o docente).
        valor: Valor esperado para ese campo.

    Returns:
        bool: ``True`` si comparten el campo, dia y horario.
    """
    return (
        getattr(asignacion, campo) == valor
        and asignacion.dia_semana == comision["dia"]
        and _horas_superpuestas(
            comision["inicio"],
            comision["fin"],
            asignacion.hora_inicio,
            asignacion.hora_fin,
        )
    )


def _conflictos_aula_existente(
    comision: dict[str, Any],
    existentes: list[Asignacion],
) -> list[str]:
    """Detecta choques de una comision con aulas ya ocupadas.

    Args:
        comision: Comision resumida del Excel.
        existentes: Asignaciones del mismo periodo.

    Returns:
        list: Mensajes de conflicto de aula.
    """
    if not ocupa_aula(comision["modalidad"]):
        return []
    aula = _aula_de_comision(comision)
    if not aula:
        return []
    mensajes = []
    for asignacion in existentes:
        if not _comision_choca_con(
            comision, asignacion, "id_aula", aula.id_aula
        ):
            continue
        mensajes.append(
            f"'{comision['codigo']}' choca con la asignación "
            f"existente '{codigo_asignacion(asignacion)}' en {aula.nombre} "
            f"el día {comision['dia']} "
            f"({comision['inicio']}-{comision['fin']})."
        )
    return mensajes


def _conflictos_docente_existente(
    comision: dict[str, Any],
    existentes: list[Asignacion],
) -> list[str]:
    """Detecta choques de una comision con clases del docente.

    Args:
        comision: Comision resumida del Excel.
        existentes: Asignaciones del mismo periodo.

    Returns:
        list: Mensajes de conflicto de docente.
    """
    docente = _docente_por_nombre(comision["docente"], comision.get("legajo"))
    if not docente:
        return []
    mensajes = []
    for asignacion in existentes:
        if not _comision_choca_con(
            comision, asignacion, "id_docente", docente.id_docente
        ):
            continue
        mensajes.append(
            f"'{comision['codigo']}' choca con el docente "
            f"{docente.nombre} que ya tiene "
            f"'{codigo_asignacion(asignacion)}' "
            f"el día {comision['dia']}."
        )
    return mensajes


def _se_superponen_comisiones(
    comision_a: dict[str, Any],
    comision_b: dict[str, Any],
) -> bool:
    """Indica si dos comisiones comparten dia y horario.

    Args:
        comision_a: Primera comision.
        comision_b: Segunda comision.

    Returns:
        bool: ``True`` si se superponen.
    """
    if comision_a["dia"] != comision_b["dia"]:
        return False
    return _horas_superpuestas(
        comision_a["inicio"],
        comision_a["fin"],
        comision_b["inicio"],
        comision_b["fin"],
    )


def _misma_aula_comisiones(
    comision_a: dict[str, Any],
    comision_b: dict[str, Any],
) -> bool:
    """Indica si dos comisiones presenciales comparten locacion y aula.

    Args:
        comision_a: Primera comision.
        comision_b: Segunda comision.

    Returns:
        bool: ``True`` si ocupan la misma aula fisica.
    """
    return (
        ocupa_aula(comision_a["modalidad"])
        and ocupa_aula(comision_b["modalidad"])
        and comision_a["locacion"] == comision_b["locacion"]
        and comision_a["aula"] == comision_b["aula"]
    )


def _conflictos_par_comisiones(
    comision_a: dict[str, Any],
    comision_b: dict[str, Any],
) -> list[str]:
    """Detecta choques entre dos comisiones de la planilla.

    Args:
        comision_a: Primera comision.
        comision_b: Segunda comision.

    Returns:
        list: Mensajes de conflicto entre ambas.
    """
    if not _se_superponen_comisiones(comision_a, comision_b):
        return []
    mensajes = []
    if _misma_aula_comisiones(comision_a, comision_b):
        mensajes.append(
            f"'{comision_a['codigo']}' y '{comision_b['codigo']}' "
            f"se superponen en {comision_a['aula']} "
            f"el día {comision_a['dia']}."
        )
    if (
        comision_a["docente"]
        and comision_a["docente"].lower() == comision_b["docente"].lower()
    ):
        mensajes.append(
            f"El docente {comision_a['docente']} tiene "
            f"'{comision_a['codigo']}' y '{comision_b['codigo']}' "
            f"superpuestas el día {comision_a['dia']}."
        )
    return mensajes


def _conflictos_entre_comisiones(
    comisiones: list[dict[str, Any]],
) -> list[str]:
    """Detecta choques entre todas las comisiones de la planilla.

    Args:
        comisiones: Comisiones resumidas del Excel.

    Returns:
        list: Mensajes de conflicto entre comisiones.
    """
    mensajes = []
    for indice, comisionA in enumerate(comisiones):
        for comisionB in comisiones[indice + 1 :]:
            mensajes.extend(_conflictos_par_comisiones(comisionA, comisionB))
    return mensajes


def _conflictos_unicos(mensajes: list[str]) -> list[dict[str, str]]:
    """Elimina mensajes repetidos conservando el orden.

    Args:
        mensajes: Mensajes de conflicto.

    Returns:
        list: Conflictos con una clave ``"mensaje"``.
    """
    vistos = set()
    conflictos = []
    for mensaje in mensajes:
        if mensaje in vistos:
            continue
        vistos.add(mensaje)
        conflictos.append({"mensaje": mensaje})
    return conflictos


def _detectar_conflictos_importacion(
    datos: dict[str, Any],
) -> list[dict[str, str]]:
    """Detecta choques entre la planilla y las asignaciones existentes.

    Args:
        datos: Diccionario parseado por ``parsear_excel``.

    Returns:
        list: Conflictos con una clave ``"mensaje"``.
    """
    periodo = _periodo_importacion(datos)
    existentes = (
        Asignacion.query.filter_by(idPeriodo=periodo.idPeriodo).all()
        if periodo
        else []
    )
    comisiones = _comisiones_conflicto(datos)
    mensajes = []
    for comision in comisiones:
        mensajes.extend(_conflictos_aula_existente(comision, existentes))
        mensajes.extend(_conflictos_docente_existente(comision, existentes))
    mensajes.extend(_conflictos_entre_comisiones(comisiones))
    return _conflictos_unicos(mensajes)


def _directorio_importaciones() -> str:
    """Retorna el directorio donde se guardan las importaciones parseadas.

    Returns:
        str: Ruta absoluta del directorio de importaciones.
    """
    ruta = os.path.join(get_data_path(), "importaciones")
    os.makedirs(ruta, exist_ok=True)
    return ruta


def _limpiar_importaciones_antiguas(
    horas: int = HORAS_RETENCION_IMPORTACIONES,
) -> None:
    """Elimina archivos de importacion temporal mas viejos que horas.

    Args:
        horas: Cantidad de horas de retencion.
    """
    ruta = _directorio_importaciones()
    limite = time.time() - horas * SEGUNDOS_POR_HORA
    for nombre in os.listdir(ruta):
        if not (nombre.startswith("import_") and nombre.endswith(".json")):
            continue
        camino = os.path.join(ruta, nombre)
        try:
            if os.path.getmtime(camino) < limite:
                os.remove(camino)
        except OSError:
            pass


def _guardar_datos_importacion(datos: dict[str, Any]) -> None:
    """Guarda el Excel parseado en un archivo del servidor.

    La cookie de sesion solo conserva el nombre del archivo, no el JSON
    completo, para no superar el limite de ~4 KB.

    Args:
        datos: Diccionario parseado del Excel.
    """
    _limpiar_importaciones_antiguas()
    nombre = f"import_{secrets.token_urlsafe(LONGITUD_TOKEN_IMPORTACION)}.json"
    ruta = os.path.join(_directorio_importaciones(), nombre)
    with open(ruta, "w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, default=str)
    session["datosImportacionArchivo"] = nombre
    session.pop("datosImportacion", None)


def _cargar_datos_importacion() -> dict[str, Any] | None:
    """Lee el Excel parseado desde el archivo temporal del servidor.

    Returns:
        dict | None: Datos parseados, o None si no hay archivo.
    """
    nombre = session.get("datosImportacionArchivo")
    if not nombre:
        return None
    nombre = os.path.basename(nombre)
    ruta = os.path.join(_directorio_importaciones(), nombre)
    if not os.path.exists(ruta):
        return None
    with open(ruta, encoding="utf-8") as archivo:
        return json.load(archivo)


def _borrar_datos_importacion() -> None:
    """Elimina el archivo de importacion y su referencia en sesion."""
    nombre = session.pop("datosImportacionArchivo", None)
    if not nombre:
        return
    ruta = os.path.join(_directorio_importaciones(), os.path.basename(nombre))
    with contextlib.suppress(OSError):
        os.remove(ruta)


def _resumen_importacion(
    comisiones: list[dict[str, Any]],
) -> dict[str, int]:
    """Cuenta las comisiones por modalidad y faltantes.

    Args:
        comisiones: Comisiones parseadas del Excel.

    Returns:
        dict: Totales de virtuales, hibridas, sin locacion y sin link.
    """
    return {
        "virtuales": sum(1 for c in comisiones if c["modalidad"] == "virtual"),
        "hibridas": sum(1 for c in comisiones if c["modalidad"] == "hibrida"),
        "sin_locacion": sum(
            1
            for c in comisiones
            if c["modalidad"] != "virtual" and (not c["locacion"])
        ),
        "sin_link": sum(
            1
            for c in comisiones
            if c["modalidad"] == "virtual" and (not c["linkVirtual"])
        ),
    }


def _contexto_preview(
    datos: dict[str, Any],
    carreras: list[Carrera],
) -> dict[str, Any]:
    """Arma el contexto de la previsualizacion de importacion.

    Args:
        datos: Datos parseados del Excel.
        carreras: Carreras disponibles para seleccionar.

    Returns:
        dict: Variables que espera ``importar_preview.html``.
    """
    comisiones = _comisiones_importacion(datos)
    resumen = _resumen_importacion(comisiones)
    return {
        "datos": datos,
        "comisiones": comisiones,
        "locaciones": _nombres_locaciones_importacion(comisiones),
        "dias": DIAS_SEMANA,
        "carreras": carreras,
        "totalComisiones": len(comisiones),
        "virtuales": resumen["virtuales"],
        "hibridas": resumen["hibridas"],
        "sin_locacion": resumen["sin_locacion"],
        "sin_link": resumen["sin_link"],
        "docentes_faltantes": _docentes_no_registrados(comisiones),
        "conflictos": _detectar_conflictos_importacion(datos),
    }


def _mensaje_error_archivo(error: Exception) -> str:
    """Devuelve un mensaje claro para errores al leer el Excel.

    Args:
        error: Excepcion capturada durante la carga o el parseo.

    Returns:
        str: Mensaje para el usuario.
    """
    if isinstance(error, PermissionError) or (
        isinstance(error, OSError)
        and getattr(error, "winerror", None) in (32, 33)
    ):
        return (
            "No se pudo leer el archivo porque está abierto en Excel o "
            "bloqueado por otro programa. Cerralo y volvé a intentar."
        )
    return f"Error al parsear el Excel: {error}"


def _parsear_archivo_subido(archivo: Any) -> dict[str, Any]:
    """Guarda un archivo subido, lo parsea y lo elimina.

    Args:
        archivo: Archivo de ``request.files``.

    Returns:
        dict: Datos parseados del Excel.
    """
    descriptor, rutaTemporal = tempfile.mkstemp(suffix=".xlsx")
    os.close(descriptor)
    archivo.save(rutaTemporal)
    try:
        return parsear_excel(rutaTemporal)
    finally:
        if os.path.exists(rutaTemporal):
            os.remove(rutaTemporal)


@bp.route("/importar", methods=["GET", "POST"])
def importar() -> ResponseReturnValue:
    """Maneja la carga y parseo de archivos Excel.

    GET: Muestra el formulario de upload.
    POST: Parsea el archivo y muestra la previsualizacion.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    carreras = Carrera.query.order_by(Carrera.nombre).all()
    if request.method != "POST":
        return render_template("scheduling/importar.html", carreras=carreras)
    archivo = request.files.get("archivo")
    if not archivo or archivo.filename == "":
        flash("Debes seleccionar un archivo.", "error")
        return redirect(url_for("main.importar"))
    if not archivo.filename.lower().endswith(".xlsx"):
        flash("El archivo debe ser formato .xlsx", "error")
        return redirect(url_for("main.importar"))
    try:
        datos = _parsear_archivo_subido(archivo)
    except Exception as error:
        flash(_mensaje_error_archivo(error), "error")
        return redirect(url_for("main.importar"))
    _guardar_datos_importacion(datos)
    session["idCarreraSeleccionada"] = request.form.get("idCarrera") or None
    return render_template(
        "scheduling/importar_preview.html", **_contexto_preview(datos, carreras)
    )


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
        db.session.add(
            _crear_asignacion_importacion(
                materia_data,
                comisionData,
                materia,
                periodo,
                aula,
                docente,
                carrera,
            )
        )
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
    }
    for materiaData in datos["materias"]:
        materia, creada = _crear_materia_importacion(materiaData, carrera)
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


@bp.route("/importar/confirmar", methods=["POST"])
def confirmar_importacion() -> ResponseReturnValue:
    """Confirma la importacion y crea los registros en la base de datos.

    Crea Carrera, Periodo, Locaciones, Aulas, Materias y Asignaciones
    segun los datos parseados del Excel. No borra datos existentes.

    Returns:
        ResponseReturnValue: Respuesta HTTP de la vista.
    """
    datos = _cargar_datos_importacion()
    if not datos:
        flash(
            "No hay datos de importación guardados. Volvé a subir el archivo.",
            "error",
        )
        return redirect(url_for("main.importar"))
    carreras = Carrera.query.order_by(Carrera.nombre).all()
    if request.form.get(
        "bloquear_conflictos"
    ) == "si" and _detectar_conflictos_importacion(datos):
        flash(
            "La importación se bloqueó porque hay conflictos de aula o "
            "docente. Resolvelos o desmarcá el bloqueo para importar igual.",
            "error",
        )
        return render_template(
            "scheduling/importar_preview.html",
            bloqueo_solicitado=True,
            **_contexto_preview(datos, carreras),
        )
    advertencias = _aplicar_overrides_importacion(datos)
    carrera = _carrera_importacion(datos)
    if not carrera:
        flash(
            "No se pudo determinar la carrera. Seleccionala o revisa el Excel.",
            "error",
        )
        return redirect(url_for("main.importar"))
    periodo = _obtener_periodo_importacion(datos)
    totales = _importar_materias(datos, carrera, periodo)
    db.session.commit()
    session.pop("datosImportacion", None)
    session.pop("idCarreraSeleccionada", None)
    _borrar_datos_importacion()
    flash(_mensaje_importacion(totales), "success")
    _flashes_importacion(advertencias)
    return redirect(url_for("main.asignaciones"))
