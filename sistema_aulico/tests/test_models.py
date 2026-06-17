"""Tests para los modelos de base de datos (models/database.py).

Cubre la creacion y serializacion to_dict() de los 12 modelos:
    - Locacion
    - HorarioLocacion
    - Equipamiento
    - AulaEquipamiento
    - Aula
    - Asignacion
    - AsignacionEquipamientoRequerido
    - Carrera
    - Materia
    - Periodo
    - AulaEstado
    - Reporte
"""

import pytest
from models.database import (
    db, Locacion, HorarioLocacion, Equipamiento, AulaEquipamiento,
    Aula, Asignacion, AsignacionEquipamientoRequerido, Carrera,
    Materia, Periodo, AulaEstado, Reporte
)
from datetime import date, datetime


class TestLocacion:
    """Tests para el modelo Locacion."""

    def test_crear_locacion(self, app):
        loc = Locacion(nombre="Test", direccion="Calle 123", preferencia_uso="Test")
        db.session.add(loc)
        db.session.commit()
        assert loc.id_locacion is not None

    def test_to_dict(self, app):
        loc = Locacion(nombre="Test", direccion="Calle 123")
        db.session.add(loc)
        db.session.commit()
        data = loc.to_dict()
        assert data["nombre"] == "Test"
        assert data["direccion"] == "Calle 123"
        assert "horarios" in data

    def test_repr(self, app):
        loc = Locacion(nombre="Test", direccion="Calle 123")
        assert "Test" in repr(loc)


class TestHorarioLocacion:
    """Tests para el modelo HorarioLocacion."""

    def test_crear_horario(self, app, seed_data):
        loc = seed_data["locaciones"][0]
        horario = HorarioLocacion(
            id_locacion=loc.id_locacion,
            dia_semana=1,
            hora_apertura="08:00",
            hora_cierre="22:00"
        )
        db.session.add(horario)
        db.session.commit()
        assert horario.id_horario is not None

    def test_to_dict(self, app, seed_data):
        loc = seed_data["locaciones"][0]
        horario = HorarioLocacion(
            id_locacion=loc.id_locacion,
            dia_semana=1,
            hora_apertura="08:00",
            hora_cierre="22:00"
        )
        db.session.add(horario)
        db.session.commit()
        data = horario.to_dict()
        assert data["dia_semana"] == 1
        assert data["dia_nombre"] == "Lunes"
        assert data["hora_apertura"] == "08:00"


class TestEquipamiento:
    """Tests para el modelo Equipamiento."""

    def test_crear_equipamiento(self, app):
        equip = Equipamiento(nombre="Proyector")
        db.session.add(equip)
        db.session.commit()
        assert equip.id_equipamiento is not None

    def test_to_dict(self, app):
        equip = Equipamiento(nombre="Proyector")
        db.session.add(equip)
        db.session.commit()
        data = equip.to_dict()
        assert data["nombre"] == "Proyector"
        assert "id_equipamiento" in data


class TestAulaEquipamiento:
    """Tests para el modelo AulaEquipamiento."""

    def test_crear_relacion(self, app, seed_data):
        loc = seed_data["locaciones"][0]
        equip = seed_data["equipamientos"][0]
        aula = Aula(nombre="B103", id_locacion=loc.id_locacion, capacidad=40)
        db.session.add(aula)
        db.session.flush()

        ae = AulaEquipamiento(
            id_aula=aula.id_aula,
            id_equipamiento=equip.id_equipamiento,
            cantidad=2
        )
        db.session.add(ae)
        db.session.commit()
        assert ae.cantidad == 2

    def test_to_dict(self, app, seed_data):
        loc = seed_data["locaciones"][0]
        equip = seed_data["equipamientos"][0]
        aula = Aula(nombre="B103", id_locacion=loc.id_locacion, capacidad=40)
        db.session.add(aula)
        db.session.flush()

        ae = AulaEquipamiento(
            id_aula=aula.id_aula,
            id_equipamiento=equip.id_equipamiento,
            cantidad=2
        )
        db.session.add(ae)
        db.session.commit()
        data = ae.to_dict()
        assert data["nombre"] == "Proyector"
        assert data["cantidad"] == 2


class TestAula:
    """Tests para el modelo Aula."""

    def test_crear_aula(self, app, seed_data):
        loc = seed_data["locaciones"][0]
        aula = Aula(nombre="B103", id_locacion=loc.id_locacion, capacidad=40)
        db.session.add(aula)
        db.session.commit()
        assert aula.id_aula is not None

    def test_to_dict(self, app, seed_data):
        loc = seed_data["locaciones"][0]
        aula = Aula(
            nombre="B103",
            id_locacion=loc.id_locacion,
            capacidad=40,
            esPosgrado=False
        )
        db.session.add(aula)
        db.session.commit()
        data = aula.to_dict()
        assert data["nombre"] == "B103"
        assert data["capacidad"] == 40
        assert data["locacion_nombre"] == "Anasagasti"

    def test_aula_posgrado(self, app, seed_data):
        loc = seed_data["locaciones"][0]
        aula = Aula(
            nombre="Sala Posgrado",
            id_locacion=loc.id_locacion,
            capacidad=20,
            esPosgrado=True
        )
        db.session.add(aula)
        db.session.commit()
        assert aula.esPosgrado is True


class TestAsignacion:
    """Tests para el modelo Asignacion."""

    def test_crear_asignacion(self, app, asignacion_ejemplo):
        assert asignacion_ejemplo.id_asignacion is not None

    def test_to_dict(self, app, asignacion_ejemplo):
        data = asignacion_ejemplo.to_dict()
        assert data["tipo_uso"] == "grado"
        assert data["dia_semana"] == 1
        assert data["dia_nombre"] == "Lunes"
        assert data["hora_inicio"] == "10:00"
        assert "aula_nombre" in data

    def test_asignacion_virtual(self, app, asignacion_ejemplo):
        asignacion_ejemplo.virtualizada = True
        asignacion_ejemplo.linkVirtual = "https://zoom.us/test"
        db.session.commit()
        data = asignacion_ejemplo.to_dict()
        assert data["virtualizada"] is True
        assert data["linkVirtual"] == "https://zoom.us/test"


class TestAsignacionEquipamientoRequerido:
    """Tests para el modelo AsignacionEquipamientoRequerido."""

    def test_crear_relacion(self, app, asignacion_ejemplo, seed_data):
        equip = seed_data["equipamientos"][0]
        aer = AsignacionEquipamientoRequerido(
            id_asignacion=asignacion_ejemplo.id_asignacion,
            id_equipamiento=equip.id_equipamiento,
            cantidad_requerida=2
        )
        db.session.add(aer)
        db.session.commit()
        assert aer.cantidad_requerida == 2

    def test_to_dict(self, app, asignacion_ejemplo, seed_data):
        equip = seed_data["equipamientos"][0]
        aer = AsignacionEquipamientoRequerido(
            id_asignacion=asignacion_ejemplo.id_asignacion,
            id_equipamiento=equip.id_equipamiento,
            cantidad_requerida=2
        )
        db.session.add(aer)
        db.session.commit()
        data = aer.to_dict()
        assert data["nombre"] == "Proyector"
        assert data["cantidad_requerida"] == 2


class TestCarrera:
    """Tests para el modelo Carrera."""

    def test_crear_carrera(self, app):
        carrera = Carrera(nombre="Ingeniería", codigo="ING")
        db.session.add(carrera)
        db.session.commit()
        assert carrera.idCarrera is not None

    def test_to_dict(self, app, carrera_materia_periodo):
        carrera = carrera_materia_periodo["carrera"]
        data = carrera.to_dict()
        assert data["nombre"] == "Ingeniería en Computación"
        assert data["codigo"] == "IC"

    def test_repr(self, app, carrera_materia_periodo):
        carrera = carrera_materia_periodo["carrera"]
        assert "Ingeniería" in repr(carrera)


class TestMateria:
    """Tests para el modelo Materia."""

    def test_crear_materia(self, app, carrera_materia_periodo):
        carrera = carrera_materia_periodo["carrera"]
        materia = Materia(
            codigoSiu="B9999",
            nombre="Test",
            idCarrera=carrera.idCarrera,
            regimen="anual"
        )
        db.session.add(materia)
        db.session.commit()
        assert materia.idMateria is not None

    def test_to_dict(self, app, carrera_materia_periodo):
        materia = carrera_materia_periodo["materia"]
        data = materia.to_dict()
        assert data["codigoSiu"] == "B1234"
        assert data["nombre"] == "Programación I"
        assert data["carreraNombre"] == "Ingeniería en Computación"

    def test_repr(self, app, carrera_materia_periodo):
        materia = carrera_materia_periodo["materia"]
        assert "B1234" in repr(materia)


class TestPeriodo:
    """Tests para el modelo Periodo."""

    def test_crear_periodo(self, app):
        periodo = Periodo(nombre="1er cuatri 2026", anio=2026, cuatrimestre=1)
        db.session.add(periodo)
        db.session.commit()
        assert periodo.idPeriodo is not None

    def test_to_dict(self, app, carrera_materia_periodo):
        periodo = carrera_materia_periodo["periodo"]
        data = periodo.to_dict()
        assert data["nombre"] == "2do cuatrimestre 2025"
        assert data["anio"] == 2025
        assert data["cuatrimestre"] == 2

    def test_repr(self, app, carrera_materia_periodo):
        periodo = carrera_materia_periodo["periodo"]
        assert "2025" in repr(periodo)


class TestAulaEstado:
    """Tests para el modelo AulaEstado."""

    def test_crear_estado(self, app, aula_con_equipamiento, carrera_materia_periodo):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        estado = AulaEstado(
            idAula=aula.id_aula,
            idPeriodo=periodo.idPeriodo,
            estado="ocupada"
        )
        db.session.add(estado)
        db.session.commit()
        assert estado.idEstado is not None

    def test_to_dict(self, app, aula_con_equipamiento, carrera_materia_periodo):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        estado = AulaEstado(
            idAula=aula.id_aula,
            idPeriodo=periodo.idPeriodo,
            estado="disponible"
        )
        db.session.add(estado)
        db.session.commit()
        data = estado.to_dict()
        assert data["estado"] == "disponible"
        assert data["aulaNombre"] == "B103"
        assert data["periodoNombre"] == "2do cuatrimestre 2025"

    def test_repr(self, app, aula_con_equipamiento, carrera_materia_periodo):
        aula = aula_con_equipamiento["aula"]
        periodo = carrera_materia_periodo["periodo"]
        estado = AulaEstado(
            idAula=aula.id_aula,
            idPeriodo=periodo.idPeriodo,
            estado="ocupada"
        )
        db.session.add(estado)
        db.session.commit()
        assert "ocupada" in repr(estado)


class TestReporte:
    """Tests para el modelo Reporte."""

    def test_crear_reporte(self, app, carrera_materia_periodo, seed_data):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]
        reporte = Reporte(
            idPeriodo=periodo.idPeriodo,
            idLocacion=locacion.id_locacion,
            nombreHoja="Test Hoja",
            rutaArchivo="/tmp/test.xlsx"
        )
        db.session.add(reporte)
        db.session.commit()
        assert reporte.idReporte is not None

    def test_to_dict(self, app, carrera_materia_periodo, seed_data):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]
        reporte = Reporte(
            idPeriodo=periodo.idPeriodo,
            idLocacion=locacion.id_locacion,
            nombreHoja="Test Hoja",
            rutaArchivo="/tmp/test.xlsx"
        )
        db.session.add(reporte)
        db.session.commit()
        data = reporte.to_dict()
        assert data["nombreHoja"] == "Test Hoja"
        assert data["periodoNombre"] == "2do cuatrimestre 2025"
        assert data["locacionNombre"] == "Anasagasti"

    def test_repr(self, app, carrera_materia_periodo, seed_data):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]
        reporte = Reporte(
            idPeriodo=periodo.idPeriodo,
            idLocacion=locacion.id_locacion,
            nombreHoja="Test Hoja",
            rutaArchivo="/tmp/test.xlsx"
        )
        db.session.add(reporte)
        db.session.commit()
        assert "Test Hoja" in repr(reporte)


class TestRelaciones:
    """Tests para relaciones entre modelos."""

    def test_locacion_tiene_aulas(self, app, aula_con_equipamiento):
        loc = aula_con_equipamiento["locacion"]
        assert len(loc.aulas) >= 1

    def test_aula_tiene_asignaciones(self, app, asignacion_ejemplo):
        aula = db.session.get(Aula, asignacion_ejemplo.id_aula)
        assert len(aula.asignaciones) >= 1

    def test_carrera_tiene_materias(self, app, carrera_materia_periodo):
        carrera = carrera_materia_periodo["carrera"]
        assert len(carrera.materias) >= 1
