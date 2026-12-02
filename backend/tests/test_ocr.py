import unittest
from unittest.mock import patch

import numpy as np

from backend.app.services import ocr


FIRST_BOX = [[0, 0], [100, 0], [100, 30], [0, 30]]
SECOND_BOX = [[0, 40], [100, 40], [100, 70], [0, 70]]


class FakeReader:
    def __init__(self, results=None, error=None):
        self.results = results or []
        self.error = error
        self.detect_calls = 0
        self.recognize_calls = 0
        self.last_horizontal_list = None
        self.last_free_list = None

    def detect(self, frame):
        self.detect_calls += 1
        return ([[0, 100, 0, 30], [0, 100, 40, 70]], [[]])

    def recognize(self, frame, horizontal_list, free_list, detail):
        self.recognize_calls += 1
        self.last_horizontal_list = horizontal_list
        self.last_free_list = free_list

        if self.error:
            raise self.error

        return self.results


class OCRTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((80, 120, 3), dtype=np.uint8)

    def test_combines_french_and_logical_arabic_from_one_detection(self):
        latin = FakeReader(
            [
                (FIRST_BOX, "Entrée réservée", 0.96),
                (SECOND_BOX, "mrbh", 0.12),
            ]
        )
        arabic = FakeReader(
            [
                (FIRST_BOX, "Entree reservee", 0.50),
                (SECOND_BOX, "مرحبا بالعالم", 0.94),
            ]
        )

        with (
            patch.object(ocr, "latin_reader", latin),
            patch.object(ocr, "arabic_reader", arabic),
        ):
            result = ocr.extract_text_details(self.frame)

        self.assertEqual(
            result["recognized_text"],
            "Entrée réservée مرحبا بالعالم",
        )
        self.assertEqual(result["language"], "mul")
        self.assertAlmostEqual(result["confidence"], 0.95)
        self.assertEqual(len(result["_regions"]), 2)
        self.assertEqual(result["_regions"][1]["text"], "مرحبا بالعالم")
        self.assertEqual(latin.detect_calls, 1)
        self.assertEqual(latin.recognize_calls, 1)
        self.assertEqual(arabic.recognize_calls, 1)
        self.assertEqual(arabic.last_horizontal_list, [])
        self.assertEqual(arabic.last_free_list, [SECOND_BOX])

    def test_preserves_french_accents(self):
        latin = FakeReader([(FIRST_BOX, "École française", 0.91)])
        arabic = FakeReader([(FIRST_BOX, "Ecole francaise", 0.30)])

        with (
            patch.object(ocr, "latin_reader", latin),
            patch.object(ocr, "arabic_reader", arabic),
        ):
            result = ocr.extract_text_details(self.frame)

        self.assertEqual(result["recognized_text"], "École française")
        self.assertEqual(result["language"], "fr")
        self.assertEqual(arabic.recognize_calls, 0)

    def test_returns_arabic_in_logical_unicode_order(self):
        latin = FakeReader([(FIRST_BOX, "mrhba", 0.10)])
        arabic = FakeReader([(FIRST_BOX, "مخرج الطوارئ", 0.92)])

        with (
            patch.object(ocr, "latin_reader", latin),
            patch.object(ocr, "arabic_reader", arabic),
        ):
            result = ocr.extract_text_details(self.frame)

        self.assertEqual(result["recognized_text"], "مخرج الطوارئ")
        self.assertEqual(result["language"], "ar")

    def test_keeps_latin_results_when_arabic_recognition_fails(self):
        latin = FakeReader([(FIRST_BOX, "Emergency Exit", 0.18)])
        arabic = FakeReader(error=RuntimeError("recognizer unavailable"))

        with (
            patch.object(ocr, "latin_reader", latin),
            patch.object(ocr, "arabic_reader", arabic),
            self.assertLogs(ocr.logger, level="ERROR"),
        ):
            result = ocr.extract_text_details(self.frame)

        self.assertEqual(result["recognized_text"], "Emergency Exit")
        self.assertEqual(result["language"], "en")

    def test_handles_images_without_readable_text(self):
        latin = FakeReader()
        arabic = FakeReader()

        with (
            patch.object(ocr, "latin_reader", latin),
            patch.object(ocr, "arabic_reader", arabic),
        ):
            result = ocr.extract_text_details(self.frame)

        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
