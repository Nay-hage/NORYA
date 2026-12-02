import unittest

import cv2
import numpy as np

from backend.app.services.image_quality import (
    _focus_decision,
    assess_focus,
    compression_blockiness_score,
    sharpness_score,
)


class ImageQualityDiagnosticsTests(unittest.TestCase):
    def test_frame_476_threshold_cliff_is_content_aware(self):
        accepted, reason = _focus_decision(
            normalized_laplacian=99.636,
            structural_gradient=309.365,
            structure_fraction=0.360,
            focus_ratio=4.369,
        )

        self.assertTrue(accepted)
        self.assertEqual(reason, "focused_structured_scene")

    def test_structured_scene_boundaries_require_all_four_signals(self):
        measurements = {
            "normalized_laplacian": 80.0,
            "structural_gradient": 280.0,
            "structure_fraction": 0.25,
            "focus_ratio": 3.5,
        }
        accepted, reason = _focus_decision(**measurements)
        self.assertTrue(accepted)
        self.assertEqual(reason, "focused_structured_scene")

        rejected_boundaries = {
            "normalized_laplacian": 79.999,
            "structural_gradient": 279.999,
            "structure_fraction": 0.249,
            "focus_ratio": 3.499,
        }
        for field, value in rejected_boundaries.items():
            with self.subTest(field=field):
                candidate = measurements | {field: value}
                self.assertEqual(
                    _focus_decision(**candidate),
                    (False, "optical_or_motion_blur"),
                )

        self.assertEqual(
            _focus_decision(
                **(measurements | {"structure_fraction": 0.70})
            ),
            (False, "optical_or_motion_blur"),
        )

    def test_stationary_structured_room_measurements_are_accepted(self):
        accepted, reason = _focus_decision(
            normalized_laplacian=90.111,
            structural_gradient=300.313,
            structure_fraction=0.363,
            focus_ratio=3.936,
        )

        self.assertTrue(accepted)
        self.assertEqual(reason, "focused_structured_scene")

    def test_blockiness_detects_periodic_codec_boundaries(self):
        smooth = np.tile(np.arange(64, dtype=np.uint8), (64, 1))
        blocky = smooth.copy()
        for column in range(8, 64, 8):
            blocky[:, column:] = np.clip(
                blocky[:, column:].astype(np.int16) + 12,
                0,
                255,
            ).astype(np.uint8)

        self.assertLess(compression_blockiness_score(smooth), 1.2)
        self.assertGreater(compression_blockiness_score(blocky), 5.0)

    def test_blockiness_returns_zero_for_tiny_images(self):
        self.assertEqual(
            compression_blockiness_score(np.zeros((8, 8), dtype=np.uint8)),
            0.0,
        )

    def test_blockiness_rejects_invalid_block_size(self):
        with self.assertRaises(ValueError):
            compression_blockiness_score(
                np.zeros((16, 16), dtype=np.uint8),
                block_size=1,
            )

    @staticmethod
    def _focused_low_texture(width, height):
        image = np.full((height, width), 128, dtype=np.uint8)
        thickness = max(2, width // 500)
        cv2.rectangle(
            image,
            (width // 8, height // 5),
            (width * 7 // 8, height * 4 // 5),
            165,
            thickness,
        )
        cv2.line(
            image,
            (width // 5, height * 3 // 4),
            (width * 4 // 5, height // 4),
            90,
            thickness,
        )
        return image

    @staticmethod
    def _focused_texture(width, height):
        image = np.full((height, width), 120, dtype=np.uint8)
        tile = max(8, width // 40)
        for y in range(0, height, tile):
            for x in range(0, width, tile):
                image[y : y + tile, x : x + tile] = (
                    80 if (x // tile + y // tile) % 2 else 170
                )
        return image

    def test_focused_low_texture_scene_is_not_rejected_by_global_average(self):
        for width, height in ((1280, 720), (1920, 1080)):
            with self.subTest(resolution=f"{width}x{height}"):
                scene = self._focused_low_texture(width, height)
                self.assertLess(sharpness_score(scene), 100.0)

                assessment = assess_focus(scene)

                self.assertTrue(assessment.accepted)
                self.assertEqual(
                    assessment.decision_reason,
                    "focused_low_texture",
                )
                self.assertEqual(
                    max(
                        assessment.evaluated_width,
                        assessment.evaluated_height,
                    ),
                    1280,
                )

    def test_genuine_optical_and_motion_blur_remain_rejected(self):
        focused = self._focused_texture(1920, 1080)
        gaussian_blur = cv2.GaussianBlur(focused, (0, 0), 6.0)
        motion_kernel = np.full((1, 38), 1.0 / 38, dtype=np.float32)
        motion_blur = cv2.filter2D(focused, -1, motion_kernel)

        self.assertTrue(assess_focus(focused).accepted)
        self.assertFalse(assess_focus(gaussian_blur).accepted)
        self.assertFalse(assess_focus(motion_blur).accepted)

    def test_focused_low_light_is_admitted_without_gaussian_score_loss(self):
        for width, height in ((1280, 720), (1920, 1080)):
            with self.subTest(resolution=f"{width}x{height}"):
                focused = self._focused_texture(width, height)
                low_light = np.clip(
                    focused.astype(np.float32) * 0.35,
                    0,
                    255,
                ).astype(np.uint8)

                assessment = assess_focus(low_light)
                filtered = cv2.GaussianBlur(
                    cv2.resize(
                        low_light,
                        (1280, 720),
                        interpolation=cv2.INTER_AREA,
                    ),
                    (3, 3),
                    0.55,
                )

                self.assertTrue(assessment.accepted)
                self.assertEqual(
                    assessment.decision_reason,
                    "normalized_raw_laplacian",
                )
                self.assertGreaterEqual(
                    assessment.normalized_laplacian_variance,
                    100.0,
                )
                self.assertLess(sharpness_score(filtered), 100.0)

    def test_dense_motion_blur_uses_secondary_stability_guard(self):
        focused = self._focused_texture(1920, 1080)
        motion_kernel = np.full((1, 38), 1.0 / 38, dtype=np.float32)
        motion_blur = cv2.filter2D(focused, -1, motion_kernel)

        assessment = assess_focus(motion_blur)

        self.assertFalse(assessment.accepted)
        self.assertEqual(
            assessment.decision_reason,
            "dense_high_frequency_instability",
        )
        self.assertGreaterEqual(
            assessment.normalized_laplacian_variance,
            100.0,
        )
        self.assertLess(assessment.stability_laplacian_variance, 100.0)

    def test_flat_scene_without_focus_evidence_remains_rejected(self):
        assessment = assess_focus(
            np.full((1080, 1920), 128, dtype=np.uint8)
        )

        self.assertFalse(assessment.accepted)
        self.assertEqual(
            assessment.decision_reason,
            "insufficient_structure",
        )


if __name__ == "__main__":
    unittest.main()
