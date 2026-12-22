"""
Scientific finding and comparison endpoints.
Enforces multi-tenant data isolation.
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from oceanx.api.cache import results_cache
from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.schemas import (
    ComparisonDetailResponse,
    ExperimentResultsResponse,
    ProvenanceResponse,
)
from oceanx.api.security.auth import TenantContext, get_current_tenant
from oceanx.api.services.orchestration_service import OrchestrationService

router = APIRouter(prefix="/experiments", tags=["Results & Comparisons"])


@router.get(
    "/{experiment_id}/results",
    response_model=ExperimentResultsResponse,
    summary="Retrieve complete experiment results",
    description=(
        "Returns the full scientific result package for a completed experiment: "
        "per-representation statistics (trend, HAC SE, p-value, bootstrap uncertainty), "
        "paired comparison outcomes (TOST, stability status, attribution), "
        "RSI dimensional decomposition, and multidimensional attribution. "
        "Only available for experiments with status `COMPLETED` or `PARTIAL_FAILURE`."
    ),
    response_description="Complete scientific results including representations, comparisons, RSI, and attribution.",
)
def get_experiment_results(
    experiment_id: str,
    response: Response,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ExperimentResultsResponse:
    """
    Retrieve full structured findings: representation statistics,
    HAC trends, MBB uncertainty, paired comparisons, and TOST decisions.
    """
    cache_key = f"results:{tenant.tenant_id}:{experiment_id}"
    cached = results_cache.get(cache_key)
    if cached is not None:
        response.headers["Cache-Control"] = f"max-age={results_cache.default_ttl}"
        response.headers["X-Cache"] = "HIT"
        return cached

    try:
        result = service.get_experiment_results(experiment_id, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail=f"Access denied: tenant mismatch for experiment '{experiment_id}'. {exc}",
        )

    # Only cache completed/partial results — running experiments change rapidly
    status = getattr(getattr(result, "summary", None), "status", None)
    if status in ("COMPLETED", "PARTIAL_FAILURE"):
        results_cache.set(cache_key, result)
        response.headers["Cache-Control"] = f"max-age={results_cache.default_ttl}"
    else:
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Cache"] = "MISS"
    return result


@router.get("/{experiment_id}/comparisons", response_model=Dict[str, ComparisonDetailResponse], summary="Retrieve representation comparisons")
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
    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail=f"Access denied: tenant mismatch for experiment '{experiment_id}'. {exc}",
        )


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
    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail=f"Access denied: tenant mismatch for experiment '{experiment_id}'. {exc}",
        )
