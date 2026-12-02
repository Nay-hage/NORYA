import math
from time import perf_counter

from backend.app.core.config import (
    CAPTURED_FRAMES,
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL_NAME,
    FRAME_OCR_MIN_CONFIDENCE,
)
from backend.app.database.repository import (
    delete_frame_embedding,
    list_frame_embedding_candidates,
    save_or_update_frame_embedding,
)
from backend.app.database.session import session_scope
from backend.app.services.embeddings import (
    embed_passage,
    validate_normalized_vector,
)
from backend.app.services.frame_descriptions import (
    build_frame_description_from_metadata,
)


MANUAL_REVIEW_FRAME_IDS = frozenset({55})
ACTION_CREATE = "create_missing"
ACTION_REGENERATE = "regenerate"
ACTION_REMOVE_EMPTY = "remove_empty"
ACTION_MANUAL_REVIEW = "manual_review"


def _vector_issue(vector):
    if vector is None:
        return "missing_vector"
    if len(vector) != EMBEDDING_DIMENSIONS:
        return "dimension_mismatch"
    if any(not math.isfinite(float(value)) for value in vector):
        return "non_finite_vector"
    norm = math.sqrt(math.fsum(float(value) ** 2 for value in vector))
    if not math.isclose(norm, 1.0, rel_tol=0.0, abs_tol=1e-3):
        return "not_normalized"
    return None


def _candidate_plan(candidate):
    has_embedding = candidate["embedding_id"] is not None
    proposed = build_frame_description_from_metadata(
        candidate["object_detections"],
        candidate["ocr_results"],
        candidate["captured_at"],
    )
    reliable_ocr_count = sum(
        isinstance(result.get("confidence"), (int, float))
        and not isinstance(result.get("confidence"), bool)
        and result["confidence"] >= FRAME_OCR_MIN_CONFIDENCE
        and bool((result.get("recognized_text") or "").strip())
        for result in candidate["ocr_results"]
    )
    ignored_ocr_count = len(candidate["ocr_results"]) - reliable_ocr_count
    null_confidence_ocr_count = sum(
        result.get("confidence") is None
        and bool((result.get("recognized_text") or "").strip())
        for result in candidate["ocr_results"]
    )
    low_confidence_ocr_count = sum(
        isinstance(result.get("confidence"), (int, float))
        and not isinstance(result.get("confidence"), bool)
        and result["confidence"] < FRAME_OCR_MIN_CONFIDENCE
        and bool((result.get("recognized_text") or "").strip())
        for result in candidate["ocr_results"]
    )
    existing_source = candidate["embedding_source_text"] or ""
    ignored_ocr_in_existing_source = has_embedding and any(
        isinstance(result.get("recognized_text"), str)
        and bool(result["recognized_text"].strip())
        and result["recognized_text"].strip() in existing_source
        and not (
            isinstance(result.get("confidence"), (int, float))
            and not isinstance(result.get("confidence"), bool)
            and result["confidence"] >= FRAME_OCR_MIN_CONFIDENCE
        )
        for result in candidate["ocr_results"]
    )
    vector_issue = _vector_issue(candidate["embedding"]) if has_embedding else None
    reasons = []

    if candidate["frame_id"] in MANUAL_REVIEW_FRAME_IDS:
        action = ACTION_MANUAL_REVIEW
        reasons.append("known_misleading_object_metadata")
    elif proposed is None and has_embedding:
        action = ACTION_REMOVE_EMPTY
        reasons.append("description_became_empty")
    elif proposed is None:
        action = None
        reasons.append("empty_description")
    elif not has_embedding:
        action = ACTION_CREATE
        reasons.append("missing_embedding")
    elif (
        candidate["embedding_source_text"] != proposed
        or candidate["embedding_model_name"] != EMBEDDING_MODEL_NAME
        or vector_issue is not None
    ):
        action = ACTION_REGENERATE
        if candidate["embedding_source_text"] != proposed:
            reasons.append("description_changed")
        if candidate["embedding_model_name"] != EMBEDDING_MODEL_NAME:
            reasons.append("model_mismatch")
        if vector_issue is not None:
            reasons.append(vector_issue)
    else:
        action = None
        reasons.append("unchanged")

    return {
        "frame_id": candidate["frame_id"],
        "filename": candidate["filename"],
        "processing_status": candidate["processing_status"],
        "image_exists": (CAPTURED_FRAMES / candidate["filename"]).is_file(),
        "action": action,
        "reasons": reasons,
        "existing_source_description": candidate["embedding_source_text"],
        "proposed_source_description": proposed,
        "existing_model_name": candidate["embedding_model_name"],
        "vector_issue": vector_issue,
        "object_labels": [
            item["label"] for item in candidate["object_detections"]
        ],
        "ocr_result_count": len(candidate["ocr_results"]),
        "reliable_ocr_count": reliable_ocr_count,
        "ignored_ocr_count": ignored_ocr_count,
        "null_confidence_ocr_count": null_confidence_ocr_count,
        "low_confidence_ocr_count": low_confidence_ocr_count,
        "ignored_ocr_in_existing_source": ignored_ocr_in_existing_source,
    }


def plan_embedding_repairs(*, frame_ids=None):
    candidates = list_frame_embedding_candidates(frame_ids=frame_ids)
    items = []
    skipped = {
        "not_ready": 0,
        "missing_image": 0,
        "empty_without_embedding": 0,
        "unchanged": 0,
    }
    ready_with_images = 0
    embedded_before = 0
    ready_without_embedding_frame_ids = []
    empty_description_frame_ids = []
    missing_image_frame_ids = []
    unreliable_ocr_embedding_frame_ids = []
    vector_issue_frame_ids = []
    non_ready_frame_ids = []

    for candidate in candidates:
        item = _candidate_plan(candidate)
        if not item["image_exists"]:
            missing_image_frame_ids.append(candidate["frame_id"])
        if candidate["processing_status"] != "ready":
            item["action"] = None
            item["reasons"] = ["not_ready"]
            skipped["not_ready"] += 1
            non_ready_frame_ids.append(candidate["frame_id"])
        elif not item["image_exists"]:
            item["action"] = None
            item["reasons"] = ["missing_image"]
            skipped["missing_image"] += 1
        else:
            ready_with_images += 1
            if candidate["embedding_id"] is not None:
                embedded_before += 1
            else:
                ready_without_embedding_frame_ids.append(candidate["frame_id"])
            if item["proposed_source_description"] is None:
                empty_description_frame_ids.append(candidate["frame_id"])
            if item["ignored_ocr_in_existing_source"]:
                unreliable_ocr_embedding_frame_ids.append(candidate["frame_id"])
            if item["vector_issue"] is not None:
                vector_issue_frame_ids.append(candidate["frame_id"])
            if item["action"] is None:
                if item["proposed_source_description"] is None:
                    skipped["empty_without_embedding"] += 1
                else:
                    skipped["unchanged"] += 1

        if item["action"] is not None:
            items.append(item)

    counts = {
        action: sum(item["action"] == action for item in items)
        for action in (
            ACTION_CREATE,
            ACTION_REGENERATE,
            ACTION_REMOVE_EMPTY,
            ACTION_MANUAL_REVIEW,
        )
    }
    expected_after = (
        embedded_before
        + counts[ACTION_CREATE]
        - counts[ACTION_REMOVE_EMPTY]
    )
    return {
        "scanned": len(candidates),
        "ready_with_existing_images": ready_with_images,
        "embedded_before": embedded_before,
        "semantic_coverage_before": (
            embedded_before / ready_with_images if ready_with_images else 0.0
        ),
        "counts": counts,
        "skipped": skipped,
        "expected_embeddings_after": expected_after,
        "expected_coverage_after": (
            expected_after / ready_with_images if ready_with_images else 0.0
        ),
        "affected_frame_ids": [item["frame_id"] for item in items],
        "ready_without_embedding_frame_ids": ready_without_embedding_frame_ids,
        "empty_description_frame_ids": empty_description_frame_ids,
        "non_ready_frame_ids": non_ready_frame_ids,
        "records_with_missing_images": len(missing_image_frame_ids),
        "missing_image_frame_ids": missing_image_frame_ids,
        "unreliable_ocr_embedding_frame_ids": (
            unreliable_ocr_embedding_frame_ids
        ),
        "vector_issue_frame_ids": vector_issue_frame_ids,
        "items": items,
        "model_name": EMBEDDING_MODEL_NAME,
        "embedding_dimensions": EMBEDDING_DIMENSIONS,
        "ocr_minimum_confidence": FRAME_OCR_MIN_CONFIDENCE,
    }


def repair_frame_embeddings(
    *,
    dry_run=True,
    frame_ids=None,
    allow_remove_empty=False,
    report_error=None,
):
    started = perf_counter()
    plan = plan_embedding_repairs(frame_ids=frame_ids)
    result = {
        **plan,
        "dry_run": dry_run,
        "processed": 0,
        "removed": 0,
        "failed": 0,
        "deferred": 0,
        "failures": [],
        "encoding_seconds": 0.0,
    }

    if dry_run:
        result["duration_seconds"] = perf_counter() - started
        return result

    for item in plan["items"]:
        action = item["action"]
        frame_id = item["frame_id"]
        if action == ACTION_MANUAL_REVIEW:
            result["deferred"] += 1
            continue
        if action == ACTION_REMOVE_EMPTY and not allow_remove_empty:
            result["deferred"] += 1
            continue

        try:
            if action == ACTION_REMOVE_EMPTY:
                with session_scope() as session:
                    if delete_frame_embedding(frame_id, session=session):
                        result["removed"] += 1
                continue

            encoding_started = perf_counter()
            vector = embed_passage(item["proposed_source_description"])
            result["encoding_seconds"] += perf_counter() - encoding_started
            validate_normalized_vector(vector)
            with session_scope() as session:
                save_or_update_frame_embedding(
                    frame_id,
                    vector,
                    item["proposed_source_description"],
                    EMBEDDING_MODEL_NAME,
                    session=session,
                )
            result["processed"] += 1
        except Exception as error:
            result["failed"] += 1
            failure = {
                "frame_id": frame_id,
                "error_type": type(error).__name__,
                "message": str(error),
            }
            result["failures"].append(failure)
            if report_error is not None:
                report_error(frame_id, error)

    result["duration_seconds"] = perf_counter() - started
    return result
