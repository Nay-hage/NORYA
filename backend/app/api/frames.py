import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from backend.app.core.config import CAMERA_TEMPLATE, FRAME_UPLOAD_MAX_BYTES
from backend.app.services.automatic_embeddings import (
    AutomaticEmbeddingService,
    get_automatic_embedding_service,
)
from backend.app.services.frame_processing import process_frame
from backend.app.services.privacy import visual_memory_persistence_options

router = APIRouter()
camera_html = CAMERA_TEMPLATE.read_text(encoding="utf-8")
logger = logging.getLogger(__name__)


async def _bounded_frame_body(request):
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError as error:
            raise HTTPException(
                status_code=400,
                detail="The frame content length is invalid.",
            ) from error
        if declared_length < 0:
            raise HTTPException(
                status_code=400,
                detail="The frame content length is invalid.",
            )
        if declared_length > FRAME_UPLOAD_MAX_BYTES:
            raise HTTPException(status_code=413, detail="The frame is too large.")

    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > FRAME_UPLOAD_MAX_BYTES:
            raise HTTPException(status_code=413, detail="The frame is too large.")
    return bytes(content)


@router.get("/")
def read_root():
    return {"message": "Multimedia AI Backend is running!"}


@router.post("/upload-frame")
async def upload_frame(
    request: Request,
    embedding_service: AutomaticEmbeddingService = Depends(
        get_automatic_embedding_service
    ),
):
    image_bytes = await _bounded_frame_body(request)
    persistence = visual_memory_persistence_options()
    result = process_frame(
        image_bytes,
        include_metadata=True,
        persist=persistence["persist"],
        face_blurring_enabled=persistence["face_blurring_enabled"],
    )

    embedding_description = result.get("embedding_description")
    if result["saved"] and embedding_description:
        try:
            await embedding_service.enqueue(
                result["frame_id"],
                embedding_description,
            )
        except Exception:
            logger.exception(
                "Automatic embedding could not be queued for frame %s",
                result["frame_id"],
            )

    return {"saved": result["saved"], "reason": result["reason"]}


@router.get("/camera", response_class=HTMLResponse)
def camera_page():
    return camera_html
