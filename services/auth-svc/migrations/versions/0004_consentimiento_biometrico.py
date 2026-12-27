"""Consentimiento biométrico versionado (diagrama 6). Solo expansión (R13, ADR-0010).

Tabla nueva: la versión anterior de la app no la conoce y no la necesita. `suprimida_en` guarda
la confirmación de `bio-svc` tras revocar (BIO-025..027); un índice único parcial impide dos
consentimientos vigentes a la vez para el mismo usuario.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

TABLE = "consentimiento_biometrico"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("usuario_id", sa.Uuid, sa.ForeignKey("usuario.id"), nullable=False),
        sa.Column("version_texto", sa.String(32), nullable=False),
        sa.Column("finalidad", sa.Text, nullable=False),
        sa.Column(
            "otorgado_en", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("revocado_en", sa.DateTime(timezone=True)),
        sa.Column("suprimida_en", sa.DateTime(timezone=True)),
        sa.Column("ip", postgresql.INET, nullable=False),
        sa.Column("evidencia_hash", sa.CHAR(64), nullable=False),
        sa.CheckConstraint(
            "suprimida_en IS NULL OR revocado_en IS NOT NULL",
            name="ck_consentimiento_supresion_tras_revocacion",
        ),
    )
    op.create_index("ix_consentimiento_usuario_otorgado", TABLE, ["usuario_id", "otorgado_en"])
    op.create_index(
        "ux_consentimiento_vigente",
        TABLE,
        ["usuario_id"],
        unique=True,
        postgresql_where=sa.text("revocado_en IS NULL"),
    )
