from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Boolean,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from pgvector.sqlalchemy import VECTOR

from backend.app.core.config import EMBEDDING_DIMENSIONS


class Base(DeclarativeBase):
    pass


class Frame(Base):
    __tablename__ = "frames"
    __table_args__ = (
        CheckConstraint(
            "processing_status IN ('pending', 'ready', 'missing')",
            name="ck_frames_processing_status",
        ),
        CheckConstraint(
            "image_width IS NULL OR image_width > 0",
            name="ck_frames_image_width",
        ),
        CheckConstraint(
            "image_height IS NULL OR image_height > 0",
            name="ck_frames_image_height",
        ),
        CheckConstraint(
            "file_size IS NULL OR file_size >= 0",
            name="ck_frames_file_size",
        ),
        CheckConstraint(
            "checksum IS NULL OR char_length(checksum) = 64",
            name="ck_frames_checksum_length",
        ),
        Index("ix_frames_captured_at", "captured_at"),
        Index("ix_frames_processing_status", "processing_status"),
        Index("ix_frames_checksum", "checksum"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    processing_status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'pending'")
    )
    image_width: Mapped[int | None] = mapped_column(Integer)
    image_height: Mapped[int | None] = mapped_column(Integer)
    file_size: Mapped[int | None] = mapped_column(BigInteger)
    checksum: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    object_detections: Mapped[list["ObjectDetection"]] = relationship(
        back_populates="frame",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ObjectDetection.id",
    )
    ocr_results: Mapped[list["OCRResult"]] = relationship(
        back_populates="frame",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="OCRResult.id",
    )
    semantic_embedding: Mapped["FrameEmbedding | None"] = relationship(
        back_populates="frame",
        cascade="all, delete-orphan",
        passive_deletes=True,
        uselist=False,
    )


class ObjectDetection(Base):
    __tablename__ = "object_detections"
    __table_args__ = (
        CheckConstraint("char_length(label) > 0", name="ck_object_label_not_empty"),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_object_confidence_range",
        ),
        Index("ix_object_detections_frame_id", "frame_id"),
        Index("ix_object_detections_label", "label"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    frame_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("frames.id", ondelete="CASCADE"),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float)
    bbox_x_min: Mapped[float | None] = mapped_column(Float)
    bbox_y_min: Mapped[float | None] = mapped_column(Float)
    bbox_x_max: Mapped[float | None] = mapped_column(Float)
    bbox_y_max: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    frame: Mapped[Frame] = relationship(back_populates="object_detections")


class OCRResult(Base):
    __tablename__ = "ocr_results"
    __table_args__ = (
        CheckConstraint(
            "char_length(recognized_text) > 0",
            name="ck_ocr_text_not_empty",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_ocr_confidence_range",
        ),
        Index("ix_ocr_results_frame_id", "frame_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    frame_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("frames.id", ondelete="CASCADE"),
        nullable=False,
    )
    recognized_text: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str | None] = mapped_column(String(16))
    confidence: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    frame: Mapped[Frame] = relationship(back_populates="ocr_results")


class FrameEmbedding(Base):
    __tablename__ = "frame_embeddings"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    frame_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("frames.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    embedding: Mapped[list[float]] = mapped_column(
        VECTOR(EMBEDDING_DIMENSIONS), nullable=False
    )
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    frame: Mapped[Frame] = relationship(back_populates="semantic_embedding")


class PrivacySettings(Base):
    __tablename__ = "privacy_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_privacy_settings_singleton"),
        CheckConstraint(
            "retention_days IS NULL OR retention_days IN (7, 30, 90)",
            name="ck_privacy_settings_retention_days",
        ),
        CheckConstraint(
            "qa_history_retention_days IS NULL OR "
            "qa_history_retention_days IN (7, 30, 90)",
            name="ck_privacy_settings_qa_history_retention_days",
        ),
        CheckConstraint(
            "vision_provider IN ('ollama', 'openai')",
            name="ck_privacy_settings_vision_provider",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    visual_memory_consent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    face_blurring_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    retention_days: Mapped[int | None] = mapped_column(Integer)
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qa_history_consent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    qa_history_retention_days: Mapped[int | None] = mapped_column(Integer)
    qa_history_consented_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    vision_provider: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'ollama'")
    )
    cloud_vision_consent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    cloud_vision_consented_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    cloud_vision_consent_version: Mapped[str | None] = mapped_column(
        String(32)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class CloudVisionUsage(Base):
    """Privacy-safe provider spending reservations and completed usage."""

    __tablename__ = "cloud_vision_usage"
    __table_args__ = (
        CheckConstraint(
            "status IN ('reserved', 'success', 'failure')",
            name="ck_cloud_vision_usage_status",
        ),
        CheckConstraint(
            "reserved_microusd >= 0",
            name="ck_cloud_vision_usage_reserved_nonnegative",
        ),
        CheckConstraint(
            "actual_microusd IS NULL OR actual_microusd >= 0",
            name="ck_cloud_vision_usage_actual_nonnegative",
        ),
        Index("ix_cloud_vision_usage_created_at", "created_at"),
        Index("ix_cloud_vision_usage_status", "status"),
    )

    reservation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    model_identifier: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    reserved_microusd: Mapped[int] = mapped_column(BigInteger, nullable=False)
    actual_microusd: Mapped[int | None] = mapped_column(BigInteger)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class QuestionAnswerHistory(Base):
    __tablename__ = "question_answer_history"
    __table_args__ = (
        CheckConstraint(
            "language IN ('en', 'fr', 'ar')",
            name="ck_question_answer_history_language",
        ),
        CheckConstraint(
            "question_type IN ('historical', 'live')",
            name="ck_question_answer_history_type",
        ),
        CheckConstraint(
            "char_length(question) > 0",
            name="ck_question_answer_history_question_not_empty",
        ),
        CheckConstraint(
            "char_length(answer) > 0",
            name="ck_question_answer_history_answer_not_empty",
        ),
        Index("ix_question_answer_history_asked_at", "asked_at"),
        Index("ix_question_answer_history_type", "question_type"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(2), nullable=False)
    question_type: Mapped[str] = mapped_column(String(16), nullable=False)
    uncertain: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    evidence: Mapped[list[dict]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    asked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DeviceCredential(Base):
    __tablename__ = "device_credentials"
    __table_args__ = (
        CheckConstraint(
            "char_length(device_name) > 0",
            name="ck_device_credentials_name_not_empty",
        ),
        CheckConstraint(
            "char_length(token_digest) = 64",
            name="ck_device_credentials_token_digest_length",
        ),
        CheckConstraint(
            "permission = 'application'",
            name="ck_device_credentials_permission",
        ),
        CheckConstraint(
            "credential_type IN ('device', 'browser')",
            name="ck_device_credentials_type",
        ),
        Index("ix_device_credentials_type", "credential_type"),
        Index("ix_device_credentials_expires_at", "expires_at"),
        Index("ix_device_credentials_revoked_at", "revoked_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    device_name: Mapped[str] = mapped_column(String(80), nullable=False)
    token_digest: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True
    )
    permission: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'application'")
    )
    credential_type: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'device'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
