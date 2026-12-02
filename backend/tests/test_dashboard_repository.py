import tempfile
import unittest
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy.orm import Session

from backend.app.database import repository
from backend.app.database.models import Base, Frame, OCRResult, ObjectDetection
from backend.app.database.session import engine


class DashboardRepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.connection = engine.connect()
        cls.transaction = cls.connection.begin()
        cls.schema = f"dashboard_test_{uuid4().hex}"
        cls.connection.exec_driver_sql(f'CREATE SCHEMA "{cls.schema}"')
        cls.connection.exec_driver_sql(
            f'SET LOCAL search_path TO "{cls.schema}", public'
        )
        Base.metadata.create_all(cls.connection, checkfirst=False)
        cls.stack = ExitStack()
        cls.directory = Path(
            cls.stack.enter_context(tempfile.TemporaryDirectory())
        )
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

    def test_overview_counts_frames_detections_and_recent_captures(self):
        now = datetime(2026, 11, 22, 12, tzinfo=timezone.utc)
        recent = Frame(
            id=-501,
            filename="recent.jpg",
            captured_at=now - timedelta(hours=2),
            processing_status="ready",
        )
        recent.object_detections.extend(
            [
                ObjectDetection(label="bottle", confidence=0.9),
                ObjectDetection(label="bottle", confidence=0.8),
            ]
        )
        old = Frame(
            id=-502,
            filename="old.jpg",
            captured_at=now - timedelta(days=3),
            processing_status="missing",
        )
        old.object_detections.append(
            ObjectDetection(label="person", confidence=0.75)
        )
        pending = Frame(
            id=-503,
            filename="pending.jpg",
            captured_at=now - timedelta(hours=1),
            processing_status="pending",
        )
        self.session.add_all([recent, old, pending])
        self.session.flush()

        result = repository.get_dashboard_overview(
            session=self.session,
            now=now,
        )

        self.assertEqual(result["total_frames"], 3)
        self.assertEqual(result["total_detections"], 3)
        self.assertEqual(result["distinct_objects"], 2)
        self.assertEqual(result["recent_captures"], 2)
        self.assertEqual(result["latest_capture"], pending.captured_at)

    def test_timeline_excludes_pending_and_reports_missing_images(self):
        start = datetime(2026, 11, 22, tzinfo=timezone.utc)
        newest = Frame(
            id=-511,
            filename="newest.jpg",
            captured_at=start + timedelta(hours=2),
            processing_status="ready",
        )
        newest.object_detections.append(
            ObjectDetection(label="laptop", confidence=0.91)
        )
        newest.ocr_results.append(
            OCRResult(recognized_text="NORYA", language="en")
        )
        older = Frame(
            id=-512,
            filename="missing.jpg",
            captured_at=start,
            processing_status="missing",
        )
        pending = Frame(
            id=-513,
            filename="pending.jpg",
            captured_at=start + timedelta(hours=3),
            processing_status="pending",
        )
        self.session.add_all([newest, older, pending])
        self.session.flush()
        (self.directory / "newest.jpg").write_bytes(b"image")

        first_page = repository.list_dashboard_frames(
            limit=1,
            offset=0,
            session=self.session,
        )
        second_page = repository.list_dashboard_frames(
            limit=1,
            offset=1,
            session=self.session,
        )

        self.assertEqual(first_page["total"], 2)
        self.assertTrue(first_page["has_more"])
        self.assertEqual(first_page["items"][0]["id"], -511)
        self.assertEqual(first_page["items"][0]["objects"], "laptop")
        self.assertEqual(first_page["items"][0]["recognized_text"], "NORYA")
        self.assertTrue(first_page["items"][0]["image_available"])
        self.assertNotIn("filename", first_page["items"][0])
        self.assertEqual(second_page["items"][0]["id"], -512)
        self.assertFalse(second_page["items"][0]["image_available"])
        self.assertFalse(second_page["has_more"])


if __name__ == "__main__":
    unittest.main()
