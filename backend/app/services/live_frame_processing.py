import time

import cv2

from backend.app.core.config import (
    LIVE_ACCESSIBILITY_MAX_STRUCTURE_FRACTION,
    LIVE_ACCESSIBILITY_MIN_FOCUS_RATIO,
    LIVE_ACCESSIBILITY_MIN_NORMALIZED_LAPLACIAN,
    LIVE_ACCESSIBILITY_MIN_STRUCTURAL_GRADIENT,
    LIVE_ACCESSIBILITY_MIN_STRUCTURE_FRACTION,
    LIVE_JPEG_QUALITY,
)
from backend.app.services.frame_processing import process_frame
from backend.app.services.image_quality import (
    assess_focus,
    assess_image_quality,
    compression_blockiness_score,
    decode_image,
    to_grayscale,
)
from backend.app.services.privacy import visual_memory_persistence_options


def encode_video_image(image):
    encoded, image_bytes = cv2.imencode(
        ".jpg",
        image,
        [cv2.IMWRITE_JPEG_QUALITY, LIVE_JPEG_QUALITY],
    )

    if not encoded:
        raise RuntimeError("WebRTC frame could not be encoded")

    return image_bytes.tobytes()


def encode_video_frame(frame):
    return encode_video_image(frame.to_ndarray(format="bgr24"))


def qualifies_live_accessibility_focus(focus):
    """Identify a moderate temporal candidate for ephemeral Q&A only."""

    return bool(
        not focus.accepted
        and focus.decision_reason == "optical_or_motion_blur"
        and focus.normalized_laplacian_variance
        >= LIVE_ACCESSIBILITY_MIN_NORMALIZED_LAPLACIAN
        and focus.structural_gradient
        >= LIVE_ACCESSIBILITY_MIN_STRUCTURAL_GRADIENT
        and focus.focus_ratio >= LIVE_ACCESSIBILITY_MIN_FOCUS_RATIO
        and LIVE_ACCESSIBILITY_MIN_STRUCTURE_FRACTION
        <= focus.structure_fraction
        < LIVE_ACCESSIBILITY_MAX_STRUCTURE_FRACTION
    )


def prepare_live_question_snapshot(frame):
    """Prepare one ephemeral Q&A image without historical analysis work."""

    started_at = time.perf_counter()
    image = frame.to_ndarray(format="bgr24")
    converted_at = time.perf_counter()
    focus = assess_focus(to_grayscale(image))
    assessed_at = time.perf_counter()
    strict_usable = bool(focus.accepted)
    accessibility_candidate = qualifies_live_accessibility_focus(focus)
    quality = {
        "normalized_laplacian": focus.normalized_laplacian_variance,
        "structural_gradient": focus.structural_gradient,
        "structure_fraction": focus.structure_fraction,
        "focus_ratio": focus.focus_ratio,
        "strict_classification": focus.decision_reason,
    }

    if not strict_usable and not accessibility_candidate:
        return {
            "usable": False,
            "strict_usable": False,
            "accessibility_candidate": False,
            "content": None,
            "focus_reason": focus.decision_reason,
            "quality_classification": focus.decision_reason,
            "quality": quality,
            "preparation_ms": (assessed_at - started_at) * 1000.0,
            "conversion_ms": (converted_at - started_at) * 1000.0,
            "focus_ms": (assessed_at - converted_at) * 1000.0,
            "content_bytes": 0,
        }

    content = encode_video_image(image)
    prepared_at = time.perf_counter()
    return {
        "usable": strict_usable,
        "strict_usable": strict_usable,
        "accessibility_candidate": accessibility_candidate,
        "content": content,
        "focus_reason": focus.decision_reason,
        "quality_classification": (
            "strict_focus"
            if strict_usable
            else "accessibility_temporal_candidate"
        ),
        "quality": quality,
        "preparation_ms": (prepared_at - started_at) * 1000.0,
        "conversion_ms": (converted_at - started_at) * 1000.0,
        "focus_ms": (assessed_at - converted_at) * 1000.0,
        "jpeg_ms": (prepared_at - assessed_at) * 1000.0,
        "content_bytes": len(content),
    }


def process_live_video_frame(
    frame,
    selection_key="live",
    observation_callback=None,
):
    started_at = time.perf_counter()
    image = frame.to_ndarray(format="bgr24")
    converted_at = time.perf_counter()
    grayscale = to_grayscale(image)
    decoded_quality = assess_image_quality(grayscale)
    decoded_blockiness = compression_blockiness_score(grayscale)
    image_bytes = encode_video_image(image)
    encoded_at = time.perf_counter()
    persisted_preview = decode_image(image_bytes)
    jpeg_blockiness = (
        compression_blockiness_score(to_grayscale(persisted_preview))
        if persisted_preview is not None
        else None
    )
    persistence = visual_memory_persistence_options()
    result = process_frame(
        image_bytes,
        include_metadata=True,
        selection_key=selection_key,
        persist=persistence["persist"],
        face_blurring_enabled=persistence["face_blurring_enabled"],
        observation_callback=observation_callback,
        decoded_frame=image,
    )
    processed_at = time.perf_counter()
    result["live_snapshot_bytes"] = image_bytes
    result["live_snapshot_usable"] = bool(
        result.get("saved")
        or result.get("reason") == "Frame is too similar."
        or result.get("persistence_disabled") is True
    )
    result["pipeline_metrics"] = {
        "source_width": int(image.shape[1]),
        "source_height": int(image.shape[0]),
        "decoded_frame_bytes": int(image.nbytes),
        "decoded_sharpness": decoded_quality.laplacian_variance,
        "decoded_blockiness": decoded_blockiness,
        "decoded_luminance": decoded_quality.luminance,
        "decoded_contrast": decoded_quality.contrast,
        "decoded_noise_residual": decoded_quality.noise_residual,
        "jpeg_bytes": len(image_bytes),
        "jpeg_quality": LIVE_JPEG_QUALITY,
        "jpeg_blockiness": jpeg_blockiness,
        "frame_conversion_ms": (converted_at - started_at) * 1000.0,
        "jpeg_encode_ms": (encoded_at - converted_at) * 1000.0,
        "processing_ms": (processed_at - encoded_at) * 1000.0,
        "total_ms": (processed_at - started_at) * 1000.0,
    }
    return result
