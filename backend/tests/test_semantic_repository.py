import tempfile
import unittest
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from backend.app.core.config import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL_NAME
from backend.app.database import repository
from backend.app.database.models import (
    Base,
    Frame,
    FrameEmbedding,
    OCRResult,
    ObjectDetection,
)
from backend.app.database.session import engine


def vector(first=0.0, second=0.0):
    return [first, second, *([0.0] * (EMBEDDING_DIMENSIONS - 2))]


class SemanticRepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.connection = engine.connect()
        cls.transaction = cls.connection.begin()
        cls.schema = f"semantic_test_{uuid4().hex}"
        cls.connection.exec_driver_sql(f'CREATE SCHEMA "{cls.schema}"')
        cls.connection.exec_driver_sql(
            f'SET LOCAL search_path TO "{cls.schema}", public'
        )
        Base.metadata.create_all(cls.connection, checkfirst=False)
        cls.stack = ExitStack()
        cls.directory = Path(cls.stack.enter_context(tempfile.TemporaryDirectory()))
        cls.stack.enter_context(
            patch.object(repository, "CAPTURED_FRAMES", cls.directory)
        )

    @classmethod
    def tearDownClass(cls):
        cls.transaction.rollback()
        cls.connection.close()
        engine.dispose()
        cls.stack.close()

    def setUp(self):
        self.session = Session(
            bind=self.connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )

    def tearDown(self):
        self.session.rollback()
        self.session.close()

    def add_frame(
        self,
        frame_id,
        filename,
        status="ready",
        captured_at=None,
    ):
        frame = Frame(
            id=frame_id,
            filename=filename,
            captured_at=captured_at or datetime.now(timezone.utc),
            processing_status=status,
        )
        self.session.add(frame)
        self.session.flush()
        return frame

    def add_embedding(self, embedding_id, frame_id, value, source_text):
        item = FrameEmbedding(
            id=embedding_id,
            frame_id=frame_id,
            embedding=value,
            source_text=source_text,
            model_name=EMBEDDING_MODEL_NAME,
        )
        self.session.add(item)
        self.session.flush()
        return item

    def test_embedding_storage_update_and_retrieval(self):
        self.add_frame(-101, "stored.jpg")
        self.add_embedding(-201, -101, vector(1.0, 0.0), "old text")

        saved = repository.save_or_update_frame_embedding(
            -101,
            vector(0.0, 1.0),
            "updated text",
            EMBEDDING_MODEL_NAME,
            session=self.session,
        )
        retrieved = repository.get_frame_embedding(-101, session=self.session)

        self.assertEqual(saved["id"], -201)
        self.assertEqual(retrieved["source_text"], "updated text")
        self.assertEqual(retrieved["embedding"], vector(0.0, 1.0))

    def test_exact_cosine_ranking_and_frame_filters(self):
        cases = [
            (-111, -211, "best.jpg", "ready", vector(1.0, 0.0), True),
            (-112, -212, "second.jpg", "ready", vector(0.8, 0.6), True),
            (-113, -213, "missing.jpg", "ready", vector(1.0, 0.0), False),
            (-114, -214, "pending.jpg", "pending", vector(1.0, 0.0), True),
        ]

        for frame_id, embedding_id, filename, status, value, create_file in cases:
            self.add_frame(frame_id, filename, status)
            self.add_embedding(embedding_id, frame_id, value, filename)

            if create_file:
                (self.directory / filename).write_bytes(b"test")

        results = repository.semantic_search(
            vector(1.0, 0.0), limit=10, session=self.session
        )

        self.assertEqual([item["id"] for item in results], [-111, -112])
        self.assertGreater(results[0]["similarity"], results[1]["similarity"])

    def test_chronological_search_includes_unembedded_ready_frames(self):
        start = datetime(2026, 11, 25, tzinfo=timezone.utc)
        cases = (
            (-161, "older-unembedded.jpg", "ready", start, True, False),
            (
                -162,
                "newer-embedded.jpg",
                "ready",
                start + timedelta(hours=2),
                True,
                True,
            ),
            (
                -163,
                "missing.jpg",
                "ready",
                start + timedelta(hours=3),
                False,
                False,
            ),
            (
                -164,
                "pending.jpg",
                "pending",
                start + timedelta(hours=4),
                True,
                False,
            ),
            (
                -165,
                "upper-boundary.jpg",
                "ready",
                start + timedelta(days=1),
                True,
                False,
            ),
        )

        for index, case in enumerate(cases):
            frame_id, filename, status, captured_at, create_file, embedded = case
            self.add_frame(
                frame_id,
                filename,
                status=status,
                captured_at=captured_at,
            )
            if embedded:
                self.add_embedding(
                    -261 - index,
                    frame_id,
                    vector(1.0, 0.0),
                    filename,
                )
            if create_file:
                (self.directory / filename).write_bytes(b"test")

        results = repository.chronological_search(
            limit=10,
            session=self.session,
            captured_from=start,
            captured_before=start + timedelta(days=1),
        )

        self.assertEqual([item["id"] for item in results], [-162, -161])
        self.assertEqual([item["similarity"] for item in results], [0.0, 0.0])
        self.assertIsNone(results[1]["source_text"])
        self.assertIsNone(results[1]["model_name"])

    def test_database_cascade_deletes_embedding(self):
        self.add_frame(-121, "cascade.jpg")
        self.add_embedding(-221, -121, vector(1.0, 0.0), "cascade")
        self.session.execute(delete(Frame).where(Frame.id == -121))
        self.session.flush()

        remaining = self.session.scalar(
            select(func.count(FrameEmbedding.id)).where(
                FrameEmbedding.frame_id == -121
            )
        )
        self.assertEqual(remaining, 0)

    def test_semantic_results_include_structured_detection_and_ocr_metadata(self):
        frame = self.add_frame(-131, "metadata.jpg")
        frame.object_detections.append(
            ObjectDetection(label="person", confidence=0.91)
        )
        frame.ocr_results.append(
            OCRResult(
                recognized_text="EXIT",
                language="en",
                confidence=0.88,
            )
        )
        self.add_embedding(-231, -131, vector(1.0, 0.0), "metadata")
        (self.directory / "metadata.jpg").write_bytes(b"test")
        self.session.flush()

        results = repository.semantic_search(
            vector(1.0, 0.0), limit=1, session=self.session
        )

        self.assertEqual(
            results[0]["object_detections"],
            [{"label": "person", "confidence": 0.91}],
        )
        self.assertEqual(
            results[0]["ocr_results"],
            [
                {
                    "recognized_text": "EXIT",
                    "language": "en",
                    "confidence": 0.88,
                }
            ],
        )

    def test_timestamp_bounds_are_applied_before_semantic_ranking(self):
        start = datetime(2026, 11, 21, tzinfo=timezone.utc)
        cases = (
            (-141, -241, "before.jpg", start - timedelta(seconds=1)),
            (-142, -242, "inside.jpg", start + timedelta(hours=2)),
            (-143, -243, "boundary.jpg", start + timedelta(days=1)),
        )

        for frame_id, embedding_id, filename, captured_at in cases:
            self.add_frame(
                frame_id,
                filename,
                captured_at=captured_at,
            )
            self.add_embedding(
                embedding_id,
                frame_id,
                vector(1.0, 0.0),
                filename,
            )
            (self.directory / filename).write_bytes(b"test")

        results = repository.semantic_search(
            vector(1.0, 0.0),
            limit=10,
            session=self.session,
            captured_from=start,
            captured_before=start + timedelta(days=1),
        )

        self.assertEqual([item["id"] for item in results], [-142])

    def test_recency_orders_the_semantically_relevant_candidate_set(self):
        old_time = datetime(2026, 11, 16, tzinfo=timezone.utc)
        new_time = datetime(2026, 11, 21, tzinfo=timezone.utc)
        self.add_frame(-151, "strong-old.jpg", captured_at=old_time)
        self.add_embedding(
            -251,
            -151,
            vector(1.0, 0.0),
            "strong old",
        )
        self.add_frame(-152, "relevant-new.jpg", captured_at=new_time)
        self.add_embedding(
            -252,
            -152,
            vector(0.8, 0.6),
            "relevant new",
        )
        (self.directory / "strong-old.jpg").write_bytes(b"old")
        (self.directory / "relevant-new.jpg").write_bytes(b"new")

        results = repository.semantic_search(
            vector(1.0, 0.0),
            limit=2,
            session=self.session,
            prioritize_recency=True,
        )

        self.assertEqual([item["id"] for item in results], [-152, -151])
        self.assertGreater(results[1]["similarity"], results[0]["similarity"])

    def test_recency_can_consider_more_candidates_than_returned_images(self):
        old_time = datetime(2026, 11, 16, tzinfo=timezone.utc)
        new_time = datetime(2026, 11, 21, tzinfo=timezone.utc)
        self.add_frame(-161, "best-old.jpg", captured_at=old_time)
        self.add_embedding(-261, -161, vector(1.0, 0.0), "best old")
        self.add_frame(-162, "newer-relevant.jpg", captured_at=new_time)
        self.add_embedding(
            -262,
            -162,
            vector(0.8, 0.6),
            "newer relevant",
        )
        (self.directory / "best-old.jpg").write_bytes(b"old")
        (self.directory / "newer-relevant.jpg").write_bytes(b"new")

        results = repository.semantic_search(
            vector(1.0, 0.0),
            limit=1,
            candidate_limit=2,
            session=self.session,
            prioritize_recency=True,
        )

        self.assertEqual([item["id"] for item in results], [-162])


if __name__ == "__main__":
    unittest.main()
