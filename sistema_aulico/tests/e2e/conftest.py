"""Fixtures de las pruebas E2E con Playwright."""

from __future__ import annotations

from typing import Any

import pytest
from playwright.sync_api import sync_playwright

from tests.e2e import soporte


@pytest.fixture(scope="session")
def servidor_e2e(tmp_path_factory):
    """Levanta el servidor temporal con una base de datos propia.

    Args:
        tmp_path_factory: Fabrica de directorios temporales de pytest.

    Yields:
        str: URL base del servidor.
    """
    directorio = tmp_path_factory.mktemp("sga_e2e")
    puerto = soporte.puerto_libre()
    proceso = soporte.lanzar_servidor(puerto, directorio=str(directorio))
    try:
        soporte.esperar_servidor(puerto, proceso)
        yield f"http://127.0.0.1:{puerto}"
    finally:
        soporte.detener_servidor(proceso)


@pytest.fixture(scope="session")
def navegador_e2e():
    """Inicia Playwright con el Edge del sistema en modo headless.

    Yields:
        Browser: Navegador listo para crear contextos.
    """
    playwright = sync_playwright().start()
    navegador = playwright.chromium.launch(
        channel=soporte.canal_navegador(),
        headless=True,
    )
    try:
        yield navegador
    finally:
        navegador.close()
        playwright.stop()


@pytest.fixture
def errores_consola():
    """Acumula errores de consola y de pagina del test actual.

    Returns:
        list: Lista vacia que el fixture de pagina completa.
    """
    return []


@pytest.fixture
def pagina_e2e(navegador_e2e, errores_consola, request):
    """Crea una pagina nueva y captura su consola.

    Args:
        navegador_e2e: Navegador de la sesion.
        errores_consola: Lista donde se acumulan los errores.
        request: Solicitud de pytest del test actual.

    Yields:
        Page: Pagina de Playwright.
    """
    contexto = navegador_e2e.new_context(
        viewport={"width": 1400, "height": 900}
    )
    pagina = contexto.new_page()

    def _registrar_consola(mensaje: Any) -> None:
        if mensaje.type == "error":
            errores_consola.append(mensaje.text)

    def _registrar_error(error: Any) -> None:
        errores_consola.append(str(error))

    pagina.on("console", _registrar_consola)
    pagina.on("pageerror", _registrar_error)
    try:
        yield pagina
    finally:
        reporte = getattr(request.node, "rep_call", None)
        if reporte is not None and reporte.failed:
            soporte.guardar_captura(pagina, f"fallo_{request.node.name}")
        contexto.close()


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    """Guarda el resultado de cada fase del test.

    Args:
        item: Test en ejecucion.
        call: Fase ejecutada.
    """
    resultado = yield
    reporte = resultado.get_result()
    setattr(item, f"rep_{reporte.when}", reporte)
