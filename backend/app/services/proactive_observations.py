from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from threading import RLock

from backend.app.core.config import (
    PROACTIVE_CHAIR_CONFIDENCE,
    PROACTIVE_CONFIRMATION_FRAMES,
    PROACTIVE_COOLDOWN_SECONDS,
    PROACTIVE_EVENT_QUEUE_SIZE,
    PROACTIVE_EVENT_TTL_SECONDS,
    PROACTIVE_MAX_EVIDENCE_AGE_SECONDS,
    PROACTIVE_PERSON_CONFIDENCE,
    PROACTIVE_POSITION_HYSTERESIS,
    PROACTIVE_REARM_ABSENT_FRAMES,
    PROACTIVE_SCENE_CHANGE_PHASH_DISTANCE,
    PROACTIVE_VEHICLE_CONFIDENCE,
    PROACTIVE_WINDOW_FRAMES,
)


SUPPORTED_CATEGORIES = ("person", "chair", "vehicle")
VEHICLE_LABELS = frozenset(
    {
        "bicycle",
        "car",
        "motorcycle",
        "airplane",
        "bus",
        "train",
        "truck",
        "boat",
    }
)
CATEGORY_THRESHOLDS = {
    "person": PROACTIVE_PERSON_CONFIDENCE,
    "chair": PROACTIVE_CHAIR_CONFIDENCE,
    "vehicle": PROACTIVE_VEHICLE_CONFIDENCE,
}


@dataclass(frozen=True)
class ProactiveObservationEvent:
    sequence: int
    category: str
    position: str
    observed_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class ProactiveObservationState:
    enabled: bool
    sequence: int


@dataclass(frozen=True)
class _FrameEvidence:
    captured_at: datetime
    categories: dict[str, str]
    scene_hash: tuple[bool, ...]


@dataclass
class _CategoryState:
    active: bool = False
    absent_frames: int = 0
    pending_announcement: bool = False
    tracked_position: str | None = None
    last_announced_position: str | None = None
    cooldown_until: datetime = field(
        default_factory=lambda: datetime.min.replace(tzinfo=UTC)
    )


class ProactiveObservationEngine:
    """Thread-safe, session-local temporal filtering for live detections."""

    def __init__(
        self,
        *,
        clock=None,
        thresholds=None,
        window_frames=PROACTIVE_WINDOW_FRAMES,
        confirmation_frames=PROACTIVE_CONFIRMATION_FRAMES,
        max_evidence_age_seconds=PROACTIVE_MAX_EVIDENCE_AGE_SECONDS,
        event_ttl_seconds=PROACTIVE_EVENT_TTL_SECONDS,
        event_queue_size=PROACTIVE_EVENT_QUEUE_SIZE,
        cooldown_seconds=PROACTIVE_COOLDOWN_SECONDS,
        rearm_absent_frames=PROACTIVE_REARM_ABSENT_FRAMES,
        position_hysteresis=PROACTIVE_POSITION_HYSTERESIS,
        scene_change_distance=PROACTIVE_SCENE_CHANGE_PHASH_DISTANCE,
    ):
        if window_frames <= 0 or not 0 < confirmation_frames <= window_frames:
            raise ValueError("Invalid proactive observation confirmation window")
        if max_evidence_age_seconds <= 0 or event_ttl_seconds <= 0:
            raise ValueError("Proactive observation freshness must be positive")
        if cooldown_seconds < 0 or rearm_absent_frames <= 0:
            raise ValueError("Invalid proactive observation cooldown settings")
        if event_queue_size <= 0:
            raise ValueError("Proactive observation event queue must be positive")
        self._clock = clock or (lambda: datetime.now(UTC))
        self._thresholds = dict(thresholds or CATEGORY_THRESHOLDS)
        self._window_frames = int(window_frames)
        self._confirmation_frames = int(confirmation_frames)
        self._max_age = timedelta(seconds=max_evidence_age_seconds)
        self._event_ttl = timedelta(seconds=event_ttl_seconds)
        self._events = deque(maxlen=int(event_queue_size))
        self._cooldown = timedelta(seconds=cooldown_seconds)
        self._rearm_absent_frames = int(rearm_absent_frames)
        self._position_hysteresis = float(position_hysteresis)
        self._scene_change_distance = int(scene_change_distance)
        self._frames = deque(maxlen=self._window_frames)
        self._categories = {
            category: _CategoryState() for category in SUPPORTED_CATEGORIES
        }
        self._enabled = False
        self._closed = False
        self._sequence = 0
        self._lock = RLock()

    def configure(self, enabled):
        with self._lock:
            if self._closed:
                return ProactiveObservationState(False, self._sequence)
            self._enabled = bool(enabled)
            self._clear_temporal_state(clear_event=True)
            return ProactiveObservationState(self._enabled, self._sequence)

    def state(self):
        with self._lock:
            return ProactiveObservationState(
                self._enabled and not self._closed,
                self._sequence,
            )

    def close(self):
        with self._lock:
            self._closed = True
            self._enabled = False
            self._clear_temporal_state(clear_event=True)

    def observe(
        self,
        *,
        detections,
        captured_at,
        image_width,
        image_height,
        scene_hash,
    ):
        del image_height  # Vertical extent is not used as distance evidence.
        with self._lock:
            if not self._enabled or self._closed:
                return None

            now = self._as_utc(self._clock())
            captured_at = self._as_utc(captured_at)
            age = now - captured_at
            if age < timedelta(0) or age >= self._max_age:
                return None
            if not image_width or image_width <= 0:
                return None

            normalized_hash = tuple(bool(value) for value in scene_hash)
            if self._meaningful_scene_change(normalized_hash):
                self._clear_temporal_state(
                    clear_event=True,
                    preserve_cooldowns=True,
                )

            positions = self._candidate_positions(detections, image_width)
            evidence = _FrameEvidence(
                captured_at=captured_at,
                categories=positions,
                scene_hash=normalized_hash,
            )
            self._frames.append(evidence)
            self._discard_stale_frames(now)

            event = None
            for category in SUPPORTED_CATEGORIES:
                category_event = self._advance_category(
                    category,
                    positions.get(category),
                    captured_at,
                    now,
                )
                if event is None and category_event is not None:
                    event = category_event
            return event

    def latest_event(self, after_sequence=0):
        with self._lock:
            if not self._enabled or self._closed:
                return None
            now = self._as_utc(self._clock())
            while self._events and now >= self._events[0].expires_at:
                self._events.popleft()
            return next(
                (
                    event
                    for event in self._events
                    if event.sequence > int(after_sequence)
                ),
                None,
            )

    def _advance_category(self, category, current_position, captured_at, now):
        state = self._categories[category]
        if current_position is None:
            state.absent_frames += 1
            if state.absent_frames >= self._rearm_absent_frames:
                state.active = False
                state.pending_announcement = False
                state.tracked_position = None
            return None

        state.absent_frames = 0
        state.tracked_position = current_position
        confirmed_positions = [
            frame.categories[category]
            for frame in self._frames
            if category in frame.categories
        ]
        if len(confirmed_positions) < self._confirmation_frames:
            return None

        confirmed_position = self._majority_position(
            confirmed_positions,
            current_position,
        )
        transitioned = not state.active
        moved = (
            state.active
            and state.last_announced_position is not None
            and confirmed_position != state.last_announced_position
        )
        state.active = True
        state.tracked_position = confirmed_position
        should_announce = transitioned or moved or state.pending_announcement
        if not should_announce:
            return None
        if now < state.cooldown_until:
            state.pending_announcement = True
            return None

        self._sequence += 1
        expires_at = min(captured_at + self._max_age, now + self._event_ttl)
        event = ProactiveObservationEvent(
            sequence=self._sequence,
            category=category,
            position=confirmed_position,
            observed_at=captured_at,
            expires_at=expires_at,
        )
        self._events.append(event)
        state.pending_announcement = False
        state.last_announced_position = confirmed_position
        state.cooldown_until = now + self._cooldown
        return event

    def _candidate_positions(self, detections, image_width):
        best = {}
        for detection in detections or ():
            category = self._category(detection.get("label"))
            if category is None:
                continue
            confidence = float(detection.get("confidence") or 0.0)
            if confidence < self._thresholds[category]:
                continue
            x_min = detection.get("bbox_x_min")
            x_max = detection.get("bbox_x_max")
            if x_min is None or x_max is None:
                continue
            center = ((float(x_min) + float(x_max)) / 2.0) / float(image_width)
            if not 0.0 <= center <= 1.0:
                continue
            score = (confidence, -abs(center - 0.5))
            if category not in best or score > best[category][0]:
                best[category] = (score, center)

        return {
            category: self._position(center, self._categories[category])
            for category, (_, center) in best.items()
        }

    def _position(self, center, state):
        margin = self._position_hysteresis
        previous = state.tracked_position
        if previous == "left" and center < (1.0 / 3.0) + margin:
            return "left"
        if previous == "right" and center > (2.0 / 3.0) - margin:
            return "right"
        if previous == "center" and (
            (1.0 / 3.0) - margin <= center <= (2.0 / 3.0) + margin
        ):
            return "center"
        if center < 1.0 / 3.0:
            return "left"
        if center > 2.0 / 3.0:
            return "right"
        return "center"

    def _meaningful_scene_change(self, scene_hash):
        if not self._frames or not scene_hash:
            return False
        previous = self._frames[-1].scene_hash
        if len(previous) != len(scene_hash):
            return True
        distance = sum(left != right for left, right in zip(previous, scene_hash))
        return distance > self._scene_change_distance

    def _discard_stale_frames(self, now):
        while self._frames and now - self._frames[0].captured_at >= self._max_age:
            self._frames.popleft()

    def _clear_temporal_state(self, *, clear_event, preserve_cooldowns=False):
        self._frames.clear()
        for state in self._categories.values():
            cooldown_until = state.cooldown_until
            last_announced = state.last_announced_position
            state.active = False
            state.absent_frames = 0
            state.pending_announcement = False
            state.tracked_position = None
            state.last_announced_position = (
                last_announced if preserve_cooldowns else None
            )
            state.cooldown_until = (
                cooldown_until
                if preserve_cooldowns
                else datetime.min.replace(tzinfo=UTC)
            )
        if clear_event:
            self._events.clear()

    @staticmethod
    def _category(label):
        normalized = str(label or "").strip().casefold()
        if normalized == "person":
            return "person"
        if normalized == "chair":
            return "chair"
        if normalized in VEHICLE_LABELS:
            return "vehicle"
        return None

    @staticmethod
    def _majority_position(positions, current):
        counts = {
            position: positions.count(position)
            for position in ("left", "center", "right")
        }
        highest = max(counts.values())
        winners = {position for position, count in counts.items() if count == highest}
        return current if current in winners else next(
            position for position in ("center", "left", "right") if position in winners
        )

    @staticmethod
    def _as_utc(value):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
