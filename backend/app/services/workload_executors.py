"""Bounded execution pools for latency-sensitive NORYA workloads.

These pools isolate executor queues and concurrency. They do not provide
physical CPU, memory, or accelerator isolation; the workloads still share the
same host process and hardware.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from backend.app.core.config import (
    LIVE_AI_EXECUTOR_WORKERS,
    LIVE_EMBEDDING_EXECUTOR_WORKERS,
    LIVE_HISTORICAL_EXECUTOR_WORKERS,
    LIVE_SNAPSHOT_EXECUTOR_WORKERS,
)


class BoundedWorkloadExecutor:
    def __init__(self, name, *, max_workers, max_in_flight=None):
        if max_workers <= 0:
            raise ValueError("Executor worker count must be positive")
        self.name = str(name)
        self.max_workers = int(max_workers)
        self.max_in_flight = int(max_in_flight or max_workers * 2)
        if self.max_in_flight < self.max_workers:
            raise ValueError("Executor in-flight limit cannot be below workers")
        self._executor = self._new_executor()
        self._semaphore = asyncio.Semaphore(self.max_in_flight)
        self._lock = Lock()
        self._active = 0
        self._in_flight = 0
        self._waiting = 0
        self._completed = 0
        self._closed = False

    def _new_executor(self):
        return ThreadPoolExecutor(
            max_workers=self.max_workers,
            thread_name_prefix=f"norya-{self.name}",
        )

    def _executor_for_run(self):
        with self._lock:
            # Test clients and development reloads can start a new application
            # lifespan in the same interpreter after a clean shutdown.
            if self._closed:
                self._executor = self._new_executor()
                self._closed = False
            return self._executor

    async def run(self, operation, /, *args, **kwargs):
        executor = self._executor_for_run()
        with self._lock:
            self._waiting += 1
        try:
            await self._semaphore.acquire()
        finally:
            with self._lock:
                self._waiting -= 1
        with self._lock:
            self._in_flight += 1

        loop = asyncio.get_running_loop()

        def invoke():
            with self._lock:
                self._active += 1
            try:
                return operation(*args, **kwargs)
            finally:
                with self._lock:
                    self._active -= 1

        future = loop.run_in_executor(executor, invoke)

        async def finish():
            try:
                return await future
            finally:
                with self._lock:
                    self._in_flight -= 1
                    self._completed += 1
                self._semaphore.release()

        worker = asyncio.create_task(finish())
        try:
            return await asyncio.shield(worker)
        except asyncio.CancelledError:
            # A running native/model operation cannot be force-cancelled safely.
            # Keep its bounded slot until it actually exits.
            worker.add_done_callback(self._consume_background_result)
            raise

    @staticmethod
    def _consume_background_result(task):
        try:
            task.result()
        except (asyncio.CancelledError, Exception):
            pass

    def snapshot(self):
        with self._lock:
            return {
                "name": self.name,
                "max_workers": self.max_workers,
                "max_in_flight": self.max_in_flight,
                "active": self._active,
                "in_flight": self._in_flight,
                "waiting": self._waiting,
                "completed": self._completed,
            }

    def shutdown(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            executor = self._executor
        executor.shutdown(wait=True, cancel_futures=False)


snapshot_executor = BoundedWorkloadExecutor(
    "snapshot",
    max_workers=LIVE_SNAPSHOT_EXECUTOR_WORKERS,
)
historical_executor = BoundedWorkloadExecutor(
    "historical",
    max_workers=LIVE_HISTORICAL_EXECUTOR_WORKERS,
)
embedding_executor = BoundedWorkloadExecutor(
    "embedding",
    max_workers=LIVE_EMBEDDING_EXECUTOR_WORKERS,
)
ai_executor = BoundedWorkloadExecutor(
    "ai",
    max_workers=LIVE_AI_EXECUTOR_WORKERS,
)


def executor_diagnostics():
    return {
        executor.name: executor.snapshot()
        for executor in (
            snapshot_executor,
            historical_executor,
            embedding_executor,
            ai_executor,
        )
    }


def shutdown_workload_executors():
    for executor in (
        snapshot_executor,
        historical_executor,
        embedding_executor,
        ai_executor,
    ):
        executor.shutdown()
