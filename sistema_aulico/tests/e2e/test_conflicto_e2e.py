"""E2E de la regla RN-01 visible en la pantalla de asignaciones."""

from __future__ import annotations

import re
from datetime import date, timedelta

import pytest

pytestmark = pytest.mark.e2e


def _fecha_habil():
    """Obtiene un dia de semana dentro del mes actual.

    Returns:
        date: Fecha de lunes a viernes del mes en curso.
    """
    fecha = date.today().replace(day=1)
    while fecha.weekday() >= 5:
        fecha += timedelta(days=1)
    return fecha


def _crear_evento(pagina, base, codigo, fecha):
    """Completa y envia el formulario de un evento de un solo dia.

    Args:
        pagina: Pagina de Playwright.
        base: URL base del servidor.
        codigo: Codigo del evento.
        fecha: Fecha ISO del evento.
    """
    pagina.goto(base + "/asignaciones/nueva", wait_until="load")
    pagina.select_option("#tipo_uso", "evento")
    pagina.check("#evento_dia_especifico")
    pagina.fill("#fecha_evento", fecha)
    pagina.dispatch_event("#fecha_evento", "change")
    opcion = pagina.locator("#idPeriodo option", has_text="Período E2E").first
    pagina.select_option("#idPeriodo", opcion.get_attribute("value"))
    pagina.fill('input[name="evento_codigo"]', codigo)
    pagina.fill('input[name="hora_inicio"]', "10:00")
    pagina.fill('input[name="hora_fin"]', "12:00")
    pagina.fill('input[name="cantidad_asistentes"]', "20")
    aula = pagina.locator(
        'select[name="id_aula"] option', has_text="Aula E2E"
    ).first
    pagina.select_option('select[name="id_aula"]', aula.get_attribute("value"))
    pagina.locator('form#form-asignacion button[type="submit"]').click()


def test_conflicto_de_aula_bloquea_la_segunda_asignacion(
    servidor_e2e, pagina_e2e
):
    pagina = pagina_e2e
    fecha = _fecha_habil().isoformat()

    with pagina.expect_navigation(timeout=30000):
        _crear_evento(pagina, servidor_e2e, "EVT-BASE", fecha)
    pagina.wait_for_url(re.compile(r".*/asignaciones$"), timeout=30000)
    assert "EVT-BASE" in pagina.content()

    _crear_evento(pagina, servidor_e2e, "EVT-CONFLICTO", fecha)
    pagina.wait_for_selector(".resumen-errores", timeout=30000)
    assert "ocupada" in pagina.locator(".resumen-errores").inner_text().lower()

    pagina.goto(servidor_e2e + "/asignaciones", wait_until="load")
    assert "EVT-CONFLICTO" not in pagina.content()
