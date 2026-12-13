"""Helpers compartidos para las pruebas E2E con Playwright."""

from __future__ import annotations

import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
DIRECTORIO_E2E = Path(__file__).resolve().parent
ARTEFACTOS = DIRECTORIO_E2E / "artifacts"
SERVIDOR_TEMPORAL = DIRECTORIO_E2E / "servidor_temporal.py"
GENERADOR_MOCKS = (
    DIRECTORIO_E2E.parent / "fixtures" / "xlsx" / "generar_mocks.py"
)
FIXTURE_COMPUTACION = (
    DIRECTORIO_E2E.parent
    / "fixtures"
    / "xlsx"
    / "generated"
    / "mock_computacion_legajos_2026.xlsx"
)
ESPERA_SEGUNDOS = 0.5


def python_sga() -> str:
    """Obtiene el Python del entorno virtual del SGA.

    Returns:
        str: Ruta al interprete del entorno virtual.

    Raises:
        RuntimeError: Si no se encuentra el Python del venv.
    """
    configurado = os.environ.get("SGA_PYTHON")
    if configurado:
        return configurado
    for relativo in ("venv/Scripts/python.exe", "venv/bin/python"):
        ruta = RAIZ / relativo
        if ruta.exists():
            return str(ruta)
    raise RuntimeError(
        "No se encontro el Python del venv. Defini SGA_PYTHON con su ruta."
    )


def puerto_libre() -> int:
    """Obtiene un puerto libre en loopback.

    Returns:
        int: Puerto disponible.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as socket_libre:
        socket_libre.bind(("127.0.0.1", 0))
        return int(socket_libre.getsockname()[1])


def lanzar_servidor(
    puerto: int,
    servidor: Path = SERVIDOR_TEMPORAL,
    directorio: str | None = None,
) -> subprocess.Popen[str]:
    """Lanza el servidor temporal del SGA.

    Args:
        puerto: Puerto donde escucha el servidor.
        servidor: Script del servidor a ejecutar.
        directorio: Directorio de datos temporal, si corresponde.

    Returns:
        subprocess.Popen: Proceso del servidor.
    """
    ARTEFACTOS.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(
        ARTEFACTOS / "servidor.log",
        os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
        0o644,
    )
    entorno = {**os.environ, "SGA_E2E_PORT": str(puerto)}
    if directorio:
        entorno["SGA_E2E_DIR"] = directorio
    proceso = subprocess.Popen(
        [python_sga(), str(servidor)],
        cwd=str(RAIZ),
        stdout=descriptor,
        stderr=subprocess.STDOUT,
        env=entorno,
        text=True,
    )
    os.close(descriptor)
    return proceso


def esperar_servidor(
    puerto: int,
    proceso: subprocess.Popen[str] | None = None,
    limite: float = 30.0,
) -> None:
    """Espera hasta que el servidor responda o falle.

    Args:
        puerto: Puerto donde escucha el servidor.
        proceso: Proceso del servidor, para detectar un cierre temprano.
        limite: Segundos maximos de espera.

    Raises:
        RuntimeError: Si el servidor termina o no responde a tiempo.
    """
    base = f"http://127.0.0.1:{puerto}"
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        if proceso is not None and proceso.poll() is not None:
            raise RuntimeError(
                "El servidor temporal termino antes de responder."
            )
        try:
            urllib.request.urlopen(
                base + "/asignaciones/nueva", timeout=1
            ).close()
            return
        except Exception:
            time.sleep(ESPERA_SEGUNDOS)
    raise RuntimeError("El servidor temporal no respondio.")


def detener_servidor(proceso: subprocess.Popen[str]) -> None:
    """Detiene el servidor temporal y cierra su registro.

    Args:
        proceso: Proceso del servidor.
    """
    proceso.terminate()
    try:
        proceso.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proceso.kill()
        proceso.wait(timeout=5)


def canal_navegador() -> str:
    """Obtiene el canal de navegador configurado.

    Returns:
        str: Canal de Playwright, ``msedge`` por defecto.
    """
    return os.environ.get("PLAYWRIGHT_CHANNEL", "msedge")


def sin_desborde(pagina: Any, ruta: str) -> None:
    """Comprueba que la pagina no desborde horizontalmente.

    Args:
        pagina: Pagina de Playwright.
        ruta: Ruta revisada, para el mensaje de error.

    Raises:
        AssertionError: Si el contenido excede el ancho visible.
    """
    desborde = pagina.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if desborde > 1:
        raise AssertionError(f"{ruta}: desborde horizontal de {desborde}px")


def guardar_captura(pagina: Any, nombre: str) -> None:
    """Guarda una captura de pantalla en artifacts.

    Args:
        pagina: Pagina de Playwright.
        nombre: Nombre base de la captura.
    """
    ARTEFACTOS.mkdir(parents=True, exist_ok=True)
    pagina.screenshot(path=str(ARTEFACTOS / f"{nombre}.png"), full_page=True)


def fixture_computacion() -> Path:
    """Obtiene la planilla de Computacion para el flujo E2E.

    Usa el archivo generado si existe; si no, ejecuta el generador de mocks
    en el directorio de artefactos.

    Returns:
        Path: Ruta del archivo XLSX.

    Raises:
        FileNotFoundError: Si el generador no produce el archivo.
    """
    if FIXTURE_COMPUTACION.exists():
        return FIXTURE_COMPUTACION
    salida = ARTEFACTOS / "fixtures"
    salida.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [python_sga(), str(GENERADOR_MOCKS), "--salida", str(salida)],
        cwd=str(RAIZ),
        check=True,
        capture_output=True,
        text=True,
    )
    ruta = salida / FIXTURE_COMPUTACION.name
    if not ruta.exists():
        raise FileNotFoundError(
            "No se pudo generar la planilla de Computacion para E2E."
        )
    return ruta
