import re
from dataclasses import dataclass
from datetime import datetime

import cv2
import numpy as np

from backend.app.core.config import (
    BLUR_THRESHOLD,
    COMPARE_SIZE,
    VISION_CONTEXT_SAFE_MAX_IMAGES,
)
from backend.app.services.vision_language import VisionImage


_LATEST_QUESTION_PATTERNS = {
    "en": re.compile(
        r"\b(?:last|latest|newest|most\s+recent)\b",
        re.IGNORECASE,
    ),
    "fr": re.compile(
        r"\b(?:dernier|derniere|dernière|"
        r"plus\s+r[ée]cent(?:e|es|s)?)\b",
        re.IGNORECASE,
    ),
    "ar": re.compile(
        r"(?:(?:ال)?(?:أحدث|احدث)|(?:آخر|اخر)(?:\s+(?:مرة|مره))?)"
    ),
}
_STRONG_HASH_DISTANCE = 3
_STRONG_HISTOGRAM_CORRELATION = 0.90
_STRONG_MEAN_PIXEL_DIFFERENCE = 18.0
_SUPPORTED_HASH_DISTANCE = 8
_SUPPORTED_HISTOGRAM_CORRELATION = 0.75
_SUPPORTED_MEAN_PIXEL_DIFFERENCE = 35.0
_MINIMUM_LABEL_JACCARD = 0.75


@dataclass(frozen=True)
class ImageCandidate:
    image: VisionImage
    similarity: float


@dataclass(frozen=True)
class _ImageFeatures:
    resized: np.ndarray
    average_hash: np.ndarray
    histogram: np.ndarray
    sharpness: float


def _extract_features(image):
    encoded = np.frombuffer(image.content, dtype=np.uint8)
    grayscale = cv2.imdecode(encoded, cv2.IMREAD_GRAYSCALE)

    if grayscale is None:
        return None

    resized = cv2.resize(grayscale, COMPARE_SIZE, interpolation=cv2.INTER_AREA)
    hash_image = cv2.resize(
        grayscale,
        (8, 8),
        interpolation=cv2.INTER_AREA,
    )
    histogram = cv2.calcHist([grayscale], [0], None, [64], [0, 256])
    histogram = cv2.normalize(histogram, None).flatten()
    return _ImageFeatures(
        resized=resized,
        average_hash=(hash_image > hash_image.mean()).reshape(-1),
        histogram=histogram,
        sharpness=float(cv2.Laplacian(grayscale, cv2.CV_64F).var()),
    )


def _labels(image):
    return {
        detection.label.strip().casefold()
        for detection in image.detections
        if detection.label.strip()
    }


def _ocr_text(image):
    return {
        " ".join(result.recognized_text.casefold().split())
        for result in image.ocr_results
        if result.recognized_text.strip()
    }


def _jaccard(left, right):
    if not left and not right:
        return 1.0

    if not left or not right:
        return 0.0

    return len(left & right) / len(left | right)


def _same_scene(left, right, features):
    left_features = features.get(left.image.frame_id)
    right_features = features.get(right.image.frame_id)

    if left_features is None or right_features is None:
        return False

    left_ocr = _ocr_text(left.image)
    right_ocr = _ocr_text(right.image)

    # Different visible text may represent materially different evidence even when
    # the surrounding scene looks similar.
    if left_ocr != right_ocr and (left_ocr or right_ocr):
        return False

    hash_distance = int(
        np.count_nonzero(
            left_features.average_hash != right_features.average_hash
        )
    )
    histogram_correlation = float(
        cv2.compareHist(
            left_features.histogram,
            right_features.histogram,
            cv2.HISTCMP_CORREL,
        )
    )
    mean_pixel_difference = float(
        np.mean(cv2.absdiff(left_features.resized, right_features.resized))
    )

    very_strong_visual_match = (
        hash_distance <= _STRONG_HASH_DISTANCE
        and histogram_correlation >= _STRONG_HISTOGRAM_CORRELATION
        and mean_pixel_difference <= _STRONG_MEAN_PIXEL_DIFFERENCE
    )
    metadata_supported_visual_match = (
        hash_distance <= _SUPPORTED_HASH_DISTANCE
        and histogram_correlation >= _SUPPORTED_HISTOGRAM_CORRELATION
        and mean_pixel_difference <= _SUPPORTED_MEAN_PIXEL_DIFFERENCE
        and _jaccard(_labels(left.image), _labels(right.image))
        >= _MINIMUM_LABEL_JACCARD
    )
    return very_strong_visual_match or metadata_supported_visual_match


def _timestamp_value(candidate):
    try:
        return datetime.fromisoformat(
            candidate.image.timestamp.replace("Z", "+00:00")
        ).timestamp()
    except (TypeError, ValueError):
        return float("-inf")


def _metadata_strength(candidate):
    detection_strength = sum(
        detection.confidence if detection.confidence is not None else 0.5
        for detection in candidate.image.detections
    )
    ocr_strength = sum(
        result.confidence if result.confidence is not None else 0.5
        for result in candidate.image.ocr_results
    )
    return detection_strength + ocr_strength


def _representative(group, features):
    non_blurry = [
        candidate
        for candidate in group
        if features.get(candidate.image.frame_id) is not None
        and features[candidate.image.frame_id].sharpness >= BLUR_THRESHOLD
    ]
    pool = non_blurry or group
    return max(
        pool,
        key=lambda candidate: (
            _timestamp_value(candidate),
            _metadata_strength(candidate),
            candidate.similarity,
            candidate.image.frame_id,
        ),
    )


def _asks_for_latest(question, language):
    pattern = _LATEST_QUESTION_PATTERNS.get(language)
    return bool(pattern and pattern.search(question))


def select_image_candidates(question, language, candidates, *, max_images):
    if not candidates or max_images <= 0:
        return []

    features = {
        candidate.image.frame_id: _extract_features(candidate.image)
        for candidate in candidates
    }
    groups = []

    # Complete-link grouping avoids chaining two different scenes through one
    # borderline intermediate match.
    for candidate in candidates:
        for group in groups:
            if all(_same_scene(candidate, member, features) for member in group):
                group.append(candidate)
                break
        else:
            groups.append([candidate])

    representatives = [
        _representative(group, features)
        for group in groups
    ]
    safe_limit = min(int(max_images), VISION_CONTEXT_SAFE_MAX_IMAGES)

    if len(representatives) <= safe_limit:
        return representatives

    selected = representatives[:safe_limit]

    if _asks_for_latest(question, language):
        newest_retrieved = max(representatives, key=_timestamp_value)

        if newest_retrieved not in selected:
            selected[-1] = newest_retrieved

    selected_ids = {candidate.image.frame_id for candidate in selected}
    return [
        candidate
        for candidate in representatives
        if candidate.image.frame_id in selected_ids
    ]
