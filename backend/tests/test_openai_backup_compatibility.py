import unittest

from backend.app.services.data_management import (
    _backup_schema_is_compatible,
    _privacy_policy_snapshot,
    _validate_privacy_snapshot,
)


class OpenAIBackupCompatibilityTests(unittest.TestCase):
    def test_previous_backup_revisions_remain_compatible(self):
        for source in (
            "20261125_04",
            "20261128_05",
            "20261128_06",
            "20261129_07",
        ):
            with self.subTest(source=source):
                self.assertTrue(
                    _backup_schema_is_compatible(source, "20261130_08")
                )

    def test_snapshot_is_informational_and_contains_cloud_policy_state(self):
        snapshot = _privacy_policy_snapshot(
            {
                "visual_memory_consent": True,
                "face_blurring_enabled": True,
                "retention_days": None,
                "qa_history_consent": True,
                "qa_history_retention_days": 30,
                "vision_provider": "openai",
                "cloud_vision_consent": True,
                "cloud_vision_consent_version": "2026-11-30-v1",
            }
        )
        self.assertEqual(snapshot["vision_provider"], "openai")
        self.assertTrue(snapshot["cloud_vision_consent"])
        self.assertEqual(
            snapshot["cloud_vision_consent_version"], "2026-11-30-v1"
        )
        _validate_privacy_snapshot(snapshot)

    def test_old_v2_snapshot_without_cloud_fields_remains_valid(self):
        _validate_privacy_snapshot(
            {
                "visual_memory_consent": False,
                "visual_retention_days": None,
                "qa_history_consent": False,
                "qa_history_retention_days": None,
                "captured_at": "2026-11-30T00:00:00+00:00",
            }
        )


if __name__ == "__main__":
    unittest.main()
