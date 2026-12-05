"""
Modular Depth Representation Generator (Implementation 02, Phase 2C).

Strict Scientific Invariant:
- Depth representations may ONLY be generated when underlying data actually
  contains genuine depth-resolved measurements (e.g., ARGO floats or RAMA moorings).
- NEVER fabricates depth levels or subsurface layers from surface-only satellite OISST.
- Reuses `DEFAULT_DEPTH_BINS`, `classify_depth_scope`, `filter_observations_by_depth_window`,
  and `summarize_vertical_bins` from `oceanx.oceanx_engine.representation.depth`.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence
import uuid

from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    SourceCompositionSpec,
    SourceSelectionSpec,
)
from oceanx.oceanx_engine.evidence.validator import ScientificEvidenceValidator, ValidationOutcome
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthScope,
    PointProfileObservation,
    SourceDatasetRecord,
    SourceSystem,
)
from oceanx.oceanx_engine.representation.depth import (
    DEFAULT_DEPTH_BINS,
    DepthBinSpec,
    classify_depth_scope,
    filter_observations_by_depth_window,
    summarize_vertical_bins,
)
from oceanx.oceanx_engine.representation.generators.base import (
    TransformationExecutionResult,
    TransformationProvenanceRecord,
    compute_point_coverage_snapshot,
    make_transformation_id,
)


_BIN_BY_ID: Dict[str, DepthBinSpec] = {b.bin_id: b for b in DEFAULT_DEPTH_BINS}


class DepthRepresentationGenerator:
    """Generates validated surface, interval, and vertical-layer subsets strictly from genuine depth observations."""

    def __init__(self, validator: Optional[ScientificEvidenceValidator] = None):
        self.validator = validator or ScientificEvidenceValidator()

    def build_config(
        self,
        baseline: EvidenceConfigSpec,
        *,
        bin_id: Optional[str] = None,
        min_depth_m: Optional[float] = None,
        max_depth_m: Optional[float] = None,
        name: Optional[str] = None,
    ) -> EvidenceConfigSpec:
        """Construct a vertical depth `EvidenceConfigSpec` anchored to `baseline`."""
        if bin_id is not None:
            if bin_id not in _BIN_BY_ID:
                raise ValueError(f"Unknown depth bin_id {bin_id!r}. Allowed: {sorted(_BIN_BY_ID)}.")
            spec = _BIN_BY_ID[bin_id]
            d0, d1 = spec.min_depth_m, spec.max_depth_m
            layers = [spec.bin_id]
            scope = spec.depth_scope
            label = name or f"Depth {spec.label}"
        else:
            if min_depth_m is None or max_depth_m is None:
                raise ValueError("Provide either `bin_id` or both `min_depth_m` and `max_depth_m`.")
            d0, d1 = float(min_depth_m), float(max_depth_m)
            layers = [f"DEPTH_{d0:g}_{d1:g}M"]
            scope = classify_depth_scope(d0, d1, is_satellite_skin_bulk=False)
            label = name or f"Depth Interval {d0:g}–{d1:g} m"

        surface_only = d1 <= 5.0 + 1e-6 and scope in (DepthScope.NEAR_SURFACE, DepthScope.SATELLITE_SURFACE)
        new_depth = DepthRepresentationSpec(
            depth_scope=scope,
            surface_only=surface_only,
            min_depth_m=d0,
            max_depth_m=d1,
            vertical_layers=layers,
            require_depth_compatibility=True,
        )
        new_rep = baseline.representation.model_copy(update={"depth": new_depth})
        return baseline.model_copy(
            update={
                "config_id": None,
                "name": label,
                "dimension_role": "depth_layer",
                "representation": new_rep,
            }
        )

    def apply(
        self,
        observations: Sequence[PointProfileObservation],
        source_record: SourceDatasetRecord,
        baseline_config: EvidenceConfigSpec,
        *,
        bin_id: Optional[str] = None,
        min_depth_m: Optional[float] = None,
        max_depth_m: Optional[float] = None,
        inclusive_upper: bool = False,
        context: Optional[DatasetCapabilityContext] = None,
    ) -> TransformationExecutionResult:
        """
        Slice genuine depth-resolved in-situ observations by interval or vertical layer bin.
        Explicitly refuses surface-only NOAA OISST records so depth measurements are never fabricated.
        """
        if (
            source_record.source_system == SourceSystem.NOAA_OISST
            or source_record.depth_range.depth_scope == DepthScope.SATELLITE_SURFACE
        ):
            raise ValueError(
                "Cannot manufacture depth-resolved observations from surface-only satellite dataset "
                f"'{source_record.source_dataset_id}' (~0.2 m OISST SST)."
            )

        out_cfg = self.build_config(
            baseline_config,
            bin_id=bin_id,
            min_depth_m=min_depth_m,
            max_depth_m=max_depth_m,
        )
        src_comp = SourceCompositionSpec(
            sources=[
                SourceSelectionSpec(
                    source_system=source_record.source_system,
                    source_dataset_id=source_record.source_dataset_id,
                    dataset_label=source_record.dataset_label,
                    variables=[source_record.primary_variable.name],
                    included=True,
                )
            ],
            excluded_sources=[],
            combination_mode="single_source",
            primary_variable=source_record.primary_variable.name,
        )
        out_cfg = out_cfg.model_copy(update={"config_id": None, "composition": src_comp})
        avail_bbox = dict(source_record.spatial_extent.requested_bbox or {})
        if not avail_bbox:
            avail_bbox = {
                "lat_min": min(float(baseline_config.representation.spatial.bounding_box["lat_min"]), float(source_record.spatial_extent.lat_min or 5.0)),
                "lat_max": max(float(baseline_config.representation.spatial.bounding_box["lat_max"]), float(source_record.spatial_extent.lat_max or 15.0)),
                "lon_min": min(float(baseline_config.representation.spatial.bounding_box["lon_min"]), float(source_record.spatial_extent.lon_min or 80.0)),
                "lon_max": max(float(baseline_config.representation.spatial.bounding_box["lon_max"]), float(source_record.spatial_extent.lon_max or 90.0)),
            }
        ctx = context or DatasetCapabilityContext(
            available_bbox=avail_bbox,
            available_depth_scopes=[source_record.depth_range.depth_scope, DepthScope.NEAR_SURFACE, DepthScope.SUBSURFACE],
            registered_sources={source_record.source_dataset_id: source_record},
        )
        val_res = self.validator.validate(out_cfg, context=ctx)
        if val_res.overall_outcome == ValidationOutcome.INVALID:
            raise ValueError(f"Invalid depth configuration: {val_res.primary_reason}")

        d0 = float(out_cfg.representation.depth.min_depth_m or 0.0)
        d1 = float(out_cfg.representation.depth.max_depth_m or 5.0)
        in_snap = compute_point_coverage_snapshot(observations)

        filtered = filter_observations_by_depth_window(
            observations,
            min_depth_m=d0,
            max_depth_m=d1,
            inclusive_upper=inclusive_upper,
        )
        # Preserve original observation immutability via deep model copies
        copied_obs = [o.model_copy(deep=True) for o in filtered]
        out_snap = compute_point_coverage_snapshot(copied_obs)

        vertical_bins = summarize_vertical_bins(
            copied_obs,
            bins=([_BIN_BY_ID[bin_id]] if bin_id else DEFAULT_DEPTH_BINS),
        )
        summary: Dict[str, Any] = {
            "depth_window_m": [d0, d1],
            "inclusive_upper": inclusive_upper,
            "input_observation_count": len(observations),
            "retained_observation_count": len(copied_obs),
            "depth_coverage_fraction": round(len(copied_obs) / len(observations), 6) if observations else 0.0,
            "vertical_bin_summaries": [vb.model_dump() for vb in vertical_bins],
            "note": "Non-interpolated raw observations strictly within requested depth bounds.",
        }

        prov = TransformationProvenanceRecord(
            transformation_id=make_transformation_id(baseline_config, out_cfg, "depth"),
            parent_config_id=baseline_config.config_id or "",
            parent_config_hash=baseline_config.config_hash(),
            output_config_id=out_cfg.config_id or "",
            output_config_hash=out_cfg.config_hash(),
            dimension="depth",
            changed_dimensions=["depth"],
            original_parameters=baseline_config.representation.depth.model_dump(),
            new_parameters=out_cfg.representation.depth.model_dump(),
            source_dataset_ids=[source_record.source_dataset_id],
            input_coverage=in_snap,
            output_coverage=out_snap,
            input_observation_count=in_snap.valid_observations,
            output_observation_count=out_snap.valid_observations,
            validation_outcome=val_res.overall_outcome,
            validation_reasons=val_res.reasons,
        ).finalize_hash()

        return TransformationExecutionResult(
            output_config=out_cfg,
            provenance=prov,
            observations=copied_obs,
            summary=summary,
        )
