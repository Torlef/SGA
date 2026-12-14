"""Pruebas de interfaz renderizada (sin navegador)."""


class TestFormularios:
    """Verifica que los formularios expongan los controles esperados."""

    def test_listado_materias_tiene_filtro_y_columna_anio_plan(
        self, client, seed_data, carrera_materia_periodo
    ):

        html = client.get("/materias").get_data(as_text=True)

        assert 'name="anioPlan"' in html

        assert "Año de plan" in html

        assert "Año plan" in html

    def test_formulario_materia_tiene_modalidad_obligatoria(
        self, client, seed_data, carrera_materia_periodo
    ):

        html = client.get("/materias/nueva").get_data(as_text=True)

        assert 'name="modalidad"' in html

        assert "Presencial" in html

        assert "Virtual" in html

        assert "Híbrida" in html

        assert "required" in html

    def test_meta_csrf_tiene_un_token_real(self, client, seed_data):

        import re

        html = client.get("/asignaciones/nueva").get_data(as_text=True)

        coincidencia = re.search(
            r'<meta name="csrf-token" content="([^"]+)"', html
        )

        assert coincidencia

        token = coincidencia.group(1)

        assert token

        assert "function" not in token

    def test_formulario_asignacion_tiene_evento_de_un_dia(
        self, client, seed_data, carrera_materia_periodo
    ):

        html = client.get("/asignaciones/nueva").get_data(as_text=True)

        assert "Evento de un solo día" in html

        assert 'name="evento_dia_especifico"' in html

        assert 'name="fecha_evento"' in html

        assert "toggleEventoUnico" in html

        assert 'data-sugerencias-url="/api/sugerir_aulas"' in html

    def test_formulario_asignacion_tiene_buscador_de_materias(
        self, client, seed_data
    ):
        html = client.get("/asignaciones/nueva").get_data(as_text=True)

        for texto in (
            'id="materia_buscar"',
            'id="materia-filtro-carrera"',
            'id="materia-filtro-anio"',
            'id="materias-busqueda"',
            "inicializarBuscadorMaterias",
            "data-filtro-select",
            "validarMateriaSeleccionada",
            "materia-error",
            "Crear materia",
            "resumen-asignacion",
            "actualizarResumenAsignacion",
            'aria-keyshortcuts="Control+K"',
            "seccion-plegable",
            "comisiones-dictado",
        ):
            assert texto in html

    def test_formulario_asignacion_oculta_campos_por_tipo_uso(
        self, client, seed_data
    ):
        html = client.get("/asignaciones/nueva").get_data(as_text=True)

        assert "data-solo-materia" in html
        assert "data-solo-evento" in html
        assert "aplicarTipoUso" in html
        assert "RF-16" not in html
        assert "No impide guardar la asignación" in html

    def test_formulario_multiple_oculta_campos_por_tipo_uso(
        self, client, seed_data
    ):
        html = client.get("/asignaciones/nueva-multiple").get_data(as_text=True)

        assert "data-solo-materia" in html
        assert "data-solo-evento" in html
        assert "aplicarTipoUsoMultiple" in html
        assert 'name="evento_codigo"' in html

    def test_formulario_asignacion_tiene_periodo_y_frecuencia(
        self, client, seed_data, carrera_materia_periodo
    ):

        html = client.get("/asignaciones/nueva").get_data(as_text=True)

        assert 'name="idPeriodo"' in html

        assert 'name="frecuencia_semanas"' in html

        assert "materias-disponibles" in html

        assert "autocompletarFechas" in html

    def test_formulario_asignacion_agrupa_aulas_por_locacion(
        self, client, seed_data, aula_con_equipamiento
    ):
        html = client.get("/asignaciones/nueva").get_data(as_text=True)

        assert "<optgroup" in html
        assert 'label="Anasagasti"' in html
        assert 'data-locacion="Anasagasti"' in html
        assert 'name="id_aula" id="id_aula"' in html
        assert 'data-filtro-select="id_aula"' not in html

    def test_formulario_multiple_tiene_sesiones_dinamicas(
        self, client, seed_data, carrera_materia_periodo
    ):

        html = client.get("/asignaciones/nueva-multiple").get_data(as_text=True)

        assert "Cargar varias sesiones" in html

        assert 'name="dia_semana[]"' in html

        assert 'name="modalidad[]"' in html

        assert 'name="frecuencia_semanas[]"' in html

        assert 'name="fecha_inicio[]"' in html

        assert 'name="fecha_fin[]"' in html

        assert "Agregar sesión" in html

        assert "plantilla-sesion" in html

    def test_pagina_periodos_tiene_fechas(self, client, seed_data):

        html = client.get("/periodos").get_data(as_text=True)

        assert "Nuevo período" in html

        assert 'name="fecha_inicio"' in html

        assert 'name="fecha_fin"' in html


class TestFiltrosInterfaz:
    """Verifica los filtros visibles de asignaciones y calendario."""

    def test_lista_asignaciones_tiene_filtro_sin_aula(self, client, seed_data):

        html = client.get("/asignaciones").get_data(as_text=True)

        assert "Cargar varias sesiones" in html

        assert "Solo sin aula" in html

        assert 'name="sin_aula"' in html

    def test_calendario_limita_eventos_por_dia(self, client, seed_data):
        html = client.get("/calendario").get_data(as_text=True)

        assert "dayMaxEvents" in html
        assert "moreLinkText" in html
        assert "más" in html
        assert "data-resumen-filtros" in html

    def test_calendario_tiene_filtro_sin_aula_y_tooltip(
        self, client, seed_data
    ):

        html = client.get("/calendario?sin_aula=1").get_data(as_text=True)

        assert "Solo sin aula" in html

        assert "params.set('sin_aula', '1')" in html

        assert 'data-eventos-url="/api/asignaciones/json"' in html

        assert "eventDidMount" in html

        assert "info.el.title" in html

        assert "Modalidad:" in html

    def test_filtro_sin_aula_en_listado(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):

        from datetime import date

        from data.modelos import Asignacion, db

        aula = aula_con_equipamiento["aula"]

        carrera = carrera_materia_periodo["carrera"]

        periodo = carrera_materia_periodo["periodo"]

        base = {
            "tipo_uso": "grado",
            "dia_semana": 2,
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": date(2025, 8, 5),
            "fecha_fin": date(2025, 8, 26),
            "cantidad_asistentes": 10,
            "idCarrera": carrera.idCarrera,
            "idPeriodo": periodo.idPeriodo,
        }

        db.session.add(
            Asignacion(
                **base,
                materia_codigo="CONAULA",
                id_aula=aula.id_aula,
                virtualizada=False,
                modalidad="presencial",
            )
        )

        db.session.add(
            Asignacion(
                **base,
                materia_codigo="SINAULA",
                id_aula=None,
                virtualizada=True,
                modalidad="virtual",
            )
        )

        db.session.commit()

        html = client.get("/asignaciones?sin_aula=1").get_data(as_text=True)

        assert "SINAULA" in html

        assert "CONAULA" not in html

    def test_filtro_sin_aula_en_calendario(
        self, client, seed_data, carrera_materia_periodo, aula_con_equipamiento
    ):

        from datetime import date

        from data.modelos import Asignacion, db

        aula = aula_con_equipamiento["aula"]

        carrera = carrera_materia_periodo["carrera"]

        periodo = carrera_materia_periodo["periodo"]

        base = {
            "tipo_uso": "grado",
            "dia_semana": 2,
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": date(2025, 8, 5),
            "fecha_fin": date(2025, 8, 26),
            "cantidad_asistentes": 10,
            "idCarrera": carrera.idCarrera,
            "idPeriodo": periodo.idPeriodo,
        }

        db.session.add(
            Asignacion(
                **base,
                materia_codigo="CONAULA",
                id_aula=aula.id_aula,
                virtualizada=False,
                modalidad="presencial",
            )
        )

        db.session.add(
            Asignacion(
                **base,
                materia_codigo="SINAULA",
                id_aula=None,
                virtualizada=True,
                modalidad="virtual",
            )
        )

        db.session.commit()

        data = client.get("/api/asignaciones/json?sin_aula=1").get_json()

        codigos = {
            evento["extendedProps"]["codigo"] for evento in data["eventos"]
        }

        assert codigos == {"SINAULA"}


def test_menu_agrupa_secciones_y_muestra_carreras(client, seed_data):
    html = client.get("/carreras").get_data(as_text=True)

    assert 'id="sidebarToggle"' in html
    assert 'class="sidebar-group' in html
    assert "Espacios" in html
    assert "Académico" in html
    assert "Programación" in html
    assert "Exportar CSV" in html
    assert 'href="/carreras"' in html
    assert 'class="encabezado-pagina"' in html


def test_menu_abre_el_grupo_activo_y_muestra_logo(client, seed_data):
    html = client.get("/locaciones").get_data(as_text=True)

    assert "sidebar-group activo abierto" in html
    assert 'aria-expanded="true"' in html
    assert "UNRN" in html
    assert "&copy; 2026 UNRN" in html
    assert 'class="tabla-scroll"' in html


def test_interfaz_ofrece_temas_claro_y_oscuro(client, seed_data):
    html = client.get("/locaciones").get_data(as_text=True)

    assert 'id="selectorTema"' in html
    assert 'role="switch"' in html
    assert 'aria-checked="false"' in html
    assert "Activar tema oscuro" in html
    assert "theme-icon-sol" in html
    assert "theme-icon-luna" in html
    assert "Automático" not in html
    assert "Alto contraste" not in html
    assert "sga-tema" in html


def test_interfaz_accesibilidad(client, seed_data):
    html = client.get("/locaciones").get_data(as_text=True)

    assert '[data-theme="dark"]' in html
    assert 'aria-live="polite"' in html
    assert "prefers-reduced-motion" in html


def test_logo_unrn_visible_en_tema_oscuro(client, seed_data):
    html = client.get("/").get_data(as_text=True)

    assert "filter: brightness(0) invert(1)" in html
    assert "height: 50px" in html


def test_calendario_ofrece_exportacion_ics(
    client, seed_data, carrera_materia_periodo
):
    html = client.get("/calendario").get_data(as_text=True)

    assert "Exportar .ics" in html
    assert "/calendario/exportar.ics" in html
    assert "Imprimir" in html
    assert "--fc-page-bg-color" in html
    assert "--fc-button-bg-color" in html


def test_calendario_con_filtro_genera_url_ics(client, seed_data):
    locacion = seed_data["locaciones"][0]
    html = client.get(f"/calendario?locacion={locacion.id_locacion}").get_data(
        as_text=True
    )

    assert f"locacion={locacion.id_locacion}" in html


def test_pagina_ayuda_integrada(client, seed_data):
    html = client.get("/ayuda").get_data(as_text=True)

    for texto in (
        "Ayuda del sistema",
        "Inicio y panel general",
        "Materia, asignación y eventos",
        "Códigos, legajos y datos de contacto",
        "Búsqueda y filtros con muchos datos",
        "Recursadas",
        "Diagnóstico de datos",
        "Importación desde Excel y planilla de docentes",
        "Reportes y respaldos",
        "Tema claro y oscuro",
        "tests/fixtures/xlsx/README.md",
        'href="/ayuda" class="active"',
    ):
        assert texto in html


def test_menu_ubica_ayuda_debajo_de_respaldos(client, seed_data):
    html = client.get("/").get_data(as_text=True)

    assert html.index(">Respaldos<") < html.index(">Ayuda<")


def test_calendario_integra_mes_y_anio_en_el_titulo(client, seed_data):
    html = client.get("/calendario").get_data(as_text=True)

    assert "navegacion-calendario" not in html
    assert "titulo-calendario" in html
    assert "calendarioMes" in html
    assert "calendarioAnio" in html
    assert ".fc-col-header-cell:first-child" in html
    assert "background-size: 100% 100%" in html
    assert ".fc-daygrid-day:hover .fc-daygrid-day-frame" in html


def test_asignaciones_y_calendario_filtran_por_materia(client, seed_data):
    html_asignaciones = client.get("/asignaciones").get_data(as_text=True)
    assert 'id="filtro-asignacion-materia"' in html_asignaciones
    assert 'name="materia"' in html_asignaciones

    html_calendario = client.get("/calendario").get_data(as_text=True)
    assert 'id="filtro-calendario-materia"' in html_calendario
    assert 'name="materia"' in html_calendario


def test_formulario_asignacion_muestra_dictados_y_sin_sugerencia(
    client, seed_data
):
    html = client.get("/asignaciones/nueva").get_data(as_text=True)

    assert "Aulas sugeridas" in html
    assert "[SUGERENCIA]" not in html
    assert 'id="materia_id"' in html
    assert "dictados-datos" in html


def test_materia_sin_codigo_se_muestra_y_el_diagnostico_la_informa(
    client, app, carrera_materia_periodo
):
    from data.modelos import Materia, db

    carrera = carrera_materia_periodo["carrera"]
    materia = Materia(
        codigoSiu=None,
        nombre="Materia sin código visible",
        idCarrera=carrera.idCarrera,
        modalidad="presencial",
    )
    db.session.add(materia)
    db.session.commit()

    html_materias = client.get("/materias").get_data(as_text=True)
    assert "Sin código" in html_materias
    assert "Materia sin código visible" in html_materias

    html_diagnostico = client.get("/diagnostico").get_data(as_text=True)
    assert "sin código" in html_diagnostico.lower()
