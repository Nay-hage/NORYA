"""Runtime provider selection and separate cloud-processing consent."""

from sqlalchemy.exc import ProgrammingError

from backend.app.core.config import (
    CLOUD_VISION_CONSENT_VERSION,
    CLOUD_VISION_DISCLOSURE,
    OPENAI_API_KEY,
    OPENAI_VISION_DAILY_REQUEST_LIMIT,
    OPENAI_VISION_DAILY_SPEND_MICROUSD,
    OPENAI_VISION_MAX_IMAGES,
    OPENAI_VISION_MODEL,
    OPENAI_VISION_MONTHLY_REQUEST_LIMIT,
    OPENAI_VISION_MONTHLY_SPEND_MICROUSD,
)
from backend.app.database.privacy_repository import (
    get_privacy_preferences,
    set_vision_provider_preferences,
)


class VisionProviderSelectionError(RuntimeError):
    pass


def openai_is_configured():
    return bool(OPENAI_API_KEY)


def _response(preferences):
    return {
        "provider": preferences["vision_provider"],
        "cloud_vision_consent": preferences["cloud_vision_consent"],
        "cloud_vision_consented_at": preferences[
            "cloud_vision_consented_at"
        ],
        "cloud_vision_consent_version": preferences.get(
            "cloud_vision_consent_version"
        ),
        "cloud_processing_disclosure": CLOUD_VISION_DISCLOSURE,
        "openai_configured": openai_is_configured(),
        "openai_model": OPENAI_VISION_MODEL,
        "cloud_max_images": OPENAI_VISION_MAX_IMAGES,
        "cloud_daily_request_limit": OPENAI_VISION_DAILY_REQUEST_LIMIT,
        "cloud_monthly_request_limit": OPENAI_VISION_MONTHLY_REQUEST_LIMIT,
        "cloud_daily_spend_limit_microusd": (
            OPENAI_VISION_DAILY_SPEND_MICROUSD
        ),
        "cloud_monthly_spend_limit_microusd": (
            OPENAI_VISION_MONTHLY_SPEND_MICROUSD
        ),
    }


def read_vision_provider_settings():
    return _response(get_privacy_preferences())


def read_runtime_vision_configuration():
    """Fail safely to local Qwen before the additive migration is applied."""
    try:
        return get_privacy_preferences()
    except ProgrammingError:
        return {
            "vision_provider": "ollama",
            "cloud_vision_consent": False,
            "cloud_vision_consented_at": None,
            "cloud_vision_consent_version": None,
            "face_blurring_enabled": True,
        }


def update_vision_provider_settings(provider, cloud_consent):
    if provider == "openai" and cloud_consent and not openai_is_configured():
        raise VisionProviderSelectionError(
            "OpenAI is not configured on this backend."
        )
    return _response(
        set_vision_provider_preferences(provider, cloud_consent)
    )
