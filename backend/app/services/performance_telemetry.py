import json
import logging
from collections import deque
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from threading import Lock
from time import perf_counter

from backend.app.core.config import (
    PERFORMANCE_TELEMETRY_BUFFER_SIZE,
    PERFORMANCE_TELEMETRY_ENABLED,
    VISION_MODEL_NAME,
)


logger = logging.getLogger("norya.performance")


@dataclass(frozen=True)
class PerformanceEvent:
    request_type: str
    outcome: str
    total_ms: float
    queue_wait_ms: float | None
    evidence_image_count: int
    provider_name: str
    model_identifier: str
    input_tokens: int | None
    output_tokens: int | None
    estimated_cost_microusd: int | None
    stages_ms: dict[str, float] = field(default_factory=dict)


class PerformanceTrace:
    def __init__(self, telemetry, request_type, model_identifier, provider_name):
        self._telemetry = telemetry
        self._started = perf_counter()
        self._finished = False
        self.request_type = request_type
        self.provider_name = provider_name
        self.model_identifier = model_identifier
        self.queue_wait_ms = None
        self.evidence_image_count = 0
        self.input_tokens = None
        self.output_tokens = None
        self.estimated_cost_microusd = None
        self.stages_ms = {}

    @contextmanager
    def stage(self, name):
        started = perf_counter()
        try:
            yield
        finally:
            self.record_stage(name, (perf_counter() - started) * 1000.0)

    def record_stage(self, name, duration_ms):
        if duration_ms is None:
            return
        self.stages_ms[name] = round(float(duration_ms), 3)

    def apply_provider_metrics(self, metrics):
        if metrics is None:
            return
        self.model_identifier = metrics.model_identifier
        self.provider_name = metrics.provider_name
        self.input_tokens = metrics.input_tokens
        self.output_tokens = metrics.output_tokens
        self.estimated_cost_microusd = metrics.estimated_cost_microusd
        self.record_stage("provider_total", metrics.provider_total_ms)
        if metrics.provider_name == "ollama":
            self.record_stage("ollama_model_loading", metrics.model_loading_ms)
            self.record_stage("ollama_prompt_evaluation", metrics.prompt_evaluation_ms)
            self.record_stage("ollama_token_generation", metrics.token_generation_ms)

    def finish(self, outcome):
        if self._finished:
            return None
        self._finished = True
        event = PerformanceEvent(
            request_type=self.request_type,
            outcome=outcome,
            total_ms=round((perf_counter() - self._started) * 1000.0, 3),
            queue_wait_ms=(
                round(float(self.queue_wait_ms), 3)
                if self.queue_wait_ms is not None
                else None
            ),
            evidence_image_count=self.evidence_image_count,
            provider_name=self.provider_name,
            model_identifier=self.model_identifier,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            estimated_cost_microusd=self.estimated_cost_microusd,
            stages_ms=dict(self.stages_ms),
        )
        self._telemetry.record(event)
        return event


class PerformanceTelemetry:
    def __init__(
        self,
        *,
        enabled=PERFORMANCE_TELEMETRY_ENABLED,
        buffer_size=PERFORMANCE_TELEMETRY_BUFFER_SIZE,
    ):
        if buffer_size <= 0:
            raise ValueError("Telemetry buffer size must be positive")
        self.enabled = enabled
        self._events = deque(maxlen=buffer_size)
        self._lock = Lock()

    def start(
        self,
        request_type,
        *,
        model_identifier=VISION_MODEL_NAME,
        provider_name="ollama",
    ):
        if request_type not in {"historical", "live"}:
            raise ValueError("Unsupported request type")
        return PerformanceTrace(
            self, request_type, model_identifier, provider_name
        )

    def record(self, event):
        if not self.enabled:
            return
        with self._lock:
            self._events.append(event)
        logger.info(
            "norya_vision_performance %s",
            json.dumps(asdict(event), sort_keys=True, separators=(",", ":")),
        )

    def snapshot(self):
        with self._lock:
            return tuple(self._events)

    def clear(self):
        with self._lock:
            self._events.clear()


performance_telemetry = PerformanceTelemetry()
