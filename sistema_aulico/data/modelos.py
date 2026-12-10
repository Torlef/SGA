"""Modelos de base de datos del Sistema de Gestión Áulica.

UNRN - Ingeniería en Computación.
"""

from datetime import datetime
from typing import Any

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event

db = SQLAlchemy()

ESPERA_SQLITE_MS = 5000


def configurar_sqlite(engine: Any) -> None:
    """Configura SQLite para concurrencia, espera e integridad referencial.

    Args:
        engine: Motor SQLAlchemy sobre el que se registran los PRAGMA.
    """
    if not event.contains(engine, "connect", _configurar_conexion_sqlite):
        event.listen(engine, "connect", _configurar_conexion_sqlite)


def _configurar_conexion_sqlite(
    dbapi_connection: Any, _connection_record: Any
) -> None:
    """Aplica los PRAGMA de SQLite a cada conexion nueva."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute(f"PRAGMA busy_timeout={ESPERA_SQLITE_MS}")
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


DIAS_SEMANA = {
    1: "Lunes",
    2: "Martes",
    3: "Miércoles",
    4: "Jueves",
    5: "Viernes",
    6: "Sábado",
    7: "Domingo",
}


class Locacion(db.Model):
    """Modelo que representa una locacion (edificio o sede).

    Attributes:
        id_locacion: Identificador unico de la locacion.
        nombre: Nombre de la locacion (unico).
        direccion: Direccion fisica de la locacion.
        preferencia_uso: Uso preferente de la locacion (ej: Ingenierias).
        horarios: Relacion uno a muchos con HorarioLocacion.
        aulas: Relacion uno a muchos con Aula.
    """

    __tablename__ = "locacion"

    id_locacion = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    direccion = db.Column(db.String(200), nullable=False)
    preferencia_uso = db.Column(db.String(200), nullable=True)

    horarios = db.relationship(
        "HorarioLocacion", backref="locacion", cascade="all, delete-orphan"
    )
    aulas = db.relationship(
        "Aula", backref="locacion", cascade="all, delete-orphan"
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte la locacion a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos de la locacion incluyendo horarios.
        """
        return {
            "id_locacion": self.id_locacion,
            "nombre": self.nombre,
            "direccion": self.direccion,
            "preferencia_uso": self.preferencia_uso,
            "horarios": [h.to_dict() for h in self.horarios],
        }

    def __repr__(self) -> str:
        """Representacion legible para depuracion.

        Returns:
            str: Texto que identifica la instancia.
        """
        return f"<Locacion {self.nombre}>"


class HorarioLocacion(db.Model):
    """Modelo que representa el horario de apertura/cierre de una locacion.

    Attributes:
        id_horario: Identificador unico del horario.
        id_locacion: Foreign key a la locacion.
        dia_semana: Dia de la semana (1=Lunes, 7=Domingo).
        hora_apertura: Hora de apertura en formato HH:MM.
        hora_cierre: Hora de cierre en formato HH:MM.
    """

    __tablename__ = "horario_locacion"

    id_horario = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_locacion = db.Column(
        db.Integer, db.ForeignKey("locacion.id_locacion"), nullable=False
    )
    dia_semana = db.Column(db.Integer, nullable=False)
    hora_apertura = db.Column(db.String(5), nullable=False)
    hora_cierre = db.Column(db.String(5), nullable=False)

    __table_args__ = (
        db.UniqueConstraint(
            "id_locacion", "dia_semana", name="unique_horario_locacion_dia"
        ),
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte el horario a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos del horario, incluido el
                nombre del dia.
        """
        return {
            "id_horario": self.id_horario,
            "id_locacion": self.id_locacion,
            "dia_semana": self.dia_semana,
            "dia_nombre": DIAS_SEMANA.get(self.dia_semana, "?"),
            "hora_apertura": self.hora_apertura,
            "hora_cierre": self.hora_cierre,
        }


class Equipamiento(db.Model):
    """Modelo que representa un tipo de equipamiento (catalogo).

    Attributes:
        id_equipamiento: Identificador unico del equipamiento.
        nombre: Nombre del equipamiento (unico).
    """

    __tablename__ = "equipamiento"

    id_equipamiento = db.Column(
        db.Integer, primary_key=True, autoincrement=True
    )
    nombre = db.Column(db.String(100), nullable=False, unique=True)

    def to_dict(self) -> dict[str, Any]:
        """Convierte el equipamiento a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos del equipamiento.
        """
        return {
            "id_equipamiento": self.id_equipamiento,
            "nombre": self.nombre,
        }


class AulaEquipamiento(db.Model):
    """Modelo que representa la relacion entre un aula y su equipamiento.

    Attributes:
        id_aula: Foreign key al aula.
        id_equipamiento: Foreign key al equipamiento.
        cantidad: Cantidad de ese equipamiento en el aula.
    """

    __tablename__ = "aula_equipamiento"

    id_aula = db.Column(
        db.Integer, db.ForeignKey("aula.id_aula"), primary_key=True
    )
    id_equipamiento = db.Column(
        db.Integer,
        db.ForeignKey("equipamiento.id_equipamiento"),
        primary_key=True,
    )
    cantidad = db.Column(db.Integer, nullable=False, default=1)

    equipamiento = db.relationship("Equipamiento")

    def to_dict(self) -> dict[str, Any]:
        """Convierte la relacion aula-equipamiento a un diccionario.

        Returns:
            dict: Diccionario con los datos del equipamiento del aula.
        """
        return {
            "id_equipamiento": self.id_equipamiento,
            "nombre": self.equipamiento.nombre,
            "cantidad": self.cantidad,
        }


class Aula(db.Model):
    """Modelo que representa un aula fisica.

    Attributes:
        id_aula: Identificador unico del aula.
        nombre: Nombre o identificador del aula (ej: B103, Lab Quimica).
        id_locacion: Foreign key a la locacion donde se encuentra.
        capacidad: Capacidad maxima de personas.
        abrible: Indica si el aula puede unirse con otra adyacente.
        id_aula_adyacente: Foreign key al aula adyacente (si es abrible).
        id_aula_adyacente2: Segunda aula adyacente opcional.
        esPosgrado: Indica si el aula es prioritaria para posgrado.
        equipamientos: Relacion uno a muchos con AulaEquipamiento.
        asignaciones: Relacion uno a muchos con Asignacion.
        aula_adyacente: Relacion con el aula adyacente.
    """

    __tablename__ = "aula"

    id_aula = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(100), nullable=False)
    id_locacion = db.Column(
        db.Integer, db.ForeignKey("locacion.id_locacion"), nullable=False
    )
    capacidad = db.Column(db.Integer, nullable=False)
    abrible = db.Column(db.Boolean, default=False)
    id_aula_adyacente = db.Column(
        db.Integer, db.ForeignKey("aula.id_aula"), nullable=True
    )
    id_aula_adyacente2 = db.Column(
        "id_aula_adyacente_2",
        db.Integer,
        db.ForeignKey("aula.id_aula"),
        nullable=True,
    )
    esPosgrado = db.Column(db.Boolean, default=False)

    __table_args__ = (
        db.UniqueConstraint(
            "id_locacion", "nombre", name="unique_aula_nombre_locacion"
        ),
    )

    equipamientos = db.relationship(
        "AulaEquipamiento", backref="aula", cascade="all, delete-orphan"
    )
    asignaciones = db.relationship(
        "Asignacion", backref="aula", cascade="all, delete-orphan"
    )
    aula_adyacente = db.relationship(
        "Aula", remote_side=[id_aula], foreign_keys=[id_aula_adyacente]
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte el aula a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos del aula, su locacion y sus
                equipamientos.
        """
        return {
            "id_aula": self.id_aula,
            "nombre": self.nombre,
            "id_locacion": self.id_locacion,
            "locacion_nombre": self.locacion.nombre if self.locacion else None,
            "capacidad": self.capacidad,
            "abrible": self.abrible,
            "id_aula_adyacente": self.id_aula_adyacente,
            "id_aula_adyacente_2": self.id_aula_adyacente2,
            "esPosgrado": self.esPosgrado,
            "equipamientos": [e.to_dict() for e in self.equipamientos],
        }


class Asignacion(db.Model):
    """Modelo que representa la asignacion de una materia a un aula.

    Attributes:
        id_asignacion: Identificador unico de la asignacion.
        id_aula: Foreign key al aula (nullable para materias virtuales).
        tipo_uso: Tipo de uso (grado, posgrado, evento).
        materia_codigo: Codigo de la materia.
        evento_codigo: Codigo del evento (si tipo_uso es evento).
        docente_responsable: Nombre del docente a cargo.
        dia_semana: Dia de la semana (1=Lunes, 7=Domingo).
        hora_inicio: Hora de inicio en formato HH:MM.
        hora_fin: Hora de fin en formato HH:MM.
        fecha_inicio: Fecha de inicio de la asignacion.
        fecha_fin: Fecha de fin de la asignacion.
        cantidad_asistentes: Cantidad esperada de asistentes.
        prioridad_secretaria: Indica si tiene prioridad de Secretaria Academica.
        virtualizada: Indica si la clase no reserva disponibilidad fisica.
        fecha_virtualizacion: Fecha en que se virtualizo la clase.
        idCarrera: Foreign key a la carrera (nuevo campo v2.0).
        idMateria: Foreign key a la materia (nuevo campo v2.0).
        idPeriodo: Foreign key al periodo academico (nuevo campo v2.0).
        tipoComision: Tipo de comision (Teorico, Practico, T-P)
            (nuevo campo v2.0).
        linkVirtual: URL de Zoom/Meet para clases virtuales (nuevo campo v2.0).
        cupo: Cupo maximo de la comision (nuevo campo v2.0).
        auxiliar: Nombre del auxiliar docente (nuevo campo v2.0).
        promociona: Indica si la materia promociona (nuevo campo v2.0).
        dias_virtuales: Dias de la cursada que son virtuales en modalidad
            hibrida, separados por coma.
        frecuencia_semanas: Cada cuantas semanas se repite la clase (1 =
            semanal, 2 = bisemanal, 3 = trisemanal).
    """

    __tablename__ = "asignacion"

    id_asignacion = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_aula = db.Column(
        db.Integer, db.ForeignKey("aula.id_aula"), nullable=True
    )
    tipo_uso = db.Column(db.String(20), nullable=False)
    materia_codigo = db.Column(db.String(50), nullable=True)
    evento_codigo = db.Column(db.String(50), nullable=True)
    docente_responsable = db.Column(db.String(150), nullable=True)
    dia_semana = db.Column(db.Integer, nullable=False)
    hora_inicio = db.Column(db.String(5), nullable=False)
    hora_fin = db.Column(db.String(5), nullable=False)
    fecha_inicio = db.Column(db.Date, nullable=False)
    fecha_fin = db.Column(db.Date, nullable=False)
    cantidad_asistentes = db.Column(db.Integer, nullable=False)
    prioridad_secretaria = db.Column(db.Boolean, default=False)
    virtualizada = db.Column(db.Boolean, default=False)
    fecha_virtualizacion = db.Column(db.Date, nullable=True)
    idCarrera = db.Column(
        db.Integer, db.ForeignKey("carrera.idCarrera"), nullable=True
    )
    idMateria = db.Column(
        db.Integer, db.ForeignKey("materia.idMateria"), nullable=True
    )
    idPeriodo = db.Column(
        db.Integer, db.ForeignKey("periodo.idPeriodo"), nullable=False
    )
    id_docente = db.Column(
        db.Integer, db.ForeignKey("docente.id_docente"), nullable=True
    )
    tipoComision = db.Column(db.String(50), nullable=True)
    linkVirtual = db.Column(db.String(300), nullable=True)
    cupo = db.Column(db.Integer, nullable=True)
    auxiliar = db.Column(db.String(150), nullable=True)
    promociona = db.Column(db.String(50), nullable=True)
    nota = db.Column(db.String(20), nullable=True)
    dias_virtuales = db.Column(db.String(120), nullable=True)
    modalidad = db.Column(db.String(20), nullable=True, default="presencial")
    frecuencia_semanas = db.Column(db.Integer, nullable=False, default=1)

    docente = db.relationship("Docente", backref="asignaciones")

    __table_args__ = (
        db.Index("ix_asignacion_aula_dia", "id_aula", "dia_semana"),
        db.Index("ix_asignacion_periodo", "idPeriodo"),
        db.Index("ix_asignacion_docente_dia", "id_docente", "dia_semana"),
    )

    equipamientos_requeridos = db.relationship(
        "AsignacionEquipamientoRequerido",
        backref="asignacion",
        cascade="all, delete-orphan",
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte la asignacion a un diccionario serializable.

        Returns:
            dict: Diccionario con todos los datos de la asignacion incluyendo
                nombres de aula, locacion y dia de la semana.
        """
        return {
            "id_asignacion": self.id_asignacion,
            "id_aula": self.id_aula,
            "aula_nombre": self.aula.nombre if self.aula else None,
            "locacion_nombre": (
                self.aula.locacion.nombre
                if self.aula and self.aula.locacion
                else None
            ),
            "tipo_uso": self.tipo_uso,
            "materia_codigo": self.materia_codigo,
            "evento_codigo": self.evento_codigo,
            "docente_responsable": self.docente_responsable,
            "id_docente": self.id_docente,
            "dia_semana": self.dia_semana,
            "dia_nombre": DIAS_SEMANA.get(self.dia_semana, "?"),
            "hora_inicio": self.hora_inicio,
            "hora_fin": self.hora_fin,
            "fecha_inicio": (
                self.fecha_inicio.isoformat() if self.fecha_inicio else None
            ),
            "fecha_fin": self.fecha_fin.isoformat() if self.fecha_fin else None,
            "cantidad_asistentes": self.cantidad_asistentes,
            "prioridad_secretaria": self.prioridad_secretaria,
            "virtualizada": self.virtualizada,
            "fecha_virtualizacion": (
                self.fecha_virtualizacion.isoformat()
                if self.fecha_virtualizacion
                else None
            ),
            "idCarrera": self.idCarrera,
            "idMateria": self.idMateria,
            "idPeriodo": self.idPeriodo,
            "tipoComision": self.tipoComision,
            "linkVirtual": self.linkVirtual,
            "cupo": self.cupo,
            "auxiliar": self.auxiliar,
            "promociona": self.promociona,
            "nota": self.nota,
            "dias_virtuales": self.dias_virtuales,
            "modalidad": self.modalidad,
            "frecuencia_semanas": self.frecuencia_semanas,
        }


class ExcepcionAsignacion(db.Model):
    """Representa una excepcion en una ocurrencia de una asignacion.

    Attributes:
        id_excepcion: Identificador unico de la excepcion.
        id_asignacion: Asignacion recurrente afectada.
        fecha: Fecha puntual de la ocurrencia modificada.
        tipo: ``cancelada`` o ``reubicada``.
        id_aula: Aula alternativa, si corresponde.
        hora_inicio: Hora alternativa, si corresponde.
        hora_fin: Hora alternativa, si corresponde.
        motivo: Texto libre para explicar el cambio.
    """

    __tablename__ = "excepcion_asignacion"

    id_excepcion = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_asignacion = db.Column(
        db.Integer,
        db.ForeignKey("asignacion.id_asignacion"),
        nullable=False,
    )
    fecha = db.Column(db.Date, nullable=False)
    tipo = db.Column(db.String(20), nullable=False, default="reubicada")
    id_aula = db.Column(
        db.Integer, db.ForeignKey("aula.id_aula"), nullable=True
    )
    hora_inicio = db.Column(db.String(5), nullable=True)
    hora_fin = db.Column(db.String(5), nullable=True)
    motivo = db.Column(db.Text, nullable=True)

    asignacion = db.relationship(
        "Asignacion",
        backref=db.backref(
            "excepciones",
            lazy="select",
            cascade="all, delete-orphan",
        ),
    )
    aula = db.relationship("Aula")

    __table_args__ = (
        db.UniqueConstraint(
            "id_asignacion",
            "fecha",
            name="unique_excepcion_asignacion_fecha",
        ),
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte la excepcion a un diccionario serializable.

        Returns:
            dict: Datos de la excepcion con la fecha en formato ISO.
        """
        return {
            "id_excepcion": self.id_excepcion,
            "id_asignacion": self.id_asignacion,
            "fecha": self.fecha.isoformat() if self.fecha else None,
            "tipo": self.tipo,
            "id_aula": self.id_aula,
            "hora_inicio": self.hora_inicio,
            "hora_fin": self.hora_fin,
            "motivo": self.motivo,
        }


class AsignacionEquipamientoRequerido(db.Model):
    """Modelo que representa el equipamiento requerido por una asignacion.

    Attributes:
        id_asignacion: Foreign key a la asignacion.
        id_equipamiento: Foreign key al equipamiento.
        cantidad_requerida: Cantidad requerida de ese equipamiento.
    """

    __tablename__ = "asignacion_equipamiento_requerido"

    id_asignacion = db.Column(
        db.Integer, db.ForeignKey("asignacion.id_asignacion"), primary_key=True
    )
    id_equipamiento = db.Column(
        db.Integer,
        db.ForeignKey("equipamiento.id_equipamiento"),
        primary_key=True,
    )
    cantidad_requerida = db.Column(db.Integer, nullable=False, default=1)

    equipamiento = db.relationship("Equipamiento")

    def to_dict(self) -> dict[str, Any]:
        """Convierte la relacion asignacion-equipamiento a un diccionario.

        Returns:
            dict: Diccionario con los datos del equipamiento requerido.
        """
        return {
            "id_equipamiento": self.id_equipamiento,
            "nombre": self.equipamiento.nombre,
            "cantidad_requerida": self.cantidad_requerida,
        }


class Carrera(db.Model):
    """Modelo que representa una carrera academica.

    Attributes:
        idCarrera: Identificador unico de la carrera.
        nombre: Nombre completo de la carrera (unico).
        codigo: Codigo corto opcional para identificacion rapida.
        materias: Relacion uno a muchos con las materias de la carrera.
    """

    __tablename__ = "carrera"

    idCarrera = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(150), nullable=False, unique=True)
    codigo = db.Column(db.String(50), nullable=True)

    materias = db.relationship(
        "Materia", backref="carrera", cascade="all, delete-orphan"
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte la carrera a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos de la carrera.
        """
        return {
            "idCarrera": self.idCarrera,
            "nombre": self.nombre,
            "codigo": self.codigo,
        }

    def __repr__(self) -> str:
        """Representacion legible para depuracion.

        Returns:
            str: Texto que identifica la instancia.
        """
        return f"<Carrera {self.nombre}>"


class Materia(db.Model):
    """Modelo que representa una materia de una carrera.

    Attributes:
        idMateria: Identificador unico de la materia.
        codigoSiu: Codigo del sistema SIU de la universidad.
        nombre: Nombre completo de la materia.
        idCarrera: Foreign key a la carrera a la que pertenece.
        regimen: Regimen de cursado (cuatrimestral o anual).
        esVirtual: Indica si la materia es virtual por defecto.
        modalidad: Modalidad declarada de la materia (presencial, virtual o
            hibrida). Es un valor por defecto; cada asignacion puede tener
            la suya.
        anioPlan: Ano del plan de estudios al que pertenece (1, 2, 3, etc).
        color: Color hexadecimal para visualizacion en calendario (ej: #1976d2).
    """

    __tablename__ = "materia"

    idMateria = db.Column(db.Integer, primary_key=True, autoincrement=True)
    codigoSiu = db.Column(db.String(50), nullable=True)
    nombre = db.Column(db.String(200), nullable=False)
    idCarrera = db.Column(
        db.Integer, db.ForeignKey("carrera.idCarrera"), nullable=False
    )
    regimen = db.Column(db.String(20), default="cuatrimestral")
    esVirtual = db.Column(db.Boolean, default=False)
    modalidad = db.Column(db.String(20), nullable=False, default="presencial")
    anioPlan = db.Column(db.Integer, nullable=True)
    color = db.Column(db.String(20), nullable=True)
    cupo = db.Column(db.Integer, nullable=True)

    auxiliares = db.relationship(
        "Docente",
        secondary="materia_auxiliar",
        backref="materias_auxiliar",
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte la materia a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos de la materia, incluido el
                nombre de la carrera.
        """
        return {
            "idMateria": self.idMateria,
            "codigoSiu": self.codigoSiu,
            "nombre": self.nombre,
            "idCarrera": self.idCarrera,
            "carreraNombre": self.carrera.nombre if self.carrera else None,
            "regimen": self.regimen,
            "esVirtual": self.esVirtual,
            "modalidad": self.modalidad,
            "anioPlan": self.anioPlan,
            "color": self.color,
            "cupo": self.cupo,
        }

    def __repr__(self) -> str:
        """Representacion legible para depuracion.

        Returns:
            str: Texto que identifica la instancia.
        """
        return f"<Materia {self.codigoSiu} - {self.nombre}>"


class Periodo(db.Model):
    """Modelo que representa un periodo academico (cuatrimestre o ano).

    Attributes:
        idPeriodo: Identificador unico del periodo.
        nombre: Nombre descriptivo del periodo (unico), por ejemplo
            "2do cuatrimestre 2025".
        anio: Ano del periodo.
        cuatrimestre: Numero de cuatrimestre (1 o 2).
        fecha_inicio: Fecha real de inicio del periodo.
        fecha_fin: Fecha real de fin del periodo.
    """

    __tablename__ = "periodo"

    idPeriodo = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    anio = db.Column(db.Integer, nullable=False)
    cuatrimestre = db.Column(db.Integer, nullable=False)
    fecha_inicio = db.Column(db.Date, nullable=True)
    fecha_fin = db.Column(db.Date, nullable=True)

    def to_dict(self) -> dict[str, Any]:
        """Convierte el periodo a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos del periodo.
        """
        return {
            "idPeriodo": self.idPeriodo,
            "nombre": self.nombre,
            "anio": self.anio,
            "cuatrimestre": self.cuatrimestre,
            "fecha_inicio": (
                self.fecha_inicio.isoformat() if self.fecha_inicio else None
            ),
            "fecha_fin": (
                self.fecha_fin.isoformat() if self.fecha_fin else None
            ),
        }

    def __repr__(self) -> str:
        """Representacion legible para depuracion.

        Returns:
            str: Texto que identifica la instancia.
        """
        return f"<Periodo {self.nombre}>"


docente_materia = db.Table(
    "docente_materia",
    db.Column(
        "id_docente",
        db.Integer,
        db.ForeignKey("docente.id_docente"),
        primary_key=True,
    ),
    db.Column(
        "idMateria",
        db.Integer,
        db.ForeignKey("materia.idMateria"),
        primary_key=True,
    ),
)

materia_auxiliar = db.Table(
    "materia_auxiliar",
    db.Column(
        "id_docente",
        db.Integer,
        db.ForeignKey("docente.id_docente"),
        primary_key=True,
    ),
    db.Column(
        "idMateria",
        db.Integer,
        db.ForeignKey("materia.idMateria"),
        primary_key=True,
    ),
)

docente_carrera = db.Table(
    "docente_carrera",
    db.Column(
        "id_docente",
        db.Integer,
        db.ForeignKey("docente.id_docente"),
        primary_key=True,
    ),
    db.Column(
        "idCarrera",
        db.Integer,
        db.ForeignKey("carrera.idCarrera"),
        primary_key=True,
    ),
)

docente_aula_preferida = db.Table(
    "docente_aula_preferida",
    db.Column(
        "id_docente",
        db.Integer,
        db.ForeignKey("docente.id_docente"),
        primary_key=True,
    ),
    db.Column(
        "id_aula", db.Integer, db.ForeignKey("aula.id_aula"), primary_key=True
    ),
)


class Docente(db.Model):
    """Modelo que representa un docente y sus preferencias academicas.

    Attributes:
        id_docente: Identificador unico del docente.
        nombre: Nombre completo del docente.
        email: Correo electronico de contacto.
        telefono: Telefono de contacto.
        activo: Indica si el docente esta activo.
        observaciones: Notas adicionales.
        carreras: Carreras en las que se desempena.
        materias: Materias que dicta.
        aulas_preferidas: Aulas que suele preferir.
        disponibilidades: Franjas horarias en las que puede dictar.
        horarios_preferidos: Franjas horarias que prefiere.
    """

    __tablename__ = "docente"

    id_docente = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), nullable=True)
    telefono = db.Column(db.String(50), nullable=True)
    legajo = db.Column(db.String(50), nullable=True)
    activo = db.Column(db.Boolean, default=True)
    observaciones = db.Column(db.Text, nullable=True)

    carreras = db.relationship(
        "Carrera",
        secondary=docente_carrera,
        backref="docentes",
    )
    materias = db.relationship(
        "Materia",
        secondary=docente_materia,
        backref="docentes",
    )
    aulas_preferidas = db.relationship(
        "Aula",
        secondary=docente_aula_preferida,
        backref="docentes",
    )
    disponibilidades = db.relationship(
        "DisponibilidadDocente",
        backref="docente",
        cascade="all, delete-orphan",
        order_by="DisponibilidadDocente.dia_semana",
    )
    horarios_preferidos = db.relationship(
        "DocenteHorarioPreferido",
        backref="docente",
        cascade="all, delete-orphan",
        order_by="DocenteHorarioPreferido.dia_semana",
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte el docente a un diccionario serializable.

        Returns:
            dict: Datos del docente, sus carreras, materias, aulas y franjas.
        """
        return {
            "id_docente": self.id_docente,
            "nombre": self.nombre,
            "email": self.email,
            "telefono": self.telefono,
            "legajo": self.legajo,
            "activo": self.activo,
            "observaciones": self.observaciones,
            "carreras": [c.nombre for c in self.carreras],
            "materias": [m.nombre for m in self.materias],
            "aulas_preferidas": [a.nombre for a in self.aulas_preferidas],
            "disponibilidades": [d.to_dict() for d in self.disponibilidades],
            "horarios_preferidos": [
                h.to_dict() for h in self.horarios_preferidos
            ],
        }

    def __repr__(self) -> str:
        """Representacion legible para depuracion.

        Returns:
            str: Texto que identifica la instancia.
        """
        return f"<Docente {self.nombre}>"


class DisponibilidadDocente(db.Model):
    """Modelo que representa una franja de disponibilidad de un docente.

    Attributes:
        id_disponibilidad: Identificador unico de la franja.
        id_docente: Foreign key al docente.
        dia_semana: Dia de la semana (1=Lunes, 7=Domingo).
        hora_inicio: Hora de inicio en formato HH:MM.
        hora_fin: Hora de fin en formato HH:MM.
    """

    __tablename__ = "docente_disponibilidad"

    id_disponibilidad = db.Column(
        db.Integer, primary_key=True, autoincrement=True
    )
    id_docente = db.Column(
        db.Integer, db.ForeignKey("docente.id_docente"), nullable=False
    )
    dia_semana = db.Column(db.Integer, nullable=False)
    hora_inicio = db.Column(db.String(5), nullable=False)
    hora_fin = db.Column(db.String(5), nullable=False)

    __table_args__ = (
        db.UniqueConstraint(
            "id_docente",
            "dia_semana",
            "hora_inicio",
            "hora_fin",
            name="unique_disponibilidad_docente",
        ),
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte la franja de disponibilidad a un diccionario.

        Returns:
            dict: Datos de la franja de disponibilidad.
        """
        return {
            "id_disponibilidad": self.id_disponibilidad,
            "id_docente": self.id_docente,
            "dia_semana": self.dia_semana,
            "dia_nombre": DIAS_SEMANA.get(self.dia_semana, "?"),
            "hora_inicio": self.hora_inicio,
            "hora_fin": self.hora_fin,
        }


class DocenteHorarioPreferido(db.Model):
    """Modelo que representa una franja horaria preferida de un docente.

    Attributes:
        id_preferencia: Identificador unico de la preferencia.
        id_docente: Foreign key al docente.
        dia_semana: Dia de la semana (1=Lunes, 7=Domingo).
        hora_inicio: Hora de inicio en formato HH:MM.
        hora_fin: Hora de fin en formato HH:MM.
    """

    __tablename__ = "docente_horario_preferido"

    id_preferencia = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_docente = db.Column(
        db.Integer, db.ForeignKey("docente.id_docente"), nullable=False
    )
    dia_semana = db.Column(db.Integer, nullable=False)
    hora_inicio = db.Column(db.String(5), nullable=False)
    hora_fin = db.Column(db.String(5), nullable=False)

    __table_args__ = (
        db.UniqueConstraint(
            "id_docente",
            "dia_semana",
            "hora_inicio",
            "hora_fin",
            name="unique_horario_preferido_docente",
        ),
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte la franja preferida a un diccionario serializable.

        Returns:
            dict: Datos de la franja preferida.
        """
        return {
            "id_preferencia": self.id_preferencia,
            "id_docente": self.id_docente,
            "dia_semana": self.dia_semana,
            "dia_nombre": DIAS_SEMANA.get(self.dia_semana, "?"),
            "hora_inicio": self.hora_inicio,
            "hora_fin": self.hora_fin,
        }


class Usuario(db.Model):
    """Modelo de usuario para autenticacion y roles.

    Attributes:
        id_usuario: Identificador unico del usuario.
        nombre: Nombre de usuario (unico).
        password_hash: Hash de la contrasena.
        rol: Rol del usuario (direccion, secretaria, docente).
        activo: Indica si el usuario puede iniciar sesion.
        fecha_creacion: Fecha de alta del usuario.
    """

    __tablename__ = "usuario"

    id_usuario = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(150), nullable=False, unique=True)
    password_hash = db.Column(db.String(255), nullable=False)
    rol = db.Column(db.String(20), nullable=False, default="docente")
    activo = db.Column(db.Boolean, default=True)
    fecha_creacion = db.Column(db.DateTime, default=datetime.now)

    def set_password(self, password: str) -> None:
        """Guarda el hash de la contrasena.

        Args:
            password: Contrasena en texto plano.
        """
        from werkzeug.security import generate_password_hash

        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Verifica una contrasena contra el hash guardado.

        Args:
            password: Contrasena en texto plano.

        Returns:
            bool: True si la contrasena coincide.
        """
        from werkzeug.security import check_password_hash

        return check_password_hash(self.password_hash, password)

    def to_dict(self) -> dict[str, Any]:
        """Convierte el usuario a un diccionario serializable.

        Returns:
            dict: Datos del usuario.
        """
        return {
            "id_usuario": self.id_usuario,
            "nombre": self.nombre,
            "rol": self.rol,
            "activo": self.activo,
            "fecha_creacion": (
                self.fecha_creacion.isoformat() if self.fecha_creacion else None
            ),
        }

    def __repr__(self) -> str:
        """Representacion legible para depuracion.

        Returns:
            str: Texto que identifica la instancia.
        """
        return f"<Usuario {self.nombre} ({self.rol})>"


class AuditoriaBackup(db.Model):
    """Registro de creacion y restauracion de respaldos.

    Attributes:
        id_auditoria: Identificador unico del registro.
        id_usuario: Usuario que realizo la accion (puede ser nulo).
        usuario_nombre: Nombre del usuario o "sistema".
        accion: crear, automatico o restaurar.
        archivo: Nombre del archivo de respaldo.
        detalle: Descripcion adicional.
        fecha: Fecha y hora de la accion.
    """

    __tablename__ = "auditoria_backup"

    id_auditoria = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_usuario = db.Column(
        db.Integer, db.ForeignKey("usuario.id_usuario"), nullable=True
    )
    usuario_nombre = db.Column(
        db.String(150), nullable=False, default="sistema"
    )
    accion = db.Column(db.String(20), nullable=False)
    archivo = db.Column(db.String(300), nullable=False)
    detalle = db.Column(db.Text, nullable=True)
    fecha = db.Column(db.DateTime, default=datetime.now)

    def to_dict(self) -> dict[str, Any]:
        """Convierte el registro a un diccionario serializable.

        Returns:
            dict: Datos del registro de auditoria.
        """
        return {
            "id_auditoria": self.id_auditoria,
            "id_usuario": self.id_usuario,
            "usuario_nombre": self.usuario_nombre,
            "accion": self.accion,
            "archivo": self.archivo,
            "detalle": self.detalle,
            "fecha": self.fecha.isoformat() if self.fecha else None,
        }


class Reporte(db.Model):
    """Modelo que representa un reporte Excel generado.

    Attributes:
        idReporte: Identificador unico del reporte.
        idPeriodo: Foreign key al periodo del reporte.
        idLocacion: Foreign key a la locacion del reporte.
        nombreHoja: Nombre de la hoja en el Excel.
        fechaGeneracion: Fecha y hora de generacion del reporte.
        rutaArchivo: Ruta al archivo Excel generado.
    """

    __tablename__ = "reporte"

    idReporte = db.Column(db.Integer, primary_key=True, autoincrement=True)
    idPeriodo = db.Column(
        db.Integer, db.ForeignKey("periodo.idPeriodo"), nullable=False
    )
    idLocacion = db.Column(
        db.Integer, db.ForeignKey("locacion.id_locacion"), nullable=False
    )
    nombreHoja = db.Column(db.String(100), nullable=False)
    fechaGeneracion = db.Column(db.DateTime, default=datetime.now)
    rutaArchivo = db.Column(db.String(300), nullable=False)

    periodo = db.relationship("Periodo")
    locacion = db.relationship("Locacion")

    def to_dict(self) -> dict[str, Any]:
        """Convierte el reporte a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos del reporte, incluidos los
                nombres de periodo y locacion.
        """
        return {
            "idReporte": self.idReporte,
            "idPeriodo": self.idPeriodo,
            "periodoNombre": self.periodo.nombre if self.periodo else None,
            "idLocacion": self.idLocacion,
            "locacionNombre": self.locacion.nombre if self.locacion else None,
            "nombreHoja": self.nombreHoja,
            "fechaGeneracion": (
                self.fechaGeneracion.isoformat()
                if self.fechaGeneracion
                else None
            ),
            "rutaArchivo": self.rutaArchivo,
        }

    def __repr__(self) -> str:
        """Representacion legible para depuracion.

        Returns:
            str: Texto que identifica la instancia.
        """
        return f"<Reporte {self.nombreHoja}>"
