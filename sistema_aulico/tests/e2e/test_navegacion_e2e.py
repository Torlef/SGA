"""E2E de navegacion: rutas, consola limpia y sin desborde horizontal."""

from __future__ import annotations

import pytest

from tests.e2e import soporte

pytestmark = pytest.mark.e2e

RUTAS = (
    "/",
    "/aulas",
    "/asignaciones",
    "/calendario",
    "/conflictos",
    "/docentes",
    "/materias",
    "/reportes",
)
ANCHO_CHICO = 1024


def test_navegacion_sin_errores(servidor_e2e, pagina_e2e, errores_consola):
    pagina = pagina_e2e
    pagina.set_viewport_size({"width": ANCHO_CHICO, "height": 800})

    for ruta in RUTAS:
        respuesta = pagina.goto(servidor_e2e + ruta, wait_until="load")
        assert respuesta is not None, ruta
        assert respuesta.status == 200, ruta
        contenido = pagina.content()
        assert "{{" not in contenido, ruta
        assert "{%" not in contenido, ruta
        soporte.sin_desborde(pagina, ruta)

    assert errores_consola == []
