"""
Scientific finding and comparison endpoints.
Enforces multi-tenant data isolation.
"""

from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException
from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.schemas import (
    ComparisonDetailResponse,
    ExperimentResultsResponse,
    ProvenanceResponse,
)
from oceanx.api.security.auth import TenantContext, get_current_tenant
from oceanx.api.services.orchestration_service import OrchestrationService

router = APIRouter(prefix="/experiments", tags=["Results & Comparisons"])


@router.get("/{experiment_id}/results", response_model=ExperimentResultsResponse, summary="Retrieve complete experiment results")
def get_experiment_results(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ExperimentResultsResponse:
    """
    Retrieve full structured findings: representation statistics,
    HAC trends, MBB uncertainty, paired comparisons, and TOST decisions.
    """
    try:
        return service.get_experiment_results(experiment_id, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


@router.get("/{experiment_id}/comparisons", summary="Retrieve representation comparisons")
def get_experiment_comparisons(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> Dict[str, ComparisonDetailResponse]:
    """Retrieve paired comparison metrics, TOST results, and attributions."""
    try:
        res = service.get_experiment_results(experiment_id, tenant_id=tenant.tenant_id)
        return res.comparisons
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


@router.get("/{experiment_id}/provenance", response_model=ProvenanceResponse, summary="Retrieve RFC 8785 provenance record")
def get_experiment_provenance(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ProvenanceResponse:
    """Retrieve complete four-part cryptographic provenance with canonical SHA-256."""
    try:
        return service.get_provenance(experiment_id, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Provenance for experiment '{experiment_id}' not found.")
