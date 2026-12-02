from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class VisionProviderSettingsResponse(BaseModel):
    provider: Literal["ollama", "openai"]
    cloud_vision_consent: bool
    cloud_vision_consented_at: datetime | None
    cloud_vision_consent_version: str | None
    cloud_processing_disclosure: str
    openai_configured: bool
    openai_model: str
    cloud_max_images: int
    cloud_daily_request_limit: int
    cloud_monthly_request_limit: int
    cloud_daily_spend_limit_microusd: int
    cloud_monthly_spend_limit_microusd: int


class VisionProviderSettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Literal["ollama", "openai"]
    cloud_vision_consent: bool
