"""Analiza el estilo del codigo del SGA y genera un informe Markdown.

Recorre los modulos de produccion y las pruebas, y evalua criterios
verificables de forma automatica: longitud de linea, formato con Black,
reglas de Ruff, docstrings estilo Google, type hints, comentarios inline y
patrones inseguros.

Uso:
    python herramientas/calidad_codigo.py
    python herramientas/calidad_codigo.py --write
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import subprocess
import sys
import tokenize
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RAIZ = BASE.parent
SALIDA = RAIZ / "CALIDAD_CODIGO.md"
MARCADOR = "<!-- FIN AUTO -->"
LARGO_MAXIMO = 80

RUTAS_PRODUCCION = (
    BASE / "app.py",
    BASE / "paths.py",
    BASE / "models",
    BASE / "routes",
    BASE / "services",
    BASE / "herramientas",
)
RUTAS_PRUEBAS = (BASE / "tests",)

EXCLUIDOS = {
    "__pycache__",
    ".pytest_cache",
    "venv",
    "dist",
    "build",
}

LLAMADAS_INSEGURAS = {
    "eval",
    "exec",
    "os.system",
    "pickle.load",
    "pickle.loads",
}


@dataclass
class Archivo:
    """Resultado del analisis de un archivo Python."""

    ruta: Path
    relativa: str
    grupo: str
    lineas: int = 0
    lineas_largas: int = 0
    comentarios_inline: list[int] = field(default_factory=list)
    comentarios_sueltos: list[int] = field(default_factory=list)
    modulo_docstring: bool = False
    funciones: int = 0
    funciones_sin_docstring: int = 0
    funciones_sin_tipo: int = 0
    clases: int = 0
    clases_sin_docstring: int = 0
    errores_ruff: int = 0
    sin_black: bool = False
    inseguridades: list[str] = field(default_factory=list)

    @property
    def completo(self) -> bool:
        """Indica si el archivo cumple todos los criterios exigidos.

        Returns:
            bool: True si no tiene incumplimientos.
        """
        comun = (
            self.lineas_largas == 0
            and not self.comentarios_inline
            and self.errores_ruff == 0
            and not self.sin_black
            and not self.inseguridades
        )
        if self.grupo == "pruebas":
            return comun
        return (
            comun
            and self.modulo_docstring
            and self.funciones_sin_docstring == 0
            and self.funciones_sin_tipo == 0
            and self.clases_sin_docstring == 0
        )

    def _motivos_formato(self) -> list[str]:
        """Describe los incumplimientos de formato y seguridad.

        Returns:
            list: Motivos de formato y seguridad.
        """
        motivos: list[str] = []
        if self.lineas_largas:
            motivos.append(f"{self.lineas_largas} lineas > {LARGO_MAXIMO}")
        if self.comentarios_inline:
            motivos.append(f"{len(self.comentarios_inline)} comentarios inline")
        if self.errores_ruff:
            motivos.append(f"{self.errores_ruff} avisos de Ruff")
        if self.sin_black:
            motivos.append("sin formatear con Black")
        if self.inseguridades:
            detalle = ", ".join(self.inseguridades)
            motivos.append(f"patrones inseguros: {detalle}")
        return motivos

    def _motivos_documentacion(self) -> list[str]:
        """Describe los incumplimientos de docstrings y type hints.

        Returns:
            list: Motivos de documentacion y tipos.
        """
        if self.grupo != "produccion":
            return []
        motivos: list[str] = []
        if not self.modulo_docstring:
            motivos.append("sin docstring de modulo")
        if self.funciones_sin_docstring:
            motivos.append(
                f"{self.funciones_sin_docstring} funciones sin docstring"
            )
        if self.funciones_sin_tipo:
            motivos.append(
                f"{self.funciones_sin_tipo} funciones sin type hints"
            )
        if self.clases_sin_docstring:
            motivos.append(f"{self.clases_sin_docstring} clases sin docstring")
        return motivos

    def motivos(self) -> list[str]:
        """Describe los criterios que el archivo todavia no cumple.

        Returns:
            list: Motivos de formato y documentacion.
        """
        motivos = self._motivos_formato()
        motivos.extend(self._motivos_documentacion())
        return motivos


def _iterar_archivos(rutas: Iterable[Path]) -> list[Path]:
    """Devuelve los archivos Python de las rutas indicadas.

    Args:
        rutas: Archivos o directorios a recorrer.

    Returns:
        list[Path]: Archivos Python sin duplicados, en orden estable.
    """
    archivos: list[Path] = []
    for ruta in rutas:
        if ruta.is_file():
            if ruta.suffix == ".py":
                archivos.append(ruta)
            continue
        if not ruta.is_dir():
            continue
        for candidato in sorted(ruta.rglob("*.py")):
            if any(parte in EXCLUIDOS for parte in candidato.parts):
                continue
            archivos.append(candidato)
    return list(dict.fromkeys(archivos))


def _parametros_sin_tipo(
    funcion: ast.FunctionDef | ast.AsyncFunctionDef,
) -> bool:
    """Indica si algun parametro de la funcion no tiene anotacion.

    Args:
        funcion: Nodo de funcion a revisar.

    Returns:
        bool: True si falta alguna anotacion de tipo.
    """
    argumentos = [
        *funcion.args.posonlyargs,
        *funcion.args.args,
        *funcion.args.kwonlyargs,
    ]
    if argumentos and argumentos[0].arg in {"self", "cls"}:
        argumentos = argumentos[1:]
    if funcion.args.vararg is not None:
        argumentos.append(funcion.args.vararg)
    if funcion.args.kwarg is not None:
        argumentos.append(funcion.args.kwarg)
    return any(argumento.annotation is None for argumento in argumentos)


def _revisar_arbol(arbol: ast.Module, archivo: Archivo) -> None:
    """Completa los contadores de docstrings y type hints.

    Args:
        arbol: Arbol sintactico del archivo.
        archivo: Metricas del archivo que se completan.
    """
    archivo.modulo_docstring = ast.get_docstring(arbol) is not None
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ClassDef):
            archivo.clases += 1
            if ast.get_docstring(nodo) is None:
                archivo.clases_sin_docstring += 1
        elif isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            archivo.funciones += 1
            if ast.get_docstring(nodo) is None:
                archivo.funciones_sin_docstring += 1
            if nodo.returns is None or _parametros_sin_tipo(nodo):
                archivo.funciones_sin_tipo += 1


def _nombre_llamada(nodo: ast.expr) -> str:
    """Construye el nombre punteado de una llamada.

    Args:
        nodo: Expresion de la llamada.

    Returns:
        str: Nombre punteado de la funcion o metodo.
    """
    partes: list[str] = []
    actual = nodo
    while isinstance(actual, ast.Attribute):
        partes.append(actual.attr)
        actual = actual.value
    if isinstance(actual, ast.Name):
        partes.append(actual.id)
    return ".".join(reversed(partes))


def _buscar_inseguridades(arbol: ast.Module) -> list[str]:
    """Detecta llamadas potencialmente inseguras en el codigo.

    Args:
        arbol: Arbol sintactico del archivo.

    Returns:
        list: Nombres de las llamadas inseguras encontradas.
    """
    hallazgos: set[str] = set()
    for nodo in ast.walk(arbol):
        if not isinstance(nodo, ast.Call):
            continue
        nombre = _nombre_llamada(nodo.func)
        if nombre in LLAMADAS_INSEGURAS:
            hallazgos.add(nombre)
        for palabra in nodo.keywords:
            if (
                palabra.arg == "shell"
                and isinstance(palabra.value, ast.Constant)
                and palabra.value.value is True
            ):
                hallazgos.add("shell=True")
    return sorted(hallazgos)


def _comentarios(texto: str) -> tuple[list[int], list[int]]:
    """Separa los comentarios inline de los de linea completa.

    Args:
        texto: Contenido del archivo.

    Returns:
        tuple: Lineas de comentarios inline y de linea completa.
    """
    inline: list[int] = []
    sueltos: list[int] = []
    try:
        generador = tokenize.generate_tokens(io.StringIO(texto).readline)
        for token in generador:
            if token.type != tokenize.COMMENT:
                continue
            prefijo = token.line[: token.start[1]]
            destino = inline if prefijo.strip() else sueltos
            destino.append(token.start[0])
    except (tokenize.TokenError, IndentationError):
        pass
    return inline, sueltos


def _analizar_archivo(ruta: Path, grupo: str) -> Archivo:
    """Analiza un archivo Python y devuelve sus metricas.

    Args:
        ruta: Ruta absoluta del archivo.
        grupo: Grupo al que pertenece (produccion o pruebas).

    Returns:
        Archivo: Metricas calculadas del archivo.
    """
    relativa = ruta.relative_to(BASE).as_posix()
    archivo = Archivo(ruta=ruta, relativa=relativa, grupo=grupo)
    texto = ruta.read_text(encoding="utf-8-sig")
    lineas = texto.splitlines()
    archivo.lineas = len(lineas)
    archivo.lineas_largas = sum(
        1 for linea in lineas if len(linea) > LARGO_MAXIMO
    )
    archivo.comentarios_inline, archivo.comentarios_sueltos = _comentarios(
        texto
    )
    arbol = ast.parse(texto, filename=str(ruta))
    _revisar_arbol(arbol, archivo)
    archivo.inseguridades = _buscar_inseguridades(arbol)
    return archivo


def _errores_ruff(archivos: list[Path]) -> dict[str, int]:
    """Cuenta los avisos de Ruff por archivo.

    Args:
        archivos: Archivos a revisar.

    Returns:
        dict: Avisos de Ruff por ruta relativa.
    """
    comando = [
        sys.executable,
        "-m",
        "ruff",
        "check",
        "--output-format",
        "json",
        "--config",
        str(BASE / "pyproject.toml"),
        "--no-cache",
        *[str(archivo) for archivo in archivos],
    ]
    resultado = subprocess.run(
        comando,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if resultado.returncode not in (0, 1):
        print("No se pudo ejecutar Ruff.", file=sys.stderr)
        print(resultado.stderr, file=sys.stderr)
        return {}
    try:
        avisos = json.loads(resultado.stdout or "[]")
    except json.JSONDecodeError:
        return {}
    conteo: dict[str, int] = {}
    for aviso in avisos:
        ruta = Path(aviso["filename"]).resolve()
        try:
            relativa = ruta.relative_to(BASE).as_posix()
        except ValueError:
            continue
        conteo[relativa] = conteo.get(relativa, 0) + 1
    return conteo


def _revisar_black(archivos: list[Path]) -> set[str]:
    """Devuelve las rutas relativas que Black reformatearia.

    Args:
        archivos: Archivos a revisar.

    Returns:
        set: Rutas relativas que requieren formato.
    """
    comando = [
        sys.executable,
        "-m",
        "black",
        "--check",
        "--line-length",
        str(LARGO_MAXIMO),
        *[str(archivo) for archivo in archivos],
    ]
    resultado = subprocess.run(
        comando,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    sinFormato: set[str] = set()
    salida = resultado.stdout + "\n" + resultado.stderr
    for linea in salida.splitlines():
        prefijo = "would reformat "
        if not linea.startswith(prefijo):
            continue
        ruta = Path(linea[len(prefijo) :].strip()).resolve()
        try:
            sinFormato.add(ruta.relative_to(BASE).as_posix())
        except ValueError:
            continue
    return sinFormato


def _fila_produccion(archivo: Archivo) -> str:
    """Arma una fila Markdown con las metricas de un archivo.

    Args:
        archivo: Metricas del archivo.

    Returns:
        str: Fila Markdown para la tabla de produccion.
    """
    estado = "Completo" if archivo.completo else "Incompleto"
    modulo = "si" if archivo.modulo_docstring else "no"
    black = "no" if archivo.sin_black else "ok"
    seguridad = "revisar" if archivo.inseguridades else "ok"
    return (
        f"| `{archivo.relativa}` | {archivo.lineas} | "
        f"{archivo.lineas_largas} | {len(archivo.comentarios_inline)} | "
        f"{modulo} | {archivo.funciones_sin_docstring} | "
        f"{archivo.funciones_sin_tipo} | {archivo.errores_ruff} | "
        f"{black} | {seguridad} | {estado} |"
    )


def _fila_pruebas(archivo: Archivo) -> str:
    """Arma una fila Markdown con las metricas de una prueba.

    Args:
        archivo: Metricas del archivo de prueba.

    Returns:
        str: Fila Markdown para la tabla de pruebas.
    """
    estado = "Completo" if archivo.completo else "Incompleto"
    black = "no" if archivo.sin_black else "ok"
    seguridad = "revisar" if archivo.inseguridades else "ok"
    return (
        f"| `{archivo.relativa}` | {archivo.lineas} | "
        f"{archivo.lineas_largas} | {len(archivo.comentarios_inline)} | "
        f"{archivo.errores_ruff} | {black} | {seguridad} | {estado} |"
    )


def _pendientes(archivos: list[Archivo]) -> list[str]:
    """Devuelve las lineas de la seccion de pendientes.

    Args:
        archivos: Archivos analizados.

    Returns:
        list: Lineas de la seccion de pendientes.
    """
    lineas: list[str] = []
    for archivo in archivos:
        if archivo.completo:
            continue
        motivos = "; ".join(archivo.motivos())
        lineas.append(f"- `{archivo.relativa}`: {motivos}.")
    return lineas or ["- Ninguno."]


def _generar_markdown(archivos: list[Archivo]) -> str:
    """Construye la seccion automatica del informe de calidad.

    Args:
        archivos: Archivos analizados.

    Returns:
        str: Seccion automatica del informe en Markdown.
    """
    produccion = [a for a in archivos if a.grupo == "produccion"]
    pruebas = [a for a in archivos if a.grupo == "pruebas"]
    completosP = sum(1 for a in produccion if a.completo)
    completosT = sum(1 for a in pruebas if a.completo)
    lineas: list[str] = [
        "# Calidad de codigo del SGA",
        "",
        "Informe generado por "
        "`python herramientas/calidad_codigo.py --write`.",
        "La seccion manual que sigue al marcador se conserva.",
        "",
        "## Alcance",
        "",
        "- Produccion: `app.py`, `paths.py`, `models/`, `routes/` y "
        "`services/`, incluida `herramientas/`.",
        "- Pruebas: `tests/`. No se exigen docstrings ni type hints, pero "
        "si se controlan formato, longitud, Ruff y seguridad.",
        "- Fuera de alcance: `venv/`, `dist/` y `build/`. Las migraciones "
        "se verifican con Black y Ruff por separado.",
        "",
        "## Criterios",
        "",
        "| ID | Criterio | Verificacion |",
        "|---|---|---|",
        "| C1 | PEP 8 y lineas de hasta 80 caracteres | Ruff E501 |",
        "| C2 | Formato estable | Black |",
        "| C3 | Reglas de Ruff | E, F, W, I, B, UP, SIM, C4, D, PLR2004 |",
        "| C4 | Docstrings estilo Google | Ruff D |",
        "| C5 | Type hints en parametros y retorno | AST |",
        "| C6 | Sin comentarios inline | Tokenizador |",
        "| C7 | Seguridad basica | AST |",
        "| C8 | DRY, SOLID, SoC, guard clauses | Revision manual |",
        "| C9 | KISS, YAGNI | Revision manual |",
        "",
        "## Resumen",
        "",
        f"- Produccion: {len(produccion)} archivos, "
        f"{completosP} completos.",
        f"- Pruebas: {len(pruebas)} archivos, {completosT} completos.",
        "",
        "## Produccion",
        "",
        "| Archivo | Lineas | >80 | Inline | Modulo | Sin doc | "
        "Sin tipo | Ruff | Black | Seg. | Estado |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    lineas.extend(_fila_produccion(archivo) for archivo in produccion)
    lineas.extend(
        [
            "",
            "## Pruebas",
            "",
            "| Archivo | Lineas | >80 | Inline | Ruff | Black | Seg. | "
            "Estado |",
            "|---|---|---|---|---|---|---|---|",
        ]
    )
    lineas.extend(_fila_pruebas(archivo) for archivo in pruebas)
    lineas.extend(["", "## Archivos completos", ""])
    completos = [a.relativa for a in archivos if a.completo]
    if completos:
        lineas.extend(f"- `{relativa}`" for relativa in completos)
    else:
        lineas.append("- Ninguno.")
    lineas.extend(["", "## Pendientes por archivo", "", "### Produccion", ""])
    lineas.extend(_pendientes(produccion))
    lineas.extend(["", "### Pruebas", ""])
    lineas.extend(_pendientes(pruebas))
    lineas.append("")
    return "\n".join(lineas)


def _escribir(markdown: str) -> None:
    """Escribe el informe conservando la seccion manual existente.

    Args:
        markdown: Contenido automatico del informe.
    """
    cola = ""
    if SALIDA.exists():
        contenido = SALIDA.read_text(encoding="utf-8")
        if MARCADOR in contenido:
            cola = contenido.split(MARCADOR, 1)[1]
    SALIDA.write_text(
        markdown + "\n" + MARCADOR + cola,
        encoding="utf-8",
    )


def main() -> None:
    """Ejecuta el analisis y muestra o escribe el informe."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Escribe el informe en CALIDAD_CODIGO.md.",
    )
    opciones = parser.parse_args()

    rutasProduccion = _iterar_archivos(RUTAS_PRODUCCION)
    rutasPruebas = _iterar_archivos(RUTAS_PRUEBAS)
    archivos = [
        _analizar_archivo(ruta, "produccion") for ruta in rutasProduccion
    ]
    archivos += [_analizar_archivo(ruta, "pruebas") for ruta in rutasPruebas]

    conteoRuff = _errores_ruff([archivo.ruta for archivo in archivos])
    sinBlack = _revisar_black([archivo.ruta for archivo in archivos])
    for archivo in archivos:
        archivo.errores_ruff = conteoRuff.get(archivo.relativa, 0)
        archivo.sin_black = archivo.relativa in sinBlack

    markdown = _generar_markdown(archivos)
    if opciones.write:
        _escribir(markdown)
        print(f"Informe escrito en {SALIDA}")
    else:
        print(markdown)


if __name__ == "__main__":
    main()
