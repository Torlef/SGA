"""Prueba E2E reproducible del evento de un solo día.

Requiere un Python con Playwright para ejecutar este archivo y el Python
del entorno virtual del SGA para levantar el servidor temporal.

Ejemplo desde `sistema_aulico`:

    python tests/e2e/probar_evento_playwright.py

Variables opcionales:
    SGA_PYTHON          Ruta al Python del entorno virtual del SGA.
    PLAYWRIGHT_CHANNEL  Canal del navegador (por defecto `msedge`).
"""

import os
import re
import socket
import subprocess
import time
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
ARTEFACTOS = Path(__file__).resolve().parent / "artifacts"
SERVIDOR = Path(__file__).resolve().parent / "servidor_temporal.py"


def _python_sga() -> str:
    """Obtiene el Python del entorno virtual del SGA."""
    configurado = os.environ.get("SGA_PYTHON")
    if configurado:
        return configurado
    for relativo in ("venv/Scripts/python.exe", "venv/bin/python"):
        ruta = RAIZ / relativo
        if ruta.exists():
            return str(ruta)
    raise SystemExit(
        "No encontré el Python del venv. Definí SGA_PYTHON con su ruta."
    )


def _puerto_libre() -> int:
    """Obtiene un puerto libre en loopback."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as socket_libre:
        socket_libre.bind(("127.0.0.1", 0))
        return int(socket_libre.getsockname()[1])


def _esperar_servidor(base: str, proceso: subprocess.Popen) -> None:
    """Espera hasta que el servidor responda o falle."""
    for _ in range(60):
        if proceso.poll() is not None:
            raise SystemExit("El servidor temporal terminó antes de responder.")
        try:
            urllib.request.urlopen(
                base + "/asignaciones/nueva", timeout=1
            ).close()
            return
        except Exception:
            time.sleep(0.5)
    raise SystemExit("El servidor temporal no respondió.")


def _completar_formulario(pagina: Any, base: str, fecha: str) -> None:
    """Completa y envía el formulario de evento de un solo día."""
    pagina.goto(base + "/asignaciones/nueva", wait_until="load")
    assert not pagina.is_visible("#campo-evento-unico")

    pagina.select_option("#tipo_uso", "evento")
    assert pagina.is_visible("#campo-evento-unico")

    pagina.check("#evento_dia_especifico")
    assert pagina.is_visible("#fecha-evento-unica")

    pagina.fill("#fecha_evento", fecha)
    pagina.dispatch_event("#fecha_evento", "change")
    assert pagina.input_value("#fecha_inicio") == fecha
    assert pagina.input_value("#fecha_fin") == fecha

    opcion_periodo = pagina.locator(
        "#idPeriodo option", has_text="Período E2E"
    ).first
    pagina.select_option("#idPeriodo", opcion_periodo.get_attribute("value"))

    pagina.fill('input[name="evento_codigo"]', "EVT-E2E")
    pagina.fill('input[name="hora_inicio"]', "10:00")
    pagina.fill('input[name="hora_fin"]', "12:00")
    pagina.fill('input[name="cantidad_asistentes"]', "20")

    opcion_aula = pagina.locator(
        'select[name="id_aula"] option', has_text="Aula E2E"
    ).first
    pagina.select_option(
        'select[name="id_aula"]', opcion_aula.get_attribute("value")
    )

    pagina.locator('form#form-asignacion button[type="submit"]').click()
    pagina.wait_for_url(re.compile(r".*/asignaciones$"), timeout=10000)
    assert "EVT-E2E" in pagina.content()


def _verificar_calendario(pagina: Any, base: str) -> None:
    """Verifica el evento y su tooltip en el calendario."""
    pagina.goto(base + "/calendario", wait_until="load")
    pagina.wait_for_selector(".fc-event", timeout=10000)
    eventos = pagina.locator(".fc-event", has_text="EVT-E2E")
    assert eventos.count() >= 1
    titulo = eventos.first.get_attribute("title") or ""
    assert "Aula E2E" in titulo
    assert "Modalidad" in titulo
    pagina.screenshot(
        path=str(ARTEFACTOS / "evento_e2e.png"),
        full_page=True,
    )


def _verificar_solo_eventos(pagina: Any, base: str) -> None:
    """Verifica que el check no se muestre para una materia de grado."""
    pagina.goto(base + "/asignaciones/nueva", wait_until="load")
    assert not pagina.is_visible("#campo-evento-unico")
    pagina.select_option("#tipo_uso", "grado")
    assert not pagina.is_visible("#campo-evento-unico")


def _probar_evento(base: str, fecha: str) -> None:
    """Ejecuta el flujo de evento de un solo día en el navegador."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit(
            "Falta Playwright en el Python que ejecuta esta prueba. "
            "Instalalo con `pip install playwright`."
        ) from error

    ARTEFACTOS.mkdir(parents=True, exist_ok=True)
    canal = os.environ.get("PLAYWRIGHT_CHANNEL", "msedge")

    with sync_playwright() as playwright:
        navegador = playwright.chromium.launch(channel=canal, headless=True)
        pagina = navegador.new_page(viewport={"width": 1400, "height": 900})
        _completar_formulario(pagina, base, fecha)
        _verificar_calendario(pagina, base)
        _verificar_solo_eventos(pagina, base)
        navegador.close()


def main() -> None:
    """Levanta el servidor, ejecuta la prueba y apaga el servidor."""
    puerto = _puerto_libre()
    base = f"http://127.0.0.1:{puerto}"
    ARTEFACTOS.mkdir(parents=True, exist_ok=True)
    log_path = ARTEFACTOS / "servidor.log"
    entorno = {**os.environ, "SGA_E2E_PORT": str(puerto)}
    with open(log_path, "w", encoding="utf-8") as log:
        proceso = subprocess.Popen(
            [_python_sga(), str(SERVIDOR)],
            cwd=str(RAIZ),
            stdout=log,
            stderr=subprocess.STDOUT,
            env=entorno,
            text=True,
        )
        try:
            _esperar_servidor(base, proceso)
            _probar_evento(base, date.today().isoformat())
            print("OK: evento de un solo día verificado con Playwright.")
        finally:
            proceso.terminate()
            try:
                proceso.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proceso.kill()


if __name__ == "__main__":
    main()
