import json
import logging
import re
import time
import unicodedata
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from difflib import SequenceMatcher
from hashlib import sha256
from threading import Lock, RLock

import numpy as np

from backend.app.core.config import (
    FRAME_DUPLICATE_MAX_AGE_SECONDS,
    FRAME_DUPLICATE_HARD_REFRESH_SECONDS,
    FRAME_OBJECT_MAX_AREA_RATIO,
    FRAME_OBJECT_MIN_AREA_RATIO,
    FRAME_OBJECT_MIN_CONFIDENCE,
    FRAME_OCR_CONFIDENCE_IMPROVEMENT,
    FRAME_OCR_IMPROVEMENT_SIMILARITY,
    FRAME_OCR_MIN_CONFIDENCE,
    FRAME_OCR_SIMILARITY_THRESHOLD,
    FRAME_OCR_STRONG_CHANGE_CONFIDENCE,
    FRAME_PHASH_DISTANCE_THRESHOLD,
    FRAME_SCENE_HISTORY_MAX_AGE_SECONDS,
    FRAME_SCENE_HISTORY_SIZE,
    FRAME_SHARPNESS_IMPROVEMENT_MINIMUM,
    FRAME_SHARPNESS_IMPROVEMENT_RATIO,
    FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE,
)
from backend.app.services.image_quality import perceptual_hash_distance

arabic_diacritics = re.compile(
    "[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]"
)
word_pattern = re.compile(r"[^\W_]+", re.UNICODE)
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FrameObservation:
    checksum: str
    perceptual_hash: np.ndarray
    sharpness: float
    object_labels: frozenset[str]
    recognized_text: str | None
    ocr_confidence: float | None
    image_width: int
    image_height: int
    observed_at: float


@dataclass(frozen=True)
class FrameSelectionDecision:
    accepted: bool
    reason: str
    hash_distance: int | None = None


def normalize_ocr_text(value):
    if not value:
        return ""

    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = arabic_diacritics.sub("", normalized).replace("ـ", "")
    tokens = word_pattern.findall(normalized)
    alphabetic = [
        token
        for token in tokens
        if any(character.isalpha() for character in token)
    ]
    return " ".join(sorted(alphabetic or tokens))


def ocr_text_similarity(left, right):
    normalized_left = normalize_ocr_text(left)
    normalized_right = normalize_ocr_text(right)

    if not normalized_left and not normalized_right:
        return 1.0

    if not normalized_left or not normalized_right:
        return 0.0

    return SequenceMatcher(None, normalized_left, normalized_right).ratio()


def ocr_script(value):
    normalized = normalize_ocr_text(value)
    has_arabic = any("\u0600" <= character <= "\u06ff" for character in normalized)
    has_other_letters = any(
        character.isalpha() and not ("\u0600" <= character <= "\u06ff")
        for character in normalized
    )

    if has_arabic and has_other_letters:
        return "mixed"

    if has_arabic:
        return "arabic"

    if has_other_letters:
        return "latin"

    return "other"


def reliable_object_labels(detections, image_width, image_height):
    image_area = max(int(image_width) * int(image_height), 1)
    labels = set()

    for detection in detections:
        confidence = float(detection.get("confidence") or 0.0)
        width = max(
            float(detection.get("bbox_x_max") or 0.0)
            - float(detection.get("bbox_x_min") or 0.0),
            0.0,
        )
        height = max(
            float(detection.get("bbox_y_max") or 0.0)
            - float(detection.get("bbox_y_min") or 0.0),
            0.0,
        )
        area_ratio = width * height / image_area
        label = str(detection.get("label") or "").strip().casefold()

        if (
            label
            and confidence >= FRAME_OBJECT_MIN_CONFIDENCE
            and FRAME_OBJECT_MIN_AREA_RATIO
            <= area_ratio
            <= FRAME_OBJECT_MAX_AREA_RATIO
        ):
            labels.add(label)

    return frozenset(labels)


class FrameSelectionService:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._states = {}
        self._locks = {}
        self._guard = Lock()

    @contextmanager
    def locked(self, context_key):
        key = str(context_key)

        with self._guard:
            context_lock = self._locks.setdefault(key, RLock())

        with context_lock:
            yield

    def observation(
        self,
        checksum,
        image_hash,
        sharpness,
        object_detections,
        recognized_text,
        ocr_confidence,
        image_width,
        image_height,
    ):
        return FrameObservation(
            checksum=checksum,
            perceptual_hash=image_hash.copy(),
            sharpness=float(sharpness),
            object_labels=reliable_object_labels(
                object_detections,
                image_width,
                image_height,
            ),
            recognized_text=recognized_text,
            ocr_confidence=(
                float(ocr_confidence)
                if ocr_confidence is not None
                else None
            ),
            image_width=int(image_width),
            image_height=int(image_height),
            observed_at=float(self._clock()),
        )

    def is_exact_duplicate(self, context_key, checksum):
        history = self._states.get(str(context_key))
        if not history:
            return False

        previous = history[-1]
        if self._hard_refresh_due(previous):
            return False

        duplicate = any(
            observation.checksum == checksum
            for observation in self._recent_history(
                history,
                float(self._clock()),
            )
        )
        if duplicate:
            self._log_decision(
                context_key,
                FrameSelectionDecision(False, "exact_duplicate", 0),
                previous,
                len(history),
            )
        return duplicate

    def evaluate(self, context_key, candidate):
        history = self._states.get(str(context_key))

        if not history:
            return self._decision(
                context_key,
                candidate,
                True,
                "first_observation",
                history_size=0,
            )

        previous = history[-1]

        recent_history = self._recent_history(history, candidate.observed_at)
        if not recent_history:
            # The configurable hard refresh deadline may intentionally exceed
            # the rolling comparison window. Keep the last accepted scene as
            # the bounded reference until that deadline is reached.
            recent_history = [previous]

        previous_hash_distance = perceptual_hash_distance(
            previous.perceptual_hash,
            candidate.perceptual_hash,
        )
        if self._hard_refresh_due(previous):
            return self._decision(
                context_key,
                candidate,
                True,
                "temporal_refresh",
                previous_hash_distance,
                len(recent_history),
            )

        if (
            self._refresh_due(previous)
            and previous_hash_distance
            > FRAME_TEMPORAL_REFRESH_SIMILARITY_DISTANCE
        ):
            hash_distance = perceptual_hash_distance(
                previous.perceptual_hash,
                candidate.perceptual_hash,
            )
            return self._decision(
                context_key,
                candidate,
                True,
                "temporal_refresh",
                hash_distance,
                len(recent_history),
            )

        hash_distances = [
            perceptual_hash_distance(
                observation.perceptual_hash,
                candidate.perceptual_hash,
            )
            for observation in recent_history
        ]
        hash_distance = min(hash_distances)

        if hash_distance > FRAME_PHASH_DISTANCE_THRESHOLD:
            return self._decision(
                context_key,
                candidate,
                True,
                "visual_change",
                hash_distance,
                len(recent_history),
            )

        known_objects = frozenset().union(
            *(observation.object_labels for observation in recent_history)
        )
        if candidate.object_labels - known_objects:
            return self._decision(
                context_key,
                candidate,
                True,
                "new_object",
                hash_distance,
                len(recent_history),
            )

        if self._has_meaningful_ocr_change(recent_history, candidate):
            return self._decision(
                context_key,
                candidate,
                True,
                "ocr_change",
                hash_distance,
                len(recent_history),
            )

        if self._is_meaningfully_sharper(recent_history, candidate):
            return self._decision(
                context_key,
                candidate,
                True,
                "sharper_observation",
                hash_distance,
                len(recent_history),
            )

        return self._decision(
            context_key,
            candidate,
            False,
            "duplicate",
            hash_distance,
            len(recent_history),
        )

    def remember(self, context_key, observation):
        key = str(context_key)
        history = self._states.get(key)
        if history is None:
            history = deque(maxlen=FRAME_SCENE_HISTORY_SIZE)
            self._states[key] = history
        cutoff = (
            observation.observed_at - FRAME_SCENE_HISTORY_MAX_AGE_SECONDS
        )
        while history and history[0].observed_at < cutoff:
            history.popleft()
        history.append(observation)

    def history_size(self, context_key):
        history = self._states.get(str(context_key))
        return len(history) if history is not None else 0

    def clear(self, context_key):
        key = str(context_key)

        with self._guard:
            self._states.pop(key, None)
            self._locks.pop(key, None)

    def _refresh_due(self, previous):
        return (
            float(self._clock()) - previous.observed_at
            >= FRAME_DUPLICATE_MAX_AGE_SECONDS
        )

    def _hard_refresh_due(self, previous):
        return (
            float(self._clock()) - previous.observed_at
            >= FRAME_DUPLICATE_HARD_REFRESH_SECONDS
        )

    @staticmethod
    def _is_meaningfully_sharper(history, candidate):
        comparable = [
            observation
            for observation in history
            if observation.image_width == candidate.image_width
            and observation.image_height == candidate.image_height
            and perceptual_hash_distance(
                observation.perceptual_hash,
                candidate.perceptual_hash,
            )
            <= FRAME_PHASH_DISTANCE_THRESHOLD
        ]
        if not comparable:
            return False

        best_sharpness = max(
            observation.sharpness for observation in comparable
        )
        improvement = candidate.sharpness - best_sharpness
        return (
            improvement >= FRAME_SHARPNESS_IMPROVEMENT_MINIMUM
            and candidate.sharpness
            >= best_sharpness * FRAME_SHARPNESS_IMPROVEMENT_RATIO
        )

    @staticmethod
    def _has_meaningful_ocr_change(history, candidate):
        current_text = normalize_ocr_text(candidate.recognized_text)

        if not current_text:
            return False

        current_confidence = candidate.ocr_confidence or 0.0

        if current_confidence < FRAME_OCR_MIN_CONFIDENCE:
            return False

        reliable_history = [
            observation
            for observation in history
            if normalize_ocr_text(observation.recognized_text)
            and (observation.ocr_confidence or 0.0)
            >= FRAME_OCR_MIN_CONFIDENCE
        ]
        if not reliable_history:
            return True

        current_script = ocr_script(candidate.recognized_text)
        same_script = [
            observation
            for observation in reliable_history
            if ocr_script(observation.recognized_text) == current_script
        ]
        if not same_script:
            return True

        similarities = [
            (
                ocr_text_similarity(
                    observation.recognized_text,
                    candidate.recognized_text,
                ),
                observation,
            )
            for observation in same_script
        ]
        best_similarity = max(similarity for similarity, _ in similarities)

        if (
            best_similarity < FRAME_OCR_SIMILARITY_THRESHOLD
            and current_confidence >= FRAME_OCR_STRONG_CHANGE_CONFIDENCE
        ):
            return True

        matching_confidences = [
            observation.ocr_confidence or 0.0
            for similarity, observation in similarities
            if similarity >= FRAME_OCR_IMPROVEMENT_SIMILARITY
        ]
        if not matching_confidences:
            return False

        return (
            current_confidence - max(matching_confidences)
            >= FRAME_OCR_CONFIDENCE_IMPROVEMENT
        )

    @staticmethod
    def _recent_history(history, observed_at=None):
        if not history:
            return []
        now = history[-1].observed_at if observed_at is None else observed_at
        cutoff = now - FRAME_SCENE_HISTORY_MAX_AGE_SECONDS
        return [
            observation
            for observation in history
            if observation.observed_at >= cutoff
        ]

    def _decision(
        self,
        context_key,
        candidate,
        accepted,
        reason,
        hash_distance=None,
        history_size=0,
    ):
        decision = FrameSelectionDecision(
            accepted,
            reason,
            hash_distance,
        )
        self._log_decision(
            context_key,
            decision,
            candidate,
            history_size,
        )
        return decision

    @staticmethod
    def _log_decision(context_key, decision, candidate, history_size):
        context_fingerprint = sha256(
            str(context_key).encode("utf-8")
        ).hexdigest()[:12]
        payload = {
            "accepted": decision.accepted,
            "context": context_fingerprint,
            "dimensions": [candidate.image_width, candidate.image_height],
            "hash_distance": decision.hash_distance,
            "history_size": history_size,
            "ocr_reliable": bool(
                normalize_ocr_text(candidate.recognized_text)
                and (candidate.ocr_confidence or 0.0)
                >= FRAME_OCR_MIN_CONFIDENCE
            ),
            "reason": decision.reason,
            "reliable_object_count": len(candidate.object_labels),
            "sharpness": round(candidate.sharpness, 2),
        }
        logger.info(
            "frame_selection_decision %s",
            json.dumps(payload, sort_keys=True, separators=(",", ":")),
        )


frame_selector = FrameSelectionService()
