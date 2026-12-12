"""Modelos de programacion: asignaciones y excepciones."""

from __future__ import annotations

from typing import Any

from data.modelos_base import DIAS_SEMANA, db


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
        color: Color hexadecimal propio de la asignacion, usado en eventos y
            asignaciones sin materia vinculada.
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
    idDictado = db.Column(
        db.Integer, db.ForeignKey("dictado_materia.idDictado"), nullable=True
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
    color = db.Column(db.String(20), nullable=True)

    docente = db.relationship("Docente", backref="asignaciones")
    materia = db.relationship("Materia", backref="asignaciones")
    dictado = db.relationship("DictadoMateria", backref="asignaciones")

    __table_args__ = (
        db.Index("ix_asignacion_aula_dia", "id_aula", "dia_semana"),
        db.Index("ix_asignacion_periodo", "idPeriodo"),
        db.Index("ix_asignacion_docente_dia", "id_docente", "dia_semana"),
        db.Index("ix_asignacion_dictado", "idDictado"),
    )

    equipamientos_requeridos = db.relationship(
        "AsignacionEquipamientoRequerido",
        backref="asignacion",
        cascade="all, delete-orphan",
    )

    def _materia_y_carrera(self) -> tuple[str | None, str | None]:
        """Obtiene el nombre de la materia y su carrera.

        Returns:
            tuple: Nombre de materia y nombre de carrera.
        """
        if not self.materia:
            return None, None
        carrera = self.materia.carrera.nombre if self.materia.carrera else None
        return self.materia.nombre, carrera

    def to_dict(self) -> dict[str, Any]:
        """Convierte la asignacion a un diccionario serializable.

        Returns:
            dict: Diccionario con todos los datos de la asignacion incluyendo
                nombres de aula, locacion y dia de la semana.
        """
        materiaNombre, carreraNombre = self._materia_y_carrera()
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
            "idDictado": self.idDictado,
            "dictadoComision": (
                self.dictado.comision if self.dictado else None
            ),
            "materiaNombre": materiaNombre,
            "carreraNombre": carreraNombre,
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
            "color": self.color,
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
