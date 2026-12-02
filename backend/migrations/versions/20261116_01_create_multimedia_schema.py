"""Create multimedia schema

Revision ID: 20261116_01
Revises:
Create Date: 2026-11-16 12:30:00
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "20261116_01"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "frames",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "processing_status",
            sa.String(length=20),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("image_width", sa.Integer(), nullable=True),
        sa.Column("image_height", sa.Integer(), nullable=True),
        sa.Column("file_size", sa.BigInteger(), nullable=True),
        sa.Column("checksum", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "checksum IS NULL OR char_length(checksum) = 64",
            name="ck_frames_checksum_length",
        ),
        sa.CheckConstraint(
            "file_size IS NULL OR file_size >= 0",
            name="ck_frames_file_size",
        ),
        sa.CheckConstraint(
            "image_height IS NULL OR image_height > 0",
            name="ck_frames_image_height",
        ),
        sa.CheckConstraint(
            "image_width IS NULL OR image_width > 0",
            name="ck_frames_image_width",
        ),
        sa.CheckConstraint(
            "processing_status IN ('pending', 'ready', 'missing')",
            name="ck_frames_processing_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("filename"),
    )
    op.create_index("ix_frames_captured_at", "frames", ["captured_at"])
    op.create_index("ix_frames_checksum", "frames", ["checksum"])
    op.create_index(
        "ix_frames_processing_status", "frames", ["processing_status"]
    )
    op.create_table(
        "object_detections",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("frame_id", sa.BigInteger(), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("bbox_x_min", sa.Float(), nullable=True),
        sa.Column("bbox_y_min", sa.Float(), nullable=True),
        sa.Column("bbox_x_max", sa.Float(), nullable=True),
        sa.Column("bbox_y_max", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_object_confidence_range",
        ),
        sa.CheckConstraint(
            "char_length(label) > 0", name="ck_object_label_not_empty"
        ),
        sa.ForeignKeyConstraint(
            ["frame_id"], ["frames.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_object_detections_frame_id", "object_detections", ["frame_id"]
    )
    op.create_index(
        "ix_object_detections_label", "object_detections", ["label"]
    )
    op.create_table(
        "ocr_results",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("frame_id", sa.BigInteger(), nullable=False),
        sa.Column("recognized_text", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_ocr_confidence_range",
        ),
        sa.CheckConstraint(
            "char_length(recognized_text) > 0", name="ck_ocr_text_not_empty"
        ),
        sa.ForeignKeyConstraint(
            ["frame_id"], ["frames.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ocr_results_frame_id", "ocr_results", ["frame_id"])


def downgrade() -> None:
    op.drop_index("ix_ocr_results_frame_id", table_name="ocr_results")
    op.drop_table("ocr_results")
    op.drop_index("ix_object_detections_label", table_name="object_detections")
    op.drop_index(
        "ix_object_detections_frame_id", table_name="object_detections"
    )
    op.drop_table("object_detections")
    op.drop_index("ix_frames_processing_status", table_name="frames")
    op.drop_index("ix_frames_checksum", table_name="frames")
    op.drop_index("ix_frames_captured_at", table_name="frames")
    op.drop_table("frames")
