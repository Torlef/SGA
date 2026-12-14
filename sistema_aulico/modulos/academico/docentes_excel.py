"""Planilla Excel para crear y modificar docentes en lote."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, TypeVar

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment
from sqlalchemy import func

from core.utilidades import normalizar_texto
from data.modelos import Carrera, Docente, Materia, db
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

T = TypeVar("T")

HEADERS: list[str] = [
    "Nombre",
    "Legajo",
    "Email",
    "Telefono",
    "Activo",
    "Observaciones",
    "Carreras",
    "Materias",
]

ANCHO_COLUMNA_DOCENTES = 22


def _escribir_encabezados(hoja: Any) -> None:
    """Escribe los encabezados y ajusta el ancho de las columnas.

    Args:
        hoja: Hoja de openpyxl donde se escribe.
    """
    for columna, header in enumerate(HEADERS, 1):
        celda = hoja.cell(row=1, column=columna, value=header)
        hoja.column_dimensions[celda.column_letter].width = (
            ANCHO_COLUMNA_DOCENTES
        )


def _valores_docente(docente: Docente) -> list[str]:
    """Arma los valores exportables de un docente.

    Args:
        docente: Docente a exportar.

    Returns:
        list: Valores de la fila en el orden de ``HEADERS``.
    """
    return [
        docente.nombre,
        docente.legajo or "",
        docente.email or "",
        docente.telefono or "",
        "SI" if docente.activo else "NO",
        docente.observaciones or "",
        "; ".join(carrera.nombre for carrera in docente.carreras),
        "; ".join(
            materia.codigoSiu or materia.nombre for materia in docente.materias
        ),
    ]


def generar_planilla_docentes(
    docentes: Iterable[Docente] | None = None,
) -> Workbook:
    """Genera una planilla con los docentes actuales o vacia.

    Args:
        docentes: Docentes a exportar. Si es ``None``, solo encabezados.

    Returns:
        Workbook: Libro de openpyxl listo para guardar.
    """
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Docentes"
    _escribir_encabezados(hoja)
    for fila, docente in enumerate(docentes or [], 2):
        for columna, valor in enumerate(_valores_docente(docente), 1):
            celda = hoja.cell(row=fila, column=columna, value=valor)
            if len(str(valor or "")) > ANCHO_COLUMNA_DOCENTES:
                celda.alignment = Alignment(wrap_text=True, vertical="top")
    return libro


def _valor(valor: object) -> str | None:
    """Convierte el valor de una celda en texto limpio.

    Args:
        valor: Valor leido de la planilla.

    Returns:
        str | None: Texto sin espacios extremos, o ``None`` si esta vacio.
    """
    if valor is None:
        return None
    texto = str(valor).strip()
    return texto or None


def _activo(valor: object) -> bool:
    """Interpreta la columna ``Activo`` de la planilla.

    Args:
        valor: Valor leido de la planilla.

    Returns:
        bool: ``True`` salvo que el valor indique inactividad.
    """
    normalizado = normalizar_texto(valor)
    return normalizado not in ("no", "false", "0", "inactivo", "inactiva")


def _buscar_carrera(nombre: object) -> Carrera | None:
    """Busca una carrera por nombre o codigo.

    Args:
        nombre: Nombre o codigo a buscar.

    Returns:
        Carrera | None: Carrera encontrada, o ``None`` si no existe.
    """
    objetivo = normalizar_texto(nombre)
    if not objetivo:
        return None
    for carrera in Carrera.query.all():
        if normalizar_texto(carrera.nombre) == objetivo:
            return carrera
        if carrera.codigo and normalizar_texto(carrera.codigo) == objetivo:
            return carrera
    return None


def _materia_por_texto(texto: object) -> Materia | None:
    """Busca una materia por codigo SIU o nombre.

    Args:
        texto: Codigo o nombre a buscar.

    Returns:
        Materia | None: Materia encontrada, o ``None`` si no existe.
    """
    objetivo = normalizar_texto(texto)
    if not objetivo:
        return None
    for materia in Materia.query.all():
        codigo = normalizar_texto(materia.codigoSiu)
        if materia.codigoSiu and codigo == objetivo:
            return materia
        if normalizar_texto(materia.nombre) == objetivo:
            return materia
    return None


def _resolver_lista(
    texto: str | None,
    buscador: Callable[[str], T | None],
) -> tuple[list[T], list[str]]:
    """Resuelve una lista separada por punto y coma.

    Args:
        texto: Cadena con nombres separados por ``;``.
        buscador: Funcion que convierte un nombre en un objeto.

    Returns:
        tuple: Objetos encontrados y nombres que no se pudieron resolver.
    """
    encontrados: list[T] = []
    faltantes: list[str] = []
    for parte in (texto or "").split(";"):
        nombre = parte.strip()
        if not nombre:
            continue
        encontrado = buscador(nombre)
        if encontrado:
            encontrados.append(encontrado)
        else:
            faltantes.append(nombre)
    return encontrados, faltantes


def _docente_por_legajo(
    nombre: str | None,
    legajo: str | None,
) -> tuple[Docente | None, str | None]:
    """Busca un docente por legajo o nombre.

    El legajo manda: si el nombre del archivo pertenece a otro docente
    distinto, se informa el conflicto para no pisar datos.

    Args:
        nombre: Nombre completo del docente.
        legajo: Legajo del docente, si la planilla lo trae.

    Returns:
        tuple: Docente encontrado y mensaje de error. Ambos pueden ser
            ``None``.
    """
    porNombre = None
    if nombre:
        porNombre = Docente.query.filter(
            func.lower(Docente.nombre) == nombre.lower()
        ).first()

    if legajo:
        porLegajo = Docente.query.filter(
            func.lower(Docente.legajo) == legajo.lower()
        ).first()
        if porLegajo:
            if porNombre and porNombre.id_docente != porLegajo.id_docente:
                return None, (
                    f"El legajo '{legajo}' pertenece a "
                    f"'{porLegajo.nombre}', pero '{nombre}' ya existe "
                    "como otro docente."
                )
            return porLegajo, None

    if not porNombre:
        return None, None

    if (
        legajo
        and porNombre.legajo
        and porNombre.legajo.lower() != legajo.lower()
    ):
        legajoActual = porNombre.legajo
        return None, (f"'{nombre}' ya existe con el legajo '{legajoActual}'.")
    return porNombre, None


def _indices_columnas(filas: list[tuple[Any, ...]]) -> dict[str, int]:
    """Indexa las columnas de la planilla por encabezado.

    Args:
        filas: Filas de la planilla, incluida la de encabezados.

    Returns:
        dict: Posicion de cada encabezado normalizado.
    """
    encabezados = [normalizar_texto(valor) for valor in filas[0]]
    return {header: posicion for posicion, header in enumerate(encabezados)}


def _leer_columna(
    fila: tuple[Any, ...],
    indices: dict[str, int],
    nombre: str,
) -> Any:
    """Lee una columna por nombre de encabezado.

    Args:
        fila: Fila de celdas de la planilla.
        indices: Posiciones de los encabezados.
        nombre: Encabezado de la columna a leer.

    Returns:
        Any: Valor de la celda, o ``None`` si la columna no existe.
    """
    posicion = indices.get(normalizar_texto(nombre))
    if posicion is None or posicion >= len(fila):
        return None
    return fila[posicion]


def _datos_fila_docente(
    fila: tuple[Any, ...],
    indices: dict[str, int],
) -> dict[str, Any]:
    """Extrae los datos de un docente desde una fila.

    Args:
        fila: Fila de celdas de la planilla.
        indices: Posiciones de los encabezados.

    Returns:
        dict: Datos normalizados de la fila.
    """

    def leer(nombre: str) -> Any:
        """Lee una columna de la fila.

        Args:
            nombre: Encabezado de la columna.

        Returns:
            Any: Valor de la celda.
        """
        return _leer_columna(fila, indices, nombre)

    return {
        "nombre": normalizar_nombre_docente(_valor(leer("Nombre"))),
        "legajo": normalizar_legajo(_valor(leer("Legajo"))),
        "email": normalizar_email(_valor(leer("Email"))),
        "telefono": normalizar_telefono(_valor(leer("Telefono"))),
        "activo": _activo(leer("Activo")),
        "observaciones": _valor(leer("Observaciones")),
        "carreras": _valor(leer("Carreras")),
        "materias": _valor(leer("Materias")),
    }


def _aplicar_datos_docente(
    docente: Docente,
    datos: dict[str, Any],
) -> list[str]:
    """Aplica los datos de una fila a un docente.

    Args:
        docente: Docente a crear o actualizar.
        datos: Datos normalizados de la fila.

    Returns:
        list: Nombres de carreras o materias no encontradas.
    """
    docente.nombre = datos["nombre"]
    advertencias: list[str] = []
    if datos["legajo"] is not None:
        errorLegajo = error_legajo(datos["legajo"])
        if errorLegajo:
            advertencias.append(errorLegajo)
        else:
            docente.legajo = datos["legajo"]
    errorEmail = error_email(datos["email"])
    if errorEmail:
        advertencias.append(errorEmail)
    else:
        docente.email = datos["email"]
    errorTelefono = error_telefono(datos["telefono"])
    if errorTelefono:
        advertencias.append(errorTelefono)
    else:
        docente.telefono = datos["telefono"]
    docente.activo = datos["activo"]
    docente.observaciones = datos["observaciones"]
    carreras, carrerasFaltantes = _resolver_lista(
        datos["carreras"], _buscar_carrera
    )
    materias, materiasFaltantes = _resolver_lista(
        datos["materias"], _materia_por_texto
    )
    docente.carreras = carreras
    docente.materias = materias
    advertencias.extend(
        f"carrera no encontrada '{faltante}'." for faltante in carrerasFaltantes
    )
    advertencias.extend(
        f"materia no encontrada '{faltante}'." for faltante in materiasFaltantes
    )
    return advertencias


def _docente_de_fila(
    datos: dict[str, Any],
    resumen: dict[str, Any],
) -> tuple[Docente | None, str | None]:
    """Obtiene o crea el docente de una fila.

    Args:
        datos: Datos normalizados de la fila.
        resumen: Resumen de la importacion.

    Returns:
        tuple: Docente existente o nuevo, y mensaje de error si hay choque.
    """
    docente, error = _docente_por_legajo(datos["nombre"], datos["legajo"])
    if error:
        return None, error
    if docente is not None:
        resumen["actualizados"] += 1
        return docente, None
    docente = Docente(nombre=datos["nombre"], activo=True)
    db.session.add(docente)
    resumen["creados"] += 1
    return docente, None


def importar_planilla_docentes(ruta: str | Path) -> dict[str, Any]:
    """Crea o actualiza docentes desde una planilla Excel.

    Args:
        ruta: Ruta del archivo ``.xlsx``.

    Returns:
        dict: Resumen con creados, actualizados, filas y advertencias.
    """
    libro = load_workbook(ruta, data_only=True)
    hoja = libro.active
    filas = list(hoja.iter_rows(values_only=True))
    if not filas:
        libro.close()
        return {
            "creados": 0,
            "actualizados": 0,
            "advertencias": ["La planilla estÃ¡ vacÃ­a."],
        }
    indices = _indices_columnas(filas)
    resumen: dict[str, Any] = {
        "creados": 0,
        "actualizados": 0,
        "advertencias": [],
    }
    filasProcesadas = 0
    for numeroFila, fila in enumerate(filas[1:], 2):
        datos = _datos_fila_docente(fila, indices)
        if not datos["nombre"]:
            continue
        errorNombre = error_nombre_docente(datos["nombre"])
        if errorNombre:
            resumen["advertencias"].append(f"Fila {numeroFila}: {errorNombre}")
            continue
        errorLegajo = error_legajo(datos["legajo"])
        if errorLegajo:
            resumen["advertencias"].append(f"Fila {numeroFila}: {errorLegajo}")
            datos["legajo"] = None
        filasProcesadas += 1
        docente, error = _docente_de_fila(datos, resumen)
        if error:
            resumen["advertencias"].append(f"Fila {numeroFila}: {error}")
            continue
        advertencias = _aplicar_datos_docente(docente, datos)
        resumen["advertencias"].extend(
            f"Fila {numeroFila}: {advertencia}" for advertencia in advertencias
        )
        db.session.flush()
    libro.close()
    db.session.commit()
    resumen["filas"] = filasProcesadas
    return resumen
