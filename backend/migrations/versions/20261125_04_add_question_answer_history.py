"""Add persistent question and answer history

Revision ID: 20261125_04
Revises: 20261123_03
Create Date: 2026-11-25 23:30:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261125_04"
down_revision: Union[str, Sequence[str], None] = "20261123_03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "privacy_settings",
        sa.Column(
            "qa_history_consent",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.add_column(
        "privacy_settings",
        sa.Column("qa_history_retention_days", sa.Integer(), nullable=True),
    )
    op.add_column(
        "privacy_settings",
        sa.Column(
            "qa_history_consented_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        "ck_privacy_settings_qa_history_retention_days",
        "privacy_settings",
        "qa_history_retention_days IS NULL OR "
        "qa_history_retention_days IN (7, 30, 90)",
    )

    op.create_table(
        "question_answer_history",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=2), nullable=False),
        sa.Column("question_type", sa.String(length=16), nullable=False),
        sa.Column(
            "uncertain",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "evidence",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "asked_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(answer) > 0",
            name="ck_question_answer_history_answer_not_empty",
        ),
        sa.CheckConstraint(
            "language IN ('en', 'fr', 'ar')",
            name="ck_question_answer_history_language",
        ),
        sa.CheckConstraint(
            "char_length(question) > 0",
            name="ck_question_answer_history_question_not_empty",
        ),
        sa.CheckConstraint(
            "question_type IN ('historical', 'live')",
            name="ck_question_answer_history_type",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_question_answer_history_asked_at",
        "question_answer_history",
        ["asked_at"],
    )
    op.create_index(
        "ix_question_answer_history_type",
        "question_answer_history",
        ["question_type"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_question_answer_history_type",
        table_name="question_answer_history",
    )
    op.drop_index(
        "ix_question_answer_history_asked_at",
        table_name="question_answer_history",
    )
    op.drop_table("question_answer_history")
    op.drop_constraint(
        "ck_privacy_settings_qa_history_retention_days",
        "privacy_settings",
        type_="check",
    )
    op.drop_column("privacy_settings", "qa_history_consented_at")
    op.drop_column("privacy_settings", "qa_history_retention_days")
    op.drop_column("privacy_settings", "qa_history_consent")
