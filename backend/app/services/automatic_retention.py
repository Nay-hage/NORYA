import asyncio
import logging
from datetime import datetime, timezone
from time import monotonic

from backend.app.core.config import (
    AUTOMATIC_RETENTION_ENABLED,
    AUTOMATIC_RETENTION_INTERVAL_SECONDS,
)
from backend.app.database.privacy_repository import get_privacy_preferences
from backend.app.database.qa_history_repository import (
    apply_question_answer_retention,
    question_answer_retention_preview,
)
from backend.app.services.data_management import (
    delete_observations,
    retention_preview,
)
from backend.app.services.visual_memory_lock import visual_memory_lock


logger = logging.getLogger(__name__)
operational_logger = logging.getLogger("uvicorn.error")


class AutomaticRetentionService:
    """Runs serialized visual-memory and Q&A retention checks.

    The in-process lock prevents overlapping checks in this FastAPI process.
    The shared visual-memory lock coordinates cleanup with frame persistence,
    backup, and restore. Multi-process deployment would require a database-level
    scheduler lock; NORYA currently runs as one backend process.
    """

    def __init__(
        self,
        *,
        enabled=AUTOMATIC_RETENTION_ENABLED,
        interval_seconds=AUTOMATIC_RETENTION_INTERVAL_SECONDS,
        preferences_reader=get_privacy_preferences,
        visual_previewer=retention_preview,
        visual_deleter=delete_observations,
        qa_previewer=question_answer_retention_preview,
        qa_deleter=apply_question_answer_retention,
        clock=lambda: datetime.now(timezone.utc),
    ):
        if interval_seconds <= 0:
            raise ValueError("Automatic retention interval must be positive")
        self.enabled = enabled
        self.interval_seconds = interval_seconds
        self._preferences_reader = preferences_reader
        self._visual_previewer = visual_previewer
        self._visual_deleter = visual_deleter
        self._qa_previewer = qa_previewer
        self._qa_deleter = qa_deleter
        self._clock = clock
        self._run_lock = asyncio.Lock()
        self._stop_event = asyncio.Event()
        self._periodic_task = None
        self.last_report = None

    async def start(self):
        if self._periodic_task is not None and not self._periodic_task.done():
            return self.last_report

        self._stop_event = asyncio.Event()
        self.last_report = await self.run_once()
        self._periodic_task = asyncio.create_task(self._run_periodically())
        return self.last_report

    async def shutdown(self):
        if self._periodic_task is None:
            return
        self._stop_event.set()
        await self._periodic_task
        self._periodic_task = None

    async def run_once(self, *, apply=None, now=None):
        if self._run_lock.locked():
            return {
                "status": "skipped_overlap",
                "enabled": self.enabled,
                "failures": 0,
            }

        async with self._run_lock:
            effective_apply = self.enabled if apply is None else bool(apply)
            report = await asyncio.to_thread(
                self._run_sync,
                effective_apply,
                now or self._clock(),
            )
            self.last_report = report
            operational_logger.info(
                "Retention check completed at %s mode=%s: visual expired=%s removed=%s; "
                "Q&A expired=%s removed=%s; failures=%s; duration=%.3fs",
                report["executed_at"].isoformat(),
                report["status"],
                report["visual"]["expired"],
                report["visual"]["removed"],
                report["qa_history"]["expired"],
                report["qa_history"]["removed"],
                report["failures"],
                report["duration_seconds"],
            )
            return report

    def _run_sync(self, apply, now):
        started = monotonic()
        report = {
            "status": "applied" if apply else "dry_run",
            "enabled": self.enabled,
            "executed_at": now,
            "visual": self._empty_channel(),
            "qa_history": self._empty_channel(),
            "failures": 0,
        }

        with visual_memory_lock:
            try:
                preferences = self._preferences_reader()
            except Exception:
                report["visual"]["failed"] = True
                report["qa_history"]["failed"] = True
                report["failures"] = 2
                report["duration_seconds"] = monotonic() - started
                logger.exception("Automatic retention settings could not be read")
                return report
            self._process_visual(report, preferences, apply, now)
            self._process_qa_history(report, preferences, apply, now)

        report["duration_seconds"] = monotonic() - started
        return report

    @staticmethod
    def _empty_channel():
        return {
            "retention_days": None,
            "expired": 0,
            "removed": 0,
            "recoverable_bytes": 0,
            "missing_files": 0,
            "failed": False,
        }

    def _process_visual(self, report, preferences, apply, now):
        retention_days = preferences.get("retention_days")
        report["visual"]["retention_days"] = retention_days
        if retention_days is None:
            return
        try:
            preview = self._visual_previewer(retention_days, now=now)
            report["visual"].update(
                expired=preview["count"],
                recoverable_bytes=preview.get("recoverable_bytes", 0),
                missing_files=len(preview.get("missing_images", [])),
            )
            if apply and preview["count"]:
                result = self._visual_deleter(
                    preview["frame_ids"],
                    preview["count"],
                )
                report["visual"]["removed"] = result["deleted"]
        except Exception:
            report["visual"]["failed"] = True
            report["failures"] += 1
            logger.exception("Automatic visual-memory retention failed")

    def _process_qa_history(self, report, preferences, apply, now):
        retention_days = preferences.get("qa_history_retention_days")
        report["qa_history"]["retention_days"] = retention_days
        if retention_days is None:
            return
        try:
            preview = self._qa_previewer(retention_days, now=now)
            report["qa_history"]["expired"] = preview["count"]
            if apply and preview["count"]:
                result = self._qa_deleter(
                    retention_days,
                    preview["count"],
                    now=now,
                )
                report["qa_history"]["removed"] = result["deleted"]
        except Exception:
            report["qa_history"]["failed"] = True
            report["failures"] += 1
            logger.exception("Automatic Q&A retention failed")

    async def _run_periodically(self):
        while True:
            try:
                await asyncio.wait_for(
                    self._stop_event.wait(),
                    timeout=self.interval_seconds,
                )
                return
            except asyncio.TimeoutError:
                await self.run_once()


automatic_retention_service = AutomaticRetentionService()
