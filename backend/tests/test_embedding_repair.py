import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from backend.app.core.config import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL_NAME
from backend.app.services import embedding_repair


def unit_vector():
    return [1.0, *([0.0] * (EMBEDDING_DIMENSIONS - 1))]


def candidate(
    frame_id,
    filename,
    *,
    objects=None,
    ocr=None,
    source=None,
    vector=None,
    status="ready",
):
    has_embedding = source is not None or vector is not None
    return {
        "frame_id": frame_id,
        "filename": filename,
        "captured_at": datetime(2026, 11, 16, tzinfo=timezone.utc),
        "processing_status": status,
        "object_labels": [item["label"] for item in (objects or [])],
        "recognized_texts": [item["recognized_text"] for item in (ocr or [])],
        "object_detections": objects or [],
        "ocr_results": ocr or [],
        "embedding_id": frame_id if has_embedding else None,
        "embedding": vector if has_embedding else None,
        "embedding_source_text": source,
        "embedding_model_name": EMBEDDING_MODEL_NAME if has_embedding else None,
    }


@contextmanager
def fake_session_scope():
    yield Mock()


class EmbeddingRepairTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)
        self.capture_patch = patch.object(
            embedding_repair,
            "CAPTURED_FRAMES",
            self.directory,
        )
        self.capture_patch.start()

    def tearDown(self):
        self.capture_patch.stop()
        self.temporary_directory.cleanup()

    def _write_images(self, candidates):
        for item in candidates:
            (self.directory / item["filename"]).write_bytes(b"image")

    def test_dry_run_classifies_repairs_without_encoding_or_writing(self):
        candidates = [
            candidate(
                1,
                "missing.jpg",
                objects=[{"label": "bottle", "confidence": 0.9}],
            ),
            candidate(
                2,
                "ocr-cleanup.jpg",
                objects=[{"label": "laptop", "confidence": 0.8}],
                ocr=[{"recognized_text": "noise", "confidence": None}],
                source="Detected objects: laptop.\nRecognized text: noise.",
                vector=unit_vector(),
            ),
            candidate(
                3,
                "empty.jpg",
                ocr=[{"recognized_text": "noise", "confidence": 0.1}],
                source="Recognized text: noise.",
                vector=unit_vector(),
            ),
            candidate(
                4,
                "unchanged.jpg",
                objects=[{"label": "person", "confidence": 0.7}],
                source=(
                    "Detected objects: person.\n"
                    "Captured at: 2026-11-16T02:00:00+02:00."
                ),
                vector=unit_vector(),
            ),
            candidate(
                55,
                "manual.jpg",
                objects=[{"label": "toothbrush", "confidence": 0.5}],
            ),
        ]
        self._write_images(candidates)

        with (
            patch.object(
                embedding_repair,
                "list_frame_embedding_candidates",
                return_value=candidates,
            ),
            patch.object(embedding_repair, "embed_passage") as embed,
            patch.object(embedding_repair, "save_or_update_frame_embedding") as save,
            patch.object(embedding_repair, "delete_frame_embedding") as delete,
        ):
            result = embedding_repair.repair_frame_embeddings(dry_run=True)

        self.assertEqual(result["counts"]["create_missing"], 1)
        self.assertEqual(result["counts"]["regenerate"], 1)
        self.assertEqual(result["counts"]["remove_empty"], 1)
        self.assertEqual(result["counts"]["manual_review"], 1)
        self.assertEqual(result["skipped"]["unchanged"], 1)
        self.assertEqual(result["affected_frame_ids"], [1, 2, 3, 55])
        embed.assert_not_called()
        save.assert_not_called()
        delete.assert_not_called()

    def test_apply_uses_isolated_transactions_and_continues_after_failure(self):
        candidates = [
            candidate(
                10,
                "first.jpg",
                objects=[{"label": "bottle", "confidence": 0.9}],
            ),
            candidate(
                11,
                "second.jpg",
                objects=[{"label": "laptop", "confidence": 0.9}],
            ),
        ]
        self._write_images(candidates)
        save = Mock(side_effect=[RuntimeError("write failed"), None])

        with (
            patch.object(
                embedding_repair,
                "list_frame_embedding_candidates",
                return_value=candidates,
            ),
            patch.object(
                embedding_repair,
                "embed_passage",
                return_value=unit_vector(),
            ),
            patch.object(embedding_repair, "session_scope", fake_session_scope),
            patch.object(embedding_repair, "save_or_update_frame_embedding", save),
        ):
            result = embedding_repair.repair_frame_embeddings(dry_run=False)

        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(result["failures"][0]["frame_id"], 10)
        self.assertEqual(save.call_count, 2)

    def test_empty_and_known_misleading_metadata_are_deferred_by_default(self):
        candidates = [
            candidate(
                20,
                "empty.jpg",
                source="Recognized text: noise.",
                vector=unit_vector(),
            ),
            candidate(
                55,
                "manual.jpg",
                objects=[{"label": "toothbrush", "confidence": 0.5}],
            ),
        ]
        self._write_images(candidates)

        with (
            patch.object(
                embedding_repair,
                "list_frame_embedding_candidates",
                return_value=candidates,
            ),
            patch.object(embedding_repair, "delete_frame_embedding") as delete,
        ):
            result = embedding_repair.repair_frame_embeddings(dry_run=False)

        self.assertEqual(result["deferred"], 2)
        delete.assert_not_called()


if __name__ == "__main__":
    unittest.main()
