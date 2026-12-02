"""Distinguish persistent browser and mobile credentials

Revision ID: 20261129_07
Revises: 20261128_06
Create Date: 2026-11-29 02:00:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261129_07"
down_revision: Union[str, Sequence[str], None] = "20261128_06"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "device_credentials",
        sa.Column(
            "credential_type",
            sa.String(length=16),
            server_default=sa.text("'device'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_device_credentials_type",
        "device_credentials",
        "credential_type IN ('device', 'browser')",
    )
    op.create_index(
        "ix_device_credentials_type",
        "device_credentials",
        ["credential_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_device_credentials_type",
        table_name="device_credentials",
    )
    op.drop_constraint(
        "ck_device_credentials_type",
        "device_credentials",
        type_="check",
    )
    op.drop_column("device_credentials", "credential_type")
