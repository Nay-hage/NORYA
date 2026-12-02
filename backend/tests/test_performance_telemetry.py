import json
import unittest

from backend.app.services.performance_telemetry import PerformanceTelemetry
from backend.app.services.vision_language import VisionProviderMetrics


class PerformanceTelemetryTests(unittest.TestCase):
    def test_records_bounded_privacy_safe_event(self):
        telemetry = PerformanceTelemetry(enabled=True, buffer_size=1)
        trace = telemetry.start("historical")
        trace.queue_wait_ms = 12.5
        trace.evidence_image_count = 2
        trace.record_stage("e5_embedding", 4.2)
        trace.apply_provider_metrics(
            VisionProviderMetrics(
                model_identifier="local-model",
                model_loading_ms=1.2,
                prompt_evaluation_ms=300.0,
                token_generation_ms=120.0,
                input_tokens=1400,
                output_tokens=80,
            )
        )

        with self.assertLogs("norya.performance", level="INFO") as logs:
            event = trace.finish("success")

        self.assertEqual(telemetry.snapshot(), (event,))
        self.assertEqual(event.request_type, "historical")
        self.assertEqual(event.evidence_image_count, 2)
        self.assertEqual(event.input_tokens, 1400)
        self.assertIn("ollama_prompt_evaluation", event.stages_ms)
        serialized = " ".join(logs.output)
        for private_value in (
            "Where is my phone?",
            "private answer",
            "raw OCR",
            "access-token",
            "image-bytes",
        ):
            self.assertNotIn(private_value, serialized)
        payload = json.loads(serialized.split("norya_vision_performance ", 1)[1])
        self.assertEqual(payload["outcome"], "success")
        self.assertNotIn("question", payload)
        self.assertNotIn("answer", payload)

        second = telemetry.start("live")
        second.finish("timeout")
        self.assertEqual(len(telemetry.snapshot()), 1)
        self.assertEqual(telemetry.snapshot()[0].request_type, "live")

    def test_disabled_telemetry_retains_nothing(self):
        telemetry = PerformanceTelemetry(enabled=False, buffer_size=2)
        trace = telemetry.start("live")
        trace.finish("failure")
        self.assertEqual(telemetry.snapshot(), ())


if __name__ == "__main__":
    unittest.main()
