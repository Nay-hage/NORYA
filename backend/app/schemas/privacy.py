from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PrivacyPreferencesResponse(BaseModel):
    visual_memory_consent: bool
    face_blurring_enabled: bool
    retention_days: Literal[7, 30, 90] | None
    consented_at: datetime | None
    qa_history_consent: bool
    qa_history_retention_days: Literal[7, 30, 90] | None
    qa_history_consented_at: datetime | None
    updated_at: datetime | None
    administration_enabled: bool


class PrivacyPreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visual_memory_consent: bool
    face_blurring_enabled: bool = True
    retention_days: Literal[7, 30, 90] | None = None
    qa_history_consent: bool | None = None
    qa_history_retention_days: Literal[7, 30, 90] | None = None


class RetentionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retention_days: Literal[7, 30, 90]
    confirm: bool = False
    expected_count: int | None = Field(default=None, ge=0)


class DeleteHistoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: bool = False
    expected_count: int | None = Field(default=None, ge=0)


class DeleteObservationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: bool = False


class QuestionAnswerRetentionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retention_days: Literal[7, 30, 90]
    confirm: bool = False
    expected_count: int | None = Field(default=None, ge=0)


class DeleteQuestionAnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm: bool = False


class RestoreRequestReport(BaseModel):
    valid: bool
    restorable: bool
    format_version: int | None = None
    schema_revision: str | None = None
    frames: int = 0
    images: int = 0
    question_answers: int = 0
    missing_images: list[str] = Field(default_factory=list)
    privacy_snapshot_included: bool = False
    errors: list[str] = Field(default_factory=list)


class RestoreResult(BaseModel):
    restored_frames: int
    restored_images: int
    restored_question_answers: int = 0
    warnings: list[str] = Field(default_factory=list)
