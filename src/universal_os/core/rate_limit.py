"""Thread-safe in-memory sliding-window rate limiter with bounded key capacity."""
from collections import deque
from math import ceil
from threading import Lock
import time

from fastapi import Request


class SlidingWindowLimiter:
    """Bounded sliding-window rate limiter for authentication and sensitive endpoints."""

    def __init__(self, *, max_attempts: int = 15, window_seconds: int = 60, max_keys: int = 10000) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._lock = Lock()
        self._buckets: dict[str, deque[float]] = {}

    def check(self, key: str, *, now: float | None = None) -> tuple[bool, int]:
        """Record an attempt if permitted; returns (allowed, retry_after_seconds)."""
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                if len(self._buckets) >= self.max_keys:
                    self._prune_expired(cutoff)
                if len(self._buckets) >= self.max_keys:
                    oldest_key = next(iter(self._buckets))
                    del self._buckets[oldest_key]
                bucket = deque()
                self._buckets[key] = bucket
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_attempts:
                retry_after = max(1, ceil(bucket[0] + self.window_seconds - current))
                return False, retry_after
            bucket.append(current)
            return True, 0

    def _prune_expired(self, cutoff: float) -> None:
        stale = [key for key, values in self._buckets.items() if not values or values[-1] <= cutoff]
        for key in stale:
            del self._buckets[key]


def client_ip(request: Request) -> str:
    """Return the direct peer IP address without trusting unverified forwarding headers."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"
