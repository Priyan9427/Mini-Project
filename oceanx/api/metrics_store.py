"""
Lightweight application-level performance counters for the OceanX API.

Counters are module-level integers updated by middleware in main.py.  Under
CPython the GIL makes single-integer increments effectively atomic, so no
lock is needed for the hot path.  A threading.Lock is used only for the
atomic snapshot read in the metrics endpoint to avoid tearing across fields.

No external packages are required — this is intentionally dependency-free.
"""

import threading
import time

# ---------------------------------------------------------------------------
# Startup epoch — set once at import time so uptime is correct even when
# the metrics endpoint is called before the first health check.
# ---------------------------------------------------------------------------
_startup_epoch: float = time.monotonic()

# ---------------------------------------------------------------------------
# Request counters
# ---------------------------------------------------------------------------
_request_count: int = 0
_error_4xx: int = 0
_error_5xx: int = 0

# ---------------------------------------------------------------------------
# Cache counters
# ---------------------------------------------------------------------------
_cache_hits: int = 0
_cache_misses: int = 0

# Snapshot lock — held only during the read in the metrics endpoint.
_snapshot_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Increment helpers (called from middleware / cache wrappers)
# ---------------------------------------------------------------------------

def inc_request() -> None:
    """Increment the total request counter."""
    global _request_count
    _request_count += 1


def inc_4xx() -> None:
    """Increment the 4xx error counter."""
    global _error_4xx
    _error_4xx += 1


def inc_5xx() -> None:
    """Increment the 5xx error counter."""
    global _error_5xx
    _error_5xx += 1


def inc_cache_hit() -> None:
    """Increment the cache-hit counter."""
    global _cache_hits
    _cache_hits += 1


def inc_cache_miss() -> None:
    """Increment the cache-miss counter."""
    global _cache_misses
    _cache_misses += 1


# ---------------------------------------------------------------------------
# Atomic snapshot
# ---------------------------------------------------------------------------

def snapshot() -> dict:
    """
    Return an atomic snapshot of all counters.

    The lock prevents tearing when the values are read together so that
    the counter relationships remain self-consistent (e.g. 4xx + 5xx <= total).
    """
    from oceanx.api.cache import results_cache, power_cache, catalog_cache  # local import to avoid circular
    with _snapshot_lock:
        return {
            "request_count": _request_count,
            "error_count_4xx": _error_4xx,
            "error_count_5xx": _error_5xx,
            "cache_hits": _cache_hits,
            "cache_misses": _cache_misses,
            "cache_size_results": results_cache.size,
            "cache_size_power": power_cache.size,
            "cache_size_catalog": catalog_cache.size,
            "uptime_seconds": round(time.monotonic() - _startup_epoch, 1),
        }
