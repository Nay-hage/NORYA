import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from backend.app.api.vision_provider import router
from backend.app.core.security import require_privacy_admin


app = FastAPI()
app.include_router(router)


class VisionProviderApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def setUp(self):
        app.dependency_overrides[require_privacy_admin] = lambda: True

    def tearDown(self):
        app.dependency_overrides.pop(require_privacy_admin, None)

    def response(self, provider="ollama", consent=False):
        return {
            "provider": provider,
            "cloud_vision_consent": consent,
            "cloud_vision_consented_at": None,
            "cloud_vision_consent_version": (
                "2026-11-30-v1" if consent else None
            ),
            "cloud_processing_disclosure": "External processing disclosure.",
            "openai_configured": True,
            "openai_model": "gpt-6.1-terra",
            "cloud_max_images": 2,
            "cloud_daily_request_limit": 50,
            "cloud_monthly_request_limit": 500,
            "cloud_daily_spend_limit_microusd": 500000,
            "cloud_monthly_spend_limit_microusd": 5000000,
        }

    def test_admin_can_read_and_change_runtime_selection(self):
        with patch(
            "backend.app.api.vision_provider.read_vision_provider_settings",
            return_value=self.response(),
        ):
            read = self.client.get("/api/v1/vision-provider")
        self.assertEqual(read.status_code, 200)
        self.assertEqual(read.json()["provider"], "ollama")
        self.assertNotIn("api_key", read.text)

        with patch(
            "backend.app.api.vision_provider.update_vision_provider_settings",
            return_value=self.response("openai", True),
        ) as update:
            changed = self.client.put(
                "/api/v1/vision-provider",
                json={"provider": "openai", "cloud_vision_consent": True},
            )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(
            changed.json()["cloud_vision_consent_version"],
            "2026-11-30-v1",
        )
        update.assert_called_once_with("openai", True)

    def test_extra_fields_cannot_smuggle_credentials(self):
        response = self.client.put(
            "/api/v1/vision-provider",
            json={
                "provider": "openai",
                "cloud_vision_consent": True,
                "api_key": "must-not-be-accepted",
            },
        )
        self.assertEqual(response.status_code, 422)

    def test_provider_settings_require_administrator_authorization(self):
        def reject():
            raise HTTPException(
                status_code=401,
                detail="Administrator authorization is required.",
            )

        app.dependency_overrides[require_privacy_admin] = reject
        with patch(
            "backend.app.api.vision_provider.update_vision_provider_settings"
        ) as update:
            read = self.client.get("/api/v1/vision-provider")
            changed = self.client.put(
                "/api/v1/vision-provider",
                json={"provider": "openai", "cloud_vision_consent": True},
            )

        self.assertEqual(read.status_code, 401)
        self.assertEqual(changed.status_code, 401)
        update.assert_not_called()


if __name__ == "__main__":
    unittest.main()
