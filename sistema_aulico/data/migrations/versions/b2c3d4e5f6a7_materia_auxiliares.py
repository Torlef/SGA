"""Auxiliares por materia.

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-12-10
"""

import sqlalchemy as sa
from alembic import op

revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea la tabla de docentes auxiliares por materia."""
    op.create_table(
        "materia_auxiliar",
        sa.Column("id_docente", sa.Integer(), nullable=False),
        sa.Column("idMateria", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["id_docente"], ["docente.id_docente"]),
        sa.ForeignKeyConstraint(["idMateria"], ["materia.idMateria"]),
        sa.PrimaryKeyConstraint("id_docente", "idMateria"),
    )


def downgrade() -> None:
    """Elimina la tabla de docentes auxiliares por materia."""
    op.drop_table("materia_auxiliar")
