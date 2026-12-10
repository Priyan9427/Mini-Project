"""
Multisource Ocean Evidence API Routes (`/api/v1/sources`).

Exposes official source catalog discovery, ARGO & RAMA/BOBOA ingestion,
depth-filtered point/profile coordinates, source compatibility evaluations,
and multisource experiment capability planning.
"""

from datetime import date
import threading
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from oceanx.api.security.auth import Role, TenantContext, get_current_tenant, require_role
from oceanx.api.services.multisource_service import MultisourceService, NOAA_BASELINE_ID

router = APIRouter(prefix="/sources", tags=["Multisource Evidence"])

_shared_multisource_service: MultisourceService | None = None
_shared_multisource_lock = threading.Lock()


def get_multisource_service() -> MultisourceService:
    global _shared_multisource_service
    from oceanx.oceanx_engine.config.settings import get_cache_dir, get_data_dir, get_sources_dir
    import os

    current_dir = os.path.normcase(str(get_data_dir().resolve()))
    current_cache_dir = os.path.normcase(str(get_cache_dir().resolve()))
    current_sources_dir = os.path.normcase(str(get_sources_dir().resolve()))
    with _shared_multisource_lock:
        if _shared_multisource_service is not None:
            cached_dir = os.path.normcase(str(_shared_multisource_service.data_dir.resolve()))
            cached_cache_dir = os.path.normcase(str(_shared_multisource_service.cache_dir.resolve()))
            cached_sources_dir = os.path.normcase(
                str(
                    getattr(
                        _shared_multisource_service,
                        "sources_dir",
                        _shared_multisource_service.data_dir / "sources",
                    ).resolve()
                )
            )
            if (
                cached_dir != current_dir
                or cached_cache_dir != current_cache_dir
                or cached_sources_dir != current_sources_dir
            ):
                _shared_multisource_service = None
        if _shared_multisource_service is None:
            _shared_multisource_service = MultisourceService()
        return _shared_multisource_service


def _validate_ingest_bounds_and_dates(req: Any) -> None:
    """Shared temporal, spatial, and depth bounds checks for ingest requests.

    ARGO and RAMA/BOBOA ingestion accept the same date/bounding-box/depth
    contract, so the checks (and their user-facing messages) live in one place
    to keep validation identical across the two source families.
    """
    start_dt = date.fromisoformat(req.start_date)
    end_dt = date.fromisoformat(req.end_date)
    if end_dt < start_dt:
        raise ValueError("end_date must be on or after start_date.")
    if req.lat_max <= req.lat_min:
        raise ValueError("lat_max must be strictly greater than lat_min.")
    if req.lon_max <= req.lon_min:
        raise ValueError("lon_max must be strictly greater than lon_min.")
    if req.depth_min_m is not None and req.depth_max_m is not None and req.depth_max_m < req.depth_min_m:
        raise ValueError("depth_max_m must be >= depth_min_m.")


class ArgoIngestRequest(BaseModel):
    mode: str = Field(default="ifremer", pattern="^(ifremer|local)$")
    start_date: str = Field(default="2024-01-01", pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(default="2024-01-15", pattern=r"^\d{4}-\d{2}-\d{2}$")
    lat_min: float = Field(default=5.0, ge=-90.0, le=90.0)
    lat_max: float = Field(default=15.0, ge=-90.0, le=90.0)
    lon_min: float = Field(default=80.0, ge=-180.0, le=360.0)
    lon_max: float = Field(default=90.0, ge=-180.0, le=360.0)
    depth_min_m: Optional[float] = Field(default=None, ge=0.0, le=12000.0)
    depth_max_m: Optional[float] = Field(default=None, ge=0.0, le=12000.0)
    allow_raw_fallback: bool = True
    force_refresh: bool = False
    local_files: Optional[List[str]] = None
    dataset_label: Optional[str] = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def validate_bounds_and_dates(self) -> "ArgoIngestRequest":
        _validate_ingest_bounds_and_dates(self)
        return self


class RamaIngestRequest(BaseModel):
    feed: str = Field(default="pmel_rama_hourly", pattern="^(pmel_rama_hourly|pmel_boboa|local)$")
    start_date: str = Field(default="2024-01-01", pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(default="2024-01-15", pattern=r"^\d{4}-\d{2}-\d{2}$")
    site_code: Optional[str] = Field(default=None, max_length=32)
    lat_min: float = Field(default=5.0, ge=-90.0, le=90.0)
    lat_max: float = Field(default=15.0, ge=-90.0, le=90.0)
    lon_min: float = Field(default=80.0, ge=-180.0, le=360.0)
    lon_max: float = Field(default=90.0, ge=-180.0, le=360.0)
    depth_min_m: Optional[float] = Field(default=None, ge=0.0, le=6000.0)
    depth_max_m: Optional[float] = Field(default=None, ge=0.0, le=6000.0)
    force_refresh: bool = False
    local_files: Optional[List[str]] = None
    dataset_label: Optional[str] = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def validate_bounds_and_dates(self) -> "RamaIngestRequest":
        _validate_ingest_bounds_and_dates(self)
        return self


class CompatibilityEvaluateRequest(BaseModel):
    baseline_dataset_id: str = Field(default=NOAA_BASELINE_ID, min_length=2, max_length=120)
    comparison_dataset_id: str = Field(..., min_length=2, max_length=120)
    near_surface_max_depth_m: float = Field(default=5.0, ge=0.5, le=50.0)


class MultisourcePlanRequest(BaseModel):
    baseline_dataset_id: str = Field(default=NOAA_BASELINE_ID, min_length=2, max_length=120)
    candidate_dataset_ids: List[str] = Field(default_factory=list)
    near_surface_max_depth_m: float = Field(default=5.0, ge=0.5, le=50.0)
    include_source_removal: bool = True


@router.get("/catalog", summary="List supported official observing system adapters and status")
def get_source_catalog(
    tenant: TenantContext = Depends(get_current_tenant),
    service: MultisourceService = Depends(get_multisource_service),
) -> Dict[str, Any]:
    entries = service.get_source_catalog()
    return {"sources": [e.model_dump() for e in entries]}


@router.get("/datasets", summary="List NOAA baseline and ingested multisource datasets")
def list_source_datasets(
    tenant: TenantContext = Depends(get_current_tenant),
    service: MultisourceService = Depends(get_multisource_service),
) -> Dict[str, Any]:
    records = service.list_datasets(tenant_id=tenant.tenant_id)
    return {"datasets": [r.model_dump() for r in records]}


@router.get("/datasets/{source_dataset_id}", summary="Inspect a source dataset record")
def get_source_dataset(
    source_dataset_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: MultisourceService = Depends(get_multisource_service),
) -> Dict[str, Any]:
    try:
        return service.get_dataset(source_dataset_id, tenant_id=tenant.tenant_id).model_dump()
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Source dataset '{source_dataset_id}' not found.")


@router.get("/datasets/{source_dataset_id}/observations", summary="Retrieve depth-filtered in-situ coordinates and measurements")
def get_source_observations(
    source_dataset_id: str,
    min_depth_m: Optional[float] = Query(default=None, ge=0.0, le=12000.0),
    max_depth_m: Optional[float] = Query(default=None, ge=0.0, le=12000.0),
    limit: int = Query(default=1000, ge=1, le=5000),
    tenant: TenantContext = Depends(get_current_tenant),
    service: MultisourceService = Depends(get_multisource_service),
) -> Dict[str, Any]:
    try:
        return service.get_observations(
            source_dataset_id,
            tenant_id=tenant.tenant_id,
            min_depth_m=min_depth_m,
            max_depth_m=max_depth_m,
            limit=limit,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Source dataset '{source_dataset_id}' not found.")


@router.post("/ingest/argo", summary="Ingest official ARGO float profile observations")
def ingest_argo_dataset(
    req: ArgoIngestRequest,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: MultisourceService = Depends(get_multisource_service),
) -> Dict[str, Any]:
    record = service.ingest_argo(
        mode=req.mode,
        start_date=req.start_date,
        end_date=req.end_date,
        lat_min=req.lat_min,
        lat_max=req.lat_max,
        lon_min=req.lon_min,
        lon_max=req.lon_max,
        depth_min_m=req.depth_min_m,
        depth_max_m=req.depth_max_m,
        allow_raw_fallback=req.allow_raw_fallback,
        force_refresh=req.force_refresh,
        local_files=req.local_files,
        dataset_label=req.dataset_label,
        tenant_id=tenant.tenant_id,
    )
    return record.model_dump()


@router.post("/ingest/rama", summary="Ingest official RAMA / BOBOA moored buoy observations")
def ingest_rama_dataset(
    req: RamaIngestRequest,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: MultisourceService = Depends(get_multisource_service),
) -> Dict[str, Any]:
    record = service.ingest_rama(
        feed=req.feed,
        start_date=req.start_date,
        end_date=req.end_date,
        site_code=req.site_code,
        lat_min=req.lat_min,
        lat_max=req.lat_max,
        lon_min=req.lon_min,
        lon_max=req.lon_max,
        depth_min_m=req.depth_min_m,
        depth_max_m=req.depth_max_m,
        force_refresh=req.force_refresh,
        local_files=req.local_files,
        dataset_label=req.dataset_label,
        tenant_id=tenant.tenant_id,
    )
    return record.model_dump()


@router.post("/compatibility/evaluate", summary="Evaluate scientific compatibility across two ocean sources")
def evaluate_source_compatibility_endpoint(
    req: CompatibilityEvaluateRequest,
    tenant: TenantContext = Depends(get_current_tenant),
    service: MultisourceService = Depends(get_multisource_service),
) -> Dict[str, Any]:
    try:
        return service.evaluate_compatibility(
            baseline_dataset_id=req.baseline_dataset_id,
            comparison_dataset_id=req.comparison_dataset_id,
            near_surface_max_depth_m=req.near_surface_max_depth_m,
            tenant_id=tenant.tenant_id,
            persist=(tenant.role in (Role.ADMIN, Role.RESEARCHER)),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.post("/experiment-plan", summary="Evaluate multisource & depth experiment feasibility and inference support")
def preview_multisource_experiment_plan(
    req: MultisourcePlanRequest,
    tenant: TenantContext = Depends(get_current_tenant),
    service: MultisourceService = Depends(get_multisource_service),
) -> Dict[str, Any]:
    try:
        return service.preview_multisource_experiment(
            baseline_dataset_id=req.baseline_dataset_id,
            candidate_dataset_ids=req.candidate_dataset_ids,
            near_surface_max_depth_m=req.near_surface_max_depth_m,
            include_source_removal=req.include_source_removal,
            tenant_id=tenant.tenant_id,
            persist=(tenant.role in (Role.ADMIN, Role.RESEARCHER)),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
