import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.api.auth import router
from backend.app.core.security import require_administrator
from backend.app.services.device_auth import (
    DeviceAuthManager,
    get_device_auth_manager,
)
from backend.tests.test_device_auth import MemoryCredentialStore


class AuthenticationApiTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 28, 20, 0, tzinfo=UTC)
        self.store = MemoryCredentialStore(lambda: self.now)
        self.manager = DeviceAuthManager(
            store=self.store,
            now=lambda: self.now,
        )
        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_device_auth_manager] = (
            lambda: self.manager
        )
        self.app.dependency_overrides[require_administrator] = lambda: True
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()

    def pair(self):
        challenge = self.client.post("/api/v1/auth/pairing-codes")
        self.assertEqual(challenge.status_code, 201)
        claimed = self.client.post(
            "/api/v1/auth/pairing-codes/claim",
            json={
                "pairing_code": challenge.json()["pairing_code"],
                "device_name": "NORYA iPhone",
            },
        )
        self.assertEqual(claimed.status_code, 201)
        return claimed

    def test_pairing_contract_authentication_listing_and_revocation(self):
        claimed = self.pair()
        credential = claimed.json()
        headers = {
            "Authorization": f"Bearer {credential['access_token']}"
        }

        self.assertEqual(claimed.headers["cache-control"], "no-store")
        self.assertEqual(credential["credential_type"], "device")
        self.assertEqual(
            datetime.fromisoformat(credential["expires_at"]),
            self.now + timedelta(days=180),
        )
        current = self.client.get("/api/v1/auth/device", headers=headers)
        self.assertEqual(current.status_code, 200)
        self.assertEqual(current.json()["permission"], "application")

        devices = self.client.get("/api/v1/auth/devices")
        self.assertEqual(devices.status_code, 200)
        item = devices.json()["items"][0]
        self.assertEqual(item["device_id"], credential["device_id"])
        self.assertEqual(item["credential_type"], "device")
        self.assertNotIn("access_token", item)
        self.assertNotIn("token_digest", item)

        revoked = self.client.delete(
            f"/api/v1/auth/devices/{credential['device_id']}"
        )
        self.assertEqual(revoked.status_code, 200)
        self.assertIsNotNone(revoked.json()["revoked_at"])
        rejected = self.client.get("/api/v1/auth/device", headers=headers)
        self.assertEqual(rejected.status_code, 401)

    def test_invalid_pairing_code_is_generic_and_not_cached(self):
        response = self.client.post(
            "/api/v1/auth/pairing-codes/claim",
            json={
                "pairing_code": "00000000",
                "device_name": "Unknown",
            },
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(
            response.json()["detail"],
            "The pairing code is invalid or expired.",
        )
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_administrator_dependency_is_separate_from_device_credentials(self):
        claimed = self.pair()
        device_header = {
            "Authorization": f"Bearer {claimed.json()['access_token']}"
        }
        self.app.dependency_overrides.pop(require_administrator, None)

        with patch(
            "backend.app.core.security.PRIVACY_ADMIN_TOKEN",
            "a" * 32,
        ):
            response = self.client.get(
                "/api/v1/auth/devices",
                headers=device_header,
            )

        self.assertEqual(response.status_code, 403)

    def test_pairing_creation_rejects_missing_administrator_credential(self):
        self.app.dependency_overrides.pop(require_administrator, None)
        with patch(
            "backend.app.core.security.PRIVACY_ADMIN_TOKEN",
            "a" * 32,
        ):
            response = self.client.post("/api/v1/auth/pairing-codes")

        self.assertEqual(response.status_code, 401)
        self.assertNotIn("pairing_code", response.text)


if __name__ == "__main__":
    unittest.main()
