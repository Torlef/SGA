"""modalidad declarada de la materia.

Revision ID: c3f9a1b2d4e6
Revises: b7c8d9e0f1a2
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op

revision = "c3f9a1b2d4e6"
down_revision = "b7c8d9e0f1a2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Agrega la modalidad de la materia y migra el booleano historico."""
    op.add_column(
        "materia",
        sa.Column(
            "modalidad",
            sa.String(length=20),
            nullable=False,
            server_default="presencial",
        ),
    )
    op.execute("UPDATE materia SET modalidad = 'virtual' WHERE esVirtual = 1")


def downgrade() -> None:
    """Quita la modalidad declarada de la materia."""
    with op.batch_alter_table("materia") as batch_op:
        batch_op.drop_column("modalidad")
