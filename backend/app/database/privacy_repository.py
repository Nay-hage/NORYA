from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from backend.app.database.models import Frame, PrivacySettings
from backend.app.database.session import session_scope


PREFERENCE_UNSET = object()


def _preferences_response(settings):
    if settings is None:
        return {
            "visual_memory_consent": False,
            "face_blurring_enabled": True,
            "retention_days": None,
            "consented_at": None,
            "qa_history_consent": False,
            "qa_history_retention_days": None,
            "qa_history_consented_at": None,
            "vision_provider": "ollama",
            "cloud_vision_consent": False,
            "cloud_vision_consented_at": None,
            "cloud_vision_consent_version": None,
            "updated_at": None,
        }
    return {
        "visual_memory_consent": settings.visual_memory_consent,
        "face_blurring_enabled": settings.face_blurring_enabled,
        "retention_days": settings.retention_days,
        "consented_at": settings.consented_at,
        "qa_history_consent": settings.qa_history_consent,
        "qa_history_retention_days": settings.qa_history_retention_days,
        "qa_history_consented_at": settings.qa_history_consented_at,
        "vision_provider": settings.vision_provider,
        "cloud_vision_consent": settings.cloud_vision_consent,
        "cloud_vision_consented_at": settings.cloud_vision_consented_at,
        "cloud_vision_consent_version": settings.cloud_vision_consent_version,
        "updated_at": settings.updated_at,
    }


def get_privacy_preferences(*, session: Session | None = None):
    def read(active_session):
        return _preferences_response(active_session.get(PrivacySettings, 1))

    if session is not None:
        return read(session)
    with session_scope() as managed_session:
        return read(managed_session)


def set_privacy_preferences(
    consent,
    retention_days,
    *,
    qa_history_consent=PREFERENCE_UNSET,
    qa_history_retention_days=PREFERENCE_UNSET,
    face_blurring_enabled=PREFERENCE_UNSET,
):
    with session_scope() as session:
        settings = session.get(PrivacySettings, 1, with_for_update=True)
        now = datetime.now(timezone.utc)
        if settings is None:
            settings = PrivacySettings(id=1)
            session.add(settings)
        settings.visual_memory_consent = consent
        if face_blurring_enabled is not PREFERENCE_UNSET:
            settings.face_blurring_enabled = face_blurring_enabled
        settings.retention_days = retention_days
        settings.consented_at = now if consent else None
        if qa_history_consent is not PREFERENCE_UNSET:
            settings.qa_history_consent = qa_history_consent
            settings.qa_history_consented_at = (
                now if qa_history_consent else None
            )
        if qa_history_retention_days is not PREFERENCE_UNSET:
            settings.qa_history_retention_days = qa_history_retention_days
        settings.updated_at = now
        session.flush()
        return _preferences_response(settings)


def set_vision_provider_preferences(provider, cloud_consent):
    from backend.app.core.config import CLOUD_VISION_CONSENT_VERSION

    if provider not in {"ollama", "openai"}:
        raise ValueError("Unsupported vision provider")
    with session_scope() as session:
        settings = session.get(PrivacySettings, 1, with_for_update=True)
        now = datetime.now(timezone.utc)
        if settings is None:
            settings = PrivacySettings(id=1)
            session.add(settings)
        settings.vision_provider = provider
        settings.cloud_vision_consent = bool(cloud_consent)
        settings.cloud_vision_consented_at = (
            now if cloud_consent else None
        )
        settings.cloud_vision_consent_version = (
            CLOUD_VISION_CONSENT_VERSION if cloud_consent else None
        )
        settings.updated_at = now
        session.flush()
        return _preferences_response(settings)


def list_frames_before(cutoff, *, session: Session):
    return list(
        session.scalars(
            select(Frame)
            .where(Frame.captured_at < cutoff)
            .order_by(Frame.captured_at, Frame.id)
        )
    )


def list_all_frames(*, session: Session):
    return list(
        session.scalars(
            select(Frame)
            .options(
                selectinload(Frame.object_detections),
                selectinload(Frame.ocr_results),
                selectinload(Frame.semantic_embedding),
            )
            .order_by(Frame.id)
        )
    )


def count_frames(*, session: Session):
    return session.scalar(select(func.count(Frame.id))) or 0


def get_frames_by_ids(frame_ids, *, session: Session):
    if not frame_ids:
        return []
    return list(
        session.scalars(
            select(Frame).where(Frame.id.in_(frame_ids)).order_by(Frame.id)
        )
    )


def delete_frames(frame_ids, *, session: Session):
    if not frame_ids:
        return 0
    result = session.execute(delete(Frame).where(Frame.id.in_(frame_ids)))
    return result.rowcount or 0
