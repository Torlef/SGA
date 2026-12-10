"""frecuencia de clases y fechas de periodo.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op

revision = "e5f6a7b8c9d0"
down_revision = "d4e5f6a7b8c9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Agrega la frecuencia semanal y las fechas reales del periodo."""
    op.add_column(
        "asignacion",
        sa.Column(
            "frecuencia_semanas",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    op.add_column(
        "periodo",
        sa.Column("fecha_inicio", sa.Date(), nullable=True),
    )
    op.add_column(
        "periodo",
        sa.Column("fecha_fin", sa.Date(), nullable=True),
    )
    op.execute("""
        UPDATE periodo
        SET fecha_inicio = date(
                anio || '-' ||
                (CASE WHEN cuatrimestre = 1 THEN '01' ELSE '07' END) ||
                '-01'
            ),
            fecha_fin = date(
                anio || '-' ||
                (CASE WHEN cuatrimestre = 1 THEN '06' ELSE '12' END) ||
                (CASE WHEN cuatrimestre = 1 THEN '-30' ELSE '-31' END)
            )
        WHERE fecha_inicio IS NULL OR fecha_fin IS NULL
        """)


def downgrade() -> None:
    """Quita la frecuencia y las fechas del periodo."""
    with op.batch_alter_table("periodo") as batch_op:
        batch_op.drop_column("fecha_fin")
        batch_op.drop_column("fecha_inicio")
    with op.batch_alter_table("asignacion") as batch_op:
        batch_op.drop_column("frecuencia_semanas")
