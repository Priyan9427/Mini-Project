"""
Pydantic API Request and Response Schemas for the OceanX Platform.
"""

from datetime import date
from typing import Any, Dict, List, Literal, Optional, Tuple
from oceanx._version import __version__, __api_version__, __schema_version__
from oceanx.oceanx_engine.evidence.registry import (
    EvidenceComparisonReport,
    RegisteredEvidenceConfig,
)
from oceanx.oceanx_engine.evidence.schemas import EvidenceConfigSpec
from oceanx.oceanx_engine.evidence.validator import EvidenceValidationResult
from oceanx.oceanx_engine.representation.generators import (
    GenerationProtocolRequest,
    GenerationProtocolSummary,
    TransformationProvenanceRecord,
    TransformationReplayReport,
)
from oceanx.oceanx_engine.orchestration.manifest import (
    SUPPORTED_SPATIAL_ALTERNATIVES,
    SUPPORTED_TEMPORAL_ALTERNATIVES,
    validate_domain_spatial_compatibility,
)
from oceanx.oceanx_engine.representation.subdomain import (
    SpatialSubdomainValidationError,
    validate_spatial_subdomain_bbox,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Standard Error Response Schemas
# ---------------------------------------------------------------------------

class ErrorDetail(BaseModel):
    """Machine-readable detail block included in every error response."""

    code: str = Field(
        description="Machine-readable error code (e.g. 'NOT_FOUND', 'VALIDATION_ERROR')"
    )
    message: str = Field(description="Human-readable error message")
    request_id: Optional[str] = Field(
        default=None,
        description="Request correlation ID for log tracing",
    )
    field: Optional[str] = Field(
        default=None,
        description="Dot-separated field path for validation errors",
    )


class ErrorResponse(BaseModel):
    """Canonical API error envelope returned for all 4xx / 5xx responses."""

    error: ErrorDetail


# ---------------------------------------------------------------------------


class HealthResponse(BaseModel):
    """System health check response."""
    status: Literal["healthy", "degraded", "unhealthy"] = "healthy"
    timestamp_utc: str
    version: str = __version__
    scientific_engine: str = "OceanX V2 Stability Engine"
    db_status: Literal["ok", "unavailable", "unknown"] = "unknown"
    uptime_seconds: Optional[float] = None
    details: Dict[str, Any] = Field(default_factory=dict)


class VersionResponse(BaseModel):
    """Detailed version and runtime environment metadata."""
    version: str = __version__
    api_version: str = __api_version__
    db_schema_version: int = __schema_version__
    scientific_engine: str = "OceanX V2 Stability Engine"
    api_prefix: str = "/api/v1"
    python_version: str
    platform: str
    supported_representations: List[str] = Field(
        default_factory=lambda: ["REP_0", "REP_1", "REP_2", "REP_3", "REP_4"]
    )
    supported_temporal_resolutions: List[str] = Field(
        default_factory=lambda: ["daily", "weekly", "monthly"]
    )
    supported_spatial_resolutions: List[float] = Field(
        default_factory=lambda: [0.25, 0.50, 1.00]
    )
    default_prot_threshold: float = Field(
        default=0.010,
        description="Default PROT stability threshold (±°C/yr).  Overridable via OCEANX_PROT_THRESHOLD.",
    )
    default_bootstrap_replications: int = Field(
        default=200,
        description="Default number of bootstrap replications.  Overridable via OCEANX_BOOTSTRAP_B.",
    )
    default_model_specification: str = "model_a"
    dev_mode: bool = Field(
        default=False,
        description="Whether the server is running with development credentials enabled.",
    )
    scientific_governance: Dict[str, str] = Field(
        default_factory=lambda: {
            "overall_status": "INCONCLUSIVE",
            "calibration_status": "CALIBRATION_ACCEPTED",
            "rsi_status": "PROVISIONAL",
        }
    )


class DatasetVariable(BaseModel):
    """Specification of an observational variable."""
    name: str
    units: str
    description: str
    standard_name: str


class DatasetInfoResponse(BaseModel):
    """Authoritative metadata describing the frozen NOAA OISST v2.1 Bay of Bengal dataset."""
    dataset_id: str = "noaa_oisst_v21_bob"
    dataset_name: str = "NOAA Daily Optimum Interpolation SST (OISST) v2.1"
    product_type: str = "AVHRR-only Daily"
    version: str = "v02r01"
    provider: str = "NOAA National Centers for Environmental Information (NCEI)"
    study_domain: str = "Bay of Bengal (5°N–15°N, 80°E–90°E)"
    observation_level_note: str = (
        "Unavailable for in-situ or depth-resolved profiles within OISST (gridded L4 satellite SST baseline; "
        "ARGO/RAMA datasets available separately under /api/v1/sources; cross-sensor TOST unsupported)"
    )
    temporal_range: Dict[str, str] = Field(
        default_factory=lambda: {"start_date": "2021-01-01", "end_date": "2025-12-31"}
    )
    bounding_box: Dict[str, float] = Field(
        default_factory=lambda: {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
    )
    spatial_resolution: float = 0.25
    variables: List[DatasetVariable] = Field(
        default_factory=lambda: [
            DatasetVariable(name="sst", units="°C", description="Sea Surface Temperature", standard_name="sea_surface_temperature"),
            DatasetVariable(name="anom", units="°C", description="Daily SST Anomaly relative to 1971-2000 base", standard_name="sea_surface_temperature_anomaly"),
            DatasetVariable(name="err", units="°C", description="Estimated formal interpolation standard error", standard_name="sea_surface_temperature_error"),
            DatasetVariable(name="ice", units="fraction", description="Sea ice concentration fraction", standard_name="sea_ice_area_fraction"),
        ]
    )
    effective_ocean_area_km2: float
    total_grid_cells: int
    admitted_ocean_cells: int
    excluded_land_cells: int
    mask_source: str = "Official NOAA landsea mask (lsmask.oisst.nc)"
    area_weighting_method: str = "Exact spherical quadrangle authalic boundary areas (R = 6371.0072 km)"


class CoverageTimePoint(BaseModel):
    """Single date coverage record."""
    date: str
    valid_ocean_area_km2: float
    coverage_percentage: float
    n_valid_cells: int
    source_file: Optional[str] = None
    sha256_checksum: Optional[str] = None


class DatasetCoverageResponse(BaseModel):
    """Authoritative observational coverage and missing data accounting over the study domain."""
    study_period_start: str
    study_period_end: str
    total_expected_days: int
    unique_available_valid_dates: int
    missing_date_count: int
    missing_dates: List[str] = Field(default_factory=list)
    invalid_file_count: int = 0
    invalid_files: List[str] = Field(default_factory=list)
    duplicate_file_count: int = 0
    duplicate_dates: List[str] = Field(default_factory=list)
    out_of_period_file_count: int = 0
    out_of_period_files: List[str] = Field(default_factory=list)
    temporal_coverage_pct: float
    mean_spatial_coverage_pct: float
    is_complete_archive: bool
    effective_ocean_area_km2: float
    total_ocean_cells: int
    coverage_timeseries: List[CoverageTimePoint] = Field(default_factory=list)
    cache_manifest_present: bool = False
    manifest_checksum_count: int = 0
    sample_checksums: Dict[str, str] = Field(default_factory=dict)

    # Backward compatibility aliases
    overall_mean_coverage_pct: float
    sample_timesteps: int


class RepresentationInfo(BaseModel):
    """Metadata describing a supported scientific representation."""
    id: str
    name: str
    temporal_resolution: Literal["daily", "weekly", "monthly"]
    spatial_resolution: float
    description: str
    min_valid_fraction: float = 0.50
    is_baseline: bool = False
    status: Literal["SUPPORTED", "UNSUPPORTED", "PLANNED"] = "SUPPORTED"
    dimension: Literal[
        "baseline",
        "temporal_resolution",
        "spatial_resolution",
        "sampling_density",
        "temporal_window",
        "spatial_subdomain",
        "depth_regime",
        "source_composition",
    ] = "baseline"
    sampling_density: float = 1.0
    sampling_strategy: Optional[str] = None
    capability_notes: Optional[str] = None


class RepresentationsListResponse(BaseModel):
    """List of supported and documented representations across spatial, temporal, and sampling dimensions."""
    representations: List[RepresentationInfo]


class AnalysisSpecificationInput(BaseModel):
    """User-configurable statistical parameters within approved scientific guardrails."""
    model_config = ConfigDict(protected_namespaces=())

    harmonic_period_days: float = Field(default=365.25, ge=300.0, le=400.0)
    min_observations: int = Field(default=30, ge=4, le=1000)
    bootstrap_replications: int = Field(default=500, ge=10, le=1000, description="Bootstrap replications for CI estimation. 500 is statistically well-powered; 200 was the original pilot value.")
    prot_threshold: float = Field(
        default=0.010,
        ge=0.001,
        le=0.100,
        description=(
            "PROT equivalence margin in °C/year. "
            "Derivation: GCOS SST accuracy requirement is 0.1 K per pixel. For the Bay of Bengal "
            "domain (~1517 ocean cells), spatial averaging reduces pixel noise by 1/√1517 ≈ 0.026, "
            "giving ~0.0026 °C for a single daily mean. Annualising with daily HAC uncertainty "
            "(SE ≈ 0.025 °C/yr at N=1826) suggests a practical detection threshold of ~0.010 °C/yr "
            "— consistent with GCOS SDR-011 (0.010 °C/yr climate-trend stability requirement). "
            "This derivation is exploratory; a formal Bayesian PROT derivation is future work."
        ),
    )
    operational_phase_cutoff: float = Field(default=0.05, ge=0.01, le=0.50, description="Phase cutoff in °C")
    model_specification: Literal["model_a", "model_b"] = Field(
        default="model_a",
        description="Seasonal model: 'model_a' (annual cycle) or 'model_b' (annual and semiannual cycles)",
    )
    evaluate_seasonal_diagnostic: bool = Field(default=True, description="Execute validated sieve bootstrap seasonal diagnostic")
    seasonal_diagnostic_alpha: float = Field(default=0.01, ge=0.001, le=0.10)
    min_semiannual_amplitude: float = Field(
        default=0.05,
        ge=0.01,
        le=0.50,
        description="Exploratory unapproved semiannual amplitude reference in °C (non-gating; informational only)",
    )
    seasonal_diagnostic_bootstraps: int = Field(default=4999, ge=99, le=20000)
    seasonal_diagnostic_seed: int = Field(default=42, ge=0, le=2147483647, description="Random seed for seasonal diagnostic sieve bootstrap")


class SpatialSubdomainInput(BaseModel):
    """Explicit nested geographic subdomain of the requested baseline domain."""

    lat_min: float = Field(ge=-90.0, le=90.0)
    lat_max: float = Field(ge=-90.0, le=90.0)
    lon_min: float = Field(ge=-180.0, le=360.0)
    lon_max: float = Field(ge=-180.0, le=360.0)

    @model_validator(mode="after")
    def validate_ordering(self) -> "SpatialSubdomainInput":
        if self.lat_max <= self.lat_min:
            raise ValueError(
                f"Subdomain lat_max ({self.lat_max}) must be strictly greater than lat_min ({self.lat_min})."
            )
        if self.lon_max <= self.lon_min:
            raise ValueError(
                f"Subdomain lon_max ({self.lon_max}) must be strictly greater than lon_min ({self.lon_min})."
            )
        return self


_CONTROL_CHAR_RE = None


def _reject_control_chars(v: Optional[str], field: str) -> Optional[str]:
    """Reject strings containing null bytes, invisible Unicode, or BiDi override characters."""
    if v is None:
        return v
    for c in v:
        cp = ord(c)
        if cp == 0:
            raise ValueError(f"{field} must not contain null bytes.")
        # C0 controls (except tab/newline/CR acceptable in descriptions)
        if cp < 0x20 and cp not in (0x09, 0x0A, 0x0D):
            raise ValueError(f"{field} must not contain control characters (U+{cp:04X}).")
        # C1 controls
        if 0x7F <= cp <= 0x9F:
            raise ValueError(f"{field} must not contain control characters (U+{cp:04X}).")
        # BiDi override/isolate characters (visual spoofing)
        if cp in (0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069):
            raise ValueError(f"{field} must not contain Unicode BiDi override characters (U+{cp:04X}).")
        # Zero-width and invisible formatting characters
        if cp in (0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0x2060, 0xFEFF, 0xFFFC, 0xFFFD):
            raise ValueError(f"{field} must not contain invisible Unicode characters (U+{cp:04X}).")
    return v


def _require_non_whitespace(v: str, field: str) -> str:
    """Reject strings that are entirely whitespace."""
    if v is not None and not v.strip():
        raise ValueError(f"{field} must contain at least one non-whitespace character.")
    return v


class ExperimentCreateRequest(BaseModel):
    """Request to create and execute a representation stability experiment."""
    name: str = Field(default="OceanX Bay of Bengal Stability Experiment", min_length=3, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000, description="Optional researcher experiment description")
    research_question: Optional[str] = Field(default=None, max_length=500, description="Optional scientific research question")

    @field_validator("name", "description", "research_question", mode="before")
    @classmethod
    def reject_control_characters(cls, v: Optional[str], info) -> Optional[str]:
        v = _reject_control_chars(v, info.field_name)
        if info.field_name == "name" and isinstance(v, str):
            _require_non_whitespace(v, info.field_name)
        return v
    start_date: str = Field(default="2021-01-01", pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(default="2025-12-31", pattern=r"^\d{4}-\d{2}-\d{2}$")
    lat_min: float = Field(default=5.0, ge=-90.0, le=90.0)
    lat_max: float = Field(default=15.0, ge=-90.0, le=90.0)
    lon_min: float = Field(default=80.0, ge=-180.0, le=360.0)
    lon_max: float = Field(default=90.0, ge=-180.0, le=360.0)
    analysis_spec: Optional[AnalysisSpecificationInput] = Field(default_factory=AnalysisSpecificationInput)
    global_seed: int = Field(default=42, ge=0, description="Global random seed for all bootstrap and sampling operations")
    use_fast_synthetic: bool = Field(
        default=False,
        description="Run fast synthetic dataset for interactive demonstration / test speed"
    )
    temporal_resolutions: Optional[List[Literal["weekly", "monthly"]]] = Field(
        default=None,
        description="Selected alternative temporal resolutions (subset of ['weekly', 'monthly'])",
    )
    spatial_resolutions: Optional[List[float]] = Field(
        default=None,
        description="Selected alternative spatial resolutions in degrees (subset of [0.50, 1.00])",
    )
    sampling_densities: Optional[List[float]] = Field(
        default=None,
        description="Selected sampling density retention fractions strictly inside (0.0, 1.0), e.g. [0.75, 0.50, 0.25]",
    )
    spatial_subdomains: Optional[List[SpatialSubdomainInput]] = Field(
        default=None,
        description=(
            "Selected nested geographic subdomains in cell-edge coordinates. Each subdomain must be "
            "strictly nested within the requested domain, aligned to the native 0.25° grid, and "
            "strictly smaller than the full domain."
        ),
    )
    sampling_strategy: Literal["stratified_observation", "spatial_pixel", "temporal_random"] = Field(
        default="stratified_observation",
        description="Deterministic sampling strategy applied when sampling_densities are specified",
    )
    sampling_seed: Optional[int] = Field(
        default=None,
        ge=0,
        description="Deterministic seed for observational sampling (defaults to global_seed)",
    )
    seasonal_selections: Optional[List[List[int]]] = Field(
        default=None,
        description=(
            "Seasonal window selections for temporal_window dimension. Each entry is a list of "
            "month numbers (1=Jan, 12=Dec). E.g. [[6,7,8,9]] for JJAS, [[12,1,2]] for DJF. "
            "Each selection produces one alternative representation."
        ),
    )
    baseline_config_id: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=200,
        description="Optional registered baseline EvidenceConfigSpec ID to bind to this experiment",
    )
    registered_config_ids: Optional[List[str]] = Field(
        default=None,
        description="Optional registered alternative EvidenceConfigSpec IDs (each 1–200 chars) validated prior to execution",
    )

    @field_validator("spatial_resolutions")
    @classmethod
    def validate_spatial_resolutions(cls, v: Optional[List[float]]) -> Optional[List[float]]:
        if v is None:
            return None
        dedup: List[float] = []
        for val in v:
            r = round(float(val), 2)
            if r not in SUPPORTED_SPATIAL_ALTERNATIVES:
                raise ValueError(
                    f"Unsupported alternative spatial resolution {val}. Allowed: {SUPPORTED_SPATIAL_ALTERNATIVES}."
                )
            if r not in dedup:
                dedup.append(r)
        return dedup

    @field_validator("temporal_resolutions")
    @classmethod
    def validate_temporal_resolutions(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return None
        dedup: List[str] = []
        for val in v:
            s = str(val).strip().lower()
            if s not in SUPPORTED_TEMPORAL_ALTERNATIVES:
                raise ValueError(
                    f"Unsupported alternative temporal resolution {val!r}. Allowed: {SUPPORTED_TEMPORAL_ALTERNATIVES}."
                )
            if s not in dedup:
                dedup.append(s)
        return dedup

    @field_validator("sampling_densities")
    @classmethod
    def validate_sampling_densities(cls, v: Optional[List[float]]) -> Optional[List[float]]:
        if v is None:
            return None
        dedup: List[float] = []
        for val in v:
            d = round(float(val), 4)
            if d <= 0.0 or d >= 1.0:
                raise ValueError(
                    f"Alternative sampling_density must be strictly within (0.0, 1.0), got {val}."
                )
            if d not in dedup:
                dedup.append(d)
        return dedup

    @field_validator("spatial_subdomains")
    @classmethod
    def validate_spatial_subdomain_list(
        cls,
        v: Optional[List[SpatialSubdomainInput]],
    ) -> Optional[List[SpatialSubdomainInput]]:
        if v is None:
            return None
        dedup: List[SpatialSubdomainInput] = []
        seen: set = set()
        for item in v:
            key = (item.lat_min, item.lat_max, item.lon_min, item.lon_max)
            if key not in seen:
                seen.add(key)
                dedup.append(item)
        return dedup

    @field_validator("seasonal_selections")
    @classmethod
    def validate_seasonal_selections(
        cls, v: Optional[List[List[int]]]
    ) -> Optional[List[List[int]]]:
        if v is None:
            return None
        for window in v:
            if not window:
                raise ValueError("Each seasonal selection must contain at least one month number.")
            for month in window:
                if month < 1 or month > 12:
                    raise ValueError(
                        f"Invalid month number {month} in seasonal selection. "
                        "Month numbers must be in [1, 12] (1=Jan, 12=Dec)."
                    )
        return v

    @model_validator(mode="after")
    def validate_multidim_configuration(self) -> "ExperimentCreateRequest":
        s_list = (
            self.spatial_resolutions
            if self.spatial_resolutions is not None
            else list(SUPPORTED_SPATIAL_ALTERNATIVES)
        )
        sub_list = self.spatial_subdomains if self.spatial_subdomains is not None else []
        if (
            self.temporal_resolutions is not None
            or self.spatial_resolutions is not None
            or self.sampling_densities is not None
            or self.spatial_subdomains is not None
        ):
            t_len = len(self.temporal_resolutions) if self.temporal_resolutions is not None else len(SUPPORTED_TEMPORAL_ALTERNATIVES)
            d_len = len(self.sampling_densities) if self.sampling_densities is not None else 0
            if t_len + len(s_list) + d_len + len(sub_list) == 0:
                raise ValueError(
                    "At least one alternative representation must be selected across temporal_resolutions, "
                    "spatial_resolutions, sampling_densities, or spatial_subdomains."
                )
        if s_list:
            validate_domain_spatial_compatibility(
                self.lat_min, self.lat_max, self.lon_min, self.lon_max, s_list
            )
        baseline_bbox = {
            "lat_min": float(self.lat_min),
            "lat_max": float(self.lat_max),
            "lon_min": float(self.lon_min),
            "lon_max": float(self.lon_max),
        }
        for idx, sub in enumerate(sub_list):
            try:
                validate_spatial_subdomain_bbox(
                    {
                        "lat_min": sub.lat_min,
                        "lat_max": sub.lat_max,
                        "lon_min": sub.lon_min,
                        "lon_max": sub.lon_max,
                    },
                    baseline_bbox,
                )
            except SpatialSubdomainValidationError as exc:
                raise ValueError(f"spatial_subdomains[{idx}] is invalid: {exc}") from exc
        return self

    @field_validator("start_date")
    @classmethod
    def validate_start_date_format(cls, v: str) -> str:
        d = date.fromisoformat(v)
        if d < date(2021, 1, 1):
            raise ValueError(
                f"start_date ({v}) is before the Bay of Bengal OISST archive start date (2021-01-01). "
                "No data is available before 2021-01-01 for this study domain."
            )
        if d > date(2035, 12, 31):
            raise ValueError(
                f"start_date ({v}) is implausibly far in the future. "
                "The Bay of Bengal archive covers 2021-01-01 to 2025-12-31."
            )
        return v

    @field_validator("end_date")
    @classmethod
    def validate_dates(cls, v: str, info) -> str:
        end_dt = date.fromisoformat(v)
        start_date = info.data.get("start_date")
        if start_date is not None and end_dt <= date.fromisoformat(start_date):
            raise ValueError(f"end_date ({v}) must be strictly greater than start_date ({start_date})")
        return v

    @field_validator("lat_max")
    @classmethod
    def validate_latitudes(cls, v: float, info) -> float:
        lat_min = info.data.get("lat_min")
        if lat_min is not None and v <= lat_min:
            raise ValueError(f"lat_max ({v}) must be strictly greater than lat_min ({lat_min})")
        return v

    @field_validator("lon_max")
    @classmethod
    def validate_longitudes(cls, v: float, info) -> float:
        lon_min = info.data.get("lon_min")
        if lon_min is not None and v <= lon_min:
            raise ValueError(f"lon_max ({v}) must be strictly greater than lon_min ({lon_min})")
        return v


class ExperimentCreateResponse(BaseModel):
    """Response returned upon enqueuing an experiment."""
    experiment_id: str
    name: str
    status: str
    created_at_utc: str
    manifest_hash: str
    message: str


class ExperimentSummaryResponse(BaseModel):
    """Summary record for an experiment."""
    experiment_id: str
    name: str
    description: Optional[str] = None
    research_question: Optional[str] = None
    status: str
    is_full_success: bool
    is_partial_scientific_failure: bool
    created_at_utc: str
    started_at_utc: Optional[str] = None
    completed_at_utc: Optional[str] = None
    duration_seconds: Optional[float] = None
    manifest_hash: str
    global_seed: int
    error_message: Optional[str] = None
    execution_mode: Optional[str] = None
    overall_stability: Optional[str] = None
    rsi_score: Optional[float] = None
    dominant_dimension: Optional[str] = None
    baseline_trend: Optional[float] = None
    baseline_hac_se: Optional[float] = None
    prot_threshold: Optional[float] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    bounding_box: Optional[Dict[str, float]] = None
    n_representations: Optional[int] = None
    n_comparisons: Optional[int] = None
    latest_replay_status: Optional[str] = None
    dataset_name: Optional[str] = None


class PaginatedExperimentHistoryResponse(BaseModel):
    """Filtered, sorted, and paginated historical experiments response."""
    items: List[ExperimentSummaryResponse]
    total: int
    limit: int
    offset: int
    has_more: bool


class ExperimentCountResponse(BaseModel):
    """Lightweight experiment lifecycle counts for dashboard polling.

    Returned by ``GET /experiments/count`` without loading full experiment
    records.  Useful for real-time dashboard badges and status polling loops.
    """

    total: int = Field(description="Total experiments owned by the authenticated tenant")
    running: int = Field(description="Experiments currently in an active lifecycle state (CREATED/QUEUED/RUNNING/CANCELLING)")
    completed: int = Field(description="Experiments that reached COMPLETED or PARTIAL_FAILURE")
    failed: int = Field(description="Experiments in a terminal failure state (FAILED/CANCELLED)")


class WorkspaceDatasetSummary(BaseModel):
    """Dataset-level quality and coverage overview grounded in DatasetService."""
    dataset_id: str
    dataset_name: str
    product_type: str
    version: str
    study_domain: str
    spatial_resolution: float
    start_date: str
    end_date: str
    total_expected_days: int
    unique_available_valid_dates: int
    missing_date_count: int
    invalid_file_count: int
    duplicate_file_count: int
    temporal_coverage_pct: float
    mean_spatial_coverage_pct: float
    effective_ocean_area_km2: float
    admitted_ocean_cells: int
    is_complete_archive: bool


class WorkspaceExperimentCounts(BaseModel):
    """Experiment-level lifecycle counts for a tenant workspace."""
    total: int
    completed: int
    failed: int
    partial_failure: int
    running: int
    cancelled: int
    controlled_investigations_total: int = Field(default=0, description="Total controlled investigations for this tenant.")
    latest_replay_status: Optional[str] = None
    latest_replay_id: Optional[str] = None
    latest_replay_at_utc: Optional[str] = None


class WorkspaceLatestScientificSummary(BaseModel):
    """Scientific findings from the latest completed experiment."""
    experiment_id: str
    experiment_name: str
    created_at_utc: str
    execution_mode: Optional[str] = None
    overall_stability: Optional[str] = None
    rsi_final: Optional[float] = None
    rsi_dimension_equal: Optional[float] = None
    rsi_category: Optional[str] = None
    rsi_qualitative_provisional: bool = True
    rsi_formula_spec: str = "SDR-008 Option A"
    baseline_trend: Optional[float] = None
    baseline_hac_se: Optional[float] = None
    baseline_p_value: Optional[float] = None
    dominant_dimension: Optional[str] = None
    temporal_weight: Optional[float] = None
    spatial_weight: Optional[float] = None
    sampling_weight: Optional[float] = None
    temporal_impact: Optional[float] = None
    spatial_impact: Optional[float] = None
    sampling_impact: Optional[float] = None
    stable_count: int = 0
    inconclusive_count: int = 0
    unstable_count: int = 0
    reversal_count: int = 0
    unsupported_count: Optional[int] = None
    missing_or_ineligible_count: Optional[int] = None
    seasonal_diagnostic_statuses: Dict[str, str] = Field(default_factory=dict)
    unsupported_dimensions: List[str] = Field(default_factory=list)


class WorkspaceSummaryResponse(BaseModel):
    """Authoritative Phase 4A workspace overview combining dataset, lifecycle, and scientific metrics."""
    dataset: WorkspaceDatasetSummary
    experiments: WorkspaceExperimentCounts
    latest_scientific: Optional[WorkspaceLatestScientificSummary] = None
    unsupported_dimensions: List[str] = Field(
        default_factory=lambda: ["multi_sensor_satellite", "in_situ_argo", "depth_representation"]
    )


class ReportPreviewResponse(BaseModel):
    """Structured and Markdown scientific report package for an experiment."""
    experiment_id: str
    experiment_name: str
    execution_mode: Optional[str] = None
    generated_at_utc: str
    markdown: str
    json_report: Dict[str, Any]


class LifecycleEventResponse(BaseModel):
    """Recorded audit event in the experiment lifecycle."""
    event_id: str
    timestamp_utc: str
    previous_state: Optional[str] = None
    new_state: str
    event_type: str
    diagnostic_info: Dict[str, Any] = Field(default_factory=dict)


class ExperimentStatusResponse(BaseModel):
    """Current live execution status of an active or completed experiment."""
    experiment_id: str
    status: str
    is_terminal: bool
    events_count: int
    completed_representations: int
    total_representations: int = 5
    completed_comparisons: int
    total_comparisons: int = 4
    current_stage: Optional[str] = None
    stage_label: Optional[str] = None
    created_at_utc: Optional[str] = None
    started_at_utc: Optional[str] = None
    last_updated_utc: Optional[str] = None
    completed_at_utc: Optional[str] = None
    elapsed_seconds: Optional[float] = None
    bootstrap_replications: Optional[int] = None
    cancellation_reason: Optional[str] = None
    latest_event: Optional[LifecycleEventResponse] = None
    error_message: Optional[str] = None


class RepresentationDetailResponse(BaseModel):
    """Detailed scientific findings for a single representation."""
    rep_id: str
    name: str
    status: str
    temporal_resolution: str
    spatial_resolution: float
    regional_trend: Optional[float] = None
    hac_se: Optional[float] = None
    p_value: Optional[float] = None
    t_stat: Optional[float] = None
    seasonal_amplitude: Optional[float] = None
    seasonal_phase_rad: Optional[float] = None
    ci_90_lower: Optional[float] = None
    ci_90_upper: Optional[float] = None
    ci_95_lower: Optional[float] = None
    ci_95_upper: Optional[float] = None
    bootstrap_trend_mean: Optional[float] = None
    bootstrap_trend_se: Optional[float] = None
    n_observations: Optional[int] = None
    rmse: Optional[float] = None
    r_squared: Optional[float] = None
    effective_ocean_area_km2: Optional[float] = None
    mean_coverage_percentage: Optional[float] = None
    valid_pixel_count: Optional[int] = None
    eligible_ocean_cells: Optional[int] = None
    spatial_coverage: Optional[float] = None
    daily_spatial_coverage: Optional[float] = None
    pixel_union_spatial_coverage: Optional[float] = None
    temporal_completeness: Optional[float] = None
    coverage_diagnostics: Dict[str, Any] = Field(default_factory=dict)
    seasonal_diagnostic: Optional[Dict[str, Any]] = None
    warnings: List[str] = Field(default_factory=list)
    spatial_parameter_summary: Dict[str, Any] = Field(default_factory=dict)
    dimension_role: Optional[str] = None
    sampling_density: Optional[float] = None
    sampling_strategy: Optional[str] = None
    sampling_seed: Optional[int] = None
    provenance_hash: Optional[str] = None
    error_message: Optional[str] = None


class TOSTDetailResponse(BaseModel):
    """Schuirmann Two One-Sided Tests (TOST) equivalence test result."""
    delta_trend: float
    prot_threshold: float = 0.010
    se: float
    se_method: str
    df: Optional[int] = None
    alpha: float = 0.05
    t1: float
    p1: float
    t2: float
    p2: float
    tost_p_value: float
    is_equivalent: bool
    ci_90_lower: float
    ci_90_upper: float
    ci_95_lower: float
    ci_95_upper: float
    inference_limitations: Optional[str] = None


class RSIResponse(BaseModel):
    """Representation Stability Index (RSI) evaluation and dimensional decomposition."""
    rsi_final: float
    rsi_raw: float
    rsi_temporal: Optional[float] = None
    rsi_spatial: Optional[float] = None
    rsi_sampling: Optional[float] = None
    rsi_dimension_equal: Optional[float] = None
    dimension_weights_in_rsi: Dict[str, float] = Field(default_factory=dict)
    coverage_ratio: float
    valid_representations_count: int
    has_directional_reversal: bool
    reversal_penalty_applied: bool
    scores_by_rep: Dict[str, float] = Field(default_factory=dict)
    qualitative_category: str
    interpretation: str


class MultidimensionalAttributionResponse(BaseModel):
    """Experiment-level attribution across temporal, spatial, and sampling representation dimensions."""
    temporal_impact: Optional[float] = None
    spatial_impact: Optional[float] = None
    sampling_impact: Optional[float] = None
    weight_temporal: Optional[float] = None
    weight_spatial: Optional[float] = None
    weight_sampling: Optional[float] = None
    dominant_dimension: str
    max_discrepancy_rep: Optional[str] = None
    max_discrepancy_delta: Optional[float] = None
    temporal_reps_evaluated: List[str] = Field(default_factory=list)
    spatial_reps_evaluated: List[str] = Field(default_factory=list)
    sampling_reps_evaluated: List[str] = Field(default_factory=list)
    single_attributions: Dict[str, Any] = Field(default_factory=dict)
    attribution_statement: str
    limitations: str


class ComparisonDetailResponse(BaseModel):
    """Comparative finding metrics between baseline REP_0 and an alternative."""
    comparison_id: str
    baseline_id: str = "REP_0"
    alternative_id: str
    changed_dimension: str
    fixed_dimensions: Dict[str, Any] = Field(default_factory=dict)
    status: str
    delta_trend: Optional[float] = None
    paired_se: Optional[float] = None
    effective_se: Optional[float] = None
    se_method: Optional[str] = None
    uncertainty_method_selected: Optional[str] = None
    independent_se_diff: Optional[float] = None
    se_baseline: Optional[float] = None
    se_alternative: Optional[float] = None
    se_upper_bound: Optional[float] = None
    tost_p_value: Optional[float] = None
    stability_status: Optional[str] = None
    conclusion_category: Optional[str] = None
    is_directional_reversal: bool = False
    paired_ci_90: Optional[Tuple[float, float]] = None
    paired_ci_95: Optional[Tuple[float, float]] = None
    spatial_mae: Optional[float] = None
    spatial_rmsd: Optional[float] = None
    pattern_correlation: Optional[float] = None
    attribution: Optional[Dict[str, Any]] = None
    method_b_evaluation: Optional[Dict[str, Any]] = None
    justification: Optional[str] = None
    tost_result: Optional[TOSTDetailResponse] = None
    paired_support_summary: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None


class ExperimentResultsResponse(BaseModel):
    """Complete scientific results for an experiment."""
    experiment_id: str
    summary: ExperimentSummaryResponse
    representations: Dict[str, RepresentationDetailResponse]
    comparisons: Dict[str, ComparisonDetailResponse]
    manifest_hash: str
    rsi: Optional[RSIResponse] = None
    multidimensional_attribution: Optional[MultidimensionalAttributionResponse] = None


class ProvenanceResponse(BaseModel):
    """Master cryptographic provenance record."""
    experiment_id: str
    canonical_sha256: str
    source_provenance: Dict[str, Any]
    transformation_provenance: Dict[str, Any]
    analysis_provenance: Dict[str, Any]
    software_provenance: Dict[str, Any]


class ArtifactMetadataResponse(BaseModel):
    """Tenant-scoped experiment artifact metadata without exposing internal filesystem paths."""
    artifact_id: str
    experiment_id: str
    associated_id: str
    artifact_type: str
    filename: str
    content_type: str
    file_size_bytes: int
    sha256_checksum: str
    created_at_utc: str
    download_url: str


class ReplayVerificationResponse(BaseModel):
    """Structured result of full re-execution scientific replay verification."""
    experiment_id: str
    replay_id: str
    replay_status: Literal["VERIFIED", "NUMERICAL_MISMATCH", "FAILED"]
    manifest_hash_verified: bool
    expected_manifest_hash: str
    computed_manifest_hash: Optional[str] = None
    numerical_parity_verified: bool
    classification_parity_verified: bool
    tolerance: float = 1e-12
    max_numerical_diff: Optional[float] = None
    representation_diffs: Dict[str, Any] = Field(default_factory=dict)
    comparison_diffs: Dict[str, Any] = Field(default_factory=dict)
    rsi_diffs: Dict[str, Any] = Field(default_factory=dict)
    mismatches: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    worker_pid: Optional[int] = None
    duration_seconds: Optional[float] = None
    replay_provenance_sha256: Optional[str] = None
    expected_scientific_provenance_sha256: Optional[str] = None
    replay_scientific_provenance_sha256: Optional[str] = None
    scientific_provenance_verified: Optional[bool] = None
    execution_lineage_sha256: Optional[str] = None
    executed_at_utc: str


class ReplayJobStatusResponse(BaseModel):
    """Asynchronous replay verification job lifecycle and final verification payload."""
    replay_id: str
    experiment_id: str
    status: Literal["QUEUED", "RUNNING", "CANCELLING", "VERIFIED", "NUMERICAL_MISMATCH", "FAILED", "CANCELLED"]
    stage: str
    stage_label: str
    is_terminal: bool
    worker_pid: Optional[int] = None
    worker_create_time_ns: Optional[int] = None
    supervisor_instance_id: Optional[str] = None
    supervisor_pid: Optional[int] = None
    supervisor_create_time_ns: Optional[int] = None
    workspace_path: Optional[str] = None
    started_at_utc: Optional[str] = None
    updated_at_utc: Optional[str] = None
    completed_at_utc: Optional[str] = None
    elapsed_seconds: Optional[float] = None
    cleanup_pending: bool = False
    recovery_pending: bool = False
    recovery_state: Optional[str] = None
    error_message: Optional[str] = None
    result: Optional[ReplayVerificationResponse] = None


# ---------------------------------------------------------------------------
# Evidence Configuration & Scientific Validation API Schemas (Implementation 01)
# ---------------------------------------------------------------------------


class BaselineInvestigationCreateRequest(BaseModel):
    """Define an initial investigation and generate + register its baseline EvidenceConfigSpec."""

    name: str = Field(default="Bay of Bengal Baseline Investigation", min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    research_question: str = Field(
        default="Does Bay of Bengal SST warming trend remain stable across observational representations?",
        min_length=5,
        max_length=500,
    )
    start_date: str = Field(default="2021-01-01", pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(default="2025-12-31", pattern=r"^\d{4}-\d{2}-\d{2}$")
    lat_min: float = Field(default=5.0, ge=-90.0, le=90.0)
    lat_max: float = Field(default=15.0, ge=-90.0, le=90.0)
    lon_min: float = Field(default=80.0, ge=-180.0, le=360.0)
    lon_max: float = Field(default=90.0, ge=-180.0, le=360.0)
    temporal_resolution: Literal["daily", "weekly", "monthly"] = "daily"
    spatial_resolution: float = Field(default=0.25, gt=0.0)
    geographic_mask: str = Field(default="NOAA official landsea mask", min_length=2, max_length=120)
    min_valid_fraction: float = Field(default=0.50, gt=0.0, le=1.0)
    config_id: Optional[str] = Field(default=None, max_length=120)
    is_synthetic: bool = False


class EvidenceConfigValidateRequest(BaseModel):
    """Validate a proposed EvidenceConfigSpec against dataset capabilities and optional parent baseline."""

    config: EvidenceConfigSpec
    baseline_config_id: Optional[str] = None
    baseline_version: Optional[int] = None
    research_question: Optional[str] = None
    is_synthetic: bool = False
    record_history: bool = True


class EvidenceConfigRegisterRequest(BaseModel):
    """Validate and register an immutable version of an EvidenceConfigSpec."""

    config: EvidenceConfigSpec
    role: Literal["baseline", "alternative", "standalone"] = "standalone"
    parent_baseline_id: Optional[str] = None
    parent_baseline_version: Optional[int] = None
    research_question: Optional[str] = None
    transformation_metadata: Dict[str, Any] = Field(default_factory=dict)
    is_synthetic: bool = False
    require_executable: bool = True


class EvidenceConfigCompareRequest(BaseModel):
    """Compare two registered evidence configurations canonically."""

    baseline_config_id: str = Field(..., min_length=1, max_length=200, description="Registered baseline EvidenceConfigSpec ID")
    candidate_config_id: str = Field(..., min_length=1, max_length=200, description="Registered candidate EvidenceConfigSpec ID to compare against the baseline")
    baseline_version: Optional[int] = Field(default=None, ge=1, description="Specific version of the baseline config (omit for latest)")
    candidate_version: Optional[int] = Field(default=None, ge=1, description="Specific version of the candidate config (omit for latest)")


class EvidenceExperimentSubmitRequest(BaseModel):
    """Create and enqueue a stability experiment directly from validated registered evidence configurations."""

    name: str = Field(default="Registered Evidence Stability Experiment", min_length=3, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    research_question: Optional[str] = Field(default=None, max_length=500)
    baseline_config_id: str = Field(..., min_length=2, max_length=120)
    alternative_config_ids: List[str] = Field(..., min_length=1)
    analysis_spec: Optional[AnalysisSpecificationInput] = Field(default_factory=AnalysisSpecificationInput)
    global_seed: int = Field(default=42, ge=0)
    use_fast_synthetic: bool = False


class EvidenceConfigDetailResponse(BaseModel):
    """Detailed view of a registered configuration, its versions, and validation audit history."""

    configuration: RegisteredEvidenceConfig
    versions: List[RegisteredEvidenceConfig] = Field(default_factory=list)
    validation_history: List[EvidenceValidationResult] = Field(default_factory=list)


class ExperimentEvidenceLinkResponse(BaseModel):
    """Recorded linkage between an experiment representation and its registered EvidenceConfigSpec."""

    rep_id: str
    config_id: str
    config_version: int
    config_hash: str
    role: str
    validation_id: Optional[str] = None
    linked_at_utc: str


# ---------------------------------------------------------------------------
# Multidimensional Representation Generation API Schemas (Implementation 02)
# ---------------------------------------------------------------------------


class RepresentationGenerateRequest(BaseModel):
    """Generate and validate multidimensional alternative configurations anchored to a baseline."""

    baseline_config_id: Optional[str] = Field(
        default=None,
        description="Registered baseline EvidenceConfigSpec ID (optional if baseline spec is supplied inline)",
    )
    baseline: Optional[BaselineInvestigationCreateRequest] = Field(
        default=None,
        description="Inline baseline investigation parameters when no prior baseline_config_id is registered",
    )
    protocol: GenerationProtocolRequest = Field(default_factory=GenerationProtocolRequest)
    is_synthetic: bool = False
    register_accepted: bool = False


class TransformationReplayRequest(BaseModel):
    """Replay a recorded gridded transformation against baseline and target configs."""

    baseline_config_id: str = Field(..., min_length=1, max_length=200, description="Registered baseline EvidenceConfigSpec ID")
    target_config_id: str = Field(..., min_length=1, max_length=200, description="Registered target EvidenceConfigSpec ID to replay against the baseline")
    use_fast_synthetic: bool = Field(default=False, description="Use fast synthetic dataset for speed testing")
    start_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$", description="Replay period start date (YYYY-MM-DD); defaults to config start")
    end_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$", description="Replay period end date (YYYY-MM-DD); defaults to config end")
    lat_min: float = Field(default=5.0, ge=-90.0, le=90.0, description="Bounding box southern latitude in decimal degrees")
    lat_max: float = Field(default=15.0, ge=-90.0, le=90.0, description="Bounding box northern latitude in decimal degrees")
    lon_min: float = Field(default=80.0, ge=-180.0, le=360.0, description="Bounding box western longitude in decimal degrees")
    lon_max: float = Field(default=90.0, ge=-180.0, le=360.0, description="Bounding box eastern longitude in decimal degrees")


# ---------------------------------------------------------------------------
# Controlled Investigation Orchestration API Schemas (Implementation 03)
# ---------------------------------------------------------------------------


class ControlledInvestigationCreateRequest(BaseModel):
    """Launch a controlled stability investigation across validated EvidenceConfigSpecs."""

    name: str = Field(min_length=1, max_length=200, description="Human-readable investigation name")

    @field_validator("name", mode="before")
    @classmethod
    def reject_whitespace_only_name(cls, v: Optional[str]) -> Optional[str]:
        v = _reject_control_chars(v, "name")
        if isinstance(v, str):
            _require_non_whitespace(v, "name")
        return v
    baseline_config_id: str = Field(min_length=1, max_length=200, description="Registered baseline EvidenceConfigSpec ID")
    alternative_config_ids: List[str] = Field(default_factory=list, description="Registered alternative EvidenceConfigSpec IDs to compare against the baseline")
    execution_mode: Literal["sequential", "parallel"] = Field(default="sequential", description="Run representations sequentially or in parallel worker threads")
    max_workers: int = Field(default=2, ge=1, le=8, description="Maximum parallel worker threads (applies only when execution_mode='parallel')")
    max_retries: int = Field(default=0, ge=0, le=3, description="Maximum per-representation retry attempts on transient failure")
    max_runs: int = Field(default=24, ge=1, le=100, description="Maximum total representation runs (baseline + alternatives)")
    max_cell_timesteps: int = Field(default=50_000_000, ge=1000, le=500_000_000, description="Safety cap on total grid-cell × timestep operations across all representations")
    continue_on_error: bool = Field(default=True, description="Continue investigation after individual representation failures")
    analysis_spec: Optional[AnalysisSpecificationInput] = Field(default=None, description="Statistical analysis parameters; uses defaults when omitted")
    global_seed: int = Field(default=42, ge=0, description="Global random seed for reproducible bootstrap and sampling operations")
    use_fast_synthetic: bool = Field(default=False, description="Use fast synthetic dataset for interactive demonstration or test speed")
    run_sync: bool = Field(default=False, description="Block until the investigation completes (for testing); False runs asynchronously")


# ---------------------------------------------------------------------------
# Experiment Comparison / Diff API Schema
# ---------------------------------------------------------------------------


class ExperimentComparisonResponse(BaseModel):
    """Pairwise comparison of key metrics between two experiments."""

    experiment_a_id: str = Field(description="ID of the first experiment (reference)")
    experiment_b_id: str = Field(description="ID of the second experiment (comparand)")
    delta_trend: Optional[float] = Field(
        default=None,
        description="Baseline trend difference B - A in °C/yr (None if either experiment has no trend data)",
    )
    delta_rsi: Optional[float] = Field(
        default=None,
        description="RSI score difference B - A (None if either experiment has no RSI data)",
    )
    status_a: str = Field(description="Lifecycle status of experiment A (e.g. COMPLETED, RUNNING)")
    status_b: str = Field(description="Lifecycle status of experiment B")
    stability_a: Optional[str] = Field(
        default=None,
        description="Overall stability outcome of experiment A (STABLE, INCONCLUSIVE, UNSTABLE, or None)",
    )
    stability_b: Optional[str] = Field(
        default=None,
        description="Overall stability outcome of experiment B",
    )
    baseline_trend_a: Optional[float] = Field(
        default=None, description="Baseline trend for experiment A in °C/yr"
    )
    baseline_trend_b: Optional[float] = Field(
        default=None, description="Baseline trend for experiment B in °C/yr"
    )
    rsi_score_a: Optional[float] = Field(default=None, description="RSI score for experiment A")
    rsi_score_b: Optional[float] = Field(default=None, description="RSI score for experiment B")
    summary: str = Field(description="Human-readable comparison summary")



