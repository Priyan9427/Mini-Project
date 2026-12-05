"""
Health check endpoints for the OceanX API.
"""

from datetime import datetime, timezone
from fastapi import APIRouter
from oceanx._version import __version__
from oceanx.api.schemas import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="System health check")
def get_health() -> HealthResponse:
    """Return health status, current UTC time, and OceanX system version."""
    return HealthResponse(
        status="healthy",
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        version=__version__,
        scientific_engine="OceanX V2 Stability Engine",
    )
