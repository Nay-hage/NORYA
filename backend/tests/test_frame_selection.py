import tempfile
import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np

from backend.app.core.config import (
    FRAME_DUPLICATE_HARD_REFRESH_SECONDS,
    FRAME_PHASH_DISTANCE_THRESHOLD,
    FRAME_SCENE_HISTORY_SIZE,
    FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE,
)
from backend.app.services import frame_processing
from backend.app.services.frame_selection import (
    FrameSelectionService,
    normalize_ocr_text,
)
from backend.app.services.image_quality import (
    perceptual_hash,
    perceptual_hash_distance,
)


class MutableClock:
    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value


def sample_image():
    image = np.full((256, 384), 230, dtype=np.uint8)
    cv2.rectangle(image, (30, 35), (350, 220), 40, 5)
    cv2.circle(image, (95, 125), 48, 100, -1)
    cv2.putText(
        image,
        "NORYA EXIT",
        (145, 135),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.0,
        20,
        3,
        cv2.LINE_AA,
    )
    return image


class PerceptualHashTests(unittest.TestCase):
    def test_tolerates_movement_lighting_and_jpeg_compression(self):
        original = sample_image()
        shifted = cv2.warpAffine(
            original,
            np.float32([[1, 0, 2], [0, 1, -2]]),
            (original.shape[1], original.shape[0]),
            borderMode=cv2.BORDER_REPLICATE,
        )
        brighter = cv2.convertScaleAbs(original, alpha=1.05, beta=12)
        encoded, compressed = cv2.imencode(
            ".jpg",
            original,
            [cv2.IMWRITE_JPEG_QUALITY, 40],
        )
        self.assertTrue(encoded)
        compressed = cv2.imdecode(compressed, cv2.IMREAD_GRAYSCALE)
        original_hash = perceptual_hash(original)

        for transformed in (shifted, brighter, compressed):
            self.assertLessEqual(
                perceptual_hash_distance(
                    original_hash,
                    perceptual_hash(transformed),
                ),
                FRAME_PHASH_DISTANCE_THRESHOLD,
            )


class FrameSelectionTests(unittest.TestCase):
    def setUp(self):
        self.clock = MutableClock()
        self.selector = FrameSelectionService(clock=self.clock)
        self.base_hash = np.zeros(63, dtype=bool)

    def observation(
        self,
        checksum,
        image_hash=None,
        sharpness=200.0,
        objects=("bottle",),
        text="AQUAFINA",
        confidence=0.8,
        image_width=400,
        image_height=300,
    ):
        detections = [
            {
                "label": label,
                "confidence": 0.9,
                "bbox_x_min": 80.0,
                "bbox_y_min": 40.0,
                "bbox_x_max": 280.0,
                "bbox_y_max": 240.0,
            }
            for label in objects
        ]
        return self.selector.observation(
            checksum,
            self.base_hash if image_hash is None else image_hash,
            sharpness,
            detections,
            text,
            confidence,
            image_width,
            image_height,
        )

    def accept_and_remember(self, key, observation):
        decision = self.selector.evaluate(key, observation)
        self.assertTrue(decision.accepted)
        self.selector.remember(key, observation)
        return decision

    def test_identical_and_perceptually_similar_images_are_rejected(self):
        first = self.observation("first")
        self.accept_and_remember("session", first)
        similar_hash = self.base_hash.copy()
        similar_hash[:8] = True
        duplicate = self.observation("second", image_hash=similar_hash)

        self.assertFalse(self.selector.evaluate("session", duplicate).accepted)
        self.assertTrue(self.selector.is_exact_duplicate("session", "first"))

    def test_sharper_observation_of_same_scene_is_preserved(self):
        self.accept_and_remember(
            "session",
            self.observation("soft", sharpness=120.0),
        )
        sharper = self.observation("sharp", sharpness=220.0)

        decision = self.selector.evaluate("session", sharper)

        self.assertTrue(decision.accepted)
        self.assertEqual(decision.reason, "sharper_observation")

    def test_modest_sharpness_fluctuation_does_not_duplicate_scene(self):
        self.accept_and_remember(
            "session",
            self.observation("soft", sharpness=91.0),
        )
        compression_fluctuation = self.observation(
            "slightly-sharper",
            sharpness=133.0,
        )

        decision = self.selector.evaluate(
            "session",
            compression_fluctuation,
        )

        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, "duplicate")

    def test_improved_ocr_is_preserved_but_small_errors_are_not(self):
        initial = self.observation(
            "initial",
            text=None,
            confidence=None,
        )
        self.accept_and_remember("session", initial)
        readable = self.observation("readable", text="Entrée réservée")
        decision = self.selector.evaluate("session", readable)
        self.assertTrue(decision.accepted)
        self.assertEqual(decision.reason, "ocr_change")
        self.selector.remember("session", readable)

        punctuation_noise = self.observation(
            "noise",
            text="?. Entrée récervée",
        )
        self.assertFalse(
            self.selector.evaluate("session", punctuation_noise).accepted
        )

    def test_different_french_and_arabic_text_is_preserved(self):
        french = self.observation("fr", text="Entrée réservée")
        self.accept_and_remember("session", french)
        arabic = self.observation("ar", text="مخرج الطوارئ")

        decision = self.selector.evaluate("session", arabic)

        self.assertTrue(decision.accepted)
        self.assertEqual(decision.reason, "ocr_change")
        self.assertEqual(
            normalize_ocr_text("الطوارئ مخرج"),
            normalize_ocr_text("مخرج الطوارئ"),
        )

    def test_strongly_different_same_script_text_is_preserved(self):
        entrance = self.observation("entrance", text="Main Entrance")
        self.accept_and_remember("session", entrance)
        exit_sign = self.observation("exit", text="Emergency Exit")

        decision = self.selector.evaluate("session", exit_sign)

        self.assertTrue(decision.accepted)
        self.assertEqual(decision.reason, "ocr_change")

    def test_new_object_is_preserved(self):
        bottle = self.observation("bottle")
        self.accept_and_remember("session", bottle)
        person = self.observation(
            "person",
            objects=("bottle", "person"),
        )

        decision = self.selector.evaluate("session", person)

        self.assertTrue(decision.accepted)
        self.assertEqual(decision.reason, "new_object")

    def test_temporary_detection_loss_does_not_make_object_new_again(self):
        laptop = self.observation(
            "laptop",
            objects=("laptop",),
            text=None,
        )
        self.accept_and_remember("session", laptop)
        changed_hash = self.base_hash.copy()
        changed_hash[: FRAME_PHASH_DISTANCE_THRESHOLD + 1] = True
        detection_loss = self.observation(
            "loss",
            image_hash=changed_hash,
            objects=(),
            text=None,
        )
        self.accept_and_remember("session", detection_loss)

        returned = self.observation(
            "returned",
            image_hash=changed_hash,
            objects=("laptop",),
            text=None,
        )
        decision = self.selector.evaluate("session", returned)

        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, "duplicate")

    def test_low_confidence_small_and_oversized_objects_are_ignored(self):
        first = self.observation("first", objects=("bottle",))
        self.accept_and_remember("session", first)
        unstable = self.selector.observation(
            "unstable",
            self.base_hash,
            200.0,
            [
                {
                    "label": "person",
                    "confidence": 0.64,
                    "bbox_x_min": 0.0,
                    "bbox_y_min": 60.0,
                    "bbox_x_max": 45.0,
                    "bbox_y_max": 150.0,
                },
                {
                    "label": "laptop",
                    "confidence": 0.72,
                    "bbox_x_min": 0.0,
                    "bbox_y_min": 110.0,
                    "bbox_x_max": 30.0,
                    "bbox_y_max": 270.0,
                },
                {
                    "label": "cell phone",
                    "confidence": 0.7,
                    "bbox_x_min": 0.0,
                    "bbox_y_min": 0.0,
                    "bbox_x_max": 390.0,
                    "bbox_y_max": 295.0,
                },
            ],
            "vonies",
            0.3,
            400,
            300,
        )

        decision = self.selector.evaluate("session", unstable)

        self.assertFalse(decision.accepted)

    def test_unstable_same_script_ocr_does_not_create_observations(self):
        first = self.observation(
            "first",
            objects=("bottle",),
            text="vonies",
            confidence=0.38,
        )
        self.accept_and_remember("session", first)

        for index, text in enumerate(
            ("fories", "fokies", "vonics", "Vonifs")
        ):
            candidate = self.observation(
                f"candidate-{index}",
                objects=("bottle",),
                text=text,
                confidence=0.35,
            )
            self.assertFalse(
                self.selector.evaluate("session", candidate).accepted
            )

    def test_resolution_change_is_not_a_sharpness_improvement(self):
        first = self.observation(
            "first",
            sharpness=250.0,
            image_width=360,
            image_height=480,
        )
        self.accept_and_remember("session", first)
        resized = self.observation(
            "resized",
            sharpness=900.0,
            image_width=240,
            image_height=320,
        )

        decision = self.selector.evaluate("session", resized)

        self.assertFalse(decision.accepted)

    def test_recent_return_to_known_scene_is_suppressed_until_refresh(self):
        scene_a = self.observation("a")
        self.accept_and_remember("session", scene_a)
        scene_b_hash = np.ones(63, dtype=bool)
        scene_b = self.observation(
            "b",
            image_hash=scene_b_hash,
            objects=("laptop",),
            text=None,
        )
        self.accept_and_remember("session", scene_b)

        returned = self.observation("a-return")
        decision = self.selector.evaluate("session", returned)

        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, "duplicate")

        self.clock.value = 31.0
        returned_later = self.observation("a-return-later")
        refreshed = self.selector.evaluate("session", returned_later)

        self.assertTrue(refreshed.accepted)
        self.assertEqual(refreshed.reason, "temporal_refresh")

    def test_recent_ocr_history_prevents_text_reappearing_as_new(self):
        exit_sign = self.observation("exit", text="Emergency Exit")
        self.accept_and_remember("session", exit_sign)
        entrance = self.observation("entrance", text="Main Entrance")
        self.accept_and_remember("session", entrance)

        repeated_exit = self.observation("exit-again", text="Emergency Exit")
        decision = self.selector.evaluate("session", repeated_exit)

        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, "duplicate")

    def test_sharpness_is_compared_with_best_recent_observation(self):
        soft = self.observation("soft", sharpness=100.0)
        self.accept_and_remember("session", soft)
        sharper = self.observation("sharper", sharpness=200.0)
        self.accept_and_remember("session", sharper)

        incremental = self.observation("incremental", sharpness=250.0)
        decision = self.selector.evaluate("session", incremental)

        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, "duplicate")

    def test_scene_history_is_bounded(self):
        for index in range(FRAME_SCENE_HISTORY_SIZE + 4):
            self.clock.value = float(index)
            self.selector.remember(
                "session",
                self.observation(f"frame-{index}"),
            )

        self.assertEqual(
            self.selector.history_size("session"),
            FRAME_SCENE_HISTORY_SIZE,
        )

    def test_telemetry_omits_context_and_raw_ocr(self):
        context = "private-session-access-token"
        raw_ocr = "PRIVATE ACCOUNT NUMBER 1234"
        with self.assertLogs(
            "backend.app.services.frame_selection",
            level="INFO",
        ) as logs:
            self.selector.evaluate(
                context,
                self.observation("first", text=raw_ocr),
            )

        message = logs.output[-1]
        self.assertIn("frame_selection_decision", message)
        self.assertIn('"ocr_reliable":true', message)
        self.assertNotIn(context, message)
        self.assertNotIn(raw_ocr, message)

    def test_separate_sessions_do_not_suppress_each_other(self):
        observation = self.observation("same")
        self.accept_and_remember("first-session", observation)

        decision = self.selector.evaluate("second-session", observation)

        self.assertTrue(decision.accepted)
        self.assertEqual(decision.reason, "first_observation")

    def test_extremely_similar_scene_waits_for_hard_refresh_deadline(self):
        observation = self.observation("first")
        self.accept_and_remember("session", observation)
        self.clock.value = 31.0
        refreshed = self.observation("second")

        decision = self.selector.evaluate("session", refreshed)

        self.assertFalse(decision.accepted)
        self.assertEqual(decision.reason, "duplicate")

        self.clock.value = FRAME_DUPLICATE_HARD_REFRESH_SECONDS + 1
        hard_refresh = self.selector.evaluate(
            "session",
            self.observation("third"),
        )
        self.assertTrue(hard_refresh.accepted)
        self.assertEqual(hard_refresh.reason, "temporal_refresh")

    def test_soft_refresh_boundary_preserves_meaningful_visual_change(self):
        observation = self.observation("first")
        self.accept_and_remember("session", observation)
        self.clock.value = 31.0
        changed_hash = self.base_hash.copy()
        changed_hash[: FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE + 1] = True

        decision = self.selector.evaluate(
            "session",
            self.observation("changed", image_hash=changed_hash),
        )

        self.assertTrue(decision.accepted)
        self.assertEqual(decision.reason, "temporal_refresh")
        self.assertEqual(
            decision.hash_distance,
            FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE + 1,
        )

    def test_new_object_still_wins_at_soft_refresh_similarity_boundary(self):
        observation = self.observation("first", objects=("bottle",))
        self.accept_and_remember("session", observation)
        self.clock.value = 31.0
        boundary_hash = self.base_hash.copy()
        boundary_hash[:FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE] = True

        decision = self.selector.evaluate(
            "session",
            self.observation(
                "object-change",
                image_hash=boundary_hash,
                objects=("bottle", "chair"),
            ),
        )

        self.assertTrue(decision.accepted)
        self.assertEqual(decision.reason, "new_object")


class FramePersistenceSelectionTests(unittest.TestCase):
    def test_failed_persistence_does_not_poison_duplicate_state(self):
        selector = FrameSelectionService()
        image = np.full((32, 48, 3), 127, dtype=np.uint8)
        grayscale = np.full((32, 48), 127, dtype=np.uint8)
        clock = Mock()
        clock.now.return_value = datetime(
            2026,
            11,
            23,
            tzinfo=timezone.utc,
        )

        with tempfile.TemporaryDirectory() as directory:
            def run(create_pending_frame):
                with ExitStack() as stack:
                    stack.enter_context(
                        patch.object(
                            frame_processing,
                            "CAPTURED_FRAMES",
                            Path(directory),
                        )
                    )
                    stack.enter_context(
                        patch.object(frame_processing, "datetime", clock)
                    )
                    stack.enter_context(
                        patch.object(
                            frame_processing,
                            "decode_image",
                            return_value=image,
                        )
                    )
                    stack.enter_context(
                        patch.object(
                            frame_processing,
                            "to_grayscale",
                            return_value=grayscale,
                        )
                    )
                    stack.enter_context(
                        patch.object(
                            frame_processing,
                            "sharpness_score",
                            return_value=200.0,
                        )
                    )
                    stack.enter_context(
                        patch.object(
                            frame_processing,
                            "is_blurry",
                            return_value=False,
                        )
                    )
                    stack.enter_context(
                        patch.object(
                            frame_processing,
                            "perceptual_hash",
                            return_value=np.zeros(63, dtype=bool),
                        )
                    )
                    stack.enter_context(
                        patch.object(
                            frame_processing,
                            "extract_text_details",
                            return_value=None,
                        )
                    )
                    stack.enter_context(
                        patch.object(
                            frame_processing,
                            "detect_object_details",
                            return_value=[],
                        )
                    )
                    stack.enter_context(
                        patch.object(
                            frame_processing,
                            "frame_selector",
                            selector,
                        )
                    )
                    stack.enter_context(
                        patch.object(frame_processing, "mark_frame_status")
                    )
                    stack.enter_context(create_pending_frame)
                    return frame_processing.process_frame(
                        b"same-image",
                        include_metadata=True,
                        selection_key="session",
                    )

            failed = run(
                patch.object(
                    frame_processing,
                    "create_pending_frame",
                    side_effect=RuntimeError("database unavailable"),
                )
            )
            retried = run(
                patch.object(
                    frame_processing,
                    "create_pending_frame",
                    return_value=41,
                )
            )

        self.assertFalse(failed["saved"])
        self.assertTrue(failed["processing_error"])
        self.assertTrue(retried["saved"])


if __name__ == "__main__":
    unittest.main()
