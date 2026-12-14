"""agregar anios y regimen a las carreras

Revision ID: d1a2b3c4e5f6
Revises: c0d1e2f3a4b5
Create Date: 2026-12-13 10:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "d1a2b3c4e5f6"
down_revision = "c0d1e2f3a4b5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Agrega las columnas ``anios`` y ``regimen`` a la tabla de carreras."""
    with op.batch_alter_table("carrera") as batch_op:
        batch_op.add_column(
            sa.Column(
                "anios",
                sa.Integer(),
                nullable=False,
                server_default="5",
            )
        )
        batch_op.add_column(
            sa.Column(
                "regimen",
                sa.String(length=20),
                nullable=False,
                server_default="cuatrimestral",
            )
        )


def downgrade() -> None:
    """Quita las columnas agregadas en esta revision."""
    with op.batch_alter_table("carrera") as batch_op:
        batch_op.drop_column("regimen")
        batch_op.drop_column("anios")
