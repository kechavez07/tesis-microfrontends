"""reto_liveness: retos de un solo uso (diagrama 6 y contrato auth-bio).

Revision ID: 0001
Revises:
Create Date: 2026-12-13
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "reto_liveness",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column("usuario_ref", sa.Uuid, nullable=False),
        sa.Column("sesion_ref", sa.Uuid, nullable=False),
        sa.Column("proposito", sa.String(16), nullable=False),
        sa.Column("nonce_hash", sa.CHAR(64), nullable=False, unique=True),
        sa.Column("gesto", sa.String(64), nullable=False),
        sa.Column("emitido_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumido_en", sa.DateTime(timezone=True)),
        sa.Column("resultado", sa.String(32)),
        sa.CheckConstraint(
            "proposito IN ('LOGIN', 'ENROLAMIENTO')", name="ck_reto_liveness_proposito"
        ),
    )
