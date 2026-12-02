"""Add revocable ordinary-device credentials

Revision ID: 20261128_06
Revises: 20261128_05
Create Date: 2026-11-28 23:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261128_06"
down_revision: Union[str, Sequence[str], None] = "20261128_05"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "device_credentials",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("device_name", sa.String(length=80), nullable=False),
        sa.Column("token_digest", sa.String(length=64), nullable=False),
        sa.Column(
            "permission",
            sa.String(length=20),
            server_default=sa.text("'application'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "char_length(device_name) > 0",
            name="ck_device_credentials_name_not_empty",
        ),
        sa.CheckConstraint(
            "char_length(token_digest) = 64",
            name="ck_device_credentials_token_digest_length",
        ),
        sa.CheckConstraint(
            "permission = 'application'",
            name="ck_device_credentials_permission",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_digest"),
    )
    op.create_index(
        "ix_device_credentials_expires_at",
        "device_credentials",
        ["expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_device_credentials_revoked_at",
        "device_credentials",
        ["revoked_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_device_credentials_revoked_at",
        table_name="device_credentials",
    )
    op.drop_index(
        "ix_device_credentials_expires_at",
        table_name="device_credentials",
    )
    op.drop_table("device_credentials")
