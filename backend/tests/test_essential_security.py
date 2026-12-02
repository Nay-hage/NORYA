import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.app.core.security import require_administrator
from backend.app.core.security_middleware import EssentialSecurityMiddleware
from backend.app.services.browser_sessions import (
    BROWSER_SESSION_COOKIE,
    BrowserSessionManager,
)
from backend.app.services.device_auth import DeviceAuthManager
from backend.app.services.rate_limiting import BoundedRateLimiter
from backend.tests.test_device_auth import MemoryCredentialStore


class EssentialSecurityMiddlewareTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 28, 20, 0, tzinfo=UTC)
        self.store = MemoryCredentialStore(lambda: self.now)
        self.manager = DeviceAuthManager(
            store=self.store,
            now=lambda: self.now,
        )
        self.browser_session_manager = BrowserSessionManager(
            device_auth_manager=self.manager,
            now=lambda: self.now,
        )
        challenge = self.manager.create_pairing_challenge()
        self.issued = self.manager.claim_pairing_code(
            challenge.pairing_code,
            "NORYA iPhone",
        )

    def build_app(
        self,
        *,
        auth_required=True,
        rate_limiting=False,
        rate_limits=None,
    ):
        app = FastAPI()
        app.add_middleware(
            EssentialSecurityMiddleware,
            device_auth_required=auth_required,
            rate_limiting_enabled=rate_limiting,
            auth_manager=self.manager,
            browser_session_manager=self.browser_session_manager,
            rate_limiter=BoundedRateLimiter(max_identities=32),
            rate_limits=rate_limits,
            trusted_proxy_ips=frozenset(),
        )

        @app.get("/")
        def root():
            return {"ok": True}

        @app.post("/ask")
        def ask():
            return {"answer": "private"}

        @app.get("/dashboard")
        def dashboard_shell():
            return {"contains_private_data": False}

        @app.post("/api/v1/live/sessions")
        def create_session():
            return {"access_token": "session-only"}

        @app.get("/api/v1/live/sessions/{session_id}/status")
        def session_status(session_id: str):
            return {"session_id": session_id}

        @app.post("/api/v1/privacy/admin")
        def admin_only(_: bool = Depends(require_administrator)):
            return {"admin": True}

        return app

    def device_headers(self):
        return {
            "Authorization": f"Bearer {self.issued.access_token}"
        }

    def test_sensitive_application_surfaces_require_paired_device(self):
        app = self.build_app()
        with TestClient(app) as client:
            for method, path in (
                ("GET", "/search"),
                ("POST", "/ask"),
                ("POST", "/upload-frame"),
                ("GET", "/camera"),
                ("GET", "/api/v1/dashboard/overview"),
                ("GET", "/api/v1/dashboard/frames/1/image"),
                ("GET", "/api/v1/vision-provider"),
                ("POST", "/api/v1/live/sessions"),
            ):
                with self.subTest(path=path):
                    response = client.request(method, path)
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.headers["cache-control"], "no-store")

            allowed = client.post("/ask", headers=self.device_headers())
            self.assertEqual(allowed.status_code, 200)
            self.assertEqual(allowed.headers["cache-control"], "no-store")
            self.assertEqual(client.get("/").status_code, 200)
            shell = client.get("/dashboard")
            self.assertEqual(shell.status_code, 200)
            self.assertFalse(shell.json()["contains_private_data"])

    def test_revocation_is_effective_and_session_tokens_remain_session_scoped(self):
        app = self.build_app()
        with TestClient(app) as client:
            self.assertEqual(
                client.post("/ask", headers=self.device_headers()).status_code,
                200,
            )
            self.manager.revoke(self.issued.device_id)
            self.assertEqual(
                client.post("/ask", headers=self.device_headers()).status_code,
                401,
            )
            session_response = client.get(
                "/api/v1/live/sessions/one/status",
                headers={"Authorization": "Bearer session-specific-token"},
            )
            self.assertEqual(session_response.status_code, 200)

    def test_device_permission_cannot_replace_administrator_permission(self):
        app = self.build_app()
        with (
            patch(
                "backend.app.core.security.PRIVACY_ADMIN_TOKEN",
                "a" * 32,
            ),
            TestClient(app) as client,
        ):
            device_response = client.post(
                "/api/v1/privacy/admin",
                headers=self.device_headers(),
            )
            self.assertEqual(device_response.status_code, 403)

            admin_response = client.post(
                "/api/v1/privacy/admin",
                headers={"Authorization": f"Bearer {'a' * 32}"},
            )
            self.assertEqual(admin_response.status_code, 200)

    def test_authentication_can_remain_disabled_during_client_transition(self):
        app = self.build_app(auth_required=False)
        with TestClient(app) as client:
            response = client.post("/ask")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_optional_mode_authenticates_supplied_browser_session(self):
        app = self.build_app(auth_required=False)
        browser_device = self.browser_session_manager.claim_pairing_code(
            self.manager.create_pairing_challenge().pairing_code,
            "NORYA Safari",
        )
        browser_session = self.browser_session_manager.create(
            browser_device.access_token
        )
        administrator_code = (
            self.browser_session_manager.create_administrator_challenge()
        )
        self.browser_session_manager.elevate_administrator(
            browser_session.session_token,
            administrator_code.pairing_code,
        )

        with (
            patch(
                "backend.app.core.security.PRIVACY_ADMIN_TOKEN",
                "a" * 32,
            ),
            TestClient(app, base_url="https://norya.test") as client,
        ):
            client.cookies.set(
                BROWSER_SESSION_COOKIE,
                browser_session.session_token,
            )
            response = client.post(
                "/api/v1/privacy/admin",
                headers={"X-CSRF-Token": browser_session.csrf_token},
            )

        self.assertEqual(response.status_code, 200)

    def test_optional_mode_preserves_administrator_separation(self):
        app = self.build_app(auth_required=False)
        browser_device = self.browser_session_manager.claim_pairing_code(
            self.manager.create_pairing_challenge().pairing_code,
            "NORYA Safari",
        )
        browser_session = self.browser_session_manager.create(
            browser_device.access_token
        )

        with (
            patch(
                "backend.app.core.security.PRIVACY_ADMIN_TOKEN",
                "a" * 32,
            ),
            TestClient(app, base_url="https://norya.test") as client,
        ):
            client.cookies.set(
                BROWSER_SESSION_COOKIE,
                browser_session.session_token,
            )
            response = client.post(
                "/api/v1/privacy/admin",
                headers={"X-CSRF-Token": browser_session.csrf_token},
            )

        self.assertEqual(response.status_code, 401)

    def test_optional_mode_rejects_revoked_supplied_browser_session(self):
        app = self.build_app(auth_required=False)
        browser_device = self.browser_session_manager.claim_pairing_code(
            self.manager.create_pairing_challenge().pairing_code,
            "NORYA Safari",
        )
        browser_session = self.browser_session_manager.create(
            browser_device.access_token
        )
        self.manager.revoke(browser_device.device_id)

        with TestClient(app, base_url="https://norya.test") as client:
            client.cookies.set(
                BROWSER_SESSION_COOKIE,
                browser_session.session_token,
            )
            response = client.post(
                "/ask",
                headers={"X-CSRF-Token": browser_session.csrf_token},
            )

        self.assertEqual(response.status_code, 401)
        self.assertIn("Max-Age=0", response.headers["set-cookie"])

    def test_qwen_rate_limit_is_bounded_and_returns_retry_after(self):
        app = self.build_app(
            auth_required=False,
            rate_limiting=True,
            rate_limits={"qwen": 2},
        )
        with TestClient(app) as client:
            responses = [client.post("/ask") for _ in range(3)]

        self.assertTrue(all(item.status_code == 200 for item in responses[:2]))
        self.assertEqual(responses[-1].status_code, 429)
        self.assertGreaterEqual(int(responses[-1].headers["retry-after"]), 1)
        self.assertEqual(responses[-1].headers["cache-control"], "no-store")

    def test_live_session_creation_has_an_independent_bound(self):
        app = self.build_app(
            auth_required=False,
            rate_limiting=True,
            rate_limits={"live-session-create": 1},
        )
        with TestClient(app) as client:
            first = client.post("/api/v1/live/sessions")
            second = client.post("/api/v1/live/sessions")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)


if __name__ == "__main__":
    unittest.main()
