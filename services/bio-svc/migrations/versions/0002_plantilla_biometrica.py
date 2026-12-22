"""plantilla_biometrica: solo embeddings cifrados (diagrama 6, R8).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "plantilla_biometrica",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("usuario_ref", sa.Uuid, nullable=False),
        sa.Column("embedding_cifrado", sa.LargeBinary, nullable=False),
        sa.Column("iv", sa.LargeBinary, nullable=False),
        sa.Column("key_id", sa.String(32), nullable=False),
        sa.Column("modelo", sa.String(32), nullable=False),
        sa.Column("version_modelo", sa.String(64), nullable=False),
        sa.Column("dimension", sa.SmallInteger, nullable=False),
        sa.Column("calidad", sa.Numeric),
        sa.Column("estado", sa.String(16), nullable=False),
        sa.Column("creada_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revocada_en", sa.DateTime(timezone=True)),
        sa.CheckConstraint("estado IN ('ACTIVA', 'REVOCADA')", name="ck_plantilla_estado"),
        sa.CheckConstraint("octet_length(iv) = 12", name="ck_plantilla_iv"),
    )
    op.create_index(
        "ux_plantilla_activa",
        "plantilla_biometrica",
        ["usuario_ref"],
        unique=True,
        postgresql_where=sa.text("estado = 'ACTIVA'"),
    )
