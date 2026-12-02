import unittest
from unittest.mock import Mock, patch

from backend.app.core.config import CLOUD_VISION_CONSENT_VERSION
from backend.app.services.cloud_image_privacy import CloudImagePrivacyError
from backend.app.services.runtime_vision_provider import RuntimeVisionLanguageProvider
from backend.app.services.vision_language import (
    VisionAnswer,
    VisionImage,
    VisionProviderConsentRequired,
    VisionProviderMetrics,
    VisionProviderPrivacyError,
)


class RuntimeVisionProviderTests(unittest.TestCase):
    def setUp(self):
        self.image = VisionImage(1, "2026-11-30T01:00:00+02:00", b"jpeg")
        self.answer = VisionAnswer("answer", False, (1,))

    def test_local_qwen_remains_default_without_openai_key(self):
        ollama = Mock()
        ollama.answer.return_value = self.answer
        provider = RuntimeVisionLanguageProvider(
            ollama_provider=ollama,
            configuration_reader=lambda: {
                "vision_provider": "ollama",
                "cloud_vision_consent": False,
            },
        )

        result = provider.answer("Question", "en", [self.image])

        self.assertIs(result, self.answer)
        ollama.answer.assert_called_once()

    def test_cloud_consent_is_rechecked_after_privacy_processing(self):
        configurations = iter(
            [
                {
                    "vision_provider": "openai",
                    "cloud_vision_consent": True,
                    "cloud_vision_consent_version": CLOUD_VISION_CONSENT_VERSION,
                    "face_blurring_enabled": True,
                },
                {
                    "vision_provider": "openai",
                    "cloud_vision_consent": False,
                    "cloud_vision_consent_version": None,
                    "face_blurring_enabled": True,
                },
            ]
        )
        openai = Mock(model_name="gpt-6.1-terra")
        budget = Mock()
        provider = RuntimeVisionLanguageProvider(
            openai_provider=openai,
            configuration_reader=lambda: next(configurations),
            cloud_image_preparer=lambda images, **_: images,
            budget=budget,
        )

        with self.assertRaises(VisionProviderConsentRequired):
            provider.answer("Question", "en", [self.image])

        openai.answer.assert_not_called()
        budget.reserve.assert_not_called()

    def test_cloud_success_reserves_and_records_actual_usage(self):
        configuration = {
            "vision_provider": "openai",
            "cloud_vision_consent": True,
            "cloud_vision_consent_version": CLOUD_VISION_CONSENT_VERSION,
            "face_blurring_enabled": True,
        }
        openai = Mock(model_name="gpt-6.1-terra")
        openai.answer.return_value = VisionAnswer(
            "answer",
            False,
            (1,),
            provider_metrics=VisionProviderMetrics(
                model_identifier="gpt-6.1-terra",
                provider_name="openai",
                input_tokens=2000,
                output_tokens=50,
            ),
        )
        budget = Mock()
        reservation = Mock()
        budget.reserve.return_value = reservation
        budget.complete.return_value = 2250
        provider = RuntimeVisionLanguageProvider(
            openai_provider=openai,
            configuration_reader=lambda: configuration,
            cloud_image_preparer=lambda images, **_: images,
            budget=budget,
        )

        with patch(
            "backend.app.services.runtime_vision_provider.openai_is_configured",
            return_value=True,
        ):
            answer = provider.answer("Question", "en", [self.image])

        self.assertEqual(answer.provider_metrics.estimated_cost_microusd, 2250)
        budget.reserve.assert_called_once_with("gpt-6.1-terra")
        budget.complete.assert_called_once_with(
            reservation, input_tokens=2000, output_tokens=50
        )

    def test_privacy_failure_blocks_outbound_request(self):
        openai = Mock(model_name="gpt-6.1-terra")
        provider = RuntimeVisionLanguageProvider(
            openai_provider=openai,
            configuration_reader=lambda: {
                "vision_provider": "openai",
                "cloud_vision_consent": True,
                "cloud_vision_consent_version": CLOUD_VISION_CONSENT_VERSION,
                "face_blurring_enabled": True,
            },
            cloud_image_preparer=Mock(
                side_effect=CloudImagePrivacyError("failed")
            ),
        )
        with self.assertRaises(VisionProviderPrivacyError):
            provider.answer("Question", "en", [self.image])
        openai.answer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
