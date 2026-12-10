"""Excepciones de ocurrencias de asignaciones recurrentes.

Revision ID: a1b2c3d4e5f6
Revises: f6a7b8c9d0e1
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op

revision = "a1b2c3d4e5f6"
down_revision = "f6a7b8c9d0e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea la tabla de excepciones de asignaciones."""
    op.create_table(
        "excepcion_asignacion",
        sa.Column(
            "id_excepcion",
            sa.Integer(),
            primary_key=True,
            autoincrement=True,
        ),
        sa.Column("id_asignacion", sa.Integer(), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column(
            "tipo",
            sa.String(length=20),
            nullable=False,
            server_default="reubicada",
        ),
        sa.Column("id_aula", sa.Integer(), nullable=True),
        sa.Column("hora_inicio", sa.String(length=5), nullable=True),
        sa.Column("hora_fin", sa.String(length=5), nullable=True),
        sa.Column("motivo", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["id_asignacion"], ["asignacion.id_asignacion"]
        ),
        sa.ForeignKeyConstraint(["id_aula"], ["aula.id_aula"]),
        sa.UniqueConstraint(
            "id_asignacion",
            "fecha",
            name="unique_excepcion_asignacion_fecha",
        ),
    )


def downgrade() -> None:
    """Elimina la tabla de excepciones de asignaciones."""
    op.drop_table("excepcion_asignacion")
