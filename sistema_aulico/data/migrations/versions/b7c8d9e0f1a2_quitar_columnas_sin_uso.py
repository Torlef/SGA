"""quitar columnas sin uso de asignacion

Revision ID: b7c8d9e0f1a2
Revises: 952f730c4328
Create Date: 2026-12-08 22:10:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "b7c8d9e0f1a2"
down_revision = "952f730c4328"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Aplica los cambios de esquema de esta revision."""
    with op.batch_alter_table("asignacion", schema=None) as batch_op:
        batch_op.drop_column("requerimiento_equipamiento")
        batch_op.drop_column("comisionNumero")
        batch_op.drop_column("observaciones")


def downgrade() -> None:
    """Revierte los cambios de esquema de esta revision."""
    with op.batch_alter_table("asignacion", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("requerimiento_equipamiento", sa.Text(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("comisionNumero", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("observaciones", sa.Text(), nullable=True)
        )
