"""Smoke tests de las plantillas Jinja del SGA.

Verifica que las plantillas compilan, que la suite las renderiza, que las
rutas apuntan a archivos existentes, que no queda Jinja sin resolver y que
no se cargan recursos externos.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from jinja2 import StrictUndefined

from data.modelos import Aula, Carrera, Materia, db

RAIZ = Path(__file__).resolve().parents[1]
DIR_TEMPLATES = RAIZ / "templates"
DIR_MODULOS = RAIZ / "modulos"
PLANTILLAS_DE_ESTRUCTURA = {"base.html", "_macros.html"}
PATRON_JINJA_PENDIENTE = re.compile(r"\{\{|\{%|Undefined")
PATRON_RECURSO_EXTERNO = re.compile(
    r"""<(?:script|link|img|iframe|source)\b[^>]*"""
    r"""\b(?:src|href|srcset)\s*=\s*["'](?:https?:)?//""",
    re.IGNORECASE | re.DOTALL,
)
PATRON_CSS_EXTERNO = re.compile(
    r"""(?:@import\s+|url\(\s*)["']?(?:https?:)?//""",
    re.IGNORECASE,
)
RUTAS_PRINCIPALES = (
    "/",
    "/aulas",
    "/aulas/nueva",
    "/aulas/estados",
    "/locaciones",
    "/locaciones/nueva",
    "/equipamientos",
    "/asignaciones",
    "/asignaciones/nueva",
    "/asignaciones/nueva-multiple",
    "/calendario",
    "/conflictos",
    "/diagnostico",
    "/docentes",
    "/docentes/nuevo",
    "/materias",
    "/materias/nueva",
    "/carreras",
    "/carreras/nueva",
    "/periodos",
    "/dictados",
    "/dictados/nuevo",
    "/reportes",
    "/importar",
    "/backups",
    "/ayuda",
    "/materias/sin-carrera",
    "/diagnostico/horarios-duplicados?locacion=1&dia=1",
    "/diagnostico/aulas-duplicadas?locacion=1&nombre=B103",
)


def _crear_planilla_importacion(destino: Path) -> Path:
    """Genera una planilla minima para el preview de importacion.

    Args:
        destino: Carpeta donde guardar el archivo.

    Returns:
        Path: Ruta del archivo generado.
    """
    from openpyxl import Workbook

    libro = Workbook()
    hoja = libro.active
    hoja.cell(row=2, column=1, value="INGENIERIA EN COMPUTACION")
    hoja.cell(row=4, column=1, value="1er CUATRIMESTRE 2026")
    encabezados = [
        "CÓDIGO",
        "MATERIA",
        "DÍA",
        "LUGAR",
        "AULA",
        "HORARIO",
    ]
    for columna, encabezado in enumerate(encabezados, 1):
        hoja.cell(row=7, column=columna, value=encabezado)
    fila = ["TST100", "Materia E2E", "Lunes", "Anasagasti", "B103", "10 a 12"]
    for columna, valor in enumerate(fila, 1):
        hoja.cell(row=8, column=columna, value=valor)
    ruta = destino / "planilla_plantillas.xlsx"
    libro.save(ruta)
    return ruta


def _plantillas() -> list[str]:
    """Lista las plantillas HTML del sistema de archivos.

    Returns:
        list: Nombres relativos con barras normales.
    """
    return sorted(
        ruta.relative_to(DIR_TEMPLATES).as_posix()
        for ruta in DIR_TEMPLATES.rglob("*.html")
    )


def _es_render_template(nodo: ast.Call) -> bool:
    """Indica si una llamada del AST es a render_template.

    Args:
        nodo: Nodo de llamada a revisar.

    Returns:
        bool: ``True`` si la llamada es a ``render_template``.
    """
    funcion = nodo.func
    if isinstance(funcion, ast.Name):
        return funcion.id == "render_template"
    if isinstance(funcion, ast.Attribute):
        return funcion.attr == "render_template"
    return False


def test_todas_las_plantillas_compilan(app):
    todas = _plantillas()

    assert len(todas) == 35

    for nombre in todas:
        plantilla = app.jinja_env.get_template(nombre)
        assert plantilla is not None


def test_todas_las_plantillas_se_renderizan(
    client, seed_data, plantillas_renderizadas, tmp_path
):
    original = client.application.jinja_env.undefined
    client.application.jinja_env.undefined = StrictUndefined
    try:
        for ruta in RUTAS_PRINCIPALES:
            respuesta = client.get(ruta)
            assert respuesta.status_code == 200, ruta
        aula = Aula(
            nombre="Aula plantillas",
            id_locacion=seed_data["locaciones"][0].id_locacion,
            capacidad=20,
        )
        db.session.add(aula)
        db.session.commit()
        assert client.get(f"/aulas/{aula.id_aula}/eliminar").status_code == 200
        origen = Carrera(nombre="Carrera origen", codigo="CO")
        destino = Carrera(nombre="Carrera destino", codigo="CD")
        db.session.add_all([origen, destino])
        db.session.flush()
        materia = Materia(
            codigoSiu="TST200",
            nombre="Materia reasignar",
            idCarrera=origen.idCarrera,
            modalidad="presencial",
        )
        db.session.add(materia)
        db.session.commit()
        respuesta = client.post(
            "/materias/reasignar-carrera",
            data={
                "ids": [materia.idMateria],
                "idCarreraDestino": destino.idCarrera,
            },
        )
        assert respuesta.status_code == 200
        planilla = _crear_planilla_importacion(tmp_path)
        with open(planilla, "rb") as archivo:
            respuesta = client.post(
                "/importar",
                data={"archivo": (archivo, planilla.name)},
                content_type="multipart/form-data",
            )
        assert respuesta.status_code == 200
        assert client.get("/ruta-inexistente").status_code == 404
    finally:
        client.application.jinja_env.undefined = original

    todas = set(_plantillas())
    pendientes = sorted(
        todas - plantillas_renderizadas - PLANTILLAS_DE_ESTRUCTURA
    )

    assert (
        not pendientes
    ), "Plantillas que ninguna prueba renderiza: " + ", ".join(pendientes)


def test_render_template_apunta_a_archivo_existente():
    todas = set(_plantillas())
    faltantes = []

    for ruta in sorted(DIR_MODULOS.rglob("*.py")):
        arbol = ast.parse(ruta.read_text(encoding="utf-8-sig"))
        for nodo in ast.walk(arbol):
            if not isinstance(nodo, ast.Call):
                continue
            if not _es_render_template(nodo):
                continue
            argumento = nodo.args[0] if nodo.args else None
            if not isinstance(argumento, ast.Constant):
                continue
            if not isinstance(argumento.value, str):
                continue
            if argumento.value not in todas:
                faltantes.append(
                    f"{ruta.relative_to(RAIZ).as_posix()}:"
                    f"{nodo.lineno} -> {argumento.value}"
                )

    assert (
        not faltantes
    ), "render_template apunta a plantillas inexistentes: " + ", ".join(
        faltantes
    )


def test_respuestas_sin_jinja_pendiente(client, seed_data):
    for ruta in RUTAS_PRINCIPALES:
        respuesta = client.get(ruta)
        assert respuesta.status_code == 200, ruta
        html = respuesta.get_data(as_text=True)
        assert not PATRON_JINJA_PENDIENTE.search(html), ruta


def test_sin_recursos_externos():
    externos = []

    for nombre in _plantillas():
        contenido = (DIR_TEMPLATES / nombre).read_text(encoding="utf-8")
        if PATRON_RECURSO_EXTERNO.search(contenido):
            externos.append(nombre)
        if PATRON_CSS_EXTERNO.search(contenido):
            externos.append(nombre)

    assert not externos, "Plantillas con recursos externos: " + ", ".join(
        sorted(set(externos))
    )
