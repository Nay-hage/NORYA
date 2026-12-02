"""Persistent, privacy-safe application spending gates for cloud vision."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Lock
from uuid import uuid4

from sqlalchemy import select

from backend.app.core.config import (
    OPENAI_VISION_DAILY_REQUEST_LIMIT,
    OPENAI_VISION_DAILY_SPEND_MICROUSD,
    OPENAI_VISION_INPUT_MICROUSD_PER_MILLION,
    OPENAI_VISION_MONTHLY_REQUEST_LIMIT,
    OPENAI_VISION_MONTHLY_SPEND_MICROUSD,
    OPENAI_VISION_OUTPUT_MICROUSD_PER_MILLION,
    OPENAI_VISION_RESERVATION_MICROUSD,
    OPENAI_VISION_RESERVATION_TTL_SECONDS,
)
from backend.app.database.models import CloudVisionUsage, PrivacySettings
from backend.app.database.session import session_scope


class CloudVisionBudgetExceeded(RuntimeError):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class CloudVisionReservation:
    reservation_id: str
    reserved_microusd: int


def estimated_cost_microusd(input_tokens, output_tokens):
    if input_tokens is None or output_tokens is None:
        return None
    if input_tokens < 0 or output_tokens < 0:
        return None
    numerator = (
        input_tokens * OPENAI_VISION_INPUT_MICROUSD_PER_MILLION
        + output_tokens * OPENAI_VISION_OUTPUT_MICROUSD_PER_MILLION
    )
    return int(math.ceil(numerator / 1_000_000))


class CloudVisionBudget:
    """Single-process admission with PostgreSQL-backed restart persistence."""

    def __init__(
        self,
        *,
        daily_request_limit=OPENAI_VISION_DAILY_REQUEST_LIMIT,
        monthly_request_limit=OPENAI_VISION_MONTHLY_REQUEST_LIMIT,
        daily_spend_microusd=OPENAI_VISION_DAILY_SPEND_MICROUSD,
        monthly_spend_microusd=OPENAI_VISION_MONTHLY_SPEND_MICROUSD,
        reservation_microusd=OPENAI_VISION_RESERVATION_MICROUSD,
        reservation_ttl_seconds=OPENAI_VISION_RESERVATION_TTL_SECONDS,
        now=lambda: datetime.now(UTC),
        session_factory=session_scope,
    ):
        self.daily_request_limit = daily_request_limit
        self.monthly_request_limit = monthly_request_limit
        self.daily_spend_microusd = daily_spend_microusd
        self.monthly_spend_microusd = monthly_spend_microusd
        self.reservation_microusd = reservation_microusd
        self.reservation_ttl_seconds = reservation_ttl_seconds
        self._now = now
        self._session_factory = session_factory
        self._lock = Lock()

    @staticmethod
    def _committed_cost(entry):
        if entry.status == "reserved":
            return entry.reserved_microusd
        if entry.status == "success":
            return entry.actual_microusd or 0
        return 0

    def reserve(self, model_identifier):
        now = self._now().astimezone(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = day_start.replace(day=1)
        stale_before = now - timedelta(seconds=self.reservation_ttl_seconds)
        with self._lock, self._session_factory() as session:
            # Locking the singleton privacy row serializes admission across
            # application threads. NORYA remains a documented single-worker app.
            settings = session.get(PrivacySettings, 1, with_for_update=True)
            if settings is None:
                settings = PrivacySettings(id=1)
                session.add(settings)
                session.flush()

            entries = list(
                session.scalars(
                    select(CloudVisionUsage).where(
                        CloudVisionUsage.created_at >= month_start
                    )
                )
            )
            for entry in entries:
                if entry.status == "reserved" and entry.created_at < stale_before:
                    entry.status = "failure"
                    entry.actual_microusd = 0
                    entry.updated_at = now

            month_entries = entries
            day_entries = [
                entry for entry in entries if entry.created_at >= day_start
            ]
            if len(day_entries) >= self.daily_request_limit:
                raise CloudVisionBudgetExceeded("daily_request_limit")
            if len(month_entries) >= self.monthly_request_limit:
                raise CloudVisionBudgetExceeded("monthly_request_limit")
            day_cost = sum(self._committed_cost(entry) for entry in day_entries)
            month_cost = sum(
                self._committed_cost(entry) for entry in month_entries
            )
            if day_cost + self.reservation_microusd > self.daily_spend_microusd:
                raise CloudVisionBudgetExceeded("daily_spend_limit")
            if (
                month_cost + self.reservation_microusd
                > self.monthly_spend_microusd
            ):
                raise CloudVisionBudgetExceeded("monthly_spend_limit")

            reservation_id = str(uuid4())
            session.add(
                CloudVisionUsage(
                    reservation_id=reservation_id,
                    provider="openai",
                    model_identifier=model_identifier,
                    status="reserved",
                    reserved_microusd=self.reservation_microusd,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.flush()
            return CloudVisionReservation(
                reservation_id=reservation_id,
                reserved_microusd=self.reservation_microusd,
            )

    def complete(self, reservation, *, input_tokens, output_tokens):
        actual = estimated_cost_microusd(input_tokens, output_tokens)
        # Missing usage is conservatively charged at the full reservation.
        charged = reservation.reserved_microusd if actual is None else actual
        now = self._now().astimezone(UTC)
        with self._lock, self._session_factory() as session:
            entry = session.get(
                CloudVisionUsage,
                reservation.reservation_id,
                with_for_update=True,
            )
            if entry is None or entry.status != "reserved":
                raise RuntimeError("Cloud vision reservation is unavailable")
            entry.status = "success"
            entry.actual_microusd = charged
            entry.input_tokens = input_tokens
            entry.output_tokens = output_tokens
            entry.updated_at = now
            session.flush()
        return charged

    def fail(self, reservation):
        now = self._now().astimezone(UTC)
        with self._lock, self._session_factory() as session:
            entry = session.get(
                CloudVisionUsage,
                reservation.reservation_id,
                with_for_update=True,
            )
            if entry is not None and entry.status == "reserved":
                entry.status = "failure"
                entry.actual_microusd = 0
                entry.updated_at = now
                session.flush()


cloud_vision_budget = CloudVisionBudget()
