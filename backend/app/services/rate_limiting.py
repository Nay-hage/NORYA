import asyncio
import math
from collections import OrderedDict, deque
from dataclasses import dataclass
from time import monotonic

from backend.app.core.config import SECURITY_RATE_LIMIT_MAX_IDENTITIES


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int = 0


class BoundedRateLimiter:
    """Single-process sliding-window limiter with bounded identity state."""

    def __init__(self, *, max_identities=SECURITY_RATE_LIMIT_MAX_IDENTITIES, clock=None):
        self._max_identities = max_identities
        self._clock = clock or monotonic
        self._buckets = OrderedDict()
        self._lock = asyncio.Lock()

    async def check(self, bucket, identity, *, limit, window_seconds):
        now = self._clock()
        key = (bucket, identity)
        async with self._lock:
            entries = self._buckets.get(key)
            if entries is None:
                while len(self._buckets) >= self._max_identities:
                    self._buckets.popitem(last=False)
                entries = deque()
                self._buckets[key] = entries
            else:
                self._buckets.move_to_end(key)

            boundary = now - window_seconds
            while entries and entries[0] <= boundary:
                entries.popleft()
            if len(entries) >= limit:
                retry_after = max(
                    1,
                    math.ceil(window_seconds - (now - entries[0])),
                )
                return RateLimitDecision(False, retry_after)
            entries.append(now)
            return RateLimitDecision(True)

    async def clear(self):
        async with self._lock:
            self._buckets.clear()


security_rate_limiter = BoundedRateLimiter()


def get_security_rate_limiter():
    return security_rate_limiter
