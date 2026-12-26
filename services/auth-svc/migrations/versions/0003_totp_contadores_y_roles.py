"""Contadores de TOTP, roles y asignaciones. Solo expansión (R13, ADR-0010)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

ROLES = ("ESTUDIANTE", "DOCENTE", "ADMIN", "BIBLIOTECARIO")


def _counter(name: str) -> sa.Column:
    return sa.Column(name, sa.Integer, nullable=False, server_default=sa.text("0"))


def upgrade() -> None:
    # Columnas con valor por defecto: la versión anterior de la app no las conoce y sigue
    # insertando filas sin ellas.
    op.add_column("sesion", _counter("fallos_totp"))
    op.add_column("estado_bloqueo", _counter("fallos_totp"))
    op.create_table(
        "rol",
        sa.Column("id", sa.SmallInteger, primary_key=True, autoincrement=False),
        sa.Column(
            "codigo", postgresql.ENUM(*ROLES, name="rol_codigo"), nullable=False, unique=True
        ),
        sa.Column("descripcion", sa.Text),
    )
    op.create_table(
        "usuario_rol",
        sa.Column("usuario_id", sa.Uuid, sa.ForeignKey("usuario.id"), primary_key=True),
        sa.Column("rol_id", sa.SmallInteger, sa.ForeignKey("rol.id"), primary_key=True),
        sa.Column("asignado_por", sa.Uuid),
        sa.Column(
            "asignado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    code_type = postgresql.ENUM(*ROLES, name="rol_codigo", create_type=False)
    rol = sa.table("rol", sa.column("id", sa.SmallInteger), sa.column("codigo", code_type))
    op.bulk_insert(rol, [{"id": number, "codigo": code} for number, code in enumerate(ROLES, 1)])
