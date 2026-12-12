"""agregar cuatrimestre y periodo de dictado a materias

Revision ID: b9c0d1e2f3a4
Revises: a8b9c0d1e2f3
Create Date: 2026-12-12 10:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "b9c0d1e2f3a4"
down_revision = "a8b9c0d1e2f3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Aplica los cambios de esquema y completa relaciones historicas."""
    with op.batch_alter_table("materia") as batch_op:
        batch_op.add_column(
            sa.Column("cuatrimestrePlan", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("idPeriodoDictado", sa.Integer(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_materia_periodo_dictado",
            "periodo",
            ["idPeriodoDictado"],
            ["idPeriodo"],
        )
        batch_op.create_index(
            "ix_materia_periodo_dictado", ["idPeriodoDictado"]
        )
        batch_op.create_index("ix_materia_anio_plan", ["anioPlan"])
        batch_op.create_index("ix_materia_carrera", ["idCarrera"])

    op.execute("""
        UPDATE asignacion
        SET idMateria = (
            SELECT materia.idMateria
            FROM materia
            WHERE UPPER(materia.codigoSiu) = UPPER(asignacion.materia_codigo)
        )
        WHERE idMateria IS NULL
          AND materia_codigo IS NOT NULL
          AND (
            SELECT COUNT(*)
            FROM materia
            WHERE UPPER(materia.codigoSiu) = UPPER(asignacion.materia_codigo)
          ) = 1
        """)
    op.execute("""
        UPDATE asignacion
        SET idCarrera = (
            SELECT materia.idCarrera
            FROM materia
            WHERE materia.idMateria = asignacion.idMateria
        )
        WHERE idMateria IS NOT NULL
          AND idCarrera IS NULL
        """)


def downgrade() -> None:
    """Revierte los cambios de esquema de esta revision."""
    with op.batch_alter_table("materia") as batch_op:
        batch_op.drop_index("ix_materia_carrera")
        batch_op.drop_index("ix_materia_anio_plan")
        batch_op.drop_index("ix_materia_periodo_dictado")
        batch_op.drop_constraint(
            "fk_materia_periodo_dictado", type_="foreignkey"
        )
        batch_op.drop_column("idPeriodoDictado")
        batch_op.drop_column("cuatrimestrePlan")
