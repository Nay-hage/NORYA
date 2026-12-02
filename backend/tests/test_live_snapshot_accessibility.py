import asyncio
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import cv2
import numpy as np
from av import VideoFrame

from backend.app.services.image_quality import FocusAssessment, assess_focus
from backend.app.services.live_frame_processing import (
    prepare_live_question_snapshot,
    qualifies_live_accessibility_focus,
)
from backend.app.services.live_sessions import LiveSessionManager


def _assessment(
    *,
    accepted=False,
    reason="optical_or_motion_blur",
    laplacian=40.0,
    gradient=220.0,
    ratio=2.2,
    fraction=0.25,
):
    return FocusAssessment(
        accepted=accepted,
        decision_reason=reason,
        evaluated_width=1280,
        evaluated_height=720,
        normalized_laplacian_variance=laplacian,
        structural_gradient=gradient,
        gradient_magnitude=20.0,
        structure_fraction=fraction,
        focus_ratio=ratio,
    )


def _candidate_result(content=b"ephemeral-image", **overrides):
    result = {
        "usable": False,
        "strict_usable": False,
        "accessibility_candidate": True,
        "content": content,
        "focus_reason": "optical_or_motion_blur",
        "quality_classification": "accessibility_temporal_candidate",
        "quality": {
            "normalized_laplacian": 47.714,
            "structural_gradient": 227.973,
            "structure_fraction": 0.365,
            "focus_ratio": 2.402,
        },
        "preparation_ms": 2.0,
    }
    result.update(overrides)
    return result


class LiveAccessibilityFocusPolicyTests(unittest.TestCase):
    def test_strict_focus_remains_immediately_usable(self):
        frame = VideoFrame.from_ndarray(
            np.full((32, 48, 3), 127, dtype=np.uint8),
            format="bgr24",
        )
        with patch(
            "backend.app.services.live_frame_processing.assess_focus",
            return_value=_assessment(
                accepted=True,
                reason="normalized_raw_laplacian",
                laplacian=120.0,
            ),
        ):
            result = prepare_live_question_snapshot(frame)

        self.assertTrue(result["usable"])
        self.assertTrue(result["strict_usable"])
        self.assertFalse(result["accessibility_candidate"])
        self.assertEqual(result["quality_classification"], "strict_focus")

    def test_moderately_soft_policy_requires_every_threshold(self):
        self.assertTrue(qualifies_live_accessibility_focus(_assessment()))
        failures = (
            {"laplacian": 39.999},
            {"gradient": 219.999},
            {"ratio": 2.199},
            {"fraction": 0.249},
            {"fraction": 0.70},
        )
        for overrides in failures:
            with self.subTest(overrides=overrides):
                self.assertFalse(
                    qualifies_live_accessibility_focus(
                        _assessment(**overrides)
                    )
                )

    def test_existing_guard_reasons_cannot_enter_accessibility_route(self):
        for reason in (
            "insufficient_structure",
            "dense_high_frequency_instability",
            "focused_low_texture",
        ):
            with self.subTest(reason=reason):
                self.assertFalse(
                    qualifies_live_accessibility_focus(
                        _assessment(reason=reason)
                    )
                )

    def test_controlled_images_separate_moderate_softness_from_real_blur(self):
        height, width = 720, 1280
        random = np.random.default_rng(2)
        structured = np.full((height, width), 128, dtype=np.float32)
        textured_width = width // 4
        structured[:, :textured_width] += random.normal(
            0,
            30,
            (height, textured_width),
        )
        structured = np.clip(structured, 0, 255).astype(np.uint8)
        cv2.rectangle(structured, (80, 100), (600, 600), 220, 5)
        cv2.rectangle(structured, (700, 120), (1150, 650), 50, 5)

        moderate = cv2.GaussianBlur(structured, (0, 0), 0.9)
        optical_defocus = cv2.GaussianBlur(structured, (0, 0), 6.0)
        texture = np.full((height, width), 120, dtype=np.uint8)
        tile = 32
        for y in range(0, height, tile):
            for x in range(0, width, tile):
                texture[y : y + tile, x : x + tile] = (
                    80 if (x // tile + y // tile) % 2 else 170
                )
        motion_kernel = np.full((1, 38), 1.0 / 38, dtype=np.float32)
        motion_blur = cv2.filter2D(texture, -1, motion_kernel)
        flat = np.full_like(structured, 127)

        moderate_focus = assess_focus(moderate)
        self.assertFalse(moderate_focus.accepted)
        self.assertTrue(qualifies_live_accessibility_focus(moderate_focus))
        for image in (optical_defocus, motion_blur, flat):
            with self.subTest(image=image.shape):
                focus = assess_focus(image)
                self.assertFalse(focus.accepted)
                self.assertFalse(qualifies_live_accessibility_focus(focus))

    def test_latest_session_numeric_replay_has_temporal_pairs(self):
        # Content-free measurements from the build-9 session. This is a
        # numerical counterfactual, not a physical validation of image quality.
        replay = (
            (16, 15.974, 34.062, 216.871, 0.273, 2.211),
            (17, 16.996, 42.016, 227.437, 0.300, 2.480),
            (18, 18.027, 44.150, 225.150, 0.314, 2.516),
            (19, 19.053, 54.613, 237.224, 0.327, 2.953),
            (20, 20.080, 8.724, 110.995, 0.228, 0.879),
            (21, 21.093, 23.509, 198.239, 0.249, 1.738),
            (22, 22.124, 37.711, 225.457, 0.277, 2.374),
            (23, 23.145, 44.545, 232.483, 0.299, 2.589),
            (24, 24.176, 48.802, 234.649, 0.311, 2.740),
            (25, 25.228, 50.388, 233.427, 0.321, 2.776),
            (56, 57.512, 42.049, 222.791, 0.346, 2.223),
            (57, 58.558, 41.577, 223.320, 0.354, 2.155),
            (58, 59.602, 47.714, 227.973, 0.365, 2.402),
            (59, 60.660, 43.541, 223.843, 0.362, 2.231),
            (60, 61.710, 49.366, 228.496, 0.374, 2.447),
        )
        qualifying_sequences = []
        temporal_acceptances = []
        progress = 0
        previous = None
        for sequence, timestamp, laplacian, gradient, fraction, ratio in replay:
            focus = _assessment(
                laplacian=laplacian,
                gradient=gradient,
                fraction=fraction,
                ratio=ratio,
            )
            if qualifies_live_accessibility_focus(focus):
                qualifying_sequences.append(sequence)
                if (
                    previous is not None
                    and sequence != previous[0]
                    and 0 < timestamp - previous[1] <= 1.5
                ):
                    progress += 1
                else:
                    progress = 1
                previous = (sequence, timestamp)
                if progress >= 2:
                    temporal_acceptances.append(sequence)
                    progress = 2
            else:
                progress = 0
                previous = None

        self.assertEqual(
            qualifying_sequences,
            [17, 18, 19, 23, 24, 25, 56, 58, 59, 60],
        )
        self.assertEqual(temporal_acceptances, [18, 19, 24, 25, 59, 60])


class LiveAccessibilityTemporalQualificationTests(
    unittest.IsolatedAsyncioTestCase
):
    async def asyncSetUp(self):
        self.now = datetime(2026, 11, 29, 20, 0, tzinfo=UTC)
        self.manager = LiveSessionManager(
            ttl_seconds=60,
            question_wait_seconds=0.01,
            clock=lambda: self.now,
        )
        self.credentials = await self.manager.create_session()
        self.state = self.manager._sessions[
            self.credentials.session.session_id
        ]

    async def asyncTearDown(self):
        await self.manager.shutdown()

    async def _record(self, sequence, *, at=None, result=None):
        await self.manager._record_prepared_snapshot(
            self.state,
            result or _candidate_result(),
            at or self.now,
            sample_sequence=sequence,
        )

    async def test_two_distinct_ordered_candidates_are_required(self):
        await self._record(17)
        self.assertIsNone(self.state.latest_snapshot)
        self.assertEqual(self.state.accessibility_candidate_progress, 1)

        self.now += timedelta(milliseconds=500)
        await self._record(18)
        self.assertEqual(
            self.state.latest_snapshot.content,
            b"ephemeral-image",
        )
        self.assertEqual(
            self.state.latest_snapshot.quality_mode,
            "accessibility_temporal",
        )
        self.assertEqual(self.state.snapshots_accessibility_accepted, 1)

    async def test_same_frame_intervening_rejection_and_timeout_reset(self):
        await self._record(1)
        self.now += timedelta(milliseconds=200)
        await self._record(1)
        self.assertIsNone(self.state.latest_snapshot)
        self.assertEqual(self.state.accessibility_candidate_progress, 1)

        await self._record(
            2,
            result=_candidate_result(
                content=None,
                accessibility_candidate=False,
                focus_reason="insufficient_structure",
            ),
        )
        self.assertEqual(self.state.accessibility_candidate_progress, 0)

        self.now += timedelta(milliseconds=200)
        await self._record(3)
        self.now += timedelta(seconds=1.6)
        await self._record(4)
        self.assertIsNone(self.state.latest_snapshot)
        self.assertEqual(self.state.accessibility_candidate_progress, 1)

    async def test_strict_candidate_is_immediate_and_session_local(self):
        await self._record(
            1,
            result=_candidate_result(
                strict_usable=True,
                usable=True,
                accessibility_candidate=False,
                quality_classification="strict_focus",
            ),
        )
        self.assertEqual(self.state.latest_snapshot.quality_mode, "strict")
        self.assertEqual(self.state.snapshots_strict_accepted, 1)

        second = await self.manager.create_session()
        second_state = self.manager._sessions[second.session.session_id]
        await self.manager._record_prepared_snapshot(
            second_state,
            _candidate_result(content=b"other-session"),
            self.now,
            sample_sequence=2,
        )
        self.assertIsNone(second_state.latest_snapshot)

    async def test_snapshot_only_enqueue_does_not_touch_historical_lane(self):
        self.manager._start_frame_processing(self.state)
        frame = VideoFrame(width=16, height=16, format="yuv420p")
        self.manager._enqueue_frame(
            self.state,
            frame,
            self.now,
            enqueue_historical=False,
            enqueue_snapshot=True,
            acquisition_mode="question_triggered",
        )
        await self.state.snapshot_queue.join()

        self.assertEqual(self.state.frames_sampled, 0)
        self.assertEqual(self.state.frames_analyzed, 0)
        self.assertEqual(self.state.frames_accepted, 0)
        self.assertEqual(self.state.frames_rejected, 0)
        self.assertEqual(self.state.snapshots_sampled, 1)

    async def test_question_burst_is_bounded_and_stops_idempotently(self):
        self.manager._start_frame_processing(self.state)
        self.assertTrue(self.manager._start_question_acquisition(self.state))
        self.assertFalse(self.manager._start_question_acquisition(self.state))
        self.state.question_acquisition_candidates = 8
        self.assertTrue(
            self.manager._stop_question_acquisition(
                self.state,
                reason="wait_exhausted",
            )
        )
        self.assertFalse(
            self.manager._stop_question_acquisition(
                self.state,
                reason="wait_exhausted",
            )
        )
        events = [event["event"] for event in self.state.transport_events]
        self.assertEqual(events.count("question_triggered_acquisition_started"), 1)
        self.assertEqual(events.count("question_triggered_acquisition_stopped"), 1)

    async def test_question_burst_samples_only_snapshot_lane_to_its_limit(self):
        class TimedTrack:
            def __init__(self):
                self.sequence = 0

            async def recv(self):
                await asyncio.sleep(0.03)
                self.sequence += 1
                frame = VideoFrame(width=16, height=16, format="yuv420p")
                frame.pts = self.sequence
                return frame

            def stop(self):
                return None

        manager = LiveSessionManager(
            ttl_seconds=60,
            sample_interval_seconds=0.25,
            question_burst_interval_seconds=0.05,
            question_burst_max_candidates=4,
            frame_processor=lambda frame: {
                "saved": False,
                "reason": "Synthetic historical frame.",
            },
            snapshot_preparer=lambda frame: _candidate_result(
                content=f"candidate-{frame.pts}".encode()
            ),
        )
        credentials = await manager.create_session()
        state = manager._sessions[credentials.session.session_id]
        state.connection_state = "connected"
        manager._start_frame_processing(state)
        manager._start_question_acquisition(state)
        state.frame_task = asyncio.create_task(
            manager._consume_video(state, TimedTrack())
        )
        try:
            for _ in range(100):
                if state.snapshots_sampled >= 4:
                    break
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.12)

            self.assertEqual(state.snapshots_sampled, 4)
            self.assertEqual(state.question_acquisition_candidates, 4)
            self.assertLess(state.frames_sampled, state.snapshots_sampled)
            self.assertLessEqual(state.frames_sampled, 2)
        finally:
            await manager.shutdown()


if __name__ == "__main__":
    unittest.main()
