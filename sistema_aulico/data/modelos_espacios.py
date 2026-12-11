"""Modelos de espacios: locaciones, aulas y equipamientos."""

from __future__ import annotations

from typing import Any

from data.modelos_base import DIAS_SEMANA, db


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
