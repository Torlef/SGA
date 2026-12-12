"""agregar dictados de materia y restricciones academicas

Revision ID: c0d1e2f3a4b5
Revises: b9c0d1e2f3a4
Create Date: 2026-12-12 15:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "c0d1e2f3a4b5"
down_revision = "b9c0d1e2f3a4"
branch_labels = None
depends_on = None


def _crear_tabla_dictados() -> None:
    """Crea la tabla de dictados y su indice unico."""
    op.create_table(
        "dictado_materia",
        sa.Column("idDictado", sa.Integer(), primary_key=True),
        sa.Column(
            "idMateria",
            sa.Integer(),
            sa.ForeignKey("materia.idMateria"),
            nullable=False,
        ),
        sa.Column(
            "idPeriodo",
            sa.Integer(),
            sa.ForeignKey("periodo.idPeriodo"),
            nullable=False,
        ),
        sa.Column(
            "id_docente",
            sa.Integer(),
            sa.ForeignKey("docente.id_docente"),
            nullable=True,
        ),
        sa.Column(
            "id_auxiliar",
            sa.Integer(),
            sa.ForeignKey("docente.id_docente"),
            nullable=True,
        ),
        sa.Column(
            "comision",
            sa.String(length=50),
            nullable=False,
            server_default="Única",
        ),
        sa.Column("cupo", sa.Integer(), nullable=True),
        sa.Column(
            "modalidad",
            sa.String(length=20),
            nullable=False,
            server_default="presencial",
        ),
        sa.Column("activo", sa.Boolean(), nullable=True, server_default="1"),
        sa.Column("observaciones", sa.Text(), nullable=True),
        sa.UniqueConstraint(
            "idMateria",
            "idPeriodo",
            "comision",
            name="ux_dictado_materia_periodo_comision",
        ),
    )
    op.create_index(
        "ix_dictado_materia_periodo", "dictado_materia", ["idPeriodo"]
    )
    op.create_index(
        "ix_dictado_materia_materia", "dictado_materia", ["idMateria"]
    )


def _vincular_dictado_columna() -> None:
    """Agrega la referencia al dictado en las asignaciones."""
    with op.batch_alter_table("asignacion") as batch_op:
        batch_op.add_column(sa.Column("idDictado", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_asignacion_dictado",
            "dictado_materia",
            ["idDictado"],
            ["idDictado"],
        )
        batch_op.create_index("ix_asignacion_dictado", ["idDictado"])


def _backfill_dictados() -> None:
    """Crea dictados para las asignaciones historicas y las vincula."""
    bind = op.get_bind()
    filas = bind.execute(sa.text("""
            SELECT idMateria, idPeriodo,
                   COALESCE(
                       NULLIF(TRIM(tipoComision), ''), 'Única'
                   ) AS comision,
                   id_docente, cupo, modalidad
            FROM asignacion
            WHERE idMateria IS NOT NULL AND idPeriodo IS NOT NULL
            """)).fetchall()
    grupos: dict[tuple[int, int, str], dict[str, object]] = {}
    for fila in filas:
        clave = (fila[0], fila[1], fila[2])
        grupo = grupos.setdefault(
            clave,
            {
                "id_docente": None,
                "cupo": None,
                "modalidad": "presencial",
            },
        )
        if grupo["id_docente"] is None and fila[3]:
            grupo["id_docente"] = fila[3]
        if grupo["cupo"] is None and fila[4]:
            grupo["cupo"] = fila[4]
        if fila[5]:
            grupo["modalidad"] = fila[5]
    for (idMateria, idPeriodo, comision), grupo in grupos.items():
        resultado = bind.execute(
            sa.text("""
                INSERT INTO dictado_materia
                    (idMateria, idPeriodo, id_docente, comision, cupo,
                     modalidad, activo)
                VALUES (:idMateria, :idPeriodo, :id_docente, :comision,
                        :cupo, :modalidad, 1)
                """),
            {
                "idMateria": idMateria,
                "idPeriodo": idPeriodo,
                "id_docente": grupo["id_docente"],
                "comision": comision,
                "cupo": grupo["cupo"],
                "modalidad": grupo["modalidad"],
            },
        )
        bind.execute(
            sa.text("""
                UPDATE asignacion
                SET idDictado = :idDictado
                WHERE idMateria = :idMateria
                  AND idPeriodo = :idPeriodo
                  AND COALESCE(NULLIF(TRIM(tipoComision), ''), 'Única')
                      = :comision
                """),
            {
                "idDictado": resultado.lastrowid,
                "idMateria": idMateria,
                "idPeriodo": idPeriodo,
                "comision": comision,
            },
        )


def _normalizar_indices_unicos() -> None:
    """Normaliza codigos y legajos y crea indices unicos."""
    bind = op.get_bind()
    bind.execute(sa.text("""
            UPDATE materia
            SET codigoSiu = UPPER(TRIM(codigoSiu))
            WHERE codigoSiu IS NOT NULL
            """))
    bind.execute(sa.text("""
            UPDATE docente
            SET legajo = TRIM(legajo)
            WHERE legajo IS NOT NULL
            """))
    bind.execute(sa.text("""
            UPDATE docente
            SET email = LOWER(TRIM(email))
            WHERE email IS NOT NULL
            """))
    duplicadosCodigo = bind.execute(sa.text("""
            SELECT codigoSiu FROM materia
            WHERE codigoSiu IS NOT NULL
            GROUP BY codigoSiu HAVING COUNT(*) > 1
            """)).fetchall()
    duplicadosLegajo = bind.execute(sa.text("""
            SELECT legajo FROM docente
            WHERE legajo IS NOT NULL
            GROUP BY legajo HAVING COUNT(*) > 1
            """)).fetchall()
    if duplicadosCodigo or duplicadosLegajo:
        raise RuntimeError(
            "Hay codigos de materia o legajos duplicados. "
            "Resolvelos antes de aplicar las restricciones unicas."
        )
    op.execute("""
        CREATE UNIQUE INDEX ux_materia_codigo
        ON materia (codigoSiu)
        WHERE codigoSiu IS NOT NULL
        """)
    op.execute("""
        CREATE UNIQUE INDEX ux_docente_legajo
        ON docente (legajo)
        WHERE legajo IS NOT NULL
        """)


def upgrade() -> None:
    """Aplica el esquema, el backfill y las restricciones."""
    _crear_tabla_dictados()
    _vincular_dictado_columna()
    _backfill_dictados()
    _normalizar_indices_unicos()


def downgrade() -> None:
    """Revierte los cambios de esta revision."""
    op.execute("DROP INDEX IF EXISTS ux_docente_legajo")
    op.execute("DROP INDEX IF EXISTS ux_materia_codigo")
    with op.batch_alter_table("asignacion") as batch_op:
        batch_op.drop_index("ix_asignacion_dictado")
        batch_op.drop_constraint("fk_asignacion_dictado", type_="foreignkey")
        batch_op.drop_column("idDictado")
    op.drop_index("ix_dictado_materia_materia", table_name="dictado_materia")
    op.drop_index("ix_dictado_materia_periodo", table_name="dictado_materia")
    op.drop_table("dictado_materia")
