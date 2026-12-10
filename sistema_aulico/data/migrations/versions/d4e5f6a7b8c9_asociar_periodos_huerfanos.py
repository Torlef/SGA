"""asocia asignaciones existentes a un periodo.

Revision ID: d4e5f6a7b8c9
Revises: c3f9a1b2d4e6
Create Date: 2026-12-09
"""

from alembic import op

revision = "d4e5f6a7b8c9"
down_revision = "c3f9a1b2d4e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Crea los periodos faltantes y asocia las asignaciones huerfanas."""
    op.execute("""
        INSERT INTO periodo (nombre, anio, cuatrimestre)
        SELECT DISTINCT
            (CASE
                WHEN CAST(strftime('%m', fecha_inicio) AS INTEGER) <= 6
                THEN '1°' ELSE '2°'
            END) || ' cuatrimestre ' || strftime('%Y', fecha_inicio),
            CAST(strftime('%Y', fecha_inicio) AS INTEGER),
            CASE
                WHEN CAST(strftime('%m', fecha_inicio) AS INTEGER) <= 6
                THEN 1 ELSE 2
            END
        FROM asignacion
        WHERE idPeriodo IS NULL AND fecha_inicio IS NOT NULL
          AND NOT EXISTS (
              SELECT 1 FROM periodo
              WHERE periodo.anio = CAST(
                        strftime('%Y', asignacion.fecha_inicio) AS INTEGER
                    )
                AND periodo.cuatrimestre = CASE
                        WHEN CAST(
                            strftime('%m', asignacion.fecha_inicio) AS INTEGER
                        ) <= 6 THEN 1 ELSE 2
                    END
          )
        """)
    op.execute("""
        UPDATE asignacion
        SET idPeriodo = (
            SELECT idPeriodo FROM periodo
            WHERE periodo.anio = CAST(
                      strftime('%Y', asignacion.fecha_inicio) AS INTEGER
                  )
              AND periodo.cuatrimestre = CASE
                      WHEN CAST(
                          strftime('%m', asignacion.fecha_inicio) AS INTEGER
                      ) <= 6 THEN 1 ELSE 2
                  END
            LIMIT 1
        )
        WHERE idPeriodo IS NULL AND fecha_inicio IS NOT NULL
        """)


def downgrade() -> None:
    """No revierte la asociacion de periodos historicos."""
