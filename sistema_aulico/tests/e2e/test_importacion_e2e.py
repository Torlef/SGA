"""E2E del flujo completo de importacion academica."""

from __future__ import annotations

import re

import pytest

from tests.e2e import soporte

pytestmark = pytest.mark.e2e


def _importar_y_confirmar(pagina, base):
    planilla = soporte.fixture_computacion()

    pagina.goto(base + "/importar", wait_until="load")
    pagina.set_input_files('input[name="archivo"]', str(planilla))
    pagina.locator("#btnSubir").click()
    pagina.wait_for_selector("#tabla-comisiones", timeout=30000)

    contenido = pagina.content()
    assert "INGENIERÍA EN COMPUTACIÓN" in contenido
    assert "cuatrimestre 2026" in contenido
    assert "Programación I" in contenido

    with pagina.expect_navigation(timeout=30000):
        pagina.locator(
            'form[action*="confirmar"] button[type="submit"]'
        ).click()
    pagina.wait_for_url(re.compile(r".*/asignaciones$"), timeout=30000)
    return pagina.content()


def _descargar_reporte(pagina, base):
    pagina.goto(base + "/reportes", wait_until="load")
    pagina.select_option("#reporte-periodo", label="1° cuatrimestre 2026")
    pagina.locator('input[name="locaciones"]').first.check()
    with pagina.expect_navigation(timeout=30000):
        pagina.locator('form[action*="generar"] button[type="submit"]').click()
    pagina.wait_for_selector('a[href*="/descargar"]', timeout=30000)
    with pagina.expect_download(timeout=30000) as descarga:
        pagina.locator('a[href*="/descargar"]').first.click()
    return descarga.value


def test_importacion_completa(servidor_e2e, pagina_e2e):
    pagina = pagina_e2e

    contenido = _importar_y_confirmar(pagina, servidor_e2e)
    assert "Importacion completada" in contenido
    assert "Programación I" in contenido

    pagina.goto(servidor_e2e + "/calendario", wait_until="load")
    pagina.wait_for_selector(".fc-event", timeout=30000)
    assert pagina.locator(".fc-event").count() >= 1

    archivo = _descargar_reporte(pagina, servidor_e2e)
    assert archivo.suggested_filename.endswith(".xlsx")
