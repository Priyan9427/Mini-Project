"""
Controlled Multidimensional Representation Generation Protocol (Implementation 02, Phase 3).

Generates 1D (one-factor-at-a-time), controlled 2D, and capped 3D configurations
anchored to a baseline `EvidenceConfigSpec`. Enforces `ScientificEvidenceValidator`
on every candidate, prevents combinatorial Cartesian explosion, tracks accepted vs.
rejected configurations with rejection reasons, estimates computational workload, and
materializes deterministic multidimensional transforms without mutating inputs.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional, Tuple, Union
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
import xarray as xr

from oceanx.oceanx_engine.config.settings import StudyPeriod
from oceanx.oceanx_engine.evidence.registry import (
    EvidenceComparisonReport,
    EvidenceConfigurationRegistry,
    compare_evidence_specs,
)
from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    SamplingRepresentationSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
    TemporalWindowSpec,
)
from oceanx.oceanx_engine.evidence.validator import (
    EvidenceValidationResult,
    ScientificEvidenceValidator,
    ValidationOutcome,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope
from oceanx.oceanx_engine.preprocessing.masks import create_analysis_mask, create_valid_sst_mask
from oceanx.oceanx_engine.preprocessing.temporal import aggregate_temporal_resolution, extract_temporal_subset
from oceanx.oceanx_engine.representation.builder import attach_baseline_area_accounting
from oceanx.oceanx_engine.representation.coarsening import coarsen_spatial_representation
from oceanx.oceanx_engine.representation.depth import DEFAULT_DEPTH_BINS, classify_depth_scope
from oceanx.oceanx_engine.representation.generators.base import (
    TransformationExecutionResult,
    TransformationProvenanceRecord,
    compute_gridded_coverage_snapshot,
    estimate_configuration_workload,
    make_transformation_id,
)
from oceanx.oceanx_engine.representation.generators.spatial import _slice_spatial_subdomain
from oceanx.oceanx_engine.representation.generators.temporal import (
    _filter_seasonal_and_windows,
    temporal_dimension_role,
)
from oceanx.oceanx_engine.representation.sampling import apply_sampling_density


_DEPTH_BINS = {b.bin_id: b for b in DEFAULT_DEPTH_BINS}


class GenerationProtocolRequest(BaseModel):
    """Structured selection of axes and controls for generating alternative representations."""

    model_config = ConfigDict(extra="forbid")

    spatial_resolutions: List[float] = Field(default_factory=lambda: [0.50, 1.00])
    spatial_subdomains: List[Dict[str, float]] = Field(default_factory=list)
    temporal_resolutions: List[str] = Field(default_factory=lambda: ["weekly", "monthly"])
    temporal_windows: List[TemporalWindowSpec] = Field(default_factory=list)
    seasonal_selections: List[List[Union[int, str]]] = Field(default_factory=list)
    depth_bins: List[str] = Field(default_factory=list)
    depth_intervals: List[Tuple[float, float]] = Field(default_factory=list)
    sampling_densities: List[float] = Field(default_factory=list)
    sampling_strategy: Literal["stratified_observation", "spatial_pixel", "temporal_random"] = "stratified_observation"
    sampling_seed: int = Field(default=42, ge=0)
    include_2d_combinations: bool = False
    include_3d_combinations: bool = False
    max_generated: int = Field(default=24, ge=1, le=64)
    bootstrap_replications: int = Field(default=200, ge=10, le=5000)


class GeneratedConfigEntry(BaseModel):
    """Single generated configuration with validation outcome, baseline relationship, and workload."""

    model_config = ConfigDict(extra="forbid")

    config: EvidenceConfigSpec
    validation: EvidenceValidationResult
    comparison: EvidenceComparisonReport
    changed_dimensions: List[str] = Field(default_factory=list)
    dimension_order: int
    accepted: bool
    rejection_reasons: List[str] = Field(default_factory=list)
    estimated_workload: Dict[str, Any] = Field(default_factory=dict)


class GenerationProtocolSummary(BaseModel):
    """Summary returned to researchers & orchestration workflows from representation generation."""

    model_config = ConfigDict(extra="forbid")

    baseline_config_id: str
    baseline_config_hash: str
    generated_count: int
    accepted_count: int
    rejected_count: int
    truncated_by_budget: bool = False
    max_generated_budget: int
    total_estimated_workload: Dict[str, Any] = Field(default_factory=dict)
    accepted: List[GeneratedConfigEntry] = Field(default_factory=list)
    rejected: List[GeneratedConfigEntry] = Field(default_factory=list)
    relationships: Dict[str, str] = Field(default_factory=dict)


def materialize_gridded_configuration(
    baseline_ds: xr.Dataset,
    baseline_config: EvidenceConfigSpec,
    target_config: EvidenceConfigSpec,
    *,
    validator: Optional[ScientificEvidenceValidator] = None,
    context: Optional[DatasetCapabilityContext] = None,
) -> TransformationExecutionResult:
    """
    Deterministically transform `baseline_ds` (daily 0.25°) into `target_config` across
    spatial, temporal (cadence/window/seasonal), and sampling axes without mutating input.

    Pipeline order preserves scientific invariants:
    1. Outer temporal period slice + subdomain spatial slice (with exact spherical areas).
    2. Deterministic PCG64 sampling density (when sampling_density < 1.0).
    3. Conservative spatial coarsening (> 0.25°).
    4. Calendar-denominator temporal aggregation ('weekly' or 'monthly').
    5. Window / seasonal filtering.
    """
    val = validator or ScientificEvidenceValidator()
    val_res = val.validate(target_config, baseline=baseline_config, context=context)
    if not val_res.is_executable:
        raise ValueError(
            f"Cannot materialize rejected configuration '{target_config.config_id}' "
            f"({val_res.overall_outcome.value}): {val_res.primary_reason}"
        )

    # Explicit guards: this gridded materializer only transforms spatial,
    # temporal (cadence/window/season), and sampling axes of the same source
    # composition at the same depth regime. Composition or depth changes must
    # never silently fall through to a baseline-only transform.
    if target_config.composition_hash() != baseline_config.composition_hash():
        raise ValueError(
            "materialize_gridded_configuration cannot change source composition: "
            "gridded materialization supports only transformations within one fixed evidence composition."
        )
    if target_config.representation.depth != baseline_config.representation.depth:
        raise ValueError(
            "materialize_gridded_configuration cannot change depth regime; "
            "use genuine point-profile depth tooling for in-situ observations."
        )
    if (
        target_config.representation.depth.depth_scope != DepthScope.SATELLITE_SURFACE
        or not target_config.representation.depth.surface_only
    ):
        raise ValueError(
            "materialize_gridded_configuration supports only surface (~0.2 m) NOAA OISST configurations."
        )

    in_snap = compute_gridded_coverage_snapshot(baseline_ds)
    work = baseline_ds.copy(deep=True)
    sp = target_config.representation.spatial
    tm = target_config.representation.temporal
    sm = target_config.representation.sampling

    if sp.bounding_box != baseline_config.representation.spatial.bounding_box:
        work = _slice_spatial_subdomain(work, sp.bounding_box)
    else:
        work = attach_baseline_area_accounting(work)

    study_p = StudyPeriod(start_date=tm.start_date, end_date=tm.end_date)
    work = extract_temporal_subset(work, study_period=study_p)

    # 1. Deterministic subsampling on fine daily observations first
    if sm.sampling_density < 1.0 - 1e-9:
        strat = sm.sampling_strategy if sm.sampling_strategy != "full" else "stratified_observation"
        seed_val = 42 if sm.sampling_seed is None else int(sm.sampling_seed)
        work = apply_sampling_density(
            work,
            density=float(sm.sampling_density),
            strategy=strat,  # type: ignore[arg-type]
            seed=seed_val,
            rep_id=target_config.config_id,
        )

    # 2. Area-weighted spatial coarsening if resolution > 0.25 deg
    target_res = float(sp.grid_resolution_deg or 0.25)
    if target_res > 0.25 + 1e-6:
        work = coarsen_spatial_representation(
            work,
            target_res=target_res,
            min_valid_fraction=float(sp.min_valid_fraction),
        )

    # 3. Calendar-based temporal aggregation
    if tm.aggregation in ("weekly", "monthly"):
        static_names = [
            "cell_area_km2",
            "fractional_ocean_coverage",
            "effective_ocean_area_km2",
            "geographic_ocean_mask",
            "excluded_coastal_area_km2",
        ]
        static_vars = {v: work[v].copy(deep=True) for v in static_names if v in work}
        time_ds = work.drop_vars(
            [v for v in ["valid_sst_mask", "analysis_mask", "time_dependent_valid_fraction", "valid_ocean_area_km2"] if v in work]
        )
        agg = aggregate_temporal_resolution(
            time_ds,
            target_freq=tm.aggregation,
            study_period=study_p,
            min_valid_frac=float(sp.min_valid_fraction),
        )
        for k, v in static_vars.items():
            agg[k] = v
        geo_mask = agg["geographic_ocean_mask"]
        valid_sst = create_valid_sst_mask(agg)
        analysis_msk = create_analysis_mask(geo_mask, valid_sst)
        agg["valid_sst_mask"] = valid_sst
        agg["analysis_mask"] = analysis_msk
        agg["valid_ocean_area_km2"] = xr.where(analysis_msk, agg["cell_area_km2"], 0.0).transpose("time", "lat", "lon")
        agg["time_dependent_valid_fraction"] = xr.where(geo_mask, valid_sst.astype(np.float64), 0.0).transpose("time", "lat", "lon")
        work = agg

    # 4. Window / seasonal filtering
    if tm.temporal_windows or tm.seasonal_selections:
        work = _filter_seasonal_and_windows(work, tm.temporal_windows, tm.seasonal_selections)

    diff = compare_evidence_specs(baseline_config, target_config)
    dim_label = "+".join(diff.changed_dimensions) if diff.changed_dimensions else "identity"
    work.attrs["representation_id"] = target_config.config_id
    work.attrs["dimension_role"] = target_config.dimension_role or dim_label
    work.attrs["temporal_resolution"] = tm.aggregation
    work.attrs["spatial_res_deg"] = target_res

    out_snap = compute_gridded_coverage_snapshot(work)
    prov = TransformationProvenanceRecord(
        transformation_id=make_transformation_id(
            baseline_config,
            target_config,
            dim_label,
            seed=sm.sampling_seed,
        ),
        parent_config_id=baseline_config.config_id or "",
        parent_config_hash=baseline_config.config_hash(),
        output_config_id=target_config.config_id or "",
        output_config_hash=target_config.config_hash(),
        dimension=dim_label,
        changed_dimensions=diff.changed_dimensions,
        original_parameters=baseline_config.to_canonical_representation_dict(),
        new_parameters=target_config.to_canonical_representation_dict(),
        source_dataset_ids=[s.source_dataset_id for s in target_config.composition.sources if s.included],
        input_coverage=in_snap,
        output_coverage=out_snap,
        input_observation_count=in_snap.valid_observations,
        output_observation_count=out_snap.valid_observations,
        deterministic_seed=sm.sampling_seed,
        validation_outcome=val_res.overall_outcome,
        validation_reasons=val_res.reasons,
    ).finalize_hash()

    return TransformationExecutionResult(
        output_config=target_config,
        provenance=prov,
        dataset=work,
        summary={
            "changed_dimensions": diff.changed_dimensions,
            "relationship_type": diff.relationship_type,
        },
    )


class ControlledRepresentationGenerator:
    """
    Controlled multidimensional candidate generator enforcing 1D OFAT, controlled 2D,
    and budgeted 3D combinations with automatic scientific validation and deduplication.
    """

    def __init__(self, validator: Optional[ScientificEvidenceValidator] = None):
        self.validator = validator or ScientificEvidenceValidator()

    def generate(
        self,
        baseline: EvidenceConfigSpec,
        request: GenerationProtocolRequest,
        *,
        context: Optional[DatasetCapabilityContext] = None,
        registry: Optional[EvidenceConfigurationRegistry] = None,
        tenant_id: str = "default_tenant",
        register_accepted: bool = False,
    ) -> GenerationProtocolSummary:
        """
        Generate and validate alternative configurations without combinatorial explosion.
        If `registry` and `register_accepted=True` are passed, registers accepted configs cleanly.
        """
        candidates: List[EvidenceConfigSpec] = []
        seen_hashes: set[str] = {baseline.config_hash()}
        truncated = False

        def _add_candidate(spec: EvidenceConfigSpec) -> None:
            nonlocal truncated
            h = spec.config_hash()
            if h in seen_hashes:
                return
            if len(candidates) >= request.max_generated:
                truncated = True
                return
            seen_hashes.add(h)
            candidates.append(spec)

        b_sp = baseline.representation.spatial
        b_tm = baseline.representation.temporal
        b_dp = baseline.representation.depth
        b_sm = baseline.representation.sampling

        # Prepare per-dimension atomic option specs
        spatial_specs: List[SpatialRepresentationSpec] = []
        for res in request.spatial_resolutions:
            res_f = round(float(res), 4)
            if b_sp.grid_resolution_deg is None or abs(res_f - float(b_sp.grid_resolution_deg)) > 1e-6:
                spatial_specs.append(
                    b_sp.model_copy(
                        update={
                            "grid_resolution_deg": res_f,
                            "spatial_aggregation": "native_grid" if abs(res_f - 0.25) < 1e-6 else "coarsen_conservative",
                        }
                    )
                )
        # Subdomains are a distinct one-factor dimension, not a resolution change.
        # They are kept out of ``spatial_specs`` so they are never mislabelled as
        # ``spatial_resolution`` nor multiplied into combined candidates whose
        # role the validator cannot recognise (it requires the exact
        # ``spatial_subdomain`` role for any bounding-box change).
        subdomain_specs: List[SpatialRepresentationSpec] = []
        for sub_bbox in request.spatial_subdomains:
            subdomain_specs.append(
                b_sp.model_copy(update={"bounding_box": dict(sub_bbox), "spatial_domain_name": "Subdomain"})
            )

        temporal_specs: List[TemporalRepresentationSpec] = []
        for freq in request.temporal_resolutions:
            f_norm = str(freq).strip().lower()
            if f_norm != b_tm.aggregation:
                temporal_specs.append(
                    b_tm.model_copy(update={"aggregation": f_norm, "sampling_frequency": f_norm})  # type: ignore[arg-type]
                )
        for win in request.temporal_windows:
            temporal_specs.append(
                b_tm.model_copy(update={"temporal_windows": [win]})
            )
        for seasons in request.seasonal_selections:
            temporal_specs.append(
                b_tm.model_copy(update={"seasonal_selections": list(seasons)})
            )

        depth_specs: List[DepthRepresentationSpec] = []
        for bin_id in request.depth_bins:
            if bin_id in _DEPTH_BINS:
                db = _DEPTH_BINS[bin_id]
                depth_specs.append(
                    DepthRepresentationSpec(
                        depth_scope=db.depth_scope,
                        surface_only=(db.depth_scope in (DepthScope.NEAR_SURFACE, DepthScope.SATELLITE_SURFACE)),
                        min_depth_m=db.min_depth_m,
                        max_depth_m=db.max_depth_m,
                        vertical_layers=[db.bin_id],
                    )
                )
        for d0, d1 in request.depth_intervals:
            sc = classify_depth_scope(d0, d1, is_satellite_skin_bulk=False)
            depth_specs.append(
                DepthRepresentationSpec(
                    depth_scope=sc,
                    surface_only=(d1 <= 5.0 and sc == DepthScope.NEAR_SURFACE),
                    min_depth_m=float(d0),
                    max_depth_m=float(d1),
                    vertical_layers=[f"DEPTH_{d0:g}_{d1:g}M"],
                )
            )

        sampling_specs: List[SamplingRepresentationSpec] = []
        for dens in request.sampling_densities:
            d_f = round(float(dens), 6)
            if abs(d_f - float(b_sm.sampling_density)) > 1e-9 or d_f < 1.0 - 1e-9:
                sampling_specs.append(
                    SamplingRepresentationSpec(
                        mode="controlled_subsample" if d_f < 1.0 - 1e-9 else "full",
                        sampling_density=d_f,
                        sampling_strategy=request.sampling_strategy if d_f < 1.0 - 1e-9 else "full",
                        sampling_seed=request.sampling_seed if d_f < 1.0 - 1e-9 else None,
                        missing_data_policy=b_sm.missing_data_policy,
                    )
                )

        # 1. 1D One-Factor-At-a-Time alternatives
        for sp_s in spatial_specs:
            _add_candidate(
                baseline.model_copy(
                    update={
                        "config_id": None,
                        "name": f"1D Spatial ({sp_s.grid_resolution_deg}°)",
                        "dimension_role": "spatial_resolution",
                        "representation": baseline.representation.model_copy(update={"spatial": sp_s}),
                    }
                )
            )
        for sub_s in subdomain_specs:
            sub_bbox = sub_s.bounding_box
            sub_name = "1D Spatial Subdomain"
            if all(k in sub_bbox for k in ("lat_min", "lat_max", "lon_min", "lon_max")):
                sub_name = (
                    "1D Spatial Subdomain "
                    f"{sub_bbox['lat_min']:g}-{sub_bbox['lat_max']:g}°N, "
                    f"{sub_bbox['lon_min']:g}-{sub_bbox['lon_max']:g}°E"
                )
            _add_candidate(
                baseline.model_copy(
                    update={
                        "config_id": None,
                        "name": sub_name,
                        "dimension_role": "spatial_subdomain",
                        "representation": baseline.representation.model_copy(update={"spatial": sub_s}),
                    }
                )
            )
        for tm_s in temporal_specs:
            tm_role = temporal_dimension_role(b_tm, tm_s)
            tm_label = tm_s.aggregation
            if tm_role == "temporal_window":
                kept = [str(s) for s in tm_s.seasonal_selections] + [w.label for w in tm_s.temporal_windows]
                tm_label = f"window {', '.join(kept)}"[:100]
            _add_candidate(
                baseline.model_copy(
                    update={
                        "config_id": None,
                        "name": f"1D Temporal ({tm_label})",
                        "dimension_role": tm_role,
                        "representation": baseline.representation.model_copy(update={"temporal": tm_s}),
                    }
                )
            )
        for dp_s in depth_specs:
            _add_candidate(
                baseline.model_copy(
                    update={
                        "config_id": None,
                        "name": f"1D Depth ({dp_s.vertical_layers[0] if dp_s.vertical_layers else dp_s.depth_scope.value})",
                        "dimension_role": "depth_layer",
                        "representation": baseline.representation.model_copy(update={"depth": dp_s}),
                    }
                )
            )
        for sm_s in sampling_specs:
            _add_candidate(
                baseline.model_copy(
                    update={
                        "config_id": None,
                        "name": f"1D Sampling ({sm_s.sampling_density:.0%})",
                        "dimension_role": "sampling_density",
                        "representation": baseline.representation.model_copy(update={"sampling": sm_s}),
                    }
                )
            )

        # 2. Controlled 2D combinations (Spatial x Temporal, Temporal x Sampling, Spatial x Sampling)
        if request.include_2d_combinations:
            for sp_s in spatial_specs:
                for tm_s in temporal_specs:
                    _add_candidate(
                        baseline.model_copy(
                            update={
                                "config_id": None,
                                "name": f"2D Spatial({sp_s.grid_resolution_deg}°) + Temporal({tm_s.aggregation})",
                                "dimension_role": "spatial+temporal",
                                "representation": baseline.representation.model_copy(update={"spatial": sp_s, "temporal": tm_s}),
                            }
                        )
                    )
            for tm_s in temporal_specs:
                for sm_s in sampling_specs:
                    _add_candidate(
                        baseline.model_copy(
                            update={
                                "config_id": None,
                                "name": f"2D Temporal({tm_s.aggregation}) + Sampling({sm_s.sampling_density:.0%})",
                                "dimension_role": "temporal+sampling",
                                "representation": baseline.representation.model_copy(update={"temporal": tm_s, "sampling": sm_s}),
                            }
                        )
                    )
            for sp_s in spatial_specs:
                for sm_s in sampling_specs:
                    _add_candidate(
                        baseline.model_copy(
                            update={
                                "config_id": None,
                                "name": f"2D Spatial({sp_s.grid_resolution_deg}°) + Sampling({sm_s.sampling_density:.0%})",
                                "dimension_role": "spatial+sampling",
                                "representation": baseline.representation.model_copy(update={"spatial": sp_s, "sampling": sm_s}),
                            }
                        )
                    )

        # 3. Curated 3D combinations (bounded by max_generated)
        if request.include_3d_combinations:
            for sp_s in spatial_specs:
                for tm_s in temporal_specs:
                    for sm_s in sampling_specs:
                        _add_candidate(
                            baseline.model_copy(
                                update={
                                    "config_id": None,
                                    "name": f"3D {sp_s.grid_resolution_deg}° + {tm_s.aggregation} + {sm_s.sampling_density:.0%}",
                                    "dimension_role": "spatial+temporal+sampling",
                                    "representation": baseline.representation.model_copy(
                                        update={"spatial": sp_s, "temporal": tm_s, "sampling": sm_s}
                                    ),
                                }
                            )
                        )

        accepted_entries: List[GeneratedConfigEntry] = []
        rejected_entries: List[GeneratedConfigEntry] = []
        relationships: Dict[str, str] = {}
        total_cell_steps = 0
        total_runtime_s = 0.0

        for cand in candidates:
            val_res = self.validator.validate(cand, baseline=baseline, context=context)
            comp = compare_evidence_specs(baseline, cand)
            workload = estimate_configuration_workload(cand, bootstrap_replications=request.bootstrap_replications)
            is_ok = val_res.is_executable
            entry = GeneratedConfigEntry(
                config=cand,
                validation=val_res,
                comparison=comp,
                changed_dimensions=comp.changed_dimensions,
                dimension_order=max(1, len(comp.changed_dimensions)),
                accepted=is_ok,
                rejection_reasons=[] if is_ok else val_res.reasons,
                estimated_workload=workload,
            )
            relationships[cand.config_id or cand.config_hash()] = comp.relationship_type
            if is_ok:
                accepted_entries.append(entry)
                total_cell_steps += int(workload["effective_cell_timesteps"])
                total_runtime_s += float(workload["estimated_runtime_seconds"])
                if register_accepted and registry is not None and baseline.config_id:
                    registry.register_configuration(
                        cand,
                        tenant_id=tenant_id,
                        role="alternative",
                        parent_baseline_id=baseline.config_id,
                        parent_baseline_version=None,
                        context=context,
                        require_executable=True,
                    )
            else:
                rejected_entries.append(entry)

        return GenerationProtocolSummary(
            baseline_config_id=baseline.config_id or f"evcfg_{baseline.config_hash()[:16]}",
            baseline_config_hash=baseline.config_hash(),
            generated_count=len(candidates),
            accepted_count=len(accepted_entries),
            rejected_count=len(rejected_entries),
            truncated_by_budget=truncated,
            max_generated_budget=request.max_generated,
            total_estimated_workload={
                "accepted_configurations": len(accepted_entries),
                "total_effective_cell_timesteps": total_cell_steps,
                "estimated_total_runtime_seconds": round(total_runtime_s, 3),
            },
            accepted=accepted_entries,
            rejected=rejected_entries,
            relationships=relationships,
        )
