"""
Experiment execution and lifecycle management endpoints.
Enforces multi-tenant data isolation and role-based access control (RBAC).
"""

import json
import math
import os
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from oceanx.api.audit import audit_log
from oceanx.api.cache import power_cache, catalog_cache
from oceanx.api.schemas import (
    ArtifactMetadataResponse,
    ExperimentComparisonResponse,
    ExperimentCountResponse,
    ExperimentCreateRequest,
    ExperimentCreateResponse,
    ExperimentStatusResponse,
    ExperimentSummaryResponse,
    LifecycleEventResponse,
    PaginatedExperimentHistoryResponse,
    ReplayJobStatusResponse,
    ReplayVerificationResponse,
    WorkspaceSummaryResponse,
)
from oceanx.oceanx_engine.analysis.power import tost_equivalence_power
from oceanx.api.security.auth import (
    Role,
    TenantContext,
    get_current_tenant,
    require_role,
)
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.config.settings import get_artifact_dir, get_db_path
from oceanx.oceanx_engine.orchestration.persistence import ArtifactIntegrityError

router = APIRouter(prefix="/experiments", tags=["Experiments"])

_shared_orchestration_service: OrchestrationService | None = None
_shared_service_env_paths: tuple[str, str] | None = None
_service_owned_by_lifespan: bool = False
_shared_service_lock = threading.Lock()


def _norm_path(p: Path) -> str:
    return os.path.normcase(str(Path(p).resolve()))


def get_orchestration_service() -> OrchestrationService:
    global _shared_orchestration_service, _shared_service_env_paths
    target_db = _norm_path(get_db_path())
    target_art = _norm_path(get_artifact_dir())
    with _shared_service_lock:
        if _shared_orchestration_service is not None and not getattr(_shared_orchestration_service, "_is_shut_down", False):
            if (
                not _service_owned_by_lifespan
                and _shared_service_env_paths is not None
                and _shared_service_env_paths != (target_db, target_art)
            ):
                _shared_orchestration_service.shutdown(wait=True)
                _shared_orchestration_service = None
                _shared_service_env_paths = None

        if _shared_orchestration_service is None or getattr(_shared_orchestration_service, "_is_shut_down", False):
            _shared_orchestration_service = OrchestrationService()
            _shared_service_env_paths = (
                _norm_path(_shared_orchestration_service.db.db_path),
                _norm_path(_shared_orchestration_service.artifact_dir),
            )
        return _shared_orchestration_service


def reset_orchestration_service() -> None:
    """Shut down and clear any shared OrchestrationService singleton."""
    global _shared_orchestration_service, _shared_service_env_paths, _service_owned_by_lifespan
    with _shared_service_lock:
        if _shared_orchestration_service is not None:
            _shared_orchestration_service.shutdown(wait=True)
            _shared_orchestration_service = None
        _shared_service_env_paths = None
        _service_owned_by_lifespan = False


@router.post(
    "",
    response_model=ExperimentCreateResponse,
    status_code=202,
    summary="Create and enqueue an experiment",
    description=(
        "Enqueue a new stability experiment across all five representations for the authenticated tenant. "
        "The experiment executes asynchronously in a background thread. "
        "Poll `GET /experiments/{experiment_id}/status` for progress. "
        "Requires `admin` or `researcher` role."
    ),
    response_description="Experiment enqueued successfully. Use the returned `experiment_id` to track progress.",
)
def create_experiment(
    req: ExperimentCreateRequest,
    request: Request,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ExperimentCreateResponse:
    """
    Enqueue a new experiment across all five representations bound to the caller's tenant.
    Executes in a background thread without blocking HTTP request handlers.
    """
    try:
        result = service.submit_experiment(req, tenant_id=tenant.tenant_id)
        audit_log(
            action="experiment.create",
            tenant_id=tenant.tenant_id,
            resource_type="experiment",
            resource_id=result.experiment_id,
            outcome="success",
            request_id=request.headers.get("x-request-id"),
        )
        # Invalidate workspace summary cache so Dashboard shows the new experiment immediately
        catalog_cache.invalidate(f"workspace_summary:{tenant.tenant_id}")
        return result
    except Exception as exc:
        audit_log(
            action="experiment.create",
            tenant_id=tenant.tenant_id,
            resource_type="experiment",
            resource_id=None,
            outcome="failure",
            details={"error": str(exc)},
            request_id=request.headers.get("x-request-id"),
        )
        raise


@router.get(
    "",
    response_model=List[ExperimentSummaryResponse],
    summary="List all experiments",
    description=(
        "Retrieve summary records for all historical and active experiments belonging to the "
        "authenticated tenant. Results are ordered most-recent first. "
        "Use `limit` and `offset` for pagination. "
        "For richer filtering, sorting, and search, use `GET /experiments/history`."
    ),
    response_description="Ordered list of experiment summaries, most-recent first.",
)
def list_experiments(
    limit: int = Query(default=50, ge=1, le=200, description="Maximum records to return (1–200)"),
    offset: int = Query(default=0, ge=0, description="Number of records to skip for pagination"),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
    response: Response = None,
) -> List[ExperimentSummaryResponse]:
    """Retrieve historical and active experiments for the calling tenant from SQLite WAL persistence."""
    # Fetch with generous limit then apply offset client-side so total count is available
    all_items = service.list_experiments(limit=limit + offset, tenant_id=tenant.tenant_id)
    if response is not None:
        response.headers["X-Total-Count"] = str(len(all_items))
    return all_items[offset:offset + limit]


@router.get(
    "/count",
    response_model=ExperimentCountResponse,
    summary="Lightweight experiment lifecycle counts",
    description=(
        "Return total, running, completed, and failed experiment counts for the "
        "authenticated tenant.  Executes a single aggregating SQL query without "
        "loading per-experiment records, making it suitable for high-frequency "
        "dashboard polling and status badge updates."
    ),
    response_description="Experiment counts by lifecycle state.",
)
def get_experiment_count(
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ExperimentCountResponse:
    """Return lightweight experiment lifecycle counts for the calling tenant."""
    counts = service.count_experiments(tenant_id=tenant.tenant_id)
    return ExperimentCountResponse(
        total=counts["total"],
        running=counts["running"],
        completed=counts["completed"],
        failed=counts["failed"],
    )


@router.get(
    "/workspace-summary",
    response_model=WorkspaceSummaryResponse,
    summary="Workspace dataset, lifecycle, and scientific overview",
    description=(
        "Returns a combined overview including dataset coverage quality, experiment lifecycle counts "
        "(total, completed, failed, running), and the latest scientific findings from the most-recent "
        "completed experiment (RSI, stability status, baseline trend). "
        "This is the primary dashboard endpoint for the OceanX frontend."
    ),
    response_description="Authoritative workspace snapshot combining dataset, lifecycle, and scientific metrics.",
)
def get_workspace_summary(
    response: Response,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> WorkspaceSummaryResponse:
    """Return authoritative workspace metrics spanning dataset quality, lifecycle counts, and latest scientific findings."""
    cache_key = f"workspace_summary:{tenant.tenant_id}"
    cached = catalog_cache.get(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        response.headers["Cache-Control"] = f"max-age={catalog_cache.default_ttl}"
        return cached
    result = service.get_workspace_summary(tenant_id=tenant.tenant_id)
    catalog_cache.set(cache_key, result)
    response.headers["X-Cache"] = "MISS"
    response.headers["Cache-Control"] = f"max-age={catalog_cache.default_ttl}"
    return result


@router.get("/history", response_model=PaginatedExperimentHistoryResponse, summary="Search, filter, sort, and paginate experiment history")
def list_experiment_history(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    search: Optional[str] = Query(default=None, max_length=200, description="Free-text search over experiment name and description"),
    status: Optional[str] = Query(default=None, pattern="^(CREATED|QUEUED|VALIDATING|RUNNING|CANCELLING|COMPLETED|PARTIAL_FAILURE|FAILED|CANCELLED)?$", description="Filter by lifecycle status"),
    stability: Optional[str] = Query(default=None, pattern="^(STABLE|UNSTABLE|INCONCLUSIVE|DIRECTIONAL_REVERSAL)?$", description="Filter by overall stability outcome (STABLE, UNSTABLE, INCONCLUSIVE, DIRECTIONAL_REVERSAL)"),
    dataset_mode: Optional[str] = Query(default=None, pattern="^(empirical|synthetic|ALL)?$", description="Filter by dataset mode: empirical, synthetic, or ALL"),
    date_from: Optional[str] = Query(default=None, max_length=10, description="Earliest created_at_utc date to include (YYYY-MM-DD)"),
    date_to: Optional[str] = Query(default=None, max_length=10, description="Latest created_at_utc date to include (YYYY-MM-DD)"),
    sort_by: str = Query(default="created_at_utc", pattern="^(created_at_utc|name|status|duration_seconds)$"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> PaginatedExperimentHistoryResponse:
    """Return enriched historical experiment records with search, filtering, sorting, and pagination."""
    return service.list_experiments_history(
        tenant_id=tenant.tenant_id,
        limit=limit,
        offset=offset,
        search=search,
        status=status,
        stability=stability,
        dataset_mode=dataset_mode,
        date_from=date_from,
        date_to=date_to,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )


@router.get(
    "/compare",
    response_model=ExperimentComparisonResponse,
    summary="Compare two experiments",
    description=(
        "Compare key scientific metrics between two experiments by ID. "
        "Returns the baseline-trend delta (B − A in °C/yr), RSI delta, lifecycle statuses, "
        "stability outcomes, and a human-readable summary sentence. "
        "Both experiments must belong to the authenticated tenant. "
        "Either experiment may be in any lifecycle state; numerical deltas are omitted when "
        "result data are not yet available."
    ),
    response_description="Pairwise experiment comparison with trend and RSI deltas.",
    tags=["Experiments"],
)
def compare_experiments(
    experiment_a: str = Query(
        ...,
        min_length=1,
        max_length=200,
        description="First experiment ID (reference, A)",
    ),
    experiment_b: str = Query(
        ...,
        min_length=1,
        max_length=200,
        description="Second experiment ID (comparand, B)",
    ),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ExperimentComparisonResponse:
    """
    Fetch both experiments and compute pairwise metric deltas.

    * ``delta_trend`` = baseline_trend_B − baseline_trend_A (°C/yr).
    * ``delta_rsi``   = rsi_score_B − rsi_score_A.

    Both values are ``None`` when the required metrics are unavailable (e.g. the
    experiment has not yet completed).  The ``summary`` field always returns a
    plain-language sentence describing the comparison outcome.
    """
    if experiment_a == experiment_b:
        raise HTTPException(
            status_code=400,
            detail="experiment_a and experiment_b must be different experiment IDs.",
        )

    # Fetch both summaries; raise 404 individually so the caller knows which one failed.
    try:
        exp_a = service.get_experiment_summary(experiment_a, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail=f"Experiment A '{experiment_a}' not found.",
        )

    try:
        exp_b = service.get_experiment_summary(experiment_b, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(
            status_code=404,
            detail=f"Experiment B '{experiment_b}' not found.",
        )

    # Compute numerical deltas (None-safe)
    trend_a: Optional[float] = exp_a.baseline_trend
    trend_b: Optional[float] = exp_b.baseline_trend
    rsi_a: Optional[float] = exp_a.rsi_score
    rsi_b: Optional[float] = exp_b.rsi_score

    delta_trend: Optional[float] = (
        round(trend_b - trend_a, 6)
        if trend_a is not None and trend_b is not None
        else None
    )
    delta_rsi: Optional[float] = (
        round(rsi_b - rsi_a, 6)
        if rsi_a is not None and rsi_b is not None
        else None
    )

    stab_a = exp_a.overall_stability or "UNKNOWN"
    stab_b = exp_b.overall_stability or "UNKNOWN"

    # Build human-readable summary
    if delta_trend is not None:
        sign = "+" if delta_trend >= 0 else ""
        trend_part = f"Experiment B shows {sign}{delta_trend:.4f} °C/yr trend vs A."
    else:
        trend_part = "Trend comparison unavailable (one or both experiments lack result data)."

    if stab_a == stab_b:
        stab_part = f"Both experiments are {stab_a}."
    else:
        stab_part = f"Experiment A is {stab_a}; experiment B is {stab_b}."

    if delta_rsi is not None:
        sign = "+" if delta_rsi >= 0 else ""
        rsi_part = f"RSI changed by {sign}{delta_rsi:.4f} (B − A)."
    else:
        rsi_part = ""

    summary = " ".join(part for part in [trend_part, stab_part, rsi_part] if part)

    return ExperimentComparisonResponse(
        experiment_a_id=experiment_a,
        experiment_b_id=experiment_b,
        delta_trend=delta_trend,
        delta_rsi=delta_rsi,
        status_a=exp_a.status,
        status_b=exp_b.status,
        stability_a=exp_a.overall_stability,
        stability_b=exp_b.overall_stability,
        baseline_trend_a=trend_a,
        baseline_trend_b=trend_b,
        rsi_score_a=rsi_a,
        rsi_score_b=rsi_b,
        summary=summary,
    )


_POWER_EVIDENCE_PATH = Path(__file__).resolve().parents[3] / "docs" / "evidence" / "sensitivity_results.json"


class _ExperimentPowerItem(BaseModel):
    experiment_id: str
    stability_status: str
    se_delta: Optional[float]
    uncertainty_method: Optional[str]
    power_stable_at_zero: Optional[float]
    power_label: str


class _PowerSummaryResponse(BaseModel):
    prot_threshold: float
    alpha: float
    source: str
    experiments: List[_ExperimentPowerItem]


@router.get(
    "/power-summary",
    response_model=_PowerSummaryResponse,
    summary="TOST equivalence power for all stored sensitivity experiments",
    description=(
        "Computes TOST equivalence power (at delta=0) for every sensitivity experiment "
        "recorded in the committed evidence file. "
        "This endpoint is read-only and requires no authentication."
    ),
)
def get_power_summary(response: Response) -> _PowerSummaryResponse:
    """Returns TOST equivalence power (at delta=0) for every sensitivity experiment."""
    _CACHE_KEY = "power_summary"
    cached = power_cache.get(_CACHE_KEY)
    if cached is not None:
        response.headers["Cache-Control"] = f"max-age={power_cache.default_ttl}"
        response.headers["X-Cache"] = "HIT"
        return cached
    if not _POWER_EVIDENCE_PATH.exists():
        raise HTTPException(status_code=503, detail="Sensitivity evidence file not found.")
    with _POWER_EVIDENCE_PATH.open(encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=503, detail=f"Evidence file is corrupt: {exc}")
    items: List[_ExperimentPowerItem] = []
    for exp in data.get("experiments", []):
        if not isinstance(exp, dict):
            continue
        se = exp.get("se_delta")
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
        items.append(_ExperimentPowerItem(
            experiment_id=exp.get("experiment_id", ""),
            stability_status=exp.get("stability_status", "UNKNOWN"),
            se_delta=float(se) if se is not None and math.isfinite(float(se)) else None,
            uncertainty_method=exp.get("uncertainty_method"),
            power_stable_at_zero=power,
            power_label=label,
        ))
    result = _PowerSummaryResponse(
        prot_threshold=0.010,
        alpha=0.05,
        source=str(_POWER_EVIDENCE_PATH.relative_to(_POWER_EVIDENCE_PATH.parents[3])).replace("\\", "/"),
        experiments=items,
    )
    power_cache.set(_CACHE_KEY, result)
    response.headers["Cache-Control"] = f"max-age={power_cache.default_ttl}"
    response.headers["X-Cache"] = "MISS"
    return result


@router.get("/{experiment_id}", response_model=ExperimentSummaryResponse, summary="Retrieve experiment summary")
def get_experiment(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ExperimentSummaryResponse:
    """Retrieve summary metadata and status for a single experiment within the caller's tenant."""
    try:
        return service.get_experiment_summary(experiment_id, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


@router.post("/{experiment_id}/cancel", response_model=Dict[str, Any], summary="Cancel an active or queued experiment")
def cancel_experiment(
    experiment_id: str,
    request: Request,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> Dict[str, Any]:
    """Request cooperative cancellation of an active experiment owned by the caller's tenant."""
    req_id = request.headers.get("x-request-id")
    try:
        result = service.cancel_experiment(experiment_id, tenant_id=tenant.tenant_id)
        audit_log(
            action="experiment.cancel",
            tenant_id=tenant.tenant_id,
            resource_type="experiment",
            resource_id=experiment_id,
            outcome="success",
            request_id=req_id,
        )
        return result
    except KeyError:
        audit_log(
            action="experiment.cancel",
            tenant_id=tenant.tenant_id,
            resource_type="experiment",
            resource_id=experiment_id,
            outcome="failure",
            details={"error": "not_found"},
            request_id=req_id,
        )
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


@router.get("/{experiment_id}/status", response_model=ExperimentStatusResponse, summary="Query live status and progress")
def get_experiment_status(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ExperimentStatusResponse:
    """Query live execution status, representation counts, and latest event for a tenant's experiment."""
    try:
        return service.get_experiment_status(experiment_id, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


@router.get("/{experiment_id}/events", response_model=List[LifecycleEventResponse], summary="Retrieve lifecycle event timeline")
def get_experiment_events(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> List[LifecycleEventResponse]:
    """Retrieve chronological audit timeline of lifecycle state transitions for a tenant's experiment."""
    try:
        return service.get_lifecycle_events(experiment_id, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


@router.get("/{experiment_id}/artifacts", response_model=List[ArtifactMetadataResponse], summary="List experiment artifacts")
def list_experiment_artifacts(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> List[ArtifactMetadataResponse]:
    """List tenant-owned artifacts and checksums for an experiment without exposing filesystem paths."""
    try:
        return service.list_artifacts(experiment_id, tenant_id=tenant.tenant_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


@router.get(
    "/{experiment_id}/artifacts/{artifact_id}/download",
    summary="Download experiment artifact securely",
)
def download_experiment_artifact(
    experiment_id: str,
    artifact_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> FileResponse:
    """Stream an authenticated tenant-owned artifact after strict traversal and symlink checks."""
    try:
        info, resolved_path = service.resolve_artifact_download(
            exp_id=experiment_id,
            artifact_id=artifact_id,
            tenant_id=tenant.tenant_id,
        )
    except ArtifactIntegrityError:
        raise HTTPException(
            status_code=500,
            detail="Artifact integrity verification failed: stored checksum mismatch.",
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PermissionError:
        raise HTTPException(status_code=403, detail="Artifact access forbidden.")
    except (KeyError, FileNotFoundError):
        raise HTTPException(status_code=404, detail=f"Artifact '{artifact_id}' not found.")

    safe_name = "".join(c for c in info.filename if c.isalnum() or c in ".-_")[:120] or "artifact.bin"
    return FileResponse(
        path=str(resolved_path),
        media_type=info.content_type,
        filename=safe_name,
        headers={
            "X-Artifact-SHA256": info.sha256_checksum,
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "/{experiment_id}/replay",
    response_model=ReplayVerificationResponse,
    summary="Re-execute and cryptographically verify experiment reproducibility",
)
def replay_experiment(
    experiment_id: str,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ReplayVerificationResponse:
    """
    Re-execute an experiment from its stored manifest in an isolated worker process,
    verify RFC 8785 manifest hash integrity, and verify numerical parity within 1e-12.
    """
    try:
        return service.replay_experiment(
            exp_id=experiment_id,
            tenant_id=tenant.tenant_id,
            actor_user_id=tenant.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


def _redact_replay_job_for_api(job: ReplayJobStatusResponse) -> ReplayJobStatusResponse:
    """Strip internal server filesystem paths before serializing replay job status externally."""
    if job.workspace_path is None:
        return job
    return job.model_copy(update={"workspace_path": None})


@router.post(
    "/{experiment_id}/replay/jobs",
    response_model=ReplayJobStatusResponse,
    status_code=202,
    summary="Start asynchronous replay verification job",
)
def start_replay_job(
    experiment_id: str,
    request: Request,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ReplayJobStatusResponse:
    """Enqueue isolated replay execution and return immediately with pollable replay_id."""
    req_id = request.headers.get("x-request-id")
    try:
        result = _redact_replay_job_for_api(
            service.start_replay_job(
                exp_id=experiment_id,
                tenant_id=tenant.tenant_id,
                actor_user_id=tenant.user_id,
            )
        )
        audit_log(
            action="experiment.replay.start",
            tenant_id=tenant.tenant_id,
            resource_type="replay_job",
            resource_id=result.replay_id,
            outcome="success",
            details={"experiment_id": experiment_id},
            request_id=req_id,
        )
        return result
    except ValueError as exc:
        audit_log(
            action="experiment.replay.start",
            tenant_id=tenant.tenant_id,
            resource_type="replay_job",
            resource_id=None,
            outcome="failure",
            details={"experiment_id": experiment_id, "error": str(exc)},
            request_id=req_id,
        )
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")


@router.get(
    "/{experiment_id}/replay/jobs/{replay_id}",
    response_model=ReplayJobStatusResponse,
    summary="Poll asynchronous replay verification job status",
)
def get_replay_job_status(
    experiment_id: str,
    replay_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ReplayJobStatusResponse:
    """Retrieve live or completed status of an experiment replay verification job."""
    try:
        return _redact_replay_job_for_api(
            service.get_replay_job_status(
                exp_id=experiment_id,
                replay_id=replay_id,
                tenant_id=tenant.tenant_id,
            )
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Replay job '{replay_id}' not found.")


@router.post(
    "/{experiment_id}/replay/jobs/{replay_id}/cancel",
    response_model=ReplayJobStatusResponse,
    summary="Cancel an active asynchronous replay job",
)
def cancel_replay_job(
    experiment_id: str,
    replay_id: str,
    request: Request,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> ReplayJobStatusResponse:
    """Request safe termination of an active replay verification job."""
    req_id = request.headers.get("x-request-id")
    try:
        result = _redact_replay_job_for_api(
            service.cancel_replay_job(
                exp_id=experiment_id,
                replay_id=replay_id,
                tenant_id=tenant.tenant_id,
            )
        )
        audit_log(
            action="experiment.replay.cancel",
            tenant_id=tenant.tenant_id,
            resource_type="replay_job",
            resource_id=replay_id,
            outcome="success",
            details={"experiment_id": experiment_id},
            request_id=req_id,
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Replay job '{replay_id}' not found.")


@router.get(
    "/{experiment_id}/replays",
    response_model=List[ReplayJobStatusResponse],
    summary="List replay verification history for an experiment",
)
def list_replay_jobs(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> List[ReplayJobStatusResponse]:
    """List tenant-isolated replay jobs and terminal parity results for browser-refresh recovery."""
    try:
        return [
            _redact_replay_job_for_api(item)
            for item in service.list_replay_jobs(exp_id=experiment_id, tenant_id=tenant.tenant_id)
        ]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
