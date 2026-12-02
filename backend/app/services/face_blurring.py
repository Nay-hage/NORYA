"""Best-effort face detection and blurring for newly persisted JPEGs.

The SCRFD checkpoint is used only for face detection. This module performs no
face recognition, identity comparison, or biometric embedding generation.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import statistics
import time
from dataclasses import dataclass
from threading import Lock

import cv2
import numpy as np

from backend.app.core.config import (
    FACE_BLUR_CONFIDENCE_THRESHOLD,
    FACE_BLUR_INPUT_SIZE,
    FACE_BLUR_JPEG_QUALITY,
    FACE_BLUR_MODEL_PATH,
    FACE_BLUR_MODEL_SHA256,
    FACE_BLUR_NMS_THRESHOLD,
)

logger = logging.getLogger(__name__)
_STRIDES = (8, 16, 32)
_ANCHORS = 2


class FaceBlurringError(RuntimeError):
    """Raised when fail-closed persistence anonymization cannot complete."""


@dataclass(frozen=True)
class FaceDetection:
    box: tuple[float, float, float, float]
    score: float
    keypoints: tuple[tuple[float, float], ...]


@dataclass(frozen=True)
class FaceBlurResult:
    jpeg_bytes: bytes
    face_count: int
    duration_ms: float


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iou(left, right):
    x1, y1 = max(left[0], right[0]), max(left[1], right[1])
    x2, y2 = min(left[2], right[2]), min(left[3], right[3])
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    left_area = max(0.0, left[2] - left[0]) * max(
        0.0, left[3] - left[1]
    )
    right_area = max(0.0, right[2] - right[0]) * max(
        0.0, right[3] - right[1]
    )
    union = left_area + right_area - intersection
    return intersection / union if union else 0.0


def _nms(detections):
    kept = []
    for detection in sorted(
        detections,
        key=lambda item: item.score,
        reverse=True,
    ):
        if all(
            _iou(detection.box, existing.box) < FACE_BLUR_NMS_THRESHOLD
            for existing in kept
        ):
            kept.append(detection)
    return kept


def _distance_boxes(points, distances):
    return np.column_stack(
        (
            points[:, 0] - distances[:, 0],
            points[:, 1] - distances[:, 1],
            points[:, 0] + distances[:, 2],
            points[:, 1] + distances[:, 3],
        )
    )


def _distance_keypoints(points, distances):
    decoded = []
    for index in range(0, distances.shape[1], 2):
        decoded.append(points + distances[:, index : index + 2])
    return np.stack(decoded, axis=1)


def _face_angle(detection):
    if len(detection.keypoints) < 2:
        return 0.0
    first, second = detection.keypoints[:2]
    return math.degrees(
        math.atan2(second[1] - first[1], second[0] - first[0])
    )


def elliptical_face_mask(shape, detections):
    height, width = shape[:2]
    outer = np.zeros((height, width), np.uint8)
    inner = np.zeros((height, width), np.uint8)

    for detection in detections:
        x1, y1, x2, y2 = detection.box
        face_width = max(1.0, x2 - x1)
        face_height = max(1.0, y2 - y1)
        center = (
            int(round((x1 + x2) / 2)),
            int(round((y1 + y2) / 2 - 0.02 * face_height)),
        )
        outer_axes = (
            max(2, int(round(0.78 * face_width))),
            max(2, int(round(0.98 * face_height))),
        )
        inner_axes = (
            max(1, int(round(0.70 * face_width))),
            max(1, int(round(0.86 * face_height))),
        )
        angle = _face_angle(detection)
        cv2.ellipse(
            outer,
            center,
            outer_axes,
            angle,
            0,
            360,
            255,
            -1,
            cv2.LINE_AA,
        )
        cv2.ellipse(
            inner,
            center,
            inner_axes,
            angle,
            0,
            360,
            255,
            -1,
            cv2.LINE_AA,
        )

    if not detections:
        return outer.astype(np.float32)

    typical = statistics.fmean(
        max(1.0, min(item.box[2] - item.box[0], item.box[3] - item.box[1]))
        for item in detections
    )
    sigma = max(3.0, min(12.0, typical * 0.08))
    feathered = cv2.GaussianBlur(
        outer.astype(np.float32) / 255.0,
        (0, 0),
        sigma,
    )
    return np.maximum(
        feathered,
        inner.astype(np.float32) / 255.0,
    ).clip(0.0, 1.0)


def apply_elliptical_face_blur(image, detections):
    if not detections:
        return image.copy()
    alpha = elliptical_face_mask(image.shape, detections)
    face_scale = max(
        min(item.box[2] - item.box[0], item.box[3] - item.box[1])
        for item in detections
    )
    blurred = cv2.GaussianBlur(
        image,
        (0, 0),
        max(14.0, face_scale * 0.28),
    )
    blend = alpha[:, :, None]
    return np.rint(
        blurred * blend + image * (1.0 - blend)
    ).clip(0, 255).astype(np.uint8)


class ScrfdFaceBlurrer:
    def __init__(self, model_path=FACE_BLUR_MODEL_PATH):
        if not model_path.is_file():
            raise FaceBlurringError(
                "The configured SCRFD face detector is unavailable."
            )
        if _sha256(model_path) != FACE_BLUR_MODEL_SHA256:
            raise FaceBlurringError(
                "The configured SCRFD face detector failed integrity verification."
            )
        try:
            self._net = cv2.dnn.readNetFromONNX(str(model_path))
            self._output_names = self._net.getUnconnectedOutLayersNames()
        except Exception as error:
            raise FaceBlurringError(
                "The SCRFD face detector could not be loaded."
            ) from error
        self._anchors = {}
        self._lock = Lock()

    def _anchor_centers(self, stride):
        key = (FACE_BLUR_INPUT_SIZE, stride)
        if key not in self._anchors:
            side = FACE_BLUR_INPUT_SIZE // stride
            centers = np.stack(
                np.mgrid[:side, :side][::-1],
                axis=-1,
            ).astype(np.float32)
            centers = (centers * stride).reshape((-1, 2))
            self._anchors[key] = np.repeat(centers, _ANCHORS, axis=0)
        return self._anchors[key]

    def detect(self, image):
        source_height, source_width = image.shape[:2]
        scale = min(
            FACE_BLUR_INPUT_SIZE / source_width,
            FACE_BLUR_INPUT_SIZE / source_height,
        )
        resized_width = max(1, int(round(source_width * scale)))
        resized_height = max(1, int(round(source_height * scale)))
        resized = cv2.resize(
            image,
            (resized_width, resized_height),
            interpolation=cv2.INTER_LINEAR,
        )
        detector_image = np.zeros(
            (FACE_BLUR_INPUT_SIZE, FACE_BLUR_INPUT_SIZE, 3),
            dtype=np.uint8,
        )
        detector_image[:resized_height, :resized_width] = resized
        blob = cv2.dnn.blobFromImage(
            detector_image,
            scalefactor=1.0 / 128.0,
            size=(FACE_BLUR_INPUT_SIZE, FACE_BLUR_INPUT_SIZE),
            mean=(127.5, 127.5, 127.5),
            swapRB=True,
        )
        try:
            self._net.setInput(blob)
            outputs = self._net.forward(self._output_names)
        except Exception as error:
            raise FaceBlurringError(
                "SCRFD face detection failed."
            ) from error

        detections = []
        for stride, scores_raw, boxes_raw, keypoints_raw in zip(
            _STRIDES,
            outputs[:3],
            outputs[3:6],
            outputs[6:9],
        ):
            scores = scores_raw.reshape(-1)
            selected = np.where(
                scores >= FACE_BLUR_CONFIDENCE_THRESHOLD
            )[0]
            if not selected.size:
                continue
            anchors = self._anchor_centers(stride)[selected]
            boxes = _distance_boxes(
                anchors,
                boxes_raw.reshape(-1, 4)[selected] * stride,
            ) / scale
            keypoints = _distance_keypoints(
                anchors,
                keypoints_raw.reshape(-1, 10)[selected] * stride,
            ) / scale
            for score, box, points in zip(
                scores[selected],
                boxes,
                keypoints,
            ):
                box[0::2] = np.clip(box[0::2], 0, source_width)
                box[1::2] = np.clip(box[1::2], 0, source_height)
                points[:, 0] = np.clip(points[:, 0], 0, source_width)
                points[:, 1] = np.clip(points[:, 1], 0, source_height)
                detections.append(
                    FaceDetection(
                        box=tuple(float(value) for value in box),
                        score=float(score),
                        keypoints=tuple(
                            (float(x), float(y)) for x, y in points
                        ),
                    )
                )
        return _nms(detections)

    def blur_and_encode(self, image):
        started = time.perf_counter()
        try:
            with self._lock:
                detections = self.detect(image)
                output = apply_elliptical_face_blur(image, detections)
                encoded, payload = cv2.imencode(
                    ".jpg",
                    output,
                    [cv2.IMWRITE_JPEG_QUALITY, FACE_BLUR_JPEG_QUALITY],
                )
            if not encoded or payload is None or payload.size == 0:
                raise FaceBlurringError(
                    "The face-blurred JPEG could not be encoded."
                )
        except FaceBlurringError:
            raise
        except Exception as error:
            raise FaceBlurringError(
                "Face blurring could not be completed."
            ) from error
        duration_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "%s",
            json.dumps(
                {
                    "event": "face_blurring_completed",
                    "faces": len(detections),
                    "duration_ms": round(duration_ms, 3),
                },
                separators=(",", ":"),
                sort_keys=True,
            ),
        )
        return FaceBlurResult(
            jpeg_bytes=payload.tobytes(),
            face_count=len(detections),
            duration_ms=duration_ms,
        )


_face_blurrer = None
_face_blurrer_lock = Lock()


def get_face_blurrer():
    global _face_blurrer
    if _face_blurrer is None:
        with _face_blurrer_lock:
            if _face_blurrer is None:
                _face_blurrer = ScrfdFaceBlurrer()
    return _face_blurrer


def blur_faces_for_persistence(image):
    return get_face_blurrer().blur_and_encode(image)
