"""agregar color propio a las asignaciones

Revision ID: a8b9c0d1e2f3
Revises: f7b8c9d0e1f2
Create Date: 2026-12-11 10:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "a8b9c0d1e2f3"
down_revision = "f7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Aplica los cambios de esquema de esta revision."""
    with op.batch_alter_table("asignacion") as batch_op:
        batch_op.add_column(sa.Column("color", sa.String(length=20)))


def downgrade() -> None:
    """Revierte los cambios de esquema de esta revision."""
    with op.batch_alter_table("asignacion") as batch_op:
        batch_op.drop_column("color")
