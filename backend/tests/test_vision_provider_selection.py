import unittest
from unittest.mock import patch

from backend.app.services.vision_provider_selection import (
    VisionProviderSelectionError,
    update_vision_provider_settings,
)


class VisionProviderSelectionTests(unittest.TestCase):
    def test_openai_activation_requires_backend_key(self):
        with (
            patch(
                "backend.app.services.vision_provider_selection.OPENAI_API_KEY",
                "",
            ),
            self.assertRaises(VisionProviderSelectionError),
        ):
            update_vision_provider_settings("openai", True)

    def test_consent_withdrawal_can_leave_openai_selected_but_blocked(self):
        stored = {
            "vision_provider": "openai",
            "cloud_vision_consent": False,
            "cloud_vision_consented_at": None,
            "cloud_vision_consent_version": None,
        }
        with patch(
            "backend.app.services.vision_provider_selection.set_vision_provider_preferences",
            return_value=stored,
        ) as save:
            result = update_vision_provider_settings("openai", False)
        self.assertEqual(result["provider"], "openai")
        self.assertFalse(result["cloud_vision_consent"])
        save.assert_called_once_with("openai", False)

    def test_explicit_local_selection_can_withdraw_cloud_consent(self):
        stored = {
            "vision_provider": "ollama",
            "cloud_vision_consent": False,
            "cloud_vision_consented_at": None,
            "cloud_vision_consent_version": None,
        }
        with patch(
            "backend.app.services.vision_provider_selection.set_vision_provider_preferences",
            return_value=stored,
        ) as save:
            result = update_vision_provider_settings("ollama", False)
        self.assertEqual(result["provider"], "ollama")
        self.assertFalse(result["cloud_vision_consent"])
        save.assert_called_once_with("ollama", False)


if __name__ == "__main__":
    unittest.main()
