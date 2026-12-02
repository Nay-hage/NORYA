from dataclasses import dataclass

import cv2
import numpy as np

from backend.app.core.config import (
    BLUR_THRESHOLD,
    CAPTURED_FRAMES,
    FOCUS_DENSE_STRUCTURE_FRACTION,
    FOCUS_EVALUATION_MAX_DIMENSION,
    FOCUS_LOW_TEXTURE_MAX_STRUCTURE_FRACTION,
    FOCUS_LOW_TEXTURE_MIN_RATIO,
    FOCUS_LOW_TEXTURE_MIN_STRUCTURAL_GRADIENT,
    FOCUS_LOW_TEXTURE_MIN_STRUCTURE_FRACTION,
    FOCUS_NORMALIZED_LAPLACIAN_THRESHOLD,
    FOCUS_STRUCTURED_MAX_STRUCTURE_FRACTION,
    FOCUS_STRUCTURED_MIN_NORMALIZED_LAPLACIAN,
    FOCUS_STRUCTURED_MIN_RATIO,
    FOCUS_STRUCTURED_MIN_STRUCTURAL_GRADIENT,
    FOCUS_STRUCTURED_MIN_STRUCTURE_FRACTION,
)

CAPTURED_FRAMES.mkdir(exist_ok=True)


@dataclass(frozen=True)
class ImageQualityAssessment:
    """Measurements from the original image only.

    The exposure cutoffs match the frozen Phase 1 benchmark. Gradient
    magnitude complements (but does not replace) Laplacian variance.
    """

    laplacian_variance: float
    luminance: float
    contrast: float
    underexposed_fraction: float
    overexposed_fraction: float
    gradient_magnitude: float
    noise_residual: float = 0.0


@dataclass(frozen=True)
class FocusAssessment:
    """Scale-normalized focus evidence without retaining image content."""

    accepted: bool
    decision_reason: str
    evaluated_width: int
    evaluated_height: int
    normalized_laplacian_variance: float
    structural_gradient: float
    gradient_magnitude: float
    structure_fraction: float
    focus_ratio: float
    stability_laplacian_variance: float | None = None


def decode_image(image_bytes):
    image_array = np.frombuffer(image_bytes, dtype=np.uint8)
    return cv2.imdecode(image_array, cv2.IMREAD_COLOR)


def to_grayscale(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def sharpness_score(grayscale):
    return float(cv2.Laplacian(grayscale, cv2.CV_64F).var())


def compression_blockiness_score(grayscale, block_size=8):
    """Return boundary discontinuity relative to ordinary pixel changes.

    Values around 1 mean that codec block boundaries are no stronger than
    neighboring transitions. Higher values indicate increasingly visible
    blocking. This is diagnostic only and never changes frame selection.
    """

    if block_size < 2:
        raise ValueError("Block size must be at least 2")

    image = grayscale.astype(np.float32)
    height, width = image.shape[:2]
    if height <= block_size or width <= block_size:
        return 0.0

    vertical = np.abs(image[:, 1:] - image[:, :-1])
    horizontal = np.abs(image[1:, :] - image[:-1, :])
    vertical_boundaries = np.arange(block_size - 1, width - 1, block_size)
    horizontal_boundaries = np.arange(block_size - 1, height - 1, block_size)
    boundary_values = np.concatenate(
        (
            vertical[:, vertical_boundaries].reshape(-1),
            horizontal[horizontal_boundaries, :].reshape(-1),
        )
    )

    vertical_mask = np.ones(vertical.shape[1], dtype=bool)
    horizontal_mask = np.ones(horizontal.shape[0], dtype=bool)
    vertical_mask[vertical_boundaries] = False
    horizontal_mask[horizontal_boundaries] = False
    interior_values = np.concatenate(
        (
            vertical[:, vertical_mask].reshape(-1),
            horizontal[horizontal_mask, :].reshape(-1),
        )
    )

    interior_mean = float(interior_values.mean())
    boundary_mean = float(boundary_values.mean())
    if interior_mean < 1e-6:
        return boundary_mean
    return boundary_mean / interior_mean


def assess_image_quality(grayscale, laplacian_variance=None):
    horizontal = cv2.Sobel(grayscale, cv2.CV_32F, 1, 0, ksize=3)
    vertical = cv2.Sobel(grayscale, cv2.CV_32F, 0, 1, ksize=3)
    gradient = cv2.magnitude(horizontal, vertical)
    median = cv2.medianBlur(grayscale, 3)
    residual = grayscale.astype(np.float32) - median.astype(np.float32)

    return ImageQualityAssessment(
        laplacian_variance=(
            sharpness_score(grayscale)
            if laplacian_variance is None
            else float(laplacian_variance)
        ),
        luminance=float(grayscale.mean()),
        contrast=float(grayscale.std()),
        underexposed_fraction=float(np.mean(grayscale < 40)),
        overexposed_fraction=float(np.mean(grayscale > 235)),
        gradient_magnitude=float(gradient.mean()),
        noise_residual=float(residual.std()),
    )


def _focus_evaluation_frame(grayscale):
    height, width = grayscale.shape[:2]
    longest_edge = max(height, width)
    if longest_edge <= FOCUS_EVALUATION_MAX_DIMENSION:
        return grayscale

    scale = FOCUS_EVALUATION_MAX_DIMENSION / longest_edge
    return cv2.resize(
        grayscale,
        (
            max(1, round(width * scale)),
            max(1, round(height * scale)),
        ),
        interpolation=cv2.INTER_AREA,
    )


def _focus_decision(
    *,
    normalized_laplacian,
    structural_gradient,
    structure_fraction,
    focus_ratio,
    stability_laplacian=None,
):
    """Classify bounded focus measurements without image-content evidence."""

    if normalized_laplacian >= FOCUS_NORMALIZED_LAPLACIAN_THRESHOLD:
        if (
            stability_laplacian is not None
            and stability_laplacian
            < FOCUS_NORMALIZED_LAPLACIAN_THRESHOLD
        ):
            return False, "dense_high_frequency_instability"
        return True, "normalized_raw_laplacian"

    if (
        FOCUS_LOW_TEXTURE_MIN_STRUCTURE_FRACTION
        <= structure_fraction
        <= FOCUS_LOW_TEXTURE_MAX_STRUCTURE_FRACTION
        and structural_gradient
        >= FOCUS_LOW_TEXTURE_MIN_STRUCTURAL_GRADIENT
        and focus_ratio >= FOCUS_LOW_TEXTURE_MIN_RATIO
    ):
        return True, "focused_low_texture"

    if (
        normalized_laplacian
        >= FOCUS_STRUCTURED_MIN_NORMALIZED_LAPLACIAN
        and structural_gradient
        >= FOCUS_STRUCTURED_MIN_STRUCTURAL_GRADIENT
        and focus_ratio >= FOCUS_STRUCTURED_MIN_RATIO
        and FOCUS_STRUCTURED_MIN_STRUCTURE_FRACTION
        <= structure_fraction
        < FOCUS_STRUCTURED_MAX_STRUCTURE_FRACTION
    ):
        return True, "focused_structured_scene"

    if structure_fraction < FOCUS_LOW_TEXTURE_MIN_STRUCTURE_FRACTION:
        return False, "insufficient_structure"
    return False, "optical_or_motion_blur"


def assess_focus(grayscale):
    """Distinguish focused low-texture scenes from genuine blur.

    A fixed evaluation scale removes the resolution dependence of Laplacian
    variance. Unsmoothed normalized Laplacian variance is the primary signal.
    A low-texture exception is allowed only when the limited structure that is
    present has crisp transitions. A separate multi-signal path admits
    structured scenes just below the global threshold. Smoothing is reserved
    for a secondary veto on dense high-frequency scenes that may contain
    motion or codec noise.
    """

    evaluated = _focus_evaluation_frame(grayscale)
    laplacian = cv2.Laplacian(evaluated, cv2.CV_32F)
    horizontal = cv2.Sobel(evaluated, cv2.CV_32F, 1, 0, ksize=3)
    vertical = cv2.Sobel(evaluated, cv2.CV_32F, 0, 1, ksize=3)
    gradient = cv2.magnitude(horizontal, vertical)

    laplacian_variance = float(laplacian.var())
    gradient_magnitude = float(gradient.mean())
    structure_fraction = float(np.mean(gradient >= 12.0))
    top_count = min(
        gradient.size,
        max(64, round(gradient.size * 0.01)),
    )
    flattened_gradient = gradient.reshape(-1)
    structural_gradient = float(
        np.partition(flattened_gradient, -top_count)[-top_count:].mean()
    )
    focus_ratio = laplacian_variance / max(gradient_magnitude, 0.001)

    stability_laplacian_variance = None
    if laplacian_variance >= FOCUS_NORMALIZED_LAPLACIAN_THRESHOLD:
        # Dense high-frequency scenes can retain a high raw Laplacian score
        # during directional motion or codec noise. Only this narrow class
        # receives a secondary stability check; ordinary focus measurement
        # remains unsmoothed.
        if structure_fraction >= FOCUS_DENSE_STRUCTURE_FRACTION:
            stability_frame = cv2.GaussianBlur(evaluated, (3, 3), 0.55)
            stability_laplacian_variance = float(
                cv2.Laplacian(stability_frame, cv2.CV_32F).var()
            )
    accepted, decision_reason = _focus_decision(
        normalized_laplacian=laplacian_variance,
        structural_gradient=structural_gradient,
        structure_fraction=structure_fraction,
        focus_ratio=focus_ratio,
        stability_laplacian=stability_laplacian_variance,
    )

    height, width = evaluated.shape[:2]
    return FocusAssessment(
        accepted=accepted,
        decision_reason=decision_reason,
        evaluated_width=int(width),
        evaluated_height=int(height),
        normalized_laplacian_variance=laplacian_variance,
        structural_gradient=structural_gradient,
        gradient_magnitude=gradient_magnitude,
        structure_fraction=structure_fraction,
        focus_ratio=focus_ratio,
        stability_laplacian_variance=stability_laplacian_variance,
    )


def is_blurry(grayscale, score=None):
    value = sharpness_score(grayscale) if score is None else float(score)
    return value < BLUR_THRESHOLD


def perceptual_hash(grayscale):
    resized = cv2.resize(
        grayscale,
        (32, 32),
        interpolation=cv2.INTER_AREA,
    ).astype(np.float32)
    frequencies = cv2.dct(resized)[:8, :8].reshape(-1)[1:]
    return frequencies > np.median(frequencies)


def perceptual_hash_distance(left, right):
    return int(np.count_nonzero(left != right))
