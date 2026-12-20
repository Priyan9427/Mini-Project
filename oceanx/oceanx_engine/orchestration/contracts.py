"""
Data contracts and schema definitions for the OceanX experiment orchestration,
evidence configuration, provenance tracking, and reproducibility engine.
"""

from dataclasses import dataclass
from enum import Enum
import json
from types import MappingProxyType
from typing import Any, Dict, FrozenSet, List, Literal, Mapping, Optional, Tuple, Union
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from oceanx.oceanx_engine.analysis.contracts import (
    AttributionResult,
    BootstrapResult,
    HACInferenceResult,
    MultidimensionalAttributionResult,
    PairedInferenceResult,
    RegionalTimeSeriesResult,
    RegionalTrendResult,
    RSIResult,
    SpatialComparisonResult,
    StabilityClassificationResult,
    StabilityStatus,
)


class ManifestValidationError(ValueError):
    """Raised when stored or reconstructed experiment manifest violates strict schema/profile rules."""


# ---------------------------------------------------------------------------
# Historical & Current Manifest Schema Compatibility Registry (DEF-028)
# ---------------------------------------------------------------------------
# Schema Evolution Rule:
#   Any future addition, removal, or default change affecting canonical manifest
#   payloads MUST:
#     1) Register an explicit new immutable profile (and bump `manifest_version`,
#        e.g. "1.1.0") rather than silently altering existing profiles.
#     2) Never rewrite stored historical `1.0.0` records or assign them a new
#        `manifest_version`.
#     3) Include positive and negative tamper-resistance regression tests.
SUPPORTED_MANIFEST_VERSIONS: FrozenSet[str] = frozenset({"1.0.0"})

# V1 (2026-11-16 .. 2026-11-20): Original 12-field AnalysisSpecification schema.
MANIFEST_ANALYSIS_SPEC_V1_FIELDS: FrozenSet[str] = frozenset({
    "model_name",
    "model_version",
    "harmonic_period_days",
    "min_observations",
    "reference_time_origin",
    "hac_estimator",
    "hac_bandwidth_rule",
    "bootstrap_method",
    "block_length_selection",
    "bootstrap_replications",
    "prot_threshold",
    "operational_phase_cutoff",
})

# V2 (2026-11-20 .. 2026-11-22): 17-field schema adding scientific validity gates
# (includes historical 5-year experiment `exp_noaa_oisst_20210101_20251231`).
MANIFEST_ANALYSIS_SPEC_V2_FIELDS: FrozenSet[str] = MANIFEST_ANALYSIS_SPEC_V1_FIELDS | frozenset({
    "min_temporal_span_days",
    "max_condition_number",
    "max_plausible_trend",
    "max_plausible_amplitude",
    "enforce_scientific_validity",
})

# V3 (2026-11-24+): Full 26-field schema adding seasonal diagnostic controls.
MANIFEST_ANALYSIS_SPEC_V3_FIELDS: FrozenSet[str] = MANIFEST_ANALYSIS_SPEC_V2_FIELDS | frozenset({
    "model_specification",
    "evaluate_seasonal_diagnostic",
    "seasonal_diagnostic_method",
    "seasonal_diagnostic_bootstraps",
    "seasonal_diagnostic_seed",
    "seasonal_diagnostic_alpha",
    "min_semiannual_amplitude",
    "max_autocorrelation_phi",
    "max_spectral_radius",
})

# Verified historical runtime/model defaults for fields omitted in V1 and V2 manifests.
HISTORICAL_OMITTED_ANALYSIS_SPEC_DEFAULTS: Mapping[str, Any] = MappingProxyType({
    "min_temporal_span_days": None,
    "max_condition_number": 1000.0,
    "max_plausible_trend": 10.0,
    "max_plausible_amplitude": 10.0,
    "enforce_scientific_validity": True,
    "model_specification": "model_a",
    "evaluate_seasonal_diagnostic": True,
    "seasonal_diagnostic_method": "sieve_bootstrap",
    "seasonal_diagnostic_bootstraps": 4999,
    "seasonal_diagnostic_seed": 42,
    "seasonal_diagnostic_alpha": 0.01,
    "min_semiannual_amplitude": 0.05,
    "max_autocorrelation_phi": 0.80,
    "max_spectral_radius": 0.80,
})


@dataclass(frozen=True)
class ManifestProfileSpec:
    """Immutable specification of a valid persisted manifest field profile."""
    profile_id: str
    manifest_version: str
    analysis_spec_fields: FrozenSet[str]
    omitted_defaults: Mapping[str, Any]
    description: str


MANIFEST_COMPATIBILITY_PROFILES: Mapping[str, ManifestProfileSpec] = MappingProxyType({
    "v1_core_12": ManifestProfileSpec(
        profile_id="v1_core_12",
        manifest_version="1.0.0",
        analysis_spec_fields=MANIFEST_ANALYSIS_SPEC_V1_FIELDS,
        omitted_defaults=MappingProxyType({
            k: HISTORICAL_OMITTED_ANALYSIS_SPEC_DEFAULTS[k]
            for k in sorted(MANIFEST_ANALYSIS_SPEC_V3_FIELDS - MANIFEST_ANALYSIS_SPEC_V1_FIELDS)
        }),
        description="V1 historical 12-field AnalysisSpecification schema (2026-11-16..2026-11-20)",
    ),
    "v2_validity_17": ManifestProfileSpec(
        profile_id="v2_validity_17",
        manifest_version="1.0.0",
        analysis_spec_fields=MANIFEST_ANALYSIS_SPEC_V2_FIELDS,
        omitted_defaults=MappingProxyType({
            k: HISTORICAL_OMITTED_ANALYSIS_SPEC_DEFAULTS[k]
            for k in sorted(MANIFEST_ANALYSIS_SPEC_V3_FIELDS - MANIFEST_ANALYSIS_SPEC_V2_FIELDS)
        }),
        description="V2 historical 17-field AnalysisSpecification schema with validity gates (2026-11-20..2026-11-22)",
    ),
    "v3_seasonal_26": ManifestProfileSpec(
        profile_id="v3_seasonal_26",
        manifest_version="1.0.0",
        analysis_spec_fields=MANIFEST_ANALYSIS_SPEC_V3_FIELDS,
        omitted_defaults=MappingProxyType({}),
        description="V3 current 26-field AnalysisSpecification schema with seasonal diagnostics (2026-11-24+)",
    ),
})

_FIELD_SET_TO_PROFILE: Mapping[Tuple[str, FrozenSet[str]], ManifestProfileSpec] = MappingProxyType({
    (spec.manifest_version, spec.analysis_spec_fields): spec
    for spec in MANIFEST_COMPATIBILITY_PROFILES.values()
})


class CapabilityStatus(str, Enum):
    """Capability maturity and operational status of an evidence dimension."""
    SUPPORTED = "SUPPORTED"
    PLANNED = "PLANNED"
    UNSUPPORTED = "UNSUPPORTED"
    REQUIRES_VALIDATION = "REQUIRES_VALIDATION"


class LifecycleState(str, Enum):
    """Experiment lifecycle execution states."""
    CREATED = "CREATED"
    VALIDATING = "VALIDATING"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    CANCELLING = "CANCELLING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    PARTIAL_FAILURE = "PARTIAL_FAILURE"
    CANCELLED = "CANCELLED"


class LifecycleEvent(BaseModel):
    """Recorded lifecycle state transition event."""
    event_id: str = Field(description="Unique event UUID")
    timestamp_utc: str = Field(description="ISO 8601 UTC timestamp of transition")
    previous_state: Optional[LifecycleState] = Field(default=None, description="Previous lifecycle state")
    new_state: LifecycleState = Field(description="New lifecycle state entered")
    event_type: str = Field(description="Event descriptor (e.g. 'TRANSITION', 'ERROR', 'CANCEL_REQUEST')")
    diagnostic_info: Dict[str, Any] = Field(default_factory=dict, description="Contextual diagnostic payload")


class EvidenceRepresentation(BaseModel):
    """Specification of how ocean observations are represented."""
    model_config = ConfigDict(extra="forbid")
    temporal_resolution: Literal["daily", "weekly", "monthly"] = Field(
        description="Temporal aggregation frequency"
    )
    spatial_resolution: float = Field(
        description="Spatial grid cell resolution in degrees (0.25, 0.50, or 1.00)"
    )
    bounding_box: Dict[str, float] = Field(
        description="Geographic bounding box coordinates: lat_min, lat_max, lon_min, lon_max"
    )
    study_period: Dict[str, str] = Field(
        description="Temporal domain range: start_date, end_date (YYYY-MM-DD)"
    )
    geographic_mask: str = Field(
        default="NOAA official landsea mask",
        description="Source of geographic land/sea classification",
    )
    min_valid_fraction: float = Field(
        default=0.50,
        description="Minimum valid observation/ocean fraction required for grid cell eligibility",
    )
    representation_id: Optional[str] = Field(
        default=None,
        description="Optional canonical or configured representation identifier",
    )
    representation_name: Optional[str] = Field(
        default=None,
        description="Optional human-readable representation title",
    )
    dimension_role: Optional[
        Literal[
            "baseline",
            "temporal_resolution",
            "spatial_resolution",
            "sampling_density",
            "temporal_window",
            "spatial_subdomain",
            "depth_regime",
            "source_composition",
        ]
    ] = Field(
        default=None,
        description="Optional canonical dimension varied relative to REP_0 baseline",
    )
    sampling_density: Optional[float] = Field(
        default=None,
        gt=0.0,
        le=1.0,
        description="Retained observation density fraction in (0.0, 1.0]; None preserves full legacy baseline behavior",
    )
    sampling_strategy: Optional[Literal["full", "stratified_observation", "spatial_pixel", "temporal_random"]] = Field(
        default=None,
        description="Deterministic sampling strategy when sampling_density < 1.0",
    )
    sampling_seed: Optional[int] = Field(
        default=None,
        ge=0,
        description="Deterministic PRNG seed for sampling density",
    )
    temporal_windows: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Optional sub-period windows evaluated within the study period",
    )
    seasonal_selections: List[Union[int, str]] = Field(
        default_factory=list,
        description="Optional month indices (1..12) or standard season codes (DJF, MAM, JJAS, SON)",
    )

    def to_canonical_manifest_dict(self) -> Dict[str, Any]:
        """Serialize representation config while omitting None Phase-3 extension keys for historical hash parity."""
        payload = self.model_dump()
        for opt_key in (
            "representation_id",
            "representation_name",
            "dimension_role",
            "sampling_density",
            "sampling_strategy",
            "sampling_seed",
            "temporal_windows",
            "seasonal_selections",
        ):
            val = payload.get(opt_key)
            if val is None or val == []:
                payload.pop(opt_key, None)
        return payload


class EvidenceComposition(BaseModel):
    """
    Specification of which source products and sensor subsets are included.
    
    In the frozen pilot, sources are strictly restricted to NOAA OISST v2.1 AVHRR-only Daily.
    Future multi-sensor and in-situ sources are marked as UNSUPPORTED.
    """
    model_config = ConfigDict(extra="forbid")
    source_dataset: str = Field(
        default="NOAA Daily Optimum Interpolation SST (OISST) v2.1",
        description="Official title of the primary dataset",
    )
    product_type: str = Field(
        default="AVHRR-only",
        description="Satellite sensor product type",
    )
    source_version: str = Field(
        default="v02r01",
        description="Data release version",
    )
    source_inclusion_rules: Dict[str, Any] = Field(
        default_factory=lambda: {"sources": ["AVHRR-only Daily"]},
        description="Rules defining which observations are admitted into the baseline",
    )
    status: CapabilityStatus = Field(
        default=CapabilityStatus.SUPPORTED,
        description="Operational capability status for current pilot",
    )
    # Explicit future extensibility dimensions (marked as UNSUPPORTED or PLANNED)
    multi_sensor_satellite: CapabilityStatus = Field(
        default=CapabilityStatus.UNSUPPORTED,
        description="Multi-sensor satellite fusion capability",
    )
    in_situ_argo: CapabilityStatus = Field(
        default=CapabilityStatus.UNSUPPORTED,
        description="In-situ Argo float assimilation capability",
    )
    depth_representation: CapabilityStatus = Field(
        default=CapabilityStatus.UNSUPPORTED,
        description="Subsurface depth level analysis capability",
    )
    source_removal_experiments: CapabilityStatus = Field(
        default=CapabilityStatus.UNSUPPORTED,
        description="Source-ablation / sensor drop-out experiment capability",
    )


class EvidenceConfiguration(BaseModel):
    """Combined configuration of evidence representation and composition."""
    model_config = ConfigDict(extra="forbid")
    representation: EvidenceRepresentation
    composition: EvidenceComposition = Field(default_factory=EvidenceComposition)

    def to_canonical_manifest_dict(self) -> Dict[str, Any]:
        """Serialize configuration for canonical manifest hashing without mutating legacy hashes."""
        return {
            "representation": self.representation.to_canonical_manifest_dict(),
            "composition": self.composition.model_dump(),
        }


class AnalysisSpecification(BaseModel):
    """
    Specification of the scientific analysis method held constant across representations.

    Separation of AnalysisSpecification from EvidenceConfiguration is mandatory
    to ensure that representation stability is tested under invariant statistical methods.
    """
    model_config = ConfigDict(extra="forbid", protected_namespaces=())
    model_name: str = Field(default="HarmonicRegression", description="Regression model identifier")
    model_version: str = Field(default="2.1.0", description="Analysis engine version")
    harmonic_period_days: float = Field(default=365.25, description="Annual cycle fundamental period (solar days)")
    min_observations: int = Field(default=30, description="Minimum non-NaN observations required for estimation")
    reference_time_origin: str = Field(
        default="2021-01-01T00:00:00Z",
        description="Epoch reference timestamp for time coordinate origin t_0",
    )
    hac_estimator: str = Field(default="Newey-West Bartlett", description="HAC covariance kernel method")
    hac_bandwidth_rule: str = Field(
        default="frequency_aware",
        description="Rule for lag truncation: daily >= 7, weekly >= 3, monthly >= 2",
    )
    bootstrap_method: str = Field(
        default="Circular Moving Block Bootstrap (MBB)",
        description="Resampling methodology for serial autocorrelation",
    )
    block_length_selection: str = Field(
        default="Politis-White (2004) / Patton et al. (2009)",
        description="Automatic data-driven spectral block length algorithm",
    )
    bootstrap_replications: int = Field(
        default=200,
        description="Number of circular bootstrap resamples",
    )
    prot_threshold: float = Field(
        default=0.010,
        description="Practical Regional Ocean Tolerance margin for TOST in °C/year",
    )
    operational_phase_cutoff: float = Field(
        default=0.05,
        description="Operational amplitude threshold below which seasonal phase is suppressed (°C)",
    )
    min_temporal_span_days: Optional[float] = Field(
        default=None,
        description="Minimum elapsed temporal observation span required for annual harmonic identifiability (default 365.25 for observational data)",
    )
    max_condition_number: float = Field(
        default=1000.0,
        description="Maximum condition number allowed for regression design matrix (default: 1000.0)",
    )
    max_plausible_trend: float = Field(
        default=10.0,
        description="Physical plausibility bound for annual warming trend in °C/year (default: ±10.0°C/yr)",
    )
    max_plausible_amplitude: float = Field(
        default=10.0,
        description="Physical plausibility bound for seasonal SST amplitude in °C (default: 10.0°C)",
    )
    enforce_scientific_validity: bool = Field(
        default=True,
        description="Whether to enforce scientific validation gates (temporal span, condition number, physical bounds)",
    )
    model_specification: str = Field(
        default="model_a",
        description="Harmonic regression model specification ('model_a' production default, or 'model_b' experimental)",
    )
    evaluate_seasonal_diagnostic: bool = Field(
        default=True,
        description="Whether to execute the validated null-imposed autoregressive sieve bootstrap seasonal diagnostic",
    )
    seasonal_diagnostic_method: str = Field(
        default="sieve_bootstrap",
        description="Authoritative seasonal diagnostic method ('sieve_bootstrap' production default; 'hac_wald' experimental only)",
    )
    seasonal_diagnostic_bootstraps: int = Field(
        default=4999,
        ge=99,
        le=20000,
        description="Number of sieve bootstrap replications for seasonal diagnostic (Issue 1.3 final validated default: 4999)",
    )
    seasonal_diagnostic_seed: int = Field(
        default=42,
        description="Deterministic RNG seed for seasonal diagnostic bootstrap reproducibility",
    )
    seasonal_diagnostic_alpha: float = Field(
        default=0.01,
        description="Significance level alpha for seasonal misspecification detection (default: 0.01)",
    )
    min_semiannual_amplitude: float = Field(
        default=0.05,
        description="Exploratory unapproved semiannual amplitude reference in °C (informational only; non-gating, never suppresses p < alpha)",
    )
    max_autocorrelation_phi: float = Field(
        default=0.80,
        description="Maximum allowable residual AR(1) phi before triggering INCONCLUSIVE_HIGH_AUTOCORRELATION (default: 0.80)",
    )
    max_spectral_radius: float = Field(
        default=0.80,
        ge=0.10,
        le=0.95,
        description="Maximum allowable companion matrix spectral radius before triggering INCONCLUSIVE_HIGH_AUTOCORRELATION (default: 0.80)",
    )

    def to_canonical_manifest_dict(
        self,
        profile: Optional[Union[str, ManifestProfileSpec]] = None,
    ) -> Dict[str, Any]:
        """
        Serialize AnalysisSpecification according to an explicit compatibility profile.

        For legacy profiles (V1 12-field and V2 17-field), verifies that:
        1. Every field omitted from the historical schema still holds its verified
           historical default value (rejecting mutated or injected omitted fields).
        2. No fields outside the target historical profile were explicitly modified
           in memory after deserialization (`model_fields_set`).
        For V3 (or when profile="v3_seasonal_26"), emits all 26 current fields unchanged.
        """
        if profile is None:
            resolved_profile = MANIFEST_COMPATIBILITY_PROFILES["v3_seasonal_26"]
        elif isinstance(profile, str):
            if profile not in MANIFEST_COMPATIBILITY_PROFILES:
                raise ManifestValidationError(f"Unsupported manifest compatibility profile: '{profile}'.")
            resolved_profile = MANIFEST_COMPATIBILITY_PROFILES[profile]
        elif isinstance(profile, ManifestProfileSpec):
            if profile.profile_id not in MANIFEST_COMPATIBILITY_PROFILES or (
                profile != MANIFEST_COMPATIBILITY_PROFILES[profile.profile_id]
            ):
                raise ManifestValidationError(f"Unregistered ManifestProfileSpec: '{profile.profile_id}'.")
            resolved_profile = profile
        else:
            raise ManifestValidationError(f"Invalid manifest profile argument of type {type(profile).__name__}.")

        full = self.model_dump()
        if resolved_profile.profile_id == "v3_seasonal_26":
            return full

        # Fail closed if any omitted field was modified in memory or explicitly supplied beyond profile.
        extra_set = set(self.model_fields_set) - resolved_profile.analysis_spec_fields
        if extra_set:
            raise ManifestValidationError(
                f"Historical profile '{resolved_profile.profile_id}' contains unexpected modified fields: "
                f"{sorted(extra_set)}."
            )

        for key, expected_default in resolved_profile.omitted_defaults.items():
            actual = full.get(key)
            if not _matches_historical_default(actual, expected_default):
                raise ManifestValidationError(
                    f"Omitted historical field '{key}' in profile '{resolved_profile.profile_id}' "
                    f"deviates from verified default."
                )

        return {k: full[k] for k in sorted(resolved_profile.analysis_spec_fields)}


class ComparisonSpecification(BaseModel):
    """Specification of a controlled comparison between baseline and an alternative representation."""
    model_config = ConfigDict(extra="forbid")
    comparison_id: str = Field(description="Unique comparison identifier (e.g. 'REP_0_vs_REP_1')")
    baseline_id: str = Field(default="REP_0", description="Baseline representation identifier")
    alternative_id: str = Field(description="Alternative representation identifier")
    changed_dimension: str = Field(description="Representation dimension varied (e.g. 'temporal_resolution')")
    fixed_dimensions: Dict[str, Any] = Field(description="Dimensions held strictly constant")
    source_identity: str = Field(
        default="NOAA OISST v2.1 AVHRR-only Daily",
        description="Source dataset common to both representations",
    )
    expected_comparability: str = Field(
        description="Scientific justification for comparability across these resolutions",
    )
    statistical_comparison_method: str = Field(
        default="Synchronous Paired Moving Block Bootstrap + TOST Equivalence Testing",
        description="Statistical test used to evaluate finding stability",
    )


class ExperimentManifestModel(BaseModel):
    """Complete manifest specifying a frozen, reproducible OceanX experiment."""
    model_config = ConfigDict(extra="forbid")
    manifest_version: str = Field(default="1.0.0")
    experiment_id: str = Field(description="Unique experiment UUID")
    name: str = Field(description="Human-readable experiment title")
    description: Optional[str] = Field(default=None, description="Optional researcher summary of the experiment")
    research_question: Optional[str] = Field(default=None, description="Optional scientific question investigated")
    created_at_utc: str = Field(description="ISO 8601 UTC creation timestamp")
    representations: Dict[str, EvidenceConfiguration] = Field(
        description="Dictionary mapping representation IDs (REP_0..REP_4) to their evidence configurations"
    )
    analysis_specification: AnalysisSpecification = Field(
        description="Frozen statistical analysis specification applied across all representations"
    )
    comparisons: List[ComparisonSpecification] = Field(
        description="List of one-factor-at-a-time comparisons around baseline REP_0"
    )
    manifest_hash: str = Field(description="RFC 8785 canonical JSON SHA-256 digest of this manifest")
    _verified_profile_id: Optional[str] = PrivateAttr(default=None)

    def get_verified_profile_id(self) -> Optional[str]:
        """Return immutable profile ID recorded prior to Pydantic instantiation, if available."""
        return self._verified_profile_id

    def set_verified_profile_id(self, profile_id: str) -> None:
        """Bind a registered manifest profile identifier."""
        if profile_id not in MANIFEST_COMPATIBILITY_PROFILES:
            raise ManifestValidationError(f"Unsupported manifest profile ID: '{profile_id}'.")
        self._verified_profile_id = profile_id


# ---------------------------------------------------------------------------
# Strict Raw Manifest Parsing & Profile Resolution Helpers (DEF-028)
# ---------------------------------------------------------------------------
_REQUIRED_MANIFEST_TOP_LEVEL_KEYS: FrozenSet[str] = frozenset({
    "manifest_version",
    "experiment_id",
    "name",
    "created_at_utc",
    "representations",
    "analysis_specification",
    "comparisons",
    "manifest_hash",
})
_ALLOWED_MANIFEST_TOP_LEVEL_KEYS: FrozenSet[str] = _REQUIRED_MANIFEST_TOP_LEVEL_KEYS | frozenset({
    "description",
    "research_question",
})

_ASPEC_STR_FIELDS: FrozenSet[str] = frozenset({
    "model_name",
    "model_version",
    "reference_time_origin",
    "hac_estimator",
    "hac_bandwidth_rule",
    "bootstrap_method",
    "block_length_selection",
    "model_specification",
    "seasonal_diagnostic_method",
})
_ASPEC_INT_FIELDS: FrozenSet[str] = frozenset({
    "min_observations",
    "bootstrap_replications",
    "seasonal_diagnostic_bootstraps",
    "seasonal_diagnostic_seed",
})
_ASPEC_BOOL_FIELDS: FrozenSet[str] = frozenset({
    "enforce_scientific_validity",
    "evaluate_seasonal_diagnostic",
})
_ASPEC_OPT_FLOAT_FIELDS: FrozenSet[str] = frozenset({"min_temporal_span_days"})


def _matches_historical_default(actual: Any, expected: Any) -> bool:
    """Compare runtime attribute value against verified historical default without bool/int confusion."""
    if expected is None:
        return actual is None
    if isinstance(expected, bool):
        return isinstance(actual, bool) and (actual is expected)
    if isinstance(expected, int):
        return isinstance(actual, int) and not isinstance(actual, bool) and (actual == expected)
    if isinstance(expected, float):
        return isinstance(actual, (int, float)) and not isinstance(actual, bool) and (float(actual) == float(expected))
    return type(actual) is type(expected) and actual == expected


def _reject_duplicate_json_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    """json object_pairs_hook rejecting duplicate object keys at every nesting depth."""
    out: Dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ManifestValidationError(f"Duplicate JSON key '{k}' is prohibited in stored manifests.")
        out[k] = v
    return out


def _reject_nonfinite_json_constant(token: str) -> Any:
    """Reject non-standard JSON NaN/Infinity/-Infinity constants."""
    raise ManifestValidationError(f"Non-finite JSON constant '{token}' is prohibited in stored manifests.")


def classify_manifest_profile(
    manifest_version: Any,
    analysis_spec_keys: Any,
) -> ManifestProfileSpec:
    """Identify exact immutable manifest compatibility profile or fail closed."""
    if not isinstance(manifest_version, str) or manifest_version not in SUPPORTED_MANIFEST_VERSIONS:
        raise ManifestValidationError(f"Unsupported manifest_version '{manifest_version}'.")
    key_set = frozenset(analysis_spec_keys)
    unknown = key_set - MANIFEST_ANALYSIS_SPEC_V3_FIELDS
    if unknown:
        raise ManifestValidationError(
            f"Unexpected fields in analysis_specification: {sorted(unknown)}."
        )
    profile = _FIELD_SET_TO_PROFILE.get((manifest_version, key_set))
    if profile is None:
        raise ManifestValidationError(
            f"Unsupported or partial analysis_specification field profile ({len(key_set)} fields) "
            f"for manifest_version '{manifest_version}'."
        )
    return profile


def _validate_raw_json_types(raw_obj: Dict[str, Any], raw_aspec: Dict[str, Any]) -> None:
    """Enforce strict JSON primitive types prior to Pydantic model hydration."""
    missing_top = _REQUIRED_MANIFEST_TOP_LEVEL_KEYS - set(raw_obj.keys())
    if missing_top:
        raise ManifestValidationError(f"Stored manifest missing required top-level fields: {sorted(missing_top)}.")
    extra_top = set(raw_obj.keys()) - _ALLOWED_MANIFEST_TOP_LEVEL_KEYS
    if extra_top:
        raise ManifestValidationError(f"Stored manifest contains unexpected top-level fields: {sorted(extra_top)}.")

    for req_str in ("manifest_version", "experiment_id", "name", "created_at_utc", "manifest_hash"):
        if not isinstance(raw_obj[req_str], str) or not raw_obj[req_str].strip():
            raise ManifestValidationError(f"Stored manifest field '{req_str}' must be a non-empty string.")
    for opt_str in ("description", "research_question"):
        if opt_str in raw_obj and raw_obj[opt_str] is not None and not isinstance(raw_obj[opt_str], str):
            raise ManifestValidationError(f"Stored manifest field '{opt_str}' must be a string or null.")

    if not isinstance(raw_obj["representations"], dict) or not raw_obj["representations"]:
        raise ManifestValidationError("Stored manifest 'representations' must be a non-empty object.")
    if not isinstance(raw_obj["comparisons"], list):
        raise ManifestValidationError("Stored manifest 'comparisons' must be a list.")

    for k, val in raw_aspec.items():
        if k in _ASPEC_STR_FIELDS:
            if not isinstance(val, str):
                raise ManifestValidationError(f"analysis_specification.{k} must be a string.")
        elif k in _ASPEC_INT_FIELDS:
            if not isinstance(val, int) or isinstance(val, bool):
                raise ManifestValidationError(f"analysis_specification.{k} must be an integer.")
        elif k in _ASPEC_BOOL_FIELDS:
            if not isinstance(val, bool):
                raise ManifestValidationError(f"analysis_specification.{k} must be a boolean.")
        elif k in _ASPEC_OPT_FLOAT_FIELDS:
            if val is not None and (not isinstance(val, (int, float)) or isinstance(val, bool)):
                raise ManifestValidationError(f"analysis_specification.{k} must be a number or null.")
        else:
            if not isinstance(val, (int, float)) or isinstance(val, bool):
                raise ManifestValidationError(f"analysis_specification.{k} must be a number.")

    for rep_key, rep_cfg in raw_obj["representations"].items():
        if not isinstance(rep_key, str) or not isinstance(rep_cfg, dict):
            raise ManifestValidationError("Each representation entry must be an object keyed by string ID.")
        rep_inner = rep_cfg.get("representation")
        if not isinstance(rep_inner, dict):
            raise ManifestValidationError(f"Representation '{rep_key}' missing 'representation' object.")
        if "spatial_resolution" in rep_inner and (
            not isinstance(rep_inner["spatial_resolution"], (int, float))
            or isinstance(rep_inner["spatial_resolution"], bool)
        ):
            raise ManifestValidationError(f"representations.{rep_key}.representation.spatial_resolution must be numeric.")
        if "min_valid_fraction" in rep_inner and (
            not isinstance(rep_inner["min_valid_fraction"], (int, float))
            or isinstance(rep_inner["min_valid_fraction"], bool)
        ):
            raise ManifestValidationError(f"representations.{rep_key}.representation.min_valid_fraction must be numeric.")
        if "sampling_density" in rep_inner and rep_inner["sampling_density"] is not None and (
            not isinstance(rep_inner["sampling_density"], (int, float))
            or isinstance(rep_inner["sampling_density"], bool)
        ):
            raise ManifestValidationError(f"representations.{rep_key}.representation.sampling_density must be numeric or null.")
        if "sampling_seed" in rep_inner and rep_inner["sampling_seed"] is not None and (
            not isinstance(rep_inner["sampling_seed"], int) or isinstance(rep_inner["sampling_seed"], bool)
        ):
            raise ManifestValidationError(f"representations.{rep_key}.representation.sampling_seed must be an integer or null.")


@dataclass(frozen=True)
class ParsedStoredManifest:
    """Strictly parsed manifest along with its immutable pre-Pydantic compatibility profile."""
    manifest: ExperimentManifestModel
    profile: ManifestProfileSpec
    raw_analysis_spec_keys: FrozenSet[str]


def parse_stored_manifest_strict(raw_json: str) -> ParsedStoredManifest:
    """
    Strictly parse persisted manifest JSON before Pydantic hydration.

    Rejects:
      - empty or malformed JSON
      - duplicate JSON keys at any nesting level
      - non-finite JSON constants (NaN/Infinity)
      - unsupported or missing manifest_version
      - unexpected/unknown fields at any level
      - arbitrary partial AnalysisSpecification field sets
      - invalid JSON primitive types
    """
    if not isinstance(raw_json, str) or not raw_json.strip():
        raise ManifestValidationError("Stored manifest_json is empty or missing.")
    try:
        raw_obj = json.loads(
            raw_json,
            object_pairs_hook=_reject_duplicate_json_keys,
            parse_constant=_reject_nonfinite_json_constant,
        )
    except ManifestValidationError:
        raise
    except Exception as exc:
        raise ManifestValidationError(f"Malformed stored manifest JSON: {type(exc).__name__}.") from exc

    if not isinstance(raw_obj, dict):
        raise ManifestValidationError("Stored manifest root must be a JSON object.")

    raw_aspec = raw_obj.get("analysis_specification")
    if not isinstance(raw_aspec, dict):
        raise ManifestValidationError("Stored manifest 'analysis_specification' must be a JSON object.")

    profile = classify_manifest_profile(raw_obj.get("manifest_version"), raw_aspec.keys())
    _validate_raw_json_types(raw_obj, raw_aspec)

    try:
        manifest = ExperimentManifestModel.model_validate(raw_obj)
    except Exception as exc:
        raise ManifestValidationError(f"Stored manifest schema validation failed: {type(exc).__name__}.") from exc

    manifest.set_verified_profile_id(profile.profile_id)
    return ParsedStoredManifest(
        manifest=manifest,
        profile=profile,
        raw_analysis_spec_keys=frozenset(raw_aspec.keys()),
    )


assert len(MANIFEST_ANALYSIS_SPEC_V1_FIELDS) == 12
assert len(MANIFEST_ANALYSIS_SPEC_V2_FIELDS) == 17
assert len(MANIFEST_ANALYSIS_SPEC_V3_FIELDS) == 26
assert MANIFEST_ANALYSIS_SPEC_V3_FIELDS == frozenset(AnalysisSpecification.model_fields.keys())
assert frozenset(HISTORICAL_OMITTED_ANALYSIS_SPEC_DEFAULTS.keys()) == (
    MANIFEST_ANALYSIS_SPEC_V3_FIELDS - MANIFEST_ANALYSIS_SPEC_V1_FIELDS
)


class SourceProvenance(BaseModel):
    """Cryptographic provenance of the raw source dataset."""
    dataset_provider: str = Field(default="NOAA NCEI")
    dataset_name: str = Field(default="NOAA Daily Optimum Interpolation SST (OISST) v2.1")
    dataset_version: str = Field(default="v02r01")
    product_type: str = Field(default="AVHRR-only")
    source_url: str = Field(description="Base URL or access URI for raw data")
    download_timestamp_utc: str = Field(description="UTC timestamp of file retrieval")
    source_file_name: str = Field(description="File name of assembled source dataset")
    source_file_checksum: str = Field(description="Raw file SHA-256 byte digest for integrity verification")
    local_cache_key: str = Field(description="Local deterministic storage cache key")
    geographic_subset: Dict[str, float] = Field(description="Bounding box coordinates")
    study_period: Dict[str, str] = Field(description="Start and end dates")


class TransformationProvenance(BaseModel):
    """Provenance of data preprocessing, mask application, and coarsening."""
    mask_source: str = Field(default="NOAA OISST official landsea mask")
    spatial_aggregation_method: str = Field(default="Spherical quadrangle authalic area weighting")
    temporal_aggregation_convention: str = Field(
        default="ISO 8601 calendar periods with >= 50% temporal completeness"
    )
    area_calculation_method: str = Field(default="Exact spherical boundaries (R = 6371.007180918475 km)")
    missing_data_policy: str = Field(default="Strict non-imputation; dynamic daily valid area weighting")
    coverage_threshold: float = Field(default=0.50)
    transformation_parameters: Dict[str, Any] = Field(default_factory=dict)


class AnalysisProvenance(BaseModel):
    """Provenance of statistical regression, uncertainty estimation, and comparison algorithms."""
    model_config = ConfigDict(protected_namespaces=())
    model_identifier: str = Field(default="HarmonicRegression v2.1.0")
    model_parameters: Dict[str, Any] = Field(default_factory=dict)
    hac_estimator: str = Field(default="Newey-West Bartlett kernel")
    hac_bandwidth_rule: str = Field(default="frequency_aware")
    bootstrap_method: str = Field(default="Circular Moving Block Bootstrap (MBB)")
    block_length_method: str = Field(default="Politis & White (2004) / Patton et al. (2009)")
    bootstrap_replications: int = Field(default=200)
    random_seed: int = Field(description="Deterministic PRNG seed")
    prot_threshold: float = Field(default=0.010)
    phase_cutoff: float = Field(default=0.05)
    statistical_classification_method: str = Field(default="Two One-Sided Tests (TOST) Equivalence")


class SoftwareProvenance(BaseModel):
    """Reproducibility environment, runtime, and software dependency versions."""
    git_commit: Optional[str] = Field(default=None, description="Git commit hash if in a git repository")
    git_dirty: bool = Field(default=False, description="Whether uncommitted changes exist")
    python_version: str = Field(description="Python runtime version")
    dependency_versions: Dict[str, str] = Field(description="Exact pinned versions of core dependencies")
    os_platform: str = Field(description="Operating system details")
    app_version: str = Field(default="0.3.0", description="OceanX software version")
    captured_at_utc: Optional[str] = Field(
        default=None,
        description="UTC timestamp at which the runtime environment was captured (execution lineage only)",
    )
    hostname: Optional[str] = Field(
        default=None,
        description="Hostname of the executing machine (execution lineage only)",
    )


class ExperimentProvenanceRecord(BaseModel):
    """Master provenance record combining source, transformation, analysis, and environment."""
    experiment_id: str
    source_provenance: SourceProvenance
    transformation_provenance: TransformationProvenance
    analysis_provenance: AnalysisProvenance
    software_provenance: SoftwareProvenance
    canonical_sha256: str = Field(
        description="RFC 8785 canonical hash of the immutable scientific identity; kept for backward compatibility"
    )
    scientific_provenance_sha256: Optional[str] = Field(
        default=None,
        description="RFC 8785 hash of data identity, transformation rules, and analysis specification",
    )
    execution_lineage_sha256: Optional[str] = Field(
        default=None,
        description="RFC 8785 hash of non-scientific execution metadata (timestamp, host, software environment)",
    )


class ArtifactMetadata(BaseModel):
    """Metadata tracking large scientific artifacts persisted to filesystem storage."""
    artifact_id: str = Field(description="Unique artifact UUID")
    experiment_id: str = Field(description="Associated experiment UUID")
    associated_id: str = Field(description="Associated entity ID (e.g. 'REP_0', 'REP_0_vs_REP_1')")
    artifact_type: str = Field(description="Artifact format: netcdf_dataset, parameter_maps_npz, timeseries_json")
    file_path: str = Field(description="Absolute or workspace-relative path to artifact file")
    file_size_bytes: int = Field(description="File size in bytes")
    sha256_checksum: str = Field(description="Cryptographic SHA-256 checksum of the file bytes")
    created_at_utc: str = Field(description="ISO 8601 UTC creation timestamp")


class RepresentationExecutionResult(BaseModel):
    """Complete execution and analysis result for a single representation."""
    rep_id: str
    status: Literal["SUCCESS", "FAILED"]
    config: EvidenceConfiguration
    validation_passed: bool
    regional_summary: Optional[RegionalTimeSeriesResult] = None
    regional_trend_result: Optional[RegionalTrendResult] = None
    hac_inference: Optional[HACInferenceResult] = None
    bootstrap_result: Optional[BootstrapResult] = None
    spatial_parameter_summary: Dict[str, Any] = Field(default_factory=dict)
    coverage_diagnostics: Dict[str, Any] = Field(default_factory=dict)
    warnings: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    artifact_references: Dict[str, str] = Field(default_factory=dict)
    provenance_hash: Optional[str] = None


class ComparisonExecutionResult(BaseModel):
    """Complete execution result for a comparison between baseline and an alternative representation."""
    comparison_id: str
    baseline_id: str
    alternative_id: str
    changed_dimension: str
    fixed_dimensions: Dict[str, Any]
    status: Literal["SUCCESS", "FAILED"]
    paired_inference: Optional[PairedInferenceResult] = None
    spatial_comparison: Optional[SpatialComparisonResult] = None
    stability_classification: Optional[StabilityClassificationResult] = None
    attribution: Optional[AttributionResult] = None
    uncertainty_method_selected: Optional[str] = Field(
        default=None,
        description="Uncertainty quantification method selected for TOST",
    )
    method_b_evaluation: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Method B applicability evaluation details and clause verification",
    )
    paired_support_summary: Dict[str, Any] = Field(
        default_factory=dict,
        description="Paired support granularity summary (1D regional-mean timesteps and shared grid cell-day observations)",
    )
    error_message: Optional[str] = None


class ExperimentExecutionSummary(BaseModel):
    """High-level summary of experiment execution state, timing, and reproducibility."""
    experiment_id: str
    name: str
    lifecycle_state: LifecycleState
    is_full_success: bool
    is_partial_scientific_failure: bool
    created_at_utc: str
    started_at_utc: Optional[str] = None
    completed_at_utc: Optional[str] = None
    duration_seconds: Optional[float] = None
    reproducibility_distinction: Dict[str, str] = Field(
        default_factory=lambda: {
            "bitwise": "Bitwise reproducible across identical OS, Python, and package lock environment",
            "numerical": "Numerically reproducible within float tolerance (1e-6) across platforms",
            "scientific": "Scientifically invariant: Stability classification and TOST equivalence preserved",
        }
    )
    manifest_hash: str
    global_seed: int
    error_details: List[str] = Field(default_factory=list)
    overall_stability: Optional[str] = Field(default=None, description="Overall experiment stability classification")
    rsi_score: Optional[float] = Field(default=None, description="Final Representation Stability Index (RSI)")


class ExperimentResult(BaseModel):
    """Master structured output object containing the complete experiment results and artifacts."""
    manifest: ExperimentManifestModel
    summary: ExperimentExecutionSummary
    lifecycle_history: List[LifecycleEvent]
    provenance: Optional[ExperimentProvenanceRecord] = None
    representations: Dict[str, RepresentationExecutionResult]
    comparisons: Dict[str, ComparisonExecutionResult]
    artifacts: List[ArtifactMetadata] = Field(default_factory=list)
    rsi: Optional[RSIResult] = Field(default=None, description="Experiment-level Representation Stability Index evaluation")
    multidimensional_attribution: Optional[MultidimensionalAttributionResult] = Field(
        default=None, description="Multidimensional attribution across temporal and spatial scales"
    )
