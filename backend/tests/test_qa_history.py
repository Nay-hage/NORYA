import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.database.models import (
    Base,
    Frame,
    PrivacySettings,
    QuestionAnswerHistory,
)
from backend.app.database.privacy_repository import list_frames_before
from backend.app.database.qa_history_repository import (
    QuestionAnswerHistoryConflict,
    apply_question_answer_retention,
    delete_question_answer_entry,
    delete_question_answer_history,
    list_question_answer_history,
    question_answer_history_preview,
    question_answer_retention_preview,
    record_question_answer,
    remove_frame_evidence_references,
)
from backend.app.database.session import engine


class QuestionAnswerHistoryRepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.connection = engine.connect()
        cls.transaction = cls.connection.begin()
        cls.schema = f"qa_history_test_{uuid4().hex}"
        cls.connection.exec_driver_sql(f'CREATE SCHEMA "{cls.schema}"')
        cls.connection.exec_driver_sql(
            f'SET LOCAL search_path TO "{cls.schema}", public'
        )
        Base.metadata.create_all(cls.connection, checkfirst=False)

    @classmethod
    def tearDownClass(cls):
        cls.transaction.rollback()
        cls.connection.close()
        engine.dispose()

    def setUp(self):
        self.session = Session(
            bind=self.connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        self.settings = PrivacySettings(
            id=1,
            visual_memory_consent=False,
            qa_history_consent=False,
        )
        self.session.add(self.settings)
        self.session.flush()

    def tearDown(self):
        self.session.rollback()
        self.session.close()

    def record(self, *, asked_at, question_type="historical", language="en"):
        return record_question_answer(
            question="Where is my phone?",
            answer="It was visible in a stored image.",
            language=language,
            question_type=question_type,
            uncertain=False,
            evidence=[{"frame_id": 48, "timestamp": asked_at.isoformat()}],
            asked_at=asked_at,
            session=self.session,
        )

    def test_explicit_consent_controls_storage(self):
        now = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)

        self.assertIsNone(self.record(asked_at=now))
        self.assertEqual(
            self.session.scalar(select(func.count(QuestionAnswerHistory.id))),
            0,
        )

        self.settings.qa_history_consent = True
        saved = self.record(asked_at=now, language="ar")

        self.assertEqual(saved["language"], "ar")
        self.assertEqual(saved["question_type"], "historical")
        self.assertEqual(saved["evidence"][0]["frame_id"], 48)

    def test_pagination_includes_historical_and_live_records(self):
        self.settings.qa_history_consent = True
        start = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)
        first = self.record(asked_at=start, language="fr")
        second = self.record(
            asked_at=start + timedelta(minutes=1),
            question_type="live",
            language="ar",
        )

        page = list_question_answer_history(
            limit=1,
            offset=0,
            session=self.session,
        )
        next_page = list_question_answer_history(
            limit=1,
            offset=1,
            session=self.session,
        )

        self.assertEqual(page["total"], 2)
        self.assertTrue(page["has_more"])
        self.assertEqual(page["items"][0]["id"], second["id"])
        self.assertEqual(page["items"][0]["question_type"], "live")
        self.assertEqual(next_page["items"][0]["id"], first["id"])

    def test_retention_is_enforced_on_write_and_explicit_apply(self):
        self.settings.qa_history_consent = True
        self.settings.qa_history_retention_days = 7
        now = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)
        self.record(asked_at=now - timedelta(days=8))
        self.record(asked_at=now)

        remaining = list_question_answer_history(
            limit=10,
            offset=0,
            session=self.session,
        )
        self.assertEqual(remaining["total"], 1)

        self.record(asked_at=now - timedelta(days=10))
        preview = question_answer_retention_preview(
            7,
            now=now,
            session=self.session,
        )
        result = apply_question_answer_retention(
            7,
            preview["count"],
            now=now,
            session=self.session,
        )
        self.assertEqual(result["deleted"], 1)

    def test_exact_retention_boundary_is_preserved(self):
        now = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)
        cutoff = now - timedelta(days=7)
        self.session.add_all(
            [
                QuestionAnswerHistory(
                    question="Older",
                    answer="Stored answer",
                    language="en",
                    question_type="historical",
                    uncertain=False,
                    evidence=[],
                    asked_at=cutoff - timedelta(microseconds=1),
                ),
                QuestionAnswerHistory(
                    question="Boundary",
                    answer="Stored answer",
                    language="en",
                    question_type="historical",
                    uncertain=False,
                    evidence=[],
                    asked_at=cutoff,
                ),
            ]
        )
        self.session.flush()

        preview = question_answer_retention_preview(
            7,
            now=now,
            session=self.session,
        )

        self.assertEqual(preview["count"], 1)

    def test_visual_retention_preserves_exact_boundary(self):
        now = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)
        cutoff = now - timedelta(days=7)
        self.session.add_all(
            [
                Frame(
                    filename="older.jpg",
                    captured_at=cutoff - timedelta(microseconds=1),
                    processing_status="ready",
                ),
                Frame(
                    filename="boundary.jpg",
                    captured_at=cutoff,
                    processing_status="ready",
                ),
            ]
        )
        self.session.flush()

        expired = list_frames_before(cutoff, session=self.session)

        self.assertEqual([frame.filename for frame in expired], ["older.jpg"])

    def test_deleted_frame_references_are_pruned_without_deleting_history(self):
        self.settings.qa_history_consent = True
        now = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)
        entry = record_question_answer(
            question="What was visible?",
            answer="Two stored observations were used.",
            language="en",
            question_type="historical",
            uncertain=False,
            evidence=[{"frame_id": 48}, {"frame_id": 49}],
            asked_at=now,
            session=self.session,
        )

        result = remove_frame_evidence_references(
            [48],
            session=self.session,
        )
        remaining = self.session.get(QuestionAnswerHistory, entry["id"])

        self.assertEqual(result["updated_entries"], 1)
        self.assertEqual(result["removed_references"], 1)
        self.assertEqual(remaining.evidence, [{"frame_id": 49}])

    def test_individual_and_complete_deletion_are_count_safe(self):
        self.settings.qa_history_consent = True
        now = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)
        first = self.record(asked_at=now)
        self.record(asked_at=now + timedelta(minutes=1))

        self.assertTrue(
            delete_question_answer_entry(first["id"], session=self.session)
        )
        self.assertFalse(
            delete_question_answer_entry(first["id"], session=self.session)
        )
        preview = question_answer_history_preview(session=self.session)

        with self.assertRaises(QuestionAnswerHistoryConflict):
            delete_question_answer_history(
                preview["count"] + 1,
                session=self.session,
            )

        result = delete_question_answer_history(
            preview["count"],
            session=self.session,
        )
        self.assertEqual(result["deleted"], 1)


if __name__ == "__main__":
    unittest.main()
