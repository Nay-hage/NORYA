from time import perf_counter

from backend.app.core.config import (
    CAPTURED_FRAMES,
    EMBEDDING_DIMENSIONS,
    EMBEDDING_MODEL_NAME,
)
from backend.app.database.repository import (
    list_frame_embedding_candidates,
    save_or_update_frame_embedding,
)
from backend.app.services.embeddings import (
    embed_passage,
    validate_normalized_vector,
)
from backend.app.services.frame_descriptions import (
    build_frame_description_from_metadata,
)


def backfill_frame_embeddings(*, dry_run=False, report_error=None):
    """Backfill eligible frames without coupling embedding work to capture/startup."""
    started_at = perf_counter()
    candidates = list_frame_embedding_candidates()
    result = {
        "dry_run": dry_run,
        "scanned": len(candidates),
        "eligible": 0,
        "processed": 0,
        "skipped": 0,
        "failed": 0,
        "skip_reasons": {
            "not_ready": 0,
            "missing_image": 0,
            "empty_description": 0,
            "unchanged": 0,
        },
        "model_name": EMBEDDING_MODEL_NAME,
        "embedding_dimensions": EMBEDDING_DIMENSIONS,
        "encoding_seconds": 0.0,
    }

    for candidate in candidates:
        if candidate["processing_status"] != "ready":
            result["skip_reasons"]["not_ready"] += 1
            result["skipped"] += 1
            continue

        if not (CAPTURED_FRAMES / candidate["filename"]).is_file():
            result["skip_reasons"]["missing_image"] += 1
            result["skipped"] += 1
            continue

        description = build_frame_description_from_metadata(
            candidate["object_detections"],
            candidate["ocr_results"],
            candidate["captured_at"],
        )

        if description is None:
            result["skip_reasons"]["empty_description"] += 1
            result["skipped"] += 1
            continue

        result["eligible"] += 1

        if (
            candidate["embedding_source_text"] == description
            and candidate["embedding_model_name"] == EMBEDDING_MODEL_NAME
        ):
            result["skip_reasons"]["unchanged"] += 1
            result["skipped"] += 1
            continue

        if dry_run:
            continue

        try:
            encoding_started_at = perf_counter()
            vector = embed_passage(description)
            result["encoding_seconds"] += perf_counter() - encoding_started_at
            validate_normalized_vector(vector)
            save_or_update_frame_embedding(
                candidate["frame_id"],
                vector,
                description,
                EMBEDDING_MODEL_NAME,
            )
            result["processed"] += 1
        except Exception as error:
            result["failed"] += 1

            if report_error is not None:
                report_error(candidate["frame_id"], error)

    result["duration_seconds"] = perf_counter() - started_at
    return result
