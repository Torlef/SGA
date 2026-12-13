"""Rutas de importacion de planillas Excel."""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import tempfile
import time
from typing import Any

from flask import flash, redirect, render_template, request, session, url_for
from flask.typing import ResponseReturnValue

from core.blueprint import bp
from core.constantes import (
    HORAS_RETENCION_IMPORTACIONES,
    LONGITUD_TOKEN_IMPORTACION,
    SEGUNDOS_POR_HORA,
)
from core.paths import get_data_path
from data.modelos import (
    DIAS_SEMANA,
    Carrera,
    db,
)
from data.respaldos import respaldar_antes_de_importar
from modulos.programacion.importacion_comisiones import (
    _aplicar_comision,
    _aplicar_overrides_importacion,
    _comisiones_importacion,
    _docente_por_nombre,
    _docentes_no_registrados,
    _link_presencial_override,
    _link_virtual_override,
    _modalidad_comision,
    _modalidad_override,
    _nombres_locaciones_importacion,
    _valor_override,
)
from modulos.programacion.importacion_confirmacion import (
    _asignacion_existente,
    _aula_comision,
    _aula_importacion,
    _carrera_importacion,
    _carrera_por_nombre,
    _carrera_seleccionada,
    _crear_asignacion_importacion,
    _crear_materia_importacion,
    _cupo_materia,
    _flashes_importacion,
    _importar_comisiones_materia,
    _importar_materias,
    _locacion_comision,
    _locacion_importacion,
    _mensaje_importacion,
    _obtener_periodo_importacion,
)
from modulos.programacion.importacion_conflictos import (
    _aula_de_comision,
    _comision_choca_con,
    _comision_conflicto,
    _comisiones_conflicto,
    _conflictos_aula_existente,
    _conflictos_docente_existente,
    _conflictos_entre_comisiones,
    _conflictos_par_comisiones,
    _conflictos_unicos,
    _detectar_conflictos_importacion,
    _misma_aula_comisiones,
    _periodo_importacion,
    _se_superponen_comisiones,
)
from modulos.programacion.parser_excel import parsear_excel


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
    session.pop("nombreArchivoImportacion", None)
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


def _codigos_duplicados_importacion(
    datos: dict[str, Any],
) -> list[dict[str, Any]]:
    """Lista codigos repetidos con nombres alternativos en el Excel.

    Args:
        datos: Datos parseados del Excel.

    Returns:
        list: Codigos con nombre conservado y nombres alternativos.
    """
    return [
        {
            "codigo": materia.get("codigoSiu"),
            "principal": materia.get("nombre"),
            "alternativos": materia.get("nombres_alternativos", []),
        }
        for materia in datos.get("materias", [])
        if materia.get("nombres_alternativos")
    ]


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
        "codigos_duplicados": _codigos_duplicados_importacion(datos),
        "sin_periodo": not datos.get("periodo"),
        "sin_carrera": not datos.get("carrera"),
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
    if isinstance(error, ValueError) and str(error).startswith(
        "Esta planilla es de docentes"
    ):
        return str(error)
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
    session["nombreArchivoImportacion"] = archivo.filename
    session["idCarreraSeleccionada"] = request.form.get("idCarrera") or None
    return render_template(
        "scheduling/importar_preview.html", **_contexto_preview(datos, carreras)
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
    if not datos.get("periodo"):
        flash(
            "El Excel no tiene período. Agregalo en la planilla o creá el "
            "período antes de confirmar la importación.",
            "error",
        )
        return render_template(
            "scheduling/importar_preview.html",
            **_contexto_preview(datos, carreras),
        )
    detalle = "Importación de " + session.get(
        "nombreArchivoImportacion", "planilla"
    )
    okRespaldo, rutaRespaldo = respaldar_antes_de_importar(detalle)
    if not okRespaldo:
        flash(
            "No se pudo crear el respaldo previo. La importación se canceló. "
            "Revisá el espacio en disco o si la base está bloqueada.",
            "error",
        )
        return render_template(
            "scheduling/importar_preview.html",
            **_contexto_preview(datos, carreras),
        )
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
    if rutaRespaldo:
        flash(
            f"Respaldo previo creado: {os.path.basename(rutaRespaldo)}.",
            "success",
        )
    _flashes_importacion(advertencias)
    return redirect(url_for("main.asignaciones"))


__all__ = [
    "respaldar_antes_de_importar",
    "_docente_por_nombre",
    "_modalidad_comision",
    "_comisiones_importacion",
    "_nombres_locaciones_importacion",
    "_docentes_no_registrados",
    "_valor_override",
    "_modalidad_override",
    "_link_virtual_override",
    "_link_presencial_override",
    "_aplicar_comision",
    "_aplicar_overrides_importacion",
    "_comision_conflicto",
    "_comisiones_conflicto",
    "_periodo_importacion",
    "_aula_de_comision",
    "_comision_choca_con",
    "_conflictos_aula_existente",
    "_conflictos_docente_existente",
    "_se_superponen_comisiones",
    "_misma_aula_comisiones",
    "_conflictos_par_comisiones",
    "_conflictos_entre_comisiones",
    "_conflictos_unicos",
    "_detectar_conflictos_importacion",
    "_directorio_importaciones",
    "_limpiar_importaciones_antiguas",
    "_guardar_datos_importacion",
    "_cargar_datos_importacion",
    "_borrar_datos_importacion",
    "_resumen_importacion",
    "_contexto_preview",
    "_mensaje_error_archivo",
    "_parsear_archivo_subido",
    "importar",
    "_carrera_por_nombre",
    "_carrera_seleccionada",
    "_carrera_importacion",
    "_obtener_periodo_importacion",
    "_cupo_materia",
    "_crear_materia_importacion",
    "_locacion_importacion",
    "_aula_importacion",
    "_locacion_comision",
    "_aula_comision",
    "_asignacion_existente",
    "_crear_asignacion_importacion",
    "_importar_comisiones_materia",
    "_importar_materias",
    "_mensaje_importacion",
    "_flashes_importacion",
    "confirmar_importacion",
]
