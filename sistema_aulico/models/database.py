"""
Modelos de base de datos - Sistema de Gestión Áulica
UNRN - Ingeniería en Computación
"""

from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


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

    horarios = db.relationship("HorarioLocacion", backref="locacion", cascade="all, delete-orphan")
    aulas = db.relationship("Aula", backref="locacion", cascade="all, delete-orphan")

    def to_dict(self):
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

    def __repr__(self):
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
    id_locacion = db.Column(db.Integer, db.ForeignKey("locacion.id_locacion"), nullable=False)
    dia_semana = db.Column(db.Integer, nullable=False)
    hora_apertura = db.Column(db.String(5), nullable=False)
    hora_cierre = db.Column(db.String(5), nullable=False)

    def to_dict(self):
        """Convierte el horario a un diccionario serializable.
        
        Returns:
            dict: Diccionario con los datos del horario incluyendo nombre del dia.
        """
        dias = {1: "Lunes", 2: "Martes", 3: "Miércoles",
                4: "Jueves", 5: "Viernes", 6: "Sábado", 7: "Domingo"}
        return {
            "id_horario": self.id_horario,
            "id_locacion": self.id_locacion,
            "dia_semana": self.dia_semana,
            "dia_nombre": dias.get(self.dia_semana, "?"),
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

    id_equipamiento = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)

    def to_dict(self):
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

    id_aula = db.Column(db.Integer, db.ForeignKey("aula.id_aula"), primary_key=True)
    id_equipamiento = db.Column(db.Integer, db.ForeignKey("equipamiento.id_equipamiento"), primary_key=True)
    cantidad = db.Column(db.Integer, nullable=False, default=1)

    equipamiento = db.relationship("Equipamiento")

    def to_dict(self):
        """Convierte la relacion aula-equipamiento a un diccionario serializable.
        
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
        esPosgrado: Indica si el aula es prioritaria para posgrado.
        equipamientos: Relacion uno a muchos con AulaEquipamiento.
        asignaciones: Relacion uno a muchos con Asignacion.
        aula_adyacente: Relacion con el aula adyacente.
    """
    __tablename__ = "aula"

    id_aula = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(100), nullable=False)
    id_locacion = db.Column(db.Integer, db.ForeignKey("locacion.id_locacion"), nullable=False)
    capacidad = db.Column(db.Integer, nullable=False)
    abrible = db.Column(db.Boolean, default=False)
    id_aula_adyacente = db.Column(db.Integer, db.ForeignKey("aula.id_aula"), nullable=True)
    esPosgrado = db.Column(db.Boolean, default=False)

    equipamientos = db.relationship("AulaEquipamiento", backref="aula", cascade="all, delete-orphan")
    asignaciones = db.relationship("Asignacion", backref="aula", cascade="all, delete-orphan")
    aula_adyacente = db.relationship("Aula", remote_side=[id_aula], foreign_keys=[id_aula_adyacente])

    def to_dict(self):
        """Convierte el aula a un diccionario serializable.
        
        Returns:
            dict: Diccionario con los datos del aula incluyendo locacion y equipamientos.
        """
        return {
            "id_aula": self.id_aula,
            "nombre": self.nombre,
            "id_locacion": self.id_locacion,
            "locacion_nombre": self.locacion.nombre if self.locacion else None,
            "capacidad": self.capacidad,
            "abrible": self.abrible,
            "id_aula_adyacente": self.id_aula_adyacente,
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
        virtualizada: Indica si la clase fue virtualizada.
        fecha_virtualizacion: Fecha en que se virtualizo la clase.
        requerimiento_equipamiento: Texto con requerimientos especiales.
        idCarrera: Foreign key a la carrera (nuevo campo v2.0).
        idMateria: Foreign key a la materia (nuevo campo v2.0).
        idPeriodo: Foreign key al periodo academico (nuevo campo v2.0).
        tipoComision: Tipo de comision (Teorico, Practico, T-P) (nuevo campo v2.0).
        comisionNumero: Numero de comision (nuevo campo v2.0).
        linkVirtual: URL de Zoom/Meet para clases virtuales (nuevo campo v2.0).
        cupo: Cupo maximo de la comision (nuevo campo v2.0).
        auxiliar: Nombre del auxiliar docente (nuevo campo v2.0).
        promociona: Indica si la materia promociona (nuevo campo v2.0).
        observaciones: Observaciones adicionales (nuevo campo v2.0).
    """
    __tablename__ = "asignacion"

    id_asignacion = db.Column(db.Integer, primary_key=True, autoincrement=True)
    id_aula = db.Column(db.Integer, db.ForeignKey("aula.id_aula"), nullable=True)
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
    requerimiento_equipamiento = db.Column(db.Text, nullable=True)
    idCarrera = db.Column(db.Integer, db.ForeignKey("carrera.idCarrera"), nullable=True)
    idMateria = db.Column(db.Integer, db.ForeignKey("materia.idMateria"), nullable=True)
    idPeriodo = db.Column(db.Integer, db.ForeignKey("periodo.idPeriodo"), nullable=True)
    tipoComision = db.Column(db.String(50), nullable=True)
    comisionNumero = db.Column(db.Integer, nullable=True)
    linkVirtual = db.Column(db.String(300), nullable=True)
    cupo = db.Column(db.Integer, nullable=True)
    auxiliar = db.Column(db.String(150), nullable=True)
    promociona = db.Column(db.String(50), nullable=True)
    observaciones = db.Column(db.Text, nullable=True)

    equipamientos_requeridos = db.relationship(
        "AsignacionEquipamientoRequerido",
        backref="asignacion",
        cascade="all, delete-orphan"
    )

    def to_dict(self):
        """Convierte la asignacion a un diccionario serializable.
        
        Returns:
            dict: Diccionario con todos los datos de la asignacion incluyendo
                nombres de aula, locacion y dia de la semana.
        """
        dias = {1: "Lunes", 2: "Martes", 3: "Miércoles",
                4: "Jueves", 5: "Viernes", 6: "Sábado", 7: "Domingo"}
        return {
            "id_asignacion": self.id_asignacion,
            "id_aula": self.id_aula,
            "aula_nombre": self.aula.nombre if self.aula else None,
            "locacion_nombre": self.aula.locacion.nombre if self.aula and self.aula.locacion else None,
            "tipo_uso": self.tipo_uso,
            "materia_codigo": self.materia_codigo,
            "evento_codigo": self.evento_codigo,
            "docente_responsable": self.docente_responsable,
            "dia_semana": self.dia_semana,
            "dia_nombre": dias.get(self.dia_semana, "?"),
            "hora_inicio": self.hora_inicio,
            "hora_fin": self.hora_fin,
            "fecha_inicio": self.fecha_inicio.isoformat() if self.fecha_inicio else None,
            "fecha_fin": self.fecha_fin.isoformat() if self.fecha_fin else None,
            "cantidad_asistentes": self.cantidad_asistentes,
            "prioridad_secretaria": self.prioridad_secretaria,
            "virtualizada": self.virtualizada,
            "fecha_virtualizacion": self.fecha_virtualizacion.isoformat() if self.fecha_virtualizacion else None,
            "requerimiento_equipamiento": self.requerimiento_equipamiento,
            "idCarrera": self.idCarrera,
            "idMateria": self.idMateria,
            "idPeriodo": self.idPeriodo,
            "tipoComision": self.tipoComision,
            "comisionNumero": self.comisionNumero,
            "linkVirtual": self.linkVirtual,
            "cupo": self.cupo,
            "auxiliar": self.auxiliar,
            "promociona": self.promociona,
            "observaciones": self.observaciones,
        }


class AsignacionEquipamientoRequerido(db.Model):
    """Modelo que representa el equipamiento requerido por una asignacion.
    
    Attributes:
        id_asignacion: Foreign key a la asignacion.
        id_equipamiento: Foreign key al equipamiento.
        cantidad_requerida: Cantidad requerida de ese equipamiento.
    """
    __tablename__ = "asignacion_equipamiento_requerido"

    id_asignacion = db.Column(db.Integer, db.ForeignKey("asignacion.id_asignacion"), primary_key=True)
    id_equipamiento = db.Column(db.Integer, db.ForeignKey("equipamiento.id_equipamiento"), primary_key=True)
    cantidad_requerida = db.Column(db.Integer, nullable=False, default=1)

    equipamiento = db.relationship("Equipamiento")

    def to_dict(self):
        """Convierte la relacion asignacion-equipamiento a un diccionario serializable.
        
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

    materias = db.relationship("Materia", backref="carrera", cascade="all, delete-orphan")

    def to_dict(self):
        """Convierte la carrera a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos de la carrera.
        """
        return {
            "idCarrera": self.idCarrera,
            "nombre": self.nombre,
            "codigo": self.codigo,
        }

    def __repr__(self):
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
        anioPlan: Ano del plan de estudios al que pertenece (1, 2, 3, etc).
        color: Color hexadecimal para visualizacion en calendario (ej: #1976d2).
    """
    __tablename__ = "materia"

    idMateria = db.Column(db.Integer, primary_key=True, autoincrement=True)
    codigoSiu = db.Column(db.String(50), nullable=True)
    nombre = db.Column(db.String(200), nullable=False)
    idCarrera = db.Column(db.Integer, db.ForeignKey("carrera.idCarrera"), nullable=False)
    regimen = db.Column(db.String(20), default="cuatrimestral")
    esVirtual = db.Column(db.Boolean, default=False)
    anioPlan = db.Column(db.Integer, nullable=True)
    color = db.Column(db.String(20), nullable=True)

    def to_dict(self):
        """Convierte la materia a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos de la materia incluyendo nombre de carrera.
        """
        return {
            "idMateria": self.idMateria,
            "codigoSiu": self.codigoSiu,
            "nombre": self.nombre,
            "idCarrera": self.idCarrera,
            "carreraNombre": self.carrera.nombre if self.carrera else None,
            "regimen": self.regimen,
            "esVirtual": self.esVirtual,
            "anioPlan": self.anioPlan,
            "color": self.color,
        }

    def __repr__(self):
        return f"<Materia {self.codigoSiu} - {self.nombre}>"


class Periodo(db.Model):
    """Modelo que representa un periodo academico (cuatrimestre o ano).

    Attributes:
        idPeriodo: Identificador unico del periodo.
        nombre: Nombre descriptivo del periodo (unico), ej: "2do cuatrimestre 2025".
        anio: Ano del periodo.
        cuatrimestre: Numero de cuatrimestre (1 o 2).
    """
    __tablename__ = "periodo"

    idPeriodo = db.Column(db.Integer, primary_key=True, autoincrement=True)
    nombre = db.Column(db.String(100), nullable=False, unique=True)
    anio = db.Column(db.Integer, nullable=False)
    cuatrimestre = db.Column(db.Integer, nullable=False)

    def to_dict(self):
        """Convierte el periodo a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos del periodo.
        """
        return {
            "idPeriodo": self.idPeriodo,
            "nombre": self.nombre,
            "anio": self.anio,
            "cuatrimestre": self.cuatrimestre,
        }

    def __repr__(self):
        return f"<Periodo {self.nombre}>"


class AulaEstado(db.Model):
    """Modelo que representa el estado de un aula en un periodo especifico.

    Attributes:
        idEstado: Identificador unico del estado.
        idAula: Foreign key al aula.
        idPeriodo: Foreign key al periodo.
        estado: Estado del aula (ocupada, disponible, no_asignada).
    """
    __tablename__ = "aula_estado"

    idEstado = db.Column(db.Integer, primary_key=True, autoincrement=True)
    idAula = db.Column(db.Integer, db.ForeignKey("aula.id_aula"), nullable=False)
    idPeriodo = db.Column(db.Integer, db.ForeignKey("periodo.idPeriodo"), nullable=False)
    estado = db.Column(db.String(20), default="no_asignada")

    __table_args__ = (db.UniqueConstraint('idAula', 'idPeriodo', name='unique_aula_periodo'),)

    aula = db.relationship("Aula")
    periodo = db.relationship("Periodo")

    def to_dict(self):
        """Convierte el estado a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos del estado incluyendo nombres de aula y periodo.
        """
        return {
            "idEstado": self.idEstado,
            "idAula": self.idAula,
            "aulaNombre": self.aula.nombre if self.aula else None,
            "idPeriodo": self.idPeriodo,
            "periodoNombre": self.periodo.nombre if self.periodo else None,
            "estado": self.estado,
        }

    def __repr__(self):
        return f"<AulaEstado {self.idAula} - {self.estado}>"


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
    idPeriodo = db.Column(db.Integer, db.ForeignKey("periodo.idPeriodo"), nullable=False)
    idLocacion = db.Column(db.Integer, db.ForeignKey("locacion.id_locacion"), nullable=False)
    nombreHoja = db.Column(db.String(100), nullable=False)
    fechaGeneracion = db.Column(db.DateTime, default=datetime.now)
    rutaArchivo = db.Column(db.String(300), nullable=False)

    periodo = db.relationship("Periodo")
    locacion = db.relationship("Locacion")

    def to_dict(self):
        """Convierte el reporte a un diccionario serializable.

        Returns:
            dict: Diccionario con los datos del reporte incluyendo nombres de periodo y locacion.
        """
        return {
            "idReporte": self.idReporte,
            "idPeriodo": self.idPeriodo,
            "periodoNombre": self.periodo.nombre if self.periodo else None,
            "idLocacion": self.idLocacion,
            "locacionNombre": self.locacion.nombre if self.locacion else None,
            "nombreHoja": self.nombreHoja,
            "fechaGeneracion": self.fechaGeneracion.isoformat() if self.fechaGeneracion else None,
            "rutaArchivo": self.rutaArchivo,
        }

    def __repr__(self):
        return f"<Reporte {self.nombreHoja}>"
