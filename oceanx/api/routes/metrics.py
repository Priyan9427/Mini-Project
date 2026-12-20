"""
Application performance metrics endpoint for the OceanX API.

Exposes ``GET /api/v1/metrics`` — a lightweight, unauthenticated endpoint
that returns in-process request counters and cache occupancy stats.  No
external packages are required; counters live in ``metrics_store.py`` and
are incremented by the metrics middleware registered in ``main.py``.

This is an observability convenience endpoint, not a Prometheus scrape target.
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel, Field

from oceanx.api import metrics_store

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])


class MetricsResponse(BaseModel):
    """Application performance counters — reset on process restart."""

    request_count: int = Field(..., description="Total HTTP requests handled since process start.")
    error_count_4xx: int = Field(..., description="HTTP 4xx responses since process start.")
    error_count_5xx: int = Field(..., description="HTTP 5xx responses since process start.")
    cache_hits: int = Field(..., description="Cache hits across all TTL caches since process start.")
    cache_misses: int = Field(..., description="Cache misses across all TTL caches since process start.")
    cache_size_results: int = Field(..., description="Current live entries in the results TTL cache.")
    cache_size_power: int = Field(..., description="Current live entries in the power TTL cache.")
    cache_size_catalog: int = Field(..., description="Current live entries in the catalog TTL cache.")
    uptime_seconds: float = Field(..., description="Seconds since the Python process started.")
    timestamp_utc: str = Field(..., description="UTC timestamp when this snapshot was taken (ISO-8601).")


@router.get(
    "/metrics",
    response_model=MetricsResponse,
    summary="Application performance counters",
    description=(
        "Returns lightweight in-process request and cache metrics. "
        "All counters reset when the server process restarts. "
        "This endpoint is unauthenticated and not rate-limited so monitoring "
        "agents cannot be locked out by a busy API. "
        "The ``cache_size_*`` fields report live (non-expired) entry counts; "
        "expired entries are evicted lazily on the next access."
    ),
    response_description="Request counters, error rates, cache hit/miss totals, cache sizes, and uptime.",
)
def get_metrics() -> MetricsResponse:
    """
    Return a point-in-time snapshot of application performance counters.

    Counters are incremented by HTTP middleware and cache wrapper calls.
    They are **cumulative** (not rate) values since process start.
    Use the ``uptime_seconds`` field to derive per-second rates.
    """
    data = metrics_store.snapshot()
    return MetricsResponse(
        **data,
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
    )
