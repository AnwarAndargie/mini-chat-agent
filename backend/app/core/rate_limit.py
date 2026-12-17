"""
In-process sliding-window rate limiter.

State lives in this process: with several workers or replicas each one counts
separately, so the effective limit is per instance. Put a shared store (such as
Redis) behind the same interface when the API is scaled out.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Hashable


class SlidingWindowRateLimiter:
    def __init__(self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self.window = window_seconds
        self.clock = clock
        self._hits: dict[Hashable, deque[float]] = {}

    def acquire(self, key: Hashable) -> float | None:
        """Record a hit for key. Returns None if allowed, else the seconds until the next hit is allowed."""
        if self.limit <= 0:
            return None
        now = self.clock()
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return max(hits[0] + self.window - now, 0.0)
        hits.append(now)
        self._prune(now)
        return None

    def _prune(self, now: float) -> None:
        """Drop keys with no recent hits, so memory follows active users rather than all users ever seen."""
        if len(self._hits) < 1024:
            return
        stale = [key for key, hits in self._hits.items() if not hits or hits[-1] <= now - self.window]
        for key in stale:
            del self._hits[key]
