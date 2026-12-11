"""Verifica las dependencias permitidas entre capas y modulos del SGA."""

from __future__ import annotations

import ast
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

PERMITIDAS: dict[str, set[str]] = {
    "core": set(),
    "data": {"core"},
    "espacios": {"core", "data"},
    "academico": {"core", "data"},
    "programacion": {"core", "data", "academico"},
    "reportes": {"core", "data"},
    "admin": {"core", "data", "programacion.conflictos"},
}

MODULOS = {"espacios", "academico", "programacion", "reportes", "admin"}
PROFUNDIDAD_MODULO = 2


def _capa(ruta: Path) -> str:
    """Devuelve la capa o modulo al que pertenece un archivo.

    Args:
        ruta: Ruta absoluta del archivo.

    Returns:
        str: ``core``, ``data``, el nombre del modulo o ``""`` si no aplica.
    """
    partes = ruta.relative_to(RAIZ).parts
    if partes[0] in {"core", "data"}:
        return partes[0]
    if partes[0] == "modulos" and len(partes) > PROFUNDIDAD_MODULO:
        if partes[1] in MODULOS:
            return partes[1]
        return "modulos"
    return ""


def _imports(ruta: Path) -> list[tuple[int, str]]:
    """Extrae los imports absolutos de un archivo.

    Args:
        ruta: Ruta del archivo Python.

    Returns:
        list: Pares de linea e import normalizado.
    """
    arbol = ast.parse(ruta.read_text(encoding="utf-8"))
    resultados: list[tuple[int, str]] = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            for alias in nodo.names:
                resultados.append((nodo.lineno, alias.name))
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            resultados.append((nodo.lineno, nodo.module))
    return resultados


def _destino(importado: str) -> str:
    """Clasifica un import en capa o modulo destino.

    Args:
        importado: Nombre absoluto importado.

    Returns:
        str: Capa o modulo destino, o ``""`` si es externo.
    """
    partes = importado.split(".")
    if partes[0] in {"core", "data"}:
        return partes[0]
    if partes[0] == "modulos" and len(partes) > 1:
        if partes[1] in MODULOS:
            if partes[1] == "programacion" and len(partes) > PROFUNDIDAD_MODULO:
                return "programacion." + partes[2]
            return partes[1]
        return "modulos"
    return ""


def _permitido(origen: str, destino: str) -> bool:
    """Indica si un import esta permitido por la tabla de dependencias.

    Args:
        origen: Capa o modulo del archivo.
        destino: Capa o modulo importado.

    Returns:
        bool: True si el import respeta la tabla.
    """
    if not destino or origen == destino:
        return True
    if destino.startswith(origen + "."):
        return True
    if origen == "modulos":
        return True
    return destino in PERMITIDAS.get(origen, set())


def _archivos() -> list[Path]:
    """Lista los archivos de produccion a revisar.

    Returns:
        list: Rutas de archivos Python de core, data y modulos.
    """
    rutas: list[Path] = []
    for carpeta in ("core", "data", "modulos"):
        rutas.extend((RAIZ / carpeta).rglob("*.py"))
    return [ruta for ruta in rutas if "__pycache__" not in ruta.parts]


def main() -> int:
    """Ejecuta la verificacion y reporta las violaciones.

    Returns:
        int: 0 si no hay violaciones, 1 si hay al menos una.
    """
    violaciones: list[str] = []
    for ruta in _archivos():
        origen = _capa(ruta)
        if not origen:
            continue
        for linea, importado in _imports(ruta):
            destino = _destino(importado)
            if not _permitido(origen, destino):
                violaciones.append(
                    f"{ruta.relative_to(RAIZ)}:{linea}: "
                    f"{origen} -> {destino} ({importado})"
                )
    if violaciones:
        print("Dependencias no permitidas:")
        for violacion in violaciones:
            print("  " + violacion)
        return 1
    print("Dependencias entre capas y modulos dentro de la regla.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
