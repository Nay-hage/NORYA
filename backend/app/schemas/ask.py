from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.core.config import VISION_MAX_IMAGES, VISION_MAX_QUESTION_LENGTH


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=VISION_MAX_QUESTION_LENGTH)
    language: Literal["en", "fr", "ar"]

    @field_validator("question")
    @classmethod
    def validate_question_text(cls, value):
        if not value.strip():
            raise ValueError("Question cannot be blank")

        return value


class EvidenceResponse(BaseModel):
    frame_id: int
    timestamp: str
    similarity: float = Field(ge=-1.0, le=1.0)


class AskResponse(BaseModel):
    answer: str
    language: Literal["en", "fr", "ar"]
    evidence: list[EvidenceResponse] = Field(max_length=VISION_MAX_IMAGES)
    uncertain: bool
