"""quitar usuarios y auditoria por usuario

Revision ID: f7b8c9d0e1f2
Revises: c4d5e6f7a8b9
Create Date: 2026-12-10 16:00:00.000000
"""

import sqlalchemy as sa
from alembic import op

revision = "f7b8c9d0e1f2"
down_revision = "c4d5e6f7a8b9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Aplica los cambios de esquema de esta revision."""
    with op.batch_alter_table("auditoria_backup") as batch_op:
        batch_op.drop_column("id_usuario")
        batch_op.drop_column("usuario_nombre")
    op.drop_table("usuario")


def downgrade() -> None:
    """Revierte los cambios de esquema de esta revision."""
    op.create_table(
        "usuario",
        sa.Column(
            "id_usuario", sa.Integer(), autoincrement=True, nullable=False
        ),
        sa.Column("nombre", sa.String(length=150), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("rol", sa.String(length=20), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=True),
        sa.Column("fecha_creacion", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id_usuario"),
        sa.UniqueConstraint("nombre"),
    )
    with op.batch_alter_table("auditoria_backup") as batch_op:
        batch_op.add_column(
            sa.Column(
                "usuario_nombre",
                sa.String(length=150),
                nullable=False,
                server_default="sistema",
            )
        )
        batch_op.add_column(
            sa.Column("id_usuario", sa.Integer(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_auditoria_backup_usuario",
            "usuario",
            ["id_usuario"],
            ["id_usuario"],
        )
