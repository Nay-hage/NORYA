import unittest
from contextlib import contextmanager
from datetime import UTC, datetime

from backend.app.database.models import CloudVisionUsage, PrivacySettings
from backend.app.services.cloud_vision_usage import (
    CloudVisionBudget,
    CloudVisionBudgetExceeded,
    estimated_cost_microusd,
)


class MemorySession:
    def __init__(self):
        self.settings = PrivacySettings(id=1)
        self.entries = {}

    def get(self, model, identifier, **_):
        if model is PrivacySettings:
            return self.settings
        if model is CloudVisionUsage:
            return self.entries.get(identifier)
        return None

    def add(self, value):
        if isinstance(value, PrivacySettings):
            self.settings = value
        else:
            self.entries[value.reservation_id] = value

    def flush(self):
        return None

    def scalars(self, _query):
        return tuple(self.entries.values())


class MemorySessionFactory:
    def __init__(self):
        self.session = MemorySession()

    @contextmanager
    def __call__(self):
        yield self.session


class CloudVisionUsageTests(unittest.TestCase):
    def budget(self, **overrides):
        options = {
            "daily_request_limit": 3,
            "monthly_request_limit": 5,
            "daily_spend_microusd": 100_000,
            "monthly_spend_microusd": 200_000,
            "reservation_microusd": 50_000,
            "now": lambda: datetime(2026, 11, 30, 2, tzinfo=UTC),
            "session_factory": MemorySessionFactory(),
        }
        options.update(overrides)
        return CloudVisionBudget(**options)

    def test_cost_calculation_uses_configured_terra_rates(self):
        self.assertEqual(estimated_cost_microusd(1000, 100), 1500)
        self.assertIsNone(estimated_cost_microusd(None, 100))

    def test_reservation_is_conservative_then_settles_actual_usage(self):
        budget = self.budget()
        reservation = budget.reserve("gpt-6.1-terra")
        entry = budget._session_factory.session.entries[reservation.reservation_id]
        self.assertEqual(entry.status, "reserved")
        self.assertEqual(entry.reserved_microusd, 50_000)

        charged = budget.complete(
            reservation, input_tokens=1000, output_tokens=100
        )
        self.assertEqual(charged, 1500)
        self.assertEqual(entry.status, "success")
        self.assertEqual(entry.actual_microusd, 1500)

    def test_request_limit_blocks_before_new_reservation(self):
        budget = self.budget(daily_request_limit=1)
        budget.reserve("gpt-6.1-terra")
        with self.assertRaises(CloudVisionBudgetExceeded) as raised:
            budget.reserve("gpt-6.1-terra")
        self.assertEqual(raised.exception.reason, "daily_request_limit")

    def test_failure_releases_spending_commitment_but_counts_attempt(self):
        budget = self.budget()
        reservation = budget.reserve("gpt-6.1-terra")
        budget.fail(reservation)
        entry = budget._session_factory.session.entries[reservation.reservation_id]
        self.assertEqual(entry.status, "failure")
        self.assertEqual(entry.actual_microusd, 0)


if __name__ == "__main__":
    unittest.main()
