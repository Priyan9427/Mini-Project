"""In-process request throttling for the OceanX API.

The limiter is intentionally dependency-free and per-process. It is a backstop
against accidental or abusive request storms, not a distributed quota system.
Deployments with multiple workers should also enforce limits at the reverse
proxy.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import os
import re
import threading
import time
from typing import Deque, Dict, Optional


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int
    remaining: int


class SlidingWindowRateLimiter:
    """Thread-safe sliding-window limiter keyed by client identity."""

    def __init__(self, max_requests: int, window_seconds: float = 60.0) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be >= 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be > 0")
        self.max_requests = int(max_requests)
        self.window_seconds = float(window_seconds)
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, now: Optional[float] = None) -> RateLimitDecision:
        current = time.monotonic() if now is None else float(now)
        cutoff = current - self.window_seconds
        with self._lock:
            bucket = self._hits.get(key)
            if bucket is not None:
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()
                if not bucket:
                    # All hits expired: evict the empty bucket to bound memory.
                    del self._hits[key]
                    bucket = None
            if bucket is None:
                bucket = deque()
                self._hits[key] = bucket
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(math.ceil(bucket[0] + self.window_seconds - current)))
                return RateLimitDecision(False, retry_after, 0)
            bucket.append(current)
            return RateLimitDecision(True, 0, self.max_requests - len(bucket))

    def sweep(self, now: Optional[float] = None) -> int:
        """Expire stale hits and remove empty buckets; return buckets removed.

        Only empty buckets are evicted; buckets with active hits within the
        window are left untouched so in-flight rate limits are never reset.
        """
        current = time.monotonic() if now is None else float(now)
        cutoff = current - self.window_seconds
        removed = 0
        with self._lock:
            for key in list(self._hits.keys()):
                bucket = self._hits[key]
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()
                if not bucket:
                    self._hits.pop(key, None)
                    removed += 1
        return removed

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_EXPENSIVE_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"^/api/v1/dataset/(coverage|grid-sample)$",
        r"^/api/v1/experiments$",
        r"^/api/v1/experiments/[^/]+/(replay|replay/jobs|export|report)$",
        r"^/api/v1/investigations$",
        r"^/api/v1/investigations/[^/]+/(replay|resume)$",
        r"^/api/v1/evidence/experiments$",
        r"^/api/v1/representations/generate$",
        r"^/api/v1/representations/transformations/[^/]+/replay$",
        r"^/api/v1/sources/(ingest/.+|compatibility/evaluate|experiment-plan)$",
    )
)


def is_expensive_request(method: str, path: str) -> bool:
    """Return True for operations that execute analysis, I/O, or exports."""
    normalized = path.rstrip("/") or "/"
    if method.upper() == "GET" and normalized.startswith("/api/v1/dataset/"):
        return any(pattern.match(normalized) for pattern in _EXPENSIVE_PATTERNS)
    if method.upper() not in ("POST", "PUT", "DELETE", "PATCH"):
        return False
    return any(pattern.match(normalized) for pattern in _EXPENSIVE_PATTERNS)


def _env_positive_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if value < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def build_default_limiters() -> tuple[SlidingWindowRateLimiter, SlidingWindowRateLimiter]:
    """Build general and expensive-operation limiters from environment settings."""
    general = SlidingWindowRateLimiter(
        _env_positive_int("OCEANX_RATE_LIMIT_PER_MINUTE", 600),
        window_seconds=60.0,
    )
    expensive = SlidingWindowRateLimiter(
        _env_positive_int("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", 30),
        window_seconds=60.0,
    )
    return general, expensive


def client_identity(host: Optional[str]) -> str:
    """Rate-limit identity based solely on the transport peer address.

    Client-supplied credentials (X-API-Key, Authorization Bearer) are never
    used as rate-limit bucket keys. At middleware time credentials are
    unvalidated, so an attacker can rotate arbitrary API keys or Bearer
    tokens to fabricate fresh buckets and bypass rate limits. Binding the
    bucket to the peer address makes rotation ineffective.
    """
    return "ip:" + (host or "unknown")
