from pathlib import Path

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates

from backend.app.core.config import (
    CAPTURED_FRAMES,
    DASHBOARD_TEMPLATE_DIR,
)
from backend.app.core.security import require_privacy_admin
from backend.app.database.qa_history_repository import (
    list_question_answer_history,
)
from backend.app.database.repository import (
    get_dashboard_frame_filename,
    list_dashboard_frames,
)
from backend.app.schemas.dashboard import (
    DashboardFramesResponse,
    DashboardLiveOfferRequest,
    DashboardLiveOfferResponse,
    DashboardLiveStatusResponse,
    DashboardOverviewResponse,
    DashboardQuestionAnswerHistoryResponse,
)
from backend.app.services.dashboard import build_dashboard_overview
from backend.app.services.live_sessions import (
    InvalidLiveOffer,
    LiveSessionManager,
    LiveSessionNotFound,
    LiveViewerNotReady,
    get_live_session_manager,
)

router = APIRouter()
templates = Jinja2Templates(directory=DASHBOARD_TEMPLATE_DIR)
IMAGE_MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    response = templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"trusted_local_only": True},
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; "
        "script-src 'self'; connect-src 'self'; object-src 'none'; "
        "base-uri 'none'; frame-ancestors 'self'"
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@router.get(
    "/api/v1/dashboard/overview",
    response_model=DashboardOverviewResponse,
)
def dashboard_overview():
    return build_dashboard_overview()


@router.get(
    "/api/v1/dashboard/frames",
    response_model=DashboardFramesResponse,
)
def dashboard_frames(
    limit: int = Query(default=12, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
):
    page = list_dashboard_frames(limit=limit, offset=offset)
    page["items"] = [
        {
            **item,
            "image_url": f"/api/v1/dashboard/frames/{item['id']}/image",
        }
        for item in page["items"]
    ]
    return page


@router.get(
    "/api/v1/dashboard/qa-history",
    response_model=DashboardQuestionAnswerHistoryResponse,
)
def dashboard_question_answer_history(
    response: Response,
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
    _: bool = Depends(require_privacy_admin),
):
    response.headers["Cache-Control"] = "no-store"
    return list_question_answer_history(limit=limit, offset=offset)


@router.get(
    "/api/v1/dashboard/live/status",
    response_model=DashboardLiveStatusResponse,
)
async def dashboard_live_status(
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    source = await manager.get_viewer_source()
    return DashboardLiveStatusResponse(**source.__dict__)


@router.post(
    "/api/v1/dashboard/live/sessions/{session_id}/viewers",
    response_model=DashboardLiveOfferResponse,
)
async def create_dashboard_live_viewer(
    session_id: UUID,
    request: DashboardLiveOfferRequest,
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    try:
        answer = await manager.create_viewer(str(session_id), request.sdp)
    except LiveSessionNotFound as error:
        raise HTTPException(
            status_code=404,
            detail="The live camera session is no longer available.",
        ) from error
    except LiveViewerNotReady as error:
        raise HTTPException(
            status_code=409,
            detail="The live camera is not ready for viewing.",
        ) from error
    except InvalidLiveOffer as error:
        raise HTTPException(
            status_code=422,
            detail="The browser WebRTC offer is invalid.",
        ) from error

    return DashboardLiveOfferResponse(**answer.__dict__)


@router.delete(
    "/api/v1/dashboard/live/sessions/{session_id}/viewers/{viewer_id}",
    status_code=204,
)
async def delete_dashboard_live_viewer(
    session_id: UUID,
    viewer_id: UUID,
    manager: LiveSessionManager = Depends(get_live_session_manager),
):
    await manager.remove_viewer(str(session_id), str(viewer_id))
    return Response(status_code=204)


@router.get("/api/v1/dashboard/frames/{frame_id}/image")
def dashboard_frame_image(frame_id: int):
    filename = get_dashboard_frame_filename(frame_id)
    if filename is None:
        raise HTTPException(status_code=404, detail="Frame not found.")

    image_path = _validated_image_path(filename)
    if image_path is None:
        raise HTTPException(status_code=404, detail="Frame image is missing.")

    return FileResponse(
        image_path,
        media_type=IMAGE_MEDIA_TYPES[image_path.suffix.lower()],
        headers={"Cache-Control": "private, max-age=60"},
    )


def _validated_image_path(filename):
    base_directory = CAPTURED_FRAMES.resolve()
    candidate = (base_directory / filename).resolve()
    suffix = candidate.suffix.lower()
    if not candidate.is_relative_to(base_directory):
        return None
    if suffix not in IMAGE_MEDIA_TYPES or not candidate.is_file():
        return None
    return Path(candidate)
