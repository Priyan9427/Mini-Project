"""
Source-Agnostic Ocean Evidence Data Contracts.

Defines structured Pydantic schemas for multi-source observational datasets across:
1. NOAA OISST v2.1 (regular 0.25° gridded L4 satellite SST analysis)
2. ARGO profiling floats (irregular Lagrangian 4D temperature/salinity profiles)
3. RAMA moored buoys / OceanSITES moorings (fixed Eulerian depth-resolved time series)
4. Depth-resolved / near-surface vertical temperature subsets

Preserves sensor geometry, QC policy, pressure-vs-depth separation, and
scientific compatibility status without coercing incompatible measurements into
a single homogeneous array.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class SourceSystem(str, Enum):
    """Supported official ocean observing systems."""
    NOAA_OISST = "noaa_oisst"
    ARGO = "argo"
    RAMA = "rama"
    UNKNOWN = "unknown"


class ObservationGeometry(str, Enum):
    """Physical spatial sampling geometry of an observational dataset."""
    GRIDDED_2D = "gridded_2d"
    LAGRANGIAN_PROFILE = "lagrangian_profile"
    FIXED_MOORING = "fixed_station"
    MIXED = "mixed"


class DepthScope(str, Enum):
    """Vertical sampling domain classification."""
    SATELLITE_SURFACE = "satellite_surface"
    NEAR_SURFACE = "near_surface"
    SUBSURFACE = "subsurface"
    DEPTH_RESOLVED = "depth_resolved"
    DEPTH_BIN = "depth_bin"
    UNKNOWN = "unknown"


class CompatibilityStatus(str, Enum):
    """Explicit scientific compatibility status between evidence sources or configurations."""
    COMPATIBLE = "COMPATIBLE"
    COMPATIBLE_WITH_LIMITATIONS = "COMPATIBLE_WITH_LIMITATIONS"
    NOT_COMPATIBLE = "NOT_COMPATIBLE"
    INSUFFICIENT_METADATA = "INSUFFICIENT_METADATA"


class SourceVariableSpec(BaseModel):
    """Specification of a measured geophysical variable and its CF metadata."""
    name: str
    standard_name: Optional[str] = None
    canonical_quantity: Literal["temperature", "salinity", "sea_ice", "error", "pressure", "other"] = "other"
    units: Optional[str] = None
    is_adjusted: bool = False
    qc_variable: Optional[str] = None
    notes: Optional[str] = None


class DepthRange(BaseModel):
    """Vertical range and measurement-basis metadata."""
    min_depth_m: Optional[float] = None
    max_depth_m: Optional[float] = None
    min_pressure_dbar: Optional[float] = None
    max_pressure_dbar: Optional[float] = None
    nominal_depth_m: Optional[float] = None
    depth_scope: DepthScope = DepthScope.UNKNOWN
    depth_derivation_method: Optional[str] = None


class VerticalLevelSummary(BaseModel):
    """Summary statistics within one discrete depth bin (no interpolation or imputation)."""
    bin_id: str
    label: str
    min_depth_m: float
    max_depth_m: float
    measurement_count: int = 0
    valid_measurement_count: int = 0
    unique_profiles_or_stations: int = 0
    mean_value: Optional[float] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    std_value: Optional[float] = None
    units: Optional[str] = None
    has_missing_gap: bool = False


class QCAccounting(BaseModel):
    """Transparent accounting of quality control flags, data modes, and rejections."""
    qc_standard: str = "unspecified"
    accepted_qc_flags: List[str] = Field(default_factory=list)
    total_raw_measurements: int = 0
    accepted_measurements: int = 0
    rejected_qc_measurements: int = 0
    rejected_missing_or_nan: int = 0
    rejected_physical_bounds: int = 0
    rejected_duplicate_records: int = 0
    #: Observations excluded because no documented QC decision existed for them.
    #: Distinct from ``rejected_qc_measurements`` (documented rejection).
    rejected_qc_unavailable: int = 0
    #: Observations excluded because they fell outside the requested depth window.
    #: Recorded so that silent drops are visible in the accounting.
    excluded_outside_depth_window: int = 0
    valid_fraction: float = 0.0
    data_mode_counts: Dict[str, int] = Field(default_factory=dict)
    qc_flag_counts: Dict[str, int] = Field(default_factory=dict)
    #: Counts per resolved :class:`QCState` value (ACCEPTED_DOCUMENTED,
    #: REJECTED_DOCUMENTED, QC_UNAVAILABLE, QC_UNKNOWN, QC_METADATA_MALFORMED).
    qc_state_counts: Dict[str, int] = Field(default_factory=dict)
    adjusted_preferred: bool = True
    adjusted_measurement_count: int = 0
    raw_fallback_measurement_count: int = 0


class SpatialExtentSummary(BaseModel):
    """Geographic bounding box and coordinate sampling summary."""
    lat_min: Optional[float] = None
    lat_max: Optional[float] = None
    lon_min: Optional[float] = None
    lon_max: Optional[float] = None
    inside_requested_domain_count: int = 0
    outside_requested_domain_count: int = 0
    requested_bbox: Optional[Dict[str, float]] = None


class TemporalExtentSummary(BaseModel):
    """Temporal span and sampling cadence summary."""
    start_utc: Optional[str] = None
    end_utc: Optional[str] = None
    unique_dates: int = 0
    expected_nominal_cadence: Optional[str] = None
    mean_observations_per_day: Optional[float] = None


class PointProfileObservation(BaseModel):
    """Single validated in-situ observation from an ARGO float or RAMA mooring."""
    observation_id: str
    source_system: SourceSystem
    platform_or_station_id: str
    wmo_platform_code: Optional[str] = None
    cycle_number: Optional[int] = None
    timestamp_utc: str
    latitude: float
    longitude: float
    pressure_dbar: Optional[float] = None
    depth_m: Optional[float] = None
    depth_method: Optional[str] = None
    variable_name: str
    value: float
    units: str
    qc_flag: Optional[str] = None
    #: Explicit resolved QC state: ACCEPTED_DOCUMENTED, REJECTED_DOCUMENTED,
    #: QC_UNAVAILABLE, QC_UNKNOWN, or QC_METADATA_MALFORMED. Absent QC is never
    #: represented as acceptance.
    qc_state: Optional[str] = None
    data_mode: Optional[str] = None
    is_adjusted: bool = False
    salinity_psu: Optional[float] = None
    salinity_qc_flag: Optional[str] = None
    source_file: Optional[str] = None
    source_sha256: Optional[str] = None


class SourceProfileSummary(BaseModel):
    """Summary of one ARGO float cycle or RAMA mooring profile."""
    profile_key: str
    platform_or_station_id: str
    cycle_number: Optional[int] = None
    timestamp_utc: str
    latitude: float
    longitude: float
    measurement_count: int
    valid_measurement_count: int
    min_depth_m: Optional[float] = None
    max_depth_m: Optional[float] = None
    near_surface_temp_degC: Optional[float] = None
    mean_temp_degC: Optional[float] = None
    data_mode: Optional[str] = None
    position_qc: Optional[str] = None
    source_file: Optional[str] = None


class SourceStationSummary(BaseModel):
    """Summary of a fixed RAMA moored buoy station or ARGO float platform."""
    platform_or_station_id: str
    wmo_platform_code: Optional[str] = None
    source_system: SourceSystem
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    in_requested_bbox: bool = False
    available_depths_m: List[float] = Field(default_factory=list)
    start_utc: Optional[str] = None
    end_utc: Optional[str] = None
    total_measurements: int = 0
    valid_measurements: int = 0
    mean_surface_temp_degC: Optional[float] = None


class SourceProvenanceRecord(BaseModel):
    """Traceable origin, endpoint, file checksum, and parser lineage for an ingested source dataset."""
    source_system: SourceSystem
    provider: str
    dataset_name: str
    endpoint_url: Optional[str] = None
    cached_files: List[Dict[str, Any]] = Field(default_factory=list)
    combined_sha256: str
    ingested_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    parser_version: str = "4B.1.0"
    notes: List[str] = Field(default_factory=list)


class SourceDatasetRecord(BaseModel):
    """Canonical source-agnostic record summarizing any ingested observational source."""
    source_dataset_id: str
    source_system: SourceSystem
    dataset_label: str
    observation_geometry: ObservationGeometry
    variables: List[SourceVariableSpec] = Field(default_factory=list)
    primary_variable: SourceVariableSpec
    depth_range: DepthRange = Field(default_factory=DepthRange)
    spatial_extent: SpatialExtentSummary = Field(default_factory=SpatialExtentSummary)
    temporal_extent: TemporalExtentSummary = Field(default_factory=TemporalExtentSummary)
    qc_accounting: QCAccounting = Field(default_factory=QCAccounting)
    profile_count: int = 0
    platform_or_station_count: int = 0
    vertical_bins: List[VerticalLevelSummary] = Field(default_factory=list)
    station_summaries: List[SourceStationSummary] = Field(default_factory=list)
    profile_summaries: List[SourceProfileSummary] = Field(default_factory=list)
    provenance: SourceProvenanceRecord
    warnings: List[str] = Field(default_factory=list)


class CompatibilityDimensionResult(BaseModel):
    """Evaluation of a single compatibility dimension between source datasets."""
    dimension: str
    status: CompatibilityStatus
    summary: str
    details: Dict[str, Any] = Field(default_factory=dict)


class CompatibilityReport(BaseModel):
    """Complete scientific compatibility & harmonization assessment between two source datasets."""
    baseline_dataset_id: str
    comparison_dataset_id: str
    baseline_source: SourceSystem
    comparison_source: SourceSystem
    overall_status: CompatibilityStatus
    dimensions: List[CompatibilityDimensionResult] = Field(default_factory=list)
    statistical_inference_supported: bool = False
    inference_policy_status: Literal["SUPPORTED", "UNSUPPORTED"] = "UNSUPPORTED"
    supported_analysis_modes: List[str] = Field(default_factory=list)
    unsupported_reason: Optional[str] = None
    limitations: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    overlap_metrics: Dict[str, Any] = Field(default_factory=dict)
    evaluated_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class SourceCatalogEntry(BaseModel):
    """Catalog metadata describing an available official ocean source adapter."""
    source_system: SourceSystem
    display_name: str
    provider: str
    observation_geometry: ObservationGeometry
    availability_status: Literal["ACTIVE", "CONDITIONAL", "DEGRADED", "UNAVAILABLE"]
    primary_endpoint: str
    backup_endpoints: List[str] = Field(default_factory=list)
    variables: List[str] = Field(default_factory=list)
    depth_capability: str
    spatial_coverage_note: str
    temporal_coverage_note: str
    known_limitations: List[str] = Field(default_factory=list)
