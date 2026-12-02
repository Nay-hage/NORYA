"""Add face blurring privacy preference

Revision ID: 20261128_05
Revises: 20261125_04
Create Date: 2026-11-28 12:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261128_05"
down_revision: Union[str, Sequence[str], None] = "20261125_04"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "privacy_settings",
        sa.Column(
            "face_blurring_enabled",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("privacy_settings", "face_blurring_enabled")
