import json
import logging
import os
from datetime import datetime
from hashlib import sha256

import cv2

from backend.app.core.config import (
    ADAPTIVE_IMAGE_ENHANCEMENT_ENABLED,
    ADAPTIVE_OCR_PREPROCESSING_ENABLED,
    APP_TIMEZONE,
    CAPTURED_FRAMES,
    OCR_MAX_INPUT_DIMENSION,
)
from backend.app.database.repository import create_pending_frame, mark_frame_status
from backend.app.services.frame_selection import frame_selector
from backend.app.services.image_quality import (
    assess_focus,
    assess_image_quality,
    decode_image,
    perceptual_hash,
    sharpness_score,
    to_grayscale,
)
from backend.app.services.adaptive_image_enhancement import (
    prepare_analysis_frame,
    telemetry_payload as enhancement_telemetry_payload,
)
from backend.app.services.frame_descriptions import (
    build_frame_description_from_metadata,
)
from backend.app.services.ocr import extract_text_details
from backend.app.services.adaptive_ocr import (
    AdaptiveOCRTelemetry,
    run_adaptive_ocr,
    telemetry_payload,
)
from backend.app.services.object_detection import detect_object_details
from backend.app.services.face_blurring import (
    FaceBlurringError,
    blur_faces_for_persistence,
)
from backend.app.services.visual_memory_lock import visual_memory_lock

logger = logging.getLogger(__name__)


def _quality_diagnostic(assessment):
    if assessment is None:
        return None
    return {
        "luminance": assessment.luminance,
        "contrast": assessment.contrast,
        "sharpness": assessment.laplacian_variance,
        "gradient_magnitude": assessment.gradient_magnitude,
        "noise_residual": assessment.noise_residual,
        "underexposed_fraction": assessment.underexposed_fraction,
        "overexposed_fraction": assessment.overexposed_fraction,
    }


def is_blurry(grayscale, score=None, *, focus_assessment=None):
    """Compatibility seam backed by the resolution-aware focus gate."""

    assessment = focus_assessment or assess_focus(grayscale)
    return not assessment.accepted


def _bounded_ocr_frame(frame):
    image_height, image_width = frame.shape[:2]
    longest_edge = max(image_width, image_height)
    if longest_edge <= OCR_MAX_INPUT_DIMENSION:
        return frame

    scale = OCR_MAX_INPUT_DIMENSION / longest_edge
    return cv2.resize(
        frame,
        (
            max(1, round(image_width * scale)),
            max(1, round(image_height * scale)),
        ),
        interpolation=cv2.INTER_AREA,
    )


def _log_adaptive_ocr(quality, telemetry, rejection_reason=None):
    logger.info(
        "%s",
        json.dumps(
            telemetry_payload(
                quality,
                telemetry,
                rejected_reason=rejection_reason,
            ),
            separators=(",", ":"),
            sort_keys=True,
        ),
    )


def _result(saved, reason, include_metadata, **metadata):
    result = {"saved": saved, "reason": reason}

    if include_metadata:
        result.update(metadata)

    return result


def process_frame(
    image_bytes,
    include_metadata=False,
    selection_key="upload",
    persist=True,
    face_blurring_enabled=False,
    observation_callback=None,
    decoded_frame=None,
):
    frame = decoded_frame if decoded_frame is not None else decode_image(image_bytes)

    if frame is None:
        return _result(
            False,
            "Invalid image.",
            include_metadata,
            diagnostics={
                "rejection_reason": "invalid_image",
                "persistence_outcome": "not_attempted",
            },
        )

    grayscale = to_grayscale(frame)

    sharpness = sharpness_score(grayscale)
    focus = assess_focus(grayscale)
    quality = (
        assess_image_quality(grayscale, sharpness)
        if (
            ADAPTIVE_IMAGE_ENHANCEMENT_ENABLED
            or ADAPTIVE_OCR_PREPROCESSING_ENABLED
        )
        else None
    )

    diagnostics = {
        "quality": {
            "laplacian_sharpness": sharpness,
            "normalized_laplacian_sharpness": (
                focus.normalized_laplacian_variance
            ),
            "structural_gradient": focus.structural_gradient,
            "gradient_magnitude": focus.gradient_magnitude,
            "structure_fraction": focus.structure_fraction,
            "focus_ratio": focus.focus_ratio,
            "stability_laplacian_sharpness": (
                focus.stability_laplacian_variance
            ),
            "evaluated_width": focus.evaluated_width,
            "evaluated_height": focus.evaluated_height,
            "decision": focus.decision_reason,
            "accepted": focus.accepted,
        },
        "adaptive_enhancement": {
            "attempted": False,
            "technique": "disabled",
            "quality_recovered": False,
            "decision": "disabled",
            "duration_ms": None,
            "original_quality": _quality_diagnostic(quality),
            "enhanced_quality": None,
        },
        "evidence": {
            "yolo_available": None,
            "yolo_count": 0,
            "ocr_available": None,
        },
        "rejection_reason": None,
        "persistence_outcome": "not_attempted",
    }

    def finish(
        saved,
        reason,
        *,
        rejection_reason=None,
        persistence_outcome="not_attempted",
        **metadata,
    ):
        diagnostics["rejection_reason"] = rejection_reason
        diagnostics["persistence_outcome"] = persistence_outcome
        return _result(
            saved,
            reason,
            include_metadata,
            diagnostics=diagnostics,
            **metadata,
        )

    failed_blur_gate = is_blurry(
        grayscale,
        sharpness,
        focus_assessment=focus,
    )
    analysis_frame = frame
    enhancement_result = None
    if ADAPTIVE_IMAGE_ENHANCEMENT_ENABLED:
        enhancement_result = prepare_analysis_frame(
            frame,
            quality,
            failed_blur_gate=failed_blur_gate,
            allow_blur_recovery=(
                focus.decision_reason
                != "dense_high_frequency_instability"
            ),
        )
        analysis_frame = enhancement_result.analysis_frame
        diagnostics["adaptive_enhancement"] = {
            "attempted": enhancement_result.attempted,
            "technique": enhancement_result.technique,
            "quality_recovered": enhancement_result.quality_recovered,
            "decision": enhancement_result.decision_reason,
            "duration_ms": enhancement_result.duration_ms,
            "original_quality": _quality_diagnostic(quality),
            "enhanced_quality": _quality_diagnostic(
                enhancement_result.enhanced_quality
            ),
        }
        if enhancement_result.attempted or failed_blur_gate:
            logger.info(
                "%s",
                json.dumps(
                    enhancement_telemetry_payload(quality, enhancement_result),
                    separators=(",", ":"),
                    sort_keys=True,
                ),
            )

    quality_recovered = bool(
        enhancement_result and enhancement_result.quality_recovered
    )
    if failed_blur_gate and not quality_recovered:
        if ADAPTIVE_OCR_PREPROCESSING_ENABLED:
            _log_adaptive_ocr(
                quality,
                AdaptiveOCRTelemetry(
                    technique="none",
                    attempted=False,
                    enhanced_accepted=False,
                    decision_reason="original_quality_rejected",
                    duration_ms=0.0,
                ),
                rejection_reason="blur_gate",
            )
        return finish(
            False,
            "Frame is too blurry.",
            rejection_reason="blur_gate",
            selection_reason="blur_gate",
        )

    image_hash = perceptual_hash(grayscale)
    checksum = sha256(image_bytes).hexdigest()

    with frame_selector.locked(selection_key):
        detection_details = detect_object_details(frame)
        live_detection_instances = list(
            getattr(detection_details, "all_instances", detection_details)
        )
        diagnostics["evidence"]["yolo_available"] = bool(detection_details)
        diagnostics["evidence"]["yolo_count"] = min(
            len(detection_details),
            100,
        )
        image_height, image_width = frame.shape[:2]

        observation_delivered = False
        if observation_callback is not None and (
            not failed_blur_gate or bool(detection_details)
        ):
            try:
                observation_callback(
                    detections=live_detection_instances,
                    image_width=image_width,
                    image_height=image_height,
                    scene_hash=tuple(bool(value) for value in image_hash),
                )
                observation_delivered = True
            except Exception:
                logger.exception("Live proactive observation processing failed")

        if frame_selector.is_exact_duplicate(selection_key, checksum):
            return finish(
                False,
                "Frame is too similar.",
                rejection_reason="exact_duplicate",
                selection_reason="exact_duplicate",
                object_detections=detection_details,
                live_object_detections=live_detection_instances,
                ocr_results=[],
            )

        if ADAPTIVE_OCR_PREPROCESSING_ENABLED:
            ocr_frame = _bounded_ocr_frame(frame)
            ocr_details, adaptive_telemetry = run_adaptive_ocr(
                ocr_frame,
                quality,
                extract_text_details,
            )
            _log_adaptive_ocr(quality, adaptive_telemetry)
        else:
            ocr_details = extract_text_details(
                _bounded_ocr_frame(analysis_frame)
            )
        recognized_text = (
            ocr_details["recognized_text"] if ocr_details else None
        )
        diagnostics["evidence"]["ocr_available"] = bool(recognized_text)

        # A formerly rejected frame needs useful model evidence as well as
        # improved numeric quality.  This prevents brightness, contrast, or
        # sharpness increases alone from authorizing persistence.
        if failed_blur_gate and not detection_details and not recognized_text:
            logger.info(
                "%s",
                json.dumps(
                    {
                        "event": "adaptive_image_enhancement",
                        "technique": enhancement_result.technique,
                        "quality_recovered": False,
                        "decision_reason": "no_usable_model_evidence",
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                ),
            )
            return finish(
                False,
                "Frame is too blurry.",
                rejection_reason="quality_recovery_without_evidence",
                quality_recovery_reason="no_usable_model_evidence",
                selection_reason="quality_recovery_without_evidence",
            )

        if observation_callback is not None and not observation_delivered:
            try:
                observation_callback(
                    detections=live_detection_instances,
                    image_width=image_width,
                    image_height=image_height,
                    scene_hash=tuple(bool(value) for value in image_hash),
                )
            except Exception:
                logger.exception("Live proactive observation processing failed")

        ocr_results = (
            [
                {
                    "recognized_text": recognized_text,
                    "confidence": ocr_details.get("confidence"),
                    "language": ocr_details.get("language"),
                }
            ]
            if ocr_details and recognized_text
            else []
        )
        object_labels = [
            detection["label"] for detection in detection_details
        ]
        observation = frame_selector.observation(
            checksum,
            image_hash,
            sharpness,
            detection_details,
            recognized_text,
            ocr_details["confidence"] if ocr_details else None,
            image_width,
            image_height,
        )

        decision = frame_selector.evaluate(selection_key, observation)

        if not decision.accepted:
            return finish(
                False,
                "Frame is too similar.",
                rejection_reason=decision.reason,
                selection_reason=decision.reason,
                perceptual_distance=decision.hash_distance,
                object_detections=detection_details,
                live_object_detections=live_detection_instances,
                ocr_results=ocr_results,
                adaptive_enhancement=(
                    enhancement_result.technique
                    if enhancement_result is not None
                    else "disabled"
                ),
            )

        detected_objects = ", ".join(object_labels) or None
        current_time = datetime.now(APP_TIMEZONE)
        embedding_description = build_frame_description_from_metadata(
            detection_details,
            ocr_results,
            current_time,
        )
        timestamp = current_time.strftime("%Y%m%d_%H%M%S_%f")
        filename = CAPTURED_FRAMES / f"frame_{timestamp}.jpg"
        temporary_filename = filename.with_suffix(".jpg.tmp")
        if not persist:
            frame_selector.remember(selection_key, observation)
            return finish(
                False,
                "Persistent visual memory is disabled.",
                persistence_outcome="disabled",
                persistence_disabled=True,
                quality_accepted=True,
                object_detections=detection_details,
                live_object_detections=live_detection_instances,
                ocr_results=ocr_results,
                selection_reason=decision.reason,
                perceptual_distance=decision.hash_distance,
                adaptive_enhancement=(
                    enhancement_result.technique
                    if enhancement_result is not None
                    else "disabled"
                ),
            )

        persisted_image_bytes = image_bytes
        persisted_checksum = checksum
        faces_blurred = 0
        if face_blurring_enabled:
            try:
                blur_result = blur_faces_for_persistence(frame)
            except FaceBlurringError:
                logger.exception(
                    "Face blurring failed; persistent storage was aborted"
                )
                return finish(
                    False,
                    "Frame could not be saved.",
                    rejection_reason="face_blurring_failed",
                    persistence_outcome="face_blurring_failed",
                    processing_error=True,
                    face_blurring_failed=True,
                )
            persisted_image_bytes = blur_result.jpeg_bytes
            persisted_checksum = sha256(
                persisted_image_bytes
            ).hexdigest()
            faces_blurred = blur_result.face_count

        with visual_memory_lock:
            try:
                frame_id = create_pending_frame(
                filename.name,
                current_time,
                detected_objects,
                recognized_text,
                image_width,
                image_height,
                    len(persisted_image_bytes),
                    persisted_checksum,
                detection_details,
                ocr_details["language"] if ocr_details else None,
                ocr_details["confidence"] if ocr_details else None,
            )
            except Exception as error:
                print(f"Database persistence failed: {error}")
                return finish(
                    False,
                    "Frame could not be saved.",
                    rejection_reason="database_persistence_failed",
                    persistence_outcome="database_failed",
                    processing_error=True,
                )

            try:
                temporary_filename.write_bytes(persisted_image_bytes)
                os.replace(temporary_filename, filename)
            except Exception as error:
                print(f"Image persistence failed: {error}")
                temporary_filename.unlink(missing_ok=True)

                try:
                    mark_frame_status(frame_id, "missing")
                except Exception as status_error:
                    print(f"Frame status update failed: {status_error}")

                return finish(
                    False,
                    "Frame could not be saved.",
                    rejection_reason="image_persistence_failed",
                    persistence_outcome="image_write_failed",
                    processing_error=True,
                )

            try:
                mark_frame_status(frame_id, "ready")
            except Exception as error:
                print(f"Frame finalization failed: {error}")
                return finish(
                    False,
                    "Frame could not be saved.",
                    rejection_reason="frame_finalization_failed",
                    persistence_outcome="finalization_failed",
                    processing_error=True,
                )

        frame_selector.remember(selection_key, observation)
        return finish(
            True,
            "Frame saved successfully.",
            persistence_outcome="saved",
            frame_id=frame_id,
            filename=filename.name,
            embedding_description=embedding_description,
            object_detections=detection_details,
            live_object_detections=live_detection_instances,
            ocr_results=ocr_results,
            selection_reason=decision.reason,
            perceptual_distance=decision.hash_distance,
            face_blurring_enabled=face_blurring_enabled,
            faces_blurred=faces_blurred,
            adaptive_enhancement=(
                enhancement_result.technique
                if enhancement_result is not None
                else "disabled"
            ),
        )
