from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from backend.app.core.config import BACKUP_MAX_ARCHIVE_BYTES
from backend.app.core.security import require_privacy_admin
from backend.app.database.privacy_repository import list_all_frames
from backend.app.database.qa_history_repository import (
    QuestionAnswerHistoryConflict,
    apply_question_answer_retention,
    delete_question_answer_entry,
    delete_question_answer_history,
    question_answer_history_preview,
    question_answer_retention_preview,
)
from backend.app.database.session import SessionLocal
from backend.app.schemas.privacy import (
    DeleteHistoryRequest,
    DeleteObservationRequest,
    DeleteQuestionAnswerRequest,
    PrivacyPreferencesResponse,
    PrivacyPreferencesUpdate,
    RestoreRequestReport,
    RestoreResult,
    RetentionRequest,
    QuestionAnswerRetentionRequest,
)
from backend.app.services.data_management import (
    DataManagementError,
    all_history_preview,
    create_backup,
    consistency_report,
    delete_observations,
    restore_backup,
    retention_preview,
    validate_backup,
)
from backend.app.services.privacy import (
    read_privacy_preferences,
    update_privacy_preferences,
)
from backend.app.services.visual_memory_lock import visual_memory_lock

router = APIRouter(prefix="/api/v1/privacy", tags=["privacy"])


async def _bounded_body(request):
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError as error:
            raise HTTPException(status_code=400, detail="The content length is invalid.") from error
        if declared_length > BACKUP_MAX_ARCHIVE_BYTES:
            raise HTTPException(status_code=413, detail="The backup archive is too large.")
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > BACKUP_MAX_ARCHIVE_BYTES:
            raise HTTPException(status_code=413, detail="The backup archive is too large.")
    return bytes(content)


@router.get("", response_model=PrivacyPreferencesResponse)
def privacy_preferences():
    return read_privacy_preferences()


@router.put("", response_model=PrivacyPreferencesResponse)
def change_privacy_preferences(
    request: PrivacyPreferencesUpdate,
    _: bool = Depends(require_privacy_admin),
):
    optional_updates = {}
    if "qa_history_consent" in request.model_fields_set:
        optional_updates["qa_history_consent"] = request.qa_history_consent
    if "qa_history_retention_days" in request.model_fields_set:
        optional_updates["qa_history_retention_days"] = (
            request.qa_history_retention_days
        )
    if "face_blurring_enabled" in request.model_fields_set:
        optional_updates["face_blurring_enabled"] = (
            request.face_blurring_enabled
        )
    return update_privacy_preferences(
        request.visual_memory_consent,
        request.retention_days,
        **optional_updates,
    )


@router.post("/retention/preview")
def preview_retention(
    request: RetentionRequest,
    _: bool = Depends(require_privacy_admin),
):
    return retention_preview(request.retention_days)


@router.post("/retention/apply")
def apply_retention(
    request: RetentionRequest,
    _: bool = Depends(require_privacy_admin),
):
    if not request.confirm or request.expected_count is None:
        raise HTTPException(status_code=400, detail="A confirmed deletion preview is required.")
    preview = retention_preview(request.retention_days)
    try:
        return delete_observations(preview["frame_ids"], request.expected_count)
    except DataManagementError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/history/preview")
def preview_all_history(_: bool = Depends(require_privacy_admin)):
    return all_history_preview()


@router.get("/consistency")
def visual_memory_consistency(_: bool = Depends(require_privacy_admin)):
    return consistency_report()


@router.post("/history/delete")
def delete_all_history(
    request: DeleteHistoryRequest,
    _: bool = Depends(require_privacy_admin),
):
    if not request.confirm or request.expected_count is None:
        raise HTTPException(status_code=400, detail="A confirmed deletion preview is required.")
    with SessionLocal() as session:
        ids = [frame.id for frame in list_all_frames(session=session)]
    try:
        return delete_observations(ids, request.expected_count)
    except DataManagementError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/observations/{frame_id}/delete")
def delete_observation(
    frame_id: int,
    request: DeleteObservationRequest,
    _: bool = Depends(require_privacy_admin),
):
    if not request.confirm:
        raise HTTPException(status_code=400, detail="Explicit confirmation is required.")
    try:
        return delete_observations([frame_id], 1)
    except DataManagementError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/qa-history/preview")
def preview_question_answer_history(
    _: bool = Depends(require_privacy_admin),
):
    return question_answer_history_preview()


@router.post("/qa-history/retention/preview")
def preview_question_answer_retention(
    request: QuestionAnswerRetentionRequest,
    _: bool = Depends(require_privacy_admin),
):
    return question_answer_retention_preview(request.retention_days)


@router.post("/qa-history/retention/apply")
def apply_question_answer_history_retention(
    request: QuestionAnswerRetentionRequest,
    _: bool = Depends(require_privacy_admin),
):
    if not request.confirm or request.expected_count is None:
        raise HTTPException(
            status_code=400,
            detail="A confirmed deletion preview is required.",
        )
    try:
        with visual_memory_lock:
            return apply_question_answer_retention(
                request.retention_days,
                request.expected_count,
            )
    except QuestionAnswerHistoryConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/qa-history/delete")
def delete_all_question_answer_history(
    request: DeleteHistoryRequest,
    _: bool = Depends(require_privacy_admin),
):
    if not request.confirm or request.expected_count is None:
        raise HTTPException(
            status_code=400,
            detail="A confirmed deletion preview is required.",
        )
    try:
        with visual_memory_lock:
            return delete_question_answer_history(request.expected_count)
    except QuestionAnswerHistoryConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/qa-history/{entry_id}/delete")
def delete_question_answer_history_entry(
    entry_id: int,
    request: DeleteQuestionAnswerRequest,
    _: bool = Depends(require_privacy_admin),
):
    if not request.confirm:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation is required.",
        )
    with visual_memory_lock:
        deleted = delete_question_answer_entry(entry_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="History entry not found.")
    return {"deleted": 1}


@router.post("/backup")
def backup_visual_memory(_: bool = Depends(require_privacy_admin)):
    archive, manifest = create_backup()
    filename = f"norya-visual-memory-{manifest['created_at'][:10]}.zip"
    return FileResponse(
        archive,
        media_type="application/zip",
        filename=filename,
        background=BackgroundTask(archive.unlink, missing_ok=True),
        headers={"Cache-Control": "no-store"},
    )


@router.post("/backup/validate", response_model=RestoreRequestReport)
async def validate_visual_memory_backup(
    request: Request,
    _: bool = Depends(require_privacy_admin),
):
    return validate_backup(await _bounded_body(request))


@router.post("/restore", response_model=RestoreResult)
async def restore_visual_memory(
    request: Request,
    confirm: bool = False,
    _: bool = Depends(require_privacy_admin),
):
    if not confirm:
        raise HTTPException(status_code=400, detail="Explicit restore confirmation is required.")
    try:
        return restore_backup(await _bounded_body(request))
    except DataManagementError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
