import asyncio
from dataclasses import dataclass
from time import perf_counter

from backend.app.services.workload_executors import ai_executor

from backend.app.core.config import (
    VISION_INFERENCE_MAX_WAITERS,
    VISION_INFERENCE_QUEUE_TIMEOUT_SECONDS,
    VISION_MAX_CONCURRENT_INFERENCES,
)


BUSY_RESPONSES = {
    "en": "The vision service is busy. Please try again shortly.",
    "fr": "Le service de vision est occupé. Réessayez dans un instant.",
    "ar": "خدمة الرؤية مشغولة. يرجى المحاولة بعد قليل.",
}


class QwenInferenceBusy(RuntimeError):
    def __init__(self, reason, queue_wait_ms=0.0):
        super().__init__(reason)
        self.reason = reason
        self.queue_wait_ms = queue_wait_ms


@dataclass(frozen=True)
class QwenInferenceResult:
    value: object
    queue_wait_ms: float


@dataclass(frozen=True)
class QwenInferenceState:
    active: int
    waiting: int
    draining_cancelled: int
    maximum_concurrent: int
    maximum_waiters: int


class QwenInferenceManager:
    """Single-process admission control shared by all vision providers."""

    def __init__(
        self,
        *,
        maximum_concurrent=VISION_MAX_CONCURRENT_INFERENCES,
        maximum_waiters=VISION_INFERENCE_MAX_WAITERS,
        queue_timeout_seconds=VISION_INFERENCE_QUEUE_TIMEOUT_SECONDS,
    ):
        if maximum_concurrent <= 0:
            raise ValueError("maximum_concurrent must be positive")
        if maximum_waiters < 0:
            raise ValueError("maximum_waiters cannot be negative")
        if queue_timeout_seconds <= 0:
            raise ValueError("queue_timeout_seconds must be positive")
        self.maximum_concurrent = maximum_concurrent
        self.maximum_waiters = maximum_waiters
        self.queue_timeout_seconds = queue_timeout_seconds
        self._loop = None
        self._semaphore = None
        self._state_lock = None
        self._active = 0
        self._waiting = 0
        self._draining = set()

    def _ensure_loop(self):
        loop = asyncio.get_running_loop()
        if self._loop is loop:
            return
        if self._active or self._waiting or self._draining:
            raise RuntimeError(
                "Qwen inference manager cannot move event loops while active"
            )
        self._loop = loop
        self._semaphore = asyncio.Semaphore(self.maximum_concurrent)
        self._state_lock = asyncio.Lock()

    async def _register_waiter(self):
        async with self._state_lock:
            outstanding = self._active + self._waiting
            capacity = self.maximum_concurrent + self.maximum_waiters
            if outstanding >= capacity:
                raise QwenInferenceBusy("queue_full")
            self._waiting += 1

    async def _waiter_finished(self, *, acquired):
        async with self._state_lock:
            self._waiting -= 1
            if acquired:
                self._active += 1

    async def _release(self):
        async with self._state_lock:
            self._active -= 1
            if self._active < 0:
                raise RuntimeError("Qwen inference permit accounting underflow")
            self._semaphore.release()

    async def _drain_cancelled_worker(self, worker):
        try:
            await asyncio.shield(worker)
        except BaseException:
            pass
        finally:
            await self._release()

    def _track_drain(self, worker):
        drain = asyncio.create_task(self._drain_cancelled_worker(worker))
        self._draining.add(drain)
        drain.add_done_callback(self._draining.discard)

    async def run(self, operation):
        self._ensure_loop()
        waiting_started = perf_counter()
        await self._register_waiter()
        acquired = False
        try:
            try:
                await asyncio.wait_for(
                    self._semaphore.acquire(),
                    timeout=self.queue_timeout_seconds,
                )
                acquired = True
            except TimeoutError as error:
                raise QwenInferenceBusy(
                    "queue_timeout",
                    (perf_counter() - waiting_started) * 1000.0,
                ) from error
        finally:
            await self._waiter_finished(acquired=acquired)

        queue_wait_ms = (perf_counter() - waiting_started) * 1000.0
        worker = asyncio.create_task(ai_executor.run(operation))
        try:
            value = await asyncio.shield(worker)
        except asyncio.CancelledError:
            self._track_drain(worker)
            raise
        except BaseException:
            await self._release()
            raise
        else:
            await self._release()
            return QwenInferenceResult(value=value, queue_wait_ms=queue_wait_ms)

    async def state(self):
        self._ensure_loop()
        async with self._state_lock:
            return QwenInferenceState(
                active=self._active,
                waiting=self._waiting,
                draining_cancelled=len(self._draining),
                maximum_concurrent=self.maximum_concurrent,
                maximum_waiters=self.maximum_waiters,
            )

    async def shutdown(self):
        self._ensure_loop()
        drains = tuple(self._draining)
        if drains:
            await asyncio.gather(*drains, return_exceptions=True)


def localized_busy_response(language):
    return BUSY_RESPONSES.get(language, BUSY_RESPONSES["en"])


qwen_inference_manager = QwenInferenceManager()
