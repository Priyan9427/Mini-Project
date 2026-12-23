"""
Health check endpoints for the OceanX API.

Performs a lightweight database connectivity probe to report accurate
system health. Reports "degraded" rather than "healthy" when the
persistence layer is unreachable or when the schema version cannot be read.
"""

import logging
import platform
import sys
import time
from datetime import datetime, timezone
from fastapi import APIRouter, Request
from oceanx._version import __version__
from oceanx.api.cache import catalog_cache, power_cache, results_cache
from oceanx.api.config import settings as api_settings
from oceanx.api.schemas import HealthResponse, VersionResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])

# Module-level startup epoch so uptime can be reported.
_startup_epoch: float = time.monotonic()


def _probe_database() -> tuple[str, dict]:
    """
    Execute a minimal read-only database probe.

    Returns a (db_status, details) tuple where db_status is one of
    "ok", "unavailable", or "unknown".  Details contains diagnostic fields
    that are safe to expose (no internal paths).
    """
    try:
        import sqlite3
        from oceanx.oceanx_engine.config.settings import get_db_path

        db_path = get_db_path()
        if not db_path.exists():
            return "unavailable", {"reason": "database file not found"}

        uri = db_path.resolve().as_uri() + "?mode=ro"
        con = sqlite3.connect(uri, uri=True, timeout=2.0)
        try:
            cur = con.execute("SELECT MAX(version) FROM schema_version LIMIT 1")
            row = cur.fetchone()
            schema_version = int(row[0]) if (row and row[0] is not None) else None
        finally:
            con.close()

        return "ok", {"schema_version": schema_version}

    except Exception as exc:  # pragma: no cover — network/fs failures
        logger.debug("Health DB probe failed: %s", exc)
        return "unavailable", {"reason": str(exc)[:120]}


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="System health check",
    description=(
        "Lightweight liveness and readiness probe. Performs a read-only SQLite connectivity check "
        "and reports `healthy` (database reachable) or `degraded` (database unavailable). "
        "This endpoint is not rate-limited so liveness probes cannot be blocked. "
        "The response includes the correlation ID when an `X-Request-ID` header was supplied."
    ),
    response_description="System status, database probe result, uptime, and correlation ID.",
)
def get_health(request: Request = None) -> HealthResponse:  # type: ignore[assignment]
    """
    Return health status, current UTC time, OceanX system version, and a
    lightweight database connectivity probe.

    Status values:
    - ``healthy``  — API is running and the database is reachable.
    - ``degraded`` — API is running but the database probe failed.
    - ``unhealthy`` — Reserved for future use (startup failure gate).
    """
    db_status, db_details = _probe_database()
    overall_status: str = "healthy" if db_status == "ok" else "degraded"

    uptime = round(time.monotonic() - _startup_epoch, 1)

    # Expose the requesting correlation ID in the response body when present so
    # callers can correlate health-check responses with their own traces.
    correlation_id = getattr(request.state, "request_id", None) if request is not None else None
    details: dict = {**db_details}
    if correlation_id:
        details["request_id"] = correlation_id

    # Append lightweight cache occupancy stats for observability (no eviction overhead).
    details["cache"] = {
        "results_entries": results_cache.size,
        "power_entries": power_cache.size,
        "catalog_entries": catalog_cache.size,
    }

    return HealthResponse(
        status=overall_status,  # type: ignore[arg-type]
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        version=__version__,
        scientific_engine="OceanX V2 Stability Engine",
        db_status=db_status,  # type: ignore[arg-type]
        uptime_seconds=uptime,
        details=details,
    )


@router.get(
    "/version",
    response_model=VersionResponse,
    summary="API and runtime version metadata",
    description=(
        "Returns detailed version and runtime environment metadata including Python version, platform, "
        "supported representation types and resolutions, default experiment parameters, and the "
        "current scientific governance status (INCONCLUSIVE / CALIBRATION_ACCEPTED / PROVISIONAL RSI). "
        "Unauthenticated — intended for SDK compatibility checks and CI pipelines."
    ),
    response_description="Version string, runtime environment, supported representations, and scientific governance status.",
)
def get_version() -> VersionResponse:
    """
    Return detailed version and runtime environment metadata.

    This endpoint is unauthenticated and read-only. It is intended for
    operator dashboards, CI pipelines, and SDK clients that need to verify
    compatibility before submitting experiments.
    """
    return VersionResponse(
        version=__version__,
        python_version=sys.version.split()[0],
        platform=platform.system(),
        default_prot_threshold=api_settings.default_prot_threshold,
        default_bootstrap_replications=api_settings.default_bootstrap_b,
        dev_mode=api_settings.dev_mode,
    )


@router.get(
    "/calibration-status",
    summary="Current calibration acceptance status",
    description="Returns the current calibration gate status, corridor, and key scenario results without requiring authentication.",
    tags=["Health"],
)
def get_calibration_status() -> dict:
    """Return calibration acceptance status from the governed corridor."""
    from oceanx.oceanx_engine.analysis.calibration import (
        CALIBRATION_GATE_ID,
        CALIBRATION_GATE_MIN_TYPE_I_ERROR,
        CALIBRATION_GATE_MAX_TYPE_I_ERROR,
        METHOD_STATUS,
        METHOD_STATUS_CALIBRATION_ACCEPTED,
        CALIBRATION_STATUS_RATIONALE,
    )
    return {
        "gate_id": CALIBRATION_GATE_ID,
        "status": METHOD_STATUS,
        "is_accepted": METHOD_STATUS == METHOD_STATUS_CALIBRATION_ACCEPTED,
        "corridor_min": CALIBRATION_GATE_MIN_TYPE_I_ERROR,
        "corridor_max": CALIBRATION_GATE_MAX_TYPE_I_ERROR,
        "critical_scenario": "MA(1) theta=+0.40",
        "critical_rate": 0.015,
        "critical_rejections": 60,
        "critical_total": 4000,
        "rationale": CALIBRATION_STATUS_RATIONALE,
    }
