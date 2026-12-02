import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from backend.app.core.config import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL_NAME
from backend.app.services import embedding_backfill


def candidate(frame_id, filename, *, status="ready", labels=None, source=None):
    labels = labels or []
    return {
        "frame_id": frame_id,
        "filename": filename,
        "captured_at": datetime(2026, 11, 16, tzinfo=timezone.utc),
        "processing_status": status,
        "object_labels": labels,
        "object_detections": [
            {"label": label, "confidence": 0.9} for label in labels
        ],
        "recognized_texts": [],
        "ocr_results": [],
        "embedding_id": 1 if source else None,
        "embedding": None,
        "embedding_source_text": source,
        "embedding_model_name": EMBEDDING_MODEL_NAME if source else None,
    }


class EmbeddingBackfillTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.directory = Path(self.temporary_directory.name)
        self.capture_patch = patch.object(
            embedding_backfill, "CAPTURED_FRAMES", self.directory
        )
        self.capture_patch.start()

    def tearDown(self):
        self.capture_patch.stop()
        self.temporary_directory.cleanup()

    def test_dry_run_filters_without_loading_model_or_writing(self):
        (self.directory / "eligible.jpg").write_bytes(b"image")
        (self.directory / "empty.jpg").write_bytes(b"image")
        candidates = [
            candidate(1, "eligible.jpg", labels=["person"]),
            candidate(2, "missing.jpg", labels=["person"]),
            candidate(3, "empty.jpg"),
            candidate(4, "pending.jpg", status="pending", labels=["person"]),
        ]

        with (
            patch.object(
                embedding_backfill,
                "list_frame_embedding_candidates",
                return_value=candidates,
            ),
            patch.object(embedding_backfill, "embed_passage") as embed,
            patch.object(embedding_backfill, "save_or_update_frame_embedding") as save,
        ):
            result = embedding_backfill.backfill_frame_embeddings(dry_run=True)

        self.assertEqual(result["eligible"], 1)
        self.assertEqual(result["processed"], 0)
        self.assertEqual(result["skipped"], 3)
        embed.assert_not_called()
        save.assert_not_called()

    def test_actual_run_skips_unchanged_and_isolates_failures(self):
        for filename in ("new.jpg", "unchanged.jpg", "failed.jpg"):
            (self.directory / filename).write_bytes(b"image")

        unchanged = candidate(2, "unchanged.jpg", labels=["book"])
        unchanged["embedding_source_text"] = (
            "Detected objects: book.\nCaptured at: 2026-11-16T02:00:00+02:00."
        )
        unchanged["embedding_model_name"] = EMBEDDING_MODEL_NAME
        candidates = [
            candidate(1, "new.jpg", labels=["person"]),
            unchanged,
            candidate(3, "failed.jpg", labels=["clock"]),
        ]
        unit_vector = [1.0, *([0.0] * (EMBEDDING_DIMENSIONS - 1))]
        save = Mock(side_effect=[None, RuntimeError("database error")])
        errors = []

        with (
            patch.object(
                embedding_backfill,
                "list_frame_embedding_candidates",
                return_value=candidates,
            ),
            patch.object(
                embedding_backfill,
                "embed_passage",
                return_value=unit_vector,
            ) as embed,
            patch.object(
                embedding_backfill, "save_or_update_frame_embedding", save
            ),
        ):
            result = embedding_backfill.backfill_frame_embeddings(
                report_error=lambda frame_id, error: errors.append((frame_id, error))
            )

        self.assertEqual(result["eligible"], 3)
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["failed"], 1)
        self.assertEqual(result["skip_reasons"]["unchanged"], 1)
        self.assertEqual(embed.call_count, 2)
        self.assertEqual(errors[0][0], 3)


if __name__ == "__main__":
    unittest.main()
