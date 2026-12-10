"""Per-user sliding-window API rate limiting (SEC-API-01).

Env vars (all optional):
- ``RATE_LIMIT_SESSIONS_PER_MIN``: default 60
- ``RATE_LIMIT_MESSAGES_PER_MIN``: default 120
- ``RATE_LIMIT_ASSIST_PER_MIN``: default 60

The clock is injectable from code only (tests) and defaults to ``time.monotonic``.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass

MAX_RATE_LIMIT = 100_000


def _positive_int(env: Mapping[str, str], key: str, default: int) -> int:
    raw = (env.get(key) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{key} must be an integer") from None
    if value < 1 or value > MAX_RATE_LIMIT:
        raise ValueError(f"{key} must be between 1 and {MAX_RATE_LIMIT}")
    return value


@dataclass(frozen=True)
class RateLimitConfig:
    sessions_per_min: int = 60
    messages_per_min: int = 120
    assist_per_min: int = 60
    ml_per_min: int = 120
    window_s: float = 60.0
    clock: Callable[[], float] = time.monotonic

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> RateLimitConfig:
        return cls(
            sessions_per_min=_positive_int(env, "RATE_LIMIT_SESSIONS_PER_MIN", 60),
            messages_per_min=_positive_int(env, "RATE_LIMIT_MESSAGES_PER_MIN", 120),
            assist_per_min=_positive_int(env, "RATE_LIMIT_ASSIST_PER_MIN", 60),
            ml_per_min=_positive_int(env, "RATE_LIMIT_ML_PER_MIN", 120),
        )


class SlidingWindowLimiter:
    """Thread-safe per-(bucket, key) sliding-window limiter with bounded memory."""

    def __init__(
        self,
        window_s: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
        max_buckets: int = 10_000,
    ) -> None:
        if window_s <= 0:
            raise ValueError("window_s must be positive")
        if max_buckets < 1:
            raise ValueError("max_buckets must be >= 1")
        self._window_s = float(window_s)
        self._clock = clock
        self._max_buckets = max_buckets
        self._lock = threading.Lock()
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def allow(self, bucket: str, key: str, limit: int) -> tuple[bool, int]:
        """Record one request for ``(bucket, key)`` if under ``limit``.

        Returns ``(True, 0)`` when allowed, or ``(False, retry_after_s)`` (>= 1) when blocked.
        """
        if limit < 1:
            raise ValueError("limit must be >= 1")
        bk = (bucket, key)
        with self._lock:
            now = self._clock()
            cutoff = now - self._window_s
            q = self._buckets.get(bk)
            if q is None:
                if len(self._buckets) >= self._max_buckets:
                    self._prune(cutoff)
                q = deque()
                self._buckets[bk] = q
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, math.ceil((q[0] + self._window_s) - now))
                return False, retry_after
            q.append(now)
            return True, 0

    def _prune(self, cutoff: float) -> None:
        stale = [k for k, q in self._buckets.items() if not q or q[-1] <= cutoff]
        for k in stale:
            del self._buckets[k]
        if len(self._buckets) >= self._max_buckets:
            oldest = sorted(self._buckets.items(), key=lambda item: item[1][-1])
            for k, _ in oldest[: max(1, len(oldest) // 2)]:
                del self._buckets[k]
