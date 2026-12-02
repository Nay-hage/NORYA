import unittest
from datetime import datetime, timezone

from backend.app.services.frame_descriptions import (
    build_frame_description,
    build_frame_description_from_metadata,
)


class FrameDescriptionTests(unittest.TestCase):
    def test_description_is_deterministic_and_deduplicates_metadata(self):
        captured_at = datetime(2026, 11, 16, 10, 30, 45, tzinfo=timezone.utc)

        description = build_frame_description(
            [" person ", "PERSON", "cell   phone"],
            [" Hello\nworld ", "hello world", " مرحبا "],
            captured_at,
        )

        self.assertEqual(
            description,
            "Detected objects: person, cell phone.\n"
            "Recognized text: Hello world | مرحبا.\n"
            "Captured at: 2026-11-16T12:30:45+02:00.",
        )

    def test_empty_metadata_is_not_embedded(self):
        self.assertIsNone(build_frame_description(["  "], ["\n"], None))

    def test_description_does_not_include_paths_or_ids(self):
        description = build_frame_description(["book"], [], None)

        self.assertEqual(description, "Detected objects: book.")
        self.assertNotIn("/", description)
        self.assertNotIn("frame_id", description)

    def test_metadata_description_filters_low_and_null_confidence_ocr(self):
        description = build_frame_description_from_metadata(
            [{"label": "bottle", "confidence": 0.82}],
            [
                {"recognized_text": "Reliable", "confidence": 0.91},
                {"recognized_text": "Low noise", "confidence": 0.1},
                {"recognized_text": "Legacy unknown", "confidence": None},
            ],
        )

        self.assertEqual(
            description,
            "Detected objects: bottle.\nRecognized text: Reliable.",
        )


if __name__ == "__main__":
    unittest.main()
