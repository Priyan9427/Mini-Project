"""
Data contracts and schema definitions for the OceanX representation engine.

Defines typed configurations, area accounting structures, and metadata contracts
for oceanographic representations across temporal scale, spatial scale, and sampling density.
"""

from typing import Annotated, Dict, Literal, Optional, Tuple
from pydantic import BaseModel, Field, StringConstraints


CANONICAL_REPRESENTATION_IDS = ("REP_0", "REP_1", "REP_2", "REP_3", "REP_4")
SAMPLING_STRATEGIES = ("stratified_observation", "spatial_pixel", "temporal_random")
RepresentationID = Annotated[str, StringConstraints(pattern=r"^REP_[A-Za-z0-9_]+$")]


class RepresentationConfig(BaseModel):
    """Configuration specification for a single scientific representation."""
    id: RepresentationID = Field(description="Unique representation identifier (e.g. REP_0, REP_SAMP_75)")
    name: str = Field(description="Descriptive scientific label")
    temporal_resolution: Literal["daily", "weekly", "monthly"] = Field(
        description="Temporal aggregation frequency"
    )
    spatial_resolution: float = Field(
        description="Spatial grid cell resolution in degrees (0.25, 0.50, or 1.00)"
    )
    bounding_box: Optional[Dict[str, float]] = Field(
        default=None,
        description=(
            "Optional nested spatial subdomain in cell-edge coordinates "
            "(lat_min, lat_max, lon_min, lon_max); None preserves the full baseline domain"
        ),
    )
    description: str = Field(description="Detailed scientific description of transformation")
    min_valid_fraction: float = Field(
        default=0.50,
        description="Minimum valid observation/ocean fraction required for validity (inclusive 50% threshold)",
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
        description="Canonical representation dimension varied relative to REP_0 baseline",
    )
    sampling_density: Optional[float] = Field(
        default=None,
        gt=0.0,
        le=1.0,
        description="Observation retention fraction in (0.0, 1.0]; None or 1.0 indicates 100% full observations",
    )
    sampling_strategy: Optional[Literal["full", "stratified_observation", "spatial_pixel", "temporal_random"]] = Field(
        default=None,
        description="Deterministic sampling strategy applied when sampling_density < 1.0",
    )
    sampling_seed: Optional[int] = Field(
        default=None,
        ge=0,
        description="Deterministic PRNG seed used for sampling density subselection",
    )


class AreaAccountingSummary(BaseModel):
    """Area conservation and accounting summary for a spatial grid."""
    spatial_resolution: float = Field(description="Grid cell resolution in degrees")
    total_geometric_area_km2: float = Field(description="Sum of quadrangle areas over all cells in domain")
    total_effective_ocean_area_km2: float = Field(
        description="Sum of physical ocean area represented (sum(A_i * f_ocean_i))"
    )
    total_excluded_coastal_area_km2: float = Field(
        description="Ocean area rejected by the 50% geographic ocean mask threshold"
    )
    total_admitted_ocean_area_km2: float = Field(
        description="Ocean area admitted by the 50% geographic ocean mask (GOM=True)"
    )
    total_cells: int = Field(description="Total number of grid cells in the spatial domain")
    ocean_cells_admitted: int = Field(description="Number of grid cells passing GOM >= 0.50")
    land_cells_excluded: int = Field(description="Number of grid cells failing GOM (< 0.50)")
    mean_ocean_fraction: float = Field(description="Unweighted mean fractional ocean coverage across all cells")


class RepresentationProvenance(BaseModel):
    """Cryptographic provenance and scientific lineage for an oceanographic representation."""
    rep_id: RepresentationID = Field(description="Representation identifier")
    name: str = Field(description="Human-readable title")
    temporal_resolution: str = Field(description="Daily, Weekly, or Monthly")
    spatial_resolution: float = Field(description="0.25, 0.50, or 1.00 degrees")
    study_period_start: str = Field(description="ISO date string for start of study period")
    study_period_end: str = Field(description="ISO date string for end of study period")
    bounding_box: Dict[str, float] = Field(description="lat_min, lat_max, lon_min, lon_max")
    expected_timesteps: int = Field(description="Expected time dimension length")
    actual_timesteps: int = Field(description="Actual time dimension length in dataset")
    grid_shape: Tuple[int, int] = Field(description="(lat_count, lon_count)")
    canonical_sha256: str = Field(description="RFC 8785 canonical JSON SHA-256 hash of representation metadata")
    created_at_utc: str = Field(description="UTC timestamp of generation")
    source_product: str = Field(default="NOAA OISST v2.1 AVHRR-only Daily")
    dimension_role: Optional[str] = None
    source_grid_shape: Optional[Tuple[int, int]] = None
    spatial_aggregation_factor: Optional[int] = None
    eligible_ocean_cells: Optional[int] = None
    contributing_daily_observations_total: Optional[int] = None
    temporal_binning_rule: Optional[str] = None
    sampling_density: Optional[float] = None
    sampling_strategy: Optional[str] = None
    sampling_seed: Optional[int] = None
    retained_observation_count: Optional[int] = None
    original_observation_count: Optional[int] = None


class RepresentationManifest(BaseModel):
    """Manifest cataloging all representations in an experiment run."""
    manifest_version: str = Field(default="1.0.0")
    created_at_utc: str = Field(description="UTC timestamp of manifest creation")
    canonicalization_standard: str = Field(default="RFC 8785 (JSON Canonicalization Scheme)")
    hash_algorithm: str = Field(default="SHA-256")
    source_dataset: str = Field(default="NOAA OISST v2.1 AVHRR-only Daily")
    study_period: Dict[str, str] = Field(description="start_date and end_date")
    domain: Dict[str, float] = Field(description="Bounding box coordinates")
    representations: Dict[str, RepresentationProvenance] = Field(
        description="Dictionary mapping REP_X to its provenance record"
    )
