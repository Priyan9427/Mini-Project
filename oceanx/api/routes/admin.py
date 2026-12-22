"""
Admin-only endpoints for system management.

All endpoints in this module require the ADMIN role.  They expose:
- Cache statistics and cache-clear operations.
- Cross-tenant experiment status summary.
- System runtime information (uptime, Python version, platform, DB size).
"""

import logging
import platform
import sqlite3
import sys
import time
from datetime import datetime, timezone
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from oceanx.api.cache import catalog_cache, health_cache, power_cache, results_cache
from oceanx.api import metrics_store
from oceanx.api.security.auth import Role, TenantContext, require_role
from oceanx.oceanx_engine.config.settings import get_db_path

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["Admin"])

# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------


class CacheInstanceStats(BaseModel):
    """Statistics for a single named cache instance."""

    name: str = Field(..., description="Cache instance name.")
    size: int = Field(..., description="Number of live (non-expired) entries currently held.")


class CacheStatsResponse(BaseModel):
    """Aggregate cache statistics across all named cache instances."""

    caches: list[CacheInstanceStats] = Field(
        ..., description="Per-instance entry counts."
    )
    total_entries: int = Field(..., description="Sum of live entries across all caches.")
    cache_hits: int = Field(..., description="Cumulative cache-hit counter since startup.")
    cache_misses: int = Field(..., description="Cumulative cache-miss counter since startup.")
    hit_rate_pct: Optional[float] = Field(
        None,
        description="Cache hit-rate as a percentage of all cache lookups. Null when no lookups have occurred.",
    )
    reported_at_utc: str = Field(..., description="ISO-8601 UTC timestamp of this snapshot.")


class CacheClearResponse(BaseModel):
    """Result of a cache-clear operation."""

    cleared_entries: int = Field(
        ..., description="Total number of entries removed across all caches."
    )
    caches_cleared: list[str] = Field(
        ..., description="Names of the cache instances that were cleared."
    )
    cleared_at_utc: str = Field(..., description="ISO-8601 UTC timestamp when the clear was performed.")


class ExperimentStatusCount(BaseModel):
    """Experiment count for a single status value."""

    status: str = Field(..., description="Experiment status string.")
    count: int = Field(..., description="Number of experiments with this status (across all tenants).")


class ExperimentSummaryResponse(BaseModel):
    """Cross-tenant experiment status summary."""

    total: int = Field(..., description="Total number of experiments in the database.")
    by_status: list[ExperimentStatusCount] = Field(
        ..., description="Per-status breakdown across all tenants."
    )
    tenant_count: int = Field(..., description="Number of distinct tenants that have experiments.")
    controlled_investigations_total: int = Field(default=0, description="Total controlled investigations across all tenants.")
    reported_at_utc: str = Field(..., description="ISO-8601 UTC timestamp of this snapshot.")


class SystemInfoResponse(BaseModel):
    """Runtime system information."""

    uptime_seconds: float = Field(..., description="Seconds since the metrics module was imported (proxy for server uptime).")
    python_version: str = Field(..., description="Python interpreter version string.")
    platform: str = Field(..., description="Operating system / platform name.")
    db_size_kb: Optional[float] = Field(
        None,
        description="SQLite database file size in kilobytes. Null if the database file is not yet created.",
    )
    reported_at_utc: str = Field(..., description="ISO-8601 UTC timestamp of this snapshot.")


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

_NAMED_CACHES = [
    ("results", results_cache),
    ("power", power_cache),
    ("catalog", catalog_cache),
    ("health", health_cache),
]


@router.get(
    "/cache/stats",
    response_model=CacheStatsResponse,
    summary="Cache sizes and hit rates",
    description=(
        "Returns the current entry count for each named in-memory cache instance together with "
        "cumulative hit and miss counters recorded since server startup. "
        "Requires **admin** role."
    ),
    response_description="Per-cache entry counts and aggregate hit-rate statistics.",
)
def get_cache_stats(
    _tenant: TenantContext = Depends(require_role(Role.ADMIN)),
) -> CacheStatsResponse:
    """Return cache sizes and hit/miss rates for all named cache instances."""
    snap = metrics_store.snapshot()
    hits: int = snap["cache_hits"]
    misses: int = snap["cache_misses"]
    total_lookups = hits + misses
    hit_rate = round(hits / total_lookups * 100, 2) if total_lookups > 0 else None

    cache_stats = [
        CacheInstanceStats(name=name, size=instance.size)
        for name, instance in _NAMED_CACHES
    ]
    total_entries = sum(cs.size for cs in cache_stats)

    return CacheStatsResponse(
        caches=cache_stats,
        total_entries=total_entries,
        cache_hits=hits,
        cache_misses=misses,
        hit_rate_pct=hit_rate,
        reported_at_utc=datetime.now(timezone.utc).isoformat(),
    )


@router.post(
    "/cache/clear",
    response_model=CacheClearResponse,
    summary="Clear all caches",
    description=(
        "Evicts every entry from all named in-memory cache instances and returns the number of "
        "entries that were removed. The operation is applied atomically per cache but is NOT "
        "transactional across caches. Requires **admin** role."
    ),
    response_description="Count of entries removed and names of caches that were cleared.",
    status_code=status.HTTP_200_OK,
)
def clear_all_caches(
    _tenant: TenantContext = Depends(require_role(Role.ADMIN)),
) -> CacheClearResponse:
    """Clear every entry from every named cache and report how many entries were removed."""
    cleared_entries = 0
    caches_cleared: list[str] = []

    for name, instance in _NAMED_CACHES:
        pre_size = instance.size
        instance.clear()
        cleared_entries += pre_size
        caches_cleared.append(name)

    logger.info(
        "Admin cache clear: removed %d entries across %d caches.",
        cleared_entries,
        len(caches_cleared),
    )
    return CacheClearResponse(
        cleared_entries=cleared_entries,
        caches_cleared=caches_cleared,
        cleared_at_utc=datetime.now(timezone.utc).isoformat(),
    )


@router.get(
    "/experiments/summary",
    response_model=ExperimentSummaryResponse,
    summary="Cross-tenant experiment status summary",
    description=(
        "Returns the total experiment count and a per-status breakdown aggregated across **all tenants**. "
        "Also reports the number of distinct tenants that have at least one experiment. "
        "Requires **admin** role."
    ),
    response_description="Total experiment count, per-status breakdown, and distinct tenant count.",
)
def get_experiments_summary(
    _tenant: TenantContext = Depends(require_role(Role.ADMIN)),
) -> ExperimentSummaryResponse:
    """Query the SQLite database for a cross-tenant experiment status breakdown."""
    db_path = get_db_path()
    if not db_path.exists():
        return ExperimentSummaryResponse(
            total=0,
            by_status=[],
            tenant_count=0,
            reported_at_utc=datetime.now(timezone.utc).isoformat(),
        )

    try:
        uri = db_path.resolve().as_uri() + "?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True, timeout=5.0)
        except sqlite3.OperationalError:
            conn = sqlite3.connect(str(db_path), timeout=5.0)

        conn.row_factory = sqlite3.Row
        with conn:
            cur = conn.cursor()

            # Per-status counts across all tenants
            cur.execute(
                "SELECT status, COUNT(*) AS cnt FROM experiments GROUP BY status ORDER BY cnt DESC;"
            )
            rows = cur.fetchall()

            by_status = [
                ExperimentStatusCount(status=str(r["status"]), count=int(r["cnt"]))
                for r in rows
            ]
            total = sum(s.count for s in by_status)

            # Distinct tenant count
            cur.execute("SELECT COUNT(DISTINCT tenant_id) AS tc FROM experiments;")
            tc_row = cur.fetchone()
            tenant_count = int(tc_row["tc"]) if tc_row else 0

            # Controlled investigations count (may not exist yet)
            investigations_total = 0
            try:
                cur.execute("SELECT COUNT(*) AS cnt FROM controlled_investigations;")
                inv_row = cur.fetchone()
                investigations_total = int(inv_row["cnt"]) if inv_row else 0
            except sqlite3.OperationalError:
                investigations_total = 0

    except sqlite3.OperationalError as exc:
        # experiments table may not exist in a freshly initialised DB
        logger.warning("admin/experiments/summary DB query failed: %s", exc)
        by_status = []
        total = 0
        tenant_count = 0
        investigations_total = 0
    finally:
        try:
            conn.close()
        except Exception:
            pass

    return ExperimentSummaryResponse(
        total=total,
        by_status=by_status,
        tenant_count=tenant_count,
        controlled_investigations_total=investigations_total,
        reported_at_utc=datetime.now(timezone.utc).isoformat(),
    )


@router.get(
    "/system",
    response_model=SystemInfoResponse,
    summary="System runtime information",
    description=(
        "Returns runtime metadata including server uptime, Python interpreter version, "
        "operating system, and SQLite database file size. "
        "Requires **admin** role."
    ),
    response_description="Uptime, Python version, platform, and database file size.",
)
def get_system_info(
    _tenant: TenantContext = Depends(require_role(Role.ADMIN)),
) -> SystemInfoResponse:
    """Return server uptime, Python version, platform, and SQLite DB file size."""
    snap = metrics_store.snapshot()
    uptime: float = snap["uptime_seconds"]

    db_path = get_db_path()
    db_size_kb: Optional[float] = None
    if db_path.exists():
        try:
            db_size_kb = round(db_path.stat().st_size / 1024, 2)
        except OSError:
            pass

    return SystemInfoResponse(
        uptime_seconds=uptime,
        python_version=sys.version.split()[0],
        platform=platform.system(),
        db_size_kb=db_size_kb,
        reported_at_utc=datetime.now(timezone.utc).isoformat(),
    )
