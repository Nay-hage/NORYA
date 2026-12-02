import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.question_answering import Evidence, GroundedAnswer
from backend.app.services.qwen_inference import QwenInferenceBusy
from backend.app.services.vision_language import (
    VisionProviderResponseError,
    VisionProviderTimeout,
    VisionProviderUnavailable,
    get_vision_provider,
)


class Provider:
    pass


class AskApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.dependency_overrides[get_vision_provider] = lambda: Provider()
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.clear()

    def test_ask_response_and_validation(self):
        grounded = GroundedAnswer(
            answer="Your phone was last seen on a table.",
            language="en",
            evidence=[Evidence(32, "2026-11-16T12:00:00", 0.84)],
            uncertain=False,
        )

        recorder = AsyncMock(return_value=None)
        with (
            patch(
                "backend.app.api.ask.answer_question",
                new=AsyncMock(return_value=grounded),
            ),
            patch(
                "backend.app.api.ask.persist_historical_answer",
                new=recorder,
            ),
        ):
            response = self.client.post(
                "/ask",
                json={"question": "Where was my phone?", "language": "en"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["evidence"][0]["frame_id"], 32)
        self.assertNotIn("filename", response.json()["evidence"][0])
        self.assertEqual(recorder.await_count, 1)
        self.assertEqual(recorder.await_args.args[0], "Where was my phone?")
        self.assertIs(recorder.await_args.args[1], grounded)
        self.assertEqual(
            self.client.post(
                "/ask", json={"question": "   ", "language": "en"}
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(
                "/ask", json={"question": "Question", "language": "de"}
            ).status_code,
            422,
        )

    def test_provider_failures_are_graceful(self):
        for error, expected_status in (
            (VisionProviderUnavailable("offline"), 503),
            (VisionProviderTimeout("timeout"), 504),
            (VisionProviderResponseError("invalid evidence"), 502),
        ):
            with patch(
                "backend.app.api.ask.answer_question",
                new=AsyncMock(side_effect=error),
            ):
                response = self.client.post(
                    "/ask",
                    json={"question": "Question", "language": "en"},
                )

            self.assertEqual(response.status_code, expected_status)

    def test_busy_response_is_localized_and_retryable(self):
        for language, expected in (
            ("en", "vision service is busy"),
            ("fr", "service de vision est occupé"),
            ("ar", "خدمة الرؤية مشغولة"),
        ):
            with (
                self.subTest(language=language),
                patch(
                    "backend.app.api.ask.answer_question",
                    new=AsyncMock(side_effect=QwenInferenceBusy("queue_full")),
                ),
            ):
                response = self.client.post(
                    "/ask",
                    json={"question": "Question", "language": language},
                )

            self.assertEqual(response.status_code, 503)
            self.assertIn(expected, response.json()["detail"])
            self.assertEqual(response.headers["retry-after"], "5")

    def test_existing_search_endpoint_still_works(self):
        with patch(
            "backend.app.api.search.find_frames",
            return_value=[{"id": 32}],
        ):
            response = self.client.get("/search", params={"q": "phone"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{"id": 32}])


if __name__ == "__main__":
    unittest.main()
