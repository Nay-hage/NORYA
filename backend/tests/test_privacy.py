import json
import tempfile
import unittest
import zipfile
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.core.security import require_privacy_admin
from backend.app.database.models import Frame, FrameEmbedding, OCRResult, ObjectDetection
from backend.app.main import app
from backend.app.services.data_management import (
    DataManagementError,
    create_backup,
    delete_observations,
    restore_backup,
    retention_preview,
    validate_backup,
)


class FakeSession:
    def __init__(self):
        self.added = []
        self.commits = 0
        self.rollbacks = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def add(self, value):
        self.added.append(value)

    def flush(self):
        return None

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def execute(self, _):
        return None

    def scalars(self, _):
        return type(
            "Scalars",
            (),
            {
                "first": lambda self: None,
                "__iter__": lambda self: iter(()),
            },
        )()


def sample_frame(filename="frame_1.jpg"):
    captured = datetime(2026, 11, 23, 10, 30, tzinfo=timezone.utc)
    frame = Frame(
        id=1,
        filename=filename,
        captured_at=captured,
        processing_status="ready",
        image_width=640,
        image_height=480,
        file_size=8,
        checksum="a" * 64,
        created_at=captured,
    )
    frame.object_detections.append(
        ObjectDetection(
            id=2,
            label="bottle",
            confidence=0.91,
            created_at=captured,
        )
    )
    frame.ocr_results.append(
        OCRResult(
            id=3,
            recognized_text="مرحبا Café",
            language="ar",
            confidence=0.8,
            created_at=captured,
        )
    )
    frame.semantic_embedding = FrameEmbedding(
        id=4,
        embedding=[0.0] * 384,
        source_text="passage: bottle مرحبا Café",
        model_name="intfloat/multilingual-e5-small",
        created_at=captured,
        updated_at=captured,
    )
    return frame


class PrivacyApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.pop(require_privacy_admin, None)

    def test_mutations_require_administrator_authorization(self):
        with patch("backend.app.core.security.PRIVACY_ADMIN_TOKEN", ""):
            response = self.client.put(
                "/api/v1/privacy",
                json={"visual_memory_consent": True, "retention_days": None},
            )
        self.assertEqual(response.status_code, 503)

    def test_preferences_update_preserves_response_contract(self):
        app.dependency_overrides[require_privacy_admin] = lambda: True
        response_data = {
            "visual_memory_consent": True,
            "face_blurring_enabled": True,
            "retention_days": 30,
            "consented_at": "2026-11-23T10:00:00Z",
            "qa_history_consent": False,
            "qa_history_retention_days": None,
            "qa_history_consented_at": None,
            "updated_at": "2026-11-23T10:00:00Z",
            "administration_enabled": True,
        }
        with patch(
            "backend.app.api.privacy.update_privacy_preferences",
            return_value=response_data,
        ) as update:
            response = self.client.put(
                "/api/v1/privacy",
                json={"visual_memory_consent": True, "retention_days": 30},
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["visual_memory_consent"])
        update.assert_called_once_with(True, 30)

    def test_question_history_privacy_updates_are_explicit(self):
        app.dependency_overrides[require_privacy_admin] = lambda: True
        response_data = {
            "visual_memory_consent": False,
            "face_blurring_enabled": True,
            "retention_days": None,
            "consented_at": None,
            "qa_history_consent": True,
            "qa_history_retention_days": 30,
            "qa_history_consented_at": "2026-11-25T10:00:00Z",
            "updated_at": "2026-11-25T10:00:00Z",
            "administration_enabled": True,
        }
        with patch(
            "backend.app.api.privacy.update_privacy_preferences",
            return_value=response_data,
        ) as update:
            response = self.client.put(
                "/api/v1/privacy",
                json={
                    "visual_memory_consent": False,
                    "retention_days": None,
                    "qa_history_consent": True,
                    "qa_history_retention_days": 30,
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["visual_memory_consent"])
        self.assertTrue(response.json()["qa_history_consent"])
        update.assert_called_once_with(
            False,
            None,
            qa_history_consent=True,
            qa_history_retention_days=30,
        )

    def test_face_blurring_update_is_explicit_and_admin_protected(self):
        app.dependency_overrides[require_privacy_admin] = lambda: True
        response_data = {
            "visual_memory_consent": True,
            "face_blurring_enabled": False,
            "retention_days": None,
            "consented_at": "2026-11-28T10:00:00Z",
            "qa_history_consent": False,
            "qa_history_retention_days": None,
            "qa_history_consented_at": None,
            "updated_at": "2026-11-28T10:00:00Z",
            "administration_enabled": True,
        }
        with patch(
            "backend.app.api.privacy.update_privacy_preferences",
            return_value=response_data,
        ) as update:
            response = self.client.put(
                "/api/v1/privacy",
                json={
                    "visual_memory_consent": True,
                    "face_blurring_enabled": False,
                    "retention_days": None,
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["face_blurring_enabled"])
        update.assert_called_once_with(
            True,
            None,
            face_blurring_enabled=False,
        )

    def test_question_history_deletion_requires_preview_confirmation(self):
        app.dependency_overrides[require_privacy_admin] = lambda: True
        with patch(
            "backend.app.api.privacy.delete_question_answer_history",
            return_value={"deleted": 2},
        ) as delete_history:
            unconfirmed = self.client.post(
                "/api/v1/privacy/qa-history/delete",
                json={"confirm": False, "expected_count": 2},
            )
            confirmed = self.client.post(
                "/api/v1/privacy/qa-history/delete",
                json={"confirm": True, "expected_count": 2},
            )

        self.assertEqual(unconfirmed.status_code, 400)
        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.json(), {"deleted": 2})
        delete_history.assert_called_once_with(2)

    def test_individual_question_history_deletion_is_explicit(self):
        app.dependency_overrides[require_privacy_admin] = lambda: True
        with patch(
            "backend.app.api.privacy.delete_question_answer_entry",
            side_effect=[True, False],
        ) as delete_entry:
            deleted = self.client.post(
                "/api/v1/privacy/qa-history/7/delete",
                json={"confirm": True},
            )
            missing = self.client.post(
                "/api/v1/privacy/qa-history/8/delete",
                json={"confirm": True},
            )

        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json(), {"deleted": 1})
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(delete_entry.call_count, 2)

    def test_upload_frame_passes_withdrawn_consent_to_pipeline(self):
        result = {"saved": False, "reason": "Persistent visual memory is disabled."}
        with (
            patch(
                "backend.app.api.frames.visual_memory_persistence_options",
                return_value={
                    "persist": False,
                    "face_blurring_enabled": True,
                },
            ),
            patch("backend.app.api.frames.process_frame", return_value=result) as process,
        ):
            response = self.client.post("/upload-frame", content=b"jpeg")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["saved"])
        process.assert_called_once_with(
            b"jpeg",
            include_metadata=True,
            persist=False,
            face_blurring_enabled=True,
        )


class BackupAndDeletionTests(unittest.TestCase):
    def test_retention_preview_reports_missing_images_and_recoverable_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            images = Path(directory)
            (images / "frame_1.jpg").write_bytes(b"jpegdata")
            missing = sample_frame("frame_2.jpg")
            missing.id = 2
            with patch(
                "backend.app.services.data_management.list_frames_before",
                return_value=[sample_frame(), missing],
            ):
                preview = retention_preview(
                    7,
                    now=datetime(2026, 11, 25, 12, tzinfo=timezone.utc),
                    session_factory=lambda: FakeSession(),
                    image_directory=images,
                )

        self.assertEqual(preview["count"], 2)
        self.assertEqual(preview["recoverable_bytes"], len(b"jpegdata"))
        self.assertEqual(preview["missing_images"], ["frame_2.jpg"])

    def test_backup_round_trip_preserves_unicode_and_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            images = Path(directory)
            (images / "frame_1.jpg").write_bytes(b"jpegdata")
            session = FakeSession()
            with patch(
                "backend.app.services.data_management.list_all_frames",
                return_value=[sample_frame()],
            ):
                archive, manifest = create_backup(
                    session_factory=lambda: session,
                    image_directory=images,
                    format_version=1,
                )
            try:
                content = archive.read_bytes()
                report = validate_backup(content)
                self.assertTrue(report["valid"])
                self.assertTrue(report["restorable"])
                self.assertEqual(report["frames"], 1)
                self.assertEqual(manifest["counts"]["images"], 1)
                with zipfile.ZipFile(BytesIO(content)) as bundle:
                    data = json.loads(bundle.read("data.json"))
                self.assertEqual(data["frames"][0]["ocr_results"][0]["recognized_text"], "مرحبا Café")
            finally:
                archive.unlink(missing_ok=True)

    def test_malicious_archive_path_is_rejected(self):
        content = BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr("../outside.jpg", b"private")
            archive.writestr("manifest.json", "{}")
            archive.writestr("data.json", '{"frames": []}')
        report = validate_backup(content.getvalue())
        self.assertFalse(report["valid"])
        self.assertIn("unsafe path", report["errors"][0])

    def test_unmanifested_archive_file_is_rejected(self):
        data = b'{"frames":[]}'
        manifest = {
            "format": "norya-visual-memory",
            "version": 1,
            "files": {
                "data.json": {
                    "sha256": sha256(data).hexdigest(),
                    "size": len(data),
                }
            },
        }
        content = BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            archive.writestr("manifest.json", json.dumps(manifest))
            archive.writestr("data.json", data)
            archive.writestr("images/unmanifested.jpg", b"private")

        report = validate_backup(content.getvalue())

        self.assertFalse(report["valid"])
        self.assertIn("not covered by the manifest", report["errors"][0])

    def test_restore_uses_staging_and_preserves_ids(self):
        with tempfile.TemporaryDirectory() as source_directory, tempfile.TemporaryDirectory() as destination_directory:
            source = Path(source_directory)
            destination = Path(destination_directory)
            (source / "frame_1.jpg").write_bytes(b"jpegdata")
            backup_session = FakeSession()
            with patch(
                "backend.app.services.data_management.list_all_frames",
                return_value=[sample_frame()],
            ):
                archive, _ = create_backup(
                    session_factory=lambda: backup_session,
                    image_directory=source,
                    format_version=1,
                )
            restore_session = FakeSession()
            try:
                result = restore_backup(
                    archive.read_bytes(),
                    session_factory=lambda: restore_session,
                    image_directory=destination,
                )
            finally:
                archive.unlink(missing_ok=True)
            self.assertEqual(result["restored_frames"], 1)
            self.assertEqual(restore_session.added[0].id, 1)
            self.assertEqual((destination / "frame_1.jpg").read_bytes(), b"jpegdata")

    def test_delete_rolls_file_back_when_database_delete_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            images = Path(directory)
            image = images / "frame_1.jpg"
            image.write_bytes(b"jpegdata")
            session = FakeSession()
            with (
                patch(
                    "backend.app.services.data_management.get_frames_by_ids",
                    return_value=[sample_frame()],
                ),
                patch(
                    "backend.app.services.data_management.delete_frames",
                    side_effect=RuntimeError("database failed"),
                ),
            ):
                with self.assertRaisesRegex(RuntimeError, "database failed"):
                    delete_observations(
                        [1],
                        1,
                        session_factory=lambda: session,
                        image_directory=images,
                    )
            self.assertEqual(image.read_bytes(), b"jpegdata")
            self.assertEqual(session.rollbacks, 1)

    def test_restore_rejects_invalid_backup_before_database_access(self):
        called = False

        def factory():
            nonlocal called
            called = True
            return FakeSession()

        with self.assertRaises(DataManagementError):
            restore_backup(b"not a zip", session_factory=factory)
        self.assertFalse(called)


if __name__ == "__main__":
    unittest.main()
