"""Per-agent sliding-window rate limiter service."""

import time
from collections import defaultdict, deque

from ..core.config import settings


class SlidingWindowRateLimiter:
    """In-memory per-agent sliding-window rate limiter."""

    def __init__(
        self,
        max_requests: int = settings.rate_limit_max_requests,
        window_seconds: int = settings.rate_limit_window_seconds,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, agent_id: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._buckets[agent_id]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False, 0
        bucket.append(now)
        return True, self.max_requests - len(bucket)


rate_limiter = SlidingWindowRateLimiter()
