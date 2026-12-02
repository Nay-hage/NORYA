import base64
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL_NAME
from backend.app.database.models import (
    Base,
    Frame,
    FrameEmbedding,
    OCRResult,
    ObjectDetection,
    PrivacySettings,
    QuestionAnswerHistory,
)
from backend.app.database.session import engine
from backend.app.services.data_management import (
    DataManagementError,
    RestoreRecoveryError,
    _write_restore_journal,
    create_backup,
    recover_interrupted_restores,
    restore_backup,
    validate_backup,
)


SCHEMA_REVISION = "20261128_05"


def jpeg_bytes(color=(80, 120, 160)):
    output = io.BytesIO()
    Image.new("RGB", (16, 12), color).save(output, format="JPEG")
    return output.getvalue()


def session_factory(connection):
    return lambda: Session(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )


def initialize_schema(connection, schema):
    connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
    connection.exec_driver_sql(
        f'SET LOCAL search_path TO "{schema}", public'
    )
    Base.metadata.create_all(connection, checkfirst=False)
    connection.exec_driver_sql(
        "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"
    )
    connection.exec_driver_sql(
        "INSERT INTO alembic_version (version_num) VALUES (%s)",
        (SCHEMA_REVISION,),
    )


class BackupV2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.connection = engine.connect()
        cls.transaction = cls.connection.begin()
        cls.schema = f"backup_v2_source_{uuid4().hex}"
        initialize_schema(cls.connection, cls.schema)
        cls.images_directory = tempfile.TemporaryDirectory()
        cls.images = Path(cls.images_directory.name)
        payload = jpeg_bytes()
        (cls.images / "present.jpg").write_bytes(payload)
        captured_at = datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)
        with session_factory(cls.connection)() as session:
            session.add(
                PrivacySettings(
                    id=1,
                    visual_memory_consent=True,
                    retention_days=90,
                    qa_history_consent=True,
                    qa_history_retention_days=30,
                )
            )
            present = Frame(
                id=1,
                filename="present.jpg",
                captured_at=captured_at,
                processing_status="ready",
                image_width=16,
                image_height=12,
                file_size=len(payload),
                checksum=hashlib.sha256(payload).hexdigest(),
                created_at=captured_at,
            )
            present.object_detections.append(
                ObjectDetection(
                    id=1,
                    label="person",
                    confidence=0.9,
                    bbox_x_min=1,
                    bbox_y_min=1,
                    bbox_x_max=10,
                    bbox_y_max=11,
                    created_at=captured_at,
                )
            )
            present.ocr_results.append(
                OCRResult(
                    id=1,
                    recognized_text="Entrée مرحبا",
                    language="fr",
                    confidence=0.8,
                    created_at=captured_at,
                )
            )
            present.semantic_embedding = FrameEmbedding(
                id=1,
                embedding=[1.0, *([0.0] * (EMBEDDING_DIMENSIONS - 1))],
                source_text="Detected objects: person.",
                model_name=EMBEDDING_MODEL_NAME,
                created_at=captured_at,
                updated_at=captured_at,
            )
            missing = Frame(
                id=2,
                filename="missing.jpg",
                captured_at=captured_at,
                processing_status="missing",
                created_at=captured_at,
            )
            missing.ocr_results.append(
                OCRResult(
                    id=2,
                    recognized_text="ancien texte",
                    language="fr",
                    confidence=None,
                    created_at=captured_at,
                )
            )
            session.add_all([present, missing])
            session.add_all(
                [
                    QuestionAnswerHistory(
                        id=1,
                        question="ماذا رأيت؟",
                        answer="ظهر شخص في صورة محفوظة.",
                        language="ar",
                        question_type="historical",
                        uncertain=False,
                        evidence=[
                            {
                                "frame_id": 1,
                                "timestamp": captured_at.isoformat(),
                                "similarity": 0.91,
                            }
                        ],
                        asked_at=captured_at,
                    ),
                    QuestionAnswerHistory(
                        id=2,
                        question="Qu'ai-je vu ?",
                        answer="La preuve visuelle n'est plus disponible.",
                        language="fr",
                        question_type="historical",
                        uncertain=True,
                        evidence=[
                            {
                                "frame_id": 999,
                                "timestamp": "2026-11-27T10:00:00",
                                "similarity": 0.5,
                            }
                        ],
                        asked_at=captured_at,
                    ),
                    QuestionAnswerHistory(
                        id=3,
                        question="What is in front of me?",
                        answer="The temporary live image showed a person.",
                        language="en",
                        question_type="live",
                        uncertain=False,
                        evidence=[
                            {
                                "frame_id": None,
                                "captured_at": captured_at.isoformat(),
                            }
                        ],
                        asked_at=captured_at,
                    ),
                ]
            )
            session.commit()
        archive, cls.manifest = create_backup(
            session_factory=session_factory(cls.connection),
            image_directory=cls.images,
        )
        try:
            cls.archive = archive.read_bytes()
        finally:
            archive.unlink(missing_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.images_directory.cleanup()
        cls.transaction.rollback()
        cls.connection.close()
        engine.dispose()

    @contextmanager
    def destination(self):
        connection = engine.connect()
        transaction = connection.begin()
        schema = f"backup_v2_destination_{uuid4().hex}"
        initialize_schema(connection, schema)
        try:
            yield connection, session_factory(connection)
        finally:
            transaction.rollback()
            connection.close()

    def mutate_archive(self, mutator):
        with zipfile.ZipFile(io.BytesIO(self.archive)) as source:
            manifest = json.loads(source.read("manifest.json"))
            data = json.loads(source.read("data.json"))
            files = {
                name: source.read(name)
                for name in source.namelist()
                if name != "manifest.json"
            }
        mutator(manifest, data, files)
        data_bytes = json.dumps(
            data,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        files["data.json"] = data_bytes
        manifest["files"] = {
            name: {
                "sha256": hashlib.sha256(payload).hexdigest(),
                "size": len(payload),
            }
            for name, payload in files.items()
        }
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest))
            for name, payload in files.items():
                archive.writestr(name, payload)
        return output.getvalue()

    def test_default_export_is_complete_v2(self):
        report = validate_backup(self.archive)
        self.assertEqual(self.manifest["version"], 2)
        self.assertTrue(report["valid"])
        self.assertTrue(report["restorable"])
        self.assertEqual(report["frames"], 2)
        self.assertEqual(report["images"], 1)
        self.assertEqual(report["question_answers"], 3)
        self.assertEqual(report["missing_images"], ["missing.jpg"])
        self.assertTrue(report["privacy_snapshot_included"])
        with zipfile.ZipFile(io.BytesIO(self.archive)) as archive:
            data = json.loads(archive.read("data.json"))
        states = {item["filename"]: item["image_state"] for item in data["frames"]}
        self.assertEqual(states, {"present.jpg": "present", "missing.jpg": "missing"})
        self.assertEqual(
            data["question_answer_history"][1]["evidence_availability"][0]["state"],
            "unavailable",
        )
        self.assertEqual(
            data["question_answer_history"][2]["evidence_availability"][0]["state"],
            "not_persisted",
        )

    def test_fixed_v1_fixture_remains_valid_and_restorable(self):
        fixture = Path(__file__).parent / "fixtures" / "backup_v1_empty.zip.b64"
        content = base64.b64decode(fixture.read_text(encoding="ascii"))
        report = validate_backup(content)
        self.assertTrue(report["valid"])
        self.assertTrue(report["restorable"])
        self.assertEqual(report["format_version"], 1)
        with self.destination() as (_, factory):
            with tempfile.TemporaryDirectory() as directory:
                result = restore_backup(
                    content,
                    session_factory=factory,
                    image_directory=Path(directory),
                )
        self.assertEqual(result["restored_frames"], 0)
        self.assertEqual(result["restored_question_answers"], 0)

    def test_v2_restore_preserves_missing_frames_qa_and_destination_privacy(self):
        with self.destination() as (connection, factory):
            with factory() as session:
                session.add(
                    PrivacySettings(
                        id=1,
                        visual_memory_consent=False,
                    face_blurring_enabled=False,
                        retention_days=7,
                        qa_history_consent=False,
                        qa_history_retention_days=90,
                    )
                )
                session.commit()
            with tempfile.TemporaryDirectory() as directory:
                images = Path(directory)
                result = restore_backup(
                    self.archive,
                    session_factory=factory,
                    image_directory=images,
                )
                self.assertTrue((images / "present.jpg").is_file())
                self.assertFalse((images / "missing.jpg").exists())
                with factory() as session:
                    frames = list(session.scalars(select(Frame).order_by(Frame.id)))
                    qas = list(
                        session.scalars(
                            select(QuestionAnswerHistory).order_by(
                                QuestionAnswerHistory.id
                            )
                        )
                    )
                    privacy = session.get(PrivacySettings, 1)
                    self.assertEqual([frame.processing_status for frame in frames], ["ready", "missing"])
                    self.assertEqual(frames[0].captured_at, datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc))
                    self.assertEqual(frames[1].captured_at, datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc))
                    self.assertEqual(frames[0].object_detections[0].label, "person")
                    self.assertEqual(frames[0].object_detections[0].bbox_x_max, 10)
                    self.assertEqual(frames[0].ocr_results[0].recognized_text, "Entrée مرحبا")
                    self.assertEqual(
                        list(frames[0].semantic_embedding.embedding),
                        [1.0, *([0.0] * (EMBEDDING_DIMENSIONS - 1))],
                    )
                    self.assertEqual(
                        frames[0].semantic_embedding.model_name,
                        EMBEDDING_MODEL_NAME,
                    )
                    self.assertEqual([entry.language for entry in qas], ["ar", "fr", "en"])
                    self.assertEqual(qas[0].question, "ماذا رأيت؟")
                    self.assertEqual(qas[0].asked_at, datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc))
                    self.assertEqual(qas[1].evidence[0]["frame_id"], 999)
                    self.assertEqual(
                        qas[1].evidence[0]["timestamp"],
                        "2026-11-27T10:00:00",
                    )
                    self.assertFalse(privacy.visual_memory_consent)
                    self.assertFalse(privacy.face_blurring_enabled)
                    self.assertEqual(privacy.retention_days, 7)
                    self.assertFalse(privacy.qa_history_consent)
                    self.assertEqual(privacy.qa_history_retention_days, 90)
                    new_frame = Frame(
                        filename="next.jpg",
                        captured_at=datetime.now(timezone.utc),
                        processing_status="missing",
                    )
                    new_qa = QuestionAnswerHistory(
                        question="Next?",
                        answer="Next.",
                        language="en",
                        question_type="historical",
                        uncertain=True,
                        evidence=[],
                    )
                    session.add_all([new_frame, new_qa])
                    session.flush()
                    self.assertGreater(new_frame.id, 2)
                    self.assertGreater(new_qa.id, 3)
            self.assertEqual(result["restored_frames"], 2)
            self.assertEqual(result["restored_images"], 1)
            self.assertEqual(result["restored_question_answers"], 3)

    def test_conflicts_and_schema_mismatch_are_rejected_without_overwrite(self):
        with self.destination() as (_, factory):
            with tempfile.TemporaryDirectory() as directory:
                images = Path(directory)
                restore_backup(
                    self.archive,
                    session_factory=factory,
                    image_directory=images,
                )
                with self.assertRaisesRegex(DataManagementError, "frame ID"):
                    restore_backup(
                        self.archive,
                        session_factory=factory,
                        image_directory=images,
                    )
                with factory() as session:
                    self.assertEqual(
                        session.scalar(select(func.count(Frame.id))),
                        2,
                    )

        incompatible = self.mutate_archive(
            lambda manifest, data, files: manifest.update(
                database_schema_revision="future_revision"
            )
        )
        self.assertTrue(validate_backup(incompatible)["valid"])
        with self.destination() as (_, factory):
            with tempfile.TemporaryDirectory() as directory:
                with self.assertRaisesRegex(DataManagementError, "schema revision"):
                    restore_backup(
                        incompatible,
                        session_factory=factory,
                        image_directory=Path(directory),
                    )

        previous_revision = self.mutate_archive(
            lambda manifest, data, files: manifest.update(
                database_schema_revision="20261125_04"
            )
        )
        with self.destination() as (_, factory):
            with tempfile.TemporaryDirectory() as directory:
                restored = restore_backup(
                    previous_revision,
                    session_factory=factory,
                    image_directory=Path(directory),
                )
        self.assertEqual(restored["restored_frames"], 2)

    def test_malformed_v2_content_is_rejected(self):
        mutations = {
            "jpeg": lambda manifest, data, files: files.__setitem__(
                "images/present.jpg", b"not a jpeg"
            ),
            "checksum": lambda manifest, data, files: data["frames"][0].__setitem__(
                "checksum", "0" * 64
            ),
            "detection": lambda manifest, data, files: data["frames"][0][
                "object_detections"
            ][0].__setitem__("label", ""),
            "embedding": lambda manifest, data, files: data["frames"][0][
                "embedding"
            ].__setitem__("model_name", "unsupported/model"),
            "qa_evidence": lambda manifest, data, files: data[
                "question_answer_history"
            ][0]["evidence_availability"][0].__setitem__("state", "available-ish"),
            "image_state": lambda manifest, data, files: data["frames"][1].__setitem__(
                "image_state", "present"
            ),
        }
        for label, mutation in mutations.items():
            with self.subTest(label=label):
                report = validate_backup(self.mutate_archive(mutation))
                self.assertFalse(report["valid"])
                self.assertFalse(report["restorable"])

        unsupported = self.mutate_archive(
            lambda manifest, data, files: manifest.update(version=99)
        )
        report = validate_backup(unsupported)
        self.assertFalse(report["valid"])
        self.assertIn("not supported", report["errors"][0])


class RestoreRecoveryTests(unittest.TestCase):
    @contextmanager
    def database(self):
        connection = engine.connect()
        transaction = connection.begin()
        schema = f"restore_recovery_{uuid4().hex}"
        initialize_schema(connection, schema)
        try:
            yield connection, session_factory(connection)
        finally:
            transaction.rollback()
            connection.close()

    def journal_payload(self, payload, phase="files_placed", frame_ids=None):
        return {
            "operation_id": "a" * 32,
            "phase": phase,
            "format_version": 2,
            "schema_revision": SCHEMA_REVISION,
            "frame_ids": frame_ids or [],
            "question_answer_ids": [],
            "files": [
                {
                    "filename": "restored.jpg",
                    "temporary_filename": f".restored.jpg.{'a' * 32}.restore",
                    "sha256": hashlib.sha256(payload).hexdigest(),
                    "size": len(payload),
                }
            ],
        }

    def test_uncommitted_restore_is_rolled_back_from_journal(self):
        payload = jpeg_bytes()
        with self.database() as (_, factory), tempfile.TemporaryDirectory() as directory:
            images = Path(directory)
            (images / "restored.jpg").write_bytes(payload)
            journal = images / f".restore-journal-{'a' * 32}.json"
            _write_restore_journal(
                journal,
                self.journal_payload(payload, frame_ids=[50]),
            )

            report = recover_interrupted_restores(
                session_factory=factory,
                image_directory=images,
            )

            self.assertEqual(report["rolled_back"], 1)
            self.assertFalse((images / "restored.jpg").exists())
            self.assertFalse(journal.exists())

    def test_committed_restore_is_finalized_without_deleting_data(self):
        payload = jpeg_bytes()
        with self.database() as (_, factory), tempfile.TemporaryDirectory() as directory:
            images = Path(directory)
            (images / "restored.jpg").write_bytes(payload)
            with factory() as session:
                session.add(
                    Frame(
                        id=50,
                        filename="restored.jpg",
                        captured_at=datetime.now(timezone.utc),
                        processing_status="ready",
                        file_size=len(payload),
                        checksum=hashlib.sha256(payload).hexdigest(),
                    )
                )
                session.commit()
            journal = images / f".restore-journal-{'a' * 32}.json"
            _write_restore_journal(
                journal,
                self.journal_payload(payload, frame_ids=[50]),
            )

            report = recover_interrupted_restores(
                session_factory=factory,
                image_directory=images,
            )

            self.assertEqual(report["finalized"], 1)
            self.assertEqual((images / "restored.jpg").read_bytes(), payload)
            self.assertFalse(journal.exists())

    def test_ambiguous_restore_blocks_recovery_and_preserves_files(self):
        payload = jpeg_bytes()
        with self.database() as (_, factory), tempfile.TemporaryDirectory() as directory:
            images = Path(directory)
            (images / "restored.jpg").write_bytes(b"different")
            journal = images / f".restore-journal-{'a' * 32}.json"
            _write_restore_journal(journal, self.journal_payload(payload))

            with self.assertLogs(
                "backend.app.services.data_management",
                level="ERROR",
            ):
                with self.assertRaises(RestoreRecoveryError):
                    recover_interrupted_restores(
                        session_factory=factory,
                        image_directory=images,
                    )

            self.assertEqual((images / "restored.jpg").read_bytes(), b"different")
            self.assertTrue(journal.exists())

    def test_tampered_journal_blocks_recovery_and_preserves_files(self):
        payload = jpeg_bytes()
        with self.database() as (_, factory), tempfile.TemporaryDirectory() as directory:
            images = Path(directory)
            (images / "restored.jpg").write_bytes(payload)
            journal = images / f".restore-journal-{'a' * 32}.json"
            _write_restore_journal(journal, self.journal_payload(payload))
            envelope = json.loads(journal.read_text(encoding="utf-8"))
            envelope["payload"]["phase"] = "database_committed"
            journal.write_text(json.dumps(envelope), encoding="utf-8")

            with self.assertLogs(
                "backend.app.services.data_management",
                level="ERROR",
            ):
                with self.assertRaises(RestoreRecoveryError):
                    recover_interrupted_restores(
                        session_factory=factory,
                        image_directory=images,
                    )

            self.assertTrue((images / "restored.jpg").exists())
            self.assertTrue(journal.exists())

    def test_partial_database_state_blocks_recovery(self):
        payload = jpeg_bytes()
        with self.database() as (_, factory), tempfile.TemporaryDirectory() as directory:
            images = Path(directory)
            (images / "restored.jpg").write_bytes(payload)
            with factory() as session:
                session.add(
                    Frame(
                        id=50,
                        filename="restored.jpg",
                        captured_at=datetime.now(timezone.utc),
                        processing_status="ready",
                        file_size=len(payload),
                        checksum=hashlib.sha256(payload).hexdigest(),
                    )
                )
                session.commit()
            journal = images / f".restore-journal-{'a' * 32}.json"
            _write_restore_journal(
                journal,
                self.journal_payload(payload, frame_ids=[50, 51]),
            )

            with self.assertLogs(
                "backend.app.services.data_management",
                level="ERROR",
            ):
                with self.assertRaises(RestoreRecoveryError):
                    recover_interrupted_restores(
                        session_factory=factory,
                        image_directory=images,
                    )

            self.assertTrue((images / "restored.jpg").exists())
            self.assertTrue(journal.exists())


if __name__ == "__main__":
    unittest.main()
