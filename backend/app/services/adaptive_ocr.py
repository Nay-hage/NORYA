import logging
import math
import re
import time
import unicodedata
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher

import cv2
import numpy as np

from backend.app.core.config import (
    FRAME_OCR_CONFIDENCE_IMPROVEMENT,
    FRAME_OCR_MIN_CONFIDENCE,
    FRAME_OCR_STRONG_CHANGE_CONFIDENCE,
    OCR_CLAHE_CLIP_LIMIT,
    OCR_CLAHE_TILE_GRID_SIZE,
    OCR_DARK_LUMINANCE_THRESHOLD,
    OCR_DARK_UNDEREXPOSED_FRACTION,
    OCR_GAMMA_TARGET_LUMINANCE,
    OCR_LOW_CONTRAST_THRESHOLD,
)
from backend.app.services.image_quality import ImageQualityAssessment

logger = logging.getLogger(__name__)
arabic_pattern = re.compile(
    "[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]"
)


@dataclass(frozen=True)
class AdaptiveOCRTelemetry:
    technique: str
    attempted: bool
    enhanced_accepted: bool
    decision_reason: str
    duration_ms: float


def _replace_luminance(frame, transform):
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    luminance, channel_a, channel_b = cv2.split(lab)
    transformed = transform(luminance)
    return cv2.cvtColor(
        cv2.merge((transformed, channel_a, channel_b)),
        cv2.COLOR_LAB2BGR,
    )


def apply_adaptive_gamma(frame):
    """Brighten LAB luminance toward 105 with the validated gamma bound."""

    def transform(luminance):
        mean = max(float(luminance.mean()) / 255.0, 1.0 / 255.0)
        target = OCR_GAMMA_TARGET_LUMINANCE / 255.0
        gamma = float(np.clip(math.log(target) / math.log(mean), 0.55, 1.0))
        table = np.array(
            [((index / 255.0) ** gamma) * 255.0 for index in range(256)],
            dtype=np.uint8,
        )
        return cv2.LUT(luminance, table)

    return _replace_luminance(frame, transform)


def apply_luminance_clahe(frame):
    """Apply the validated mild CLAHE setting to luminance only."""

    clahe = cv2.createCLAHE(
        clipLimit=OCR_CLAHE_CLIP_LIMIT,
        tileGridSize=OCR_CLAHE_TILE_GRID_SIZE,
    )
    return _replace_luminance(frame, clahe.apply)


def choose_enhancement(quality):
    # The gates come directly from the frozen Phase 1 benchmark. Gamma takes
    # precedence so gamma and CLAHE are never combined by default.
    if (
        quality.luminance < OCR_DARK_LUMINANCE_THRESHOLD
        and quality.underexposed_fraction
        >= OCR_DARK_UNDEREXPOSED_FRACTION
    ):
        return "adaptive_gamma"

    if quality.contrast < OCR_LOW_CONTRAST_THRESHOLD:
        return "clahe"

    return "none"


def enhance_for_ocr(frame, technique):
    if technique == "adaptive_gamma":
        return apply_adaptive_gamma(frame)
    if technique == "clahe":
        return apply_luminance_clahe(frame)
    return None


def _normalize_text(value):
    return " ".join(
        unicodedata.normalize("NFKC", value or "").casefold().split()
    )


def _script(value):
    has_arabic = bool(arabic_pattern.search(value or ""))
    has_latin = any(
        character.isalpha() and not arabic_pattern.match(character)
        for character in value or ""
    )
    if has_arabic and has_latin:
        return "mixed"
    if has_arabic:
        return "arabic"
    if has_latin:
        return "latin"
    return "other"


def _plausible_text(value):
    normalized = _normalize_text(value)
    if not normalized or "\ufffd" in normalized:
        return False
    non_space = [character for character in normalized if not character.isspace()]
    meaningful = sum(character.isalnum() for character in non_space)
    return bool(meaningful and meaningful * 2 >= len(non_space))


def _box_bounds(box):
    if box is None or len(box) == 0:
        return None
    x_values = [float(point[0]) for point in box]
    y_values = [float(point[1]) for point in box]
    return min(x_values), min(y_values), max(x_values), max(y_values)


def _intersection_over_union(left, right):
    left_bounds = _box_bounds(left)
    right_bounds = _box_bounds(right)
    if left_bounds is None or right_bounds is None:
        return 0.0
    left_x1, left_y1, left_x2, left_y2 = left_bounds
    right_x1, right_y1, right_x2, right_y2 = right_bounds
    intersection = max(0.0, min(left_x2, right_x2) - max(left_x1, right_x1)) * max(
        0.0,
        min(left_y2, right_y2) - max(left_y1, right_y1),
    )
    left_area = max(0.0, left_x2 - left_x1) * max(0.0, left_y2 - left_y1)
    right_area = max(0.0, right_x2 - right_x1) * max(0.0, right_y2 - right_y1)
    union = left_area + right_area - intersection
    return intersection / union if union else 0.0


def _region_correspondence(original, enhanced):
    original_regions = tuple(original.get("_regions") or ())
    enhanced_regions = tuple(enhanced.get("_regions") or ())
    if not original_regions or not enhanced_regions:
        return 0.0
    matches = []
    for region in enhanced_regions:
        matches.append(
            max(
                _intersection_over_union(
                    region.get("box"),
                    candidate.get("box"),
                )
                for candidate in original_regions
            )
        )
    return sum(matches) / len(matches)


def select_ocr_candidate(original, enhanced):
    """Return (selected, enhanced_accepted, privacy-safe reason)."""

    if enhanced is None:
        return original, False, "enhanced_no_text"

    enhanced_text = enhanced.get("recognized_text") or ""
    if not _plausible_text(enhanced_text):
        return original, False, "enhanced_implausible"

    enhanced_confidence = float(enhanced.get("confidence") or 0.0)
    if original is None:
        # Confidence alone cannot prove that text newly appearing after image
        # manipulation is real. Without an original region to correlate, keep
        # the no-text result instead of risking a hallucinated observation.
        return None, False, "enhanced_only_text_unverified"

    original_text = original.get("recognized_text") or ""
    original_confidence = float(original.get("confidence") or 0.0)
    original_script = _script(original_text)
    enhanced_script = _script(enhanced_text)
    similarity = SequenceMatcher(
        None,
        _normalize_text(original_text),
        _normalize_text(enhanced_text),
    ).ratio()
    correspondence = _region_correspondence(original, enhanced)

    if original_script != enhanced_script:
        return original, False, "script_conflict"

    # Arabic and mixed-script results were the benchmark's observed
    # regression. Preserve the original unless the candidate is effectively
    # the same reading in the same regions and materially more confident.
    if original_script in {"arabic", "mixed"}:
        if similarity < 0.9 or correspondence < 0.5:
            return original, False, "protected_script_disagreement"
        if (
            enhanced_confidence
            >= original_confidence + FRAME_OCR_CONFIDENCE_IMPROVEMENT
        ):
            return enhanced, True, "protected_script_agreement"
        return original, False, "protected_original_preferred"

    if correspondence < 0.5:
        return original, False, "region_mismatch"

    if original_confidence >= FRAME_OCR_MIN_CONFIDENCE:
        if similarity < 0.9:
            return original, False, "reliable_original_disagreement"
        if (
            enhanced_confidence
            >= original_confidence + FRAME_OCR_CONFIDENCE_IMPROVEMENT
        ):
            return enhanced, True, "consistent_confidence_improvement"
        return original, False, "reliable_original_preferred"

    if (
        enhanced_confidence >= FRAME_OCR_STRONG_CHANGE_CONFIDENCE
        and enhanced_confidence
        >= original_confidence + FRAME_OCR_CONFIDENCE_IMPROVEMENT
        and similarity >= 0.5
    ):
        return enhanced, True, "weak_original_recovered"

    return original, False, "insufficient_candidate_evidence"


def run_adaptive_ocr(frame, quality, extractor):
    """Run original OCR plus at most one temporary enhanced candidate."""

    started = time.perf_counter()
    try:
        original = extractor(frame)
    except Exception:
        logger.exception("Original OCR failed before adaptive preprocessing")
        return None, AdaptiveOCRTelemetry(
            technique="none",
            attempted=False,
            enhanced_accepted=False,
            decision_reason="original_ocr_error",
            duration_ms=(time.perf_counter() - started) * 1000.0,
        )
    technique = choose_enhancement(quality)
    if technique == "none":
        return original, AdaptiveOCRTelemetry(
            technique="none",
            attempted=False,
            enhanced_accepted=False,
            decision_reason="quality_gate_not_met",
            duration_ms=(time.perf_counter() - started) * 1000.0,
        )

    enhanced_frame = None
    try:
        enhanced_frame = enhance_for_ocr(frame, technique)
        enhanced = extractor(enhanced_frame)
        selected, accepted, reason = select_ocr_candidate(original, enhanced)
    except Exception:
        logger.exception(
            "Adaptive OCR candidate failed technique=%s",
            technique,
        )
        selected, accepted, reason = original, False, "candidate_error"
    finally:
        del enhanced_frame

    return selected, AdaptiveOCRTelemetry(
        technique=technique,
        attempted=True,
        enhanced_accepted=accepted,
        decision_reason=reason,
        duration_ms=(time.perf_counter() - started) * 1000.0,
    )


def telemetry_payload(quality, telemetry, *, rejected_reason=None):
    payload = {
        "event": "adaptive_ocr_preprocessing",
        "quality": {
            key: round(float(value), 4)
            for key, value in asdict(quality).items()
        },
        "technique": telemetry.technique,
        "attempted": telemetry.attempted,
        "enhanced_accepted": telemetry.enhanced_accepted,
        "decision_reason": telemetry.decision_reason,
        "duration_ms": round(telemetry.duration_ms, 3),
        "rejection_reason": rejected_reason,
    }
    return payload
