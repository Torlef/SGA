"""Tests de regresion para correcciones puntuales del analisis de codigo.

Cubre los arreglos de bajo riesgo aplicados sobre:
    - Asignaciones virtuales sin aula
    - Edicion de asignaciones virtualizadas
    - Eliminacion de equipamiento en uso
    - Validaciones de servidor del formulario de asignacion
    - Colores deterministas y validacion hexadecimal
    - Migracion de esquema con Alembic
    - Unicidad de horarios y aulas
    - Conflictos por rango de fechas y movimiento de horario
"""

from datetime import date

from core.colores import (
    color_para_codigo as _color_para_codigo,
)
from core.colores import (
    es_color_valido as _es_color_valido,
)
from core.utilidades import _link_virtual_valido
from data.modelos import (
    Asignacion,
    Aula,
    AulaEquipamiento,
    Equipamiento,
    HorarioLocacion,
    Locacion,
    Periodo,
    db,
)
from modulos.programacion.logica import (
    deshacer_virtualizacion,
    detectar_conflictos_periodo,
    sugerir_horarios,
)
from modulos.programacion.validacion import _errores_datos_asignacion


def crear_asignacion_virtual():
    """Crea una asignacion virtual sin aula para los tests."""
    periodo = Periodo.query.first()
    if not periodo:
        periodo = Periodo(
            nombre="Periodo Test",
            anio=2025,
            cuatrimestre=2,
            fecha_inicio=date(2025, 7, 1),
            fecha_fin=date(2025, 12, 31),
        )
        db.session.add(periodo)
        db.session.flush()
    asignacion = Asignacion(
        id_aula=None,
        tipo_uso="grado",
        materia_codigo="VIR101",
        docente_responsable="Docente Virtual",
        dia_semana=1,
        hora_inicio="10:00",
        hora_fin="12:00",
        fecha_inicio=date(2025, 8, 4),
        fecha_fin=date(2025, 11, 28),
        cantidad_asistentes=20,
        virtualizada=True,
        idPeriodo=periodo.idPeriodo,
    )
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


class TestAsignacionesVirtuales:
    """Regresiones sobre asignaciones sin aula fisica."""

    def test_virtual_sin_aula_aparece_en_listado(self, client, seed_data):
        crear_asignacion_virtual()

        response = client.get("/asignaciones")

        assert response.status_code == 200
        assert b"VIR101" in response.data
        assert b"Sin aula" in response.data

    def test_virtual_sin_aula_aparece_en_csv(self, client, seed_data):
        crear_asignacion_virtual()

        response = client.get("/exportar/csv")

        assert response.status_code == 200
        assert b"VIR101" in response.data

    def test_deshacer_virtualizacion_sin_aula_falla(self, app, seed_data):
        asignacion = crear_asignacion_virtual()

        resultado = deshacer_virtualizacion(asignacion.id_asignacion)

        assert resultado["ok"] is False
        assert "no tiene aula" in resultado["mensaje"]


class TestEliminarEquipamiento:
    """Regresiones sobre equipamiento asociado a aulas."""

    def test_no_elimina_equipamiento_en_uso(
        self, client, aula_con_equipamiento
    ):
        equipamiento = aula_con_equipamiento["equipamiento"]

        response = client.post(
            f"/equipamientos/{equipamiento.id_equipamiento}/eliminar"
        )

        assert response.status_code == 302
        assert (
            db.session.get(Equipamiento, equipamiento.id_equipamiento)
            is not None
        )


class TestValidacionAsignacion:
    """Regresiones sobre validaciones de servidor."""

    def test_rechaza_fechas_invertidas(
        self, client, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        antes = Asignacion.query.count()

        response = client.post(
            "/asignaciones/nueva",
            data={
                "id_aula": str(aula.id_aula),
                "tipo_uso": "grado",
                "dia_semana": "1",
                "hora_inicio": "10:00",
                "hora_fin": "12:00",
                "fecha_inicio": "2025-11-28",
                "fecha_fin": "2025-08-04",
                "cantidad_asistentes": "20",
                "idPeriodo": str(periodo.idPeriodo),
            },
        )

        assert response.status_code == 200
        assert Asignacion.query.count() == antes

    def test_rechaza_asignacion_sin_periodo(
        self, client, aula_con_equipamiento
    ):
        aula = aula_con_equipamiento["aula"]
        antes = Asignacion.query.count()

        response = client.post(
            "/asignaciones/nueva",
            data={
                "id_aula": str(aula.id_aula),
                "tipo_uso": "grado",
                "materia_codigo": "SINPER",
                "dia_semana": "1",
                "hora_inicio": "10:00",
                "hora_fin": "12:00",
                "fecha_inicio": "2025-08-04",
                "fecha_fin": "2025-11-28",
                "cantidad_asistentes": "20",
            },
        )

        assert response.status_code == 200
        assert Asignacion.query.count() == antes
        assert "período" in response.get_data(as_text=True).lower()

    def test_editar_no_des_virtualiza_asignacion_con_aula(
        self, client, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        asignacion = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo=None,
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            virtualizada=True,
            fecha_virtualizacion=date(2025, 8, 4),
            idPeriodo=periodo.idPeriodo,
        )
        db.session.add(asignacion)
        db.session.commit()

        response = client.post(
            f"/asignaciones/{asignacion.id_asignacion}/editar",
            data={
                "id_aula": str(aula.id_aula),
                "tipo_uso": "grado",
                "materia_codigo": "",
                "evento_codigo": "",
                "docente_responsable": "Docente",
                "dia_semana": "1",
                "hora_inicio": "10:00",
                "hora_fin": "12:00",
                "fecha_inicio": "2025-08-04",
                "fecha_fin": "2025-11-28",
                "cantidad_asistentes": "20",
                "idPeriodo": str(periodo.idPeriodo),
            },
        )

        assert response.status_code == 302
        db.session.expire_all()
        actualizada = db.session.get(Asignacion, asignacion.id_asignacion)
        assert actualizada.virtualizada is True
        assert actualizada.fecha_virtualizacion == date(2025, 8, 4)


class TestFormulariosRefactorizados:
    """Regresiones sobre los helpers de alta y edicion."""

    def test_crear_locacion_guarda_horarios(self, client, seed_data):
        antes = HorarioLocacion.query.count()

        response = client.post(
            "/locaciones/nueva",
            data={
                "nombre": "Locacion Nueva",
                "direccion": "Calle 123",
                "dia_semana[]": ["1", "2"],
                "hora_apertura[]": ["08:00", "09:00"],
                "hora_cierre[]": ["18:00", "17:00"],
            },
        )

        assert response.status_code == 302
        locacion = Locacion.query.filter_by(nombre="Locacion Nueva").one()
        assert (
            HorarioLocacion.query.filter_by(
                id_locacion=locacion.id_locacion
            ).count()
            == 2
        )
        assert HorarioLocacion.query.count() == antes + 2

    def test_crear_aula_con_equipamiento(self, client, seed_data):
        locacion = seed_data["locaciones"][0]
        equipamiento = seed_data["equipamientos"][0]
        antes = Aula.query.count()

        response = client.post(
            "/aulas/nueva",
            data={
                "nombre": "Aula Nueva",
                "id_locacion": str(locacion.id_locacion),
                "capacidad": "35",
                "esPosgrado": "on",
                "equip_id[]": [str(equipamiento.id_equipamiento)],
                "equip_cantidad[]": ["2"],
            },
        )

        assert response.status_code == 302
        assert Aula.query.count() == antes + 1
        aula = Aula.query.filter_by(nombre="Aula Nueva").one()
        assert aula.esPosgrado is True
        assert (
            AulaEquipamiento.query.filter_by(id_aula=aula.id_aula).count() == 1
        )

    def test_crear_asignacion_valida(
        self, client, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        materia = carrera_materia_periodo["materia"]
        antes = Asignacion.query.count()

        response = client.post(
            "/asignaciones/nueva",
            data={
                "id_aula": str(aula.id_aula),
                "tipo_uso": "grado",
                "materia_codigo": materia.codigoSiu,
                "evento_codigo": "",
                "docente_responsable": "Docente",
                "dia_semana": "1",
                "hora_inicio": "10:00",
                "hora_fin": "12:00",
                "fecha_inicio": "2025-08-04",
                "fecha_fin": "2025-11-28",
                "cantidad_asistentes": "20",
                "idPeriodo": str(periodo.idPeriodo),
            },
        )

        assert response.status_code == 302
        assert Asignacion.query.count() == antes + 1
        creada = Asignacion.query.filter_by(
            materia_codigo=materia.codigoSiu
        ).one()
        assert creada.idPeriodo == periodo.idPeriodo


class TestMacrosDeFiltros:
    """Regresiones sobre los filtros compartidos entre plantillas."""

    def test_filtro_locacion_conserva_seleccion(self, client, seed_data):
        locacion = seed_data["locaciones"][1]

        response = client.get(f"/aulas?locacion={locacion.id_locacion}")

        assert response.status_code == 200
        assert f'value="{locacion.id_locacion}" selected' in response.get_data(
            as_text=True
        )

    def test_filtro_periodo_conserva_seleccion(
        self, client, seed_data, carrera_materia_periodo
    ):
        periodo = carrera_materia_periodo["periodo"]

        for ruta in ("/calendario", "/conflictos", "/aulas/estados"):
            response = client.get(f"{ruta}?periodo={periodo.idPeriodo}")
            assert response.status_code == 200
            assert f'value="{periodo.idPeriodo}" selected' in response.get_data(
                as_text=True
            ), ruta


class TestFuncionesAuxiliares:
    """Regresiones sobre helpers de validacion y colores."""

    def test_color_deterministico_y_hexadecimal(self):
        color = _color_para_codigo("B1234")

        assert color == _color_para_codigo("B1234")
        assert color.startswith("#")
        assert len(color) == 7
        int(color[1:], 16)

    def test_es_color_valido_solo_acepta_hexadecimal(self):
        assert _es_color_valido("#8b1a1a") is True
        assert _es_color_valido("#ABC123") is True
        assert _es_color_valido("rojo") is False
        assert _es_color_valido("#12345") is False
        assert _es_color_valido("hsl(120, 50%, 50%)") is False
        assert _es_color_valido(None) is False

    def test_errores_datos_asignacion(self):
        assert (
            _errores_datos_asignacion(
                1, "10:00", "12:00", date(2025, 1, 1), date(2025, 2, 1), 10
            )
            == []
        )
        assert _errores_datos_asignacion(
            0, "12:00", "10:00", date(2025, 2, 1), date(2025, 1, 1), 0
        )

    def test_link_virtual_solo_http_o_https(self):
        assert _link_virtual_valido(None)
        assert _link_virtual_valido("https://zoom.us/clase")
        assert not _link_virtual_valido("javascript:alert(1)")
        assert not _link_virtual_valido("ftp://archivo")

    def test_aula_to_dict_incluye_posgrado(self, aula_con_equipamiento):
        data = aula_con_equipamiento["aula"].to_dict()

        assert data["esPosgrado"] is False


def crear_asignacion_en_aula(
    aula,
    periodo,
    codigo,
    hora_inicio,
    hora_fin,
    fecha_inicio,
    fecha_fin,
    dia_semana=1,
):
    """Crea una asignacion presencial para los tests de conflictos."""
    asignacion = Asignacion(
        id_aula=aula.id_aula,
        tipo_uso="grado",
        materia_codigo=codigo,
        docente_responsable="Docente de prueba",
        dia_semana=dia_semana,
        hora_inicio=hora_inicio,
        hora_fin=hora_fin,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        cantidad_asistentes=20,
        idPeriodo=periodo.idPeriodo,
    )
    db.session.add(asignacion)
    db.session.commit()
    return asignacion


class TestConflictosPorFecha:
    """Los conflictos de aula solo cuentan si las fechas se superponen."""

    def test_no_conflicta_si_las_fechas_no_se_superponen(
        self, app, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]

        crear_asignacion_en_aula(
            aula,
            periodo,
            "MAR01",
            "10:00",
            "12:00",
            date(2025, 3, 1),
            date(2025, 6, 30),
        )
        crear_asignacion_en_aula(
            aula,
            periodo,
            "AGO01",
            "10:00",
            "12:00",
            date(2025, 8, 1),
            date(2025, 12, 20),
        )

        assert detectar_conflictos_periodo(periodo.idPeriodo) == []

    def test_conflicta_si_las_fechas_se_superponen_parcialmente(
        self, app, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]

        crear_asignacion_en_aula(
            aula,
            periodo,
            "JUN01",
            "10:00",
            "12:00",
            date(2025, 6, 1),
            date(2025, 11, 30),
        )
        crear_asignacion_en_aula(
            aula,
            periodo,
            "SEP01",
            "10:00",
            "12:00",
            date(2025, 9, 1),
            date(2025, 12, 20),
        )

        conflictos = detectar_conflictos_periodo(periodo.idPeriodo)

        assert len(conflictos) == 1


class TestSugerirHorarios:
    """Sugerencias de horario que conservan la duracion de la clase."""

    def test_incluye_horarios_libres_y_excluye_el_actual(
        self, app, asignacion_ejemplo
    ):
        sugerencias = sugerir_horarios(asignacion_ejemplo.id_asignacion)

        assert sugerencias
        assert {"hora_inicio": "08:00", "hora_fin": "10:00"} in sugerencias
        assert {"hora_inicio": "10:00", "hora_fin": "12:00"} not in sugerencias
        for sugerencia in sugerencias:
            assert sugerencia["hora_inicio"] < sugerencia["hora_fin"]

    def test_excluye_horarios_ocupados(
        self, app, asignacion_ejemplo, carrera_materia_periodo
    ):
        crear_asignacion_en_aula(
            asignacion_ejemplo.aula,
            carrera_materia_periodo["periodo"],
            "OTRA01",
            "08:00",
            "10:00",
            date(2025, 8, 4),
            date(2025, 11, 28),
        )

        sugerencias = sugerir_horarios(asignacion_ejemplo.id_asignacion)

        assert {"hora_inicio": "08:00", "hora_fin": "10:00"} not in sugerencias
        assert {"hora_inicio": "08:30", "hora_fin": "10:30"} not in sugerencias
        assert {"hora_inicio": "12:00", "hora_fin": "14:00"} in sugerencias


class TestMoverHorario:
    """Ruta para mover una asignacion a otro horario."""

    def test_mueve_a_un_horario_valido(self, client, asignacion_ejemplo):
        response = client.post(
            f"/asignaciones/{asignacion_ejemplo.id_asignacion}/mover_horario",
            data={"horario": "14:00|16:00"},
        )

        assert response.status_code == 302
        actualizada = db.session.get(
            Asignacion, asignacion_ejemplo.id_asignacion
        )
        assert actualizada.hora_inicio == "14:00"
        assert actualizada.hora_fin == "16:00"

    def test_rechaza_un_horario_con_otra_duracion(
        self, client, asignacion_ejemplo
    ):
        client.post(
            f"/asignaciones/{asignacion_ejemplo.id_asignacion}/mover_horario",
            data={"horario": "14:00|17:00"},
        )

        actualizada = db.session.get(
            Asignacion, asignacion_ejemplo.id_asignacion
        )
        assert actualizada.hora_inicio == "10:00"
        assert actualizada.hora_fin == "12:00"

    def test_rechaza_un_horario_ocupado(
        self, client, asignacion_ejemplo, carrera_materia_periodo
    ):
        crear_asignacion_en_aula(
            asignacion_ejemplo.aula,
            carrera_materia_periodo["periodo"],
            "OCUP01",
            "14:00",
            "16:00",
            date(2025, 8, 4),
            date(2025, 11, 28),
        )

        client.post(
            f"/asignaciones/{asignacion_ejemplo.id_asignacion}/mover_horario",
            data={"horario": "14:00|16:00"},
        )

        actualizada = db.session.get(
            Asignacion, asignacion_ejemplo.id_asignacion
        )
        assert actualizada.hora_inicio == "10:00"
        assert actualizada.hora_fin == "12:00"


class TestVistaConflictos:
    """La vista de conflictos ofrece mover aula y mover horario."""

    def test_muestra_ambas_opciones(
        self, client, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        aulaLibre = Aula(
            nombre="B204",
            id_locacion=aula.id_locacion,
            capacidad=40,
        )
        db.session.add(aulaLibre)
        db.session.commit()

        crear_asignacion_en_aula(
            aula,
            periodo,
            "CHOC01",
            "10:00",
            "12:00",
            date(2025, 8, 1),
            date(2025, 11, 30),
        )
        crear_asignacion_en_aula(
            aula,
            periodo,
            "CHOC02",
            "11:00",
            "13:00",
            date(2025, 8, 1),
            date(2025, 11, 30),
        )

        response = client.get(f"/conflictos?periodo={periodo.idPeriodo}")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "Elegir aula alternativa" in html
        assert "Mover horario" in html

    def test_muestra_motivo_cuando_no_hay_alternativas(
        self, client, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]

        crear_asignacion_en_aula(
            aula,
            periodo,
            "CHOC03",
            "10:00",
            "12:00",
            date(2025, 8, 1),
            date(2025, 11, 30),
        )
        crear_asignacion_en_aula(
            aula,
            periodo,
            "CHOC04",
            "11:00",
            "13:00",
            date(2025, 8, 1),
            date(2025, 11, 30),
        )

        response = client.get(f"/conflictos?periodo={periodo.idPeriodo}")
        html = response.get_data(as_text=True)

        assert response.status_code == 200
        assert "Sin alternativas" in html
        assert "Elegir aula alternativa" not in html


class TestUnicidadDatos:
    """No se permiten aulas ni horarios repetidos."""

    def test_aula_con_nombre_repetido_en_la_misma_locacion(
        self, client, seed_data
    ):
        locacion = seed_data["locaciones"][0]
        datos = {
            "nombre": "Aula 103",
            "id_locacion": str(locacion.id_locacion),
            "capacidad": "30",
        }

        client.post("/aulas/nueva", data=datos)
        client.post("/aulas/nueva", data=datos)

        assert (
            Aula.query.filter_by(
                nombre="Aula 103", id_locacion=locacion.id_locacion
            ).count()
            == 1
        )

    def test_locacion_con_dia_repetido_se_rechaza(self, client, seed_data):
        response = client.post(
            "/locaciones/nueva",
            data={
                "nombre": "Locacion Duplicada",
                "direccion": "Calle 123",
                "dia_semana[]": ["1", "1"],
                "hora_apertura[]": ["08:00", "09:00"],
                "hora_cierre[]": ["18:00", "17:00"],
            },
        )

        assert response.status_code == 200
        assert (
            Locacion.query.filter_by(nombre="Locacion Duplicada").first()
            is None
        )
        assert "mismo día" in response.get_data(as_text=True)
