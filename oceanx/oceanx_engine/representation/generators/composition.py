"""
Modular Source Composition & Leave-One-Source-Out Generator (Implementation 02, Phase 2E).

Supports:
- Individual source configurations
- Combined descriptive multisource configurations
- Leave-one-source-out ablation configurations
- Source-specific observation subsets

Critical Scientific Guard:
- NEVER treats a temporal/spatial transformation of a single source dataset as an
  independent observational source. All sources in a multi-source composition must
  resolve to genuinely distinct `source_dataset_id`s / observing systems.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    SourceCompositionSpec,
    SourceSelectionSpec,
)
from oceanx.oceanx_engine.evidence.validator import ScientificEvidenceValidator
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthScope,
    SourceDatasetRecord,
    SourceSystem,
)
from oceanx.oceanx_engine.representation.generators.base import (
    CoverageSnapshot,
    TransformationExecutionResult,
    TransformationProvenanceRecord,
    make_transformation_id,
)


def _source_selection_from_record(
    rec: SourceDatasetRecord,
    *,
    observation_subsets: Optional[Dict[str, object]] = None,
    included: bool = True,
) -> SourceSelectionSpec:
    return SourceSelectionSpec(
        source_system=rec.source_system,
        source_dataset_id=rec.source_dataset_id,
        dataset_label=rec.dataset_label,
        variables=[rec.primary_variable.name],
        observation_subsets=dict(observation_subsets or {}),
        included=included,
    )


def _snapshot_from_records(records: Sequence[SourceDatasetRecord]) -> CoverageSnapshot:
    total = sum(int(r.qc_accounting.total_raw_measurements) for r in records)
    valid = sum(int(r.qc_accounting.accepted_measurements) for r in records)
    missing = max(0, total - valid)
    depths = [
        d
        for r in records
        for d in (r.depth_range.min_depth_m, r.depth_range.max_depth_m)
        if d is not None
    ]
    return CoverageSnapshot(
        total_cells_or_records=total,
        valid_observations=valid,
        missing_observations=missing,
        missing_fraction=round(missing / total, 6) if total > 0 else 1.0,
        timestep_count=max((int(r.temporal_extent.unique_dates) for r in records), default=0),
        depth_min_m=min(depths) if depths else None,
        depth_max_m=max(depths) if depths else None,
    )


class SourceCompositionGenerator:
    """Generates validated source-composition, multi-source descriptive, and leave-one-source-out configs."""

    def __init__(self, validator: Optional[ScientificEvidenceValidator] = None):
        self.validator = validator or ScientificEvidenceValidator()

    def build_individual_source_config(
        self,
        baseline: EvidenceConfigSpec,
        source_record: SourceDatasetRecord,
        *,
        observation_subsets: Optional[Dict[str, object]] = None,
    ) -> EvidenceConfigSpec:
        """Build a single-source configuration for `source_record`."""
        sel = _source_selection_from_record(source_record, observation_subsets=observation_subsets)
        comp = SourceCompositionSpec(
            sources=[sel],
            excluded_sources=[],
            combination_mode="single_source",
            primary_variable=source_record.primary_variable.name,
        )
        new_depth = DepthRepresentationSpec(
            depth_scope=source_record.depth_range.depth_scope,
            surface_only=(source_record.depth_range.depth_scope in (DepthScope.SATELLITE_SURFACE, DepthScope.NEAR_SURFACE)),
            min_depth_m=source_record.depth_range.min_depth_m,
            max_depth_m=source_record.depth_range.max_depth_m,
            vertical_layers=[source_record.depth_range.depth_scope.value.upper()],
        )
        new_rep = baseline.representation.model_copy(update={"depth": new_depth})
        return baseline.model_copy(
            update={
                "config_id": None,
                "name": f"Single Source: {source_record.source_dataset_id}",
                "dimension_role": "source_composition",
                "representation": new_rep,
                "composition": comp,
            }
        )

    def build_combined_config(
        self,
        baseline: EvidenceConfigSpec,
        source_records: Sequence[SourceDatasetRecord],
        *,
        combination_mode: str = "multi_source_descriptive",
        name: Optional[str] = None,
    ) -> EvidenceConfigSpec:
        """
        Combine multiple genuinely distinct source datasets into a single composition.
        Rejects duplicate `source_dataset_id`s (e.g. two transformed views of the same source).
        """
        seen_ids: set[str] = set()
        selections: List[SourceSelectionSpec] = []
        for rec in source_records:
            if rec.source_dataset_id in seen_ids:
                raise ValueError(
                    f"Duplicate source_dataset_id '{rec.source_dataset_id}' rejected: "
                    "multiple transforms of the same dataset must not be treated as independent sources."
                )
            seen_ids.add(rec.source_dataset_id)
            selections.append(_source_selection_from_record(rec, included=True))

        if len(selections) < 2 and combination_mode != "single_source":
            raise ValueError("Combined multi-source composition requires at least 2 distinct source_dataset_id entries.")

        comp = SourceCompositionSpec(
            sources=selections,
            excluded_sources=[],
            combination_mode=combination_mode,  # type: ignore[arg-type]
            primary_variable=source_records[0].primary_variable.name,
        )
        return baseline.model_copy(
            update={
                "config_id": None,
                "name": name or f"Combined Sources ({len(selections)})",
                "dimension_role": "source_composition",
                "composition": comp,
            }
        )

    def generate_leave_one_source_out(
        self,
        baseline_config: EvidenceConfigSpec,
        source_records: Sequence[SourceDatasetRecord],
        *,
        context: Optional[DatasetCapabilityContext] = None,
    ) -> List[TransformationExecutionResult]:
        """
        Generate all leave-one-source-out ablation configurations from `source_records`,
        validating each through `ScientificEvidenceValidator` and recording provenance.
        """
        if len(source_records) < 2:
            raise ValueError("Leave-one-source-out requires at least 2 distinct source datasets.")
        seen_ids: set[str] = set()
        for rec in source_records:
            if rec.source_dataset_id in seen_ids:
                raise ValueError(
                    f"Duplicate source_dataset_id '{rec.source_dataset_id}' cannot participate in leave-one-source-out."
                )
            seen_ids.add(rec.source_dataset_id)

        full_combined = self.build_combined_config(baseline_config, source_records)
        in_snap = _snapshot_from_records(source_records)
        reg_map = {r.source_dataset_id: r for r in source_records}
        ctx = context or DatasetCapabilityContext(
            available_depth_scopes=[DepthScope.SATELLITE_SURFACE, DepthScope.NEAR_SURFACE, DepthScope.SUBSURFACE, DepthScope.DEPTH_RESOLVED],
            registered_sources=reg_map,
        )

        results: List[TransformationExecutionResult] = []
        for idx, omitted in enumerate(source_records):
            retained = [r for j, r in enumerate(source_records) if j != idx]
            selections = [
                _source_selection_from_record(r, included=(r.source_dataset_id != omitted.source_dataset_id))
                for r in source_records
            ]
            mode = "single_source" if len(retained) == 1 else "multi_source_descriptive"
            comp = SourceCompositionSpec(
                sources=selections,
                excluded_sources=[omitted.source_dataset_id],
                combination_mode=mode,  # type: ignore[arg-type]
                primary_variable=retained[0].primary_variable.name,
            )
            out_cfg = baseline_config.model_copy(
                update={
                    "config_id": None,
                    "name": f"LOO (exclude {omitted.source_dataset_id})",
                    "dimension_role": "source_composition",
                    "composition": comp,
                }
            )
            val_res = self.validator.validate(out_cfg, context=ctx)
            out_snap = _snapshot_from_records(retained)
            prov = TransformationProvenanceRecord(
                transformation_id=make_transformation_id(full_combined, out_cfg, "leave_one_source_out"),
                parent_config_id=full_combined.config_id or "",
                parent_config_hash=full_combined.config_hash(),
                output_config_id=out_cfg.config_id or f"evcfg_{out_cfg.config_hash()[:16]}",
                output_config_hash=out_cfg.config_hash(),
                dimension="source_composition",
                changed_dimensions=["composition"],
                original_parameters=full_combined.composition.model_dump(),
                new_parameters=out_cfg.composition.model_dump(),
                source_dataset_ids=[r.source_dataset_id for r in retained],
                input_coverage=in_snap,
                output_coverage=out_snap,
                input_observation_count=in_snap.valid_observations,
                output_observation_count=out_snap.valid_observations,
                validation_outcome=val_res.overall_outcome,
                validation_reasons=val_res.reasons,
            ).finalize_hash()

            results.append(
                TransformationExecutionResult(
                    output_config=out_cfg,
                    provenance=prov,
                    summary={
                        "excluded_source": omitted.source_dataset_id,
                        "retained_sources": [r.source_dataset_id for r in retained],
                        "validation_outcome": val_res.overall_outcome.value,
                    },
                )
            )
        return results
