"""Unit tests for per-agent sliding-window rate limiter."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.services.rate_limit_service import SlidingWindowRateLimiter


def test_sliding_window_rate_limiter():
    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    assert limiter.allow("agent-1") == (True, 1)
    assert limiter.allow("agent-1") == (True, 0)
    assert limiter.allow("agent-1") == (False, 0)
    assert limiter.allow("agent-2") == (True, 1)
