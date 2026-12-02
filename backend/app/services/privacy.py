import logging

from sqlalchemy.exc import ProgrammingError

from backend.app.core.config import (
    PRIVACY_ADMIN_TOKEN,
    PRIVACY_ADMIN_TOKEN_MIN_BYTES,
)
from backend.app.database.privacy_repository import (
    PREFERENCE_UNSET,
    get_privacy_preferences,
    set_privacy_preferences,
)
from backend.app.services.visual_memory_lock import visual_memory_lock

logger = logging.getLogger(__name__)


def privacy_administration_enabled():
    return len(PRIVACY_ADMIN_TOKEN.encode("utf-8")) >= PRIVACY_ADMIN_TOKEN_MIN_BYTES


def visual_memory_persistence_allowed():
    return visual_memory_persistence_options()["persist"]


def visual_memory_persistence_options():
    try:
        preferences = get_privacy_preferences()
        return {
            "persist": preferences["visual_memory_consent"],
            "face_blurring_enabled": preferences[
                "face_blurring_enabled"
            ],
        }
    except ProgrammingError:
        logger.error(
            "Persistent visual memory is disabled because privacy migrations are not applied."
        )
        return {"persist": False, "face_blurring_enabled": True}


def read_privacy_preferences():
    return {
        **get_privacy_preferences(),
        "administration_enabled": privacy_administration_enabled(),
    }


def update_privacy_preferences(
    consent,
    retention_days,
    *,
    qa_history_consent=PREFERENCE_UNSET,
    qa_history_retention_days=PREFERENCE_UNSET,
    face_blurring_enabled=PREFERENCE_UNSET,
):
    with visual_memory_lock:
        return {
            **set_privacy_preferences(
                consent,
                retention_days,
                qa_history_consent=qa_history_consent,
                qa_history_retention_days=qa_history_retention_days,
                face_blurring_enabled=face_blurring_enabled,
            ),
            "administration_enabled": privacy_administration_enabled(),
        }
