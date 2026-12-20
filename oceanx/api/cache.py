"""Simple TTL cache for read-only API responses."""

import time
import threading
from typing import Any, Optional


class TTLCache:
    """Thread-safe in-memory cache with time-to-live expiry."""

    def __init__(self, default_ttl: int = 60):
        self._store: dict[str, tuple[Any, float]] = {}
        self._lock = threading.Lock()
        self.default_ttl = default_ttl

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            if key in self._store:
                value, expiry = self._store[key]
                if time.monotonic() < expiry:
                    # Lazy import avoids a circular dependency with metrics_store.
                    try:
                        from oceanx.api import metrics_store as _ms
                        _ms.inc_cache_hit()
                    except Exception:  # pragma: no cover
                        pass
                    return value
                del self._store[key]
        # Cache miss (key absent or expired).
        try:
            from oceanx.api import metrics_store as _ms
            _ms.inc_cache_miss()
        except Exception:  # pragma: no cover
            pass
        return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        ttl = ttl if ttl is not None else self.default_ttl
        with self._lock:
            self._store[key] = (value, time.monotonic() + ttl)

    def invalidate(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    @property
    def size(self) -> int:
        with self._lock:
            return len(self._store)

    def evict_expired(self) -> int:
        """Remove all expired entries and return the count removed."""
        now = time.monotonic()
        with self._lock:
            expired_keys = [k for k, (_, exp) in self._store.items() if now >= exp]
            for k in expired_keys:
                del self._store[k]
        return len(expired_keys)


# ---------------------------------------------------------------------------
# Module-level cache instances
# ---------------------------------------------------------------------------

# 5 minutes for completed experiment results (stable once an experiment finishes)
results_cache = TTLCache(default_ttl=300)

# 5 minutes for the power-summary endpoint (reads committed static JSON file)
power_cache = TTLCache(default_ttl=300)

# 60 seconds for the source adapter catalog (rarely changes)
catalog_cache = TTLCache(default_ttl=60)

# 10 seconds for health-adjacent responses
health_cache = TTLCache(default_ttl=10)
