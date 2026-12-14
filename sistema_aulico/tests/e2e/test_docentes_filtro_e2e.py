"""E2E del filtro de materias por carrera en el formulario de docente."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.e2e

NOMBRE_DOCENTE = "Docente Filtro E2E"
CARRERA_A = "Carrera E2E A"
CARRERA_B = "Carrera E2E B"
MATERIA_A = "Materia E2E A"
MATERIA_B = "Materia E2E B"


def _abrir_selector(pagina, indice):
    """Abre el modal de una lista multiple del formulario.

    Args:
        pagina: Pagina de Playwright.
        indice: Posicion del boton "Abrir selector" (0 carreras, 1 materias).

    Returns:
        Locator: Modal visible.
    """
    pagina.locator(".boton-selector").nth(indice).click()
    modal = pagina.locator(".modal-overlay.visible")
    modal.wait_for()
    return modal


def _etiqueta_materia(pagina, nombre):
    """Obtiene la etiqueta de una materia en la lista del formulario.

    Args:
        pagina: Pagina de Playwright.
        nombre: Nombre de la materia.

    Returns:
        Locator: Etiqueta de la materia.
    """
    return pagina.locator(
        "#lista-materias-docente label", has_text=nombre
    ).first


def _alternar_carrera(modal, nombre):
    """Obtiene el checkbox de una carrera dentro del modal.

    Args:
        modal: Modal visible de Playwright.
        nombre: Nombre de la carrera.

    Returns:
        Locator: Checkbox de la carrera.
    """
    return modal.locator("label", has_text=nombre).locator(
        'input[name="carreras"]'
    )


def _elegir_combo(pagina, input_id, texto):
    """Elige una opcion de un selector con busqueda.

    Args:
        pagina: Pagina de Playwright.
        input_id: ID del campo de busqueda del selector.
        texto: Texto de la opcion buscada.
    """
    entrada = pagina.locator("#" + input_id)
    entrada.click()
    entrada.fill(texto)
    pagina.locator(".combo.abierto .combo-opcion", has_text=texto).first.click()


def test_materia_filtra_docentes_por_carrera(
    servidor_e2e, pagina_e2e, errores_consola
):
    pagina = pagina_e2e

    pagina.goto(servidor_e2e + "/materias/nueva", wait_until="load")
    _elegir_combo(pagina, "combo-materia-carrera", CARRERA_A)
    assert pagina.locator(
        "#lista-docentes-materia label", has_text=NOMBRE_DOCENTE
    ).is_visible()
    assert not pagina.locator(
        "#lista-docentes-materia label", has_text="Docente E2E B"
    ).is_visible()

    _elegir_combo(pagina, "combo-materia-carrera", "Carrera E2E C")
    aviso = pagina.locator("#aviso-docentes-materia").inner_text()
    assert "No hay docentes asignados a Carrera E2E C" in aviso
    assert "Asignar docentes a la carrera" in aviso
    assert errores_consola == []


def test_dictado_filtra_docentes_por_carrera(
    servidor_e2e, pagina_e2e, errores_consola
):
    pagina = pagina_e2e

    pagina.goto(servidor_e2e + "/dictados/nuevo", wait_until="load")
    _elegir_combo(pagina, "combo-dictado-materia", MATERIA_A)
    pagina.locator("#combo-dictado-docente").click()
    opciones = pagina.locator(".combo.abierto .combo-opcion").all_inner_texts()
    assert any(NOMBRE_DOCENTE in opcion for opcion in opciones)
    assert not any("Docente E2E B" in opcion for opcion in opciones)

    _elegir_combo(pagina, "combo-dictado-materia", "Materia E2E C")
    aviso = pagina.locator("#aviso-docente-dictado").inner_text()
    assert "No hay docentes asignados a Carrera E2E C" in aviso
    assert errores_consola == []


def test_periodo_permite_buscar_y_crear_un_anio_futuro(
    servidor_e2e, pagina_e2e, errores_consola
):
    pagina = pagina_e2e
    pagina.goto(servidor_e2e + "/asignaciones/nueva", wait_until="load")
    entrada = pagina.locator("#combo-idPeriodo")
    entrada.click()
    entrada.fill("2028")
    enlace = pagina.locator(".combo.abierto .combo-vacio a")
    assert "Crear período 2028" in enlace.inner_text()
    assert "anio=2028" in enlace.get_attribute("href")
    assert errores_consola == []


def test_filtro_de_materias_por_carrera(
    servidor_e2e, pagina_e2e, errores_consola
):
    pagina = pagina_e2e
    pagina.goto(
        servidor_e2e + "/docentes?q=Docente+Filtro+E2E", wait_until="load"
    )
    pagina.locator('a[title="Editar docente"]').first.click()
    pagina.wait_for_selector("#lista-materias-docente")

    etiquetaA = _etiqueta_materia(pagina, MATERIA_A)
    etiquetaB = _etiqueta_materia(pagina, MATERIA_B)
    assert NOMBRE_DOCENTE in pagina.content()
    assert etiquetaA.is_visible()
    assert not etiquetaB.is_visible()
    assert errores_consola == []


def test_modal_de_carreras_aplica_el_filtro_de_materias(
    servidor_e2e, pagina_e2e, errores_consola
):
    pagina = pagina_e2e
    pagina.goto(
        servidor_e2e + "/docentes?q=Docente+Filtro+E2E", wait_until="load"
    )
    pagina.locator('a[title="Editar docente"]').first.click()
    pagina.wait_for_selector("#lista-materias-docente")

    etiquetaA = _etiqueta_materia(pagina, MATERIA_A)
    etiquetaB = _etiqueta_materia(pagina, MATERIA_B)
    modalMaterias = _abrir_selector(pagina, 1)
    modalMaterias.locator("[data-modal-visible]").click()
    modalMaterias.locator("[data-modal-aplicar]").click()
    assert etiquetaA.locator('input[name="materias"]').is_checked()
    assert not etiquetaB.locator('input[name="materias"]').is_checked()

    modalCarreras = _abrir_selector(pagina, 0)
    _alternar_carrera(modalCarreras, CARRERA_B).check()
    modalCarreras.locator("[data-modal-aplicar]").click()
    assert etiquetaB.is_visible()

    modalCarreras = _abrir_selector(pagina, 0)
    _alternar_carrera(modalCarreras, CARRERA_A).uncheck()
    modalCarreras.locator("[data-modal-aplicar]").click()
    assert not etiquetaA.is_visible()
    assert etiquetaB.is_visible()
    assert not etiquetaA.locator('input[name="materias"]').is_checked()
    aviso = pagina.locator("#aviso-materias-docente").inner_text()
    assert "Se desmarcó 1 materia" in aviso
    assert errores_consola == []
