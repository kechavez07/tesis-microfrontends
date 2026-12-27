"""Bloqueo de la cuenta por contraseña y tabla `factor_totp`. Solo expansión (R13, ADR-0010)."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TIMESTAMP = sa.DateTime(timezone=True)


def upgrade() -> None:
    # Columna nullable: la versión anterior de la app no la conoce y sigue funcionando.
    op.add_column("estado_bloqueo", sa.Column("cuenta_bloqueada_hasta", TIMESTAMP))
    op.create_table(
        "factor_totp",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("usuario_id", sa.Uuid, sa.ForeignKey("usuario.id"), nullable=False, unique=True),
        sa.Column("secreto_cifrado", sa.LargeBinary, nullable=False),
        sa.Column("key_id", sa.String, nullable=False),
        sa.Column("activado_en", TIMESTAMP),
        sa.Column("ultimo_paso_usado", sa.BigInteger),
    )
