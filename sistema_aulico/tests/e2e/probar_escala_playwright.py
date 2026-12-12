"""Revisa la interfaz con 300 materias y 300 docentes en navegador real."""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
ARTEFACTOS = Path(__file__).resolve().parent / "artifacts" / "escala"
SERVIDOR = Path(__file__).resolve().parent / "servidor_escala.py"


def _python_sga() -> str:
    """Obtiene el Python del entorno virtual del SGA."""
    configurado = os.environ.get("SGA_PYTHON")
    if configurado:
        return configurado
    for relativo in ("venv/Scripts/python.exe", "venv/bin/python"):
        ruta = RAIZ / relativo
        if ruta.exists():
            return str(ruta)
    raise SystemExit("No se encontró el Python del venv.")


def _puerto_libre() -> int:
    """Obtiene un puerto libre en loopback."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as socket_libre:
        socket_libre.bind(("127.0.0.1", 0))
        return int(socket_libre.getsockname()[1])


def _esperar_servidor(base: str, proceso: subprocess.Popen) -> None:
    """Espera hasta que el servidor temporal responda."""
    for _ in range(90):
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


def _sin_desborde(pagina: Any, ruta: str) -> None:
    """Comprueba que la página no desborde horizontalmente."""
    desborde = pagina.evaluate(
        "document.documentElement.scrollWidth - window.innerWidth"
    )
    if desborde > 1:
        raise AssertionError(f"{ruta}: desborde horizontal de {desborde}px")


def _probar_asignacion(pagina: Any, base: str) -> None:
    """Verifica el buscador de materias con 300 opciones."""
    pagina.goto(base + "/asignaciones/nueva", wait_until="load")
    pagina.fill("#materia_buscar", "Materia de prueba 250")
    pagina.wait_for_selector(".buscador-opcion", timeout=10000)
    opcion = pagina.locator(".buscador-opcion", has_text="INF250").first
    assert opcion.is_visible()
    opcion.click()
    assert pagina.input_value("#materia_buscar") == "INF250"
    assert "Materia de prueba 250" in pagina.text_content(
        "#materia-seleccionada"
    )
    assert "INF250" in pagina.text_content("#resumen-materia")
    pagina.keyboard.press("Control+K")
    assert pagina.evaluate("document.activeElement.id") == "materia_buscar"
    pagina.reload(wait_until="load")
    assert (
        "INF250"
        in pagina.locator(
            "#materias-recientes .chip-filtro"
        ).first.text_content()
    )
    pagina.locator("#materias-recientes .chip-filtro").first.click()
    assert pagina.input_value("#materia_buscar") == "INF250"
    caja = pagina.locator("#materia-resultados").bounding_box()
    assert caja is None or caja["y"] + caja["height"] <= 900
    _sin_desborde(pagina, "/asignaciones/nueva")
    pagina.screenshot(
        path=str(ARTEFACTOS / "asignacion_materia.png"), full_page=True
    )


def _probar_multiple(pagina: Any, base: str) -> None:
    """Verifica el buscador del formulario de varias sesiones."""
    pagina.goto(base + "/asignaciones/nueva-multiple", wait_until="load")
    pagina.fill("#multiple-materia", "INF251")
    pagina.wait_for_selector(".buscador-opcion", timeout=10000)
    opcion = pagina.locator(".buscador-opcion", has_text="INF251").first
    opcion.click()
    assert pagina.input_value("#multiple-materia") == "INF251"
    _sin_desborde(pagina, "/asignaciones/nueva-multiple")
    pagina.screenshot(
        path=str(ARTEFACTOS / "asignacion_multiple.png"), full_page=True
    )


def _probar_materias(pagina: Any, base: str) -> None:
    """Verifica búsqueda, chips y paginación de materias."""
    pagina.goto(base + "/materias?q=INF250", wait_until="load")
    contenido = pagina.content()
    assert "INF250" in contenido
    assert "Materia de prueba 250" in contenido
    assert pagina.locator(".chip-filtro").count() == 1
    assert "INF250" in pagina.locator(".chip-filtro").first.text_content()
    _sin_desborde(pagina, "/materias")
    pagina.screenshot(path=str(ARTEFACTOS / "materias.png"), full_page=True)
    pagina.goto(base + "/materias", wait_until="load")
    assert "Página 1 de 12" in pagina.content()


def _probar_masivas(pagina: Any, base: str) -> None:
    """Verifica la barra fija y la selección de todo lo filtrado."""
    pagina.goto(base + "/asignaciones", wait_until="load")
    primera = pagina.locator('input[name="ids"]').first
    primera.check()
    assert pagina.locator("#formMasivo").is_visible()
    pagina.locator('[data-accion="seleccionarTodoFiltrado"]').click()
    texto = pagina.text_content("#contadorSeleccion")
    assert "Todas las" in texto
    _sin_desborde(pagina, "/asignaciones")
    pagina.screenshot(
        path=str(ARTEFACTOS / "asignaciones_masivas.png"),
        full_page=True,
    )


def _probar_docentes(pagina: Any, base: str) -> None:
    """Verifica la búsqueda de docentes y la paginación."""
    pagina.goto(base + "/docentes?q=docente", wait_until="load")
    assert "docente" in pagina.content().lower()
    assert pagina.locator(".tabla-scroll-wrap.mas-filas").count() >= 1
    _sin_desborde(pagina, "/docentes")
    pagina.screenshot(path=str(ARTEFACTOS / "docentes.png"), full_page=True)


def _probar_carreras(pagina: Any, base: str) -> None:
    """Verifica listas filtrables de materias y docentes."""
    pagina.goto(base + "/carreras/nueva", wait_until="load")
    assert pagina.locator("#lista-materias-carrera label").count() == 300
    assert pagina.locator("#lista-docentes-carrera label").count() == 300
    pagina.fill(
        'input[data-filtro-lista="lista-materias-carrera"]',
        "Materia de prueba 250",
    )
    visibles = pagina.locator("#lista-materias-carrera label:visible")
    assert visibles.count() == 1
    assert "INF250" in visibles.first.text_content()
    pagina.locator(".boton-selector").first.click()
    pagina.wait_for_selector(".modal-overlay.visible", timeout=5000)
    pagina.fill(".modal-buscar", "INF250")
    pagina.locator("[data-modal-visible]").click()
    pagina.locator("[data-modal-aplicar]").click()
    assert pagina.locator(".modal-overlay.visible").count() == 0
    assert (
        pagina.locator(
            '#lista-materias-carrera input[type="checkbox"]:checked'
        ).count()
        == 1
    )
    _sin_desborde(pagina, "/carreras/nueva")
    pagina.screenshot(path=str(ARTEFACTOS / "carreras.png"), full_page=True)


def _probar_dictados(pagina: Any, base: str) -> None:
    """Verifica el listado de dictados."""
    pagina.goto(base + "/dictados", wait_until="load")
    assert "Dictados" in pagina.content()
    assert pagina.locator("tbody tr").count() >= 1
    _sin_desborde(pagina, "/dictados")
    pagina.screenshot(path=str(ARTEFACTOS / "dictados.png"), full_page=True)


def _probar_reportes(pagina: Any, base: str) -> None:
    """Verifica los filtros académicos del reporte."""
    pagina.goto(base + "/reportes", wait_until="load")
    for selector in (
        "#reporte-carrera",
        "#reporte-anio",
        "#reporte-tipo",
        "#reporte-modalidad",
        "#reporte-docente",
        "#reporte-docente-carrera",
    ):
        assert pagina.locator(selector).count() == 1
    _sin_desborde(pagina, "/reportes")
    pagina.screenshot(path=str(ARTEFACTOS / "reportes.png"), full_page=True)


def _probar_calendario(pagina: Any, base: str) -> None:
    """Verifica que el calendario cargue con muchas asignaciones."""
    pagina.goto(base + "/calendario", wait_until="load")
    pagina.wait_for_selector(".fc-event", timeout=15000)
    assert pagina.locator(".fc-event").count() >= 1
    assert pagina.locator(".fc-daygrid-more-link").count() >= 1
    _sin_desborde(pagina, "/calendario")
    pagina.screenshot(path=str(ARTEFACTOS / "calendario.png"), full_page=True)


def _probar(base: str) -> None:
    """Ejecuta la revisión completa en navegador."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit(
            "Falta Playwright en el Python que ejecuta esta prueba."
        ) from error

    ARTEFACTOS.mkdir(parents=True, exist_ok=True)
    canal = os.environ.get("PLAYWRIGHT_CHANNEL", "msedge")
    errores: list[str] = []
    with sync_playwright() as playwright:
        navegador = playwright.chromium.launch(channel=canal, headless=True)
        pagina = navegador.new_page(viewport={"width": 1400, "height": 900})
        pagina.on(
            "console",
            lambda mensaje: (
                errores.append(mensaje.text)
                if mensaje.type == "error"
                else None
            ),
        )
        pagina.on("pageerror", lambda error: errores.append(str(error)))
        for prueba in (
            _probar_asignacion,
            _probar_multiple,
            _probar_materias,
            _probar_masivas,
            _probar_docentes,
            _probar_carreras,
            _probar_dictados,
            _probar_reportes,
            _probar_calendario,
        ):
            prueba(pagina, base)
        navegador.close()
    if errores:
        raise AssertionError("Errores de navegador:\n" + "\n".join(errores))


def main() -> None:
    """Levanta el servidor, ejecuta la revisión y lo apaga."""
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
            _probar(base)
            print("OK: interfaz revisada con 300 materias y 300 docentes.")
        finally:
            proceso.terminate()
            try:
                proceso.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proceso.kill()


if __name__ == "__main__":
    sys.exit(main())
