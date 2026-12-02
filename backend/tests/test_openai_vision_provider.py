import json
import unittest
from types import SimpleNamespace

from backend.app.services.openai_vision import OpenAIVisionLanguageProvider
from backend.app.services.vision_language import (
    VISION_ANSWER_SCHEMA,
    VisionImage,
    VisionProviderAuthenticationError,
    VisionProviderResponseError,
    VisionProviderTimeout,
)


def valid_payload():
    return {
        "answer": "A phone is visible.",
        "uncertain": False,
        "supported_image_indices": [1],
        "visible_objects": ["phone"],
        "evidence_quality": "clear",
        "question_assumption_used_as_evidence": False,
    }


class FakeResponses:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return self.response


class OpenAIVisionProviderTests(unittest.TestCase):
    def setUp(self):
        self.image = VisionImage(
            frame_id=12,
            timestamp="2026-11-30T01:00:00+02:00",
            content=b"jpeg-bytes",
        )

    def provider(self, response=None, error=None):
        responses = FakeResponses(response=response, error=error)
        client = SimpleNamespace(responses=responses)
        return OpenAIVisionLanguageProvider(
            client=client,
            model_name="gpt-6.1-terra",
            timeout_seconds=12,
        ), responses

    def test_uses_responses_api_images_store_false_and_strict_schema(self):
        response = SimpleNamespace(
            status="completed",
            output_text=json.dumps(valid_payload()),
            output=[],
            model="gpt-6.1-terra",
            usage=SimpleNamespace(input_tokens=1800, output_tokens=42),
        )
        provider, responses = self.provider(response)

        answer = provider.answer("What is visible?", "en", [self.image])

        self.assertEqual(answer.answer, "A phone is visible.")
        self.assertEqual(answer.supported_image_indices, (1,))
        self.assertEqual(answer.provider_metrics.provider_name, "openai")
        self.assertEqual(answer.provider_metrics.input_tokens, 1800)
        request = responses.calls[0]
        self.assertEqual(request["model"], "gpt-6.1-terra")
        self.assertFalse(request["store"])
        self.assertEqual(request["reasoning"], {"effort": "none"})
        self.assertEqual(request["max_output_tokens"], 256)
        self.assertTrue(request["text"]["format"]["strict"])
        schema = request["text"]["format"]["schema"]
        self.assertNotIn(
            "uniqueItems", schema["properties"]["supported_image_indices"]
        )
        self.assertNotIn(
            "uniqueItems", schema["properties"]["visible_objects"]
        )
        self.assertNotIn(
            "minLength", schema["properties"]["visible_objects"]["items"]
        )
        self.assertEqual(
            schema["properties"]["visible_objects"]["maxItems"], 4
        )
        self.assertTrue(
            VISION_ANSWER_SCHEMA["properties"]["supported_image_indices"][
                "uniqueItems"
            ]
        )
        self.assertTrue(
            VISION_ANSWER_SCHEMA["properties"]["visible_objects"][
                "uniqueItems"
            ]
        )
        self.assertEqual(
            VISION_ANSWER_SCHEMA["properties"]["visible_objects"]["items"][
                "minLength"
            ],
            1,
        )
        image_item = request["input"][0]["content"][1]
        self.assertEqual(image_item["type"], "input_image")
        self.assertEqual(image_item["detail"], "high")
        self.assertTrue(image_item["image_url"].startswith("data:image/jpeg;base64,"))
        serialized = json.dumps(request)
        self.assertNotIn("frame_id", serialized)
        self.assertNotIn("/Users/", serialized)

    def test_refusal_incomplete_and_malformed_outputs_fail_safely(self):
        cases = (
            SimpleNamespace(
                status="completed",
                output_text="{}",
                output=[SimpleNamespace(content=[SimpleNamespace(type="refusal")])],
                usage=None,
            ),
            SimpleNamespace(
                status="incomplete", output_text="{}", output=[], usage=None
            ),
            SimpleNamespace(
                status="completed", output_text="not-json", output=[], usage=None
            ),
        )
        for response in cases:
            with self.subTest(status=response.status, output=response.output_text):
                provider, _ = self.provider(response)
                with self.assertRaises(VisionProviderResponseError):
                    provider.answer("Question", "en", [self.image])

    def test_invalid_evidence_reference_is_rejected(self):
        payload = valid_payload()
        payload["supported_image_indices"] = [2]
        provider, _ = self.provider(
            SimpleNamespace(
                status="completed",
                output_text=json.dumps(payload),
                output=[],
                usage=None,
            )
        )
        with self.assertRaises(VisionProviderResponseError):
            provider.answer("Question", "en", [self.image])

    def test_duplicate_and_empty_values_are_rejected_deterministically(self):
        cases = []
        duplicate_indices = valid_payload()
        duplicate_indices["supported_image_indices"] = [1, 1]
        cases.append(duplicate_indices)
        duplicate_objects = valid_payload()
        duplicate_objects["visible_objects"] = ["Phone", " phone "]
        cases.append(duplicate_objects)
        empty_object = valid_payload()
        empty_object["visible_objects"] = [" "]
        cases.append(empty_object)

        for payload in cases:
            with self.subTest(payload=payload):
                provider, _ = self.provider(
                    SimpleNamespace(
                        status="completed",
                        output_text=json.dumps(payload),
                        output=[],
                        usage=None,
                    )
                )
                with self.assertRaises(VisionProviderResponseError):
                    provider.answer("Question", "en", [self.image])

    def test_token_exhaustion_is_rejected_as_incomplete(self):
        provider, _ = self.provider(
            SimpleNamespace(
                status="incomplete",
                incomplete_details=SimpleNamespace(reason="max_output_tokens"),
                output_text="",
                output=[],
                usage=SimpleNamespace(input_tokens=1200, output_tokens=256),
            )
        )
        with self.assertRaisesRegex(
            VisionProviderResponseError, "incomplete response"
        ):
            provider.answer("Question", "en", [self.image])

    def test_http_400_logs_only_sanitized_upstream_metadata(self):
        error = type(
            "BadRequestError",
            (Exception,),
            {
                "status_code": 400,
                "code": "invalid_json_schema",
                "param": "text.format.schema<private>",
                "request_id": "req_abc-123",
            },
        )("raw private provider body")
        provider, _ = self.provider(error=error)

        with self.assertLogs("norya.openai_vision", level="WARNING") as logs:
            with self.assertRaises(VisionProviderResponseError) as raised:
                provider.answer("Question", "en", [self.image])

        diagnostic = "\n".join(logs.output)
        self.assertIn("status=400", diagnostic)
        self.assertIn("code=invalid_json_schema", diagnostic)
        self.assertIn("parameter=text.format.schema_private_", diagnostic)
        self.assertIn("request_id=req_abc-123", diagnostic)
        self.assertNotIn("raw private provider body", diagnostic)
        self.assertNotIn("raw private provider body", str(raised.exception))

    def test_sdk_errors_are_mapped_without_exposing_provider_body(self):
        AuthenticationError = type("AuthenticationError", (Exception,), {})
        APITimeoutError = type("APITimeoutError", (Exception,), {})
        for error, expected in (
            (AuthenticationError("secret response body"), VisionProviderAuthenticationError),
            (APITimeoutError("secret response body"), VisionProviderTimeout),
        ):
            provider, _ = self.provider(error=error)
            with self.assertRaises(expected) as raised:
                provider.answer("Question", "en", [self.image])
            self.assertNotIn("secret", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
