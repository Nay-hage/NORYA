import unittest

import cv2
import numpy as np

from backend.app.services.image_selection import (
    ImageCandidate,
    select_image_candidates,
)
from backend.app.services.vision_language import (
    VisionDetection,
    VisionImage,
    VisionOCRResult,
)


def scene(kind, variant=0):
    image = np.full((120, 160, 3), 225, dtype=np.uint8)

    if kind == "phone":
        cv2.rectangle(image, (15, 10), (145, 110), (190, 190, 190), 2)
        cv2.circle(image, (80, 65), 24, (80, 80, 80), -1)
        cv2.rectangle(image, (55 + variant, 48), (68 + variant, 82), (40, 40, 40), -1)
    elif kind == "chair":
        cv2.rectangle(image, (25, 70), (70, 105), (30, 30, 30), -1)
        cv2.line(image, (30, 105), (20, 118), (30, 30, 30), 4)
        cv2.line(image, (65, 105), (75, 118), (30, 30, 30), 4)
    elif kind == "window":
        cv2.rectangle(image, (95, 10), (150, 105), (30, 30, 30), 5)
        cv2.line(image, (122, 10), (122, 105), (30, 30, 30), 3)
    else:
        raise ValueError(kind)

    encoded, content = cv2.imencode(".jpg", image)
    if not encoded:
        raise RuntimeError("Could not encode test image")
    return content.tobytes()


def candidate(
    frame_id,
    timestamp,
    content,
    *,
    similarity=0.8,
    labels=(),
    ocr=(),
):
    return ImageCandidate(
        image=VisionImage(
            frame_id=frame_id,
            timestamp=timestamp,
            content=content,
            detections=tuple(
                VisionDetection(label, 0.9)
                for label in labels
            ),
            ocr_results=tuple(
                VisionOCRResult(text, "en", 0.9)
                for text in ocr
            ),
        ),
        similarity=similarity,
    )


class ImageSelectionTests(unittest.TestCase):
    def test_near_duplicates_keep_the_newest_representative(self):
        candidates = [
            candidate(
                10,
                "2026-11-16T12:00:00+02:00",
                scene("phone", 0),
                similarity=0.95,
                labels=("person", "cell phone"),
            ),
            candidate(
                20,
                "2026-11-16T12:05:00+02:00",
                scene("phone", 1),
                similarity=0.82,
                labels=("person", "cell phone"),
            ),
        ]

        selected = select_image_candidates(
            "Where did I last see my phone?",
            "en",
            candidates,
            max_images=3,
        )

        self.assertEqual([item.image.frame_id for item in selected], [20])

    def test_genuinely_different_scenes_are_preserved(self):
        candidates = [
            candidate(1, "2026-11-16T12:00:00", scene("phone"), labels=("phone",)),
            candidate(2, "2026-11-16T12:01:00", scene("chair"), labels=("chair",)),
        ]

        selected = select_image_candidates(
            "What is visible?",
            "en",
            candidates,
            max_images=3,
        )

        self.assertEqual([item.image.frame_id for item in selected], [1, 2])

    def test_close_timestamps_do_not_make_different_content_duplicate(self):
        candidates = [
            candidate(1, "2026-11-16T12:00:00", scene("chair"), labels=("person",)),
            candidate(2, "2026-11-16T12:00:01", scene("window"), labels=("person",)),
        ]

        selected = select_image_candidates(
            "What is visible?",
            "en",
            candidates,
            max_images=3,
        )

        self.assertEqual([item.image.frame_id for item in selected], [1, 2])

    def test_different_ocr_text_prevents_deduplication(self):
        content = scene("window")
        candidates = [
            candidate(1, "2026-11-16T12:00:00", content, ocr=("EXIT",)),
            candidate(2, "2026-11-16T12:00:01", content, ocr=("STOP",)),
        ]

        selected = select_image_candidates(
            "What text is visible?",
            "en",
            candidates,
            max_images=3,
        )

        self.assertEqual([item.image.frame_id for item in selected], [1, 2])

    def test_latest_question_keeps_newest_retrieved_distinct_scene(self):
        candidates = [
            candidate(
                1,
                "2026-11-16T10:00:00",
                scene("phone"),
                similarity=0.95,
                labels=("phone",),
            ),
            candidate(
                2,
                "2026-11-16T11:00:00",
                scene("chair"),
                similarity=0.90,
                labels=("chair",),
            ),
            candidate(
                3,
                "2026-11-16T12:00:00",
                scene("window"),
                similarity=0.80,
                labels=("phone",),
            ),
        ]

        selected = select_image_candidates(
            "Where did I last see my phone?",
            "en",
            candidates,
            max_images=3,
        )

        self.assertEqual([item.image.frame_id for item in selected], [1, 3])

    def test_latest_intent_is_supported_in_french_and_arabic(self):
        candidates = [
            candidate(1, "2026-11-16T10:00:00", scene("phone")),
            candidate(2, "2026-11-16T11:00:00", scene("chair")),
            candidate(3, "2026-11-16T12:00:00", scene("window")),
        ]

        for question, language in (
            ("Show my most recent stored observation", "en"),
            ("Où ai-je vu mon téléphone pour la dernière fois ?", "fr"),
            ("Montre mon observation la plus récente", "fr"),
            ("وين آخر مرة شفت تلفوني؟", "ar"),
            ("أظهر أحدث ملاحظة محفوظة", "ar"),
        ):
            with self.subTest(language=language):
                selected = select_image_candidates(
                    question,
                    language,
                    candidates,
                    max_images=3,
                )
                self.assertEqual(
                    [item.image.frame_id for item in selected],
                    [1, 3],
                )

    def test_context_guard_limits_three_different_scenes_to_two(self):
        candidates = [
            candidate(1, "2026-11-16T10:00:00", scene("phone")),
            candidate(2, "2026-11-16T11:00:00", scene("chair")),
            candidate(3, "2026-11-16T12:00:00", scene("window")),
        ]

        selected = select_image_candidates(
            "What is visible?",
            "en",
            candidates,
            max_images=3,
        )

        self.assertEqual([item.image.frame_id for item in selected], [1, 2])


if __name__ == "__main__":
    unittest.main()
