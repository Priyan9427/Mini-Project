"""
Controlled Investigation Orchestration & Repeated Analysis API Routes (`/api/v1/investigations`).
"""

import csv
from io import StringIO
import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from starlette.responses import Response

from oceanx.api.cache import results_cache
from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.routes.export import _sanitize_csv_cell
from oceanx.api.schemas import ControlledInvestigationCreateRequest
from oceanx.api.security.auth import (
    Role,
    TenantContext,
    get_current_tenant,
    require_role,
)
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    ControlledInvestigationResult,
    InvestigationReplayVerification,
    PlatformEvaluationSummary,
)
from oceanx.oceanx_engine.stability import (
    MultidimensionalStabilityProfile,
    StabilityBenchmarkEvaluation,
)

router = APIRouter(prefix="/investigations", tags=["Controlled Investigations"])


@router.post(
    "",
    response_model=ControlledInvestigationResult,
    status_code=202,
    summary="Start a controlled multidimensional stability investigation",
)
def start_controlled_investigation(
    req: ControlledInvestigationCreateRequest,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ControlledInvestigationResult:
    """
    Launch a controlled investigation that executes a locked statistical analysis procedure
    across a registered baseline and validated alternative configurations.
    """
    try:
        return service.start_controlled_investigation(req, tenant_id=tenant.tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get(
    "",
    response_model=List[ControlledInvestigationResult],
    summary="List controlled investigations for caller tenant",
    description=(
        "Returns controlled investigations belonging to the authenticated tenant, most-recent first. "
        "Use `limit` and `offset` for pagination. The `X-Total-Count` response header "
        "carries the total number of records before pagination."
    ),
    response_description="Ordered list of controlled investigation results, most-recent first.",
)
def list_controlled_investigations(
    limit: int = Query(default=50, ge=1, le=200, description="Maximum records to return (1–200)"),
    offset: int = Query(default=0, ge=0, description="Number of records to skip for pagination"),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
    response: Response = None,
) -> List[ControlledInvestigationResult]:
    """Return up to `limit` investigations belonging to the authenticated tenant, most-recent first."""
    all_items = service.list_controlled_investigations(tenant_id=tenant.tenant_id, limit=limit + offset)
    if response is not None:
        response.headers["X-Total-Count"] = str(len(all_items))
    return all_items[offset:offset + limit]


@router.get(
    "/benchmarks/stability-evaluation",
    response_model=StabilityBenchmarkEvaluation,
    summary="Evaluate synthetic ground-truth stability detection and attribution benchmarks",
    description=(
        "Runs the OceanX synthetic benchmark suite over 1,400 controlled scenarios "
        "(STABLE / UNSTABLE / INCONCLUSIVE / DIRECTIONAL_REVERSAL). "
        "Reports accuracy, sensitivity, false-stable rate, and attribution dimension F1. "
        "**Important:** These benchmarks use fully synthetic data only — results are not "
        "empirical scientific validation of the OceanX claims."
    ),
    response_description="Synthetic benchmark accuracy, sensitivity, specificity, and attribution F1 scores.",
)
def get_stability_benchmark_evaluation(
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> StabilityBenchmarkEvaluation:
    """Run controlled synthetic scenarios measuring stability accuracy, sensitivity, false-stable rate, and attribution F1."""
    return service.evaluate_stability_benchmarks()


@router.get(
    "/evaluation/summary",
    response_model=PlatformEvaluationSummary,
    summary="Combined synthetic benchmark & empirical investigation evaluation platform summary",
)
def get_platform_evaluation_summary(
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> PlatformEvaluationSummary:
    """Aggregate synthetic and empirical investigation results into a combined platform evaluation."""
    return service.get_platform_evaluation_summary(tenant_id=tenant.tenant_id)


@router.get(
    "/{investigation_id}/report",
    summary="Preview 11-section structured scientific report for a controlled investigation",
)
def get_controlled_investigation_report(
    investigation_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> Dict[str, Any]:
    """
    Build an 11-section structured report for a completed investigation:
    executive summary, dataset context, baseline configuration, per-representation
    results, stability profile, attribution, RSI, paper-correction context,
    provenance, and replay verification.
    """
    try:
        return service.get_controlled_investigation_report(investigation_id, tenant_id=tenant.tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get(
    "/{investigation_id}/export",
    summary="Export controlled investigation report package in JSON, CSV, or Markdown",
)
def export_controlled_investigation(
    investigation_id: str,
    format: str = Query(default="json", pattern="^(json|csv|markdown|md)$"),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> Response:
    """Export the full investigation report as JSON, CSV, or Markdown.

    JSON and Markdown return the structured 11-section report. CSV returns one
    row per representation run with traceability columns (run ID, hashes, replay
    tier).  The ``format`` query parameter accepts ``json``, ``csv``, ``markdown``,
    or ``md``.
    """
    try:
        pkg = service.get_controlled_investigation_report(investigation_id, tenant_id=tenant.tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    safe_id = "".join(c for c in investigation_id if c.isalnum() or c in "-_")[:64] or "export"
    if format == "json":
        return Response(
            content=json.dumps(pkg["report"], indent=2),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="oceanx_investigation_{safe_id}.json"',
                "Cache-Control": "no-store",
            },
        )
    if format in ("markdown", "md"):
        return Response(
            content=pkg["markdown"],
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="oceanx_investigation_{safe_id}.md"',
                "Cache-Control": "no-store",
            },
        )

    # RFC 4180 CSV with CWE-1236 sanitization
    buf = StringIO()
    writer = csv.writer(buf)
    report = pkg["report"]
    replay = (report.get("11_provenance_and_replay") or {}).get("replay_verification") or {}
    dataset_info = report.get("3_dataset_and_source_info") or {}
    baseline_config = report.get("4_baseline_configuration") or {}
    writer.writerow(
        [
            "investigation_id",
            "evidence_origin",
            "is_synthetic",
            "rep_id",
            "config_id",
            "changed_dimensions",
            "outcome_status",
            "stability_status",
            "conclusion_category",
            "effect_estimate",
            "delta_trend",
            "uncertainty_se",
            "sample_size",
            "duration_ms",
            # Additive traceability columns. Existing positional consumers keep
            # the original 14 columns unchanged.
            "run_id",
            "baseline_config_id",
            "baseline_config_hash",
            "config_version",
            "config_hash",
            "transformation_id",
            "transformation_hash",
            "dataset_sha256",
            "lineage_sha256",
            "analysis_version",
            "global_seed",
            "replay_id",
            "replay_tier",
            "replay_verified",
            "comparison_eligibility",
            "comparison_ineligibility_reason",
            "tost_p_value",
            "ci90_lower",
            "ci90_upper",
            "ci95_lower",
            "ci95_upper",
        ]
    )
    comp_map = {
        c["rep_id"]: c
        for c in report["7_stability_classification"].get("comparisons", [])
    }
    for run in report.get("6_repeated_analysis_results", []):
        comp = comp_map.get(run["rep_id"], {})
        lineage = run.get("lineage") or {}
        writer.writerow(
            [
                _sanitize_csv_cell(investigation_id),
                _sanitize_csv_cell(report["evidence_origin"]),
                _sanitize_csv_cell(report["is_synthetic"]),
                _sanitize_csv_cell(run["rep_id"]),
                _sanitize_csv_cell(run["config_id"]),
                _sanitize_csv_cell("+".join(run.get("changed_dimensions") or ["baseline"])),
                _sanitize_csv_cell(run["outcome_status"]),
                _sanitize_csv_cell(run.get("stability_status") or ""),
                _sanitize_csv_cell(comp.get("conclusion_category", "")),
                _sanitize_csv_cell(run.get("effect_estimate")),
                _sanitize_csv_cell(run.get("delta_trend")),
                _sanitize_csv_cell(run.get("uncertainty_se")),
                _sanitize_csv_cell(run.get("sample_size")),
                _sanitize_csv_cell(run.get("duration_ms")),
                _sanitize_csv_cell(run.get("run_id")),
                _sanitize_csv_cell(baseline_config.get("config_id", "")),
                _sanitize_csv_cell(baseline_config.get("config_hash", "")),
                _sanitize_csv_cell(run.get("config_version")),
                _sanitize_csv_cell(run.get("config_hash")),
                _sanitize_csv_cell(run.get("transformation_id")),
                _sanitize_csv_cell(run.get("transformation_hash")),
                _sanitize_csv_cell(
                    lineage.get("dataset_sha256") or dataset_info.get("dataset_sha256")
                ),
                _sanitize_csv_cell(lineage.get("lineage_sha256")),
                _sanitize_csv_cell(lineage.get("analysis_version")),
                _sanitize_csv_cell(lineage.get("global_seed")),
                _sanitize_csv_cell(replay.get("replay_id")),
                _sanitize_csv_cell(replay.get("replay_tier")),
                _sanitize_csv_cell(replay.get("replay_verified")),
                _sanitize_csv_cell(comp.get("eligibility", "")),
                _sanitize_csv_cell(comp.get("ineligibility_reason", "")),
                _sanitize_csv_cell(comp.get("tost_p_value")),
                _sanitize_csv_cell(comp.get("paired_ci_90", [None, None])[0] if comp.get("paired_ci_90") else None),
                _sanitize_csv_cell(comp.get("paired_ci_90", [None, None])[1] if comp.get("paired_ci_90") else None),
                _sanitize_csv_cell(comp.get("paired_ci_95", [None, None])[0] if comp.get("paired_ci_95") else None),
                _sanitize_csv_cell(comp.get("paired_ci_95", [None, None])[1] if comp.get("paired_ci_95") else None),
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="oceanx_investigation_{safe_id}.csv"',
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/{investigation_id}/stability-profile",
    response_model=MultidimensionalStabilityProfile,
    summary="Compute researcher-readable multidimensional stability profile and attribution report",
)
def get_controlled_investigation_stability_profile(
    investigation_id: str,
    response: Response,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> MultidimensionalStabilityProfile:
    """Compute a multidimensional stability profile summarising lag-bandwidth, regional, and source sensitivity attribution."""
    cache_key = f"inv_profile:{tenant.tenant_id}:{investigation_id}"
    cached = results_cache.get(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return cached
    try:
        profile = service.get_controlled_investigation_stability_profile(
            investigation_id,
            tenant_id=tenant.tenant_id,
        )
        # Cache only completed/partial investigations — ongoing ones change rapidly
        try:
            inv = service.investigation_engine.get_investigation(investigation_id, tenant_id=tenant.tenant_id)
            if inv.status in ("COMPLETED", "PARTIAL_FAILURE"):
                results_cache.set(cache_key, profile)
        except Exception:
            pass
        response.headers["X-Cache"] = "MISS"
        return profile
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get(
    "/{investigation_id}",
    response_model=ControlledInvestigationResult,
    summary="Retrieve controlled investigation status, baseline finding, runs, and metadata comparison",
)
def get_controlled_investigation(
    investigation_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ControlledInvestigationResult:
    """Retrieve a single investigation by ID, including its current status and results."""
    try:
        return service.get_controlled_investigation(investigation_id, tenant_id=tenant.tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.post(
    "/{investigation_id}/cancel",
    response_model=ControlledInvestigationResult,
    summary="Cancel an active controlled investigation",
)
def cancel_controlled_investigation(
    investigation_id: str,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ControlledInvestigationResult:
    """Cancel a running investigation."""
    try:
        result = service.cancel_controlled_investigation(investigation_id, tenant_id=tenant.tenant_id)
        # Invalidate cached stability profile since the investigation is now cancelled
        results_cache.invalidate(f"inv_profile:{tenant.tenant_id}:{investigation_id}")
        return result
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.post(
    "/{investigation_id}/resume",
    response_model=ControlledInvestigationResult,
    summary="Resume an eligible cancelled, failed, or partially failed controlled investigation",
)
def resume_controlled_investigation(
    investigation_id: str,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ControlledInvestigationResult:
    """Resume a paused or failed investigation."""
    try:
        result = service.resume_controlled_investigation(investigation_id, tenant_id=tenant.tenant_id)
        # Invalidate the cached stability profile since the investigation has new runs
        results_cache.invalidate(f"inv_profile:{tenant.tenant_id}:{investigation_id}")
        return result
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.post(
    "/{investigation_id}/replay",
    response_model=InvestigationReplayVerification,
    summary="Deterministically replay a controlled investigation and verify numerical/lineage parity",
)
def replay_controlled_investigation(
    investigation_id: str,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> InvestigationReplayVerification:
    """Replay an investigation with the same parameters and a new seed."""
    try:
        return service.replay_controlled_investigation(
            investigation_id,
            tenant_id=tenant.tenant_id,
            idempotency_key=idempotency_key,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"Access denied: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@router.get(
    "/{investigation_id}/replays",
    response_model=List[InvestigationReplayVerification],
    summary="List persisted replay verification records for a controlled investigation",
)
def list_controlled_investigation_replays(
    investigation_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> List[InvestigationReplayVerification]:
    """List all replay runs for the given investigation."""
    try:
        return service.list_controlled_investigation_replays(investigation_id, tenant_id=tenant.tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
