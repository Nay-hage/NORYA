"""Fail-closed transient privacy processing for cloud visual evidence."""

from __future__ import annotations

import cv2
import numpy as np

from backend.app.core.config import (
    OPENAI_VISION_MAX_IMAGE_BYTES,
    OPENAI_VISION_MAX_IMAGE_DIMENSION,
    OPENAI_VISION_MAX_IMAGES,
    OPENAI_VISION_SEND_OCR_METADATA,
)
from backend.app.services.face_blurring import (
    FaceBlurringError,
    blur_faces_for_persistence,
)
from backend.app.services.vision_language import (
    VisionDetection,
    VisionImage,
    VisionOCRResult,
)


class CloudImagePrivacyError(RuntimeError):
    pass


def _decode_jpeg(content):
    if not content or len(content) > 5 * 1024 * 1024:
        raise CloudImagePrivacyError("Cloud evidence image is invalid.")
    image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        raise CloudImagePrivacyError("Cloud evidence image could not be decoded.")
    return image


def _resize_if_needed(image):
    height, width = image.shape[:2]
    longest = max(height, width)
    if longest <= OPENAI_VISION_MAX_IMAGE_DIMENSION:
        return image
    scale = OPENAI_VISION_MAX_IMAGE_DIMENSION / longest
    return cv2.resize(
        image,
        (max(1, round(width * scale)), max(1, round(height * scale))),
        interpolation=cv2.INTER_AREA,
    )


def _encode_bounded_jpeg(image):
    image = _resize_if_needed(image)
    for quality in (92, 86, 80):
        encoded, payload = cv2.imencode(
            ".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality]
        )
        if encoded and payload is not None:
            content = payload.tobytes()
            if 0 < len(content) <= OPENAI_VISION_MAX_IMAGE_BYTES:
                return content
    raise CloudImagePrivacyError("Cloud evidence image exceeds the safe limit.")


def _minimal_detections(detections):
    reliable = [
        item
        for item in detections
        if item.confidence is not None and item.confidence >= 0.65
    ]
    reliable.sort(key=lambda item: item.confidence, reverse=True)
    return tuple(
        VisionDetection(item.label[:100], item.confidence)
        for item in reliable[:8]
    )


def _minimal_ocr(ocr_results):
    if not OPENAI_VISION_SEND_OCR_METADATA:
        return ()
    reliable = [
        item
        for item in ocr_results
        if item.confidence is not None
        and item.confidence >= 0.80
        and item.recognized_text.strip()
    ]
    reliable.sort(key=lambda item: item.confidence, reverse=True)
    return tuple(
        VisionOCRResult(
            item.recognized_text.strip()[:120],
            item.language,
            item.confidence,
        )
        for item in reliable[:3]
    )


def prepare_cloud_images(images, *, face_blurring_enabled):
    if not images:
        raise CloudImagePrivacyError("Cloud evidence is empty.")
    protected = []
    for source in images[:OPENAI_VISION_MAX_IMAGES]:
        image = _decode_jpeg(source.content)
        try:
            if face_blurring_enabled:
                # This also reprocesses legacy stored images whose original
                # blurring status cannot be established.
                blurred = blur_faces_for_persistence(image)
                image = _decode_jpeg(blurred.jpeg_bytes)
            content = _encode_bounded_jpeg(image)
        except CloudImagePrivacyError:
            raise
        except FaceBlurringError as error:
            raise CloudImagePrivacyError(
                "Cloud evidence face blurring failed."
            ) from error
        except Exception as error:
            raise CloudImagePrivacyError(
                "Cloud evidence privacy processing failed."
            ) from error
        protected.append(
            VisionImage(
                frame_id=source.frame_id,
                timestamp=source.timestamp,
                content=content,
                detections=_minimal_detections(source.detections),
                ocr_results=_minimal_ocr(source.ocr_results),
            )
        )
    return protected
