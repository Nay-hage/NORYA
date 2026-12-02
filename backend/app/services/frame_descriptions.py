from datetime import datetime

from backend.app.core.config import APP_TIMEZONE, FRAME_OCR_MIN_CONFIDENCE


def _clean_unique(values):
    cleaned = []
    seen = set()

    for value in values:
        normalized = " ".join(value.split())

        if not normalized:
            continue

        key = normalized.casefold()

        if key in seen:
            continue

        seen.add(key)
        cleaned.append(normalized)

    return cleaned


def build_frame_description(object_labels, recognized_texts, captured_at=None):
    """Build stable semantic text strictly from persisted frame metadata."""
    labels = _clean_unique(object_labels)
    texts = _clean_unique(recognized_texts)

    if not labels and not texts:
        return None

    parts = []

    if labels:
        parts.append(f"Detected objects: {', '.join(labels)}.")

    if texts:
        parts.append(f"Recognized text: {' | '.join(texts)}.")

    if captured_at is not None:
        local_time = captured_at.astimezone(APP_TIMEZONE)
        parts.append(f"Captured at: {local_time.isoformat(timespec='seconds')}.")

    return "\n".join(parts)


def reliable_ocr_texts(
    ocr_results,
    *,
    minimum_confidence=FRAME_OCR_MIN_CONFIDENCE,
):
    """Return persisted OCR text that is reliable enough for semantic search."""
    texts = []

    for result in ocr_results:
        confidence = result.get("confidence")
        text = result.get("recognized_text")

        if (
            not isinstance(confidence, (int, float))
            or isinstance(confidence, bool)
            or confidence < minimum_confidence
            or not isinstance(text, str)
        ):
            continue

        texts.append(text)

    return _clean_unique(texts)


def build_frame_description_from_metadata(
    object_detections,
    ocr_results,
    captured_at=None,
):
    """Build the canonical E5 source from persisted detection/OCR metadata."""
    labels = [
        detection.get("label")
        for detection in object_detections
        if isinstance(detection, dict)
        and isinstance(detection.get("label"), str)
    ]
    return build_frame_description(
        labels,
        reliable_ocr_texts(ocr_results),
        captured_at,
    )
