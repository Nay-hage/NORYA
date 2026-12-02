from datetime import UTC, datetime
import time
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status,
)

from backend.app.core.config import (
    LIVE_MAX_AUTHORIZATION_BYTES,
    PROACTIVE_EVENT_POLL_MAX_WAIT_SECONDS,
)
from backend.app.schemas.live import (
    LiveAskRequest,
    LiveAskResponse,
    LiveEvidenceResponse,
    LiveOfferRequest,
    LiveOfferResponse,
    LiveProducerTelemetryRequest,
    LiveSessionCreatedResponse,
    LiveSessionStatusResponse,
    ProactiveObservationEventResponse,
    ProactiveObservationPollResponse,
    ProactiveObservationsStateResponse,
    ProactiveObservationsUpdateRequest,
)
from backend.app.services.question_answering import answer_live_question
from backend.app.services.qa_history import persist_live_answer
from backend.app.services.qwen_inference import (
    QwenInferenceBusy,
    localized_busy_response,
)
from backend.app.services.live_sessions import (
    InvalidLiveOffer,
    LiveSessionExpired,
    LiveSessionManager,
    LiveSessionNotFound,
    LiveSessionProducerExists,
    LiveSessionTerminated,
    LiveQuestionInProgress,
    LiveSnapshotNotReady,
    LiveSessionUnauthorized,
    get_live_session_manager,
)
from backend.app.services.vision_language import (
    VisionLanguageProvider,
    VisionProviderResponseError,
    VisionProviderAuthenticationError,
    VisionProviderConsentRequired,
    VisionProviderPrivacyError,
    VisionProviderRateLimited,
    VisionProviderSpendingLimit,
    VisionProviderTimeout,
    VisionProviderUnavailable,
    get_vision_provider,
)

router = APIRouter(prefix="/api/v1/live", tags=["live"])


def require_session_token(
    authorization: Annotated[str | None, Header()] = None,
):
    if authorization is None or len(authorization.encode("utf-8")) > (
        LIVE_MAX_AUTHORIZATION_BYTES
    ):
        raise _unauthorized()

    scheme, separator, token = authorization.partition(" ")
    if separator != " " or scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized()

    return token.strip()


@router.post(
    "/sessions",
    response_model=LiveSessionCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_live_session(
    replaces_session_id: UUID | None = Query(default=None),
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    credentials = await manager.create_session(
        previous_session_id=(
            str(replaces_session_id)
            if replaces_session_id is not None
            else None
        )
    )
    session = credentials.session
    return LiveSessionCreatedResponse(
        session_id=session.session_id,
        access_token=credentials.access_token,
        status=session.status,
        created_at=session.created_at,
        expires_at=session.expires_at,
    )


@router.post(
    "/sessions/{session_id}/offer",
    response_model=LiveOfferResponse,
)
async def submit_live_offer(
    session_id: UUID,
    request: LiveOfferRequest,
    access_token: str = Depends(require_session_token),
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    try:
        answer = await manager.accept_offer(
            str(session_id), access_token, request.sdp
        )
    except Exception as error:
        raise _http_error(error) from error

    return LiveOfferResponse(
        sdp=answer.sdp,
        type="answer",
        status=answer.session.status,
        expires_at=answer.session.expires_at,
    )


@router.post(
    "/sessions/{session_id}/ask",
    response_model=LiveAskResponse,
)
async def ask_live_question(
    session_id: UUID,
    request: LiveAskRequest,
    access_token: str = Depends(require_session_token),
    manager: LiveSessionManager = Depends(get_live_session_manager),
    provider: VisionLanguageProvider = Depends(get_vision_provider),
):
    request_started_at = time.perf_counter()
    asked_at = datetime.now(UTC)
    clean_question = " ".join(request.question.split())

    async def record_http_completed(status_code, outcome):
        try:
            await manager.record_question_event(
                str(session_id),
                access_token,
                "question_http_completed",
                status_code=status_code,
                outcome=outcome,
                duration_ms=round(
                    (time.perf_counter() - request_started_at) * 1000.0,
                    3,
                ),
            )
        except Exception:
            # Diagnostics must never replace the request's real outcome.
            return

    await manager.record_question_receipt(str(session_id))
    try:
        async with manager.question_snapshot(
            str(session_id), access_token
        ) as snapshot:
            provider_started_at = time.perf_counter()
            await manager.record_question_event(
                str(session_id),
                access_token,
                "question_provider_started",
                provider_type=type(provider).__name__,
                snapshot_sequence=snapshot.sequence,
                snapshot_acceptance_mode=snapshot.quality_mode,
            )
            try:
                answer = await answer_live_question(
                    clean_question,
                    request.language,
                    provider,
                    snapshot,
                )
            except Exception as provider_error:
                await manager.record_question_event(
                    str(session_id),
                    access_token,
                    "question_provider_failed",
                    provider_type=type(provider).__name__,
                    failure_type=type(provider_error).__name__,
                    duration_ms=round(
                        (time.perf_counter() - provider_started_at) * 1000.0,
                        3,
                    ),
                )
                raise
            await manager.record_question_event(
                str(session_id),
                access_token,
                "question_provider_completed",
                provider_type=type(provider).__name__,
                duration_ms=round(
                    (time.perf_counter() - provider_started_at) * 1000.0,
                    3,
                ),
                provider_admission_wait_ms=(
                    answer.performance.queue_wait_ms
                    if answer.performance is not None
                    else None
                ),
                model_loading_duration_ms=(
                    answer.performance.stages_ms.get("ollama_model_loading")
                    if answer.performance is not None
                    else None
                ),
                prompt_image_evaluation_duration_ms=(
                    answer.performance.stages_ms.get(
                        "ollama_prompt_evaluation"
                    )
                    if answer.performance is not None
                    else None
                ),
                generation_duration_ms=(
                    answer.performance.stages_ms.get(
                        "ollama_token_generation"
                    )
                    if answer.performance is not None
                    else None
                ),
                input_tokens=(
                    answer.performance.input_tokens
                    if answer.performance is not None
                    else None
                ),
                output_tokens=(
                    answer.performance.output_tokens
                    if answer.performance is not None
                    else None
                ),
                provider_total_duration_ms=(
                    answer.performance.total_ms
                    if answer.performance is not None
                    else None
                ),
                provider_name=(
                    answer.performance.provider_name
                    if answer.performance is not None
                    else None
                ),
                estimated_cost_microusd=(
                    answer.performance.estimated_cost_microusd
                    if answer.performance is not None
                    else None
                ),
            )
            await manager.confirm_active(str(session_id), access_token)
    except VisionProviderTimeout as error:
        http_error = HTTPException(
            status_code=504,
            detail="The selected vision service timed out.",
        )
        await record_http_completed(504, "provider_timeout")
        raise http_error from error
    except QwenInferenceBusy as error:
        http_error = HTTPException(
            status_code=503,
            detail=localized_busy_response(request.language),
            headers={"Retry-After": "5"},
        )
        await record_http_completed(503, "provider_busy")
        raise http_error from error
    except VisionProviderConsentRequired as error:
        http_error = HTTPException(
            status_code=409,
            detail="Cloud vision requires explicit consent and selection.",
        )
        await record_http_completed(409, "provider_consent_required")
        raise http_error from error
    except VisionProviderSpendingLimit as error:
        http_error = HTTPException(
            status_code=429,
            detail="The configured cloud vision usage limit was reached.",
        )
        await record_http_completed(429, "provider_spending_limit")
        raise http_error from error
    except VisionProviderRateLimited as error:
        http_error = HTTPException(
            status_code=429,
            detail="The selected vision service is temporarily rate limited.",
            headers={"Retry-After": "5"},
        )
        await record_http_completed(429, "provider_rate_limited")
        raise http_error from error
    except VisionProviderAuthenticationError as error:
        http_error = HTTPException(
            status_code=503,
            detail="The selected vision service is not configured.",
        )
        await record_http_completed(503, "provider_not_configured")
        raise http_error from error
    except VisionProviderPrivacyError as error:
        http_error = HTTPException(
            status_code=503,
            detail="Cloud privacy processing could not be completed.",
        )
        await record_http_completed(503, "provider_privacy_failure")
        raise http_error from error
    except VisionProviderUnavailable as error:
        http_error = HTTPException(
            status_code=503,
            detail="The selected vision service is unavailable.",
        )
        await record_http_completed(503, "provider_unavailable")
        raise http_error from error
    except VisionProviderResponseError as error:
        http_error = HTTPException(
            status_code=502,
            detail="The selected vision service returned an invalid response.",
        )
        await record_http_completed(502, "provider_invalid_response")
        raise http_error from error
    except Exception as error:
        http_error = _http_error(error)
        await record_http_completed(
            http_error.status_code,
            _question_failure_outcome(error),
        )
        raise http_error from error

    try:
        await persist_live_answer(clean_question, answer, asked_at)
    except Exception:
        await record_http_completed(500, "history_persistence_failed")
        raise
    await record_http_completed(200, "answered")
    return LiveAskResponse(
        answer=answer.answer,
        language=answer.language,
        uncertain=answer.uncertain,
        evidence=LiveEvidenceResponse(
            captured_at=answer.evidence.captured_at,
            frame_id=answer.evidence.frame_id,
        ),
    )


def _question_failure_outcome(error):
    if isinstance(error, LiveSnapshotNotReady):
        return "snapshot_not_ready"
    if isinstance(error, LiveQuestionInProgress):
        return "question_in_progress"
    if isinstance(error, LiveSessionTerminated):
        return "session_terminated"
    if isinstance(error, LiveSessionUnauthorized):
        return "unauthorized"
    if isinstance(error, LiveSessionExpired):
        return "session_expired"
    if isinstance(error, LiveSessionNotFound):
        return "session_not_found"
    return type(error).__name__


@router.get(
    "/sessions/{session_id}/status",
    response_model=LiveSessionStatusResponse,
)
async def get_live_session_status(
    session_id: UUID,
    access_token: str = Depends(require_session_token),
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    try:
        session = await manager.get_status(str(session_id), access_token)
    except Exception as error:
        raise _http_error(error) from error

    return LiveSessionStatusResponse(**session.__dict__)


@router.put(
    "/sessions/{session_id}/telemetry",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def update_live_producer_telemetry(
    session_id: UUID,
    request: LiveProducerTelemetryRequest,
    access_token: str = Depends(require_session_token),
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    try:
        await manager.record_producer_telemetry(
            str(session_id),
            access_token,
            request.model_dump(),
        )
    except Exception as error:
        raise _http_error(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put(
    "/sessions/{session_id}/observations",
    response_model=ProactiveObservationsStateResponse,
)
async def configure_proactive_observations(
    session_id: UUID,
    request: ProactiveObservationsUpdateRequest,
    access_token: str = Depends(require_session_token),
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    try:
        observation_state = await manager.configure_proactive_observations(
            str(session_id),
            access_token,
            request.enabled,
        )
    except Exception as error:
        raise _http_error(error) from error

    return ProactiveObservationsStateResponse(
        enabled=observation_state.enabled,
        sequence=observation_state.sequence,
    )


@router.get(
    "/sessions/{session_id}/observations/events",
    response_model=ProactiveObservationPollResponse,
)
async def poll_proactive_observations(
    session_id: UUID,
    after_sequence: int = Query(default=0, ge=0),
    wait_seconds: float = Query(
        default=0.0,
        ge=0.0,
        le=PROACTIVE_EVENT_POLL_MAX_WAIT_SECONDS,
    ),
    access_token: str = Depends(require_session_token),
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    try:
        observation_state, event = (
            await manager.wait_for_proactive_observation(
                str(session_id),
                access_token,
                after_sequence=after_sequence,
                wait_seconds=wait_seconds,
            )
        )
    except Exception as error:
        raise _http_error(error) from error

    return ProactiveObservationPollResponse(
        enabled=observation_state.enabled,
        sequence=(
            event.sequence
            if event is not None
            else observation_state.sequence
        ),
        event=(
            ProactiveObservationEventResponse(**event.__dict__)
            if event is not None
            else None
        ),
    )


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_live_session(
    session_id: UUID,
    reason: Literal[
        "client_stop",
        "manual_stop",
        "app_lifecycle",
        "recovery_timeout",
        "connection_failed",
        "connection_closed",
        "media_not_flowing",
        "terminal_reconnection_failed",
        "terminal_reconnection_timeout",
        "client_error",
    ] = Query(default="client_stop"),
    initiating_side: Literal["mobile", "backend"] = Query(default="mobile"),
    access_token: str = Depends(require_session_token),
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    try:
        await manager.terminate(
            str(session_id),
            access_token,
            reason=reason,
            initiating_side=initiating_side,
        )
    except Exception as error:
        raise _http_error(error) from error

    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _unauthorized():
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Valid live session authorization is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _http_error(error):
    if isinstance(error, LiveSessionUnauthorized):
        return _unauthorized()
    if isinstance(error, LiveSessionNotFound):
        return HTTPException(status_code=404, detail="Live session not found.")
    if isinstance(error, LiveSessionExpired):
        return HTTPException(status_code=410, detail="Live session expired.")
    if isinstance(error, LiveSessionTerminated):
        return HTTPException(
            status_code=410,
            detail="Live session terminated.",
        )
    if isinstance(error, LiveSessionProducerExists):
        return HTTPException(
            status_code=409,
            detail="A video producer is already assigned to this session.",
        )
    if isinstance(error, LiveQuestionInProgress):
        return HTTPException(
            status_code=409,
            detail="A live question is already being processed.",
        )
    if isinstance(error, LiveSnapshotNotReady):
        return HTTPException(
            status_code=409,
            detail="A recent clear camera frame is not ready.",
        )
    if isinstance(error, InvalidLiveOffer):
        return HTTPException(status_code=422, detail="Invalid WebRTC offer.")

    return HTTPException(status_code=500, detail="Live session failed.")
