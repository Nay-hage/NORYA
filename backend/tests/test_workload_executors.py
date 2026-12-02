import asyncio
import threading
import unittest

from backend.app.services.workload_executors import BoundedWorkloadExecutor


class WorkloadExecutorTests(unittest.IsolatedAsyncioTestCase):
    async def test_saturation_is_bounded_and_event_loop_remains_responsive(self):
        executor = BoundedWorkloadExecutor(
            "test",
            max_workers=1,
            max_in_flight=1,
        )
        release = threading.Event()
        started = threading.Event()

        def blocking_operation():
            started.set()
            release.wait(timeout=2)
            return "done"

        try:
            first = asyncio.create_task(executor.run(blocking_operation))
            await asyncio.to_thread(started.wait, 1)
            second = asyncio.create_task(executor.run(lambda: "second"))
            await asyncio.sleep(0.01)

            snapshot = executor.snapshot()
            self.assertEqual(snapshot["active"], 1)
            self.assertEqual(snapshot["in_flight"], 1)
            self.assertEqual(snapshot["waiting"], 1)

            loop_progress = False

            async def ticker():
                nonlocal loop_progress
                await asyncio.sleep(0.01)
                loop_progress = True

            await asyncio.wait_for(ticker(), timeout=0.1)
            self.assertTrue(loop_progress)

            release.set()
            self.assertEqual(await first, "done")
            self.assertEqual(await second, "second")
            self.assertEqual(executor.snapshot()["in_flight"], 0)
        finally:
            release.set()
            executor.shutdown()

    async def test_separate_pools_do_not_share_queue_capacity(self):
        blocked = BoundedWorkloadExecutor(
            "blocked",
            max_workers=1,
            max_in_flight=1,
        )
        independent = BoundedWorkloadExecutor(
            "independent",
            max_workers=1,
            max_in_flight=1,
        )
        release = threading.Event()
        started = threading.Event()

        def blocking_operation():
            started.set()
            release.wait(timeout=2)

        try:
            task = asyncio.create_task(blocked.run(blocking_operation))
            await asyncio.to_thread(started.wait, 1)
            result = await asyncio.wait_for(
                independent.run(lambda: "available"),
                timeout=0.1,
            )
            self.assertEqual(result, "available")
            release.set()
            await task
        finally:
            release.set()
            blocked.shutdown()
            independent.shutdown()

    async def test_clean_shutdown_allows_a_new_application_lifespan(self):
        executor = BoundedWorkloadExecutor(
            "restartable",
            max_workers=1,
            max_in_flight=1,
        )
        try:
            self.assertEqual(await executor.run(lambda: "first"), "first")
            executor.shutdown()
            self.assertEqual(await executor.run(lambda: "second"), "second")
            self.assertEqual(executor.snapshot()["completed"], 2)
        finally:
            executor.shutdown()


if __name__ == "__main__":
    unittest.main()
