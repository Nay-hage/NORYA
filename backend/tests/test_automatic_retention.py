import asyncio
import threading
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock

from backend.app.services.automatic_retention import AutomaticRetentionService
from backend.app.services.visual_memory_lock import visual_memory_lock


NOW = datetime(2026, 11, 27, 1, 0, tzinfo=timezone.utc)


class AutomaticRetentionTests(unittest.IsolatedAsyncioTestCase):
    async def test_disabled_service_dry_runs_all_finite_policies(self):
        for days in (7, 30, 90):
            visual_preview = Mock(
                return_value={
                    "count": 2,
                    "frame_ids": [1, 2],
                    "missing_images": ["missing.jpg"],
                    "recoverable_bytes": 1024,
                }
            )
            qa_preview = Mock(return_value={"count": 3})
            visual_delete = Mock()
            qa_delete = Mock()
            service = AutomaticRetentionService(
                enabled=False,
                preferences_reader=lambda: {
                    "retention_days": days,
                    "qa_history_retention_days": days,
                },
                visual_previewer=visual_preview,
                visual_deleter=visual_delete,
                qa_previewer=qa_preview,
                qa_deleter=qa_delete,
            )

            report = await service.run_once(now=NOW)

            self.assertEqual(report["status"], "dry_run")
            self.assertEqual(report["visual"]["expired"], 2)
            self.assertEqual(report["visual"]["missing_files"], 1)
            self.assertEqual(report["qa_history"]["expired"], 3)
            visual_preview.assert_called_once_with(days, now=NOW)
            qa_preview.assert_called_once_with(days, now=NOW)
            visual_delete.assert_not_called()
            qa_delete.assert_not_called()

    async def test_indefinite_policies_never_preview_or_delete(self):
        visual_preview = Mock()
        qa_preview = Mock()
        visual_delete = Mock()
        qa_delete = Mock()
        service = AutomaticRetentionService(
            enabled=True,
            preferences_reader=lambda: {
                "retention_days": None,
                "qa_history_retention_days": None,
            },
            visual_previewer=visual_preview,
            visual_deleter=visual_delete,
            qa_previewer=qa_preview,
            qa_deleter=qa_delete,
        )

        report = await service.run_once(now=NOW)

        self.assertEqual(report["status"], "applied")
        visual_preview.assert_not_called()
        qa_preview.assert_not_called()
        visual_delete.assert_not_called()
        qa_delete.assert_not_called()

    async def test_enabled_service_applies_visual_and_qa_retention(self):
        visual_delete = Mock(
            return_value={"deleted": 2, "missing_images": ["missing.jpg"]}
        )
        qa_delete = Mock(return_value={"deleted": 1})
        service = AutomaticRetentionService(
            enabled=True,
            preferences_reader=lambda: {
                "retention_days": 30,
                "qa_history_retention_days": 7,
            },
            visual_previewer=lambda days, now: {
                "count": 2,
                "frame_ids": [10, 11],
                "missing_images": ["missing.jpg"],
                "recoverable_bytes": 2048,
            },
            visual_deleter=visual_delete,
            qa_previewer=lambda days, now: {"count": 1},
            qa_deleter=qa_delete,
        )

        report = await service.run_once(now=NOW)

        self.assertEqual(report["visual"]["removed"], 2)
        self.assertEqual(report["qa_history"]["removed"], 1)
        visual_delete.assert_called_once_with([10, 11], 2)
        qa_delete.assert_called_once_with(7, 1, now=NOW)

    async def test_failure_is_retryable_and_does_not_block_other_policy(self):
        visual_preview = Mock(side_effect=RuntimeError("temporary failure"))
        qa_delete = Mock(return_value={"deleted": 1})
        service = AutomaticRetentionService(
            enabled=True,
            preferences_reader=lambda: {
                "retention_days": 7,
                "qa_history_retention_days": 7,
            },
            visual_previewer=visual_preview,
            qa_previewer=lambda days, now: {"count": 1},
            qa_deleter=qa_delete,
        )

        with self.assertLogs(
            "backend.app.services.automatic_retention",
            level="ERROR",
        ):
            failed = await service.run_once(now=NOW)
        visual_preview.side_effect = None
        visual_preview.return_value = {
            "count": 0,
            "frame_ids": [],
            "missing_images": [],
            "recoverable_bytes": 0,
        }
        retried = await service.run_once(now=NOW)

        self.assertEqual(failed["failures"], 1)
        self.assertEqual(failed["qa_history"]["removed"], 1)
        self.assertEqual(retried["failures"], 0)

    async def test_repeated_execution_is_idempotent(self):
        state = {"ids": [21]}

        def preview(days, now):
            return {
                "count": len(state["ids"]),
                "frame_ids": list(state["ids"]),
                "missing_images": [],
                "recoverable_bytes": 20 if state["ids"] else 0,
            }

        def delete(ids, expected_count):
            self.assertEqual(expected_count, len(state["ids"]))
            state["ids"].clear()
            return {"deleted": len(ids)}

        service = AutomaticRetentionService(
            enabled=True,
            preferences_reader=lambda: {
                "retention_days": 7,
                "qa_history_retention_days": None,
            },
            visual_previewer=preview,
            visual_deleter=delete,
        )

        first = await service.run_once(now=NOW)
        second = await service.run_once(now=NOW)

        self.assertEqual(first["visual"]["removed"], 1)
        self.assertEqual(second["visual"]["expired"], 0)
        self.assertEqual(second["visual"]["removed"], 0)

    async def test_start_runs_immediately_then_periodically(self):
        preview = Mock(
            return_value={
                "count": 0,
                "frame_ids": [],
                "missing_images": [],
                "recoverable_bytes": 0,
            }
        )
        service = AutomaticRetentionService(
            enabled=False,
            interval_seconds=0.01,
            preferences_reader=lambda: {
                "retention_days": 7,
                "qa_history_retention_days": None,
            },
            visual_previewer=preview,
        )

        await service.start()
        await asyncio.sleep(0.025)
        await service.shutdown()

        self.assertGreaterEqual(preview.call_count, 2)

    async def test_overlapping_check_is_skipped(self):
        entered = threading.Event()
        release = threading.Event()

        def preferences():
            entered.set()
            release.wait(timeout=2)
            return {
                "retention_days": None,
                "qa_history_retention_days": None,
            }

        service = AutomaticRetentionService(
            enabled=False,
            preferences_reader=preferences,
        )
        first = asyncio.create_task(service.run_once(now=NOW))
        self.assertTrue(await asyncio.to_thread(entered.wait, 1))

        second = await service.run_once(now=NOW)
        release.set()
        await first

        self.assertEqual(second["status"], "skipped_overlap")

    async def test_shared_lock_coordinates_with_backup_restore_and_writes(self):
        entered = threading.Event()
        release = threading.Event()
        contender_acquired = threading.Event()

        def preview(days, now):
            entered.set()
            release.wait(timeout=2)
            return {
                "count": 0,
                "frame_ids": [],
                "missing_images": [],
                "recoverable_bytes": 0,
            }

        def contend_for_shared_lock():
            with visual_memory_lock:
                contender_acquired.set()

        service = AutomaticRetentionService(
            enabled=False,
            preferences_reader=lambda: {
                "retention_days": 7,
                "qa_history_retention_days": None,
            },
            visual_previewer=preview,
        )
        run = asyncio.create_task(service.run_once(now=NOW))
        self.assertTrue(await asyncio.to_thread(entered.wait, 1))
        contender = threading.Thread(target=contend_for_shared_lock)
        contender.start()
        self.assertFalse(contender_acquired.wait(timeout=0.05))

        release.set()
        await run
        contender.join(timeout=1)

        self.assertTrue(contender_acquired.is_set())


if __name__ == "__main__":
    unittest.main()
