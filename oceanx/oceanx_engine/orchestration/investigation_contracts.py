"""
Typed contracts for OceanX Implementation 03:
Controlled Investigation Orchestration and Repeated Analysis Engine.

Defines strict contracts for:
- Fixed baseline finding capture (`BaselineFindingRecord`)
- Locked statistical methodology enforcement (`AnalysisProcedureLock`)
- Structured 7-way failure & inconclusiveness classification (`InvestigationRunOutcome`)
- Scheduling & retry policy (`SchedulePolicy`, `ScheduleProgressSnapshot`)
- Full per-run and investigation reproducibility lineage (`ReproducibilityLineage`)
- API / engine result payloads (`ControlledInvestigationResult`, `InvestigationReplayVerification`)
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256


ORCHESTRATION_ENGINE_VERSION = "0.6.0-impl03"
ANALYSIS_ENGINE_VERSION = "HarmonicRegression v2.1.0"

# Default wall-clock ceiling for a full controlled-investigation schedule (seconds).
_DEFAULT_ANALYSIS_TIMEOUT_S: float = 600.0
# Default wall-clock ceiling for a single alternative run within a schedule (seconds).
_DEFAULT_PER_RUN_TIMEOUT_S: float = 120.0


class InvestigationRunOutcome(str, Enum):
    """
    Explicit 7-way outcome taxonomy distinguishing valid findings,
    statistical inconclusiveness, and every distinct failure mode.
    """

    SUCCESS = "SUCCESS"
    INVALID_CONFIGURATION = "INVALID_CONFIGURATION"
    INSUFFICIENT_OBSERVATIONS = "INSUFFICIENT_OBSERVATIONS"
    DATA_INGESTION_FAILURE = "DATA_INGESTION_FAILURE"
    ANALYSIS_FAILURE = "ANALYSIS_FAILURE"
    STATISTICAL_INCONCLUSIVE = "STATISTICAL_INCONCLUSIVE"
    UNSUPPORTED_ANALYSIS = "UNSUPPORTED_ANALYSIS"


NON_RETRYABLE_OUTCOMES: frozenset[InvestigationRunOutcome] = frozenset(
    {
        InvestigationRunOutcome.SUCCESS,
        InvestigationRunOutcome.INVALID_CONFIGURATION,
        InvestigationRunOutcome.INSUFFICIENT_OBSERVATIONS,
        InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
        InvestigationRunOutcome.UNSUPPORTED_ANALYSIS,
    }
)


class AnalysisProcedureLock(BaseModel):
    """
    Immutable statistical methodology lock guaranteeing every alternative
    representation is evaluated using the exact same core investigation procedure.
    """

    model_config = ConfigDict(protected_namespaces=())

    analysis_method: str = "harmonic_regression_hac_mbb"
    model_specification: str = "model_a"
    uncertainty_method: str = "method_a_pmbb_auto"
    comparison_method: str = "schuirmann_tost_pmbb"
    statistical_parameters: Dict[str, Any] = Field(default_factory=dict)
    analysis_version: str = ANALYSIS_ENGINE_VERSION
    lock_sha256: str = ""

    def finalize_hash(self) -> "AnalysisProcedureLock":
        payload = self.model_dump(exclude={"lock_sha256"})
        self.lock_sha256 = compute_canonical_sha256(payload)
        return self


class BaselineFindingRecord(BaseModel):
    """
    Canonical reference finding generated from the baseline EvidenceConfigSpec
    against which all validated alternative representations are compared.
    """

    finding_id: str
    investigation_id: str
    research_question: str = ""

    @field_validator("research_question", mode="before")
    @classmethod
    def _coerce_none_rq(cls, v: object) -> str:
        return "" if v is None else v
    target_variables: List[str] = Field(default_factory=lambda: ["sst"])
    dataset_identifiers: Dict[str, Any] = Field(default_factory=dict)
    evidence_configuration: Dict[str, Any] = Field(default_factory=dict)
    analysis_method: str = "harmonic_regression_hac_mbb"
    statistical_parameters: Dict[str, Any] = Field(default_factory=dict)
    finding_direction: Literal["warming", "cooling", "neutral"]
    effect_estimate: Dict[str, Optional[float]] = Field(default_factory=dict)
    uncertainty_information: Dict[str, Any] = Field(default_factory=dict)
    sample_size: Dict[str, Optional[int]] = Field(default_factory=dict)
    temporal_and_spatial_coverage: Dict[str, Any] = Field(default_factory=dict)
    analysis_version: str = ANALYSIS_ENGINE_VERSION
    provenance_references: Dict[str, Any] = Field(default_factory=dict)
    canonical_sha256: str = ""

    def finalize_hash(self) -> "BaselineFindingRecord":
        payload = self.model_dump(exclude={"canonical_sha256"})
        self.canonical_sha256 = compute_canonical_sha256(payload)
        return self


class ReproducibilityLineage(BaseModel):
    """Complete deterministic lineage tying configuration, dataset, transformation, and analysis."""

    model_config = ConfigDict(protected_namespaces=())

    baseline_config_id: str
    baseline_config_version: int
    baseline_config_hash: str
    alternative_config_id: str
    alternative_config_version: int
    alternative_config_hash: str
    dataset_id: str
    dataset_version: str
    dataset_sha256: str
    is_synthetic: bool
    transformation_id: Optional[str] = None
    transformation_version: Optional[str] = None
    transformation_hash: Optional[str] = None
    input_data_sha256: Optional[str] = None
    output_data_sha256: Optional[str] = None
    analysis_version: str = ANALYSIS_ENGINE_VERSION
    model_specification: str = "model_a"
    uncertainty_method: str = "method_a_pmbb_auto"
    statistical_parameters: Dict[str, Any] = Field(default_factory=dict)
    global_seed: int
    derived_rep_seed: int
    derived_paired_seed: Optional[int] = None
    sampling_seed: Optional[int] = None
    lineage_sha256: str = ""

    def finalize_hash(self) -> "ReproducibilityLineage":
        payload = self.model_dump(exclude={"lineage_sha256"})
        self.lineage_sha256 = compute_canonical_sha256(payload)
        return self


class SchedulePolicy(BaseModel):
    """Bounded execution scheduler policy with retry, timeout, and resource limits."""

    execution_mode: Literal["sequential", "parallel"] = "sequential"
    max_workers: int = Field(default=2, ge=1, le=8)
    max_retries: int = Field(default=0, ge=0, le=3)
    max_runs: int = Field(default=24, ge=1, le=100)
    max_cell_timesteps: int = Field(default=50_000_000, ge=1000)
    per_run_timeout_seconds: Optional[float] = Field(default=_DEFAULT_PER_RUN_TIMEOUT_S, gt=0)
    total_timeout_seconds: Optional[float] = Field(default=_DEFAULT_ANALYSIS_TIMEOUT_S, gt=0)
    continue_on_error: bool = True


class ScheduleProgressSnapshot(BaseModel):
    """Live or terminal run-level scheduling progress counts."""

    total_runs: int = 0
    completed_runs: int = 0
    succeeded_runs: int = 0
    inconclusive_runs: int = 0
    failed_runs: int = 0
    unsupported_runs: int = 0
    insufficient_obs_runs: int = 0
    invalid_config_runs: int = 0
    cancelled_runs: int = 0
    pending_runs: int = 0
    total_duration_ms: float = 0.0


class AlternativeRunRecord(BaseModel):
    """Structured per-configuration run record preserving partial and failure diagnostics."""

    run_id: str
    investigation_id: str
    rep_id: str
    role: Literal["baseline", "alternative"]
    config_id: str
    config_version: int
    config_hash: str
    parent_config_id: Optional[str] = None
    changed_dimensions: List[str] = Field(default_factory=list)
    transformation_id: Optional[str] = None
    transformation_hash: Optional[str] = None
    outcome_status: InvestigationRunOutcome
    stability_status: Optional[str] = None
    finding_direction: Optional[str] = None
    effect_estimate: Optional[float] = None
    delta_trend: Optional[float] = None
    uncertainty_se: Optional[float] = None
    paired_se: Optional[float] = None
    effective_se: Optional[float] = None
    independent_se_diff: Optional[float] = None
    se_method: Optional[str] = None
    paired_ci_90: Optional[List[float]] = None
    paired_ci_95: Optional[List[float]] = None
    tost_p_value: Optional[float] = None
    sample_size: Optional[int] = None
    #: What was compared: calendar/spatial relationship, shared timesteps, paired SE or not.
    paired_support_summary: Optional[Dict[str, Any]] = None
    attempt_count: int = 1
    duration_ms: float = 0.0
    worker_id: str = "main"
    validation_outcome: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    lineage: Optional[ReproducibilityLineage] = None
    started_at_utc: str
    completed_at_utc: Optional[str] = None


class ControlledInvestigationResult(BaseModel):
    """Top-level result for a controlled multidimensional stability investigation."""

    investigation_id: str
    name: str
    research_question: str = ""

    @field_validator("research_question", mode="before")
    @classmethod
    def _coerce_none_rq(cls, v: object) -> str:
        return "" if v is None else v
    tenant_id: str
    status: str
    execution_mode: Literal["sequential", "parallel"]
    baseline_config_id: Optional[str] = None
    alternative_config_ids: List[str] = Field(default_factory=list)
    schedule_policy: SchedulePolicy
    progress: ScheduleProgressSnapshot
    analysis_lock: AnalysisProcedureLock
    baseline_finding: Optional[BaselineFindingRecord] = None
    runs: List[AlternativeRunRecord] = Field(default_factory=list)
    overall_stability: Optional[str] = None
    rsi_score: Optional[float] = None
    execution_metadata_comparison: List[Dict[str, Any]] = Field(default_factory=list)
    lineage_sha256: Optional[str] = None
    error_message: Optional[str] = None
    latest_replay_verification: Optional["InvestigationReplayVerification"] = None
    replay_history: List["InvestigationReplayVerification"] = Field(default_factory=list)
    is_synthetic: bool = False
    global_seed: int = 42
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    created_at_utc: str
    started_at_utc: Optional[str] = None
    completed_at_utc: Optional[str] = None
    duration_seconds: Optional[float] = None


class InvestigationReplayVerification(BaseModel):
    """Cryptographic and numerical parity report when replaying a controlled investigation."""

    replay_id: Optional[str] = None
    idempotency_key: Optional[str] = None
    investigation_id: str
    replay_verified: bool
    replay_tier: Literal["EXACT_REPLAY", "COMPATIBLE_REPLAY", "FAILED_MISMATCH", "UNAVAILABLE"] = "EXACT_REPLAY"
    baseline_parity_verified: bool
    run_parity_verified: bool
    classification_parity_verified: bool
    lineage_hash_verified: bool
    max_abs_diff: float
    unavailability_reason: Optional[str] = None
    details: Dict[str, Any] = Field(default_factory=dict)
    verified_at_utc: str


class PlatformEvaluationSummary(BaseModel):
    """Combined synthetic ground-truth benchmark & real-data operational evaluation."""

    synthetic_benchmark: Dict[str, Any] = Field(default_factory=dict)
    real_data_summary: Dict[str, Any] = Field(default_factory=dict)
    workflow_comparison: List[Dict[str, str]] = Field(default_factory=list)
    evidence_separation_note: str = (
        "Synthetic ground-truth benchmarks evaluate classifier and attribution accuracy under controlled scenarios "
        "and must never be presented as empirical accuracy on real ocean observations."
    )
