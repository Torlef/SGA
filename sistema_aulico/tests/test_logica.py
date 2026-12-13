"""Tests para la logica de negocio (modulos/programacion/logica.py).

Cubre todas las reglas de negocio y funciones:
    - hora_a_minutos
    - horarios_se_superponen
    - verificar_disponibilidad (RN-01)
    - verificar_disponibilidad_docente
    - verificar_horario_locacion (RN-02)
    - verificar_horario_docente
    - verificar_capacidad (RN-03)
    - verificar_equipamiento (RF-16)
    - verificar_posgrado (RN-09)
    - validar_asignacion
    - virtualizar_asignacion
    - deshacer_virtualizacion
    - detectar_conflictos_periodo
    - sugerir_aulas
"""

from datetime import date

from core.utilidades import hora_a_minutos
from data.modelos import Asignacion, DisponibilidadDocente, Docente, db
from modulos.programacion.logica import (
    codigo_asignacion,
    deshacer_virtualizacion,
    detectar_conflictos_periodo,
    horarios_se_superponen,
    ocupa_aula,
    sugerir_aulas,
    sugerir_horarios,
    validar_asignacion,
    verificar_capacidad,
    verificar_disponibilidad,
    verificar_disponibilidad_docente,
    verificar_equipamiento,
    verificar_horario_docente,
    verificar_horario_locacion,
    verificar_posgrado,
    virtualizar_asignacion,
)


class TestHoraAMinutos:
    """Tests para hora_a_minutos()."""

    def test_medianoche(self):
        assert hora_a_minutos("00:00") == 0

    def test_mediodia(self):
        assert hora_a_minutos("12:00") == 720

    def test_con_minutos(self):
        assert hora_a_minutos("14:30") == 870

    def test_fin_dia(self):
        assert hora_a_minutos("23:59") == 1439

    def test_manana_temprano(self):
        assert hora_a_minutos("08:00") == 480


class TestHorariosSeSuperponen:
    """Tests para horarios_se_superponen()."""

    def test_superpuestos_parcial(self):
        assert (
            horarios_se_superponen("10:00", "12:00", "11:00", "13:00") is True
        )

    def test_superpuestos_contenido(self):
        assert (
            horarios_se_superponen("10:00", "14:00", "11:00", "13:00") is True
        )

    def test_adyacentes_no_superponen(self):
        assert (
            horarios_se_superponen("10:00", "12:00", "12:00", "14:00") is False
        )

    def test_sin_superposicion(self):
        assert (
            horarios_se_superponen("08:00", "10:00", "14:00", "16:00") is False
        )

    def test_iguales_superponen(self):
        assert (
            horarios_se_superponen("10:00", "12:00", "10:00", "12:00") is True
        )

    def test_uno_contiene_al_otro(self):
        assert (
            horarios_se_superponen("08:00", "18:00", "10:00", "12:00") is True
        )

    def test_adyacentes_por_el_otro_lado_no_superponen(self):
        assert (
            horarios_se_superponen("10:00", "12:00", "08:00", "10:00") is False
        )


class TestVerificarDisponibilidad:
    """Tests para verificar_disponibilidad() - RN-01."""

    def test_aula_libre(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_disponibilidad(aula.id_aula, 1, "10:00", "12:00")
        assert resultado["ok"] is True

    def test_aula_ocupada(self, app, asignacion_ejemplo):
        resultado = verificar_disponibilidad(
            asignacion_ejemplo.id_aula, 1, "11:00", "13:00"
        )
        assert resultado["ok"] is False
        assert "ocupada" in resultado["mensaje"].lower()

    def test_excluir_id_permite_editar(self, app, asignacion_ejemplo):
        resultado = verificar_disponibilidad(
            asignacion_ejemplo.id_aula,
            1,
            "11:00",
            "13:00",
            excluir_id=asignacion_ejemplo.id_asignacion,
        )
        assert resultado["ok"] is True

    def test_virtualizada_no_cuenta(self, app, asignacion_ejemplo):
        asignacion_ejemplo.virtualizada = True
        db.session.commit()
        resultado = verificar_disponibilidad(
            asignacion_ejemplo.id_aula, 1, "10:00", "12:00"
        )
        assert resultado["ok"] is True

    def test_dia_distinto_no_conflicto(self, app, asignacion_ejemplo):
        resultado = verificar_disponibilidad(
            asignacion_ejemplo.id_aula, 2, "10:00", "12:00"
        )
        assert resultado["ok"] is True

    def test_frecuencia_cero_se_trata_como_semanal(
        self, app, asignacion_ejemplo
    ):
        resultado = verificar_disponibilidad(
            asignacion_ejemplo.id_aula,
            1,
            "11:00",
            "13:00",
            frecuencia_semanas=0,
        )
        assert resultado["ok"] is False


class TestVerificarDisponibilidadDocente:
    """Tests para verificar_disponibilidad_docente()."""

    def _crear_docente(self):
        docente = Docente(nombre="Docente Test")
        db.session.add(docente)
        db.session.commit()
        return docente

    def _crear_asignacion(self, docente, periodo, **cambios):
        datos = {
            "id_aula": None,
            "tipo_uso": "grado",
            "materia_codigo": "DOC01",
            "id_docente": docente.id_docente,
            "dia_semana": 1,
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": date(2025, 8, 4),
            "fecha_fin": date(2025, 11, 28),
            "cantidad_asistentes": 20,
            "idPeriodo": periodo.idPeriodo,
        }
        datos.update(cambios)
        asignacion = Asignacion(**datos)
        db.session.add(asignacion)
        db.session.commit()
        return asignacion

    def test_sin_docente_no_valida(self, app, seed_data):
        resultado = verificar_disponibilidad_docente(None, 1, "10:00", "12:00")
        assert resultado["ok"] is True

    def test_docente_sin_clases_esta_libre(self, app, seed_data):
        docente = self._crear_docente()

        resultado = verificar_disponibilidad_docente(
            docente.id_docente, 1, "10:00", "12:00"
        )

        assert resultado["ok"] is True

    def test_docente_ocupado_en_otra_clase(
        self, app, seed_data, carrera_materia_periodo
    ):
        docente = self._crear_docente()
        self._crear_asignacion(docente, carrera_materia_periodo["periodo"])

        resultado = verificar_disponibilidad_docente(
            docente.id_docente, 1, "11:00", "13:00"
        )

        assert resultado["ok"] is False
        assert "ya tiene una clase" in resultado["mensaje"]

    def test_excluir_la_asignacion_actual(
        self, app, seed_data, carrera_materia_periodo
    ):
        docente = self._crear_docente()
        asignacion = self._crear_asignacion(
            docente, carrera_materia_periodo["periodo"]
        )

        resultado = verificar_disponibilidad_docente(
            docente.id_docente,
            1,
            "10:00",
            "12:00",
            excluir_id=asignacion.id_asignacion,
        )

        assert resultado["ok"] is True

    def test_fechas_que_no_se_superponen(
        self, app, seed_data, carrera_materia_periodo
    ):
        docente = self._crear_docente()
        self._crear_asignacion(docente, carrera_materia_periodo["periodo"])

        resultado = verificar_disponibilidad_docente(
            docente.id_docente,
            1,
            "10:00",
            "12:00",
            fecha_inicio=date(2026, 1, 5),
            fecha_fin=date(2026, 2, 5),
        )

        assert resultado["ok"] is True

    def test_mismo_dia_sin_superposicion_horaria(
        self, app, seed_data, carrera_materia_periodo
    ):
        docente = self._crear_docente()
        self._crear_asignacion(docente, carrera_materia_periodo["periodo"])

        resultado = verificar_disponibilidad_docente(
            docente.id_docente,
            1,
            "13:00",
            "14:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
        )

        assert resultado["ok"] is True


class TestVerificarHorarioLocacion:
    """Tests para verificar_horario_locacion() - RN-02."""

    def test_dentro_del_horario(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_horario_locacion(
            aula.id_aula, 1, "10:00", "12:00"
        )
        assert resultado["ok"] is True

    def test_fuera_por_inicio(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_horario_locacion(
            aula.id_aula, 1, "06:00", "10:00"
        )
        assert resultado["ok"] is False

    def test_fuera_por_fin(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_horario_locacion(
            aula.id_aula, 1, "20:00", "23:00"
        )
        assert resultado["ok"] is False

    def test_sin_horario_ese_dia(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_horario_locacion(
            aula.id_aula, 7, "10:00", "12:00"
        )
        assert resultado["ok"] is False

    def test_aula_inexistente(self, app, seed_data):
        resultado = verificar_horario_locacion(9999, 1, "10:00", "12:00")
        assert resultado["ok"] is False
        assert "no encontrada" in resultado["mensaje"].lower()


class TestVerificarCapacidad:
    """Tests para verificar_capacidad() - RN-03."""

    def test_capacidad_exacta(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_capacidad(aula.id_aula, 40)
        assert resultado["advertencia"] is False

    def test_capacidad_adecuada(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_capacidad(aula.id_aula, 30)
        assert resultado["advertencia"] is False

    def test_exceso_de_asistentes(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_capacidad(aula.id_aula, 50)
        assert resultado["advertencia"] is True
        assert "exceso" in resultado["mensaje"].lower()

    def test_aula_demasiado_grande(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_capacidad(aula.id_aula, 10)
        assert resultado["advertencia"] is True
        assert "grande" in resultado["mensaje"].lower()

    def test_aula_inexistente(self, app, seed_data):
        resultado = verificar_capacidad(9999, 30)
        assert resultado["advertencia"] is False


class TestVerificarEquipamiento:
    """Tests para verificar_equipamiento() - RF-16."""

    def test_equipamiento_completo(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        proyector = aula_con_equipamiento["equipamiento"]
        requeridos = [
            {"id_equipamiento": proyector.id_equipamiento, "cantidad": 1}
        ]
        resultado = verificar_equipamiento(aula.id_aula, requeridos)
        assert resultado["advertencia"] is False

    def test_equipamiento_faltante(self, app, aula_con_equipamiento, seed_data):
        aula = aula_con_equipamiento["aula"]
        pcs = seed_data["equipamientos"][1]
        requeridos = [{"id_equipamiento": pcs.id_equipamiento, "cantidad": 1}]
        resultado = verificar_equipamiento(aula.id_aula, requeridos)
        assert resultado["advertencia"] is True
        assert "insuficiente" in resultado["mensaje"].lower()

    def test_cantidad_insuficiente(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        proyector = aula_con_equipamiento["equipamiento"]
        requeridos = [
            {"id_equipamiento": proyector.id_equipamiento, "cantidad": 5}
        ]
        resultado = verificar_equipamiento(aula.id_aula, requeridos)
        assert resultado["advertencia"] is True

    def test_lista_vacia(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_equipamiento(aula.id_aula, [])
        assert resultado["advertencia"] is False

    def test_none_requeridos(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_equipamiento(aula.id_aula, None)
        assert resultado["advertencia"] is False


class TestVerificarPosgrado:
    """Tests para verificar_posgrado() - RN-09."""

    def test_aula_posgrado_con_grado(self, app, aula_posgrado):
        resultado = verificar_posgrado(aula_posgrado.id_aula, "grado")
        assert resultado["advertencia"] is True
        assert "posgrado" in resultado["mensaje"].lower()

    def test_aula_posgrado_con_posgrado(self, app, aula_posgrado):
        resultado = verificar_posgrado(aula_posgrado.id_aula, "posgrado")
        assert resultado["advertencia"] is False

    def test_aula_normal_con_grado(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = verificar_posgrado(aula.id_aula, "grado")
        assert resultado["advertencia"] is False

    def test_aula_inexistente(self, app, seed_data):
        resultado = verificar_posgrado(9999, "grado")
        assert resultado["advertencia"] is False


class TestVerificarHorarioDocente:
    """Tests para verificar_horario_docente()."""

    def _crear_docente_con_franja(self):
        docente = Docente(nombre="Docente Test")
        docente.disponibilidades.append(
            DisponibilidadDocente(
                dia_semana=1,
                hora_inicio="08:00",
                hora_fin="12:00",
            )
        )
        db.session.add(docente)
        db.session.commit()
        return docente

    def test_sin_docente_no_advierte(self, app, seed_data):
        resultado = verificar_horario_docente(None, 1, "10:00", "11:00")
        assert resultado["advertencia"] is False

    def test_docente_inexistente_no_advierte(self, app, seed_data):
        resultado = verificar_horario_docente(9999, 1, "10:00", "11:00")
        assert resultado["advertencia"] is False

    def test_sin_franjas_no_advierte(self, app, seed_data):
        docente = Docente(nombre="Sin Franjas")
        db.session.add(docente)
        db.session.commit()

        resultado = verificar_horario_docente(
            docente.id_docente, 1, "10:00", "11:00"
        )

        assert resultado["advertencia"] is False

    def test_dia_sin_franja_advierte(self, app, seed_data):
        docente = self._crear_docente_con_franja()

        resultado = verificar_horario_docente(
            docente.id_docente, 2, "10:00", "11:00"
        )

        assert resultado["advertencia"] is True
        assert "no tiene disponibilidad" in resultado["mensaje"]

    def test_dentro_de_franja_no_advierte(self, app, seed_data):
        docente = self._crear_docente_con_franja()

        resultado = verificar_horario_docente(
            docente.id_docente, 1, "09:00", "11:00"
        )

        assert resultado["advertencia"] is False

    def test_fuera_de_franja_advierte(self, app, seed_data):
        docente = self._crear_docente_con_franja()

        resultado = verificar_horario_docente(
            docente.id_docente, 1, "13:00", "14:00"
        )

        assert resultado["advertencia"] is True
        assert "no está disponible" in resultado["mensaje"]


class TestValidarAsignacion:
    """Tests para validar_asignacion()."""

    def test_asignacion_valida(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = validar_asignacion(aula.id_aula, 1, "10:00", "12:00", 30)
        assert resultado["valido"] is True
        assert len(resultado["errores"]) == 0

    def test_asignacion_con_error(self, app, asignacion_ejemplo):
        resultado = validar_asignacion(
            asignacion_ejemplo.id_aula, 1, "11:00", "13:00", 30
        )
        assert resultado["valido"] is False
        assert len(resultado["errores"]) > 0

    def test_asignacion_con_advertencia(self, app, aula_con_equipamiento):
        aula = aula_con_equipamiento["aula"]
        resultado = validar_asignacion(aula.id_aula, 1, "10:00", "12:00", 50)
        assert resultado["valido"] is True
        assert len(resultado["advertencias"]) > 0

    def test_asignacion_con_equipamiento_completo(
        self, app, aula_con_equipamiento
    ):
        aula = aula_con_equipamiento["aula"]
        proyector = aula_con_equipamiento["equipamiento"]
        requeridos = [
            {"id_equipamiento": proyector.id_equipamiento, "cantidad": 1}
        ]

        resultado = validar_asignacion(
            aula.id_aula,
            1,
            "10:00",
            "12:00",
            30,
            equipamientos_requeridos=requeridos,
        )

        assert resultado["valido"] is True
        assert not any(
            "Equipamiento" in aviso for aviso in resultado["advertencias"]
        )


class TestVirtualizarAsignacion:
    """Tests para virtualizar_asignacion()."""

    def test_virtualizar_exitosa(self, app, asignacion_ejemplo):
        resultado = virtualizar_asignacion(asignacion_ejemplo.id_asignacion)
        assert resultado["ok"] is True
        asignacion = db.session.get(
            Asignacion, asignacion_ejemplo.id_asignacion
        )
        assert asignacion.virtualizada is True

    def test_ya_virtualizada(self, app, asignacion_ejemplo):
        virtualizar_asignacion(asignacion_ejemplo.id_asignacion)
        resultado = virtualizar_asignacion(asignacion_ejemplo.id_asignacion)
        assert resultado["ok"] is False
        assert "ya está" in resultado["mensaje"].lower()

    def test_asignacion_inexistente(self, app, seed_data):
        resultado = virtualizar_asignacion(9999)
        assert resultado["ok"] is False


class TestDeshacerVirtualizacion:
    """Tests para deshacer_virtualizacion()."""

    def test_deshacer_exitosa(self, app, asignacion_ejemplo):
        virtualizar_asignacion(asignacion_ejemplo.id_asignacion)
        resultado = deshacer_virtualizacion(asignacion_ejemplo.id_asignacion)
        assert resultado["ok"] is True
        asignacion = db.session.get(
            Asignacion, asignacion_ejemplo.id_asignacion
        )
        assert asignacion.virtualizada is False

    def test_no_virtualizada(self, app, asignacion_ejemplo):
        resultado = deshacer_virtualizacion(asignacion_ejemplo.id_asignacion)
        assert resultado["ok"] is False
        assert "no está" in resultado["mensaje"].lower()

    def test_conflicto_al_deshacer(
        self, app, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        periodo = carrera_materia_periodo["periodo"]

        asig1 = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo=materia.codigoSiu,
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            idCarrera=carrera.idCarrera,
            idMateria=materia.idMateria,
            idPeriodo=periodo.idPeriodo,
            virtualizada=True,
        )
        asig2 = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo="B9999",
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            virtualizada=False,
            idPeriodo=periodo.idPeriodo,
        )
        db.session.add_all([asig1, asig2])
        db.session.commit()

        resultado = deshacer_virtualizacion(asig1.id_asignacion)
        assert resultado["ok"] is False
        assert "no se puede revertir" in resultado["mensaje"].lower()


class TestDetectarConflictosPeriodo:
    """Tests para detectar_conflictos_periodo()."""

    def test_sin_conflictos(self, app, asignacion_ejemplo):
        conflictos = detectar_conflictos_periodo(asignacion_ejemplo.idPeriodo)
        assert len(conflictos) == 0

    def test_con_conflictos(
        self, app, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        carrera = carrera_materia_periodo["carrera"]
        periodo = carrera_materia_periodo["periodo"]

        asig1 = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo="B1111",
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            idCarrera=carrera.idCarrera,
            idPeriodo=periodo.idPeriodo,
        )
        asig2 = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo="B2222",
            dia_semana=1,
            hora_inicio="11:00",
            hora_fin="13:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            idCarrera=carrera.idCarrera,
            idPeriodo=periodo.idPeriodo,
        )
        db.session.add_all([asig1, asig2])
        db.session.commit()

        conflictos = detectar_conflictos_periodo(periodo.idPeriodo)
        assert len(conflictos) == 1

    def test_virtualizadas_excluidas(
        self, app, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        carrera = carrera_materia_periodo["carrera"]
        periodo = carrera_materia_periodo["periodo"]

        asig1 = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo="B1111",
            dia_semana=1,
            hora_inicio="10:00",
            hora_fin="12:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            idCarrera=carrera.idCarrera,
            idPeriodo=periodo.idPeriodo,
            virtualizada=True,
        )
        asig2 = Asignacion(
            id_aula=aula.id_aula,
            tipo_uso="grado",
            materia_codigo="B2222",
            dia_semana=1,
            hora_inicio="11:00",
            hora_fin="13:00",
            fecha_inicio=date(2025, 8, 4),
            fecha_fin=date(2025, 11, 28),
            cantidad_asistentes=20,
            idCarrera=carrera.idCarrera,
            idPeriodo=periodo.idPeriodo,
        )
        db.session.add_all([asig1, asig2])
        db.session.commit()

        conflictos = detectar_conflictos_periodo(periodo.idPeriodo)
        assert len(conflictos) == 0

    def test_clase_duplicada_no_es_conflicto(
        self, app, aula_con_equipamiento, carrera_materia_periodo
    ):
        aula = aula_con_equipamiento["aula"]
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        periodo = carrera_materia_periodo["periodo"]
        datos = {
            "id_aula": aula.id_aula,
            "tipo_uso": "grado",
            "materia_codigo": materia.codigoSiu,
            "dia_semana": 1,
            "hora_inicio": "10:00",
            "hora_fin": "12:00",
            "fecha_inicio": date(2025, 8, 4),
            "fecha_fin": date(2025, 11, 28),
            "cantidad_asistentes": 20,
            "idCarrera": carrera.idCarrera,
            "idMateria": materia.idMateria,
            "idPeriodo": periodo.idPeriodo,
        }
        db.session.add_all([Asignacion(**datos), Asignacion(**datos)])
        db.session.commit()

        conflictos = detectar_conflictos_periodo(periodo.idPeriodo)

        assert conflictos == []


class TestSugerirAulas:
    """Tests para sugerir_aulas() - RF-17."""

    def test_sugiere_aula_libre(self, app, aula_con_equipamiento):
        sugeridas = sugerir_aulas(1, "10:00", "12:00", 30)
        assert len(sugeridas) >= 1
        nombres = [a["nombre"] for a in sugeridas]
        assert "B103" in nombres

    def test_no_sugiere_aula_ocupada(self, app, asignacion_ejemplo):
        sugeridas = sugerir_aulas(1, "10:00", "12:00", 30)
        nombres = [a["nombre"] for a in sugeridas]
        assert "B103" not in nombres

    def test_filtra_por_capacidad(self, app, aula_con_equipamiento):
        sugeridas = sugerir_aulas(1, "10:00", "12:00", 100)
        assert len(sugeridas) == 0

    def test_lista_vacia_sin_aulas(self, app, seed_data):
        sugeridas = sugerir_aulas(1, "10:00", "12:00", 30)
        assert len(sugeridas) == 0


class TestSugerirHorarios:
    """Tests para sugerir_horarios() sin disponibilidad docente."""

    def test_docente_sin_disponibilidades_no_bloquea(
        self, app, asignacion_ejemplo
    ):
        docente = Docente(nombre="Docente sin franjas")
        db.session.add(docente)
        db.session.commit()
        asignacion_ejemplo.id_docente = docente.id_docente
        db.session.commit()

        sugeridos = sugerir_horarios(asignacion_ejemplo.id_asignacion)

        assert len(sugeridos) > 0


class TestOcupaAula:
    """Tests para ocupa_aula()."""

    def test_presencial_ocupa_aula(self):
        assert ocupa_aula("presencial") is True

    def test_modalidad_vacia_es_presencial(self):
        assert ocupa_aula(None) is True
        assert ocupa_aula("") is True

    def test_virtual_y_hibrida_no_ocupan(self):
        assert ocupa_aula("virtual") is False
        assert ocupa_aula("hibrida") is False


class TestCodigoAsignacion:
    """Tests para codigo_asignacion()."""

    def test_usa_el_codigo_de_materia(self):
        asignacion = Asignacion(materia_codigo="MAT01", evento_codigo="EVT01")
        assert codigo_asignacion(asignacion) == "MAT01"

    def test_usa_el_codigo_de_evento_sin_materia(self):
        asignacion = Asignacion(materia_codigo=None, evento_codigo="EVT01")
        assert codigo_asignacion(asignacion) == "EVT01"

    def test_sin_codigos_usa_texto_por_defecto(self):
        asignacion = Asignacion(materia_codigo=None, evento_codigo=None)
        assert codigo_asignacion(asignacion) == "Sin código"
