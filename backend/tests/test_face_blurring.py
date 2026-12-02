import tempfile
import unittest
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from backend.app.services import frame_processing
from backend.app.services.face_blurring import (
    FaceBlurResult,
    FaceBlurringError,
    FaceDetection,
    apply_elliptical_face_blur,
    elliptical_face_mask,
)
from backend.app.services.frame_selection import FrameSelectionService


def detection(box, keypoints=()):
    return FaceDetection(box=box, score=0.9, keypoints=keypoints)


class EllipticalMaskTests(unittest.TestCase):
    def test_mask_has_opaque_center_and_soft_outer_edge(self):
        face = detection(
            (40.0, 25.0, 100.0, 105.0),
            ((55.0, 55.0), (85.0, 58.0)),
        )
        mask = elliptical_face_mask((130, 150, 3), [face])

        self.assertEqual(mask.shape, (130, 150))
        self.assertEqual(mask[63, 70], 1.0)
        self.assertTrue(np.any((mask > 0.0) & (mask < 1.0)))
        self.assertEqual(mask[0, 0], 0.0)

    def test_multiple_faces_and_image_boundaries_are_supported(self):
        image = np.zeros((100, 140, 3), dtype=np.uint8)
        image[:, :, 1] = np.arange(140, dtype=np.uint8)
        faces = [
            detection((-10.0, 5.0, 35.0, 65.0)),
            detection((85.0, 25.0, 145.0, 100.0)),
        ]

        output = apply_elliptical_face_blur(image, faces)

        self.assertEqual(output.shape, image.shape)
        self.assertFalse(np.array_equal(output[30:55, 5:25], image[30:55, 5:25]))
        self.assertFalse(np.array_equal(output[50:85, 100:130], image[50:85, 100:130]))
        np.testing.assert_array_equal(output[0:5, 55:75], image[0:5, 55:75])


class PersistenceIntegrationTests(unittest.TestCase):
    def _run(self, directory, *, enabled, blur_result=None, blur_error=None):
        image = np.full((80, 120, 3), 110, dtype=np.uint8)
        selector = FrameSelectionService()
        captured = datetime(2026, 11, 28, 10, 0, tzinfo=timezone.utc)

        class Clock:
            @classmethod
            def now(cls, _timezone):
                return captured

        blur_patch = patch.object(
            frame_processing,
            "blur_faces_for_persistence",
            return_value=blur_result,
            side_effect=blur_error,
        )
        with (
            patch.object(frame_processing, "CAPTURED_FRAMES", Path(directory)),
            patch.object(frame_processing, "datetime", Clock),
            patch.object(frame_processing, "decode_image", return_value=image),
            patch.object(
                frame_processing,
                "to_grayscale",
                return_value=np.full((80, 120), 110, dtype=np.uint8),
            ),
            patch.object(frame_processing, "sharpness_score", return_value=200.0),
            patch.object(frame_processing, "is_blurry", return_value=False),
            patch.object(
                frame_processing,
                "perceptual_hash",
                return_value=np.zeros(64, dtype=bool),
            ),
            patch.object(frame_processing, "extract_text_details", return_value=None),
            patch.object(frame_processing, "detect_object_details", return_value=[]),
            patch.object(frame_processing, "frame_selector", selector),
            patch.object(
                frame_processing,
                "create_pending_frame",
                return_value=71,
            ) as create,
            patch.object(frame_processing, "mark_frame_status"),
            blur_patch as blur,
        ):
            result = frame_processing.process_frame(
                b"original-jpeg",
                include_metadata=True,
                face_blurring_enabled=enabled,
            )
        return result, create, blur

    def test_enabled_mode_persists_and_hashes_final_blurred_jpeg(self):
        payload = b"blurred-final-jpeg"
        with tempfile.TemporaryDirectory() as directory:
            result, create, blur = self._run(
                directory,
                enabled=True,
                blur_result=FaceBlurResult(payload, 2, 8.2),
            )
            saved = Path(directory, result["filename"]).read_bytes()

        self.assertTrue(result["saved"])
        self.assertEqual(result["faces_blurred"], 2)
        self.assertEqual(saved, payload)
        blur.assert_called_once()
        arguments = create.call_args.args
        self.assertEqual(arguments[6], len(payload))
        self.assertEqual(arguments[7], sha256(payload).hexdigest())

    def test_disabled_mode_preserves_original_bytes_without_detector(self):
        with tempfile.TemporaryDirectory() as directory:
            result, _, blur = self._run(directory, enabled=False)
            saved = Path(directory, result["filename"]).read_bytes()

        self.assertTrue(result["saved"])
        self.assertEqual(saved, b"original-jpeg")
        blur.assert_not_called()

    def test_blurring_failure_aborts_before_database_or_file_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            result, create, _ = self._run(
                directory,
                enabled=True,
                blur_error=FaceBlurringError("detector failed"),
            )
            files = list(Path(directory).iterdir())

        self.assertFalse(result["saved"])
        self.assertTrue(result["face_blurring_failed"])
        create.assert_not_called()
        self.assertEqual(files, [])


if __name__ == "__main__":
    unittest.main()
