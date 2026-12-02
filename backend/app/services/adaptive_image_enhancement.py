"""Conservative, analysis-only enhancement for difficult camera frames.

The original frame remains the source for YOLO, duplicate detection, live Qwen
evidence, and persistent JPEG storage.  This module may produce a temporary OCR
analysis view and may recover a frame rejected by the legacy one-dimensional
blur threshold when multiple measurements show that useful structure remains.
"""

from dataclasses import dataclass
from time import perf_counter

import cv2
import numpy as np

from backend.app.core.config import (
    BLUR_THRESHOLD,
    IMAGE_ENHANCEMENT_DARK_FRACTION,
    IMAGE_ENHANCEMENT_DARK_LUMINANCE,
    IMAGE_ENHANCEMENT_HIGH_NOISE,
    IMAGE_ENHANCEMENT_LOW_CONTRAST,
    IMAGE_ENHANCEMENT_MILD_BLUR_SHARPNESS,
    IMAGE_ENHANCEMENT_MIN_RECOVERABLE_SHARPNESS,
    IMAGE_ENHANCEMENT_MIN_STRUCTURE_GRADIENT,
    OCR_CLAHE_CLIP_LIMIT,
    OCR_CLAHE_TILE_GRID_SIZE,
    OCR_GAMMA_TARGET_LUMINANCE,
)
from backend.app.services.image_quality import (
    ImageQualityAssessment,
    assess_image_quality,
    to_grayscale,
)


@dataclass(frozen=True)
class AdaptiveEnhancementResult:
    analysis_frame: np.ndarray
    technique: str
    attempted: bool
    quality_recovered: bool
    decision_reason: str
    duration_ms: float
    enhanced_quality: ImageQualityAssessment | None = None


def _replace_luminance(frame, transform):
    lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    luminance, channel_a, channel_b = cv2.split(lab)
    adjusted = transform(luminance)
    return cv2.cvtColor(
        cv2.merge((adjusted, channel_a, channel_b)),
        cv2.COLOR_LAB2BGR,
    )


def apply_adaptive_gamma(frame, target_luminance=OCR_GAMMA_TARGET_LUMINANCE):
    def transform(luminance):
        mean = max(float(luminance.mean()), 1.0)
        gamma = float(
            np.clip(
                np.log(max(target_luminance, 1.0) / 255.0)
                / np.log(mean / 255.0),
                0.55,
                1.0,
            )
        )
        table = np.array(
            [((value / 255.0) ** gamma) * 255.0 for value in range(256)],
            dtype=np.uint8,
        )
        return cv2.LUT(luminance, table)

    return _replace_luminance(frame, transform)


def apply_luminance_clahe(frame):
    clahe = cv2.createCLAHE(
        clipLimit=OCR_CLAHE_CLIP_LIMIT,
        tileGridSize=OCR_CLAHE_TILE_GRID_SIZE,
    )
    return _replace_luminance(frame, clahe.apply)


def apply_selective_denoising(frame):
    return cv2.bilateralFilter(frame, d=5, sigmaColor=30, sigmaSpace=30)


def _has_recoverable_structure(quality):
    return (
        quality.laplacian_variance
        >= IMAGE_ENHANCEMENT_MIN_RECOVERABLE_SHARPNESS
        and quality.gradient_magnitude
        >= IMAGE_ENHANCEMENT_MIN_STRUCTURE_GRADIENT
    )


def _choose_technique(quality):
    if quality.noise_residual >= IMAGE_ENHANCEMENT_HIGH_NOISE:
        return "bilateral_denoise"
    if (
        quality.luminance <= IMAGE_ENHANCEMENT_DARK_LUMINANCE
        and quality.underexposed_fraction >= IMAGE_ENHANCEMENT_DARK_FRACTION
    ):
        return "adaptive_gamma"
    if quality.contrast <= IMAGE_ENHANCEMENT_LOW_CONTRAST:
        return "luminance_clahe"
    return "none"


def _enhancement_is_bounded(technique, original, enhanced):
    if technique == "bilateral_denoise":
        return (
            enhanced.noise_residual <= original.noise_residual * 0.85
            and enhanced.contrast >= original.contrast * 0.80
            and enhanced.gradient_magnitude >= original.gradient_magnitude * 0.65
        )
    if technique == "adaptive_gamma":
        return (
            enhanced.luminance > original.luminance
            and enhanced.contrast >= original.contrast
            and enhanced.noise_residual <= max(original.noise_residual * 2.0, 3.0)
        )
    if technique == "luminance_clahe":
        return (
            enhanced.contrast >= original.contrast * 1.10
            and enhanced.noise_residual <= max(original.noise_residual * 2.0, 3.0)
        )
    return True


def prepare_analysis_frame(
    frame,
    quality,
    *,
    failed_blur_gate,
    allow_blur_recovery=True,
):
    """Return a temporary OCR view and a multi-metric quality decision."""

    started = perf_counter()
    recoverable = _has_recoverable_structure(quality)
    technique = _choose_technique(quality)

    if failed_blur_gate and not allow_blur_recovery:
        return AdaptiveEnhancementResult(
            analysis_frame=frame,
            technique="none",
            attempted=False,
            quality_recovered=False,
            decision_reason="dense_motion_guard",
            duration_ms=(perf_counter() - started) * 1000.0,
        )

    # Exposure/contrast recovery is only allowed to rescue a frame that the
    # legacy gate would otherwise discard.  Accepted frames keep their proven
    # OCR input, avoiding regressions on naturally dark multilingual text.
    if not failed_blur_gate and technique in {
        "adaptive_gamma",
        "luminance_clahe",
    }:
        technique = "none"

    if failed_blur_gate and not recoverable:
        return AdaptiveEnhancementResult(
            analysis_frame=frame,
            technique="none",
            attempted=False,
            quality_recovered=False,
            decision_reason="insufficient_original_structure",
            duration_ms=(perf_counter() - started) * 1000.0,
        )

    if failed_blur_gate and quality.laplacian_variance >= (
        IMAGE_ENHANCEMENT_MILD_BLUR_SHARPNESS
    ):
        return AdaptiveEnhancementResult(
            analysis_frame=frame,
            technique="none",
            attempted=False,
            quality_recovered=True,
            decision_reason="recoverable_mild_blur",
            duration_ms=(perf_counter() - started) * 1000.0,
        )

    if technique == "none":
        return AdaptiveEnhancementResult(
            analysis_frame=frame,
            technique="none",
            attempted=False,
            quality_recovered=not failed_blur_gate,
            decision_reason=(
                "unrecoverable_blur" if failed_blur_gate else "original_unchanged"
            ),
            duration_ms=(perf_counter() - started) * 1000.0,
        )

    if technique == "adaptive_gamma":
        enhanced = apply_adaptive_gamma(frame)
    elif technique == "luminance_clahe":
        enhanced = apply_luminance_clahe(frame)
    else:
        enhanced = apply_selective_denoising(frame)

    enhanced_quality = assess_image_quality(to_grayscale(enhanced))
    bounded = _enhancement_is_bounded(technique, quality, enhanced_quality)
    quality_recovered = (not failed_blur_gate or recoverable) and bounded

    return AdaptiveEnhancementResult(
        analysis_frame=enhanced if bounded else frame,
        technique=technique,
        attempted=True,
        quality_recovered=quality_recovered,
        decision_reason=(
            "bounded_enhancement_accepted"
            if bounded
            else "enhancement_quality_guard_rejected"
        ),
        duration_ms=(perf_counter() - started) * 1000.0,
        enhanced_quality=enhanced_quality,
    )


def telemetry_payload(original, result):
    """Return operational metrics only; never pixels, OCR, or identifiers."""

    enhanced = result.enhanced_quality
    return {
        "event": "adaptive_image_enhancement",
        "technique": result.technique,
        "attempted": result.attempted,
        "quality_recovered": result.quality_recovered,
        "decision_reason": result.decision_reason,
        "duration_ms": round(result.duration_ms, 3),
        "original": {
            "luminance": round(original.luminance, 3),
            "contrast": round(original.contrast, 3),
            "sharpness": round(original.laplacian_variance, 3),
            "noise_residual": round(original.noise_residual, 3),
        },
        "enhanced": (
            {
                "luminance": round(enhanced.luminance, 3),
                "contrast": round(enhanced.contrast, 3),
                "sharpness": round(enhanced.laplacian_variance, 3),
                "noise_residual": round(enhanced.noise_residual, 3),
            }
            if enhanced is not None
            else None
        ),
    }
