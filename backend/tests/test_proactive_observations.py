import unittest
from datetime import UTC, datetime, timedelta

from backend.app.services.proactive_observations import (
    ProactiveObservationEngine,
)


class MutableClock:
    def __init__(self):
        self.now = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, seconds=1):
        self.now += timedelta(seconds=seconds)


def detection(label, confidence, center=0.5, width=1000):
    half_width = 50
    center_x = center * width
    return {
        "label": label,
        "confidence": confidence,
        "bbox_x_min": center_x - half_width,
        "bbox_y_min": 100.0,
        "bbox_x_max": center_x + half_width,
        "bbox_y_max": 500.0,
    }


class ProactiveObservationEngineTests(unittest.TestCase):
    def setUp(self):
        self.clock = MutableClock()
        self.engine = ProactiveObservationEngine(clock=self.clock)
        self.scene = (False,) * 63

    def observe(self, detections=(), *, scene=None, captured_at=None):
        return self.engine.observe(
            detections=detections,
            captured_at=captured_at or self.clock.now,
            image_width=1000,
            image_height=750,
            scene_hash=self.scene if scene is None else scene,
        )

    def enable(self):
        state = self.engine.configure(True)
        self.assertTrue(state.enabled)

    def confirm(self, label="person", confidence=0.7, center=0.5):
        self.observe([detection(label, confidence, center)])
        self.clock.advance()
        return self.observe([detection(label, confidence, center)])

    def test_disabled_by_default_and_disable_clears_state(self):
        self.assertIsNone(self.confirm())
        self.enable()
        self.assertIsNotNone(self.confirm())

        state = self.engine.configure(False)

        self.assertFalse(state.enabled)
        self.assertIsNone(self.engine.latest_event())
        self.assertIsNone(self.confirm())

    def test_thresholds_and_two_of_three_confirmation(self):
        self.enable()
        self.observe([detection("person", 0.59)])
        self.clock.advance()
        self.assertIsNone(self.observe([detection("person", 0.60)]))
        self.clock.advance()

        event = self.observe([detection("person", 0.60)])

        self.assertEqual(event.category, "person")
        self.assertEqual(event.position, "center")

        chair_engine = ProactiveObservationEngine(clock=self.clock)
        chair_engine.configure(True)
        for confidence in (0.54, 0.55):
            event = chair_engine.observe(
                detections=[detection("chair", confidence)],
                captured_at=self.clock.now,
                image_width=1000,
                image_height=750,
                scene_hash=self.scene,
            )
            self.clock.advance()
        self.assertIsNone(event)
        event = chair_engine.observe(
            detections=[detection("chair", 0.55)],
            captured_at=self.clock.now,
            image_width=1000,
            image_height=750,
            scene_hash=self.scene,
        )
        self.assertEqual(event.category, "chair")

    def test_multiple_instances_use_best_supported_box(self):
        self.enable()
        detections = [
            detection("person", 0.65, 0.15),
            detection("person", 0.90, 0.82),
            detection("chair", 0.40, 0.5),
        ]
        self.observe(detections)
        self.clock.advance()

        event = self.observe(detections)

        self.assertEqual(event.category, "person")
        self.assertEqual(event.position, "right")

    def test_position_hysteresis_and_confirmed_position_transition(self):
        self.enable()
        initial = self.confirm(center=0.34)
        self.assertEqual(initial.position, "center")
        self.clock.advance(13)

        self.observe([detection("person", 0.8, 0.31)])
        self.clock.advance()
        self.assertIsNone(self.observe([detection("person", 0.8, 0.31)]))
        self.clock.advance()
        self.observe([detection("person", 0.8, 0.20)])
        self.clock.advance()
        moved = self.observe([detection("person", 0.8, 0.20)])

        self.assertEqual(moved.position, "left")

    def test_cooldown_and_three_absent_frames_rearm(self):
        self.enable()
        first = self.confirm()
        self.assertIsNotNone(first)
        for _ in range(3):
            self.clock.advance()
            self.observe([])

        self.clock.advance()
        self.observe([detection("person", 0.8)])
        self.clock.advance()
        self.assertIsNone(self.observe([detection("person", 0.8)]))

        for _ in range(3):
            self.clock.advance()
            self.observe([])
        self.clock.advance(12)
        self.observe([detection("person", 0.8)])
        self.clock.advance()
        repeated = self.observe([detection("person", 0.8)])

        self.assertGreater(repeated.sequence, first.sequence)

    def test_transition_during_cooldown_is_announced_after_cooldown(self):
        self.enable()
        first = self.confirm(center=0.5)
        self.clock.advance()
        for _ in range(3):
            self.observe([])
            self.clock.advance()
        self.observe([detection("person", 0.8, 0.2)])
        self.clock.advance()
        self.assertIsNone(self.observe([detection("person", 0.8, 0.2)]))
        self.clock.advance(7)
        self.assertIsNone(self.observe([detection("person", 0.8, 0.2)]))
        self.clock.advance()
        delayed = self.observe([detection("person", 0.8, 0.2)])

        self.assertGreater(delayed.sequence, first.sequence)
        self.assertEqual(delayed.position, "left")

    def test_stale_and_unusable_evidence_cannot_confirm(self):
        self.enable()
        stale = self.clock.now - timedelta(seconds=4)

        self.assertIsNone(
            self.observe([detection("person", 0.8)], captured_at=stale)
        )
        self.assertIsNone(
            self.observe([detection("person", 0.8)], captured_at=stale)
        )
        self.assertIsNone(self.engine.latest_event())

        boundary = self.clock.now - timedelta(seconds=3)
        self.assertIsNone(
            self.observe([detection("person", 0.8)], captured_at=boundary)
        )

    def test_meaningful_scene_change_resets_confirmation_and_pending_event(self):
        self.enable()
        first = self.confirm()
        self.assertEqual(self.engine.latest_event().sequence, first.sequence)
        changed_scene = (True,) * 63
        self.clock.advance()

        self.assertIsNone(
            self.observe(
                [detection("chair", 0.8)],
                scene=changed_scene,
            )
        )
        self.assertIsNone(self.engine.latest_event())
        self.clock.advance()
        event = self.observe(
            [detection("chair", 0.8)],
            scene=changed_scene,
        )
        self.assertEqual(event.category, "chair")

    def test_event_queue_is_bounded_ordered_and_events_expire(self):
        self.engine = ProactiveObservationEngine(
            clock=self.clock,
            event_queue_size=1,
        )
        self.enable()
        detections = [
            detection("person", 0.8),
            detection("chair", 0.8),
        ]
        self.observe(detections)
        self.clock.advance()
        self.observe(detections)

        latest = self.engine.latest_event()

        self.assertEqual(latest.category, "chair")
        self.assertEqual(latest.sequence, 2)
        self.clock.advance(4)
        self.assertIsNone(self.engine.latest_event())

    def test_multiple_category_events_are_delivered_in_sequence(self):
        self.enable()
        detections = [
            detection("person", 0.8),
            detection("chair", 0.8),
        ]
        self.observe(detections)
        self.clock.advance()
        self.observe(detections)

        first = self.engine.latest_event(after_sequence=0)
        second = self.engine.latest_event(after_sequence=first.sequence)

        self.assertEqual(first.category, "person")
        self.assertEqual(second.category, "chair")
        self.assertEqual((first.sequence, second.sequence), (1, 2))

    def test_vehicle_classes_share_one_safe_category(self):
        self.enable()
        event = self.confirm(label="bus", confidence=0.7, center=0.2)

        self.assertEqual(event.category, "vehicle")
        self.assertEqual(event.position, "left")


if __name__ == "__main__":
    unittest.main()
