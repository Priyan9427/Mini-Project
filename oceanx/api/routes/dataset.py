"""
Dataset endpoints describing the NOAA OISST v2.1 Bay of Bengal observational baseline.
"""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, Query
from oceanx.api.schemas import DatasetCoverageResponse, DatasetInfoResponse
from oceanx.api.security.auth import TenantContext, get_current_tenant
from oceanx.api.services.dataset_service import DatasetService

router = APIRouter(prefix="/dataset", tags=["Dataset"])


def get_dataset_service() -> DatasetService:
    return DatasetService()


@router.get("/info", response_model=DatasetInfoResponse, summary="Retrieve dataset metadata and specifications")
def get_dataset_info(
    lat_min: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lat_max: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lon_min: Optional[float] = Query(default=None, ge=-180.0, le=360.0),
    lon_max: Optional[float] = Query(default=None, ge=-180.0, le=360.0),
    tenant: TenantContext = Depends(get_current_tenant),
    service: DatasetService = Depends(get_dataset_service),
) -> DatasetInfoResponse:
    """Return authoritative metadata, coordinates, variables, and units for the study domain."""
    return service.get_dataset_info(lat_min=lat_min, lat_max=lat_max, lon_min=lon_min, lon_max=lon_max)


@router.get("/coverage", response_model=DatasetCoverageResponse, summary="Retrieve observational coverage and temporal completeness")
def get_dataset_coverage(
    start_date: Optional[str] = Query(default=None, description="Study period start date (YYYY-MM-DD)"),
    end_date: Optional[str] = Query(default=None, description="Study period end date (YYYY-MM-DD)"),
    n_points: Optional[int] = Query(
        default=None,
        ge=1,
        le=1000,
        description="Maximum number of timeseries points to return for plotting",
    ),
    lat_min: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lat_max: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lon_min: Optional[float] = Query(default=None, ge=-180.0, le=360.0),
    lon_max: Optional[float] = Query(default=None, ge=-180.0, le=360.0),
    tenant: TenantContext = Depends(get_current_tenant),
    service: DatasetService = Depends(get_dataset_service),
) -> DatasetCoverageResponse:
    """Return valid ocean area, spatial coverage, and study-period temporal completeness."""
    return service.get_dataset_coverage(
        start_date=start_date,
        end_date=end_date,
        n_points=n_points,
        lat_min=lat_min,
        lat_max=lat_max,
        lon_min=lon_min,
        lon_max=lon_max,
    )


@router.get("/metadata", summary="Alias for dataset metadata")
def get_dataset_metadata(
    lat_min: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lat_max: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lon_min: Optional[float] = Query(default=None, ge=-180.0, le=360.0),
    lon_max: Optional[float] = Query(default=None, ge=-180.0, le=360.0),
    tenant: TenantContext = Depends(get_current_tenant),
    service: DatasetService = Depends(get_dataset_service),
) -> Dict[str, Any]:
    """Retrieve full raw metadata dictionary."""
    return service.get_dataset_info(lat_min=lat_min, lat_max=lat_max, lon_min=lon_min, lon_max=lon_max).model_dump()


@router.get("/grid-sample", summary="Retrieve 2D spatial coordinate grid and mask for map rendering")
def get_spatial_grid_sample(
    lat_min: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lat_max: Optional[float] = Query(default=None, ge=-90.0, le=90.0),
    lon_min: Optional[float] = Query(default=None, ge=-180.0, le=360.0),
    lon_max: Optional[float] = Query(default=None, ge=-180.0, le=360.0),
    tenant: TenantContext = Depends(get_current_tenant),
    service: DatasetService = Depends(get_dataset_service),
) -> Dict[str, Any]:
    """Return coordinate bounds, lat/lon arrays, and binary landsea mask for Plotly maps."""
    return service.get_spatial_grid_sample(lat_min=lat_min, lat_max=lat_max, lon_min=lon_min, lon_max=lon_max)
