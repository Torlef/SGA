"""Verificador de nombres del codigo de produccion.

Aplica la regla del proyecto: despues del guion bajo inicial, un nombre
puede tener como maximo dos guiones bajos. Tambien rechaza los nombres
que mezclan snake_case con mayusculas.
"""

from __future__ import annotations

import argparse
import ast
from pathlib import Path

MAXIMO_SEPARADORES = 2
ARCHIVOS_PRODUCCION = (
    "app.py",
    "paths.py",
    "models",
    "routes",
    "services",
    "herramientas",
)


def _separadores(nombre: str) -> int:
    """Cuenta los guiones bajos internos de un nombre.

    Args:
        nombre: Identificador a medir.

    Returns:
        int: Cantidad de guiones bajos sin contar el inicial.
    """
    cuerpo = nombre[1:] if nombre.startswith("_") else nombre
    return cuerpo.count("_")


def _mezcla_mayusculas(nombre: str) -> bool:
    """Indica si un nombre snake_case mezcla mayusculas.

    Args:
        nombre: Identificador a revisar.

    Returns:
        bool: ``True`` si tiene guiones bajos y mayusculas internas.
    """
    if "_" not in nombre:
        return False
    if nombre.startswith("__") and nombre.endswith("__"):
        return False
    if nombre.isupper():
        return False
    return any(caracter.isupper() for caracter in nombre)


def _viola(nombre: str) -> bool:
    """Indica si un nombre incumple la regla del proyecto.

    Args:
        nombre: Identificador a evaluar.

    Returns:
        bool: ``True`` si supera los separadores o mezcla mayusculas.
    """
    if nombre.startswith("__") and nombre.endswith("__"):
        return False
    if _separadores(nombre) > MAXIMO_SEPARADORES:
        return True
    return _mezcla_mayusculas(nombre)


def _archivos(base: Path) -> list[Path]:
    """Lista los archivos Python de produccion.

    Args:
        base: Directorio raiz del proyecto.

    Returns:
        list: Rutas de archivos a analizar.
    """
    archivos: list[Path] = []
    for nombre in ARCHIVOS_PRODUCCION:
        ruta = base / nombre
        if ruta.is_file():
            archivos.append(ruta)
        elif ruta.is_dir():
            archivos.extend(sorted(ruta.rglob("*.py")))
    return archivos


def _nombres_simples(nodo: ast.AST) -> list[tuple[str, int]]:
    """Extrae nombres de nodos de definicion y asignacion.

    Args:
        nodo: Nodo del arbol sintactico.

    Returns:
        list: Tuplas de nombre y linea encontradas en el nodo.
    """
    if isinstance(
        nodo,
        (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef),
    ):
        return [(nodo.name, nodo.lineno)]
    if isinstance(nodo, ast.arg):
        return [(nodo.arg, nodo.lineno)]
    if isinstance(nodo, ast.Name) and isinstance(nodo.ctx, ast.Store):
        return [(nodo.id, nodo.lineno)]
    if isinstance(nodo, ast.Attribute) and isinstance(nodo.ctx, ast.Store):
        return [(nodo.attr, nodo.lineno)]
    if isinstance(nodo, ast.ExceptHandler) and nodo.name:
        return [(nodo.name, nodo.lineno)]
    return []


def _nombres_especiales(nodo: ast.AST) -> list[tuple[str, int]]:
    """Extrae nombres de imports, globales y patrones match.

    Args:
        nodo: Nodo del arbol sintactico.

    Returns:
        list: Tuplas de nombre y linea encontradas en el nodo.
    """
    if isinstance(nodo, ast.alias) and nodo.asname:
        return [(nodo.asname, nodo.lineno)]
    if isinstance(nodo, (ast.Global, ast.Nonlocal)):
        return [(nombre, nodo.lineno) for nombre in nodo.names]
    if isinstance(nodo, (ast.MatchAs, ast.MatchStar)) and nodo.name:
        return [(nodo.name, nodo.lineno)]
    return []


def _nombres(arbol: ast.AST) -> list[tuple[str, int]]:
    """Obtiene los nombres definidos en un arbol sintactico.

    Args:
        arbol: Arbol de Python a recorrer.

    Returns:
        list: Tuplas de nombre y linea.
    """
    nombres: list[tuple[str, int]] = []
    for nodo in ast.walk(arbol):
        nombres.extend(_nombres_simples(nodo))
        nombres.extend(_nombres_especiales(nodo))
    return nombres


def main() -> int:
    """Recorre el codigo y reporta los nombres que incumplen la regla.

    Returns:
        int: 0 si todo cumple, 1 si hay nombres fuera de la regla.
    """
    descripcion = "Verifica la longitud y el estilo de los nombres."
    parser = argparse.ArgumentParser(description=descripcion)
    parser.parse_args()
    base = Path(__file__).resolve().parent.parent
    problemas: list[tuple[Path, int, str]] = []
    for ruta in _archivos(base):
        arbol = ast.parse(ruta.read_text(encoding="utf-8-sig"))
        for nombre, linea in _nombres(arbol):
            if _viola(nombre):
                problemas.append((ruta, linea, nombre))
    if not problemas:
        print("Nombres dentro de la regla en todo el codigo de produccion.")
        return 0
    problemas.sort(key=lambda item: (str(item[0]), item[1], item[2]))
    for ruta, linea, nombre in problemas:
        relativa = ruta.relative_to(base)
        print(f"{relativa}:{linea} {nombre}")
    print(f"\n{len(problemas)} nombres no cumplen la regla de nombres.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
