"""Verifica la cobertura y la calidad contra la linea base del MD.

Lee el bloque JSON de linea base de ``COBERTURA_OBJETIVO.local.md``, corre
la suite con ramas, ejecuta Ruff, Black, complejidad, nombres y
dependencias, y reescribe el bloque entre los marcadores ``AUTO``. El
script nunca actualiza la linea base: si hay regresion, sale con codigo 1.

Uso:
    python herramientas/verificar_objetivo.py --md COBERTURA_OBJETIVO.local.md
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parent.parent
PATRON_JSON = re.compile(r"```json\s*(?P<datos>\{.*?\})\s*```", re.DOTALL)
MARCA_INICIO = "<!-- AUTO:INICIO -->"
MARCA_FIN = "<!-- AUTO:FIN -->"
RUTAS_CALIDAD = [
    "app.py",
    "core",
    "data",
    "modulos",
    "herramientas",
    "tests",
]


def _ejecutar(comando: list[str]) -> subprocess.CompletedProcess[str]:
    """Ejecuta un comando en la raiz del proyecto.

    Args:
        comando: Argumentos del proceso.

    Returns:
        subprocess.CompletedProcess: Resultado con salida capturada.
    """
    return subprocess.run(
        comando,
        cwd=RAIZ,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _leer_linea_base(md: Path) -> dict[str, Any]:
    """Lee el bloque JSON de linea base del documento.

    Args:
        md: Ruta del documento de objetivo.

    Returns:
        dict: Datos de la linea base.

    Raises:
        ValueError: Si el documento no tiene un bloque JSON valido.
    """
    texto = md.read_text(encoding="utf-8")
    coincidencia = PATRON_JSON.search(texto)
    if not coincidencia:
        raise ValueError("El MD no tiene un bloque JSON de linea base.")
    return json.loads(coincidencia.group("datos"))


def _contar_pruebas(junit: Path) -> int:
    """Cuenta las pruebas informadas por el XML de JUnit.

    Args:
        junit: Ruta del archivo JUnit.

    Returns:
        int: Cantidad de pruebas ejecutadas.
    """
    if not junit.exists():
        return 0
    raiz = ET.parse(junit).getroot()
    if raiz.tag == "testsuite":
        return int(raiz.get("tests", "0"))
    return sum(int(caso.get("tests", "0")) for caso in raiz)


def _medir_suite() -> tuple[dict[str, Any], dict[str, int]]:
    """Corre la suite con cobertura de ramas y lee el JSON.

    Returns:
        tuple: Metricas actuales y pendientes por archivo.
    """
    with tempfile.TemporaryDirectory(prefix="sga_objetivo_") as temporal:
        carpeta = Path(temporal)
        cobertura = carpeta / "cobertura.json"
        junit = carpeta / "resultados.xml"
        comando = [
            sys.executable,
            "-m",
            "pytest",
            "tests/",
            "-q",
            "-o",
            "addopts=",
            "--cov",
            "--cov-branch",
            f"--cov-report=json:{cobertura}",
            "--cov-report=",
            f"--junitxml={junit}",
            "-m",
            "not e2e",
        ]
        proceso = _ejecutar(comando)
        if not cobertura.exists():
            raise RuntimeError(
                "No se genero el JSON de cobertura.\n"
                + (proceso.stdout or "")[-2000:]
                + (proceso.stderr or "")[-2000:]
            )
        datos = json.loads(cobertura.read_text(encoding="utf-8"))
        totales = datos["totals"]
        pendientes = {}
        for nombre, archivo in sorted(datos["files"].items()):
            resumen = archivo["summary"]
            cantidad = (
                resumen["missing_lines"] + resumen["num_partial_branches"]
            )
            if cantidad:
                pendientes[nombre] = cantidad
        metricas = {
            "pruebas": _contar_pruebas(junit),
            "sentencias": totales["num_statements"],
            "sin_cubrir": totales["missing_lines"],
            "ramas": totales["num_branches"],
            "parciales": totales["num_partial_branches"],
            "combinado": round(totales["percent_covered"], 1),
            "fallo_suite": proceso.returncode != 0,
        }
    return metricas, pendientes


def _correr_calidad() -> dict[str, tuple[bool, str]]:
    """Ejecuta Ruff, Black y las herramientas propias.

    Returns:
        dict: Estado y salida de cada verificacion.
    """
    comandos = {
        "Ruff": [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--config",
            "pyproject.toml",
            *RUTAS_CALIDAD,
        ],
        "Black": [
            sys.executable,
            "-m",
            "black",
            "--check",
            "--line-length",
            "80",
            *RUTAS_CALIDAD,
        ],
        "Complejidad": [
            sys.executable,
            "herramientas/complejidad.py",
        ],
        "Nombres": [
            sys.executable,
            "herramientas/nombres.py",
        ],
        "Dependencias": [
            sys.executable,
            "herramientas/dependencias.py",
        ],
    }
    estados: dict[str, tuple[bool, str]] = {}
    for nombre, comando in comandos.items():
        proceso = _ejecutar(comando)
        salida = (proceso.stdout or proceso.stderr or "").strip()
        estados[nombre] = (proceso.returncode == 0, salida[-1200:])
    return estados


def _comparar_metricas(
    base: dict[str, Any],
    actual: dict[str, Any],
) -> list[tuple[str, str, str, str]]:
    """Compara las metricas de cobertura y pruebas.

    Args:
        base: Datos de linea base.
        actual: Metricas de la corrida.

    Returns:
        list: Filas de metrica, base, actual y veredicto.
    """
    filas = []
    comparaciones = (
        ("Pruebas", base["pruebas"], actual["pruebas"], "mayor_igual"),
        ("Sentencias", base["sentencias"], actual["sentencias"], "igual"),
        ("Sin cubrir", base["sin_cubrir"], actual["sin_cubrir"], "igual"),
        ("Ramas", base["ramas"], actual["ramas"], "mayor_igual"),
        (
            "Ramas parciales",
            base["parciales"],
            actual["parciales"],
            "menor_igual",
        ),
        ("Combinado", base["combinado"], actual["combinado"], "mayor_igual"),
    )
    for nombre, valor_base, valor_actual, criterio in comparaciones:
        if criterio == "igual":
            correcto = valor_actual == valor_base
        elif criterio == "menor_igual":
            correcto = valor_actual <= valor_base
        else:
            correcto = valor_actual >= valor_base
        filas.append(
            (
                nombre,
                str(valor_base),
                str(valor_actual),
                "OK" if correcto else "REGRESION",
            )
        )
    return filas


def _comparar_calidad() -> list[tuple[str, str, str, str]]:
    """Ejecuta las herramientas y arma sus filas de verificacion.

    Returns:
        list: Filas de cada herramienta de calidad.
    """
    filas = []
    for nombre, (correcto, salida) in _correr_calidad().items():
        detalle = "OK" if correcto else salida
        filas.append((nombre, "OK", detalle, "OK" if correcto else "REGRESION"))
    return filas


def _comparar_archivos(
    base: dict[str, Any],
    pendientes: dict[str, int],
) -> list[tuple[str, str, str, str]]:
    """Compara los pendientes por archivo contra la linea base.

    Args:
        base: Datos de linea base.
        pendientes: Pendientes por archivo de la corrida.

    Returns:
        list: Filas de cada archivo con pendientes.
    """
    filas = []
    archivos_base = base.get("archivos", {})
    for nombre, cantidad in sorted(pendientes.items()):
        cantidad_base = archivos_base.get(nombre, 0)
        correcto = cantidad <= cantidad_base
        filas.append(
            (
                f"Pendientes {nombre}",
                str(cantidad_base),
                str(cantidad),
                "OK" if correcto else "REGRESION",
            )
        )
    return filas


def _comparar(
    base: dict[str, Any],
    actual: dict[str, Any],
    pendientes: dict[str, int],
) -> list[tuple[str, str, str, str]]:
    """Compara la linea base con las metricas actuales.

    Args:
        base: Datos de linea base.
        actual: Metricas de la corrida.
        pendientes: Pendientes por archivo de la corrida.

    Returns:
        list: Filas de metrica, base, actual y veredicto.
    """
    filas = _comparar_metricas(base, actual)
    filas.extend(_comparar_calidad())
    if actual["fallo_suite"]:
        filas.append(("Suite", "verde", "roja", "REGRESION"))
    filas.extend(_comparar_archivos(base, pendientes))
    return filas


def _escribir_bloque(md: Path, filas: list[tuple[str, str, str, str]]) -> None:
    """Reemplaza el bloque entre los marcadores AUTO.

    Args:
        md: Documento a modificar.
        filas: Filas de la tabla de verificacion.
    """
    texto = md.read_text(encoding="utf-8")
    inicio = texto.find(MARCA_INICIO)
    fin = texto.find(MARCA_FIN)
    if inicio == -1 or fin == -1 or fin < inicio:
        raise ValueError("El MD no tiene los marcadores AUTO completos.")
    lineas = ["| Metrica | Base | Actual | Veredicto |", "|---|---|---|---|"]
    for nombre, valor_base, valor_actual, veredicto in filas:
        lineas.append(
            f"| {nombre} | {valor_base} | {valor_actual} | {veredicto} |"
        )
    bloque = "\n".join(lineas)
    nuevo = (
        texto[:inicio]
        + MARCA_INICIO
        + "\n"
        + bloque
        + "\n"
        + MARCA_FIN
        + texto[fin + len(MARCA_FIN) :]
    )
    md.write_text(nuevo, encoding="utf-8")


def main() -> int:
    """Ejecuta la verificacion completa.

    Returns:
        int: 0 si todo iguala o mejora, 1 si hay regresion.
    """
    parser = argparse.ArgumentParser(
        description="Verifica cobertura y calidad contra la linea base."
    )
    parser.add_argument(
        "--md",
        type=Path,
        default=RAIZ / "COBERTURA_OBJETIVO.local.md",
        help="Documento con la linea base y los marcadores AUTO.",
    )
    opciones = parser.parse_args()
    md = opciones.md if opciones.md.is_absolute() else RAIZ / opciones.md
    base = _leer_linea_base(md)
    print("Midiendo la suite con cobertura de ramas...")
    actual, pendientes = _medir_suite()
    print("Ejecutando Ruff, Black, complejidad, nombres y dependencias...")
    filas = _comparar(base, actual, pendientes)
    _escribir_bloque(md, filas)
    for nombre, valor_base, valor_actual, veredicto in filas:
        print(f"{nombre}: base={valor_base} actual={valor_actual} {veredicto}")
    regresion = any(fila[3] != "OK" for fila in filas)
    return 1 if regresion else 0


if __name__ == "__main__":
    raise SystemExit(main())
