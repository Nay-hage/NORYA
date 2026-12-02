import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app.core.security import require_privacy_admin
from backend.app.main import app


OVERVIEW = {
    "total_frames": 61,
    "total_detections": 84,
    "distinct_objects": 12,
    "recent_captures": 7,
    "latest_capture": "2026-11-22T14:30:00+02:00",
    "database_status": "available",
    "ai_service": {
        "status": "available",
        "provider": "ollama",
        "model": "qwen3-vl:4b-instruct-q4_K_M",
    },
}


class DashboardApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_dashboard_page_and_static_assets_are_served(self):
        response = self.client.get("/dashboard")
        stylesheet = self.client.get("/dashboard/static/dashboard.css")
        viewer_stylesheet = self.client.get(
            "/dashboard/static/dashboard-frame-viewer.css"
        )
        script = self.client.get("/dashboard/static/dashboard.js")
        viewport_script = self.client.get(
            "/dashboard/static/dashboard-viewport.js"
        )
        i18n_script = self.client.get("/dashboard/static/dashboard-i18n.js")

        self.assertEqual(response.status_code, 200)
        self.assertIn("NORYA Dashboard", response.text)
        self.assertIn("Trusted HTTPS access", response.text)
        self.assertIn('id="answer-state"', response.text)
        self.assertIn('id="answer-content" class="answer-content" hidden', response.text)
        self.assertIn('id="live-video"', response.text)
        self.assertIn('id="live-source-diagnostics"', response.text)
        self.assertIn('id="live-persistence-diagnostics"', response.text)
        self.assertIn('id="media-readiness"', response.text)
        self.assertIn('id="live-transport-diagnostics"', response.text)
        self.assertIn('id="live-track-diagnostics"', response.text)
        self.assertIn('id="live-flow-diagnostics"', response.text)
        self.assertIn('id="dashboard-language"', response.text)
        self.assertIn('id="contrast-toggle"', response.text)
        self.assertIn('id="settings-open"', response.text)
        self.assertIn('class="topbar"', response.text)
        self.assertNotIn('class="sidebar"', response.text)
        self.assertIn('data-dashboard-target="dashboard"', response.text)
        self.assertIn('data-dashboard-target="ask"', response.text)
        self.assertIn('data-dashboard-target="settings"', response.text)
        self.assertIn('data-dashboard-section="dashboard"', response.text)
        self.assertIn('data-dashboard-section="ask" hidden', response.text)
        self.assertIn('data-dashboard-section="settings" hidden', response.text)
        self.assertIn('class="diagnostics-disclosure"', response.text)
        self.assertIn("Live vision and visual memory", response.text)
        self.assertIn("Trusted browser access", response.text)
        self.assertEqual(response.text.count('class="settings-category"'), 5)
        self.assertLess(response.text.index('id="live-monitor"'), response.text.index('id="overview"'))
        self.assertLess(response.text.index('id="search"'), response.text.index('id="timeline-grid"'))
        self.assertIn("Aurora Guidance", response.text)
        self.assertIn('id="frame-viewer"', response.text)
        self.assertIn('aria-modal="true"', response.text)
        self.assertIn('id="frame-viewer-image"', response.text)
        self.assertIn('id="frame-viewer-previous"', response.text)
        self.assertIn('id="frame-viewer-next"', response.text)
        self.assertIn('id="auth-gate"', response.text)
        self.assertIn("secure, revocable 30-day trust cookie", response.text)
        self.assertIn('id="pairing-form"', response.text)
        self.assertIn('id="pairing-code"', response.text)
        self.assertIn('pattern="[0-9]{8}"', response.text)
        self.assertIn('id="session-status"', response.text)
        self.assertIn('id="auth-logout"', response.text)
        self.assertIn('id="administrator-code"', response.text)
        self.assertNotIn('id="privacy-token"', response.text)
        self.assertIn('id="frame-viewer-dimensions"', response.text)
        self.assertIn('id="frame-viewer-objects"', response.text)
        self.assertIn('id="frame-viewer-ocr"', response.text)
        self.assertIn('id="live-indicator" hidden', response.text)
        self.assertIn('id="qa-history-list"', response.text)
        self.assertIn('id="qa-history-consent"', response.text)
        self.assertIn('id="face-blurring-enabled"', response.text)
        self.assertIn("does not guarantee anonymity", response.text)
        self.assertIn("Stored frame · not live", response.text)
        self.assertIn("default-src 'self'", response.headers["content-security-policy"])
        self.assertEqual(stylesheet.status_code, 200)
        self.assertEqual(viewer_stylesheet.status_code, 200)
        self.assertIn("text/css", stylesheet.headers["content-type"])
        self.assertIn("text/css", viewer_stylesheet.headers["content-type"])
        self.assertIn("[hidden] { display: none !important; }", stylesheet.text)
        self.assertIn("overflow-wrap: anywhere", stylesheet.text)
        self.assertEqual(script.status_code, 200)
        self.assertEqual(viewport_script.status_code, 200)
        self.assertEqual(i18n_script.status_code, 200)
        self.assertIn('supportedLocales = new Set(["en", "fr", "ar"])', i18n_script.text)
        self.assertIn('document.documentElement.dir = current.locale === "ar" ? "rtl" : "ltr"', i18n_script.text)
        self.assertIn('"إقران هذا المتصفح مع نوريا"', i18n_script.text)
        self.assertIn('"Associer ce navigateur à NORYA"', i18n_script.text)
        self.assertIn("norya.dashboard.highContrast", i18n_script.text)
        self.assertGreaterEqual(i18n_script.text.count('"Open settings"'), 2)
        self.assertGreaterEqual(i18n_script.text.count('"Live vision and visual memory"'), 2)
        self.assertIn("showDashboardView", script.text)
        self.assertIn('window.history.pushState({ dashboardView: nextView }', script.text)
        self.assertIn('window.addEventListener("popstate"', script.text)
        self.assertIn("if (state.asking) return;", script.text)
        self.assertIn('showAnswerState("ready")', script.text)
        self.assertIn("new RTCPeerConnection", script.text)
        self.assertIn('window.addEventListener("pagehide"', script.text)
        self.assertIn('window.location.protocol !== "https:"', script.text)
        self.assertIn("refreshLatestFrameAndTimeline", script.text)
        self.assertIn("await Promise.all([loadOverview(), loadTimeline(true)])", script.text)
        self.assertIn("document.createDocumentFragment()", script.text)
        self.assertIn("window.NoryaViewport.preserve", script.text)
        self.assertIn("overflow-anchor: none", stylesheet.text)
        self.assertIn("global.scrollBy(0, delta)", viewport_script.text)
        self.assertIn("latestFrameSignature", script.text)
        self.assertIn("affected.forEach((card) => card.remove())", script.text)
        self.assertIn("DASHBOARD_VIEWER_RECOVERY_MS = 10000", script.text)
        self.assertIn(
            "Live camera status is temporarily unavailable. Reconnecting…",
            script.text,
        )
        self.assertIn(
            "window.setInterval(refreshLatestFrameAndTimeline, 1000)",
            script.text,
        )
        self.assertIn("Evidence image unavailable", script.text)
        self.assertIn("face_blurring_enabled", script.text)
        self.assertIn("updateBrowserDiagnostics", script.text)
        self.assertIn("setMediaReadiness", script.text)
        self.assertIn("source?.transport_connected", script.text)
        self.assertIn("source?.video_track_received", script.text)
        self.assertIn("source?.media_flowing", script.text)
        self.assertIn("openFrameViewer(frame, open)", script.text)
        self.assertIn("image.naturalWidth", script.text)
        self.assertIn('event.key === "Escape"', script.text)
        self.assertIn('event.key === "ArrowLeft"', script.text)
        self.assertIn('event.key === "ArrowRight"', script.text)
        self.assertIn('addEventListener("pointermove"', script.text)
        self.assertIn('addEventListener("wheel"', script.text)
        self.assertIn("object-fit: contain", stylesheet.text)
        self.assertIn("touch-action: none", stylesheet.text)
        self.assertIn("body.modal-open", stylesheet.text)
        self.assertIn(".auth-gate", stylesheet.text)
        self.assertIn("body.auth-locked", stylesheet.text)
        self.assertIn("X-CSRF-Token", script.text)
        self.assertIn("/api/v1/dashboard/auth/configuration", script.text)
        self.assertIn("error.status !== 404", script.text)
        self.assertIn("isLegacyDashboardOverview", script.text)
        self.assertIn("/api/v1/dashboard/overview", script.text)
        self.assertIn("invalid compatibility response", script.text)
        self.assertIn("/api/v1/dashboard/auth/session", script.text)
        self.assertIn("administrator_expires_at", script.text)
        self.assertIn("maximumTimerDelay", script.text)
        self.assertIn("Trusted browser", script.text)
        self.assertIn("/api/v1/dashboard/auth/administrator", script.text)
        self.assertIn("/api/v1/dashboard/auth/logout", script.text)
        self.assertIn("endAuthenticatedSession", script.text)
        self.assertIn("closeFrameViewer();", script.text)
        self.assertIn("closeLiveViewer({ notify: false });", script.text)
        self.assertNotIn("Authorization", script.text)
        self.assertNotIn("localStorage", script.text)
        self.assertNotIn("sessionStorage", script.text)
        self.assertIn("touch-action: none", viewer_stylesheet.text)
        self.assertIn("body.modal-open", viewer_stylesheet.text)

    def test_question_history_is_protected_and_paginated(self):
        with patch(
            "backend.app.core.security.PRIVACY_ADMIN_TOKEN",
            "a" * 32,
        ):
            unauthorized = self.client.get(
                "/api/v1/dashboard/qa-history"
            )
        self.assertEqual(unauthorized.status_code, 401)

        page = {
            "items": [
                {
                    "id": 7,
                    "question": "Où est mon téléphone ?",
                    "answer": "Il était visible dans une image enregistrée.",
                    "language": "fr",
                    "question_type": "historical",
                    "uncertain": False,
                    "evidence": [
                        {
                            "frame_id": 48,
                            "timestamp": "2026-11-25T12:00:00Z",
                            "similarity": 0.84,
                        }
                    ],
                    "asked_at": "2026-11-25T12:01:00Z",
                }
            ],
            "total": 3,
            "limit": 1,
            "offset": 0,
            "has_more": True,
        }
        app.dependency_overrides[require_privacy_admin] = lambda: True
        try:
            with patch(
                "backend.app.api.dashboard.list_question_answer_history",
                return_value=page,
            ) as mocked:
                response = self.client.get(
                    "/api/v1/dashboard/qa-history",
                    params={"limit": 1, "offset": 0},
                )
        finally:
            app.dependency_overrides.pop(require_privacy_admin, None)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json()["items"][0]["language"], "fr")
        self.assertEqual(
            response.json()["items"][0]["evidence"][0]["frame_id"],
            48,
        )
        mocked.assert_called_once_with(limit=1, offset=0)

    def test_overview_uses_read_only_service_response(self):
        with patch(
            "backend.app.api.dashboard.build_dashboard_overview",
            return_value=OVERVIEW,
        ):
            response = self.client.get("/api/v1/dashboard/overview")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total_frames"], 61)
        self.assertEqual(response.json()["ai_service"]["status"], "available")

    def test_timeline_is_paginated_and_uses_validated_image_urls(self):
        page = {
            "items": [
                {
                    "id": 60,
                    "timestamp": "2026-11-22T14:30:00",
                    "objects": "bottle",
                    "recognized_text": "AQUAFINA",
                    "processing_status": "ready",
                    "image_available": True,
                    "image_width": 720,
                    "image_height": 1280,
                    "file_size": 185000,
                }
            ],
            "total": 3,
            "limit": 1,
            "offset": 0,
            "has_more": True,
        }
        with patch(
            "backend.app.api.dashboard.list_dashboard_frames",
            return_value=page,
        ) as mocked:
            response = self.client.get(
                "/api/v1/dashboard/frames",
                params={"limit": 1, "offset": 0},
            )

        self.assertEqual(response.status_code, 200)
        mocked.assert_called_once_with(limit=1, offset=0)
        self.assertEqual(
            response.json()["items"][0]["image_url"],
            "/api/v1/dashboard/frames/60/image",
        )
        self.assertNotIn("filename", response.json()["items"][0])
        self.assertEqual(response.json()["items"][0]["image_width"], 720)
        self.assertEqual(response.json()["items"][0]["file_size"], 185000)
        self.assertEqual(
            self.client.get(
                "/api/v1/dashboard/frames", params={"limit": 51}
            ).status_code,
            422,
        )

    def test_image_route_serves_only_contained_database_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            captured = root / "captured"
            captured.mkdir()
            image = captured / "frame.jpg"
            image.write_bytes(b"jpeg-data")
            outside = root / "secret.jpg"
            outside.write_bytes(b"private")

            with (
                patch("backend.app.api.dashboard.CAPTURED_FRAMES", captured),
                patch(
                    "backend.app.api.dashboard.get_dashboard_frame_filename",
                    return_value="frame.jpg",
                ),
            ):
                response = self.client.get(
                    "/api/v1/dashboard/frames/60/image"
                )

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.content, b"jpeg-data")
            self.assertEqual(response.headers["content-type"], "image/jpeg")
            self.assertEqual(
                response.headers["cache-control"],
                "no-store",
            )

            with (
                patch("backend.app.api.dashboard.CAPTURED_FRAMES", captured),
                patch(
                    "backend.app.api.dashboard.get_dashboard_frame_filename",
                    return_value="../secret.jpg",
                ),
            ):
                traversal = self.client.get(
                    "/api/v1/dashboard/frames/61/image"
                )

            self.assertEqual(traversal.status_code, 404)
            self.assertNotIn("secret.jpg", traversal.text)

    def test_missing_database_record_and_image_return_not_found(self):
        with patch(
            "backend.app.api.dashboard.get_dashboard_frame_filename",
            return_value=None,
        ):
            missing_record = self.client.get(
                "/api/v1/dashboard/frames/999/image"
            )

        self.assertEqual(missing_record.status_code, 404)
        self.assertEqual(missing_record.json()["detail"], "Frame not found.")


if __name__ == "__main__":
    unittest.main()
