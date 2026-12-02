import asyncio
import threading
import time
import unittest

from backend.app.services.qwen_inference import (
    QwenInferenceBusy,
    QwenInferenceManager,
)


async def wait_until(predicate, timeout=1.0):
    deadline = asyncio.get_running_loop().time() + timeout
    while not predicate():
        if asyncio.get_running_loop().time() >= deadline:
            raise AssertionError("condition was not reached")
        await asyncio.sleep(0.005)


class QwenInferenceManagerTests(unittest.IsolatedAsyncioTestCase):
    async def test_global_limit_serializes_live_and_historical_work(self):
        manager = QwenInferenceManager(
            maximum_concurrent=1,
            maximum_waiters=2,
            queue_timeout_seconds=1,
        )
        lock = threading.Lock()
        active = 0
        maximum_active = 0

        def operation(value):
            nonlocal active, maximum_active
            with lock:
                active += 1
                maximum_active = max(maximum_active, active)
            time.sleep(0.03)
            with lock:
                active -= 1
            return value

        results = await asyncio.gather(
            manager.run(lambda: operation("historical")),
            manager.run(lambda: operation("live")),
            manager.run(lambda: operation("dashboard-via-ask")),
        )

        self.assertEqual(
            [result.value for result in results],
            ["historical", "live", "dashboard-via-ask"],
        )
        self.assertEqual(maximum_active, 1)
        state = await manager.state()
        self.assertEqual((state.active, state.waiting), (0, 0))

    async def test_waiting_queue_is_bounded(self):
        manager = QwenInferenceManager(
            maximum_concurrent=1,
            maximum_waiters=1,
            queue_timeout_seconds=1,
        )
        release = threading.Event()
        first = asyncio.create_task(manager.run(release.wait))
        await wait_until(lambda: manager._active == 1)
        second = asyncio.create_task(manager.run(lambda: "second"))
        await wait_until(lambda: manager._waiting == 1)

        with self.assertRaises(QwenInferenceBusy) as raised:
            await manager.run(lambda: "rejected")
        self.assertEqual(raised.exception.reason, "queue_full")

        release.set()
        await first
        self.assertEqual((await second).value, "second")

    async def test_queue_timeout_releases_waiter(self):
        manager = QwenInferenceManager(
            maximum_concurrent=1,
            maximum_waiters=1,
            queue_timeout_seconds=0.03,
        )
        release = threading.Event()
        first = asyncio.create_task(manager.run(release.wait))
        await wait_until(lambda: manager._active == 1)

        with self.assertRaises(QwenInferenceBusy) as raised:
            await manager.run(lambda: "never")
        self.assertEqual(raised.exception.reason, "queue_timeout")
        self.assertGreaterEqual(raised.exception.queue_wait_ms, 20)
        self.assertEqual((await manager.state()).waiting, 0)

        release.set()
        await first

    async def test_cancellation_while_waiting_removes_waiter(self):
        manager = QwenInferenceManager(
            maximum_concurrent=1,
            maximum_waiters=1,
            queue_timeout_seconds=1,
        )
        release = threading.Event()
        first = asyncio.create_task(manager.run(release.wait))
        await wait_until(lambda: manager._active == 1)
        waiting = asyncio.create_task(manager.run(lambda: "never"))
        await wait_until(lambda: manager._waiting == 1)

        waiting.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await waiting
        self.assertEqual((await manager.state()).waiting, 0)

        release.set()
        await first

    async def test_cancellation_during_inference_keeps_permit_until_thread_finishes(self):
        manager = QwenInferenceManager(
            maximum_concurrent=1,
            maximum_waiters=0,
            queue_timeout_seconds=0.05,
        )
        release = threading.Event()
        request = asyncio.create_task(manager.run(release.wait))
        await wait_until(lambda: manager._active == 1)

        request.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await request
        state = await manager.state()
        self.assertEqual(state.active, 1)
        self.assertEqual(state.draining_cancelled, 1)
        with self.assertRaises(QwenInferenceBusy):
            await manager.run(lambda: "must not start")

        release.set()
        await wait_until(lambda: manager._active == 0)
        self.assertEqual((await manager.state()).draining_cancelled, 0)

    async def test_provider_failure_releases_permit(self):
        manager = QwenInferenceManager(
            maximum_concurrent=1,
            maximum_waiters=0,
            queue_timeout_seconds=0.1,
        )

        def fail():
            raise RuntimeError("provider failed")

        with self.assertRaisesRegex(RuntimeError, "provider failed"):
            await manager.run(fail)
        self.assertEqual((await manager.state()).active, 0)
        self.assertEqual((await manager.run(lambda: "recovered")).value, "recovered")


if __name__ == "__main__":
    unittest.main()
