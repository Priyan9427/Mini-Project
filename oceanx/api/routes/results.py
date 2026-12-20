"""
Scientific finding and comparison endpoints.
Enforces multi-tenant data isolation.
"""

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from oceanx.api.cache import power_cache, results_cache
from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.schemas import (
    ComparisonDetailResponse,
    ExperimentResultsResponse,
    ProvenanceResponse,
)
from oceanx.api.security.auth import TenantContext, get_current_tenant
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.analysis.power import tost_equivalence_power

router = APIRouter(prefix="/experiments", tags=["Results & Comparisons"])


# ---------------------------------------------------------------------------
# TOST Power Summary (read-only, no DB access)
# ---------------------------------------------------------------------------

class ExperimentPowerItem(BaseModel):
    experiment_id: str
    stability_status: str
    se_delta: Optional[float]
    uncertainty_method: Optional[str]
    power_stable_at_zero: Optional[float]
    power_label: str


class PowerSummaryResponse(BaseModel):
    prot_threshold: float
    alpha: float
    source: str
    experiments: List[ExperimentPowerItem]


_EVIDENCE_PATH = Path(__file__).resolve().parents[3] / "docs" / "evidence" / "sensitivity_results.json"


@router.get(
    "/power-summary",
    response_model=PowerSummaryResponse,
    summary="TOST equivalence power for all stored sensitivity experiments",
    description=(
        "Computes TOST equivalence power (at delta=0) for every sensitivity experiment "
        "recorded in the committed evidence file (`docs/evidence/sensitivity_results.json`). "
        "Power is computed with `tost_equivalence_power(delta=0, se=se_delta, prot=0.010, alpha=0.05)`. "
        "This endpoint is read-only and requires no authentication."
    ),
    response_description="Per-experiment TOST power with PROT=0.010 and alpha=0.05.",
)
def get_power_summary(response: Response) -> PowerSummaryResponse:
    """
    Returns the TOST equivalence power (at delta=0) for every sensitivity
    experiment in the committed evidence file.  Power is computed with
    tost_equivalence_power(delta=0, se=se_delta, prot=0.010, alpha=0.05).
    This endpoint is read-only and requires no authentication.
    """
    _CACHE_KEY = "power_summary"
    cached = power_cache.get(_CACHE_KEY)
    if cached is not None:
        response.headers["Cache-Control"] = f"max-age={power_cache.default_ttl}"
        response.headers["X-Cache"] = "HIT"
        return cached

    if not _EVIDENCE_PATH.exists():
        raise HTTPException(status_code=503, detail="Sensitivity evidence file not found.")
    with _EVIDENCE_PATH.open(encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=503, detail=f"Evidence file is corrupt: {exc}")

    raw_experiments = data.get("experiments", [])
    if not isinstance(raw_experiments, list):
        raise HTTPException(
            status_code=503,
            detail=(
                "Evidence file is structurally invalid: 'experiments' key is present "
                f"but is not a list (got {type(raw_experiments).__name__!r})."
            ),
        )

    items: List[ExperimentPowerItem] = []
    for exp in raw_experiments:
        if not isinstance(exp, dict):
            continue  # skip non-dict entries defensively
        eid = exp.get("experiment_id", "")
        status = exp.get("stability_status", "UNKNOWN")
        se = exp.get("se_delta")
        method = exp.get("uncertainty_method")

        if se is not None and math.isfinite(float(se)) and float(se) > 0:
            power = tost_equivalence_power(delta=0.0, se=float(se))
        else:
            power = None

        if power is None:
            label = "N/A"
        elif power >= 0.99:
            label = "~100%"
        elif power <= 0.01:
            label = "<1%"
        else:
            label = f"{power * 100:.0f}%"

        items.append(ExperimentPowerItem(
            experiment_id=eid,
            stability_status=status,
            se_delta=float(se) if se is not None else None,
            uncertainty_method=method,
            power_stable_at_zero=power,
            power_label=label,
        ))

    result = PowerSummaryResponse(
        prot_threshold=0.010,
        alpha=0.05,
        source=str(_EVIDENCE_PATH.relative_to(_EVIDENCE_PATH.parents[3])),
        experiments=items,
    )
    power_cache.set(_CACHE_KEY, result)
    response.headers["Cache-Control"] = f"max-age={power_cache.default_ttl}"
    response.headers["X-Cache"] = "MISS"
    return result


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
