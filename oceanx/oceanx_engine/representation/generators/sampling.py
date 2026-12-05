"""
Modular Sampling & Observation-Subset Representation Generator (Implementation 02, Phase 2D).

Supports:
- Full observation analysis (density=1.0)
- Deterministic controlled sparse sampling (`stratified_observation`, `spatial_pixel`,
  `temporal_random`) via PCG64 seeded `apply_sampling_density`
- Observation subsets (gridded finite/domain masks & in-situ QC-flag / data-mode filtering).

Records deterministic seed, input/output counts, and retention fractions without
mutating baseline datasets or zero-filling omitted values.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence
import xarray as xr

from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    EvidenceConfigSpec,
    SamplingRepresentationSpec,
)
from oceanx.oceanx_engine.evidence.validator import ScientificEvidenceValidator
from oceanx.oceanx_engine.ingestion.sources_contracts import PointProfileObservation
from oceanx.oceanx_engine.representation.builder import attach_baseline_area_accounting
from oceanx.oceanx_engine.representation.generators.base import (
    TransformationExecutionResult,
    TransformationProvenanceRecord,
    compute_gridded_coverage_snapshot,
    compute_point_coverage_snapshot,
    make_transformation_id,
)
from oceanx.oceanx_engine.representation.sampling import (
    ALLOWED_SAMPLING_STRATEGIES,
    apply_sampling_density,
    summarize_sampling_coverage,
)


class SamplingRepresentationGenerator:
    """Generates validated deterministic sparse-sampling and observation-subset representations."""

    def __init__(self, validator: Optional[ScientificEvidenceValidator] = None):
        self.validator = validator or ScientificEvidenceValidator()

    def build_config(
        self,
        baseline: EvidenceConfigSpec,
        *,
        sampling_density: float = 1.0,
        sampling_strategy: str = "stratified_observation",
        sampling_seed: int = 42,
        observation_subsets: Optional[Dict[str, Any]] = None,
        name: Optional[str] = None,
    ) -> EvidenceConfigSpec:
        density = round(float(sampling_density), 6)
        is_subsampled = density < 1.0 - 1e-9
        has_subsets = bool(observation_subsets)

        if is_subsampled:
            mode = "controlled_subsample"
            strat = sampling_strategy if sampling_strategy in ALLOWED_SAMPLING_STRATEGIES else sampling_strategy
            label = name or f"Sampling {density:.0%} ({strat}, seed={int(sampling_seed)})"
        elif has_subsets:
            mode = "subset"
            strat = "full"
            label = name or "Observation Subset"
        else:
            mode = "full"
            strat = "full"
            label = name or "Full Observations (100%)"

        new_samp = SamplingRepresentationSpec(
            mode=mode,  # type: ignore[arg-type]
            sampling_density=density,
            sampling_strategy=strat,  # type: ignore[arg-type]
            sampling_seed=int(sampling_seed) if (is_subsampled or has_subsets) else None,
            observation_subsets=dict(observation_subsets or {}),
            missing_data_policy=baseline.representation.sampling.missing_data_policy,
        )
        new_rep = baseline.representation.model_copy(update={"sampling": new_samp})
        return baseline.model_copy(
            update={
                "config_id": None,
                "name": label,
                "dimension_role": "sampling_density",
                "representation": new_rep,
            }
        )

    def apply_gridded(
        self,
        baseline_ds: xr.Dataset,
        baseline_config: EvidenceConfigSpec,
        *,
        sampling_density: float = 1.0,
        sampling_strategy: str = "stratified_observation",
        sampling_seed: int = 42,
        observation_subsets: Optional[Dict[str, Any]] = None,
        context: Optional[DatasetCapabilityContext] = None,
    ) -> TransformationExecutionResult:
        """Apply deterministic seeded subsampling to a gridded dataset with full provenance."""
        out_cfg = self.build_config(
            baseline_config,
            sampling_density=sampling_density,
            sampling_strategy=sampling_strategy,
            sampling_seed=sampling_seed,
            observation_subsets=observation_subsets,
        )
        val_res = self.validator.validate(out_cfg, baseline=baseline_config, context=context)
        if not val_res.is_executable:
            raise ValueError(
                f"Sampling transformation rejected ({val_res.overall_outcome.value}): {val_res.primary_reason}"
            )

        in_snap = compute_gridded_coverage_snapshot(baseline_ds)
        work = attach_baseline_area_accounting(baseline_ds)
        sm = out_cfg.representation.sampling

        if sm.sampling_density < 1.0 - 1e-9:
            work = apply_sampling_density(
                work,
                density=float(sm.sampling_density),
                strategy=sm.sampling_strategy,  # type: ignore[arg-type]
                seed=int(sm.sampling_seed if sm.sampling_seed is not None else sampling_seed),
                rep_id=out_cfg.config_id,
            )
        work.attrs["representation_id"] = out_cfg.config_id
        work.attrs["dimension_role"] = "sampling_density"

        out_snap = compute_gridded_coverage_snapshot(work)
        cov_summary = summarize_sampling_coverage(work)

        prov = TransformationProvenanceRecord(
            transformation_id=make_transformation_id(
                baseline_config,
                out_cfg,
                "sampling",
                seed=sm.sampling_seed,
            ),
            parent_config_id=baseline_config.config_id or "",
            parent_config_hash=baseline_config.config_hash(),
            output_config_id=out_cfg.config_id or "",
            output_config_hash=out_cfg.config_hash(),
            dimension="sampling",
            changed_dimensions=["sampling"],
            original_parameters=baseline_config.representation.sampling.model_dump(),
            new_parameters=out_cfg.representation.sampling.model_dump(),
            source_dataset_ids=[s.source_dataset_id for s in baseline_config.composition.sources if s.included],
            input_coverage=in_snap,
            output_coverage=out_snap,
            input_observation_count=in_snap.valid_observations,
            output_observation_count=out_snap.valid_observations,
            deterministic_seed=sm.sampling_seed,
            validation_outcome=val_res.overall_outcome,
            validation_reasons=val_res.reasons,
        ).finalize_hash()

        return TransformationExecutionResult(
            output_config=out_cfg,
            provenance=prov,
            dataset=work,
            summary=cov_summary,
        )

    def apply_point_subset(
        self,
        observations: Sequence[PointProfileObservation],
        baseline_config: EvidenceConfigSpec,
        *,
        allowed_data_modes: Optional[Sequence[str]] = None,
        allowed_qc_flags: Optional[Sequence[str]] = None,
        platform_ids: Optional[Sequence[str]] = None,
        context: Optional[DatasetCapabilityContext] = None,
    ) -> TransformationExecutionResult:
        """
        Deterministically filter in-situ observations by QC flags, data modes (e.g. delayed 'D'),
        or platform/station identifiers without altering source records.
        """
        subset_meta: Dict[str, Any] = {}
        if allowed_data_modes is not None:
            subset_meta["data_modes"] = sorted({str(m).strip() for m in allowed_data_modes})
        if allowed_qc_flags is not None:
            subset_meta["qc_flags"] = sorted({str(q).strip() for q in allowed_qc_flags})
        if platform_ids is not None:
            subset_meta["platform_ids"] = sorted({str(p).strip() for p in platform_ids})

        out_cfg = self.build_config(
            baseline_config,
            sampling_density=1.0,
            sampling_strategy="full",
            observation_subsets=subset_meta,
            name="In-Situ Observation Subset",
        )
        val_res = self.validator.validate(out_cfg, context=context)

        in_snap = compute_point_coverage_snapshot(observations)
        mode_set = set(subset_meta.get("data_modes", []))
        qc_set = set(subset_meta.get("qc_flags", []))
        plat_set = set(subset_meta.get("platform_ids", []))

        selected: List[PointProfileObservation] = []
        for obs in observations:
            if mode_set and (obs.data_mode or "") not in mode_set:
                continue
            if qc_set and (obs.qc_flag or "") not in qc_set:
                continue
            if plat_set and obs.platform_or_station_id not in plat_set:
                continue
            selected.append(obs.model_copy(deep=True))

        out_snap = compute_point_coverage_snapshot(selected)
        prov = TransformationProvenanceRecord(
            transformation_id=make_transformation_id(baseline_config, out_cfg, "observation_subset"),
            parent_config_id=baseline_config.config_id or "",
            parent_config_hash=baseline_config.config_hash(),
            output_config_id=out_cfg.config_id or "",
            output_config_hash=out_cfg.config_hash(),
            dimension="observation_subset",
            changed_dimensions=["sampling"],
            original_parameters=baseline_config.representation.sampling.model_dump(),
            new_parameters=out_cfg.representation.sampling.model_dump(),
            source_dataset_ids=[s.source_dataset_id for s in baseline_config.composition.sources],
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
            observations=selected,
            summary={
                "filter": subset_meta,
                "input_count": len(observations),
                "retained_count": len(selected),
            },
        )
