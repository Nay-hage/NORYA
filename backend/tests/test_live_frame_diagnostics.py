import asyncio
import json
import unittest
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from av import VideoFrame

from backend.app.services.live_frame_diagnostics import (
    LiveFrameDiagnosticStore,
)
from backend.app.services.live_sessions import LiveSessionManager


class LiveFrameDiagnosticStoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_records_are_bounded_private_and_restrictively_persisted(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "frames.json"
            store = LiveFrameDiagnosticStore(path=path, max_records=2)
            for sequence in range(1, 4):
                self.assertTrue(
                    store.record(
                        {
                            "event": "live_frame_diagnostic",
                            "session_id": "session-safe",
                            "sample_sequence": sequence,
                            "relative_timestamp_ms": float(sequence),
                            "focus": {
                                "normalized_laplacian": 0.0,
                                "structural_gradient": None,
                            },
                            "selection": {
                                "perceptual_hash_distance": 6,
                                "perceptual_hash_threshold": 20,
                                "temporal_similarity_boundary": 6,
                                "borderline": True,
                                "borderline_boundary": "temporal_refresh",
                            },
                            "ocr_text": "PRIVATE OCR CONTENT",
                            "raw_image": b"PRIVATE IMAGE CONTENT",
                            "access_token": "SECRET",
                        }
                    )
                )
            await store.flush()

            records = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual([item["sample_sequence"] for item in records], [2, 3])
            self.assertEqual(records[-1]["focus"]["normalized_laplacian"], 0.0)
            self.assertIsNone(records[-1]["focus"]["structural_gradient"])
            self.assertTrue(records[-1]["selection"]["borderline"])
            self.assertEqual(
                records[-1]["selection"]["borderline_boundary"],
                "temporal_refresh",
            )
            serialized = json.dumps(records)
            self.assertNotIn("PRIVATE", serialized)
            self.assertNotIn("SECRET", serialized)
            self.assertNotIn("ocr_text", serialized)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    async def test_write_failure_is_isolated_and_a_later_record_retries(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "frames.json"
            store = LiveFrameDiagnosticStore(path=path, max_records=4)
            with patch.object(
                store,
                "_write_snapshot",
                side_effect=OSError("diagnostic disk unavailable"),
            ):
                store.record(
                    {
                        "session_id": "session-safe",
                        "sample_sequence": 1,
                    }
                )
                await store.flush()

            store.record(
                {
                    "session_id": "session-safe",
                    "sample_sequence": 2,
                }
            )
            await store.flush()
            self.assertTrue(path.exists())
            self.assertEqual(len(json.loads(path.read_text())), 2)


class LiveFrameDiagnosticIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_snapshot_and_historical_results_merge_by_sample(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "frames.json"

            def processor(frame):
                return {
                    "saved": False,
                    "reason": "Frame is too similar.",
                    "selection_reason": "duplicate",
                    "perceptual_distance": 0,
                    "diagnostics": {
                        "quality": {
                            "normalized_laplacian_sharpness": 0.0,
                            "structural_gradient": 123.0,
                            "structure_fraction": 0.02,
                            "focus_ratio": 2.5,
                            "decision": "focused_structured_scene",
                            "accepted": True,
                        },
                        "adaptive_enhancement": {
                            "attempted": False,
                            "technique": "none",
                            "decision": "original_unchanged",
                            "quality_recovered": True,
                            "duration_ms": 0.0,
                            "original_quality": {
                                "luminance": 0.0,
                                "contrast": 20.0,
                                "sharpness": 0.0,
                            },
                            "enhanced_quality": None,
                        },
                        "rejection_reason": "duplicate",
                        "persistence_outcome": "not_attempted",
                    },
                    "pipeline_metrics": {
                        "processing_ms": 12.0,
                        "total_ms": 20.0,
                    },
                }

            manager = LiveSessionManager(
                ttl_seconds=10,
                sample_interval_seconds=1.0,
                frame_processor=processor,
                snapshot_preparer=lambda frame: {
                    "usable": False,
                    "content": None,
                    "focus_reason": "optical_or_motion_blur",
                    "preparation_ms": 3.0,
                },
                frame_diagnostic_path=path,
            )
            credentials = await manager.create_session()
            state = manager._sessions[credentials.session.session_id]
            manager._start_frame_processing(state)
            manager._enqueue_frame(
                state,
                VideoFrame(width=16, height=16, format="yuv420p"),
                captured_at=datetime.now(UTC),
                sampling={
                    "configured_interval_ms": 1000.0,
                    "actual_interval_ms": 1250.0,
                    "schedule_delay_ms": 250.0,
                    "event_loop_delay_ms": 5.0,
                    "decoder_delivery_gap_ms": 50.0,
                    "max_decoder_delivery_gap_ms": 400.0,
                },
            )
            await state.frame_queue.join()
            await state.snapshot_queue.join()
            await manager.terminate(
                credentials.session.session_id,
                credentials.access_token,
            )

            record = json.loads(path.read_text(encoding="utf-8"))[-1]
            self.assertEqual(record["sampling"]["actual_interval_ms"], 1250.0)
            self.assertEqual(record["sampling"]["schedule_delay_ms"], 250.0)
            self.assertEqual(record["focus"]["normalized_laplacian"], 0.0)
            self.assertTrue(record["focus"]["accepted"])
            self.assertEqual(
                record["focus"]["classification"],
                "focused_structured_scene",
            )
            self.assertEqual(record["selection"]["perceptual_hash_distance"], 0)
            self.assertEqual(record["selection"]["reason"], "duplicate")
            self.assertFalse(record["snapshot"]["usable"])
            self.assertEqual(record["snapshot"]["outcome"], "rejected")
            self.assertEqual(record["processing"]["total_duration_ms"], 20.0)
            self.assertIsNone(
                record["adaptive_enhancement"]["enhanced_quality"]
            )
            await manager.shutdown()

    async def test_queue_replacement_is_recorded_without_changing_capacity(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=1.0,
            frame_queue_size=1,
            frame_processor=lambda frame: {"saved": False},
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        state.frame_queue = asyncio.Queue(maxsize=1)

        frame = VideoFrame(width=16, height=16, format="yuv420p")
        manager._enqueue_frame(state, frame)
        manager._enqueue_frame(state, frame)

        records = manager.recent_frame_diagnostics()
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["processing"]["status"], "queue_dropped")
        self.assertTrue(records[1]["queues"]["historical"]["was_full"])
        self.assertEqual(records[1]["queues"]["historical"]["drops_total"], 1)
        self.assertEqual(state.frame_queue.maxsize, 1)
        await manager.shutdown()

    async def test_diagnostic_store_exception_cannot_interrupt_enqueue(self):
        class FailingStore:
            def record(self, record):
                raise RuntimeError("diagnostics unavailable")

            def recent(self):
                return ()

            async def flush(self):
                return None

        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=1.0,
            frame_processor=lambda frame: {"saved": False},
            frame_diagnostic_store=FailingStore(),
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        state.frame_queue = asyncio.Queue(maxsize=1)
        manager._enqueue_frame(
            state,
            VideoFrame(width=16, height=16, format="yuv420p"),
        )
        self.assertEqual(state.frames_sampled, 1)
        self.assertEqual(state.frame_queue.qsize(), 1)
        await manager.shutdown()
