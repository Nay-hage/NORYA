"""Add optional cloud vision preferences and bounded usage accounting

Revision ID: 20261130_08
Revises: 20261129_07
Create Date: 2026-11-30 04:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261130_08"
down_revision: Union[str, Sequence[str], None] = "20261129_07"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "privacy_settings",
        sa.Column(
            "vision_provider",
            sa.String(length=16),
            server_default=sa.text("'ollama'"),
            nullable=False,
        ),
    )
    op.add_column(
        "privacy_settings",
        sa.Column(
            "cloud_vision_consent",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "privacy_settings",
        sa.Column(
            "cloud_vision_consented_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "privacy_settings",
        sa.Column(
            "cloud_vision_consent_version",
            sa.String(length=32),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        "ck_privacy_settings_vision_provider",
        "privacy_settings",
        "vision_provider IN ('ollama', 'openai')",
    )
    op.create_table(
        "cloud_vision_usage",
        sa.Column("reservation_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=16), nullable=False),
        sa.Column("model_identifier", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("reserved_microusd", sa.BigInteger(), nullable=False),
        sa.Column("actual_microusd", sa.BigInteger(), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('reserved', 'success', 'failure')",
            name="ck_cloud_vision_usage_status",
        ),
        sa.CheckConstraint(
            "reserved_microusd >= 0",
            name="ck_cloud_vision_usage_reserved_nonnegative",
        ),
        sa.CheckConstraint(
            "actual_microusd IS NULL OR actual_microusd >= 0",
            name="ck_cloud_vision_usage_actual_nonnegative",
        ),
        sa.PrimaryKeyConstraint("reservation_id"),
    )
    op.create_index(
        "ix_cloud_vision_usage_created_at",
        "cloud_vision_usage",
        ["created_at"],
        unique=False,
    )
    op.create_index(
        "ix_cloud_vision_usage_status",
        "cloud_vision_usage",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_cloud_vision_usage_status", table_name="cloud_vision_usage"
    )
    op.drop_index(
        "ix_cloud_vision_usage_created_at", table_name="cloud_vision_usage"
    )
    op.drop_table("cloud_vision_usage")
    op.drop_constraint(
        "ck_privacy_settings_vision_provider",
        "privacy_settings",
        type_="check",
    )
    op.drop_column("privacy_settings", "cloud_vision_consented_at")
    op.drop_column("privacy_settings", "cloud_vision_consent_version")
    op.drop_column("privacy_settings", "cloud_vision_consent")
    op.drop_column("privacy_settings", "vision_provider")
