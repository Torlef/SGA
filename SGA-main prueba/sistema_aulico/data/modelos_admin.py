"""Modelos de administracion: auditoria y reportes."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from data.modelos_base import db


class AuditoriaBackup(db.Model):
    """Registro de creacion y restauracion de respaldos.

    Attributes:
        id_auditoria: Identificador unico del registro.
        accion: crear, automatico o restaurar.
        archivo: Nombre del archivo de respaldo.
        detalle: Descripcion adicional.
        fecha: Fecha y hora de la accion.
    """

    __tablename__ = "auditoria_backup"

    id_auditoria = db.Column(db.Integer, primary_key=True, autoincrement=True)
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
