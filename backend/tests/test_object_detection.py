import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from backend.app.services import object_detection


class Scalar:
    def __init__(self, value):
        self.value = value

    def item(self):
        return self.value


def box(class_id, confidence, coordinates):
    return SimpleNamespace(
        cls=Scalar(class_id),
        conf=Scalar(confidence),
        xyxy=np.array([coordinates], dtype=float),
    )


class ObjectDetectionTests(unittest.TestCase):
    def test_preserves_persisted_labels_and_exposes_all_instances(self):
        result = SimpleNamespace(
            names={0: "person", 56: "chair"},
            boxes=[
                box(0, 0.91, [10, 20, 110, 220]),
                box(0, 0.82, [210, 20, 310, 220]),
                box(56, 0.70, [350, 40, 500, 260]),
            ],
        )

        with patch.object(
            object_detection.object_detector,
            "predict",
            return_value=[result],
        ) as predict:
            details = object_detection.detect_object_details(
                np.zeros((300, 600, 3), dtype=np.uint8)
            )

        predict.assert_called_once()
        self.assertEqual([item["label"] for item in details], ["person", "chair"])
        self.assertEqual(
            [item["label"] for item in details.all_instances],
            ["person", "person", "chair"],
        )
        self.assertEqual(details[0]["confidence"], 0.91)


if __name__ == "__main__":
    unittest.main()
