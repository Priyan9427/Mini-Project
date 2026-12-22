"""
Representation endpoints cataloging supported scientific representations across dimensions,
multidimensional alternative generation, and deterministic transformation provenance/replay.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.schemas import (
    RepresentationGenerateRequest,
    RepresentationInfo,
    RepresentationsListResponse,
    TransformationReplayRequest,
)
from oceanx.api.security.auth import Role, TenantContext, get_current_tenant, require_role
from oceanx.api.services.dataset_service import DatasetService
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.representation.generators import (
    GenerationProtocolSummary,
    TransformationProvenanceRecord,
    TransformationReplayReport,
)

router = APIRouter(prefix="/representations", tags=["Representations"])


def get_dataset_service() -> DatasetService:
    return DatasetService()


@router.get(
    "",
    response_model=RepresentationsListResponse,
    summary="List supported representations",
    description=(
        "Returns the catalog of REP_0 (baseline) and all supported alternative representations "
        "across temporal resolution, spatial resolution, sampling density, and subdomain dimensions. "
        "Set `include_sampling_presets=true` to include the predefined 75%, 50%, and 25% sampling density variants."
    ),
    response_description="Catalog of supported representations with their dimension, resolution, and status.",
)
def list_representations(
    include_sampling_presets: bool = Query(default=False, description="Include sampling density representation presets"),
    service: DatasetService = Depends(get_dataset_service),
) -> RepresentationsListResponse:
    """Return catalog of REP_0 (baseline) and configured alternative representations."""
    return service.get_representations(include_sampling_presets=include_sampling_presets)


@router.get(
    "/capabilities",
    summary="Retrieve representation capability matrix",
    description=(
        "Returns explicit support/unsupported/planned status for all representation dimensions: "
        "temporal scale, spatial scale, sampling density, spatial subdomain, depth regime, "
        "and source composition. Deferred/partially-implemented dimensions are clearly marked."
    ),
    response_description="Capability matrix with support status per dimension.",
)
def get_representation_capabilities(
    service: DatasetService = Depends(get_dataset_service),
) -> Dict[str, Any]:
    """Return explicit support status across temporal scale, spatial scale, sampling density, and deferred dimensions."""
    return service.get_representation_capabilities()


@router.post(
    "/generate",
    response_model=GenerationProtocolSummary,
    summary="Generate and validate multidimensional alternative configurations",
)
def generate_multidimensional_representations(
    req: RepresentationGenerateRequest,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> GenerationProtocolSummary:
    """
    Generate controlled 1D/2D/curated-3D alternative configurations anchored to a baseline,
    returning accepted vs. rejected counts, rejection reasons, workload estimate, and relationships.
    """
    if req.register_accepted and tenant.role not in (Role.ADMIN, Role.RESEARCHER):
        raise HTTPException(
            status_code=403,
            detail="Role 'auditor' is not permitted to register generated configurations.",
        )
    try:
        return service.generate_multidimensional_representations(req, tenant_id=tenant.tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.get(
    "/transformations",
    response_model=List[TransformationProvenanceRecord],
    summary="List recorded transformation provenance entries",
)
def list_transformations(
    parent_config_id: Optional[str] = Query(default=None),
    dimension: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> List[TransformationProvenanceRecord]:
    """Retrieve persisted transformation provenance records for the calling tenant."""
    return service.list_transformations(
        tenant_id=tenant.tenant_id,
        parent_config_id=parent_config_id,
        dimension=dimension,
        limit=limit,
    )


@router.get(
    "/transformations/{transformation_id}",
    response_model=TransformationProvenanceRecord,
    summary="Retrieve a transformation provenance record",
)
def get_transformation(
    transformation_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> TransformationProvenanceRecord:
    """Retrieve a single persisted transformation provenance record."""
    try:
        return service.get_transformation(transformation_id, tenant_id=tenant.tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.post(
    "/transformations/{transformation_id}/replay",
    response_model=TransformationReplayReport,
    summary="Deterministically replay a transformation and verify exact parity",
)
def replay_transformation(
    transformation_id: str,
    req: TransformationReplayRequest,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> TransformationReplayReport:
    """Re-execute a persisted gridded transformation and verify byte-exact data & provenance hashes."""
    try:
        return service.replay_transformation(transformation_id, req, tenant_id=tenant.tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get("/{representation_id}", response_model=RepresentationInfo, summary="Retrieve a single representation by ID")
def get_representation(
    representation_id: str,
    service: DatasetService = Depends(get_dataset_service),
) -> RepresentationInfo:
    """Return specification for a single representation ID (e.g., 'REP_0', 'REP_3', 'REP_SAMP_75')."""
    reps = service.get_representations(include_sampling_presets=True).representations
    match = next((r for r in reps if r.id.upper() == representation_id.upper()), None)
    if not match:
        raise HTTPException(
            status_code=404,
            detail=f"Representation '{representation_id}' not found. Supported: {[r.id for r in reps]}",
        )
    return match
