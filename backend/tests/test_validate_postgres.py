import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from backend.scripts.validate_postgres import (
    expected_alembic_heads,
    validate_frame_images,
)


class PostgresOperationalValidationTests(unittest.TestCase):
    def frame(self, frame_id, filename, status, **metadata):
        return SimpleNamespace(
            id=frame_id,
            filename=filename,
            processing_status=status,
            file_size=metadata.get("file_size"),
            checksum=metadata.get("checksum"),
            image_width=metadata.get("image_width"),
            image_height=metadata.get("image_height"),
        )

    def test_expected_head_is_discovered_from_alembic_scripts(self):
        heads = expected_alembic_heads()

        self.assertTrue(heads)
        self.assertTrue(all(isinstance(head, str) for head in heads))

    def test_image_integrity_is_read_only_and_status_aware(self):
        with tempfile.TemporaryDirectory() as directory:
            image_directory = Path(directory)
            content = b"trusted-jpeg-bytes"
            (image_directory / "ready.jpg").write_bytes(content)
            frames = [
                self.frame(
                    1,
                    "ready.jpg",
                    "ready",
                    file_size=len(content),
                    checksum=hashlib.sha256(content).hexdigest(),
                    image_width=1920,
                    image_height=1080,
                ),
                self.frame(2, "legacy-missing.jpg", "missing"),
            ]

            result = validate_frame_images(frames, image_directory)

            self.assertEqual(result["errors"], [])
            self.assertEqual(result["status_counts"], {"ready": 1, "missing": 1})
            self.assertEqual((image_directory / "ready.jpg").read_bytes(), content)
            self.assertFalse((image_directory / "legacy-missing.jpg").exists())

    def test_integrity_reports_mismatch_without_modifying_files(self):
        with tempfile.TemporaryDirectory() as directory:
            image_directory = Path(directory)
            path = image_directory / "ready.jpg"
            path.write_bytes(b"actual")
            frames = [
                self.frame(
                    7,
                    "ready.jpg",
                    "ready",
                    file_size=999,
                    checksum="0" * 64,
                    image_width=None,
                    image_height=None,
                )
            ]

            result = validate_frame_images(frames, image_directory)

            issues = {item["issue"] for item in result["errors"]}
            self.assertEqual(
                issues,
                {"file_size_mismatch", "checksum_mismatch", "dimensions_missing"},
            )
            self.assertEqual(path.read_bytes(), b"actual")


if __name__ == "__main__":
    unittest.main()
