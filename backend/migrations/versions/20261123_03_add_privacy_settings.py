"""Add privacy settings

Revision ID: 20261123_03
Revises: 20261116_02
Create Date: 2026-11-23 12:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261123_03"
down_revision: Union[str, Sequence[str], None] = "20261116_02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "privacy_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "visual_memory_consent",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("retention_days", sa.Integer(), nullable=True),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name="ck_privacy_settings_singleton"),
        sa.CheckConstraint(
            "retention_days IS NULL OR retention_days IN (7, 30, 90)",
            name="ck_privacy_settings_retention_days",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(
        "INSERT INTO privacy_settings "
        "(id, visual_memory_consent, retention_days) VALUES (1, false, NULL)"
    )


def downgrade() -> None:
    op.drop_table("privacy_settings")
