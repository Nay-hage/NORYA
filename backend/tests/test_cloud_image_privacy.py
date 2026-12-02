import unittest
from unittest.mock import patch

import cv2
import numpy as np

from backend.app.services.cloud_image_privacy import (
    CloudImagePrivacyError,
    prepare_cloud_images,
)
from backend.app.services.face_blurring import FaceBlurringError
from backend.app.services.vision_language import (
    VisionDetection,
    VisionImage,
    VisionOCRResult,
)


class CloudImagePrivacyTests(unittest.TestCase):
    def image(self):
        encoded, payload = cv2.imencode(
            ".jpg", np.full((30, 40, 3), 120, dtype=np.uint8)
        )
        self.assertTrue(encoded)
        return VisionImage(
            4,
            "2026-11-30T01:00:00+02:00",
            payload.tobytes(),
            detections=(
                VisionDetection("person", 0.91),
                VisionDetection("bottle", 0.30),
            ),
            ocr_results=(VisionOCRResult("private text", "en", 0.99),),
        )

    def test_minimizes_metadata_and_does_not_modify_source(self):
        source = self.image()
        original = source.content
        result = prepare_cloud_images([source], face_blurring_enabled=False)
        self.assertEqual(source.content, original)
        self.assertEqual(len(result), 1)
        self.assertEqual([item.label for item in result[0].detections], ["person"])
        self.assertEqual(result[0].ocr_results, ())
        self.assertNotEqual(result[0].content, b"")

    def test_face_blurring_failure_is_fail_closed(self):
        with patch(
            "backend.app.services.cloud_image_privacy.blur_faces_for_persistence",
            side_effect=FaceBlurringError("model failed"),
        ):
            with self.assertRaises(CloudImagePrivacyError):
                prepare_cloud_images(
                    [self.image()], face_blurring_enabled=True
                )

    def test_invalid_image_is_rejected(self):
        with self.assertRaises(CloudImagePrivacyError):
            prepare_cloud_images(
                [VisionImage(1, "timestamp", b"not-an-image")],
                face_blurring_enabled=False,
            )


if __name__ == "__main__":
    unittest.main()
