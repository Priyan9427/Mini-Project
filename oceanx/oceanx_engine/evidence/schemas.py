"""
Formal Evidence Configuration Schema for OceanX (Implementation 01).

Cleanly separates:
1. Representation: how ocean observations are spatially, temporally, vertically (depth),
   and statistically (sampling/missing-data) transformed or organized.
2. Composition: which datasets, observing systems, observation subsets, and variables
   are included or excluded.

Every configuration has a deterministic RFC 8785 canonical representation and SHA-256
content identity (`config_hash`, `representation_hash`, `composition_hash`) plus lossless
interoperability with OceanX's frozen manifest contracts (`EvidenceConfiguration`).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple, Union
from pydantic import BaseModel, ConfigDict, Field, model_validator

from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthScope,
    SourceDatasetRecord,
    SourceSystem,
)
from oceanx.oceanx_engine.orchestration.contracts import (
    CapabilityStatus,
    EvidenceComposition,
    EvidenceConfiguration,
    EvidenceRepresentation,
)
from oceanx.oceanx_engine.orchestration.manifest import (
    SUPPORTED_SPATIAL_ALTERNATIVES,
    SUPPORTED_TEMPORAL_ALTERNATIVES,
)
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256
from oceanx.oceanx_engine.representation.sampling import format_sampling_rep_id


NOAA_BASELINE_DATASET_ID = "noaa_oisst_v21_bob"


def _sorted_unique_strs(values: Sequence[str]) -> List[str]:
    return sorted({str(v).strip() for v in values if str(v).strip()})


def _normalize_float_bounds(bbox: Dict[str, float]) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for k in ("lat_min", "lat_max", "lon_min", "lon_max"):
        if k in bbox:
            val = float(bbox[k])
            if not math.isfinite(val):
                raise ValueError(f"Non-finite bounding_box coordinate {k}={bbox[k]!r}.")
            out[k] = round(val, 6)
    for k, v in sorted(bbox.items()):
        if k not in out:
            val = float(v)
            if not math.isfinite(val):
                raise ValueError(f"Non-finite bounding_box coordinate {k}={v!r}.")
            out[k] = round(val, 6)
    return out


class SpatialRepresentationSpec(BaseModel):
    """Spatial representation parameters: bounds, grid resolution, aggregation, and mask."""

    model_config = ConfigDict(extra="forbid")

    bounding_box: Dict[str, float] = Field(
        default_factory=lambda: {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        description="Geographic bounding box with lat_min, lat_max, lon_min, lon_max",
    )
    grid_resolution_deg: Optional[float] = Field(
        default=0.25,
        description="Grid cell resolution in degrees (e.g. 0.25, 0.50, 1.00; None for irregular profiles)",
    )
    spatial_aggregation: Literal[
        "native_grid",
        "coarsen_conservative",
        "area_weighted_mean",
        "point_colocation",
        "station_series",
    ] = Field(
        default="native_grid",
        description="Spatial aggregation/regridding strategy",
    )
    spatial_domain_name: str = Field(
        default="Bay of Bengal",
        description="Human-readable ocean domain name",
    )
    geographic_mask: str = Field(
        default="NOAA official landsea mask",
        description="Geographic land/sea mask identifier",
    )
    min_valid_fraction: float = Field(
        default=0.50,
        description="Minimum valid ocean/observation fraction for grid cell eligibility",
    )


class TemporalWindowSpec(BaseModel):
    """Named sub-window inside the overall temporal domain."""

    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=64)
    start_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


class TemporalRepresentationSpec(BaseModel):
    """Temporal domain, cadence, windows, and seasonal filters."""

    model_config = ConfigDict(extra="forbid")

    start_date: str = Field(default="2021-01-01", pattern=r"^\d{4}-\d{2}-\d{2}$")
    end_date: str = Field(default="2025-12-31", pattern=r"^\d{4}-\d{2}-\d{2}$")
    aggregation: Literal["daily", "weekly", "monthly", "raw"] = Field(
        default="daily",
        description="Temporal aggregation resolution",
    )
    sampling_frequency: str = Field(
        default="daily",
        description="Target temporal cadence label (e.g. daily, weekly, monthly, hourly, 10_day_cycle)",
    )
    temporal_windows: List[TemporalWindowSpec] = Field(
        default_factory=list,
        description="Optional sub-period windows evaluated within [start_date, end_date]",
    )
    seasonal_selections: List[Union[int, str]] = Field(
        default_factory=list,
        description="Optional month indices (1..12) or standard season codes (DJF, MAM, JJAS, SON)",
    )


class DepthRepresentationSpec(BaseModel):
    """Vertical depth domain, layer bins, and compatibility flags."""

    model_config = ConfigDict(extra="forbid")

    depth_scope: DepthScope = Field(
        default=DepthScope.SATELLITE_SURFACE,
        description="Vertical domain classification (satellite_surface, near_surface, subsurface, depth_resolved, depth_bin)",
    )
    surface_only: bool = Field(
        default=True,
        description="True when configuration uses surface (~0.2 m) or near-surface observations only",
    )
    min_depth_m: Optional[float] = Field(
        default=0.2,
        description="Minimum depth in meters (inclusive)",
    )
    max_depth_m: Optional[float] = Field(
        default=0.2,
        description="Maximum depth in meters (inclusive/half-open depending on bin)",
    )
    vertical_layers: List[str] = Field(
        default_factory=lambda: ["SURFACE_0_2M"],
        description="Discrete vertical bin IDs or layer labels",
    )
    require_depth_compatibility: bool = Field(
        default=True,
        description="Require compatible vertical regimes when comparing against baseline",
    )


class SamplingRepresentationSpec(BaseModel):
    """Controlled subsampling, observation subsetting, and missing-data rules."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["full", "controlled_subsample", "subset"] = Field(
        default="full",
        description="Observation retention mode",
    )
    sampling_density: float = Field(
        default=1.0,
        description="Target retained fraction of valid observations in (0.0, 1.0]",
    )
    sampling_strategy: Literal[
        "full",
        "stratified_observation",
        "spatial_pixel",
        "temporal_random",
    ] = Field(
        default="full",
        description="Deterministic sampling strategy when mode is controlled_subsample",
    )
    sampling_seed: Optional[int] = Field(
        default=None,
        description="Deterministic non-negative PRNG seed",
    )
    observation_subsets: Dict[str, Any] = Field(
        default_factory=dict,
        description="Observation-level subsetting criteria (e.g. qc_flags, data_modes, cycle_numbers)",
    )
    missing_data_policy: Literal[
        "preserve_nan_non_imputation",
        "exclude_below_threshold",
        "listwise_overlap",
        "zero_fill",
        "linear_interpolate",
    ] = Field(
        default="preserve_nan_non_imputation",
        description="Policy governing missing ocean observations",
    )


class FormalRepresentationSpec(BaseModel):
    """Complete multi-axis Evidence Representation definition."""

    model_config = ConfigDict(extra="forbid")

    spatial: SpatialRepresentationSpec = Field(default_factory=SpatialRepresentationSpec)
    temporal: TemporalRepresentationSpec = Field(default_factory=TemporalRepresentationSpec)
    depth: DepthRepresentationSpec = Field(default_factory=DepthRepresentationSpec)
    sampling: SamplingRepresentationSpec = Field(default_factory=SamplingRepresentationSpec)


class SourceSelectionSpec(BaseModel):
    """Single source dataset inclusion/exclusion & subsetting specification."""

    model_config = ConfigDict(extra="forbid")

    source_system: SourceSystem = Field(default=SourceSystem.NOAA_OISST)
    source_dataset_id: str = Field(default=NOAA_BASELINE_DATASET_ID, min_length=1, max_length=128)
    dataset_label: Optional[str] = Field(default="NOAA Daily Optimum Interpolation SST (OISST) v2.1")
    product_type: Optional[str] = Field(default="AVHRR-only")
    source_version: Optional[str] = Field(default="v02r01")
    variables: List[str] = Field(default_factory=lambda: ["sst"])
    observation_subsets: Dict[str, Any] = Field(default_factory=dict)
    included: bool = Field(default=True)


class SourceCompositionSpec(BaseModel):
    """Source composition describing included/excluded datasets, variables, and subsets."""

    model_config = ConfigDict(extra="forbid")

    sources: List[SourceSelectionSpec] = Field(
        default_factory=lambda: [SourceSelectionSpec()],
        description="Observational sources forming the evidence dataset",
    )
    excluded_sources: List[str] = Field(
        default_factory=list,
        description="Source systems or dataset IDs explicitly excluded",
    )
    combination_mode: Literal[
        "single_source",
        "multi_source_descriptive",
        "multi_source_fusion",
    ] = Field(
        default="single_source",
        description="How selected sources are combined",
    )
    primary_variable: str = Field(
        default="sst",
        description="Canonical primary measurement variable name",
    )


class DatasetCapabilityContext(BaseModel):
    """Known empirical/source capabilities used during scientific validation."""

    model_config = ConfigDict(extra="forbid")

    available_bbox: Dict[str, float] = Field(
        default_factory=lambda: {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0}
    )
    native_spatial_resolution_deg: float = 0.25
    native_temporal_cadence: str = "daily"
    available_start_date: Optional[str] = None
    available_end_date: Optional[str] = None
    available_days: Optional[int] = None
    available_depth_scopes: List[DepthScope] = Field(
        default_factory=lambda: [DepthScope.SATELLITE_SURFACE]
    )
    is_synthetic: bool = False
    registered_sources: Dict[str, SourceDatasetRecord] = Field(default_factory=dict)
    min_required_days_for_trend: int = 365


class EvidenceConfigSpec(BaseModel):
    """
    Canonical Formal Evidence Configuration pairing Representation and Composition.
    Automatically assigns a deterministic RFC 8785 `config_id` when omitted.
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0")
    config_id: Optional[str] = Field(
        default=None,
        description="Stable identifier (defaults to evcfg_<config_hash[:16]>)",
    )
    name: str = Field(default="NOAA OISST Baseline Configuration", min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    research_question: Optional[str] = Field(default=None, max_length=500)
    dimension_role: Optional[str] = Field(
        default=None,
        description="Primary axis varied relative to baseline (baseline, temporal_resolution, spatial_resolution, sampling_density, depth_layer, source_composition)",
    )
    representation: FormalRepresentationSpec = Field(default_factory=FormalRepresentationSpec)
    composition: SourceCompositionSpec = Field(default_factory=SourceCompositionSpec)

    @model_validator(mode="after")
    def _ensure_stable_id(self) -> "EvidenceConfigSpec":
        if not self.config_id:
            self.config_id = f"evcfg_{self.config_hash()[:16]}"
        return self

    def to_canonical_representation_dict(self) -> Dict[str, Any]:
        """Normalized dictionary of the representation axis for deterministic RFC 8785 hashing."""
        sp = self.representation.spatial
        tm = self.representation.temporal
        dp = self.representation.depth
        sm = self.representation.sampling

        norm_seasons = sorted(
            [str(s).strip().upper() if isinstance(s, str) else int(s) for s in tm.seasonal_selections],
            key=lambda x: (0, int(x)) if isinstance(x, int) else (1, str(x)),
        )
        norm_windows = sorted(
            [{"label": w.label.strip(), "start_date": w.start_date, "end_date": w.end_date} for w in tm.temporal_windows],
            key=lambda w: (w["start_date"], w["end_date"], w["label"]),
        )

        return {
            "spatial": {
                "bounding_box": _normalize_float_bounds(sp.bounding_box),
                "grid_resolution_deg": None if sp.grid_resolution_deg is None else round(float(sp.grid_resolution_deg), 6),
                "spatial_aggregation": sp.spatial_aggregation,
                "spatial_domain_name": sp.spatial_domain_name.strip(),
                "geographic_mask": sp.geographic_mask.strip(),
                "min_valid_fraction": round(float(sp.min_valid_fraction), 6),
            },
            "temporal": {
                "start_date": tm.start_date,
                "end_date": tm.end_date,
                "aggregation": tm.aggregation,
                "sampling_frequency": tm.sampling_frequency.strip().lower(),
                "temporal_windows": norm_windows,
                "seasonal_selections": norm_seasons,
            },
            "depth": {
                "depth_scope": dp.depth_scope.value,
                "surface_only": bool(dp.surface_only),
                "min_depth_m": None if dp.min_depth_m is None else round(float(dp.min_depth_m), 6),
                "max_depth_m": None if dp.max_depth_m is None else round(float(dp.max_depth_m), 6),
                "vertical_layers": _sorted_unique_strs(dp.vertical_layers),
                "require_depth_compatibility": bool(dp.require_depth_compatibility),
            },
            "sampling": {
                "mode": sm.mode,
                "sampling_density": round(float(sm.sampling_density), 6),
                "sampling_strategy": sm.sampling_strategy,
                "sampling_seed": sm.sampling_seed,
                "observation_subsets": dict(sorted(sm.observation_subsets.items())),
                "missing_data_policy": sm.missing_data_policy,
            },
        }

    def to_canonical_composition_dict(self) -> Dict[str, Any]:
        """Normalized dictionary of the source composition axis for RFC 8785 hashing."""
        norm_sources = sorted(
            [
                {
                    "source_system": s.source_system.value,
                    "source_dataset_id": s.source_dataset_id.strip(),
                    "product_type": s.product_type,
                    "source_version": s.source_version,
                    "variables": _sorted_unique_strs(s.variables),
                    "observation_subsets": dict(sorted(s.observation_subsets.items())),
                    "included": bool(s.included),
                }
                for s in self.composition.sources
            ],
            key=lambda x: (x["source_system"], x["source_dataset_id"]),
        )
        return {
            "sources": norm_sources,
            "excluded_sources": _sorted_unique_strs(self.composition.excluded_sources),
            "combination_mode": self.composition.combination_mode,
            "primary_variable": self.composition.primary_variable.strip().lower(),
        }

    def to_canonical_dict(self) -> Dict[str, Any]:
        """Canonical RFC 8785 payload identifying both evidence representation and composition."""
        return {
            "schema_version": self.schema_version,
            "representation": self.to_canonical_representation_dict(),
            "composition": self.to_canonical_composition_dict(),
        }

    def representation_hash(self) -> str:
        return compute_canonical_sha256(self.to_canonical_representation_dict())

    def composition_hash(self) -> str:
        return compute_canonical_sha256(self.to_canonical_composition_dict())

    def config_hash(self) -> str:
        return compute_canonical_sha256(self.to_canonical_dict())

    def to_legacy_evidence_configuration(
        self,
        representation_id: Optional[str] = None,
        representation_name: Optional[str] = None,
    ) -> EvidenceConfiguration:
        """
        Convert a supported single-source gridded NOAA OISST configuration into the legacy
        orchestration `EvidenceConfiguration` consumed by `ExperimentRunner`.
        """
        included_sources = [s for s in self.composition.sources if s.included]
        if (
            self.composition.combination_mode != "single_source"
            or len(included_sources) != 1
            or included_sources[0].source_system != SourceSystem.NOAA_OISST
        ):
            raise ValueError(
                "Only single-source gridded NOAA OISST configurations can be converted to legacy "
                "ExperimentRunner EvidenceConfiguration manifests."
            )
        if not self.representation.depth.surface_only or self.representation.depth.depth_scope != DepthScope.SATELLITE_SURFACE:
            raise ValueError(
                "Legacy ExperimentRunner supports only surface (~0.2 m) NOAA OISST configurations."
            )

        sp = self.representation.spatial
        tm = self.representation.temporal
        sm = self.representation.sampling

        if tm.aggregation == "raw":
            raise ValueError("Legacy ExperimentRunner requires temporal aggregation in {'daily', 'weekly', 'monthly'}.")
        if sp.grid_resolution_deg is None:
            raise ValueError("Legacy ExperimentRunner requires an explicit numeric grid_resolution_deg.")

        is_sampled = sm.mode == "controlled_subsample" or sm.sampling_density < 1.0 - 1e-9
        ev_rep = EvidenceRepresentation(
            temporal_resolution=tm.aggregation,
            spatial_resolution=float(sp.grid_resolution_deg),
            bounding_box=dict(sp.bounding_box),
            study_period={"start_date": tm.start_date, "end_date": tm.end_date},
            geographic_mask=sp.geographic_mask,
            min_valid_fraction=float(sp.min_valid_fraction),
            representation_id=representation_id,
            representation_name=representation_name,
            dimension_role=self.dimension_role if self.dimension_role in (
                "baseline",
                "temporal_resolution",
                "spatial_resolution",
                "sampling_density",
                "temporal_window",
                "spatial_subdomain",
                "depth_regime",
                "source_composition",
            ) else None,
            sampling_density=float(sm.sampling_density) if is_sampled else None,
            sampling_strategy=sm.sampling_strategy if is_sampled else None,
            sampling_seed=sm.sampling_seed if is_sampled else None,
            temporal_windows=[
                {"label": w.label, "start_date": w.start_date, "end_date": w.end_date}
                for w in tm.temporal_windows
            ],
            seasonal_selections=list(tm.seasonal_selections),
        )
        src = included_sources[0]
        ev_comp = EvidenceComposition(
            source_dataset=src.dataset_label or "NOAA Daily Optimum Interpolation SST (OISST) v2.1",
            product_type=src.product_type or "AVHRR-only",
            source_version=src.source_version or "v02r01",
            source_inclusion_rules={"sources": ["AVHRR-only Daily"]},
            status=CapabilityStatus.SUPPORTED,
        )
        return EvidenceConfiguration(representation=ev_rep, composition=ev_comp)

    @classmethod
    def from_legacy_evidence_configuration(
        cls,
        legacy: EvidenceConfiguration,
        *,
        rep_id: str = "REP_0",
        name: Optional[str] = None,
        description: Optional[str] = None,
        research_question: Optional[str] = None,
        config_id: Optional[str] = None,
    ) -> "EvidenceConfigSpec":
        """Build a formal `EvidenceConfigSpec` from an existing orchestration `EvidenceConfiguration`."""
        r = legacy.representation
        c = legacy.composition
        is_baseline = rep_id == "REP_0"
        spatial_res = round(float(r.spatial_resolution), 2)
        spatial_agg: Literal["native_grid", "coarsen_conservative"] = (
            "native_grid" if abs(spatial_res - 0.25) < 1e-6 else "coarsen_conservative"
        )
        is_sampled = r.sampling_density is not None and float(r.sampling_density) < 1.0 - 1e-9
        dim_role = r.dimension_role or (
            "baseline"
            if is_baseline
            else "temporal_resolution"
            if r.temporal_resolution != "daily"
            else "spatial_resolution"
            if spatial_res > 0.25 + 1e-6
            else "sampling_density"
            if is_sampled
            else "baseline"
        )
        return cls(
            config_id=config_id,
            name=name or r.representation_name or f"{rep_id} ({r.temporal_resolution}, {spatial_res:.2f}°)",
            description=description,
            research_question=research_question,
            dimension_role=dim_role,
            representation=FormalRepresentationSpec(
                spatial=SpatialRepresentationSpec(
                    bounding_box=dict(r.bounding_box),
                    grid_resolution_deg=spatial_res,
                    spatial_aggregation=spatial_agg,
                    spatial_domain_name="Bay of Bengal" if r.bounding_box == {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0} else "Custom Domain",
                    geographic_mask=r.geographic_mask,
                    min_valid_fraction=float(r.min_valid_fraction),
                ),
                temporal=TemporalRepresentationSpec(
                    start_date=str(r.study_period["start_date"]),
                    end_date=str(r.study_period["end_date"]),
                    aggregation=r.temporal_resolution,
                    sampling_frequency=r.temporal_resolution,
                    temporal_windows=[
                        TemporalWindowSpec(
                            label=w["label"],
                            start_date=w["start_date"],
                            end_date=w["end_date"],
                        )
                        for w in (r.temporal_windows or [])
                    ],
                    seasonal_selections=list(r.seasonal_selections or []),
                ),
                depth=DepthRepresentationSpec(
                    depth_scope=DepthScope.SATELLITE_SURFACE,
                    surface_only=True,
                    min_depth_m=0.2,
                    max_depth_m=0.2,
                    vertical_layers=["SURFACE_0_2M"],
                ),
                sampling=SamplingRepresentationSpec(
                    mode="controlled_subsample" if is_sampled else "full",
                    sampling_density=float(r.sampling_density) if r.sampling_density is not None else 1.0,
                    sampling_strategy=r.sampling_strategy or "full",
                    sampling_seed=r.sampling_seed,
                    missing_data_policy="preserve_nan_non_imputation",
                ),
            ),
            composition=SourceCompositionSpec(
                sources=[
                    SourceSelectionSpec(
                        source_system=SourceSystem.NOAA_OISST,
                        source_dataset_id=NOAA_BASELINE_DATASET_ID,
                        dataset_label=c.source_dataset,
                        product_type=c.product_type,
                        source_version=c.source_version,
                        variables=["sst"],
                        observation_subsets=dict(c.source_inclusion_rules),
                        included=True,
                    )
                ],
                excluded_sources=[],
                combination_mode="single_source",
                primary_variable="sst",
            ),
        )


def build_configs_from_legacy_map(
    legacy_configs: Dict[str, EvidenceConfiguration],
    *,
    research_question: Optional[str] = None,
) -> Tuple[EvidenceConfigSpec, Dict[str, EvidenceConfigSpec]]:
    """
    Convert a `REP_0`..`REP_N` legacy manifest map into `(baseline_spec, {rep_id: spec})`.
    """
    converted: Dict[str, EvidenceConfigSpec] = {}
    for rep_id, legacy_cfg in legacy_configs.items():
        converted[rep_id] = EvidenceConfigSpec.from_legacy_evidence_configuration(
            legacy_cfg,
            rep_id=rep_id,
            research_question=research_question,
        )
    if "REP_0" not in converted:
        raise ValueError("Legacy configuration mapping must contain baseline 'REP_0'.")
    return converted["REP_0"], converted
