"""Medidor de complejidad ciclomatica de todo el codigo Python.

Aplica el criterio de McCabe: cada funcion debe tener una complejidad menor
o igual a 10. La medicion cuenta los puntos de decision del AST.
"""

from __future__ import annotations

import argparse
import ast
from pathlib import Path

COMPLEJIDAD_MAXIMA = 10
DIRECTORIOS_ANALIZADOS = (
    "app.py",
    "paths.py",
    "models",
    "routes",
    "services",
    "herramientas",
    "tests",
    "migrations",
)


def complejidad_funcion(nodo: ast.AST) -> int:
    """Calcula la complejidad ciclomatica de una funcion.

    Args:
        nodo: Nodo de funcion del AST.

    Returns:
        int: Complejidad de McCabe (1 + puntos de decision).
    """
    valor = 1
    for hijo in ast.walk(nodo):
        if isinstance(
            hijo,
            (
                ast.If,
                ast.IfExp,
                ast.For,
                ast.AsyncFor,
                ast.While,
                ast.ExceptHandler,
                ast.Assert,
                ast.With,
                ast.AsyncWith,
            ),
        ):
            valor += 1
        elif isinstance(hijo, ast.BoolOp):
            valor += len(hijo.values) - 1
        elif isinstance(hijo, ast.comprehension):
            valor += 1
    return valor


def _archivos(base: Path) -> list[Path]:
    """Lista todos los archivos Python del proyecto.

    Args:
        base: Directorio raiz del proyecto.

    Returns:
        list: Rutas de archivos a analizar.
    """
    archivos: list[Path] = []
    for nombre in DIRECTORIOS_ANALIZADOS:
        ruta = base / nombre
        if ruta.is_file():
            archivos.append(ruta)
        elif ruta.is_dir():
            archivos.extend(sorted(ruta.rglob("*.py")))
    return archivos


def _funciones(ruta: Path) -> list[tuple[int, str, int]]:
    """Obtiene las funciones de un archivo con su complejidad.

    Args:
        ruta: Archivo Python a analizar.

    Returns:
        list: Tuplas de complejidad, nombre y linea.
    """
    arbol = ast.parse(ruta.read_text(encoding="utf-8-sig"))
    return [
        (complejidad_funcion(nodo), nodo.name, nodo.lineno)
        for nodo in ast.walk(arbol)
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]


def main() -> int:
    """Recorre el codigo y reporta funciones que superan el limite.

    Returns:
        int: 0 si todo cumple, 1 si hay funciones por encima del limite.
    """
    descripcion = "Verifica la complejidad ciclomatica de todo el codigo."
    parser = argparse.ArgumentParser(description=descripcion)
    parser.add_argument(
        "--maxima",
        type=int,
        default=COMPLEJIDAD_MAXIMA,
        help=f"Complejidad maxima permitida (default: {COMPLEJIDAD_MAXIMA}).",
    )
    opciones = parser.parse_args()
    base = Path(__file__).resolve().parent.parent
    excedidas: list[tuple[int, Path, str, int]] = []
    for ruta in _archivos(base):
        for valor, nombre, linea in _funciones(ruta):
            if valor > opciones.maxima:
                excedidas.append((valor, ruta, nombre, linea))
    if not excedidas:
        print("Complejidad dentro del limite en todo el codigo.")
        return 0
    excedidas.sort(reverse=True)
    for valor, ruta, nombre, linea in excedidas:
        relativa = ruta.relative_to(base)
        print(f"{valor:3} {relativa}:{linea} {nombre}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
