import unittest
from contextlib import ExitStack
from unittest.mock import patch

import numpy as np

from backend.app.services import frame_processing
from backend.app.services.frame_selection import FrameSelectionService
from backend.app.services.object_detection import DetectionDetails


class ProactiveFrameIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.image = np.zeros((240, 320, 3), dtype=np.uint8)
        self.grayscale = np.zeros((240, 320), dtype=np.uint8)
        self.instances = [
            {
                "label": "person",
                "confidence": 0.90,
                "bbox_x_min": 20.0,
                "bbox_y_min": 20.0,
                "bbox_x_max": 120.0,
                "bbox_y_max": 220.0,
            },
            {
                "label": "person",
                "confidence": 0.80,
                "bbox_x_min": 180.0,
                "bbox_y_min": 20.0,
                "bbox_x_max": 300.0,
                "bbox_y_max": 220.0,
            },
        ]

    def patched_pipeline(self, selector):
        stack = ExitStack()
        stack.enter_context(
            patch.object(frame_processing, "decode_image", return_value=self.image)
        )
        stack.enter_context(
            patch.object(
                frame_processing,
                "to_grayscale",
                return_value=self.grayscale,
            )
        )
        stack.enter_context(
            patch.object(frame_processing, "sharpness_score", return_value=200.0)
        )
        stack.enter_context(
            patch.object(frame_processing, "is_blurry", return_value=False)
        )
        stack.enter_context(
            patch.object(
                frame_processing,
                "perceptual_hash",
                return_value=np.zeros(63, dtype=bool),
            )
        )
        self.ocr_mock = stack.enter_context(
            patch.object(frame_processing, "extract_text_details", return_value=None)
        )
        stack.enter_context(
            patch.object(
                frame_processing,
                "detect_object_details",
                return_value=DetectionDetails(
                    [self.instances[0]],
                    all_instances=self.instances,
                ),
            )
        )
        stack.enter_context(patch.object(frame_processing, "frame_selector", selector))
        return stack

    def test_observation_precedes_selection_and_preserves_all_instances(self):
        selector = FrameSelectionService()
        callbacks = []
        original_evaluate = selector.evaluate

        def evaluate(*args):
            self.assertEqual(len(callbacks), 1)
            return original_evaluate(*args)

        with self.patched_pipeline(selector), patch.object(
            selector,
            "evaluate",
            side_effect=evaluate,
        ):
            result = frame_processing.process_frame(
                b"fresh-frame",
                include_metadata=True,
                selection_key="session-a",
                persist=False,
                observation_callback=lambda **value: callbacks.append(value),
            )

        self.assertTrue(result["persistence_disabled"])
        self.assertEqual(len(callbacks[0]["detections"]), 2)
        self.assertEqual(len(result["object_detections"]), 1)
        self.assertEqual(len(result["live_object_detections"]), 2)

    def test_exact_duplicate_still_produces_fresh_observation(self):
        selector = FrameSelectionService()
        callbacks = []
        with self.patched_pipeline(selector):
            first = frame_processing.process_frame(
                b"same-frame",
                include_metadata=True,
                selection_key="session-b",
                persist=False,
                observation_callback=lambda **value: callbacks.append(value),
            )
            duplicate = frame_processing.process_frame(
                b"same-frame",
                include_metadata=True,
                selection_key="session-b",
                persist=False,
                observation_callback=lambda **value: callbacks.append(value),
            )

        self.assertTrue(first["persistence_disabled"])
        self.assertEqual(duplicate["selection_reason"], "exact_duplicate")
        self.assertEqual(len(callbacks), 2)
        self.assertEqual(len(duplicate["live_object_detections"]), 2)
        self.assertEqual(self.ocr_mock.call_count, 1)

    def test_blurry_frame_never_reaches_observation_engine(self):
        callbacks = []
        with (
            patch.object(frame_processing, "decode_image", return_value=self.image),
            patch.object(
                frame_processing,
                "to_grayscale",
                return_value=self.grayscale,
            ),
            patch.object(frame_processing, "sharpness_score", return_value=10.0),
            patch.object(frame_processing, "is_blurry", return_value=True),
        ):
            result = frame_processing.process_frame(
                b"blurred",
                include_metadata=True,
                persist=False,
                observation_callback=lambda **value: callbacks.append(value),
            )

        self.assertEqual(result["reason"], "Frame is too blurry.")
        self.assertEqual(callbacks, [])


if __name__ == "__main__":
    unittest.main()
