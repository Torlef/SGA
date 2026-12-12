"""Dias virtuales en asignaciones hibridas.

Revision ID: c4d5e6f7a8b9
Revises: b2c3d4e5f6a7
Create Date: 2026-12-10
"""

import sqlalchemy as sa
from alembic import op

revision = "c4d5e6f7a8b9"
down_revision = "b2c3d4e5f6a7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Agrega la columna de dias virtuales a las asignaciones."""
    with op.batch_alter_table("asignacion") as batch_op:
        batch_op.add_column(
            sa.Column("dias_virtuales", sa.String(length=120), nullable=True)
        )


def downgrade() -> None:
    """Quita la columna de dias virtuales de las asignaciones."""
    with op.batch_alter_table("asignacion") as batch_op:
        batch_op.drop_column("dias_virtuales")
