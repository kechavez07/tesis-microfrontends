"""jti_supresion: tokens de supresión ya usados (diagrama 6, ADR-0019).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-21
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "jti_supresion",
        sa.Column("jti", sa.Uuid, primary_key=True),
        sa.Column("expira_en", sa.DateTime(timezone=True), nullable=False),
    )
