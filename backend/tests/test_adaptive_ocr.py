import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import cv2
import numpy as np

from backend.app.services import adaptive_ocr, frame_processing
from backend.app.services.frame_selection import FrameSelectionService
from backend.app.services.image_quality import (
    ImageQualityAssessment,
    assess_image_quality,
    is_blurry,
)


BOX = [[10, 10], [110, 10], [110, 40], [10, 40]]


def quality(
    *,
    luminance=120.0,
    contrast=45.0,
    underexposed=0.01,
    overexposed=0.01,
    laplacian=200.0,
    gradient=40.0,
):
    return ImageQualityAssessment(
        laplacian_variance=laplacian,
        luminance=luminance,
        contrast=contrast,
        underexposed_fraction=underexposed,
        overexposed_fraction=overexposed,
        gradient_magnitude=gradient,
    )


def result(text, confidence, language="en", box=BOX):
    return {
        "recognized_text": text,
        "confidence": confidence,
        "language": language,
        "_regions": (
            {"box": box, "text": text, "confidence": confidence},
        ),
    }


class ImageQualityTests(unittest.TestCase):
    def test_ocr_copy_is_bounded_without_resizing_small_frames(self):
        small = np.zeros((320, 240, 3), dtype=np.uint8)
        large = np.zeros((1280, 720, 3), dtype=np.uint8)

        self.assertIs(frame_processing._bounded_ocr_frame(small), small)
        bounded = frame_processing._bounded_ocr_frame(large)

        self.assertEqual(bounded.shape, (640, 360, 3))

    def test_quality_assessment_measures_original_image(self):
        grayscale = np.zeros((80, 120), dtype=np.uint8)
        grayscale[:, 60:] = 200

        measured = assess_image_quality(grayscale)

        self.assertAlmostEqual(measured.luminance, 100.0)
        self.assertAlmostEqual(measured.contrast, 100.0)
        self.assertAlmostEqual(measured.underexposed_fraction, 0.5)
        self.assertEqual(measured.overexposed_fraction, 0.0)
        self.assertGreater(measured.gradient_magnitude, 0.0)
        self.assertGreater(measured.laplacian_variance, 0.0)

    def test_existing_blur_gate_is_not_relaxed_by_enhancement(self):
        grayscale = np.full((80, 120), 100, dtype=np.uint8)
        measured = assess_image_quality(grayscale, 96.0)

        self.assertEqual(measured.laplacian_variance, 96.0)
        self.assertTrue(is_blurry(grayscale, measured.laplacian_variance))


class EnhancementGatingTests(unittest.TestCase):
    def test_good_quality_image_remains_unchanged(self):
        self.assertEqual(adaptive_ocr.choose_enhancement(quality()), "none")

    def test_dark_image_uses_gamma_only(self):
        decision = adaptive_ocr.choose_enhancement(
            quality(luminance=75.0, contrast=25.0, underexposed=0.1)
        )
        self.assertEqual(decision, "adaptive_gamma")

    def test_dark_mean_without_measured_underexposure_is_unchanged(self):
        decision = adaptive_ocr.choose_enhancement(
            quality(luminance=75.0, contrast=45.0, underexposed=0.02)
        )
        self.assertEqual(decision, "none")

    def test_low_contrast_image_uses_clahe(self):
        decision = adaptive_ocr.choose_enhancement(
            quality(luminance=120.0, contrast=20.0)
        )
        self.assertEqual(decision, "clahe")

    def test_gamma_and_clahe_preserve_original_buffer(self):
        frame = np.full((100, 140, 3), 35, dtype=np.uint8)
        cv2.rectangle(frame, (20, 20), (120, 80), (60, 60, 60), -1)
        original = frame.copy()

        gamma = adaptive_ocr.apply_adaptive_gamma(frame)
        clahe = adaptive_ocr.apply_luminance_clahe(frame)

        np.testing.assert_array_equal(frame, original)
        self.assertGreater(cv2.cvtColor(gamma, cv2.COLOR_BGR2GRAY).mean(), 35)
        self.assertEqual(gamma.shape, frame.shape)
        self.assertEqual(clahe.shape, frame.shape)


class OCRCandidateSelectionTests(unittest.TestCase):
    def test_reliable_original_is_preserved_on_conflict(self):
        selected, accepted, reason = adaptive_ocr.select_ocr_candidate(
            result("Emergency Exit", 0.82),
            result("Employee Entrance", 0.99),
        )

        self.assertEqual(selected["recognized_text"], "Emergency Exit")
        self.assertFalse(accepted)
        self.assertEqual(reason, "reliable_original_disagreement")

    def test_arabic_disagreement_is_protected(self):
        selected, accepted, reason = adaptive_ocr.select_ocr_candidate(
            result("مخرج الطوارئ", 0.75, "ar"),
            result("مدخل المدرسة", 0.99, "ar"),
        )

        self.assertEqual(selected["recognized_text"], "مخرج الطوارئ")
        self.assertFalse(accepted)
        self.assertEqual(reason, "protected_script_disagreement")

    def test_mixed_script_cannot_be_replaced_by_latin_only(self):
        selected, accepted, reason = adaptive_ocr.select_ocr_candidate(
            result("EXIT مخرج", 0.7, "mul"),
            result("EXIT", 0.99, "en"),
        )

        self.assertEqual(selected["language"], "mul")
        self.assertFalse(accepted)
        self.assertEqual(reason, "script_conflict")

    def test_weak_corresponding_latin_result_can_be_recovered(self):
        selected, accepted, reason = adaptive_ocr.select_ocr_candidate(
            result("AQQAFIN", 0.1),
            result("AQUAFINA", 0.9),
        )

        self.assertEqual(selected["recognized_text"], "AQUAFINA")
        self.assertTrue(accepted)
        self.assertEqual(reason, "weak_original_recovered")

    def test_region_mismatch_prevents_confidence_only_replacement(self):
        distant = [[200, 200], [300, 200], [300, 230], [200, 230]]
        selected, accepted, reason = adaptive_ocr.select_ocr_candidate(
            result("AQUAFINA", 0.4),
            result("AQUAFINA", 0.99, box=distant),
        )

        self.assertEqual(selected["confidence"], 0.4)
        self.assertFalse(accepted)
        self.assertEqual(reason, "region_mismatch")

    def test_no_text_image_does_not_gain_weak_text(self):
        selected, accepted, reason = adaptive_ocr.select_ocr_candidate(
            None,
            result("noise", 0.4),
        )

        self.assertIsNone(selected)
        self.assertFalse(accepted)
        self.assertEqual(reason, "enhanced_only_text_unverified")

    def test_no_text_image_does_not_gain_confident_text_without_correspondence(self):
        selected, accepted, reason = adaptive_ocr.select_ocr_candidate(
            None,
            result("PRIVATE INSTRUCTION", 0.99),
        )

        self.assertIsNone(selected)
        self.assertFalse(accepted)
        self.assertEqual(reason, "enhanced_only_text_unverified")

    def test_original_ocr_failure_falls_back_safely(self):
        extractor = Mock(side_effect=RuntimeError("OCR unavailable"))

        with self.assertLogs(adaptive_ocr.logger, level="ERROR"):
            selected, telemetry = adaptive_ocr.run_adaptive_ocr(
                np.zeros((20, 20, 3), dtype=np.uint8),
                quality(luminance=70.0, underexposed=0.2),
                extractor,
            )

        self.assertIsNone(selected)
        self.assertFalse(telemetry.attempted)
        self.assertEqual(telemetry.decision_reason, "original_ocr_error")
        extractor.assert_called_once()


class FrameProcessingIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.full((40, 60, 3), 80, dtype=np.uint8)
        self.grayscale = np.full((40, 60), 80, dtype=np.uint8)

    def test_original_frame_reaches_yolo_and_adaptive_ocr_gets_one_candidate(self):
        original_ocr = result("AQQAFIN", 0.1)
        enhanced_ocr = result("AQUAFINA", 0.9)
        seen_frames = []

        def extractor(frame):
            seen_frames.append(frame)
            return original_ocr if len(seen_frames) == 1 else enhanced_ocr

        selector = MagicMock()
        selector.is_exact_duplicate.return_value = False
        selector.observation.return_value = object()
        selector.evaluate.return_value = Mock(
            accepted=False,
            reason="duplicate",
            hash_distance=2,
        )

        with (
            patch.object(frame_processing, "ADAPTIVE_OCR_PREPROCESSING_ENABLED", True),
            patch.object(frame_processing, "decode_image", return_value=self.frame),
            patch.object(frame_processing, "to_grayscale", return_value=self.grayscale),
            patch.object(frame_processing, "sharpness_score", return_value=200.0),
            patch.object(frame_processing, "is_blurry", return_value=False),
            patch.object(frame_processing, "perceptual_hash", return_value=np.zeros(63, dtype=bool)),
            patch.object(frame_processing, "extract_text_details", side_effect=extractor),
            patch.object(frame_processing, "detect_object_details", return_value=[]) as detector,
            patch.object(frame_processing, "frame_selector", selector),
            self.assertLogs(frame_processing.logger, level="INFO") as logs,
        ):
            response = frame_processing.process_frame(
                b"original-jpeg",
                include_metadata=True,
                selection_key="private-token",
            )

        self.assertFalse(response["saved"])
        self.assertEqual(len(seen_frames), 2)
        self.assertIs(seen_frames[0], self.frame)
        self.assertIsNot(seen_frames[1], self.frame)
        detector.assert_called_once_with(self.frame)
        message = logs.output[-1]
        payload = json.loads(message[message.index("{"):])
        self.assertTrue(payload["attempted"])
        self.assertTrue(payload["enhanced_accepted"])
        self.assertNotIn("private-token", message)
        self.assertNotIn("AQUAFINA", message)

    def test_disabled_feature_runs_only_original_ocr(self):
        selector = MagicMock()
        selector.is_exact_duplicate.return_value = False
        selector.observation.return_value = object()
        selector.evaluate.return_value = Mock(
            accepted=False,
            reason="duplicate",
            hash_distance=0,
        )
        extractor = Mock(return_value=result("AQUAFINA", 0.9))

        with (
            patch.object(frame_processing, "ADAPTIVE_IMAGE_ENHANCEMENT_ENABLED", False),
            patch.object(frame_processing, "ADAPTIVE_OCR_PREPROCESSING_ENABLED", False),
            patch.object(frame_processing, "decode_image", return_value=self.frame),
            patch.object(frame_processing, "to_grayscale", return_value=self.grayscale),
            patch.object(frame_processing, "sharpness_score", return_value=200.0),
            patch.object(frame_processing, "assess_image_quality") as assessor,
            patch.object(frame_processing, "is_blurry", return_value=False),
            patch.object(frame_processing, "perceptual_hash", return_value=np.zeros(63, dtype=bool)),
            patch.object(frame_processing, "extract_text_details", extractor),
            patch.object(frame_processing, "detect_object_details", return_value=[]),
            patch.object(frame_processing, "frame_selector", selector),
        ):
            frame_processing.process_frame(b"original-jpeg")

        extractor.assert_called_once_with(self.frame)
        assessor.assert_not_called()

    def test_rejected_enhanced_conflict_cannot_create_duplicate_ocr_change(self):
        selector = FrameSelectionService()
        image_hash = np.zeros(63, dtype=bool)
        original = result("Emergency Exit", 0.82)
        selected, accepted, _ = adaptive_ocr.select_ocr_candidate(
            original,
            result("Employee Entrance", 0.99),
        )
        self.assertFalse(accepted)
        first = selector.observation(
            "first",
            image_hash,
            200.0,
            [],
            original["recognized_text"],
            original["confidence"],
            60,
            40,
        )
        selector.remember("session", first)
        repeated = selector.observation(
            "second",
            image_hash,
            200.0,
            [],
            selected["recognized_text"],
            selected["confidence"],
            60,
            40,
        )

        decision = selector.evaluate("session", repeated)

        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, "duplicate")

    def test_original_jpeg_bytes_are_persisted_when_feature_is_enabled(self):
        selector = MagicMock()
        selector.is_exact_duplicate.return_value = False
        selector.observation.return_value = object()
        selector.evaluate.return_value = Mock(
            accepted=True,
            reason="first_observation",
            hash_distance=None,
        )
        clock = Mock()
        clock.now.return_value = datetime(2026, 11, 27, tzinfo=timezone.utc)
        telemetry = adaptive_ocr.AdaptiveOCRTelemetry(
            technique="adaptive_gamma",
            attempted=True,
            enhanced_accepted=False,
            decision_reason="reliable_original_preferred",
            duration_ms=10.0,
        )

        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(frame_processing, "ADAPTIVE_OCR_PREPROCESSING_ENABLED", True),
                patch.object(frame_processing, "CAPTURED_FRAMES", Path(directory)),
                patch.object(frame_processing, "datetime", clock),
                patch.object(frame_processing, "decode_image", return_value=self.frame),
                patch.object(frame_processing, "to_grayscale", return_value=self.grayscale),
                patch.object(frame_processing, "sharpness_score", return_value=200.0),
                patch.object(frame_processing, "is_blurry", return_value=False),
                patch.object(frame_processing, "perceptual_hash", return_value=np.zeros(63, dtype=bool)),
                patch.object(
                    frame_processing,
                    "run_adaptive_ocr",
                    return_value=(result("AQUAFINA", 0.9), telemetry),
                ),
                patch.object(frame_processing, "detect_object_details", return_value=[]),
                patch.object(frame_processing, "frame_selector", selector),
                patch.object(frame_processing, "create_pending_frame", return_value=41),
                patch.object(frame_processing, "mark_frame_status"),
            ):
                response = frame_processing.process_frame(
                    b"original-jpeg-evidence",
                    include_metadata=True,
                )

            stored = (Path(directory) / response["filename"]).read_bytes()

        self.assertTrue(response["saved"])
        self.assertEqual(stored, b"original-jpeg-evidence")


if __name__ == "__main__":
    unittest.main()
