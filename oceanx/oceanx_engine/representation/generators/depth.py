"""
Modular Depth Representation Generator (Implementation 02, Phase 2C).

Strict Scientific Invariant:
- Depth representations may ONLY be generated when underlying data actually
  contains genuine depth-resolved measurements (e.g., ARGO floats or RAMA moorings).
- NEVER fabricates depth levels or subsurface layers from surface-only satellite OISST.
- Reuses `DEFAULT_DEPTH_BINS`, `classify_depth_scope`, `filter_observations_by_depth_window`,
  and `summarize_vertical_bins` from `oceanx.oceanx_engine.representation.depth`.
- A slice describes the in-situ source it came from: its own period, extent, sampling
  geometry, and product. Nothing is inherited from the gridded OISST baseline.
- A window the source never measured is an error. A gap between measured depths is a
  property of the source and is reported as an explicit empty bin.

Slices are descriptive. Comparing trends across depths is a depth-sensitivity question,
not a representation-stability test, because each depth is a different estimand.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from oceanx.oceanx_engine.evidence.registry import compare_evidence_specs
from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    SourceCompositionSpec,
    SourceSelectionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
)
from oceanx.oceanx_engine.evidence.validator import (
    EvidenceValidationResult,
    ScientificEvidenceValidator,
    ValidationOutcome,
    _worst_outcome,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthScope,
    ObservationGeometry,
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

#: Validator rules about fitting a trend. A descriptive slice fits none, so a short
#: record may still be described; the reasons stay in the provenance.
_TREND_ONLY_RULES = frozenset({"TEMP_INSUFFICIENT_ANNUAL_SPAN", "TEMP_NONPOSITIVE_SPAN"})

#: Half-width given to a zero-area extent (a fixed mooring). It equals the coordinate
#: precision kept by the ingestors; the schema requires a box with non-zero area.
_POINT_EXTENT_PAD_DEG = 1e-5


def _with_stable_id(config: EvidenceConfigSpec) -> EvidenceConfigSpec:
    """Re-validate so the content-derived `config_id` is assigned (`model_copy` skips validators)."""
    data = config.model_dump()
    data["config_id"] = None
    return EvidenceConfigSpec.model_validate(data)


def _measured_depth_range(
    observations: Sequence[PointProfileObservation], source_record: SourceDatasetRecord
) -> Tuple[float, float]:
    """Shallowest and deepest finite depth actually present in `observations`."""
    depths = [float(o.depth_m) for o in observations if o.depth_m is not None and math.isfinite(o.depth_m)]
    if not depths:
        raise ValueError(
            f"Source '{source_record.source_dataset_id}' has no accepted observations with a finite depth; "
            "no depth slice can be taken."
        )
    return min(depths), max(depths)


def _source_spatial_spec(
    observations: Sequence[PointProfileObservation], source_record: SourceDatasetRecord
) -> SpatialRepresentationSpec:
    """Observed extent of the in-situ source. Point data has no grid and no land mask."""
    bbox: Dict[str, float] = {}
    for axis, values in (
        ("lat", [float(o.latitude) for o in observations]),
        ("lon", [float(o.longitude) for o in observations]),
    ):
        lo, hi = min(values), max(values)
        if hi <= lo:
            lo, hi = lo - _POINT_EXTENT_PAD_DEG, hi + _POINT_EXTENT_PAD_DEG
        bbox[f"{axis}_min"], bbox[f"{axis}_max"] = lo, hi
    is_mooring = source_record.observation_geometry == ObservationGeometry.FIXED_MOORING
    return SpatialRepresentationSpec(
        bounding_box=bbox,
        grid_resolution_deg=None,
        spatial_aggregation="station_series" if is_mooring else "point_colocation",
        spatial_domain_name=f"Observed extent of {source_record.source_dataset_id}",
        geographic_mask="none (in-situ point observations)",
    )


def _source_temporal_spec(
    observations: Sequence[PointProfileObservation], source_record: SourceDatasetRecord
) -> TemporalRepresentationSpec:
    """Observed period and native cadence of the in-situ source, with no temporal aggregation."""
    days = sorted(o.timestamp_utc[:10] for o in observations)
    return TemporalRepresentationSpec(
        start_date=days[0],
        end_date=days[-1],
        aggregation="raw",
        sampling_frequency=source_record.temporal_extent.expected_nominal_cadence or "irregular",
    )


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
        return _with_stable_id(
            baseline.model_copy(
                update={
                    "name": label,
                    "dimension_role": "depth_layer",
                    "representation": new_rep,
                }
            )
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

        The output configuration describes the in-situ source, so against an OISST baseline the
        provenance lists every axis that differs, not depth alone. Raises `ValueError` when the
        window lies entirely outside the depths present in `observations`.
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
        d0 = float(out_cfg.representation.depth.min_depth_m)  # type: ignore[arg-type]
        d1 = float(out_cfg.representation.depth.max_depth_m)  # type: ignore[arg-type]

        measured_min, measured_max = _measured_depth_range(observations, source_record)
        above_source = d1 < measured_min or (d1 == measured_min and not inclusive_upper)
        if above_source or d0 > measured_max:
            closing = "]" if inclusive_upper else ")"
            raise ValueError(
                f"Depth window [{d0:g}, {d1:g}{closing} m is entirely outside the depths measured by "
                f"'{source_record.source_dataset_id}' ({measured_min:g} to {measured_max:g} m)."
            )

        src_comp = SourceCompositionSpec(
            sources=[
                SourceSelectionSpec(
                    source_system=source_record.source_system,
                    source_dataset_id=source_record.source_dataset_id,
                    dataset_label=source_record.dataset_label,
                    product_type=source_record.provenance.dataset_name,
                    source_version=None,
                    variables=[source_record.primary_variable.name],
                    included=True,
                )
            ],
            excluded_sources=[],
            combination_mode="single_source",
            primary_variable=source_record.primary_variable.name,
        )
        spatial = _source_spatial_spec(observations, source_record)
        temporal = _source_temporal_spec(observations, source_record)
        out_cfg = _with_stable_id(
            out_cfg.model_copy(
                update={
                    "representation": out_cfg.representation.model_copy(
                        update={"spatial": spatial, "temporal": temporal}
                    ),
                    "composition": src_comp,
                }
            )
        )

        measured_scope = classify_depth_scope(measured_min, measured_max)
        available_scopes = {source_record.depth_range.depth_scope, measured_scope}
        if measured_scope == DepthScope.DEPTH_RESOLVED:
            available_scopes |= {DepthScope.NEAR_SURFACE, DepthScope.SUBSURFACE}
        ctx = context or DatasetCapabilityContext(
            available_bbox=dict(spatial.bounding_box),
            native_temporal_cadence=temporal.sampling_frequency,
            available_depth_scopes=sorted(available_scopes, key=lambda scope: scope.value),
            registered_sources={source_record.source_dataset_id: source_record},
        )
        val_res = self.validator.validate(out_cfg, context=ctx)
        outcome = self._descriptive_outcome(val_res)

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
            "measured_depth_range_m": [measured_min, measured_max],
            "source_metadata": {
                "provider": source_record.provenance.provider,
                "dataset_name": source_record.provenance.dataset_name,
                "combined_sha256": source_record.provenance.combined_sha256,
                "observation_geometry": source_record.observation_geometry.value,
                "qc_standard": source_record.qc_accounting.qc_standard,
                "depth_derivation_method": source_record.depth_range.depth_derivation_method,
            },
            "note": "Non-interpolated raw observations strictly within requested depth bounds.",
        }

        prov = TransformationProvenanceRecord(
            transformation_id=make_transformation_id(baseline_config, out_cfg, "depth"),
            parent_config_id=baseline_config.config_id or "",
            parent_config_hash=baseline_config.config_hash(),
            output_config_id=out_cfg.config_id or f"evcfg_{out_cfg.config_hash()[:16]}",
            output_config_hash=out_cfg.config_hash(),
            dimension="depth",
            changed_dimensions=compare_evidence_specs(baseline_config, out_cfg).changed_dimensions,
            original_parameters=baseline_config.representation.depth.model_dump(),
            new_parameters=out_cfg.representation.depth.model_dump(),
            source_dataset_ids=[source_record.source_dataset_id],
            input_coverage=in_snap,
            output_coverage=out_snap,
            input_observation_count=in_snap.valid_observations,
            output_observation_count=out_snap.valid_observations,
            validation_outcome=outcome,
            validation_reasons=val_res.reasons,
        ).finalize_hash()

        return TransformationExecutionResult(
            output_config=out_cfg,
            provenance=prov,
            observations=copied_obs,
            summary=summary,
        )

    @staticmethod
    def _descriptive_outcome(result: EvidenceValidationResult) -> ValidationOutcome:
        """Outcome for a slice that fits no trend; raises on any other INVALID finding."""
        relevant = [f for f in result.findings if f.rule_id not in _TREND_ONLY_RULES]
        outcome = _worst_outcome([f.outcome for f in relevant])
        if outcome == ValidationOutcome.INVALID:
            reason = next(f for f in relevant if f.outcome == ValidationOutcome.INVALID)
            raise ValueError(f"Invalid depth configuration: [{reason.dimension}] {reason.reason}")
        return outcome
