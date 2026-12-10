"""Tests para los modelos de base de datos (models/database.py).

Cubre la creacion y serializacion to_dict() de los 16 modelos:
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
    - Docente
    - DisponibilidadDocente
    - DocenteHorarioPreferido
    - Usuario
    - AuditoriaBackup
    - Reporte
"""

from models.database import (
    AsignacionEquipamientoRequerido,
    AuditoriaBackup,
    Aula,
    AulaEquipamiento,
    Carrera,
    DisponibilidadDocente,
    Docente,
    DocenteHorarioPreferido,
    Equipamiento,
    HorarioLocacion,
    Locacion,
    Materia,
    Periodo,
    Reporte,
    Usuario,
    db,
)


class TestLocacion:
    """Tests para el modelo Locacion."""

    def test_crear_locacion(self, app):
        loc = Locacion(
            nombre="Test", direccion="Calle 123", preferencia_uso="Test"
        )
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
            dia_semana=7,
            hora_apertura="08:00",
            hora_cierre="22:00",
        )
        db.session.add(horario)
        db.session.commit()
        assert horario.id_horario is not None

    def test_to_dict(self, app, seed_data):
        loc = seed_data["locaciones"][0]
        horario = HorarioLocacion(
            id_locacion=loc.id_locacion,
            dia_semana=7,
            hora_apertura="08:00",
            hora_cierre="22:00",
        )
        db.session.add(horario)
        db.session.commit()
        data = horario.to_dict()
        assert data["dia_semana"] == 7
        assert data["dia_nombre"] == "Domingo"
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
            cantidad=2,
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
            cantidad=2,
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
            esPosgrado=False,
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
            esPosgrado=True,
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
            cantidad_requerida=2,
        )
        db.session.add(aer)
        db.session.commit()
        assert aer.cantidad_requerida == 2

    def test_to_dict(self, app, asignacion_ejemplo, seed_data):
        equip = seed_data["equipamientos"][0]
        aer = AsignacionEquipamientoRequerido(
            id_asignacion=asignacion_ejemplo.id_asignacion,
            id_equipamiento=equip.id_equipamiento,
            cantidad_requerida=2,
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
            regimen="anual",
        )
        db.session.add(materia)
        db.session.commit()
        assert materia.idMateria is not None
        assert materia.modalidad == "presencial"

    def test_to_dict(self, app, carrera_materia_periodo):
        materia = carrera_materia_periodo["materia"]
        data = materia.to_dict()
        assert data["codigoSiu"] == "B1234"
        assert data["nombre"] == "Programación I"
        assert data["carreraNombre"] == "Ingeniería en Computación"
        assert data["modalidad"] == "presencial"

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


class TestDocente:
    """Tests para el modelo Docente."""

    def test_crear_docente_con_relaciones(
        self, app, carrera_materia_periodo, aula_con_equipamiento
    ):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        aula = aula_con_equipamiento["aula"]
        docente = Docente(
            nombre="Ana Perez",
            email="ana@example.com",
            telefono="1234",
            legajo="L-001",
            observaciones="Perfil",
        )
        docente.carreras.append(carrera)
        docente.materias.append(materia)
        docente.aulas_preferidas.append(aula)
        docente.disponibilidades.append(
            DisponibilidadDocente(
                dia_semana=1,
                hora_inicio="08:00",
                hora_fin="12:00",
            )
        )
        docente.horarios_preferidos.append(
            DocenteHorarioPreferido(
                dia_semana=2,
                hora_inicio="14:00",
                hora_fin="18:00",
            )
        )
        db.session.add(docente)
        db.session.commit()

        assert docente.id_docente is not None
        assert docente.activo is True
        assert docente.carreras == [carrera]
        assert docente.materias == [materia]
        assert docente.disponibilidades[0].id_disponibilidad is not None

    def test_to_dict(self, app, carrera_materia_periodo, aula_con_equipamiento):
        carrera = carrera_materia_periodo["carrera"]
        materia = carrera_materia_periodo["materia"]
        aula = aula_con_equipamiento["aula"]
        docente = Docente(nombre="Ana Perez", legajo="L-001")
        docente.carreras.append(carrera)
        docente.materias.append(materia)
        docente.aulas_preferidas.append(aula)
        docente.disponibilidades.append(
            DisponibilidadDocente(
                dia_semana=1,
                hora_inicio="08:00",
                hora_fin="12:00",
            )
        )
        docente.horarios_preferidos.append(
            DocenteHorarioPreferido(
                dia_semana=2,
                hora_inicio="14:00",
                hora_fin="18:00",
            )
        )
        db.session.add(docente)
        db.session.commit()

        data = docente.to_dict()

        assert data["nombre"] == "Ana Perez"
        assert data["legajo"] == "L-001"
        assert data["carreras"] == ["Ingeniería en Computación"]
        assert data["materias"] == ["Programación I"]
        assert data["aulas_preferidas"] == ["B103"]
        assert data["disponibilidades"][0]["dia_nombre"] == "Lunes"
        assert data["horarios_preferidos"][0]["hora_inicio"] == "14:00"

    def test_repr(self, app):
        docente = Docente(nombre="Ana Perez")
        assert repr(docente) == "<Docente Ana Perez>"


class TestDisponibilidadDocente:
    """Tests para el modelo DisponibilidadDocente."""

    def test_crear_disponibilidad(self, app):
        docente = Docente(nombre="Ana Perez")
        db.session.add(docente)
        db.session.flush()
        franja = DisponibilidadDocente(
            id_docente=docente.id_docente,
            dia_semana=3,
            hora_inicio="09:00",
            hora_fin="11:00",
        )
        db.session.add(franja)
        db.session.commit()
        assert franja.id_disponibilidad is not None

    def test_to_dict(self, app):
        docente = Docente(nombre="Ana Perez")
        db.session.add(docente)
        db.session.flush()
        franja = DisponibilidadDocente(
            id_docente=docente.id_docente,
            dia_semana=3,
            hora_inicio="09:00",
            hora_fin="11:00",
        )
        db.session.add(franja)
        db.session.commit()

        data = franja.to_dict()

        assert data["id_docente"] == docente.id_docente
        assert data["dia_semana"] == 3
        assert data["dia_nombre"] == "Miércoles"
        assert data["hora_inicio"] == "09:00"
        assert data["hora_fin"] == "11:00"


class TestDocenteHorarioPreferido:
    """Tests para el modelo DocenteHorarioPreferido."""

    def test_crear_horario_preferido(self, app):
        docente = Docente(nombre="Ana Perez")
        db.session.add(docente)
        db.session.flush()
        franja = DocenteHorarioPreferido(
            id_docente=docente.id_docente,
            dia_semana=5,
            hora_inicio="16:00",
            hora_fin="20:00",
        )
        db.session.add(franja)
        db.session.commit()
        assert franja.id_preferencia is not None

    def test_to_dict(self, app):
        docente = Docente(nombre="Ana Perez")
        db.session.add(docente)
        db.session.flush()
        franja = DocenteHorarioPreferido(
            id_docente=docente.id_docente,
            dia_semana=5,
            hora_inicio="16:00",
            hora_fin="20:00",
        )
        db.session.add(franja)
        db.session.commit()

        data = franja.to_dict()

        assert data["id_docente"] == docente.id_docente
        assert data["dia_nombre"] == "Viernes"
        assert data["hora_inicio"] == "16:00"
        assert data["hora_fin"] == "20:00"


class TestUsuario:
    """Tests para el modelo Usuario."""

    def test_password_se_hashea_y_valida(self, app):
        usuario = Usuario(nombre="ana", rol="secretaria", activo=True)
        usuario.set_password("clave-segura")
        db.session.add(usuario)
        db.session.commit()

        assert usuario.password_hash != "clave-segura"
        assert usuario.check_password("clave-segura") is True
        assert usuario.check_password("otra-clave") is False

    def test_to_dict_no_expone_el_hash(self, app):
        usuario = Usuario(nombre="ana", rol="secretaria", activo=True)
        usuario.set_password("clave-segura")
        db.session.add(usuario)
        db.session.commit()

        data = usuario.to_dict()

        assert data["nombre"] == "ana"
        assert data["rol"] == "secretaria"
        assert data["activo"] is True
        assert data["fecha_creacion"] is not None
        assert "password_hash" not in data

    def test_repr(self, app):
        usuario = Usuario(nombre="ana", rol="direccion")
        assert repr(usuario) == "<Usuario ana (direccion)>"


class TestAuditoriaBackup:
    """Tests para el modelo AuditoriaBackup."""

    def test_crear_registro(self, app):
        registro = AuditoriaBackup(
            usuario_nombre="sistema",
            accion="crear",
            archivo="backup_test.db",
            detalle="Respaldo manual",
        )
        db.session.add(registro)
        db.session.commit()
        assert registro.id_auditoria is not None
        assert registro.fecha is not None

    def test_to_dict(self, app):
        registro = AuditoriaBackup(
            usuario_nombre="sistema",
            accion="restaurar",
            archivo="backup_test.db",
            detalle="Restauracion manual",
        )
        db.session.add(registro)
        db.session.commit()

        data = registro.to_dict()

        assert data["usuario_nombre"] == "sistema"
        assert data["accion"] == "restaurar"
        assert data["archivo"] == "backup_test.db"
        assert data["detalle"] == "Restauracion manual"
        assert data["fecha"] is not None


class TestReporte:
    """Tests para el modelo Reporte."""

    def test_crear_reporte(self, app, carrera_materia_periodo, seed_data):
        periodo = carrera_materia_periodo["periodo"]
        locacion = seed_data["locaciones"][0]
        reporte = Reporte(
            idPeriodo=periodo.idPeriodo,
            idLocacion=locacion.id_locacion,
            nombreHoja="Test Hoja",
            rutaArchivo="/tmp/test.xlsx",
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
            rutaArchivo="/tmp/test.xlsx",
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
            rutaArchivo="/tmp/test.xlsx",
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
