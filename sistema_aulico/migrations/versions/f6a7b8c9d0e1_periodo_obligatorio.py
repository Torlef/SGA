"""periodo obligatorio en asignaciones.

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op

revision = "f6a7b8c9d0e1"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None


def _crear_periodos_faltantes() -> None:
    """Crea los periodos que corresponden a las asignaciones huerfanas."""
    op.execute("""
        INSERT INTO periodo (
            nombre, anio, cuatrimestre, fecha_inicio, fecha_fin
        )
        SELECT DISTINCT
            (CASE
                WHEN CAST(strftime('%m', fecha_inicio) AS INTEGER) <= 6
                THEN '1°' ELSE '2°'
            END) || ' cuatrimestre ' || strftime('%Y', fecha_inicio),
            CAST(strftime('%Y', fecha_inicio) AS INTEGER),
            CASE
                WHEN CAST(strftime('%m', fecha_inicio) AS INTEGER) <= 6
                THEN 1 ELSE 2
            END,
            date(
                strftime('%Y', fecha_inicio) || '-' ||
                (CASE
                    WHEN CAST(strftime('%m', fecha_inicio) AS INTEGER) <= 6
                    THEN '01' ELSE '07'
                END) || '-01'
            ),
            date(
                strftime('%Y', fecha_inicio) || '-' ||
                (CASE
                    WHEN CAST(strftime('%m', fecha_inicio) AS INTEGER) <= 6
                    THEN '06' ELSE '12'
                END) || '-' ||
                (CASE
                    WHEN CAST(strftime('%m', fecha_inicio) AS INTEGER) <= 6
                    THEN '30' ELSE '31'
                END)
            )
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


def _asociar_asignaciones() -> None:
    """Asocia las asignaciones huerfanas al periodo que les corresponde."""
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


def _crear_periodo_de_respaldo() -> None:
    """Crea un periodo generico para cualquier fila que siga sin periodo."""
    op.execute("""
        INSERT INTO periodo (
            nombre, anio, cuatrimestre, fecha_inicio, fecha_fin
        )
        SELECT
            'Sin período',
            CAST(strftime('%Y', 'now') AS INTEGER),
            1,
            date('now'),
            date('now')
        WHERE EXISTS (SELECT 1 FROM asignacion WHERE idPeriodo IS NULL)
        """)
    op.execute("""
        UPDATE asignacion
        SET idPeriodo = (
            SELECT idPeriodo FROM periodo WHERE nombre = 'Sin período'
        )
        WHERE idPeriodo IS NULL
        """)


def upgrade() -> None:
    """Completa los periodos faltantes y vuelve obligatoria la columna."""
    _crear_periodos_faltantes()
    _asociar_asignaciones()
    _crear_periodo_de_respaldo()
    with op.batch_alter_table("asignacion") as batch_op:
        batch_op.alter_column(
            "idPeriodo",
            existing_type=sa.Integer(),
            nullable=False,
        )


def downgrade() -> None:
    """Vuelve a permitir asignaciones sin periodo."""
    with op.batch_alter_table("asignacion") as batch_op:
        batch_op.alter_column(
            "idPeriodo",
            existing_type=sa.Integer(),
            nullable=True,
        )
