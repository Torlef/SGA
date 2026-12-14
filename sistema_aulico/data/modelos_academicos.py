"""Modelos academicos: carreras, materias, periodos y docentes."""

from __future__ import annotations

from typing import Any

from data.modelos_base import DIAS_SEMANA, db


class Carrera(db.Model):
    """Modelo que representa una carrera academica.

    Attributes:
        idCarrera: Identificador unico de la carrera.
        nombre: Nombre completo de la carrera (unico).
        codigo: Codigo corto opcional para identificacion rapida.
        anios: Cantidad de años del plan de estudios (1 a 8).
        regimen: Regimen de cursado (cuatrimestral, semestral o anual).
        materias: Relacion uno a muchos con las materias de la carrera.
    """

    __tablename__ = "carrera"

    idCarrera = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(150), nullable=False, unique=True)
    codigo = db.Column(db.String(50), nullable=True)
    anios = db.Column(db.Integer, nullable=False, default=5, server_default="5")
    regimen = db.Column(
        db.String(20),
        nullable=False,
        default="cuatrimestral",
        server_default="cuatrimestral",
    )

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
            "anios": self.anios,
            "regimen": self.regimen,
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
        cuatrimestrePlan: Cuatrimestre del plan (0 anual, 1 o 2).
        idPeriodoDictado: Periodo habitual de dictado de la materia.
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
    cuatrimestrePlan = db.Column(db.Integer, nullable=True)
    idPeriodoDictado = db.Column(
        db.Integer, db.ForeignKey("periodo.idPeriodo"), nullable=True
    )
    color = db.Column(db.String(20), nullable=True)
    cupo = db.Column(db.Integer, nullable=True)

    periodo_dictado = db.relationship(
        "Periodo", backref=db.backref("materias_dictado", lazy=True)
    )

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
            "cuatrimestrePlan": self.cuatrimestrePlan,
            "idPeriodoDictado": self.idPeriodoDictado,
            "periodoDictadoNombre": (
                self.periodo_dictado.nombre if self.periodo_dictado else None
            ),
            "color": self.color,
            "cupo": self.cupo,
        }

    def __repr__(self) -> str:
        """Representacion legible para depuracion.

        Returns:
            str: Texto que identifica la instancia.
        """
        return f"<Materia {self.codigoSiu} - {self.nombre}>"


class DictadoMateria(db.Model):
    """Representa una oferta concreta de una materia en un periodo.

    Attributes:
        idDictado: Identificador unico del dictado.
        idMateria: Materia dictada.
        idPeriodo: Periodo de la cursada.
        id_docente: Docente responsable por defecto.
        id_auxiliar: Auxiliar por defecto.
        comision: Nombre o tipo de comision.
        cupo: Cupo por defecto de la comision.
        modalidad: Modalidad por defecto.
        activo: Indica si el dictado esta vigente.
        observaciones: Notas adicionales.
    """

    __tablename__ = "dictado_materia"
    __table_args__ = (
        db.UniqueConstraint(
            "idMateria",
            "idPeriodo",
            "comision",
            name="ux_dictado_materia_periodo_comision",
        ),
    )

    idDictado = db.Column(db.Integer, primary_key=True, autoincrement=True)
    idMateria = db.Column(
        db.Integer, db.ForeignKey("materia.idMateria"), nullable=False
    )
    idPeriodo = db.Column(
        db.Integer, db.ForeignKey("periodo.idPeriodo"), nullable=False
    )
    id_docente = db.Column(
        db.Integer, db.ForeignKey("docente.id_docente"), nullable=True
    )
    id_auxiliar = db.Column(
        db.Integer, db.ForeignKey("docente.id_docente"), nullable=True
    )
    comision = db.Column(db.String(50), nullable=False, default="Única")
    cupo = db.Column(db.Integer, nullable=True)
    modalidad = db.Column(db.String(20), nullable=False, default="presencial")
    activo = db.Column(db.Boolean, default=True)
    observaciones = db.Column(db.Text, nullable=True)

    materia = db.relationship("Materia", backref="dictados")
    periodo = db.relationship("Periodo", backref="dictados")
    docente = db.relationship(
        "Docente", foreign_keys=[id_docente], backref="dictados"
    )
    auxiliar = db.relationship(
        "Docente", foreign_keys=[id_auxiliar], backref="dictados_auxiliar"
    )

    def to_dict(self) -> dict[str, Any]:
        """Convierte el dictado a un diccionario serializable.

        Returns:
            dict: Datos del dictado y sus relaciones principales.
        """
        return {
            "idDictado": self.idDictado,
            "idMateria": self.idMateria,
            "materiaNombre": self.materia.nombre if self.materia else None,
            "idPeriodo": self.idPeriodo,
            "periodoNombre": self.periodo.nombre if self.periodo else None,
            "id_docente": self.id_docente,
            "docenteNombre": self.docente.nombre if self.docente else None,
            "id_auxiliar": self.id_auxiliar,
            "auxiliarNombre": self.auxiliar.nombre if self.auxiliar else None,
            "comision": self.comision,
            "cupo": self.cupo,
            "modalidad": self.modalidad,
            "activo": self.activo,
            "observaciones": self.observaciones,
        }

    def __repr__(self) -> str:
        """Representacion legible para depuracion.

        Returns:
            str: Texto que identifica la instancia.
        """
        return f"<DictadoMateria {self.idDictado} - {self.comision}>"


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
