from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, distinct, func, or_, select
from sqlalchemy.orm import Session, selectinload

from backend.app.core.config import (
    APP_TIMEZONE,
    CAPTURED_FRAMES,
    EMBEDDING_DIMENSIONS,
)
from backend.app.database.models import (
    Frame,
    FrameEmbedding,
    OCRResult,
    ObjectDetection,
)
from backend.app.database.session import session_scope


def split_object_labels(objects):
    if not objects:
        return []

    return [label.strip() for label in objects.split(",") if label.strip()]


def create_pending_frame(
    filename,
    captured_at,
    objects,
    recognized_text,
    image_width,
    image_height,
    file_size,
    checksum,
    detection_details=None,
    ocr_language=None,
    ocr_confidence=None,
):
    with session_scope() as session:
        frame = Frame(
            filename=filename,
            captured_at=captured_at,
            processing_status="pending",
            image_width=image_width,
            image_height=image_height,
            file_size=file_size,
            checksum=checksum,
        )

        if detection_details is None:
            detection_details = [
                {"label": label} for label in split_object_labels(objects)
            ]

        for detection in detection_details:
            frame.object_detections.append(ObjectDetection(**detection))

        if recognized_text:
            frame.ocr_results.append(
                OCRResult(
                    recognized_text=recognized_text,
                    language=ocr_language,
                    confidence=ocr_confidence,
                )
            )

        session.add(frame)
        session.flush()
        return frame.id


def mark_frame_status(frame_id, status):
    with session_scope() as session:
        frame = session.get(Frame, frame_id)

        if frame is None:
            raise RuntimeError(f"Frame {frame_id} does not exist")

        frame.processing_status = status


def _format_timestamp(value):
    local_value = value.astimezone(APP_TIMEZONE)
    return local_value.replace(tzinfo=None).isoformat()


def _frame_response(frame):
    objects = ", ".join(
        detection.label for detection in frame.object_detections
    ) or None
    recognized_text = " ".join(
        result.recognized_text for result in frame.ocr_results
    ) or None

    return {
        "id": frame.id,
        "filename": frame.filename,
        "timestamp": _format_timestamp(frame.captured_at),
        "objects": objects,
        "recognized_text": recognized_text,
    }


def find_frames(query):
    statement = (
        select(Frame)
        .options(
            selectinload(Frame.object_detections),
            selectinload(Frame.ocr_results),
        )
        .where(Frame.processing_status != "pending")
        .order_by(Frame.captured_at.desc(), Frame.id.desc())
    )

    if query:
        search_term = f"%{query.lower()}%"
        statement = statement.where(
            or_(
                Frame.object_detections.any(
                    func.lower(ObjectDetection.label).like(search_term)
                ),
                Frame.ocr_results.any(
                    func.lower(OCRResult.recognized_text).like(search_term)
                ),
            )
        )

    with session_scope() as session:
        frames = session.scalars(statement).all()
        return [_frame_response(frame) for frame in frames]


def _dashboard_overview(session, now=None):
    current_time = now or datetime.now(timezone.utc)
    recent_cutoff = current_time - timedelta(hours=24)
    return {
        "total_frames": session.scalar(select(func.count(Frame.id))) or 0,
        "total_detections": session.scalar(
            select(func.count(ObjectDetection.id))
        )
        or 0,
        "distinct_objects": session.scalar(
            select(func.count(distinct(func.lower(ObjectDetection.label))))
        )
        or 0,
        "recent_captures": session.scalar(
            select(func.count(Frame.id)).where(
                Frame.captured_at >= recent_cutoff
            )
        )
        or 0,
        "latest_capture": session.scalar(select(func.max(Frame.captured_at))),
    }


def get_dashboard_overview(*, session: Session | None = None, now=None):
    if session is not None:
        return _dashboard_overview(session, now=now)

    with session_scope() as managed_session:
        return _dashboard_overview(managed_session, now=now)


def _dashboard_frame_response(frame):
    response = _frame_response(frame)
    response.update(
        {
            "processing_status": frame.processing_status,
            "image_available": (CAPTURED_FRAMES / frame.filename).is_file(),
            "image_width": frame.image_width,
            "image_height": frame.image_height,
            "file_size": frame.file_size,
        }
    )
    response.pop("filename", None)
    return response


def _list_dashboard_frames(session, limit, offset):
    conditions = [Frame.processing_status != "pending"]
    total = session.scalar(
        select(func.count(Frame.id)).where(*conditions)
    ) or 0
    statement = (
        select(Frame)
        .options(
            selectinload(Frame.object_detections),
            selectinload(Frame.ocr_results),
        )
        .where(*conditions)
        .order_by(Frame.captured_at.desc(), Frame.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = [
        _dashboard_frame_response(frame)
        for frame in session.scalars(statement).all()
    ]
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
    }


def list_dashboard_frames(
    limit=12,
    offset=0,
    *,
    session: Session | None = None,
):
    if session is not None:
        return _list_dashboard_frames(session, limit, offset)

    with session_scope() as managed_session:
        return _list_dashboard_frames(managed_session, limit, offset)


def get_dashboard_frame_filename(frame_id, *, session: Session | None = None):
    def get_filename(active_session):
        return active_session.scalar(
            select(Frame.filename).where(Frame.id == frame_id)
        )

    if session is not None:
        return get_filename(session)

    with session_scope() as managed_session:
        return get_filename(managed_session)


def _validate_embedding(embedding):
    vector = [float(value) for value in embedding]

    if len(vector) != EMBEDDING_DIMENSIONS:
        raise ValueError(
            f"Expected {EMBEDDING_DIMENSIONS} embedding values, got {len(vector)}"
        )

    return vector


def _embedding_response(frame_embedding):
    return {
        "id": frame_embedding.id,
        "frame_id": frame_embedding.frame_id,
        "embedding": list(frame_embedding.embedding),
        "source_text": frame_embedding.source_text,
        "model_name": frame_embedding.model_name,
        "created_at": frame_embedding.created_at,
        "updated_at": frame_embedding.updated_at,
    }


def _retrieval_response(
    frame,
    *,
    similarity,
    source_text=None,
    model_name=None,
):
    result = _frame_response(frame)
    result.update(
        {
            "similarity": float(similarity),
            "source_text": source_text,
            "model_name": model_name,
            "object_detections": [
                {
                    "label": detection.label,
                    "confidence": detection.confidence,
                }
                for detection in frame.object_detections
            ],
            "ocr_results": [
                {
                    "recognized_text": ocr_result.recognized_text,
                    "language": ocr_result.language,
                    "confidence": ocr_result.confidence,
                }
                for ocr_result in frame.ocr_results
            ],
        }
    )
    return result


def _save_or_update_frame_embedding(
    session, frame_id, embedding, source_text, model_name
):
    vector = _validate_embedding(embedding)
    frame_embedding = session.scalar(
        select(FrameEmbedding).where(FrameEmbedding.frame_id == frame_id)
    )

    if frame_embedding is None:
        frame_embedding = FrameEmbedding(
            frame_id=frame_id,
            embedding=vector,
            source_text=source_text,
            model_name=model_name,
        )
        session.add(frame_embedding)
    else:
        frame_embedding.embedding = vector
        frame_embedding.source_text = source_text
        frame_embedding.model_name = model_name

    session.flush()
    session.refresh(frame_embedding)
    return _embedding_response(frame_embedding)


def save_or_update_frame_embedding(
    frame_id,
    embedding,
    source_text,
    model_name,
    *,
    session: Session | None = None,
):
    if session is not None:
        return _save_or_update_frame_embedding(
            session, frame_id, embedding, source_text, model_name
        )

    with session_scope() as managed_session:
        return _save_or_update_frame_embedding(
            managed_session, frame_id, embedding, source_text, model_name
        )


def _get_frame_embedding(session, frame_id):
    frame_embedding = session.scalar(
        select(FrameEmbedding).where(FrameEmbedding.frame_id == frame_id)
    )

    if frame_embedding is None:
        return None

    return _embedding_response(frame_embedding)


def get_frame_embedding(frame_id, *, session: Session | None = None):
    if session is not None:
        return _get_frame_embedding(session, frame_id)

    with session_scope() as managed_session:
        return _get_frame_embedding(managed_session, frame_id)


def _list_frame_embedding_candidates(session, frame_ids=None):
    statement = (
        select(
            Frame,
            FrameEmbedding,
        )
        .outerjoin(FrameEmbedding, FrameEmbedding.frame_id == Frame.id)
        .options(
            selectinload(Frame.object_detections),
            selectinload(Frame.ocr_results),
        )
        .order_by(Frame.id)
    )
    if frame_ids is not None:
        statement = statement.where(Frame.id.in_(tuple(frame_ids)))

    candidates = []

    for frame, frame_embedding in session.execute(statement):
        candidates.append(
            {
                "frame_id": frame.id,
                "filename": frame.filename,
                "captured_at": frame.captured_at,
                "processing_status": frame.processing_status,
                "object_labels": [
                    detection.label for detection in frame.object_detections
                ],
                "object_detections": [
                    {
                        "label": detection.label,
                        "confidence": detection.confidence,
                    }
                    for detection in frame.object_detections
                ],
                "recognized_texts": [
                    result.recognized_text for result in frame.ocr_results
                ],
                "ocr_results": [
                    {
                        "recognized_text": result.recognized_text,
                        "language": result.language,
                        "confidence": result.confidence,
                    }
                    for result in frame.ocr_results
                ],
                "embedding_id": (
                    frame_embedding.id if frame_embedding is not None else None
                ),
                "embedding": (
                    list(frame_embedding.embedding)
                    if frame_embedding is not None
                    else None
                ),
                "embedding_source_text": (
                    frame_embedding.source_text
                    if frame_embedding is not None
                    else None
                ),
                "embedding_model_name": (
                    frame_embedding.model_name
                    if frame_embedding is not None
                    else None
                ),
            }
        )

    return candidates


def list_frame_embedding_candidates(
    frame_ids=None,
    *,
    session: Session | None = None,
):
    if session is not None:
        return _list_frame_embedding_candidates(
            session,
            frame_ids=frame_ids,
        )

    with session_scope() as session:
        return _list_frame_embedding_candidates(
            session,
            frame_ids=frame_ids,
        )


def delete_frame_embedding(frame_id, *, session: Session | None = None):
    def remove(active_session):
        result = active_session.execute(
            delete(FrameEmbedding).where(FrameEmbedding.frame_id == frame_id)
        )
        return result.rowcount > 0

    if session is not None:
        return remove(session)

    with session_scope() as managed_session:
        return remove(managed_session)


def _semantic_search(
    session,
    query_embedding,
    limit,
    *,
    captured_from=None,
    captured_before=None,
    prioritize_recency=False,
    candidate_limit=None,
):
    if limit <= 0:
        return []

    vector = _validate_embedding(query_embedding)
    distance = FrameEmbedding.embedding.cosine_distance(vector).label(
        "cosine_distance"
    )
    conditions = [Frame.processing_status == "ready"]

    if captured_from is not None:
        conditions.append(Frame.captured_at >= captured_from)

    if captured_before is not None:
        conditions.append(Frame.captured_at < captured_before)

    if prioritize_recency:
        candidate_limit = max(limit, candidate_limit or limit)
        semantic_candidates = (
            select(
                Frame.id.label("frame_id"),
                distance,
            )
            .join(FrameEmbedding, FrameEmbedding.frame_id == Frame.id)
            .where(*conditions)
            .order_by(distance, Frame.id.desc())
            .limit(candidate_limit)
            .cte("semantic_candidates")
        )
        statement = (
            select(
                Frame,
                FrameEmbedding,
                semantic_candidates.c.cosine_distance,
            )
            .join(
                semantic_candidates,
                semantic_candidates.c.frame_id == Frame.id,
            )
            .join(FrameEmbedding, FrameEmbedding.frame_id == Frame.id)
            .options(
                selectinload(Frame.object_detections),
                selectinload(Frame.ocr_results),
            )
            .order_by(
                Frame.captured_at.desc(),
                semantic_candidates.c.cosine_distance,
                Frame.id.desc(),
            )
        )
    else:
        statement = (
            select(Frame, FrameEmbedding, distance)
            .join(FrameEmbedding, FrameEmbedding.frame_id == Frame.id)
            .options(
                selectinload(Frame.object_detections),
                selectinload(Frame.ocr_results),
            )
            .where(*conditions)
            .order_by(distance, Frame.id.desc())
        )
    results = []

    for frame, frame_embedding, cosine_distance in session.execute(statement):
        if not (CAPTURED_FRAMES / frame.filename).is_file():
            continue

        result = _retrieval_response(
            frame,
            similarity=1.0 - float(cosine_distance),
            source_text=frame_embedding.source_text,
            model_name=frame_embedding.model_name,
        )
        results.append(result)

        if len(results) == limit:
            break

    return results


def semantic_search(
    query_embedding,
    limit=10,
    *,
    session: Session | None = None,
    captured_from=None,
    captured_before=None,
    prioritize_recency=False,
    candidate_limit=None,
):
    if session is not None:
        return _semantic_search(
            session,
            query_embedding,
            limit,
            captured_from=captured_from,
            captured_before=captured_before,
            prioritize_recency=prioritize_recency,
            candidate_limit=candidate_limit,
        )

    with session_scope() as managed_session:
        return _semantic_search(
            managed_session,
            query_embedding,
            limit,
            captured_from=captured_from,
            captured_before=captured_before,
            prioritize_recency=prioritize_recency,
            candidate_limit=candidate_limit,
        )


def _chronological_search(
    session,
    limit,
    *,
    captured_from=None,
    captured_before=None,
):
    if limit <= 0:
        return []

    conditions = [Frame.processing_status == "ready"]
    if captured_from is not None:
        conditions.append(Frame.captured_at >= captured_from)
    if captured_before is not None:
        conditions.append(Frame.captured_at < captured_before)

    statement = (
        select(Frame)
        .options(
            selectinload(Frame.object_detections),
            selectinload(Frame.ocr_results),
        )
        .where(*conditions)
        .order_by(Frame.captured_at.desc(), Frame.id.desc())
    )
    results = []
    for frame in session.scalars(statement):
        if not (CAPTURED_FRAMES / frame.filename).is_file():
            continue
        results.append(_retrieval_response(frame, similarity=0.0))
        if len(results) == limit:
            break
    return results


def chronological_search(
    limit=10,
    *,
    session: Session | None = None,
    captured_from=None,
    captured_before=None,
):
    if session is not None:
        return _chronological_search(
            session,
            limit,
            captured_from=captured_from,
            captured_before=captured_before,
        )

    with session_scope() as managed_session:
        return _chronological_search(
            managed_session,
            limit,
            captured_from=captured_from,
            captured_before=captured_before,
        )
