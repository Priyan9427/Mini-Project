"""
Evidence Configuration, Scientific Validation & Registry API Routes (`/api/v1/evidence`).

Exposes formal evidence configuration creation, scientific validity checks,
versioned registration, canonical baseline-vs-alternative comparisons, validation
rejection history, and gated experiment submission.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse

from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.schemas import (
    BaselineInvestigationCreateRequest,
    EvidenceConfigCompareRequest,
    EvidenceConfigDetailResponse,
    EvidenceConfigRegisterRequest,
    EvidenceConfigValidateRequest,
    EvidenceExperimentSubmitRequest,
    ExperimentCreateResponse,
    ExperimentEvidenceLinkResponse,
)
from oceanx.api.security.auth import (
    Role,
    TenantContext,
    get_current_tenant,
    require_role,
)
from oceanx.api.services.orchestration_service import (
    OrchestrationService,
    UnsupportedOnExperimentPathError,
)
from oceanx.oceanx_engine.evidence import (
    EvidenceComparisonReport,
    EvidenceValidationResult,
    RegisteredEvidenceConfig,
    RegistryValidationGateError,
)

router = APIRouter(prefix="/evidence", tags=["Evidence Configuration"])


def _validation_gate_error_response(exc: RegistryValidationGateError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "detail": str(exc),
            "error_type": "ScientificValidationRejected",
            "validation": exc.validation_result.model_dump(),
        },
    )


@router.post(
    "/investigations/baseline",
    response_model=RegisteredEvidenceConfig,
    status_code=201,
    summary="Define investigation and register baseline EvidenceConfigSpec",
)
def define_baseline_investigation(
    req: BaselineInvestigationCreateRequest,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
):
    """Define a scientific investigation and validate + register its baseline configuration."""
    try:
        return service.define_baseline_investigation(req, tenant_id=tenant.tenant_id)
    except RegistryValidationGateError as exc:
        return _validation_gate_error_response(exc)


@router.post(
    "/configurations/validate",
    response_model=EvidenceValidationResult,
    summary="Validate a proposed EvidenceConfigSpec against scientific validity rules",
)
def validate_evidence_configuration(
    req: EvidenceConfigValidateRequest,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> EvidenceValidationResult:
    """
    Evaluate spatial, temporal, depth, sampling, source composition, and comparability rules.
    Returns VALID, WARNING, UNSUPPORTED, NOT_COMPARABLE, or INVALID with explicit reasons.
    """
    try:
        return service.validate_evidence_configuration(
            req,
            tenant_id=tenant.tenant_id,
            record_history=req.record_history and (tenant.role in (Role.ADMIN, Role.RESEARCHER)),
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.post(
    "/configurations",
    response_model=RegisteredEvidenceConfig,
    status_code=201,
    summary="Validate and register a versioned EvidenceConfigSpec",
)
def register_evidence_configuration(
    req: EvidenceConfigRegisterRequest,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
):
    """
    Validate and persist a baseline, alternative, or standalone configuration version.
    Rejects scientifically invalid, unsupported, or non-comparable proposals with HTTP 422
    while retaining the rejection record in validation history.
    """
    try:
        return service.register_evidence_configuration(req, tenant_id=tenant.tenant_id)
    except RegistryValidationGateError as exc:
        return _validation_gate_error_response(exc)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.get(
    "/configurations",
    response_model=List[RegisteredEvidenceConfig],
    summary="List registered evidence configurations",
)
def list_evidence_configurations(
    parent_baseline_id: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    outcome: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> List[RegisteredEvidenceConfig]:
    """List latest version of each registered evidence configuration for the caller's tenant."""
    return service.list_evidence_configurations(
        tenant_id=tenant.tenant_id,
        parent_baseline_id=parent_baseline_id,
        role=role,
        outcome=outcome,
        limit=limit,
    )


@router.post(
    "/configurations/compare",
    response_model=EvidenceComparisonReport,
    summary="Compare two registered evidence configurations",
)
def compare_evidence_configurations(
    req: EvidenceConfigCompareRequest,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> EvidenceComparisonReport:
    """
    Compare two configurations canonically, distinguishing a new representation of
    the same evidence from a genuinely different evidence composition.
    """
    try:
        return service.compare_evidence_configurations(req, tenant_id=tenant.tenant_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.get(
    "/configurations/{config_id}",
    response_model=EvidenceConfigDetailResponse,
    summary="Retrieve a registered configuration, its versions, and validation history",
)
def get_evidence_configuration(
    config_id: str,
    version: Optional[int] = Query(default=None, ge=1),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> EvidenceConfigDetailResponse:
    """Retrieve a registered configuration version, version timeline, and validation audit history."""
    try:
        return service.get_evidence_configuration_detail(
            config_id,
            tenant_id=tenant.tenant_id,
            version=version,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.get(
    "/configurations/{config_id}/validations",
    response_model=List[EvidenceValidationResult],
    summary="Inspect validation history and rejection reasons for a configuration ID",
)
def get_evidence_validation_history(
    config_id: str,
    limit: int = Query(default=100, ge=1, le=500),
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> List[EvidenceValidationResult]:
    """Return full validation audit history (including rejected proposals) for `config_id`."""
    return service.get_evidence_validation_history(
        config_id,
        tenant_id=tenant.tenant_id,
        limit=limit,
    )


@router.post(
    "/experiments",
    response_model=ExperimentCreateResponse,
    status_code=202,
    summary="Launch a stability experiment from validated registered evidence configurations",
)
def submit_registered_evidence_experiment(
    req: EvidenceExperimentSubmitRequest,
    tenant: TenantContext = Depends(require_role(Role.ADMIN, Role.RESEARCHER)),
    service: OrchestrationService = Depends(get_orchestration_service),
):
    """
    Re-validate a registered baseline and registered alternative configurations and enqueue
    execution. Blocks invalid, unsupported, or non-comparable configurations with HTTP 422.
    """
    try:
        return service.submit_registered_experiment(req, tenant_id=tenant.tenant_id)
    except RegistryValidationGateError as exc:
        return _validation_gate_error_response(exc)
    except UnsupportedOnExperimentPathError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))


@router.get(
    "/experiments/{experiment_id}/links",
    response_model=List[ExperimentEvidenceLinkResponse],
    summary="Retrieve registered EvidenceConfigSpec links for an experiment",
)
def get_experiment_evidence_links(
    experiment_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    service: OrchestrationService = Depends(get_orchestration_service),
) -> List[ExperimentEvidenceLinkResponse]:
    """Return registered evidence configurations linked to each representation of an experiment."""
    try:
        return service.get_experiment_evidence_links(experiment_id, tenant_id=tenant.tenant_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Experiment '{experiment_id}' not found.")
