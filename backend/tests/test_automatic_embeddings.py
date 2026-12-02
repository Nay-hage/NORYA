import asyncio
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from backend.app.core.config import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL_NAME
from backend.app.services import automatic_embeddings, frame_processing
from backend.app.services.frame_selection import FrameSelectionService


class AutomaticEmbeddingGenerationTests(unittest.TestCase):
    def test_generates_and_stores_embedding_with_shared_e5_service(self):
        description = "Detected objects: person."
        vector = [1.0, *([0.0] * (EMBEDDING_DIMENSIONS - 1))]

        with (
            patch.object(
                automatic_embeddings,
                "get_frame_embedding",
                return_value=None,
            ),
            patch.object(
                automatic_embeddings,
                "embed_passage",
                return_value=vector,
            ) as embed,
            patch.object(
                automatic_embeddings,
                "save_or_update_frame_embedding",
            ) as save,
        ):
            generated = automatic_embeddings.generate_frame_embedding(
                41,
                description,
            )

        self.assertTrue(generated)
        embed.assert_called_once_with(description)
        save.assert_called_once_with(
            41,
            vector,
            description,
            EMBEDDING_MODEL_NAME,
        )

    def test_existing_matching_embedding_is_not_generated_twice(self):
        description = "Recognized text: Exit."
        existing = {
            "source_text": description,
            "model_name": EMBEDDING_MODEL_NAME,
        }

        with (
            patch.object(
                automatic_embeddings,
                "get_frame_embedding",
                return_value=existing,
            ),
            patch.object(automatic_embeddings, "embed_passage") as embed,
            patch.object(
                automatic_embeddings,
                "save_or_update_frame_embedding",
            ) as save,
        ):
            generated = automatic_embeddings.generate_frame_embedding(
                41,
                description,
            )

        self.assertFalse(generated)
        embed.assert_not_called()
        save.assert_not_called()


class AutomaticEmbeddingQueueTests(unittest.IsolatedAsyncioTestCase):
    async def test_empty_description_is_not_queued(self):
        generator = Mock()
        service = automatic_embeddings.AutomaticEmbeddingService(
            generator=generator
        )

        queued = await service.enqueue(41, None)

        self.assertFalse(queued)
        generator.assert_not_called()
        await service.shutdown()

    async def test_duplicate_pending_frame_is_queued_once(self):
        started = threading.Event()
        release = threading.Event()

        def generate(frame_id, description):
            started.set()
            release.wait(timeout=2)

        generator = Mock(side_effect=generate)
        service = automatic_embeddings.AutomaticEmbeddingService(
            queue_size=2,
            generator=generator,
        )

        try:
            first = await service.enqueue(41, "Detected objects: person.")
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            duplicate = await service.enqueue(
                41,
                "Detected objects: person.",
            )
            release.set()
            await asyncio.wait_for(service.wait_until_idle(), timeout=2)

            self.assertTrue(first)
            self.assertFalse(duplicate)
            generator.assert_called_once_with(
                41,
                "Detected objects: person.",
            )
        finally:
            release.set()
            await service.shutdown()

    async def test_generation_failure_does_not_escape_worker(self):
        generator = Mock(side_effect=RuntimeError("embedding failed"))
        service = automatic_embeddings.AutomaticEmbeddingService(
            generator=generator
        )

        with self.assertLogs(automatic_embeddings.logger, level="ERROR"):
            self.assertTrue(
                await service.enqueue(41, "Detected objects: person.")
            )
            await asyncio.wait_for(service.wait_until_idle(), timeout=2)

        self.assertIsNotNone(service._worker)
        self.assertFalse(service._worker.done())
        await service.shutdown()

    async def test_shutdown_rejects_new_work_while_draining(self):
        started = threading.Event()
        release = threading.Event()

        def generate(frame_id, description):
            started.set()
            release.wait(timeout=2)

        service = automatic_embeddings.AutomaticEmbeddingService(
            generator=generate
        )

        try:
            self.assertTrue(
                await service.enqueue(41, "Detected objects: person.")
            )
            self.assertTrue(await asyncio.to_thread(started.wait, 1))
            shutdown = asyncio.create_task(service.shutdown())
            await asyncio.sleep(0)

            self.assertFalse(
                await service.enqueue(42, "Detected objects: book.")
            )
            release.set()
            await asyncio.wait_for(shutdown, timeout=2)
        finally:
            release.set()
            if service._worker is not None:
                await service.shutdown()


class FrameProcessingEmbeddingMetadataTests(unittest.TestCase):
    def process_frame(self, ocr_details, detection_details):
        image = np.full((24, 32, 3), 127, dtype=np.uint8)
        grayscale = np.full((24, 32), 127, dtype=np.uint8)
        captured_at = datetime(2026, 11, 17, 12, 0, tzinfo=timezone.utc)
        clock = Mock()
        clock.now.return_value = captured_at

        with tempfile.TemporaryDirectory() as directory:
            with (
                patch.object(
                    frame_processing,
                    "CAPTURED_FRAMES",
                    Path(directory),
                ),
                patch.object(frame_processing, "datetime", clock),
                patch.object(
                    frame_processing,
                    "decode_image",
                    return_value=image,
                ),
                patch.object(
                    frame_processing,
                    "to_grayscale",
                    return_value=grayscale,
                ),
                patch.object(frame_processing, "is_blurry", return_value=False),
                patch.object(
                    frame_processing,
                    "sharpness_score",
                    return_value=200.0,
                ),
                patch.object(
                    frame_processing,
                    "perceptual_hash",
                    return_value=np.zeros(63, dtype=bool),
                ),
                patch.object(
                    frame_processing,
                    "frame_selector",
                    FrameSelectionService(),
                ),
                patch.object(
                    frame_processing,
                    "extract_text_details",
                    return_value=ocr_details,
                ),
                patch.object(
                    frame_processing,
                    "detect_object_details",
                    return_value=detection_details,
                ),
                patch.object(
                    frame_processing,
                    "create_pending_frame",
                    return_value=41,
                ),
                patch.object(frame_processing, "mark_frame_status"),
            ):
                return frame_processing.process_frame(
                    b"encoded-image",
                    include_metadata=True,
                )

    def test_accepted_frame_builds_description_from_yolo_and_ocr(self):
        result = self.process_frame(
            {
                "recognized_text": "Emergency Exit",
                "language": "en",
                "confidence": 0.91,
            },
            [
                {
                    "label": "person",
                    "confidence": 0.85,
                    "bbox_x_min": 1.0,
                    "bbox_y_min": 2.0,
                    "bbox_x_max": 10.0,
                    "bbox_y_max": 20.0,
                }
            ],
        )

        self.assertTrue(result["saved"])
        self.assertEqual(result["frame_id"], 41)
        self.assertEqual(
            result["embedding_description"],
            "Detected objects: person.\n"
            "Recognized text: Emergency Exit.\n"
            "Captured at: 2026-11-17T14:00:00+02:00.",
        )
        self.assertEqual(result["object_detections"][0]["label"], "person")
        self.assertEqual(
            result["ocr_results"],
            [
                {
                    "recognized_text": "Emergency Exit",
                    "language": "en",
                    "confidence": 0.91,
                }
            ],
        )

    def test_accepted_frame_without_searchable_metadata_has_no_description(self):
        result = self.process_frame(None, [])

        self.assertTrue(result["saved"])
        self.assertIsNone(result["embedding_description"])

    def test_low_confidence_ocr_is_excluded_from_embedding_description(self):
        result = self.process_frame(
            {
                "recognized_text": "٢٧ ٧٠",
                "language": "ar",
                "confidence": 0.159,
            },
            [
                {
                    "label": "laptop",
                    "confidence": 0.81,
                    "bbox_x_min": 1.0,
                    "bbox_y_min": 2.0,
                    "bbox_x_max": 10.0,
                    "bbox_y_max": 20.0,
                }
            ],
        )

        self.assertTrue(result["saved"])
        self.assertNotIn("Recognized text", result["embedding_description"])
        self.assertNotIn("٢٧ ٧٠", result["embedding_description"])
        self.assertIn("Detected objects: laptop.", result["embedding_description"])


if __name__ == "__main__":
    unittest.main()
