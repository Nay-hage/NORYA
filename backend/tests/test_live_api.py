import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.automatic_embeddings import (
    get_automatic_embedding_service,
)
from backend.app.services.live_sessions import (
    LiveQuestionSnapshot,
    LiveViewerAnswer,
    LiveViewerSource,
    LiveSessionManager,
    get_live_session_manager,
)
from backend.app.services.qwen_inference import QwenInferenceBusy
from backend.app.services.vision_language import (
    VisionAnswer,
    VisionProviderMetrics,
    get_vision_provider,
)


class MutableClock:
    def __init__(self):
        self.now = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


class FakeEmbeddingService:
    def __init__(self):
        self.calls = []

    async def enqueue(self, frame_id, description):
        self.calls.append((frame_id, description))
        return True


class FailingEmbeddingService:
    async def enqueue(self, frame_id, description):
        raise RuntimeError("queue unavailable")


class FakeVisionProvider:
    def __init__(self):
        self.calls = []

    def answer(
        self,
        question,
        language,
        images,
        *,
        evidence_context="historical",
    ):
        self.calls.append((question, language, images, evidence_context))
        return VisionAnswer(
            answer="A water bottle is visible.",
            uncertain=False,
            supported_image_indices=(1,),
            visible_objects=("bottle",),
            provider_metrics=VisionProviderMetrics(
                model_identifier="local-qwen",
                model_loading_ms=1200.0,
                prompt_evaluation_ms=2400.0,
                token_generation_ms=800.0,
                input_tokens=412,
                output_tokens=18,
            ),
        )


class LiveApiTests(unittest.TestCase):
    def setUp(self):
        self.clock = MutableClock()
        self.manager = LiveSessionManager(
            ttl_seconds=60,
            question_wait_seconds=0.01,
            clock=self.clock,
        )
        app.dependency_overrides[get_live_session_manager] = (
            lambda: self.manager
        )
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.pop(get_live_session_manager, None)
        app.dependency_overrides.pop(get_vision_provider, None)

    def create_session(self):
        response = self.client.post("/api/v1/live/sessions")
        self.assertEqual(response.status_code, 201)
        return response.json()

    @staticmethod
    def authorization(token):
        return {"Authorization": f"Bearer {token}"}

    def test_session_creation_authorization_status_and_termination(self):
        created = self.create_session()
        path = f"/api/v1/live/sessions/{created['session_id']}"

        missing = self.client.get(f"{path}/status")
        invalid = self.client.get(
            f"{path}/status", headers=self.authorization("incorrect")
        )
        valid = self.client.get(
            f"{path}/status",
            headers=self.authorization(created["access_token"]),
        )
        deleted = self.client.delete(
            path, headers=self.authorization(created["access_token"])
        )
        after_delete = self.client.get(
            f"{path}/status",
            headers=self.authorization(created["access_token"]),
        )

        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 401)
        self.assertEqual(valid.status_code, 200)
        self.assertEqual(valid.json()["status"], "waiting")
        self.assertEqual(valid.json()["frames_received"], 0)
        self.assertEqual(valid.json()["frames_sampled"], 0)
        self.assertEqual(valid.json()["frames_accepted"], 0)
        self.assertEqual(valid.json()["frames_rejected"], 0)
        self.assertEqual(valid.json()["frames_dropped"], 0)
        self.assertEqual(valid.json()["processing_errors"], 0)
        self.assertEqual(valid.json()["accepted_frame_ids"], [])
        self.assertIsNone(valid.json()["video_width"])
        self.assertIsNone(valid.json()["inbound_bitrate_bps"])
        self.assertNotIn("access_token", valid.json())
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(after_delete.status_code, 410)

    def test_producer_telemetry_requires_session_token_and_is_reported(self):
        created = self.create_session()
        path = f"/api/v1/live/sessions/{created['session_id']}/telemetry"
        payload = {
            "media_bitrate_bps": 1850000,
            "available_outgoing_bitrate_bps": 2800000,
            "target_encoder_bitrate_bps": 1800000,
            "encoder_fps": 24.0,
            "capture_width": 1920,
            "capture_height": 1080,
            "capture_fps": 20.0,
            "camera_focus_mode": "continuous_auto",
            "camera_exposure_mode": "continuous_auto",
            "frame_width": 720,
            "frame_height": 1280,
            "encoder_average_qp": 27.5,
            "encoder_average_encode_time_ms": 4.2,
            "nack_count": 3,
            "pli_count": 1,
            "packets_sent": 450,
            "packets_lost": 2,
            "fraction_lost": 0.004,
            "round_trip_time_ms": 8.5,
            "quality_limitation_reason": "none",
            "codec": "video/H264",
        }

        unauthorized = self.client.put(path, json=payload)
        updated = self.client.put(
            path,
            headers=self.authorization(created["access_token"]),
            json=payload,
        )
        status_response = self.client.get(
            path.removesuffix("/telemetry") + "/status",
            headers=self.authorization(created["access_token"]),
        )

        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(updated.status_code, 204)
        self.assertEqual(
            status_response.json()["producer_media_bitrate_bps"],
            1850000,
        )
        self.assertAlmostEqual(
            status_response.json()["producer_packet_loss_percent"],
            0.4,
        )
        self.assertEqual(status_response.json()["producer_rtt_ms"], 8.5)
        self.assertEqual(
            status_response.json()["producer_capture_width"],
            1920,
        )
        self.assertEqual(
            status_response.json()["producer_camera_focus_mode"],
            "continuous_auto",
        )
        self.assertEqual(
            status_response.json()["producer_encoder_average_qp"],
            27.5,
        )

    def test_proactive_observation_control_and_event_contract(self):
        created = self.create_session()
        path = f"/api/v1/live/sessions/{created['session_id']}"
        headers = self.authorization(created["access_token"])

        missing = self.client.put(
            f"{path}/observations",
            json={"enabled": True},
        )
        invalid = self.client.put(
            f"{path}/observations",
            headers=self.authorization("incorrect"),
            json={"enabled": True},
        )
        enabled = self.client.put(
            f"{path}/observations",
            headers=headers,
            json={"enabled": True},
        )

        state = self.manager._sessions[created["session_id"]]
        detection = {
            "label": "person",
            "confidence": 0.90,
            "bbox_x_min": 100.0,
            "bbox_x_max": 200.0,
        }
        for _ in range(2):
            state.proactive_observations.observe(
                detections=[detection],
                captured_at=self.clock.now,
                image_width=300,
                image_height=200,
                scene_hash=(False,) * 64,
            )

        delivered = self.client.get(
            f"{path}/observations/events",
            headers=headers,
        )
        sequence = delivered.json()["event"]["sequence"]
        duplicate = self.client.get(
            f"{path}/observations/events?after_sequence={sequence}",
            headers=headers,
        )
        disabled = self.client.put(
            f"{path}/observations",
            headers=headers,
            json={"enabled": False},
        )
        after_disable = self.client.get(
            f"{path}/observations/events",
            headers=headers,
        )

        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 401)
        self.assertEqual(enabled.status_code, 200)
        self.assertEqual(enabled.json(), {"enabled": True, "sequence": 0})
        self.assertEqual(delivered.status_code, 200)
        self.assertEqual(
            delivered.json(),
            {
                "enabled": True,
                "sequence": 1,
                "event": {
                    "sequence": 1,
                    "category": "person",
                    "position": "center",
                    "observed_at": "2026-11-17T12:00:00Z",
                    "expires_at": "2026-11-17T12:00:03Z",
                },
            },
        )
        self.assertEqual(duplicate.json()["sequence"], 1)
        self.assertIsNone(duplicate.json()["event"])
        self.assertEqual(disabled.json(), {"enabled": False, "sequence": 1})
        self.assertEqual(
            after_disable.json(),
            {"enabled": False, "sequence": 1, "event": None},
        )

    def test_proactive_event_endpoint_validates_bounds_and_termination(self):
        created = self.create_session()
        path = f"/api/v1/live/sessions/{created['session_id']}"
        headers = self.authorization(created["access_token"])

        oversized_wait = self.client.get(
            f"{path}/observations/events?wait_seconds=21",
            headers=headers,
        )
        deleted = self.client.delete(path, headers=headers)
        after_delete = self.client.get(
            f"{path}/observations/events",
            headers=headers,
        )

        self.assertEqual(oversized_wait.status_code, 422)
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(after_delete.status_code, 410)

    def test_invalid_identifiers_sdp_and_extra_fields_are_rejected(self):
        created = self.create_session()
        headers = self.authorization(created["access_token"])
        invalid_id = self.client.get(
            "/api/v1/live/sessions/not-a-uuid/status", headers=headers
        )
        invalid_sdp = self.client.post(
            f"/api/v1/live/sessions/{created['session_id']}/offer",
            headers=headers,
            json={"type": "offer", "sdp": "v=0\r\n"},
        )
        extra_field = self.client.post(
            f"/api/v1/live/sessions/{created['session_id']}/offer",
            headers=headers,
            json={"type": "offer", "sdp": "v=0", "token": "leak"},
        )

        self.assertEqual(invalid_id.status_code, 422)
        self.assertEqual(invalid_sdp.status_code, 422)
        self.assertEqual(invalid_sdp.json()["detail"], "Invalid WebRTC offer.")
        self.assertEqual(extra_field.status_code, 422)

    def test_existing_health_endpoint_remains_available(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {"message": "Multimedia AI Backend is running!"}
        )

    def test_upload_frame_response_contract_remains_available(self):
        response = self.client.post("/upload-frame", content=b"not-an-image")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(), {"saved": False, "reason": "Invalid image."}
        )

    def test_upload_frame_rejects_oversized_body_before_processing(self):
        with (
            patch("backend.app.api.frames.FRAME_UPLOAD_MAX_BYTES", 4),
            patch("backend.app.api.frames.process_frame") as processor,
        ):
            response = self.client.post("/upload-frame", content=b"12345")

        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.json()["detail"], "The frame is too large.")
        processor.assert_not_called()

    def test_accepted_upload_queues_embedding_and_preserves_response(self):
        embedding_service = FakeEmbeddingService()
        app.dependency_overrides[get_automatic_embedding_service] = (
            lambda: embedding_service
        )
        result = {
            "saved": True,
            "reason": "Frame saved successfully.",
            "frame_id": 41,
            "filename": "frame.jpg",
            "embedding_description": "Detected objects: person.",
        }

        try:
            with (
                patch(
                    "backend.app.api.frames.visual_memory_persistence_options",
                    return_value={
                        "persist": False,
                        "face_blurring_enabled": True,
                    },
                ),
                patch(
                    "backend.app.api.frames.process_frame",
                    return_value=result,
                ) as processor,
            ):
                response = self.client.post(
                    "/upload-frame",
                    content=b"encoded-image",
                )
        finally:
            app.dependency_overrides.pop(
                get_automatic_embedding_service,
                None,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"saved": True, "reason": "Frame saved successfully."},
        )
        processor.assert_called_once_with(
            b"encoded-image",
            include_metadata=True,
            persist=False,
            face_blurring_enabled=True,
        )
        self.assertEqual(
            embedding_service.calls,
            [(41, "Detected objects: person.")],
        )

    def test_accepted_upload_without_metadata_is_not_queued(self):
        embedding_service = FakeEmbeddingService()
        app.dependency_overrides[get_automatic_embedding_service] = (
            lambda: embedding_service
        )
        result = {
            "saved": True,
            "reason": "Frame saved successfully.",
            "frame_id": 42,
            "filename": "frame.jpg",
            "embedding_description": None,
        }

        try:
            with patch(
                "backend.app.api.frames.process_frame",
                return_value=result,
            ):
                response = self.client.post(
                    "/upload-frame",
                    content=b"encoded-image",
                )
        finally:
            app.dependency_overrides.pop(
                get_automatic_embedding_service,
                None,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(embedding_service.calls, [])

    def test_embedding_scheduling_failure_does_not_change_saved_response(self):
        app.dependency_overrides[get_automatic_embedding_service] = (
            lambda: FailingEmbeddingService()
        )
        result = {
            "saved": True,
            "reason": "Frame saved successfully.",
            "frame_id": 43,
            "filename": "frame.jpg",
            "embedding_description": "Detected objects: person.",
        }

        try:
            with (
                patch(
                    "backend.app.api.frames.process_frame",
                    return_value=result,
                ),
                self.assertLogs(
                    "backend.app.api.frames",
                    level="ERROR",
                ),
            ):
                response = self.client.post(
                    "/upload-frame",
                    content=b"encoded-image",
                )
        finally:
            app.dependency_overrides.pop(
                get_automatic_embedding_service,
                None,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"saved": True, "reason": "Frame saved successfully."},
        )

    def test_expired_session_returns_gone_then_is_removed(self):
        created = self.create_session()
        path = f"/api/v1/live/sessions/{created['session_id']}/status"
        headers = self.authorization(created["access_token"])
        self.clock.now += timedelta(seconds=61)

        expired = self.client.get(path, headers=headers)
        removed = self.client.get(path, headers=headers)

        self.assertEqual(expired.status_code, 410)
        self.assertEqual(removed.status_code, 410)

    def test_live_question_requires_token_and_uses_only_session_snapshot(self):
        created = self.create_session()
        state = self.manager._sessions[created["session_id"]]
        state.connection_state = "connected"
        state.status = "receiving"
        state.last_frame_at = self.clock.now
        state.processed_sequence = 1
        state.latest_snapshot = LiveQuestionSnapshot(
            content=b"session-image",
            captured_at=self.clock.now,
            frame_id=59,
            sequence=1,
        )
        provider = FakeVisionProvider()
        app.dependency_overrides[get_vision_provider] = lambda: provider
        path = f"/api/v1/live/sessions/{created['session_id']}/ask"
        payload = {"question": "What is visible?", "language": "en"}

        missing = self.client.post(path, json=payload)
        invalid = self.client.post(
            path,
            headers=self.authorization("incorrect"),
            json=payload,
        )
        recorder = AsyncMock(return_value=None)
        with patch(
            "backend.app.api.live.persist_live_answer",
            new=recorder,
        ):
            valid = self.client.post(
                path,
                headers=self.authorization(created["access_token"]),
                json=payload,
            )

        self.assertEqual(missing.status_code, 401)
        self.assertEqual(invalid.status_code, 401)
        self.assertEqual(valid.status_code, 200)
        self.assertEqual(
            valid.json(),
            {
                "answer": "A water bottle is visible.",
                "language": "en",
                "uncertain": False,
                "evidence": {
                    "captured_at": "2026-11-17T12:00:00Z",
                    "frame_id": 59,
                },
            },
        )
        self.assertEqual(len(provider.calls), 1)
        question, language, images, context = provider.calls[0]
        self.assertEqual(question, "What is visible?")
        self.assertEqual(language, "en")
        self.assertEqual(images[0].content, b"session-image")
        self.assertEqual(context, "live")
        self.assertEqual(recorder.await_count, 1)
        self.assertEqual(recorder.await_args.args[0], "What is visible?")
        events = [
            event
            for event in self.manager.recent_transport_diagnostics()
            if event["session_id"] == created["session_id"]
        ]
        by_name = {event["event"]: event for event in events}
        self.assertIn("question_snapshot_wait_started", by_name)
        self.assertIn("question_snapshot_selected", by_name)
        self.assertIn("question_provider_started", by_name)
        self.assertIn("question_provider_completed", by_name)
        self.assertIn("question_http_completed", by_name)
        self.assertEqual(
            by_name["question_snapshot_selected"]["acceptance_mode"],
            "strict",
        )
        self.assertEqual(
            by_name["question_http_completed"]["status_code"],
            200,
        )
        self.assertGreaterEqual(
            by_name["question_provider_completed"]["duration_ms"],
            0,
        )
        provider_event = by_name["question_provider_completed"]
        self.assertEqual(provider_event["model_loading_duration_ms"], 1200.0)
        self.assertEqual(
            provider_event["prompt_image_evaluation_duration_ms"],
            2400.0,
        )
        self.assertEqual(provider_event["generation_duration_ms"], 800.0)
        self.assertEqual(provider_event["input_tokens"], 412)
        self.assertEqual(provider_event["output_tokens"], 18)
        self.assertGreaterEqual(provider_event["provider_total_duration_ms"], 0)

    def test_live_question_returns_conflict_without_ready_camera_frame(self):
        created = self.create_session()
        path = f"/api/v1/live/sessions/{created['session_id']}/ask"

        response = self.client.post(
            path,
            headers=self.authorization(created["access_token"]),
            json={"question": "What is visible?", "language": "en"},
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json()["detail"],
            "A recent clear camera frame is not ready.",
        )

    def test_live_question_busy_response_is_localized(self):
        created = self.create_session()
        state = self.manager._sessions[created["session_id"]]
        state.connection_state = "connected"
        state.status = "receiving"
        state.last_frame_at = self.clock.now
        state.processed_sequence = 1
        state.latest_snapshot = LiveQuestionSnapshot(
            content=b"session-image",
            captured_at=self.clock.now,
            frame_id=59,
            sequence=1,
        )
        path = f"/api/v1/live/sessions/{created['session_id']}/ask"

        with patch(
            "backend.app.api.live.answer_live_question",
            new=AsyncMock(side_effect=QwenInferenceBusy("queue_timeout", 15.0)),
        ):
            response = self.client.post(
                path,
                headers=self.authorization(created["access_token"]),
                json={"question": "شو في قدامي؟", "language": "ar"},
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("خدمة الرؤية مشغولة", response.json()["detail"])
        self.assertEqual(response.headers["retry-after"], "5")

    def test_dashboard_live_status_and_viewer_lifecycle_contract(self):
        session_id = "9d7d386f-23a6-41b1-8da4-30f20b73955a"
        viewer_id = "71e1538b-d253-451e-b57d-7ead968e822b"
        offer = "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n"
        answer = "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n"

        self.manager.get_viewer_source = AsyncMock(
            return_value=LiveViewerSource(
                available=True,
                session_id=session_id,
                last_frame_at=self.clock.now,
                video_width=720,
                video_height=1280,
                received_fps=29.8,
                inbound_bitrate_bps=3200000,
                video_codec="H264/90000",
                latest_jpeg_bytes=185000,
                latest_jpeg_quality=95,
                latest_jpeg_encode_ms=3.2,
                latest_processing_ms=410.5,
                producer_media_bitrate_bps=1850000,
                producer_available_outgoing_bitrate_bps=2800000,
                producer_target_encoder_bitrate_bps=1800000,
                producer_encoder_fps=24.0,
                producer_packet_loss_percent=0.4,
                producer_rtt_ms=8.5,
                producer_quality_limitation_reason="none",
                producer_codec="video/H264",
                viewer_media_bitrate_bps=1900000,
                viewer_packet_loss_percent=0.2,
                viewer_rtt_ms=6.0,
                viewer_codec="H264/90000",
                frames_received=240,
                frames_sampled=8,
                frames_accepted=2,
                frames_rejected=6,
                latest_selection_reason="duplicate",
                latest_saved_frame_id=423,
                latest_saved_at=self.clock.now,
                latest_persistence_latency_ms=415.0,
            )
        )
        self.manager.create_viewer = AsyncMock(
            return_value=LiveViewerAnswer(
                viewer_id=viewer_id,
                session_id=session_id,
                sdp=answer,
                type="answer",
            )
        )
        self.manager.remove_viewer = AsyncMock(return_value=True)

        status_response = self.client.get("/api/v1/dashboard/live/status")
        offer_response = self.client.post(
            f"/api/v1/dashboard/live/sessions/{session_id}/viewers",
            json={"sdp": offer, "type": "offer"},
        )
        delete_response = self.client.delete(
            f"/api/v1/dashboard/live/sessions/{session_id}/viewers/{viewer_id}"
        )

        self.assertEqual(status_response.status_code, 200)
        self.assertTrue(status_response.json()["available"])
        self.assertEqual(status_response.json()["video_width"], 720)
        self.assertEqual(
            status_response.json()["inbound_bitrate_bps"],
            3200000,
        )
        self.assertEqual(
            status_response.json()["producer_media_bitrate_bps"],
            1850000,
        )
        self.assertEqual(
            status_response.json()["viewer_media_bitrate_bps"],
            1900000,
        )
        self.assertEqual(status_response.json()["latest_saved_frame_id"], 423)
        self.assertEqual(offer_response.status_code, 200)
        self.assertEqual(offer_response.json()["viewer_id"], viewer_id)
        self.assertEqual(delete_response.status_code, 204)
        self.manager.create_viewer.assert_awaited_once_with(session_id, offer)
        self.manager.remove_viewer.assert_awaited_once_with(
            session_id,
            viewer_id,
        )

    def test_dashboard_live_status_reports_no_camera(self):
        response = self.client.get("/api/v1/dashboard/live/status")

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertFalse(payload["available"])
        self.assertIsNone(payload["session_id"])
        self.assertIsNone(payload["last_frame_at"])
        self.assertIsNone(payload["producer_media_bitrate_bps"])
        self.assertIsNone(payload["viewer_media_bitrate_bps"])
        self.assertEqual(payload["frames_sampled"], 0)


if __name__ == "__main__":
    unittest.main()
