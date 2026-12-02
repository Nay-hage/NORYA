import asyncio
import json
import threading
import unittest
from datetime import UTC, datetime, timedelta
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import numpy as np
from aiortc import (
    RTCConfiguration,
    RTCPeerConnection,
    RTCSessionDescription,
    VideoStreamTrack,
)
from aiortc.mediastreams import MediaStreamError
from aiortc.codecs.h264 import (
    H264Decoder,
    H264Encoder,
    H264PayloadDescriptor,
)
from aiortc.jitterbuffer import JitterFrame
from av import VideoFrame

from backend.app.services.live_frame_processing import (
    prepare_live_question_snapshot,
    process_live_video_frame,
)
from backend.app.services.image_quality import FocusAssessment
from backend.app.services.live_sessions import (
    LiveQuestionInProgress,
    LiveSessionExpired,
    LiveSessionManager,
    LiveSessionNotFound,
    LiveSessionProducerExists,
    LiveSessionTerminated,
    LiveSessionUnauthorized,
    LiveSnapshotNotReady,
    diagnostic_logger,
)


class MutableClock:
    def __init__(self):
        self.now = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)

    def __call__(self):
        return self.now


class FakePeerConnection:
    def __init__(self):
        self.connectionState = "connected"
        self.iceConnectionState = "connected"
        self.closed = False

    async def close(self):
        self.closed = True
        self.connectionState = "closed"


class FakeRelayTrack:
    kind = "video"

    def __init__(self, source):
        self.source = source
        self.stopped = False

    def stop(self):
        self.stopped = True


class FakeRelay:
    def __init__(self):
        self.subscriptions = []

    def subscribe(self, track, buffered=True):
        subscription = FakeRelayTrack(track)
        self.subscriptions.append((subscription, buffered))
        return subscription


class FakeViewerPeerConnection(FakePeerConnection):
    def __init__(self):
        super().__init__()
        self.iceGatheringState = "complete"
        self.localDescription = None
        self.remoteDescription = None
        self.tracks = []
        self.handlers = {}

    def on(self, event):
        def register(handler):
            self.handlers[event] = handler
            return handler

        return register

    async def setRemoteDescription(self, description):
        self.remoteDescription = description

    def addTrack(self, track):
        self.tracks.append(track)

    async def createAnswer(self):
        return RTCSessionDescription(
            sdp="v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n",
            type="answer",
        )

    async def setLocalDescription(self, description):
        self.localDescription = description

    async def disconnect(self):
        self.connectionState = "disconnected"
        await self.handlers["connectionstatechange"]()

    async def reconnect(self):
        self.connectionState = "connected"
        await self.handlers["connectionstatechange"]()


class SyntheticVideoTrack(VideoStreamTrack):
    async def recv(self):
        pts, time_base = await self.next_timestamp()
        frame = VideoFrame(width=64, height=48, format="yuv420p")
        frame.pts = pts
        frame.time_base = time_base
        return frame


class BurstVideoTrack:
    kind = "video"

    def __init__(self, frame_count):
        self.frame_count = frame_count
        self.frames_sent = 0
        self.stopped = False
        self.wait_forever = asyncio.Event()

    async def recv(self):
        if self.frames_sent < self.frame_count:
            self.frames_sent += 1
            frame = VideoFrame(width=16, height=16, format="yuv420p")
            frame.pts = self.frames_sent
            return frame

        await self.wait_forever.wait()

    def stop(self):
        self.stopped = True
        self.wait_forever.set()


class LiveSessionManagerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = MutableClock()
        self.manager = LiveSessionManager(
            ttl_seconds=10,
            cleanup_interval_seconds=1,
            question_wait_seconds=0.01,
            clock=self.clock,
            frame_processor=lambda frame: {
                "saved": False,
                "reason": "Synthetic test frame.",
            },
            snapshot_preparer=lambda frame: {
                "usable": True,
                "content": b"synthetic-live-snapshot",
                "preparation_ms": 1.0,
            },
        )

    async def asyncTearDown(self):
        await self.manager.shutdown()

    async def test_expiration_removes_session(self):
        credentials = await self.manager.create_session()
        self.clock.now += timedelta(seconds=11)

        with self.assertRaises(LiveSessionExpired):
            await self.manager.get_status(
                credentials.session.session_id,
                credentials.access_token,
            )
        with self.assertRaises(LiveSessionTerminated):
            await self.manager.get_status(
                credentials.session.session_id,
                credentials.access_token,
            )

    async def test_cleanup_closes_peer_connection(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        peer_connection = FakePeerConnection()
        state.peer_connection = peer_connection
        self.clock.now += timedelta(seconds=11)

        removed = await self.manager.cleanup_expired()

        self.assertEqual(removed, 1)
        self.assertTrue(peer_connection.closed)
        self.assertEqual(peer_connection.connectionState, "closed")

    async def test_session_cleanup_clears_frame_selection_context(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        state.proactive_observations.configure(True)

        with patch(
            "backend.app.services.live_sessions.frame_selector.clear"
        ) as clear:
            await self.manager.terminate(
                credentials.session.session_id,
                credentials.access_token,
            )

        clear.assert_called_once_with(credentials.session.session_id)
        self.assertFalse(state.proactive_observations.state().enabled)
        self.assertIsNone(state.proactive_observations.latest_event())

    async def test_repeated_sessions_keep_independent_durable_diagnostics(self):
        next_frame_id = iter((701, 702))

        def processor(frame):
            return {
                "saved": True,
                "reason": "Frame saved successfully.",
                "frame_id": next(next_frame_id),
                "embedding_description": "Synthetic diagnostic frame.",
                "diagnostics": {
                    "quality": {
                        "laplacian_sharpness": 28.25,
                        "structural_gradient": 130.1,
                    },
                    "adaptive_enhancement": {
                        "decision": "original_unchanged",
                    },
                    "evidence": {
                        "yolo_available": False,
                        "ocr_available": False,
                    },
                    "rejection_reason": None,
                    "persistence_outcome": "saved",
                },
            }

        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=0,
            clock=self.clock,
            frame_processor=processor,
            embedding_service=AsyncMock(),
        )
        session_ids = []
        try:
            for _ in range(2):
                credentials = await manager.create_session()
                session_ids.append(credentials.session.session_id)
                state = manager._sessions[credentials.session.session_id]
                manager._start_frame_processing(state)
                manager._enqueue_frame(
                    state,
                    VideoFrame(width=16, height=16, format="yuv420p"),
                )
                await asyncio.wait_for(state.frame_queue.join(), timeout=2)
                await manager.terminate(
                    credentials.session.session_id,
                    credentials.access_token,
                )

            summaries = manager.recent_diagnostics()
            self.assertEqual(len(summaries), 2)
            self.assertNotEqual(*session_ids)
            for summary, session_id in zip(summaries, session_ids):
                self.assertEqual(summary["session_id"], session_id)
                self.assertEqual(summary["counts"]["sampled"], 1)
                self.assertEqual(summary["counts"]["analyzed"], 1)
                self.assertEqual(summary["counts"]["accepted"], 1)
                self.assertEqual(summary["persistence_outcomes"], {"saved": 1})
        finally:
            await manager.shutdown()

    async def test_terminated_diagnostics_are_aggregate_only(self):
        with TemporaryDirectory() as directory:
            diagnostic_path = Path(directory) / "sessions.json"
            manager = LiveSessionManager(
                ttl_seconds=10,
                sample_interval_seconds=0,
                clock=self.clock,
                diagnostic_path=diagnostic_path,
                frame_processor=lambda frame: {
                    "saved": False,
                    "reason": "Frame is too blurry.",
                    "selection_reason": "blur_gate",
                    "ocr_results": [
                        {"recognized_text": "PRIVATE OCR CONTENT"}
                    ],
                    "live_snapshot_bytes": b"PRIVATE IMAGE CONTENT",
                    "diagnostics": {
                        "quality": {
                            "laplacian_sharpness": 4.5,
                            "structural_gradient": 31.0,
                        "decision": "optical_or_motion_blur",
                        },
                        "adaptive_enhancement": {
                            "decision": "insufficient_original_structure",
                        },
                        "evidence": {
                            "yolo_available": False,
                            "ocr_available": False,
                        },
                        "rejection_reason": "blur_gate",
                        "persistence_outcome": "not_attempted",
                    },
                "pipeline_metrics": {
                    "processing_ms": 23.5,
                    "total_ms": 31.25,
                },
                },
            )
            credentials = await manager.create_session()
            state = manager._sessions[credentials.session.session_id]
            manager._start_frame_processing(state)
            manager._enqueue_frame(
                state,
                VideoFrame(width=16, height=16, format="yuv420p"),
            )
            await asyncio.wait_for(state.frame_queue.join(), timeout=2)

            try:
                with self.assertLogs(
                    diagnostic_logger,
                    level="INFO",
                ) as captured:
                    await manager.terminate(
                        credentials.session.session_id,
                        credentials.access_token,
                    )

                serialized = "\n".join(captured.output)
                persisted = diagnostic_path.read_text(encoding="utf-8")
                self.assertIn('"blur_gate":1', serialized)
                self.assertIn('"analyzed":1', serialized)
                self.assertIn('"blur_gate":1', persisted)
                self.assertIn(
                    '"optical_or_motion_blur":1',
                    persisted,
                )
                self.assertIn('"mean":23.5', persisted)
                self.assertIn('"mean":31.25', persisted)
                self.assertIn('"live_snapshots"', persisted)
                self.assertIn('"preparation_latency_ms":null', persisted)
                self.assertNotIn("PRIVATE OCR CONTENT", serialized)
                self.assertNotIn("PRIVATE IMAGE CONTENT", serialized)
                self.assertNotIn("PRIVATE OCR CONTENT", persisted)
                self.assertNotIn("PRIVATE IMAGE CONTENT", persisted)
                self.assertEqual(diagnostic_path.stat().st_mode & 0o777, 0o600)
            finally:
                await manager.shutdown()

    async def test_transport_events_and_metrics_are_durable_and_bounded(self):
        with TemporaryDirectory() as directory:
            diagnostic_path = Path(directory) / "sessions.json"
            transport_path = Path(directory) / "transport.json"
            manager = LiveSessionManager(
                ttl_seconds=10,
                recovery_seconds=0.05,
                clock=self.clock,
                diagnostic_path=diagnostic_path,
                transport_diagnostic_path=transport_path,
                frame_processor=lambda frame: {"saved": False},
            )
            credentials = await manager.create_session()
            state = manager._sessions[credentials.session.session_id]
            peer_connection = FakePeerConnection()
            state.peer_connection = peer_connection

            await manager.record_producer_telemetry(
                credentials.session.session_id,
                credentials.access_token,
                {
                    "connection_state": "connected",
                    "ice_connection_state": "connected",
                    "candidate_pair_sequence": 1,
                    "local_candidate_type": "host",
                    "remote_candidate_type": "host",
                    "transport_protocol": "udp",
                    "fraction_lost": 0.0125,
                    "round_trip_time_ms": 18.5,
                },
            )
            peer_connection.connectionState = "disconnected"
            await manager._handle_connection_state(state, peer_connection)
            peer_connection.connectionState = "connected"
            await manager._handle_connection_state(state, peer_connection)
            await manager.terminate(
                credentials.session.session_id,
                credentials.access_token,
                reason="manual_stop",
                initiating_side="mobile",
            )

            persisted_transport = json.loads(
                transport_path.read_text(encoding="utf-8")
            )
            persisted_sessions = json.loads(
                diagnostic_path.read_text(encoding="utf-8")
            )
            event_names = {record["event"] for record in persisted_transport}
            self.assertIn("producer_connection_state", event_names)
            self.assertIn("producer_ice_connection_state", event_names)
            self.assertIn("candidate_pair_changed", event_names)
            self.assertIn("recovery_start", event_names)
            self.assertIn("recovery_success", event_names)
            summary = persisted_sessions[-1]
            self.assertEqual(summary["recovery"]["attempts"], 1)
            self.assertEqual(summary["recovery"]["successes"], 1)
            self.assertEqual(
                summary["transport_metrics"]["producer_rtt_ms"],
                18.5,
            )
            self.assertEqual(
                summary["transport_metrics"][
                    "producer_packet_loss_percent"
                ],
                1.25,
            )
            serialized = json.dumps(persisted_transport)
            self.assertNotIn("access_token", serialized)
            self.assertNotIn("sdp", serialized.lower())
            self.assertEqual(transport_path.stat().st_mode & 0o777, 0o600)
            await manager.shutdown()

    async def test_proactive_observations_are_authorized_and_session_isolated(self):
        first = await self.manager.create_session()
        second = await self.manager.create_session()

        with self.assertRaises(LiveSessionUnauthorized):
            await self.manager.configure_proactive_observations(
                first.session.session_id,
                "incorrect",
                True,
            )

        enabled = await self.manager.configure_proactive_observations(
            first.session.session_id,
            first.access_token,
            True,
        )
        first_engine = self.manager._sessions[
            first.session.session_id
        ].proactive_observations
        detection = {
            "label": "person",
            "confidence": 0.90,
            "bbox_x_min": 100.0,
            "bbox_x_max": 200.0,
        }
        for _ in range(2):
            first_engine.observe(
                detections=[detection],
                captured_at=self.clock.now,
                image_width=300,
                image_height=200,
                scene_hash=(False,) * 64,
            )

        first_state, event = await self.manager.wait_for_proactive_observation(
            first.session.session_id,
            first.access_token,
            after_sequence=0,
        )
        second_state, second_event = (
            await self.manager.wait_for_proactive_observation(
                second.session.session_id,
                second.access_token,
                after_sequence=0,
            )
        )

        self.assertTrue(enabled.enabled)
        self.assertTrue(first_state.enabled)
        self.assertEqual(event.category, "person")
        self.assertEqual(event.position, "center")
        self.assertFalse(second_state.enabled)
        self.assertIsNone(second_event)

    async def test_disabling_observations_wakes_waiters_and_clears_state(self):
        credentials = await self.manager.create_session()
        await self.manager.configure_proactive_observations(
            credentials.session.session_id,
            credentials.access_token,
            True,
        )
        waiter = asyncio.create_task(
            self.manager.wait_for_proactive_observation(
                credentials.session.session_id,
                credentials.access_token,
                wait_seconds=5,
            )
        )
        await asyncio.sleep(0)

        await self.manager.configure_proactive_observations(
            credentials.session.session_id,
            credentials.access_token,
            False,
        )
        observation_state, event = await asyncio.wait_for(waiter, timeout=1)

        self.assertFalse(observation_state.enabled)
        self.assertIsNone(event)

    async def test_termination_wakes_observation_waiters(self):
        credentials = await self.manager.create_session()
        await self.manager.configure_proactive_observations(
            credentials.session.session_id,
            credentials.access_token,
            True,
        )
        waiter = asyncio.create_task(
            self.manager.wait_for_proactive_observation(
                credentials.session.session_id,
                credentials.access_token,
                wait_seconds=5,
            )
        )
        await asyncio.sleep(0)

        await self.manager.terminate(
            credentials.session.session_id,
            credentials.access_token,
        )

        with self.assertRaises(LiveSessionNotFound):
            await asyncio.wait_for(waiter, timeout=1)

    async def test_default_processor_receives_session_selection_key(self):
        processed = []

        def processor(frame, selection_key, observation_callback):
            processed.append(selection_key)
            self.assertTrue(callable(observation_callback))
            return {"saved": False, "reason": "Synthetic test frame."}

        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=0,
        )
        manager._frame_processor = processor
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        manager._start_frame_processing(state)

        try:
            manager._enqueue_frame(
                state,
                VideoFrame(width=16, height=16, format="yuv420p"),
            )
            await asyncio.wait_for(state.frame_queue.join(), timeout=2)
            self.assertEqual(processed, [credentials.session.session_id])
        finally:
            await manager.shutdown()

    async def test_periodic_cleanup_task_can_be_cancelled(self):
        task = asyncio.create_task(self.manager.cleanup_periodically())
        await asyncio.sleep(0)
        task.cancel()

        with self.assertRaises(asyncio.CancelledError):
            await task

    async def test_failed_connection_closes_peer(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        peer_connection = FakePeerConnection()
        peer_connection.connectionState = "failed"
        state.peer_connection = peer_connection

        await self.manager._handle_connection_state(state, peer_connection)

        self.assertTrue(peer_connection.closed)
        self.assertIsNone(state.peer_connection)
        self.assertEqual(state.status, "failed")
        self.assertIsNone(state.termination_initiator)
        self.assertEqual(state.termination_observed_by, "backend")

    async def test_terminal_ice_close_creates_private_bounded_tombstone(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            tombstone_seconds=30,
            tombstone_limit=2,
            clock=self.clock,
            frame_processor=lambda frame: {"saved": False},
        )
        try:
            credentials = await manager.create_session()
            state = manager._sessions[credentials.session.session_id]
            peer_connection = FakePeerConnection()
            peer_connection.iceConnectionState = "closed"
            state.peer_connection = peer_connection

            await manager._handle_ice_connection_state(
                state,
                peer_connection,
            )
            await manager._handle_ice_connection_state(
                state,
                peer_connection,
            )

            self.assertEqual(len(manager._tombstones), 1)
            tombstone = manager._tombstones[credentials.session.session_id]
            self.assertEqual(tombstone.reason, "ice_closed")
            self.assertIsNone(tombstone.causal_initiator)
            self.assertEqual(tombstone.observed_by, "backend")
            serialized = json.dumps(tombstone.__dict__, default=str)
            self.assertNotIn(credentials.access_token, serialized)
            self.assertNotIn("image", serialized.lower())
            events = [event["event"] for event in state.transport_events]
            self.assertEqual(events.count("peer_cleanup_started"), 1)
        finally:
            await manager.shutdown()

    async def test_late_telemetry_and_replacement_session_are_correlated(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            clock=self.clock,
            frame_processor=lambda frame: {"saved": False},
        )
        try:
            old = await manager.create_session()
            await manager.terminate(
                old.session.session_id,
                old.access_token,
                reason="connection_closed",
                initiating_side="mobile",
            )

            with self.assertRaises(LiveSessionTerminated):
                await manager.record_producer_telemetry(
                    old.session.session_id,
                    old.access_token,
                    {
                        "connection_state": "failed",
                        "recovery_event": "terminal_reconnection_start",
                    },
                )

            new = await manager.create_session(
                previous_session_id=old.session.session_id
            )
            state = manager._sessions[new.session.session_id]
            self.assertEqual(
                state.previous_session_id,
                old.session.session_id,
            )
            events = manager.recent_transport_diagnostics()
            self.assertTrue(
                any(event["event"] == "late_producer_telemetry" for event in events)
            )
            correlation = next(
                event
                for event in events
                if event["event"] == "terminal_reconnection_correlated"
            )
            self.assertEqual(correlation["new_session_id"], new.session.session_id)
            self.assertNotIn("access_token", json.dumps(events))
        finally:
            await manager.shutdown()

    async def test_temporary_disconnect_recovers_without_cleanup(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            recovery_seconds=0.05,
            clock=self.clock,
            frame_processor=lambda frame: {"saved": False},
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        peer_connection = FakePeerConnection()
        state.peer_connection = peer_connection
        state.frames_received = 3
        try:
            peer_connection.connectionState = "disconnected"
            await manager._handle_connection_state(state, peer_connection)
            self.assertEqual(state.status, "reconnecting")
            self.assertEqual(state.recovery_attempts, 1)
            self.assertIsNotNone(state.recovery_task)

            peer_connection.connectionState = "connected"
            await manager._handle_connection_state(state, peer_connection)
            await asyncio.sleep(0)

            self.assertEqual(state.status, "receiving")
            self.assertEqual(state.recovery_successes, 1)
            self.assertEqual(state.recovery_timeouts, 0)
            self.assertIsNone(state.recovery_task)
            self.assertFalse(peer_connection.closed)
        finally:
            await manager.shutdown()

    async def test_disconnect_recovery_window_expiration_closes_once(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            recovery_seconds=0.01,
            clock=self.clock,
            frame_processor=lambda frame: {"saved": False},
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        peer_connection = FakePeerConnection()
        state.peer_connection = peer_connection

        peer_connection.connectionState = "disconnected"
        await manager._handle_connection_state(state, peer_connection)
        await asyncio.sleep(0.03)

        self.assertTrue(peer_connection.closed)
        self.assertIsNone(state.peer_connection)
        self.assertEqual(state.status, "failed")
        self.assertEqual(state.recovery_timeouts, 1)
        self.assertEqual(state.termination_reason, "recovery_timeout")
        self.assertEqual(state.termination_initiator, "backend")
        await manager.shutdown()

    async def test_repeated_disconnects_share_timer_and_manual_stop_cancels(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            recovery_seconds=0.02,
            clock=self.clock,
            frame_processor=lambda frame: {"saved": False},
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        peer_connection = FakePeerConnection()
        state.peer_connection = peer_connection

        peer_connection.connectionState = "disconnected"
        await manager._handle_connection_state(state, peer_connection)
        first_task = state.recovery_task
        await manager._handle_connection_state(state, peer_connection)
        self.assertIs(state.recovery_task, first_task)
        self.assertEqual(state.recovery_attempts, 1)

        await manager.terminate(
            credentials.session.session_id,
            credentials.access_token,
            reason="manual_stop",
            initiating_side="mobile",
        )
        await asyncio.sleep(0.03)

        self.assertTrue(first_task.cancelled() or first_task.done())
        self.assertEqual(state.recovery_timeouts, 0)
        self.assertEqual(state.termination_reason, "manual_stop")
        self.assertEqual(state.termination_initiator, "mobile")
        await manager.shutdown()

    async def test_ice_disconnect_and_recovery_are_recorded(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            recovery_seconds=0.05,
            clock=self.clock,
            frame_processor=lambda frame: {"saved": False},
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        peer_connection = FakePeerConnection()
        state.peer_connection = peer_connection
        try:
            peer_connection.iceConnectionState = "disconnected"
            await manager._handle_ice_connection_state(
                state,
                peer_connection,
            )
            self.assertEqual(state.status, "reconnecting")

            peer_connection.iceConnectionState = "connected"
            await manager._handle_ice_connection_state(
                state,
                peer_connection,
            )
            self.assertEqual(state.status, "connected")
            events = [event["event"] for event in state.transport_events]
            self.assertIn("ice_connection_state", events)
            self.assertIn("recovery_start", events)
            self.assertIn("recovery_success", events)
        finally:
            await manager.shutdown()

    async def test_sampled_frames_track_pipeline_results_and_frame_ids(self):
        results = iter(
            [
                {
                    "saved": True,
                    "reason": "Frame saved successfully.",
                    "frame_id": 41,
                    "embedding_description": "Detected objects: person.",
                },
                {"saved": False, "reason": "Frame is too blurry."},
                {
                    "saved": False,
                    "reason": "Frame could not be saved.",
                    "processing_error": True,
                },
            ]
        )
        embedding_service = AsyncMock()
        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=0,
            clock=self.clock,
            frame_processor=lambda frame: next(results),
            embedding_service=embedding_service,
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        manager._start_frame_processing(state)

        try:
            for index in range(3):
                frame = VideoFrame(width=16, height=16, format="yuv420p")
                frame.pts = index
                manager._enqueue_frame(state, frame)
                await asyncio.wait_for(state.frame_queue.join(), timeout=2)

            snapshot = await manager.get_status(
                credentials.session.session_id,
                credentials.access_token,
            )

            self.assertEqual(snapshot.frames_sampled, 3)
            self.assertEqual(snapshot.frames_accepted, 1)
            self.assertEqual(snapshot.frames_rejected, 1)
            self.assertEqual(snapshot.processing_errors, 1)
            self.assertEqual(snapshot.frames_dropped, 0)
            self.assertEqual(snapshot.accepted_frame_ids, (41,))
            self.assertEqual(state.latest_saved_frame_id, 41)
            self.assertEqual(state.latest_saved_at, self.clock.now)
            self.assertEqual(state.latest_persistence_latency_ms, 0.0)
            self.assertEqual(
                state.latest_selection_reason,
                "Frame could not be saved.",
            )
            embedding_service.enqueue.assert_awaited_once_with(
                41,
                "Detected objects: person.",
            )
        finally:
            await manager.shutdown()

    async def test_overload_drops_stale_frame_and_processes_latest(self):
        started = threading.Event()
        release = threading.Event()
        processed = []

        def slow_processor(frame):
            processed.append(frame.pts)
            if len(processed) == 1:
                started.set()
                release.wait(timeout=2)
            return {"saved": False, "reason": "Synthetic test frame."}

        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=0,
            frame_queue_size=1,
            frame_processor=slow_processor,
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        manager._start_frame_processing(state)

        try:
            frames = []
            arrays = [
                np.full((16, 16, 3), 96, dtype=np.uint8),
                np.zeros((16, 16, 3), dtype=np.uint8),
                np.indices((16, 16)).sum(axis=0).astype(np.uint8)[..., None]
                * np.array([255, 255, 255], dtype=np.uint8),
                np.zeros((16, 16, 3), dtype=np.uint8),
            ]
            for index, array in enumerate(arrays):
                frame = VideoFrame.from_ndarray(array, format="bgr24")
                frame.pts = index + 1
                frames.append(frame)

            manager._enqueue_frame(state, frames[0])
            processor_started = await asyncio.to_thread(started.wait, 1)
            self.assertTrue(processor_started)
            manager._enqueue_frame(state, frames[1])
            manager._enqueue_frame(state, frames[2])
            manager._enqueue_frame(state, frames[3])
            release.set()
            await asyncio.wait_for(state.frame_queue.join(), timeout=2)

            self.assertEqual(processed, [1, 3, 4])
            self.assertEqual(state.frames_sampled, 4)
            self.assertEqual(state.frames_dropped, 1)
            self.assertEqual(state.frames_rejected, 3)
        finally:
            release.set()
            await manager.shutdown()

    async def test_burst_reception_is_sampled_at_most_once_per_second(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=1.0,
            frame_processor=lambda frame: {
                "saved": False,
                "reason": "Synthetic test frame.",
            },
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        track = BurstVideoTrack(frame_count=5)
        state.connection_state = "connected"
        state.video_track = track
        manager._start_frame_processing(state)
        state.frame_task = asyncio.create_task(
            manager._consume_video(state, track)
        )

        try:
            for _ in range(100):
                if state.frames_received == 5:
                    break
                await asyncio.sleep(0.01)

            await asyncio.wait_for(state.frame_queue.join(), timeout=2)
            self.assertEqual(state.frames_received, 5)
            self.assertEqual(state.frames_sampled, 1)
            self.assertEqual(state.frames_rejected, 1)
            self.assertEqual(state.video_width, 16)
            self.assertEqual(state.video_height, 16)
            self.assertIsNotNone(state.received_fps)
        finally:
            await manager.terminate(
                credentials.session.session_id,
                credentials.access_token,
            )

        self.assertTrue(track.stopped)
        self.assertIsNone(state.frame_task)
        self.assertIsNone(state.processing_task)
        self.assertIsNone(state.frame_queue)

    async def test_dashboard_viewer_source_requires_recent_camera_frames(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]

        waiting = await self.manager.get_viewer_source()
        self.assertFalse(waiting.available)

        state.connection_state = "connected"
        state.video_track_received = True
        state.video_track = BurstVideoTrack(frame_count=0)
        state.media_relay = FakeRelay()

        connected_without_media = await self.manager.get_viewer_source()
        self.assertFalse(connected_without_media.available)
        self.assertEqual(
            connected_without_media.session_id,
            credentials.session.session_id,
        )
        self.assertTrue(connected_without_media.transport_connected)
        self.assertTrue(connected_without_media.video_track_received)
        self.assertFalse(connected_without_media.media_flowing)

        state.producer_media_bitrate_bps = 2_000_000
        transmitting = await self.manager.get_viewer_source()
        self.assertFalse(transmitting.available)
        self.assertTrue(transmitting.media_flowing)
        self.assertEqual(transmitting.producer_media_bitrate_bps, 2_000_000)

        state.last_frame_at = self.clock.now

        available = await self.manager.get_viewer_source()
        self.assertTrue(available.available)
        self.assertEqual(available.session_id, credentials.session.session_id)

        self.clock.now += timedelta(seconds=6)
        stale = await self.manager.get_viewer_source()
        self.assertFalse(stale.available)
        self.assertEqual(stale.session_id, credentials.session.session_id)
        self.assertTrue(stale.media_flowing)

    def test_producer_h264_answer_advertises_verified_level_4(self):
        offer = (
            "v=0\r\n"
            "m=video 9 UDP/TLS/RTP/SAVPF 98 99\r\n"
            "a=rtpmap:98 H264/90000\r\n"
            "a=fmtp:98 level-asymmetry-allowed=1;packetization-mode=1;"
            "profile-level-id=42e034\r\n"
            "a=rtpmap:99 rtx/90000\r\n"
            "a=fmtp:99 apt=98\r\n"
        )
        answer = (
            "v=0\r\n"
            "m=video 9 UDP/TLS/RTP/SAVPF 98 99\r\n"
            "a=rtpmap:98 H264/90000\r\n"
            "a=fmtp:98 level-asymmetry-allowed=1;packetization-mode=1;"
            "profile-level-id=42e01f\r\n"
            "a=rtpmap:99 rtx/90000\r\n"
            "a=fmtp:99 apt=98\r\n"
        )

        tuned = self.manager._tune_producer_h264_answer_sdp(
            answer,
            offer_sdp=offer,
        )

        self.assertIn("profile-level-id=42e028", tuned)
        self.assertNotIn("profile-level-id=42e01f", tuned)
        self.assertIn("a=fmtp:99 apt=98", tuned)
        self.assertTrue(tuned.endswith("\r\n"))

    def test_producer_h264_tuning_does_not_change_non_h264_answer(self):
        answer = (
            "v=0\r\n"
            "m=video 9 UDP/TLS/RTP/SAVPF 96\r\n"
            "a=rtpmap:96 VP8/90000\r\n"
        )

        self.assertEqual(
            self.manager._tune_producer_h264_answer_sdp(
                answer,
                offer_sdp=answer,
            ),
            answer,
        )

    def test_producer_h264_answer_does_not_exceed_level_31_offer(self):
        offer = (
            "v=0\r\n"
            "m=video 9 UDP/TLS/RTP/SAVPF 98\r\n"
            "a=rtpmap:98 H264/90000\r\n"
            "a=fmtp:98 level-asymmetry-allowed=1;packetization-mode=1;"
            "profile-level-id=42e01f\r\n"
        )

        self.assertEqual(
            self.manager._tune_producer_h264_answer_sdp(
                offer,
                offer_sdp=offer,
            ),
            offer,
        )

    def test_installed_h264_stack_decodes_1080p_frame(self):
        frame = VideoFrame(width=1920, height=1080, format="yuv420p")
        frame.pts = 0
        frame.time_base = Fraction(1, 20)
        payloads, timestamp = H264Encoder().encode(
            frame,
            force_keyframe=True,
        )
        annex_b = b"".join(
            H264PayloadDescriptor.parse(payload)[1]
            for payload in payloads
        )

        decoded = H264Decoder().decode(
            JitterFrame(data=annex_b, timestamp=timestamp)
        )

        self.assertEqual(len(decoded), 1)
        self.assertEqual((decoded[0].width, decoded[0].height), (1920, 1080))

    async def test_transport_bitrate_is_measured_from_received_bytes(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        peer = FakePeerConnection()
        peer.getStats = AsyncMock(
            return_value={
                "inbound": SimpleNamespace(
                    type="inbound-rtp",
                    kind="video",
                    packetsLost=3,
                    jitter=900,
                ),
                "transport": SimpleNamespace(
                    type="transport",
                    bytesReceived=501000,
                )
            }
        )
        state.peer_connection = peer
        state.transport_bytes_received = 1000
        state.transport_sampled_at = asyncio.get_running_loop().time() - 2.0

        snapshot = await self.manager.get_status(
            credentials.session.session_id,
            credentials.access_token,
        )

        self.assertGreater(snapshot.inbound_bitrate_bps, 1900000)
        self.assertLess(snapshot.inbound_bitrate_bps, 2100000)
        self.assertEqual(snapshot.inbound_packets_lost, 3)
        self.assertEqual(snapshot.inbound_jitter_ms, 10.0)

    async def test_producer_telemetry_records_actual_sender_health(self):
        credentials = await self.manager.create_session()

        snapshot = await self.manager.record_producer_telemetry(
            credentials.session.session_id,
            credentials.access_token,
            {
                "media_bitrate_bps": 1850000,
                "available_outgoing_bitrate_bps": 2800000,
                "target_encoder_bitrate_bps": 1800000,
                "encoder_fps": 24.0,
                "capture_width": 1920,
                "capture_height": 1080,
                "capture_fps": 20.0,
                "frame_width": 1920,
                "frame_height": 1080,
                "camera_focus_mode": "continuous_auto",
                "camera_exposure_mode": "continuous_auto",
                "encoder_average_qp": 27.5,
                "encoder_average_encode_time_ms": 4.2,
                "nack_count": 3,
                "pli_count": 1,
                "packets_sent": 1200,
                "packets_lost": 2,
                "fraction_lost": 0.004,
                "round_trip_time_ms": 8.5,
                "quality_limitation_reason": "none",
                "codec": "video/H264",
            },
        )

        self.assertEqual(snapshot.producer_media_bitrate_bps, 1850000)
        self.assertEqual(
            snapshot.producer_available_outgoing_bitrate_bps,
            2800000,
        )
        self.assertEqual(snapshot.producer_target_encoder_bitrate_bps, 1800000)
        self.assertEqual(snapshot.producer_encoder_fps, 24.0)
        self.assertEqual(snapshot.producer_capture_width, 1920)
        self.assertEqual(snapshot.producer_capture_height, 1080)
        self.assertEqual(snapshot.producer_capture_fps, 20.0)
        self.assertEqual(snapshot.producer_frame_width, 1920)
        self.assertEqual(snapshot.producer_frame_height, 1080)
        self.assertEqual(
            snapshot.producer_camera_focus_mode,
            "continuous_auto",
        )
        self.assertEqual(
            snapshot.producer_camera_exposure_mode,
            "continuous_auto",
        )
        self.assertEqual(snapshot.producer_encoder_average_qp, 27.5)
        self.assertEqual(
            snapshot.producer_encoder_average_encode_time_ms,
            4.2,
        )
        self.assertEqual(snapshot.producer_nack_count, 3)
        self.assertEqual(snapshot.producer_pli_count, 1)
        self.assertEqual(snapshot.producer_packets_sent, 1200)
        self.assertEqual(snapshot.producer_packets_lost, 2)
        self.assertAlmostEqual(snapshot.producer_packet_loss_percent, 0.4)
        self.assertEqual(snapshot.producer_rtt_ms, 8.5)
        self.assertEqual(snapshot.producer_quality_limitation_reason, "none")
        self.assertEqual(snapshot.producer_codec, "video/H264")

    async def test_negative_or_nonfinite_viewer_rtt_is_reported_as_unavailable(self):
        peer = SimpleNamespace(
            getStats=AsyncMock(
                return_value={
                    "remote": SimpleNamespace(
                        type="remote-inbound-rtp",
                        kind="video",
                        fractionLost=0,
                        roundTripTime=-0.21234,
                    )
                }
            )
        )
        viewer = SimpleNamespace(
            viewer_id="viewer-rtt-regression",
            peer_connection=peer,
            media_bitrate_bps=None,
            packet_loss_percent=None,
            rtt_ms=5.0,
            stats_bytes_sent=None,
            stats_sampled_at=None,
        )

        await self.manager._refresh_viewer_metrics(viewer)

        self.assertIsNone(viewer.rtt_ms)

        peer.getStats.return_value["remote"].roundTripTime = float("nan")
        await self.manager._refresh_viewer_metrics(viewer)
        self.assertIsNone(viewer.rtt_ms)

    def test_video_codec_is_read_from_negotiated_video_payload(self):
        sdp = (
            "v=0\r\n"
            "m=video 9 UDP/TLS/RTP/SAVPF 102 96 97\r\n"
            "a=rtpmap:102 H264/90000\r\n"
            "a=rtpmap:96 VP8/90000\r\n"
            "a=rtpmap:97 rtx/90000\r\n"
        )

        self.assertEqual(
            LiveSessionManager._video_codec_from_sdp(sdp),
            "H264/90000",
        )

    async def test_dashboard_viewer_disconnect_and_session_cleanup(self):
        peers = []

        def create_viewer_peer():
            peer = FakeViewerPeerConnection()
            peers.append(peer)
            return peer

        manager = LiveSessionManager(
            ttl_seconds=10,
            clock=self.clock,
            viewer_peer_connection_factory=create_viewer_peer,
            recovery_seconds=0.02,
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        source_track = BurstVideoTrack(frame_count=0)
        relay = FakeRelay()
        state.connection_state = "connected"
        state.video_track_received = True
        state.video_track = source_track
        state.media_relay = relay
        state.last_frame_at = self.clock.now
        offer = "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n"

        try:
            first = await manager.create_viewer(
                credentials.session.session_id,
                offer,
            )
            self.assertIn(first.viewer_id, state.viewers)
            self.assertEqual(len(peers[0].tracks), 1)
            self.assertFalse(relay.subscriptions[0][1])

            await peers[0].disconnect()
            self.assertIn(first.viewer_id, state.viewers)
            await peers[0].reconnect()
            await asyncio.sleep(0)
            self.assertIn(first.viewer_id, state.viewers)
            self.assertFalse(peers[0].closed)
            await manager.remove_viewer(
                credentials.session.session_id,
                first.viewer_id,
            )
            self.assertTrue(peers[0].closed)
            self.assertTrue(relay.subscriptions[0][0].stopped)

            second = await manager.create_viewer(
                credentials.session.session_id,
                offer,
            )
            second_track = state.viewers[second.viewer_id].video_track
            await manager.terminate(
                credentials.session.session_id,
                credentials.access_token,
            )

            self.assertTrue(peers[1].closed)
            self.assertTrue(second_track.stopped)
            self.assertTrue(source_track.stopped)
            self.assertEqual(state.viewers, {})
        finally:
            await manager.shutdown()

    async def test_dashboard_viewer_recovery_timeout_is_bounded(self):
        peer = FakeViewerPeerConnection()
        manager = LiveSessionManager(
            ttl_seconds=10,
            clock=self.clock,
            viewer_peer_connection_factory=lambda: peer,
            recovery_seconds=0.01,
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        state.video_track_received = True
        state.video_track = BurstVideoTrack(frame_count=0)
        state.media_relay = FakeRelay()
        state.last_frame_at = self.clock.now

        try:
            viewer = await manager.create_viewer(
                credentials.session.session_id,
                "v=0\r\nm=video 9 UDP/TLS/RTP/SAVPF 96\r\n",
            )
            await peer.disconnect()
            await asyncio.sleep(0.03)

            self.assertNotIn(viewer.viewer_id, state.viewers)
            self.assertTrue(peer.closed)
            events = manager.recent_transport_diagnostics()
            self.assertTrue(
                any(
                    event["event"] == "viewer_recovery_timeout"
                    and event.get("viewer_id") == viewer.viewer_id
                    for event in events
                )
            )
        finally:
            await manager.shutdown()

    def test_video_frame_is_encoded_for_existing_processing_pipeline(self):
        image = np.full((24, 32, 3), 127, dtype=np.uint8)
        frame = VideoFrame.from_ndarray(image, format="bgr24")
        expected = {"saved": False, "reason": "Frame is too blurry."}

        with patch(
            "backend.app.services.live_frame_processing.process_frame",
            return_value=expected,
        ) as processor, patch(
            "backend.app.services.live_frame_processing."
            "visual_memory_persistence_options",
            return_value={
                "persist": True,
                "face_blurring_enabled": True,
            },
        ):
            result = process_live_video_frame(frame)

        image_bytes = processor.call_args.args[0]
        self.assertEqual(result, expected)
        self.assertTrue(image_bytes.startswith(b"\xff\xd8"))
        self.assertTrue(image_bytes.endswith(b"\xff\xd9"))
        self.assertTrue(processor.call_args.kwargs["include_metadata"])
        self.assertEqual(processor.call_args.kwargs["selection_key"], "live")
        np.testing.assert_array_equal(
            processor.call_args.kwargs["decoded_frame"],
            image,
        )
        self.assertEqual(result["live_snapshot_bytes"], image_bytes)
        self.assertFalse(result["live_snapshot_usable"])
        self.assertEqual(result["pipeline_metrics"]["source_width"], 32)
        self.assertEqual(result["pipeline_metrics"]["source_height"], 24)
        self.assertEqual(
            result["pipeline_metrics"]["decoded_frame_bytes"],
            image.nbytes,
        )
        self.assertIn("decoded_sharpness", result["pipeline_metrics"])
        self.assertIn("decoded_blockiness", result["pipeline_metrics"])
        self.assertIn("jpeg_blockiness", result["pipeline_metrics"])
        self.assertEqual(
            result["pipeline_metrics"]["jpeg_bytes"],
            len(image_bytes),
        )

    def test_duplicate_processed_frame_remains_usable_for_live_question(self):
        image = np.full((24, 32, 3), 127, dtype=np.uint8)
        frame = VideoFrame.from_ndarray(image, format="bgr24")

        with patch(
            "backend.app.services.live_frame_processing.process_frame",
            return_value={
                "saved": False,
                "reason": "Frame is too similar.",
            },
        ), patch(
            "backend.app.services.live_frame_processing."
            "visual_memory_persistence_options",
            return_value={
                "persist": True,
                "face_blurring_enabled": True,
            },
        ):
            result = process_live_video_frame(frame)

        self.assertTrue(result["live_snapshot_usable"])
        self.assertTrue(result["live_snapshot_bytes"].startswith(b"\xff\xd8"))

    def test_lightweight_snapshot_preparation_is_focus_qualified_and_private(self):
        random = np.random.default_rng(17)
        clear_image = random.integers(
            0,
            256,
            size=(720, 1280, 3),
            dtype=np.uint8,
        )
        clear_frame = VideoFrame.from_ndarray(clear_image, format="bgr24")
        blurry_frame = VideoFrame.from_ndarray(
            np.full((720, 1280, 3), 127, dtype=np.uint8),
            format="bgr24",
        )

        with patch(
            "backend.app.services.live_frame_processing."
            "visual_memory_persistence_options"
        ) as persistence:
            clear = prepare_live_question_snapshot(clear_frame)
            blurry = prepare_live_question_snapshot(blurry_frame)

        persistence.assert_not_called()
        self.assertTrue(clear["usable"])
        self.assertTrue(clear["content"].startswith(b"\xff\xd8"))
        self.assertGreater(clear["preparation_ms"], 0)
        self.assertGreater(clear["content_bytes"], 0)
        self.assertFalse(blurry["usable"])
        self.assertIsNone(blurry["content"])
        self.assertEqual(blurry["content_bytes"], 0)

    def test_structured_focus_classification_is_usable_for_live_question(self):
        image = np.full((720, 1280, 3), 128, dtype=np.uint8)
        frame = VideoFrame.from_ndarray(image, format="bgr24")
        assessment = FocusAssessment(
            accepted=True,
            decision_reason="focused_structured_scene",
            evaluated_width=1280,
            evaluated_height=720,
            normalized_laplacian_variance=99.636,
            structural_gradient=309.365,
            gradient_magnitude=22.805,
            structure_fraction=0.360,
            focus_ratio=4.369,
        )

        with patch(
            "backend.app.services.live_frame_processing.assess_focus",
            return_value=assessment,
        ):
            result = prepare_live_question_snapshot(frame)

        self.assertTrue(result["usable"])
        self.assertEqual(result["focus_reason"], "focused_structured_scene")
        self.assertTrue(result["content"].startswith(b"\xff\xd8"))


    async def test_fresh_snapshot_updates_while_historical_analysis_is_slow(self):
        historical_started = threading.Event()
        release_historical = threading.Event()

        def slow_historical_processor(frame):
            historical_started.set()
            release_historical.wait(timeout=2)
            return {"saved": False, "reason": "Synthetic test frame."}

        def snapshot_preparer(frame):
            return {
                "usable": True,
                "content": f"snapshot-{frame.pts}".encode(),
                "preparation_ms": 2.5,
            }

        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=0,
            question_wait_seconds=0.01,
            frame_queue_size=1,
            clock=self.clock,
            frame_processor=slow_historical_processor,
            snapshot_preparer=snapshot_preparer,
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        manager._start_frame_processing(state)

        try:
            first = VideoFrame(width=16, height=16, format="yuv420p")
            first.pts = 1
            state.last_frame_at = self.clock.now
            manager._enqueue_frame(state, first, self.clock.now)
            started = await asyncio.to_thread(historical_started.wait, 1)
            self.assertTrue(started)
            await asyncio.wait_for(state.snapshot_queue.join(), timeout=1)

            self.clock.now += timedelta(seconds=1)
            second = VideoFrame(width=16, height=16, format="yuv420p")
            second.pts = 2
            state.last_frame_at = self.clock.now
            manager._enqueue_frame(state, second, self.clock.now)
            await asyncio.wait_for(state.snapshot_queue.join(), timeout=1)

            self.assertEqual(state.latest_snapshot.content, b"snapshot-2")
            self.assertEqual(state.snapshots_prepared, 2)
            self.assertEqual(state.frames_analyzed, 0)
            async with manager.question_snapshot(
                credentials.session.session_id,
                credentials.access_token,
            ) as snapshot:
                self.assertEqual(snapshot.content, b"snapshot-2")
                self.assertEqual(snapshot.object_detections, ())
                self.assertEqual(snapshot.ocr_results, ())
        finally:
            release_historical.set()
            await manager.shutdown()

    async def test_snapshot_queue_is_bounded_and_keeps_latest_frame(self):
        snapshot_started = threading.Event()
        release_snapshot = threading.Event()
        prepared = []

        def slow_snapshot_preparer(frame):
            prepared.append(frame.pts)
            if len(prepared) == 1:
                snapshot_started.set()
                release_snapshot.wait(timeout=2)
            return {
                "usable": True,
                "content": f"snapshot-{frame.pts}".encode(),
                "preparation_ms": 1.0,
            }

        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=0,
            frame_queue_size=1,
            frame_processor=lambda frame: {
                "saved": False,
                "reason": "Synthetic test frame.",
            },
            snapshot_preparer=slow_snapshot_preparer,
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        manager._start_frame_processing(state)

        try:
            frames = []
            for pts in (1, 2, 3):
                frame = VideoFrame(width=16, height=16, format="yuv420p")
                frame.pts = pts
                frames.append(frame)
            manager._enqueue_frame(state, frames[0])
            started = await asyncio.to_thread(snapshot_started.wait, 1)
            self.assertTrue(started)
            manager._enqueue_frame(state, frames[1])
            manager._enqueue_frame(state, frames[2])
            release_snapshot.set()
            await asyncio.wait_for(state.snapshot_queue.join(), timeout=2)

            self.assertEqual(prepared, [1, 3])
            self.assertEqual(state.snapshots_sampled, 3)
            self.assertEqual(state.snapshots_dropped, 1)
            self.assertEqual(state.latest_snapshot.content, b"snapshot-3")
        finally:
            release_snapshot.set()
            await manager.shutdown()

    async def test_consent_disabled_does_not_block_ephemeral_live_snapshot(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=0,
            question_wait_seconds=0.01,
            clock=self.clock,
            frame_processor=lambda frame: {
                "saved": False,
                "persistence_disabled": True,
                "reason": "Visual memory is disabled.",
            },
            snapshot_preparer=lambda frame: {
                "usable": True,
                "content": b"ephemeral-only",
                "preparation_ms": 1.0,
            },
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        state.last_frame_at = self.clock.now
        manager._start_frame_processing(state)
        manager._enqueue_frame(
            state,
            VideoFrame(width=16, height=16, format="yuv420p"),
            self.clock.now,
        )

        try:
            await asyncio.wait_for(state.frame_queue.join(), timeout=1)
            await asyncio.wait_for(state.snapshot_queue.join(), timeout=1)
            async with manager.question_snapshot(
                credentials.session.session_id,
                credentials.access_token,
            ) as snapshot:
                self.assertEqual(snapshot.content, b"ephemeral-only")
                self.assertIsNone(snapshot.frame_id)
        finally:
            await manager.shutdown()

    async def test_live_question_snapshot_is_session_isolated_and_authenticated(self):
        first = await self.manager.create_session()
        second = await self.manager.create_session()
        first_state = self.manager._sessions[first.session.session_id]
        second_state = self.manager._sessions[second.session.session_id]

        for state, content in (
            (first_state, b"first-session"),
            (second_state, b"second-session"),
        ):
            state.connection_state = "connected"
            state.last_frame_at = self.clock.now
            await self.manager._record_prepared_snapshot(
                state,
                {
                    "content": content,
                    "usable": True,
                    "preparation_ms": 2.0,
                },
                self.clock.now,
            )

        with self.assertRaises(LiveSessionUnauthorized):
            async with self.manager.question_snapshot(
                first.session.session_id,
                second.access_token,
            ):
                pass

        async with self.manager.question_snapshot(
            first.session.session_id,
            first.access_token,
        ) as snapshot:
            self.assertEqual(snapshot.content, b"first-session")
            self.assertIsNone(snapshot.frame_id)
            self.assertEqual(snapshot.object_detections, ())
            self.assertEqual(snapshot.ocr_results, ())

    async def test_clear_snapshot_survives_following_blurry_candidates(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        state.last_frame_at = self.clock.now
        await self.manager._record_prepared_snapshot(
            state,
            {
                "content": b"duplicate-frame",
                "usable": True,
                "preparation_ms": 1.0,
            },
            self.clock.now,
        )

        async with self.manager.question_snapshot(
            credentials.session.session_id,
            credentials.access_token,
        ) as snapshot:
            self.assertEqual(snapshot.content, b"duplicate-frame")
            self.assertIsNone(snapshot.frame_id)

        await self.manager._record_prepared_snapshot(
            state,
            {
                "content": None,
                "usable": False,
                "focus_reason": "optical_or_motion_blur",
                "preparation_ms": 1.0,
            },
            self.clock.now,
        )

        async with self.manager.question_snapshot(
            credentials.session.session_id,
            credentials.access_token,
        ) as snapshot:
            self.assertEqual(snapshot.content, b"duplicate-frame")

    async def test_duplicate_frames_refresh_ephemeral_snapshot_timestamp(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        state.last_frame_at = self.clock.now
        await self.manager._record_prepared_snapshot(
            state,
            {
                "content": b"same-clear-scene",
                "usable": True,
                "preparation_ms": 1.0,
            },
            self.clock.now - timedelta(seconds=4),
        )
        first_sequence = state.latest_snapshot.sequence

        await self.manager._record_prepared_snapshot(
            state,
            {
                "content": b"same-clear-scene",
                "usable": True,
                "preparation_ms": 1.0,
            },
            self.clock.now,
        )

        self.assertGreater(state.latest_snapshot.sequence, first_sequence)
        self.assertEqual(state.latest_snapshot.captured_at, self.clock.now)
        self.assertEqual(state.snapshots_accepted, 2)

    async def test_expired_snapshot_is_not_used_for_live_question(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        state.last_frame_at = self.clock.now
        await self.manager._record_prepared_snapshot(
            state,
            {
                "content": b"expired-live-image",
                "usable": True,
                "preparation_ms": 1.0,
            },
            self.clock.now - timedelta(seconds=6),
        )

        with self.assertRaises(LiveSnapshotNotReady):
            async with self.manager.question_snapshot(
                credentials.session.session_id,
                credentials.access_token,
            ):
                pass

    async def test_question_records_fallback_snapshot_age_at_submission(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        state.last_frame_at = self.clock.now
        await self.manager._record_prepared_snapshot(
            state,
            {
                "content": b"one-second-old-live-image",
                "usable": True,
                "preparation_ms": 1.0,
            },
            self.clock.now - timedelta(seconds=1),
        )

        async with self.manager.question_snapshot(
            credentials.session.session_id,
            credentials.access_token,
        ):
            pass

        metric = state.diagnostic_question_snapshot_age_ms.snapshot()
        self.assertEqual(metric["count"], 1)
        self.assertEqual(metric["mean"], 1000.0)

    async def test_live_question_rejects_stale_frame_and_concurrent_request(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        state.last_frame_at = self.clock.now - timedelta(seconds=6)

        with self.assertRaises(LiveSnapshotNotReady):
            async with self.manager.question_snapshot(
                credentials.session.session_id,
                credentials.access_token,
            ):
                pass

        state.last_frame_at = self.clock.now
        await self.manager._record_prepared_snapshot(
            state,
            {
                "content": b"current-frame",
                "usable": True,
                "preparation_ms": 1.0,
            },
            self.clock.now,
        )

        async with self.manager.question_snapshot(
            credentials.session.session_id,
            credentials.access_token,
        ):
            with self.assertRaises(LiveQuestionInProgress):
                async with self.manager.question_snapshot(
                    credentials.session.session_id,
                    credentials.access_token,
                ):
                    pass

    async def test_session_cleanup_erases_retained_snapshot(self):
        credentials = await self.manager.create_session()
        state = self.manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        state.last_frame_at = self.clock.now
        await self.manager._record_prepared_snapshot(
            state,
            {
                "content": b"private-frame",
                "usable": True,
                "preparation_ms": 1.0,
            },
            self.clock.now,
        )

        await self.manager.terminate(
            credentials.session.session_id,
            credentials.access_token,
        )

        self.assertIsNone(state.latest_snapshot)

    async def test_session_termination_stops_snapshot_worker_and_erases_cache(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            sample_interval_seconds=0,
            frame_processor=lambda frame: {
                "saved": False,
                "reason": "Synthetic test frame.",
            },
            snapshot_preparer=lambda frame: {
                "content": b"session-private-image",
                "usable": True,
                "preparation_ms": 1.0,
            },
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        manager._start_frame_processing(state)
        manager._enqueue_frame(
            state,
            VideoFrame(width=16, height=16, format="yuv420p"),
        )
        await asyncio.wait_for(state.snapshot_queue.join(), timeout=1)

        try:
            self.assertIsNotNone(state.latest_snapshot)
            await manager.terminate(
                credentials.session.session_id,
                credentials.access_token,
            )
            self.assertIsNone(state.latest_snapshot)
            self.assertIsNone(state.snapshot_task)
            self.assertIsNone(state.snapshot_queue)
        finally:
            await manager.shutdown()

    async def test_live_question_prefers_snapshot_processed_after_question(self):
        manager = LiveSessionManager(
            ttl_seconds=10,
            question_wait_seconds=0.5,
            clock=self.clock,
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        state.last_frame_at = self.clock.now
        await manager._record_prepared_snapshot(
            state,
            {
                "content": b"before-question",
                "usable": True,
                "preparation_ms": 1.0,
            },
            self.clock.now - timedelta(seconds=1),
        )

        async def publish_new_snapshot():
            await asyncio.sleep(0)
            self.clock.now += timedelta(milliseconds=100)
            state.last_frame_at = self.clock.now
            await manager._record_prepared_snapshot(
                state,
                {
                    "content": b"after-question",
                    "usable": True,
                    "preparation_ms": 1.0,
                },
                self.clock.now,
            )

        publisher = asyncio.create_task(publish_new_snapshot())
        try:
            async with manager.question_snapshot(
                credentials.session.session_id,
                credentials.access_token,
            ) as snapshot:
                self.assertEqual(snapshot.content, b"after-question")
                self.assertEqual(snapshot.sequence, 2)
            await publisher
        finally:
            await manager.shutdown()

    async def test_real_offer_answer_video_and_second_producer_rejection(self):
        producer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        producer.addTrack(SyntheticVideoTrack())
        credentials = await self.manager.create_session()

        try:
            offer = await producer.createOffer()
            await producer.setLocalDescription(offer)
            answer = await self.manager.accept_offer(
                credentials.session.session_id,
                credentials.access_token,
                producer.localDescription.sdp,
            )
            await producer.setRemoteDescription(
                type(producer.localDescription)(
                    sdp=answer.sdp,
                    type=answer.type,
                )
            )

            has_candidate = "a=candidate:" in answer.sdp
            session = await self.manager.get_status(
                credentials.session.session_id,
                credentials.access_token,
            )
            if has_candidate:
                for _ in range(100):
                    session = await self.manager.get_status(
                        credentials.session.session_id,
                        credentials.access_token,
                    )
                    if session.frames_received:
                        break
                    await asyncio.sleep(0.05)

            self.assertEqual(answer.type, "answer")
            self.assertIn("m=video", answer.sdp)
            self.assertIn("a=ice-ufrag:", answer.sdp)
            self.assertIn("a=end-of-candidates", answer.sdp)
            self.assertTrue(session.video_track_received)
            if has_candidate:
                self.assertGreater(session.frames_received, 0)
                self.assertGreater(session.frames_sampled, 0)
                self.assertIn(session.status, {"connected", "receiving"})
            else:
                self.assertEqual(session.frames_received, 0)

            with self.assertRaises(LiveSessionProducerExists):
                await self.manager.accept_offer(
                    credentials.session.session_id,
                    credentials.access_token,
                    producer.localDescription.sdp,
                )
        finally:
            state = self.manager._sessions.get(
                credentials.session.session_id
            )
            await self.manager.terminate(
                credentials.session.session_id,
                credentials.access_token,
            )
            await producer.close()

        self.assertIsNotNone(state)
        self.assertIsNone(state.peer_connection)
        self.assertIsNone(state.processing_task)
        self.assertIsNone(state.frame_queue)

        with self.assertRaises(LiveSessionTerminated):
            await self.manager.get_status(
                credentials.session.session_id,
                credentials.access_token,
            )

    async def test_real_dashboard_viewer_receives_relayed_video(self):
        producer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        viewer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        producer.addTrack(SyntheticVideoTrack())
        viewer.addTransceiver("video", direction="recvonly")
        received_frame = asyncio.Event()
        receiver_task = None
        credentials = await self.manager.create_session()

        @viewer.on("track")
        def on_track(track):
            nonlocal receiver_task

            async def receive_frame():
                try:
                    await track.recv()
                    received_frame.set()
                except MediaStreamError:
                    pass

            receiver_task = asyncio.create_task(receive_frame())

        try:
            producer_offer = await producer.createOffer()
            await producer.setLocalDescription(producer_offer)
            producer_answer = await self.manager.accept_offer(
                credentials.session.session_id,
                credentials.access_token,
                producer.localDescription.sdp,
            )
            await producer.setRemoteDescription(
                RTCSessionDescription(
                    sdp=producer_answer.sdp,
                    type=producer_answer.type,
                )
            )

            if "a=candidate:" not in producer_answer.sdp:
                self.skipTest(
                    "The test environment did not expose a local ICE candidate"
                )

            source = None
            for _ in range(100):
                source = await self.manager.get_viewer_source()
                if source.available:
                    break
                await asyncio.sleep(0.05)
            self.assertIsNotNone(source)
            self.assertTrue(source.available)

            viewer_offer = await viewer.createOffer()
            await viewer.setLocalDescription(viewer_offer)
            viewer_answer = await self.manager.create_viewer(
                credentials.session.session_id,
                viewer.localDescription.sdp,
            )
            await viewer.setRemoteDescription(
                RTCSessionDescription(
                    sdp=viewer_answer.sdp,
                    type=viewer_answer.type,
                )
            )

            has_candidates = (
                "a=candidate:" in producer_answer.sdp
                and "a=candidate:" in viewer_answer.sdp
            )
            if has_candidates:
                await asyncio.wait_for(received_frame.wait(), timeout=5)
                self.assertTrue(received_frame.is_set())

            state = self.manager._sessions[credentials.session.session_id]
            self.assertIn(viewer_answer.viewer_id, state.viewers)
            self.assertIn("m=video", viewer_answer.sdp)
            self.assertEqual(
                LiveSessionManager._video_codec_from_sdp(viewer_answer.sdp),
                "H264/90000",
            )

            removed = await self.manager.remove_viewer(
                credentials.session.session_id,
                viewer_answer.viewer_id,
            )
            self.assertTrue(removed)
            self.assertNotIn(viewer_answer.viewer_id, state.viewers)
        finally:
            if receiver_task is not None:
                receiver_task.cancel()
                await asyncio.gather(receiver_task, return_exceptions=True)
            await self.manager.terminate(
                credentials.session.session_id,
                credentials.access_token,
            )
            await viewer.close()
            await producer.close()


if __name__ == "__main__":
    unittest.main()
