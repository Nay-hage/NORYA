import json
import unittest
from unittest.mock import MagicMock, Mock, patch

import cv2
import numpy as np

from backend.app.services import adaptive_image_enhancement, frame_processing
from backend.app.services.image_quality import (
    FocusAssessment,
    ImageQualityAssessment,
)


def quality(
    *,
    sharpness=200.0,
    luminance=120.0,
    contrast=45.0,
    underexposed=0.01,
    gradient=35.0,
    noise=2.0,
):
    return ImageQualityAssessment(
        laplacian_variance=sharpness,
        luminance=luminance,
        contrast=contrast,
        underexposed_fraction=underexposed,
        overexposed_fraction=0.0,
        gradient_magnitude=gradient,
        noise_residual=noise,
    )


class AdaptiveImageEnhancementTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.full((120, 160, 3), 110, dtype=np.uint8)

    def test_good_frame_is_returned_unchanged(self):
        result = adaptive_image_enhancement.prepare_analysis_frame(
            self.frame,
            quality(),
            failed_blur_gate=False,
        )

        self.assertIs(result.analysis_frame, self.frame)
        self.assertFalse(result.attempted)
        self.assertTrue(result.quality_recovered)
        self.assertEqual(result.technique, "none")

    def test_mild_blur_is_recovered_without_artificial_sharpening(self):
        result = adaptive_image_enhancement.prepare_analysis_frame(
            self.frame,
            quality(sharpness=96.0, gradient=31.0),
            failed_blur_gate=True,
        )

        self.assertIs(result.analysis_frame, self.frame)
        self.assertTrue(result.quality_recovered)
        self.assertEqual(result.decision_reason, "recoverable_mild_blur")

    def test_severe_blur_is_not_recovered(self):
        result = adaptive_image_enhancement.prepare_analysis_frame(
            self.frame,
            quality(sharpness=2.0, gradient=15.0),
            failed_blur_gate=True,
        )

        self.assertFalse(result.quality_recovered)
        self.assertEqual(result.decision_reason, "insufficient_original_structure")

    def test_dark_recoverable_frame_uses_gamma_without_mutating_original(self):
        frame = np.full((120, 160, 3), 35, dtype=np.uint8)
        frame[:, 80:] = 60
        original = frame.copy()

        result = adaptive_image_enhancement.prepare_analysis_frame(
            frame,
            quality(
                sharpness=23.0,
                luminance=40.0,
                contrast=16.0,
                underexposed=0.55,
                gradient=14.0,
                noise=1.1,
            ),
            failed_blur_gate=True,
        )

        np.testing.assert_array_equal(frame, original)
        self.assertTrue(result.quality_recovered)
        self.assertEqual(result.technique, "adaptive_gamma")
        self.assertGreater(result.analysis_frame.mean(), frame.mean())

    def test_low_contrast_recoverable_frame_uses_luminance_clahe(self):
        frame = np.full((120, 160, 3), 115, dtype=np.uint8)
        frame[:, 80:] = 135
        original_quality = quality(
            sharpness=19.0,
            contrast=17.0,
            gradient=12.0,
            noise=1.0,
        )
        enhanced_quality = quality(
            sharpness=75.0,
            contrast=25.0,
            gradient=18.0,
            noise=1.8,
        )

        with patch.object(
            adaptive_image_enhancement,
            "assess_image_quality",
            return_value=enhanced_quality,
        ):
            result = adaptive_image_enhancement.prepare_analysis_frame(
                frame,
                original_quality,
                failed_blur_gate=True,
            )

        self.assertTrue(result.quality_recovered)
        self.assertEqual(result.technique, "luminance_clahe")
        self.assertIsNot(result.analysis_frame, frame)

    def test_high_noise_uses_bounded_bilateral_filter(self):
        rng = np.random.default_rng(7)
        base = np.full((120, 160, 3), 120, dtype=np.int16)
        noise = rng.normal(0, 20, base.shape)
        frame = np.clip(base + noise, 0, 255).astype(np.uint8)

        result = adaptive_image_enhancement.prepare_analysis_frame(
            frame,
            quality(noise=18.0, gradient=40.0),
            failed_blur_gate=False,
        )

        self.assertTrue(result.attempted)
        self.assertEqual(result.technique, "bilateral_denoise")
        self.assertIsNotNone(result.enhanced_quality)

    def test_accepted_low_contrast_frame_is_not_changed(self):
        result = adaptive_image_enhancement.prepare_analysis_frame(
            self.frame,
            quality(contrast=17.0, gradient=20.0),
            failed_blur_gate=False,
        )

        self.assertIs(result.analysis_frame, self.frame)
        self.assertFalse(result.attempted)
        self.assertEqual(result.technique, "none")

    def test_telemetry_contains_no_image_or_text_content(self):
        result = adaptive_image_enhancement.prepare_analysis_frame(
            self.frame,
            quality(),
            failed_blur_gate=False,
        )
        payload = adaptive_image_enhancement.telemetry_payload(quality(), result)
        serialized = json.dumps(payload)

        self.assertNotIn("question", serialized)
        self.assertNotIn("recognized_text", serialized)
        self.assertNotIn("image_bytes", serialized)


class FrameProcessingEnhancementIntegrationTests(unittest.TestCase):
    @staticmethod
    def _structured_focus_assessment():
        return FocusAssessment(
            accepted=True,
            decision_reason="focused_structured_scene",
            evaluated_width=1280,
            evaluated_height=720,
            normalized_laplacian_variance=99.636,
            structural_gradient=309.365,
            gradient_magnitude=22.805,
            structure_fraction=0.360,
            focus_ratio=4.369,
        )

    @staticmethod
    def _focused_low_texture_frame(width=1920, height=1080):
        frame = np.full((height, width, 3), 128, dtype=np.uint8)
        thickness = max(2, width // 500)
        cv2.rectangle(
            frame,
            (width // 8, height // 5),
            (width * 7 // 8, height * 4 // 5),
            (165, 165, 165),
            thickness,
        )
        cv2.line(
            frame,
            (width // 5, height * 3 // 4),
            (width * 4 // 5, height // 4),
            (90, 90, 90),
            thickness,
        )
        return frame

    def test_focused_low_texture_frame_reaches_selection_without_model_evidence(self):
        frame = self._focused_low_texture_frame()
        encoded, image = cv2.imencode(".jpg", frame)
        self.assertTrue(encoded)
        selection_key = "focused-low-texture-regression"

        try:
            with (
                patch.object(
                    frame_processing,
                    "detect_object_details",
                    return_value=[],
                ),
                patch.object(
                    frame_processing,
                    "extract_text_details",
                    return_value=None,
                ),
            ):
                result = frame_processing.process_frame(
                    image.tobytes(),
                    include_metadata=True,
                    selection_key=selection_key,
                    persist=False,
                )

            self.assertTrue(result["quality_accepted"])
            self.assertTrue(result["persistence_disabled"])
            self.assertEqual(result["selection_reason"], "first_observation")
            self.assertEqual(
                result["diagnostics"]["quality"]["decision"],
                "focused_low_texture",
            )
        finally:
            frame_processing.frame_selector.clear(selection_key)

    def test_structured_focus_needs_no_model_evidence_and_keeps_duplicates(self):
        frame = np.full((720, 1280, 3), 128, dtype=np.uint8)
        grayscale = np.full((720, 1280), 128, dtype=np.uint8)
        selection_key = "focused-structured-scene-regression"

        try:
            with (
                patch.object(frame_processing, "decode_image", return_value=frame),
                patch.object(
                    frame_processing,
                    "to_grayscale",
                    return_value=grayscale,
                ),
                patch.object(
                    frame_processing,
                    "assess_focus",
                    return_value=self._structured_focus_assessment(),
                ),
                patch.object(
                    frame_processing,
                    "sharpness_score",
                    return_value=45.481,
                ),
                patch.object(
                    frame_processing,
                    "perceptual_hash",
                    return_value=np.zeros(64, dtype=bool),
                ),
                patch.object(
                    frame_processing,
                    "detect_object_details",
                    return_value=[],
                ) as yolo,
                patch.object(
                    frame_processing,
                    "extract_text_details",
                    return_value=None,
                ) as ocr,
            ):
                first = frame_processing.process_frame(
                    b"structured-room-jpeg",
                    include_metadata=True,
                    selection_key=selection_key,
                    persist=False,
                )
                duplicate = frame_processing.process_frame(
                    b"structured-room-jpeg",
                    include_metadata=True,
                    selection_key=selection_key,
                    persist=False,
                )

            self.assertTrue(first["quality_accepted"])
            self.assertTrue(first["persistence_disabled"])
            self.assertEqual(
                first["diagnostics"]["quality"]["decision"],
                "focused_structured_scene",
            )
            self.assertEqual(first["object_detections"], [])
            self.assertEqual(first["ocr_results"], [])
            self.assertEqual(duplicate["selection_reason"], "exact_duplicate")
            self.assertFalse(duplicate["saved"])
            self.assertEqual(yolo.call_count, 2)
            self.assertEqual(ocr.call_count, 1)
        finally:
            frame_processing.frame_selector.clear(selection_key)

    def test_motion_blur_without_model_evidence_remains_rejected(self):
        focused = np.zeros((720, 1280, 3), dtype=np.uint8)
        for x in range(0, 1280, 32):
            focused[:, x : x + 16] = 220
        motion_kernel = np.full((1, 25), 1.0 / 25, dtype=np.float32)
        blurred = cv2.filter2D(focused, -1, motion_kernel)
        encoded, image = cv2.imencode(".jpg", blurred)
        self.assertTrue(encoded)

        with (
            patch.object(frame_processing, "detect_object_details") as yolo,
            patch.object(
                frame_processing,
                "extract_text_details",
            ) as ocr,
        ):
            result = frame_processing.process_frame(
                image.tobytes(),
                include_metadata=True,
                selection_key="motion-blur-regression",
                persist=False,
            )

        self.assertFalse(result["saved"])
        self.assertIn(
            result["selection_reason"],
            {"blur_gate", "quality_recovery_without_evidence"},
        )
        self.assertIn(
            result["diagnostics"]["quality"]["decision"],
            {
                "dense_high_frequency_instability",
                "optical_or_motion_blur",
            },
        )
        self.assertIn(
            result["diagnostics"]["adaptive_enhancement"]["decision"],
            {
                "dense_motion_guard",
                "insufficient_original_structure",
                "unrecoverable_blur",
            },
        )
        yolo.assert_not_called()
        ocr.assert_not_called()

    def test_original_reaches_yolo_and_temporary_view_reaches_ocr(self):
        frame = np.full((80, 120, 3), 35, dtype=np.uint8)
        grayscale = np.full((80, 120), 35, dtype=np.uint8)
        analysis = np.full((80, 120, 3), 90, dtype=np.uint8)
        enhancement = adaptive_image_enhancement.AdaptiveEnhancementResult(
            analysis_frame=analysis,
            technique="adaptive_gamma",
            attempted=True,
            quality_recovered=True,
            decision_reason="bounded_enhancement_accepted",
            duration_ms=1.0,
        )
        selector = MagicMock()
        selector.is_exact_duplicate.return_value = False
        selector.observation.return_value = object()
        selector.evaluate.return_value = Mock(
            accepted=False,
            reason="duplicate",
            hash_distance=1,
        )

        with (
            patch.object(frame_processing, "decode_image", return_value=frame),
            patch.object(frame_processing, "to_grayscale", return_value=grayscale),
            patch.object(frame_processing, "sharpness_score", return_value=23.0),
            patch.object(
                frame_processing,
                "prepare_analysis_frame",
                return_value=enhancement,
            ),
            patch.object(
                frame_processing,
                "perceptual_hash",
                return_value=np.zeros(63, dtype=bool),
            ),
            patch.object(frame_processing, "detect_object_details", return_value=[]) as yolo,
            patch.object(frame_processing, "extract_text_details", return_value=None) as ocr,
            patch.object(frame_processing, "frame_selector", selector),
            self.assertLogs(frame_processing.logger, level="INFO"),
        ):
            frame_processing.process_frame(b"original-jpeg")

        yolo.assert_called_once_with(frame)
        ocr.assert_called_once_with(analysis)

    def test_metric_only_recovery_is_rejected_without_model_evidence(self):
        frame = np.full((80, 120, 3), 120, dtype=np.uint8)
        grayscale = np.full((80, 120), 120, dtype=np.uint8)
        enhancement = adaptive_image_enhancement.AdaptiveEnhancementResult(
            analysis_frame=frame.copy(),
            technique="luminance_clahe",
            attempted=True,
            quality_recovered=True,
            decision_reason="bounded_enhancement_accepted",
            duration_ms=1.0,
        )
        callback = Mock()

        with (
            patch.object(frame_processing, "decode_image", return_value=frame),
            patch.object(frame_processing, "to_grayscale", return_value=grayscale),
            patch.object(frame_processing, "sharpness_score", return_value=20.0),
            patch.object(
                frame_processing,
                "prepare_analysis_frame",
                return_value=enhancement,
            ),
            patch.object(
                frame_processing,
                "perceptual_hash",
                return_value=np.zeros(63, dtype=bool),
            ),
            patch.object(frame_processing, "detect_object_details", return_value=[]),
            patch.object(frame_processing, "extract_text_details", return_value=None),
            patch.object(
                frame_processing.frame_selector,
                "is_exact_duplicate",
                return_value=False,
            ),
            self.assertLogs(frame_processing.logger, level="INFO"),
        ):
            result = frame_processing.process_frame(
                b"low-contrast",
                include_metadata=True,
                observation_callback=callback,
            )

        self.assertFalse(result["saved"])
        self.assertEqual(result["reason"], "Frame is too blurry.")
        self.assertEqual(
            result["quality_recovery_reason"],
            "no_usable_model_evidence",
        )
        callback.assert_not_called()

    def test_disabled_enhancement_preserves_original_blur_rejection(self):
        frame = np.zeros((40, 60, 3), dtype=np.uint8)
        grayscale = np.zeros((40, 60), dtype=np.uint8)

        with (
            patch.object(frame_processing, "ADAPTIVE_IMAGE_ENHANCEMENT_ENABLED", False),
            patch.object(frame_processing, "ADAPTIVE_OCR_PREPROCESSING_ENABLED", False),
            patch.object(frame_processing, "decode_image", return_value=frame),
            patch.object(frame_processing, "to_grayscale", return_value=grayscale),
            patch.object(frame_processing, "sharpness_score", return_value=2.0),
            patch.object(frame_processing, "detect_object_details") as yolo,
        ):
            result = frame_processing.process_frame(b"blurred")

        self.assertEqual(result["reason"], "Frame is too blurry.")
        yolo.assert_not_called()


if __name__ == "__main__":
    unittest.main()
