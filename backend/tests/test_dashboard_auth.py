import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.app.api.auth import (
    dashboard_auth_router,
    router as device_auth_router,
)
from backend.app.core.security import require_administrator
from backend.app.core.security_middleware import EssentialSecurityMiddleware
from backend.app.services.browser_sessions import (
    BROWSER_SESSION_COOKIE,
    BrowserSessionCapacityExceeded,
    BrowserSessionManager,
    get_browser_session_manager,
)
from backend.app.services.device_auth import (
    DeviceAuthManager,
    get_device_auth_manager,
)
from backend.tests.test_device_auth import MemoryCredentialStore


class DashboardAuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 29, 8, 0, tzinfo=UTC)
        self.store = MemoryCredentialStore(lambda: self.now)
        self.device_manager = DeviceAuthManager(
            store=self.store,
            pairing_ttl_seconds=60,
            credential_ttl_days=180,
            now=lambda: self.now,
        )
        self.session_manager = BrowserSessionManager(
            device_auth_manager=self.device_manager,
            session_ttl_seconds=60,
            max_active_sessions=4,
            administrator_elevation_ttl_seconds=30,
            now=lambda: self.now,
        )
        self.app = FastAPI()
        self.app.add_middleware(
            EssentialSecurityMiddleware,
            device_auth_required=False,
            dashboard_auth_required=True,
            rate_limiting_enabled=False,
            auth_manager=self.device_manager,
            browser_session_manager=self.session_manager,
        )
        self.app.include_router(dashboard_auth_router)
        self.app.include_router(device_auth_router)
        self.app.dependency_overrides[get_device_auth_manager] = (
            lambda: self.device_manager
        )
        self.app.dependency_overrides[get_browser_session_manager] = (
            lambda: self.session_manager
        )

        @self.app.get("/dashboard")
        def dashboard():
            return {"dashboard": True}

        @self.app.get("/api/v1/dashboard/frames")
        def frames():
            return {"items": []}

        @self.app.get("/api/v1/dashboard/frames/{frame_id}/image")
        def frame_image(frame_id: int):
            return {"frame_id": frame_id}

        @self.app.get("/api/v1/dashboard/qa-history")
        def qa_history():
            return {"items": []}

        @self.app.get("/api/v1/dashboard/live/status")
        def live_status():
            return {"available": False}

        @self.app.post(
            "/api/v1/dashboard/live/sessions/{session_id}/viewers"
        )
        def live_viewer(session_id: str):
            return {"session_id": session_id}

        @self.app.get("/search")
        def search():
            return []

        @self.app.post("/ask")
        def ask():
            return {"answer": "private"}

        @self.app.post("/api/v1/privacy/admin")
        def admin_only(_: bool = Depends(require_administrator)):
            return {"admin": True}

        self.client = TestClient(
            self.app,
            base_url="https://norya.test",
        )

    def tearDown(self):
        self.client.close()

    def pair(self):
        challenge = self.device_manager.create_pairing_challenge()
        response = self.client.post(
            "/api/v1/dashboard/auth/pair",
            json={
                "pairing_code": challenge.pairing_code,
                "browser_name": "NORYA Safari",
            },
        )
        self.assertEqual(response.status_code, 201, response.text)
        return response

    def test_pairing_uses_secure_opaque_cookie_without_exposing_bearer(self):
        response = self.pair()
        payload = response.json()
        cookie = response.headers["set-cookie"]

        self.assertNotIn("access_token", payload)
        self.assertNotIn("token_digest", payload)
        self.assertEqual(payload["permission"], "application")
        self.assertTrue(payload["csrf_token"])
        self.assertIn(f"{BROWSER_SESSION_COOKIE}=", cookie)
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)
        self.assertIn("SameSite=strict", cookie)
        self.assertEqual(response.headers["cache-control"], "no-store")

        session = self.client.get("/api/v1/dashboard/auth/session")
        self.assertEqual(session.status_code, 200)
        self.assertEqual(session.json()["device_id"], payload["device_id"])
        self.assertEqual(session.json()["csrf_token"], payload["csrf_token"])

        restarted_manager = BrowserSessionManager(
            device_auth_manager=self.device_manager,
            session_ttl_seconds=60,
            max_active_sessions=4,
            administrator_elevation_ttl_seconds=30,
            now=lambda: self.now,
        )
        cookie_value = self.client.cookies.get(BROWSER_SESSION_COOKIE)
        restored = restarted_manager.authenticate(cookie_value)
        self.assertEqual(restored.device_id, payload["device_id"])
        self.assertEqual(restored.csrf_token, payload["csrf_token"])

    def test_public_configuration_reports_enforcement_and_session_lifetime(self):
        with (
            patch("backend.app.api.auth.DASHBOARD_AUTH_REQUIRED", True),
            patch(
                "backend.app.api.auth.DASHBOARD_BROWSER_SESSION_TTL_SECONDS",
                900,
            ),
            patch(
                "backend.app.api.auth.DASHBOARD_ADMIN_ELEVATION_TTL_SECONDS",
                1800,
            ),
        ):
            response = self.client.get(
                "/api/v1/dashboard/auth/configuration"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "required": True,
                "session_ttl_seconds": 900,
                "administrator_elevation_ttl_seconds": 1800,
            },
        )
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_browser_and_mobile_credentials_have_independent_lifetimes(self):
        trusted_browsers = BrowserSessionManager(
            device_auth_manager=self.device_manager,
            session_ttl_seconds=30 * 24 * 60 * 60,
            max_active_sessions=4,
            administrator_elevation_ttl_seconds=30 * 60,
            now=lambda: self.now,
        )
        browser_challenge = self.device_manager.create_pairing_challenge()
        browser_credential = trusted_browsers.claim_pairing_code(
            browser_challenge.pairing_code,
            "NORYA Safari",
        )
        browser_session = trusted_browsers.create(
            browser_credential.access_token
        )

        mobile_challenge = self.device_manager.create_pairing_challenge()
        mobile_credential = self.device_manager.claim_pairing_code(
            mobile_challenge.pairing_code,
            "NORYA iPhone",
        )

        self.assertEqual(
            browser_session.expires_at,
            self.now + timedelta(days=30),
        )
        self.assertEqual(
            mobile_credential.expires_at,
            self.now + timedelta(days=180),
        )

    def test_trusted_browser_capacity_is_bounded(self):
        manager = BrowserSessionManager(
            device_auth_manager=self.device_manager,
            session_ttl_seconds=30 * 24 * 60 * 60,
            max_active_sessions=1,
            now=lambda: self.now,
        )
        first = self.device_manager.create_pairing_challenge()
        manager.claim_pairing_code(first.pairing_code, "First browser")
        second = self.device_manager.create_pairing_challenge()

        with self.assertRaises(BrowserSessionCapacityExceeded):
            manager.claim_pairing_code(second.pairing_code, "Second browser")

    def test_protected_dashboard_and_sensitive_apis_reject_anonymous_access(self):
        for method, path in (
            ("GET", "/api/v1/dashboard/frames"),
            ("GET", "/api/v1/dashboard/frames/48/image"),
            ("GET", "/api/v1/dashboard/qa-history"),
            ("GET", "/api/v1/dashboard/live/status"),
            (
                "POST",
                "/api/v1/dashboard/live/sessions/one/viewers",
            ),
            ("GET", "/search"),
            ("POST", "/ask"),
        ):
            with self.subTest(path=path):
                response = self.client.request(method, path)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers["cache-control"], "no-store")

        shell = self.client.get("/dashboard")
        self.assertEqual(shell.status_code, 200)
        self.assertTrue(shell.json()["dashboard"])

    def test_paired_session_accesses_dashboard_reads_without_bearer_tokens(self):
        self.pair()

        for path in (
            "/dashboard",
            "/api/v1/dashboard/frames",
            "/api/v1/dashboard/qa-history",
            "/api/v1/dashboard/live/status",
            "/search",
        ):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_csrf_is_required_for_cookie_authenticated_state_changes(self):
        paired = self.pair().json()

        missing = self.client.post("/ask")
        invalid = self.client.post(
            "/ask",
            headers={"X-CSRF-Token": "incorrect"},
        )
        accepted = self.client.post(
            "/ask",
            headers={"X-CSRF-Token": paired["csrf_token"]},
        )

        self.assertEqual(missing.status_code, 403)
        self.assertEqual(invalid.status_code, 403)
        self.assertEqual(accepted.status_code, 200)

    def test_device_bearer_remains_supported_without_csrf(self):
        challenge = self.device_manager.create_pairing_challenge()
        issued = self.device_manager.claim_pairing_code(
            challenge.pairing_code,
            "NORYA iPhone",
        )

        response = self.client.post(
            "/ask",
            headers={"Authorization": f"Bearer {issued.access_token}"},
        )

        self.assertEqual(response.status_code, 200)

    def test_expiration_and_device_revocation_invalidate_session(self):
        paired = self.pair().json()
        self.assertEqual(
            self.client.get("/api/v1/dashboard/frames").status_code,
            200,
        )

        self.device_manager.revoke(paired["device_id"])
        revoked = self.client.get("/api/v1/dashboard/frames")
        self.assertEqual(revoked.status_code, 401)
        self.assertIn("Max-Age=0", revoked.headers["set-cookie"])

        second_client = TestClient(
            self.app,
            base_url="https://norya.test",
        )
        try:
            challenge = self.device_manager.create_pairing_challenge()
            paired_again = second_client.post(
                "/api/v1/dashboard/auth/pair",
                json={
                    "pairing_code": challenge.pairing_code,
                    "browser_name": "Second browser",
                },
            )
            self.assertEqual(paired_again.status_code, 201)
            self.now += timedelta(seconds=61)
            expired = second_client.get("/api/v1/dashboard/frames")
            self.assertEqual(expired.status_code, 401)
        finally:
            second_client.close()

    def test_logout_requires_csrf_and_terminates_server_session(self):
        paired = self.pair().json()

        rejected = self.client.post("/api/v1/dashboard/auth/logout")
        accepted = self.client.post(
            "/api/v1/dashboard/auth/logout",
            headers={"X-CSRF-Token": paired["csrf_token"]},
        )

        self.assertEqual(rejected.status_code, 403)
        self.assertEqual(accepted.status_code, 200)
        self.assertFalse(accepted.json()["authenticated"])
        self.assertEqual(self.session_manager.active_count(), 0)
        self.assertEqual(
            self.client.get("/api/v1/dashboard/auth/session").status_code,
            401,
        )

    def test_browser_session_does_not_grant_administrator_permission(self):
        paired = self.pair().json()
        with patch(
            "backend.app.core.security.PRIVACY_ADMIN_TOKEN",
            "a" * 32,
        ):
            response = self.client.post(
                "/api/v1/privacy/admin",
                headers={"X-CSRF-Token": paired["csrf_token"]},
            )

        self.assertEqual(response.status_code, 401)

    def test_one_time_admin_code_elevates_session_without_exposing_bearer(self):
        paired = self.pair().json()
        admin_headers = {"Authorization": f"Bearer {'a' * 32}"}
        with patch(
            "backend.app.core.security.PRIVACY_ADMIN_TOKEN",
            "a" * 32,
        ):
            denied = self.client.post(
                "/api/v1/auth/dashboard-administrator-codes"
            )
            challenge = self.client.post(
                "/api/v1/auth/dashboard-administrator-codes",
                headers=admin_headers,
            )
            self.assertEqual(challenge.status_code, 201)
            elevated = self.client.post(
                "/api/v1/dashboard/auth/administrator",
                json={"pairing_code": challenge.json()["pairing_code"]},
                headers={"X-CSRF-Token": paired["csrf_token"]},
            )
            admin_response = self.client.post(
                "/api/v1/privacy/admin",
                headers={"X-CSRF-Token": paired["csrf_token"]},
            )

        self.assertEqual(denied.status_code, 401)
        self.assertEqual(elevated.status_code, 200)
        self.assertTrue(elevated.json()["administrator"])
        self.assertEqual(
            elevated.json()["administrator_expires_at"],
            (self.now + timedelta(seconds=30)).isoformat().replace(
                "+00:00", "Z"
            ),
        )
        self.assertNotIn("access_token", elevated.json())
        self.assertEqual(admin_response.status_code, 200)

        restarted_manager = BrowserSessionManager(
            device_auth_manager=self.device_manager,
            session_ttl_seconds=60,
            max_active_sessions=4,
            administrator_elevation_ttl_seconds=30,
            now=lambda: self.now,
        )
        after_restart = restarted_manager.authenticate(
            self.client.cookies.get(BROWSER_SESSION_COOKIE)
        )
        self.assertFalse(after_restart.administrator)

        reused = self.client.post(
            "/api/v1/dashboard/auth/administrator",
            json={"pairing_code": challenge.json()["pairing_code"]},
            headers={"X-CSRF-Token": paired["csrf_token"]},
        )
        self.assertEqual(reused.status_code, 401)

        self.now += timedelta(seconds=31)
        ordinary = self.client.get("/api/v1/dashboard/auth/session")
        self.assertEqual(ordinary.status_code, 200)
        self.assertFalse(ordinary.json()["administrator"])
        self.assertIsNone(ordinary.json()["administrator_expires_at"])

    def test_enforcement_remains_configurably_disabled(self):
        app = FastAPI()
        app.add_middleware(
            EssentialSecurityMiddleware,
            device_auth_required=False,
            dashboard_auth_required=False,
            rate_limiting_enabled=False,
            auth_manager=self.device_manager,
            browser_session_manager=self.session_manager,
        )

        @app.get("/dashboard")
        def dashboard():
            return {"dashboard": True}

        with TestClient(app) as client:
            response = client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")


if __name__ == "__main__":
    unittest.main()
