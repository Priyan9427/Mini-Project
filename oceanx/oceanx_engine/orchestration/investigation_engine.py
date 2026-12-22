"""
OceanX Implementation 03:
Controlled Investigation Orchestration and Repeated Analysis Engine.

Coordinates:
1. BaselineInvestigationExecutor & AnalysisProcedureLock
2. RepeatedAnalysisRunner reusing approved analysis & Implementation 02 generators
3. InvestigationScheduler (sequential + bounded parallel + retry + cancellation + limits)
4. 7-way failure & inconclusiveness handling with partial diagnostics preserved
5. Persistence-backed ControlledInvestigationEngine & deterministic replay verification
"""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from datetime import datetime, timezone
import logging
import math
import threading
import time
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Literal, Optional, Tuple
import uuid

import numpy as np
import pandas as pd
import xarray as xr

if TYPE_CHECKING:
    from oceanx.oceanx_engine.evidence.registry import (
        EvidenceConfigurationRegistry,
        RegisteredEvidenceConfig,
    )
    from oceanx.oceanx_engine.evidence.schemas import (
        DatasetCapabilityContext,
        EvidenceConfigSpec,
    )
    from oceanx.oceanx_engine.evidence.validator import ScientificEvidenceValidator, ValidationOutcome
    from oceanx.oceanx_engine.representation.generators.registry import TransformationRegistry

from oceanx.oceanx_engine.analysis import (
    compute_paired_trend_inference,
    classify_finding_stability,
    compute_regional_sst_series,
    compute_regional_trend_from_pixel_trends,
    fit_harmonic_regression_with_hac,
    run_moving_block_bootstrap,
)
from oceanx.oceanx_engine.analysis.contracts import (
    BootstrapResult,
    HACInferenceResult,
    RegionalTimeSeriesResult,
    RegionalTrendResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope
from oceanx.oceanx_engine.representation.dimensions import (
    UNRESOLVED_DIMENSION,
    RepresentationDimension,
    single_dimension_or_none,
)
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    EvidenceConfiguration,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    ANALYSIS_ENGINE_VERSION,
    ORCHESTRATION_ENGINE_VERSION,
    AlternativeRunRecord,
    AnalysisProcedureLock,
    BaselineFindingRecord,
    ControlledInvestigationResult,
    InvestigationReplayVerification,
    InvestigationRunOutcome,
    NON_RETRYABLE_OUTCOMES,
    ReproducibilityLineage,
    SchedulePolicy,
    ScheduleProgressSnapshot,
)
from oceanx.oceanx_engine.orchestration.replay_parity import ParityCheck
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import _safe_nanmean, derive_deterministic_seed
from oceanx.oceanx_engine.preprocessing.missing import verify_no_zero_filling
from oceanx.oceanx_engine.preprocessing.temporal import StudyPeriod, extract_temporal_subset
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256
from oceanx.oceanx_engine.representation.builder import attach_baseline_area_accounting
from oceanx.oceanx_engine.representation.subdomain import bboxes_equal
from oceanx.oceanx_engine.representation.temporal_selection import (
    build_paired_support_summary,
    sampling_identity,
)

logger = logging.getLogger(__name__)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _direction_label(trend_val: Optional[float]) -> str:
    if trend_val is None or not np.isfinite(trend_val):
        return "neutral"
    if trend_val > 1e-6:
        return "warming"
    if trend_val < -1e-6:
        return "cooling"
    return "neutral"


def _opt_finite(val: Any) -> Optional[float]:
    if val is None:
        return None
    f = float(val)
    return f if np.isfinite(f) else None


def _changed_dimensions(base_cfg: EvidenceConfigSpec, alt_cfg: EvidenceConfigSpec) -> List[str]:
    """Return canonical changed-dimension identities between two configurations.

    Distinct interventions are never merged: a grid-resolution change and a
    bounding-box change are reported separately, as are a cadence change and a
    study-window change.
    """
    dims: List[str] = []
    b_rep, a_rep = base_cfg.representation, alt_cfg.representation

    if b_rep.spatial.grid_resolution_deg != a_rep.spatial.grid_resolution_deg:
        dims.append(RepresentationDimension.SPATIAL_RESOLUTION.value)
    if b_rep.spatial.bounding_box != a_rep.spatial.bounding_box:
        dims.append(RepresentationDimension.SPATIAL_SUBDOMAIN.value)

    if b_rep.temporal.aggregation != a_rep.temporal.aggregation:
        dims.append(RepresentationDimension.TEMPORAL_RESOLUTION.value)
    if (
        b_rep.temporal.temporal_windows != a_rep.temporal.temporal_windows
        or b_rep.temporal.seasonal_selections != a_rep.temporal.seasonal_selections
        or b_rep.temporal.start_date != a_rep.temporal.start_date
        or b_rep.temporal.end_date != a_rep.temporal.end_date
    ):
        dims.append(RepresentationDimension.TEMPORAL_WINDOW.value)

    if (
        abs(float(b_rep.sampling.sampling_density) - float(a_rep.sampling.sampling_density)) > 1e-9
        or b_rep.sampling.sampling_strategy != a_rep.sampling.sampling_strategy
    ):
        dims.append(RepresentationDimension.SAMPLING_DENSITY.value)

    if b_rep.depth.depth_scope != a_rep.depth.depth_scope or b_rep.depth.vertical_layers != a_rep.depth.vertical_layers:
        dims.append(RepresentationDimension.DEPTH_REGIME.value)
    if base_cfg.composition_hash() != alt_cfg.composition_hash():
        dims.append(RepresentationDimension.SOURCE_COMPOSITION.value)

    return dims or ["representation"]


def _temporal_selection_record(temporal: Any) -> Dict[str, Any]:
    """State a restricted calendar explicitly. Empty when the full period is used."""
    record: Dict[str, Any] = {}
    if temporal.seasonal_selections:
        record["seasonal_selections"] = list(temporal.seasonal_selections)
    if temporal.temporal_windows:
        record["temporal_windows"] = [w.model_dump() for w in temporal.temporal_windows]
    return record


def _investigation_support_summary(
    base_cfg: EvidenceConfigSpec,
    alt_cfg: EvidenceConfigSpec,
    times_baseline: pd.DatetimeIndex,
    times_alternative: pd.DatetimeIndex,
    effective_paired_sample_size: Optional[int],
    se_method: Optional[str],
) -> Dict[str, Any]:
    """Describe what was compared, in the same terms as a registered experiment."""
    b_rep, a_rep = base_cfg.representation, alt_cfg.representation
    return build_paired_support_summary(
        times_baseline,
        times_alternative,
        is_same_cadence=b_rep.temporal.aggregation == a_rep.temporal.aggregation,
        is_same_sampling=sampling_identity(b_rep.sampling) == sampling_identity(a_rep.sampling),
        is_same_domain=bboxes_equal(b_rep.spatial.bounding_box, a_rep.spatial.bounding_box),
        is_nested_subdomain=alt_cfg.dimension_role == RepresentationDimension.SPATIAL_SUBDOMAIN.value,
        effective_paired_sample_size=effective_paired_sample_size,
        se_method=se_method,
    )


def build_analysis_procedure_lock(analysis_spec: AnalysisSpecification) -> AnalysisProcedureLock:
    """Create a cryptographically locked methodology descriptor from `AnalysisSpecification`."""
    params = analysis_spec.model_dump()
    return AnalysisProcedureLock(
        analysis_method="harmonic_regression_hac_mbb",
        model_specification=str(getattr(analysis_spec, "model_specification", "model_a")),
        uncertainty_method="method_a_pmbb_auto",
        comparison_method="schuirmann_tost_pmbb",
        statistical_parameters=params,
        analysis_version=ANALYSIS_ENGINE_VERSION,
    ).finalize_hash()


def verify_analysis_procedure_locked(
    lock: AnalysisProcedureLock,
    candidate_spec: AnalysisSpecification,
    *,
    allow_method_override: bool = False,
) -> None:
    """
    Guarantee repeated analyses use identical statistical estimators and thresholds.
    """
    if allow_method_override:
        return
    candidate_lock = build_analysis_procedure_lock(candidate_spec)
    if candidate_lock.lock_sha256 != lock.lock_sha256:
        raise ValueError(
            "Controlled investigation violation: analysis procedure or statistical parameters "
            f"changed from locked hash {lock.lock_sha256[:12]} to {candidate_lock.lock_sha256[:12]}."
        )


def _analyze_gridded_dataset(
    ds: xr.Dataset,
    *,
    rep_id: str,
    temporal_resolution: str,
    analysis_spec: AnalysisSpecification,
    global_seed: int,
    is_synthetic_run: bool,
) -> Tuple[
    xr.DataArray,
    pd.DataFrame,
    RegionalTimeSeriesResult,
    RegionalTrendResult,
    HACInferenceResult,
    BootstrapResult,
    xr.Dataset,
    Dict[str, Any],
    List[str],
]:
    """
    Execute the frozen approved OceanX regional + HAC + MBB + pixel-map regression pipeline
    on a prepared gridded SST dataset.
    """
    verify_no_zero_filling(ds["sst"], ds["geographic_ocean_mask"])
    regional_da, _, regional_summary = compute_regional_sst_series(ds)
    times_pd = pd.to_datetime(regional_da["time"].values)
    if len(times_pd) < int(analysis_spec.min_observations):
        raise ValueError(
            f"INSUFFICIENT_OBSERVATIONS: {rep_id} has {len(times_pd)} valid timesteps "
            f"(minimum required: {analysis_spec.min_observations})."
        )

    origin_pd = times_pd[0]
    t_years = (times_pd - origin_pd).total_seconds() / (365.25 * 86400.0)
    regional_df = pd.DataFrame(
        {
            "date": times_pd.strftime("%Y-%m-%d"),
            "time_years": t_years,
            "regional_sst": regional_da.values,
        }
    )

    hac_res = fit_harmonic_regression_with_hac(
        time_series=regional_da,
        cadence=temporal_resolution,
        rep_id=rep_id,
        min_amplitude=analysis_spec.operational_phase_cutoff,
        min_observations=analysis_spec.min_observations,
        model_specification=getattr(analysis_spec, "model_specification", "model_a"),
    )

    rep_seed = derive_deterministic_seed(global_seed, rep_id)
    diag_enabled = getattr(analysis_spec, "evaluate_seasonal_diagnostic", True)
    diag_method = getattr(analysis_spec, "seasonal_diagnostic_method", "sieve_bootstrap")
    diag_bootstraps = getattr(analysis_spec, "seasonal_diagnostic_bootstraps", 4999)
    diag_seed = getattr(analysis_spec, "seasonal_diagnostic_seed", 42)
    diag_max_sr = getattr(analysis_spec, "max_spectral_radius", getattr(analysis_spec, "max_autocorrelation_phi", 0.80))

    boot_res = run_moving_block_bootstrap(
        time_series=regional_da.values,
        timestamps=times_pd,
        rep_id=rep_id,
        n_replications=analysis_spec.bootstrap_replications,
        random_seed=rep_seed,
        min_observations=analysis_spec.min_observations,
        model_specification=getattr(analysis_spec, "model_specification", "model_a"),
        evaluate_seasonal_diagnostic=diag_enabled,
        seasonal_diagnostic_alpha=getattr(analysis_spec, "seasonal_diagnostic_alpha", 0.01),
        min_semiannual_amplitude=getattr(analysis_spec, "min_semiannual_amplitude", 0.05),
        max_autocorrelation_phi=getattr(analysis_spec, "max_autocorrelation_phi", 0.80),
        seasonal_diagnostic_method=diag_method,
        seasonal_diagnostic_bootstraps=diag_bootstraps,
        seasonal_diagnostic_seed=diag_seed,
    )

    regressor = HarmonicRegression(
        min_observations=analysis_spec.min_observations,
        min_amplitude=analysis_spec.operational_phase_cutoff,
        model_specification=getattr(analysis_spec, "model_specification", "model_a"),
        evaluate_seasonal_diagnostic=diag_enabled,
        diagnostic_alpha=getattr(analysis_spec, "seasonal_diagnostic_alpha", 0.01),
        min_semiannual_amplitude=getattr(analysis_spec, "min_semiannual_amplitude", 0.05),
        max_autocorrelation_phi=getattr(analysis_spec, "max_autocorrelation_phi", 0.80),
        max_spectral_radius=diag_max_sr,
        diagnostic_method=diag_method,
        diagnostic_bootstraps=diag_bootstraps,
        diagnostic_random_seed=diag_seed,
    )
    spatial_maps = regressor.fit(ds["sst"])
    regional_trend_res = compute_regional_trend_from_pixel_trends(
        spatial_maps,
        ds=ds,
        min_observations=analysis_spec.min_observations,
        rep_id=rep_id,
    )

    req_span = getattr(analysis_spec, "min_temporal_span_days", None)
    if req_span is None:
        req_span = 365.25 if not is_synthetic_run else 0.0
    cadence_margin = 7.0 if temporal_resolution == "weekly" else (31.0 if temporal_resolution == "monthly" else 0.0)
    effective_req_span = max(0.0, float(req_span) - cadence_margin)
    amp_mean = _safe_nanmean(spatial_maps["amplitude"].values)
    effective_trend = (
        float(regional_trend_res.regional_trend)
        if np.isfinite(regional_trend_res.regional_trend)
        else float(hac_res.trend)
    )
    sci_val = regressor.validate_scientific_identifiability(
        t=t_years.to_numpy(dtype=np.float64),
        y=regional_da.values.astype(np.float64),
        result={
            "trend": effective_trend,
            "amplitude": float(amp_mean) if amp_mean is not None else float("nan"),
        },
        min_temporal_span_days=effective_req_span,
        max_condition_number=float(getattr(analysis_spec, "max_condition_number", 1000.0)),
        max_plausible_trend=float(getattr(analysis_spec, "max_plausible_trend", 10.0)),
        max_plausible_amplitude=float(getattr(analysis_spec, "max_plausible_amplitude", 10.0)),
    )

    warnings: List[str] = []
    if not regional_trend_res.is_coverage_threshold_met:
        warnings.append(
            f"Spatial coverage ({regional_trend_res.spatial_coverage * 100:.2f}%) fell below 50.0% pixel-trend threshold."
        )
    if getattr(analysis_spec, "enforce_scientific_validity", True) and not sci_val.get("is_valid", False):
        warnings.append("Scientific identifiability warning: " + "; ".join(sci_val.get("failure_reasons", [])))

    return regional_da, regional_df, regional_summary, regional_trend_res, hac_res, boot_res, spatial_maps, sci_val, warnings


class BaselineInvestigationExecutor:
    """Executes the controlled baseline investigation and builds `BaselineFindingRecord`."""

    def __init__(self, validator: Optional["ScientificEvidenceValidator"] = None):
        if validator is None:
            from oceanx.oceanx_engine.evidence.validator import ScientificEvidenceValidator
            validator = ScientificEvidenceValidator()
        self.validator = validator

    def execute(
        self,
        *,
        investigation_id: str,
        baseline_reg: RegisteredEvidenceConfig,
        baseline_ds: Optional[xr.Dataset],
        analysis_spec: AnalysisSpecification,
        analysis_lock: AnalysisProcedureLock,
        global_seed: int,
        context: Optional[DatasetCapabilityContext] = None,
    ) -> Tuple[
        BaselineFindingRecord,
        AlternativeRunRecord,
        xr.Dataset,
        xr.DataArray,
        xr.Dataset,
        str,
    ]:
        started_at = _utc_now()
        t0 = time.perf_counter()
        worker_id = threading.current_thread().name

        if baseline_ds is None or "sst" not in baseline_ds or "lat" not in baseline_ds or "lon" not in baseline_ds:
            raise RuntimeError("DATA_INGESTION_FAILURE: Baseline dataset lacks required SST/lat/lon variables.")

        from oceanx.oceanx_engine.evidence.validator import ValidationOutcome
        from oceanx.oceanx_engine.representation.generators.base import (
            TRANSFORMATION_ENGINE_VERSION,
            compute_gridded_data_sha256,
        )
        from oceanx.oceanx_engine.representation.generators.protocol import materialize_gridded_configuration
        from oceanx.oceanx_engine.representation.generators.spatial import _slice_spatial_subdomain

        base_cfg = baseline_reg.config
        val_res = self.validator.validate(base_cfg, baseline=None, context=context)
        if not val_res.is_executable:
            outcome = (
                InvestigationRunOutcome.UNSUPPORTED_ANALYSIS
                if val_res.overall_outcome == ValidationOutcome.UNSUPPORTED
                else InvestigationRunOutcome.INVALID_CONFIGURATION
            )
            raise ValueError(f"{outcome.value}: Baseline configuration rejected: {val_res.primary_reason}")

        dataset_sha_in = compute_gridded_data_sha256(baseline_ds)
        work = baseline_ds.copy(deep=True)
        work = attach_baseline_area_accounting(work)
        work = _slice_spatial_subdomain(work, base_cfg.representation.spatial.bounding_box)
        tm = base_cfg.representation.temporal
        work = extract_temporal_subset(work, study_period=StudyPeriod(start_date=tm.start_date, end_date=tm.end_date))

        # `work` is the daily native-grid source every alternative is derived from.
        # The baseline itself is analysed at its own season, window, cadence, grid
        # and sampling, through the same materializer as the alternatives.
        prepared = materialize_gridded_configuration(
            work, base_cfg, base_cfg, validator=self.validator, context=context
        ).dataset
        if prepared is None:
            raise RuntimeError("Baseline materialization yielded no gridded dataset.")
        work_sha = compute_gridded_data_sha256(prepared)

        is_synthetic_run = bool(work.attrs.get("is_synthetic", 0) in (1, "1", "true", "True", True))
        (
            regional_da,
            _,
            regional_summary,
            regional_trend_res,
            hac_res,
            boot_res,
            spatial_maps,
            sci_val,
            warnings,
        ) = _analyze_gridded_dataset(
            prepared,
            rep_id="REP_0",
            temporal_resolution=tm.aggregation,
            analysis_spec=analysis_spec,
            global_seed=global_seed,
            is_synthetic_run=is_synthetic_run,
        )

        if getattr(analysis_spec, "enforce_scientific_validity", True) and not sci_val.get("is_valid", False):
            raise ValueError(
                "INSUFFICIENT_OBSERVATIONS: Baseline failed scientific identifiability: "
                + "; ".join(sci_val.get("failure_reasons", []))
            )

        best_trend = (
            float(regional_trend_res.regional_trend)
            if np.isfinite(regional_trend_res.regional_trend)
            else float(hac_res.trend)
        )
        direction = _direction_label(best_trend)
        valid_obs_count = int(np.sum(np.isfinite(prepared["sst"].values)))
        dataset_ids = [s.source_dataset_id for s in base_cfg.composition.sources if s.included] or ["noaa_oisst_v21_bob"]

        finding = BaselineFindingRecord(
            finding_id=f"bf_{uuid.uuid4().hex[:12]}",
            investigation_id=investigation_id,
            research_question=base_cfg.research_question or "",
            target_variables=sorted(
                {v for s in base_cfg.composition.sources for v in s.variables}
                or {base_cfg.composition.primary_variable or "sst"}
            ),
            dataset_identifiers={
                "source_dataset_ids": dataset_ids,
                "provider": str(work.attrs.get("data_source", "NOAA NCEI OISST v2.1")),
                "dataset_version": "v02r01",
                "is_synthetic": is_synthetic_run,
                "date_range": {"start_date": tm.start_date, "end_date": tm.end_date},
                "dataset_sha256": dataset_sha_in,
                "prepared_baseline_sha256": work_sha,
            },
            evidence_configuration={
                "config_id": baseline_reg.config_id,
                "config_version": baseline_reg.version,
                "config_hash": baseline_reg.config_hash,
                "representation_hash": base_cfg.representation_hash(),
                "composition_hash": base_cfg.composition_hash(),
                "spatial_resolution_deg": base_cfg.representation.spatial.grid_resolution_deg,
                "temporal_aggregation": tm.aggregation,
                "bounding_box": base_cfg.representation.spatial.bounding_box,
                **_temporal_selection_record(tm),
            },
            analysis_method=analysis_lock.analysis_method,
            statistical_parameters=analysis_lock.statistical_parameters,
            finding_direction=direction,  # type: ignore[arg-type]
            effect_estimate={
                "hac_trend_degC_per_yr": _opt_finite(hac_res.trend),
                "regional_trend_area_weighted": _opt_finite(regional_trend_res.regional_trend),
                "effective_trend_degC_per_yr": _opt_finite(best_trend),
                "amplitude_degC": _opt_finite(hac_res.amplitude),
                "phase_rad": _opt_finite(hac_res.phase_radians),
                "r_squared": _opt_finite(hac_res.r_squared),
            },
            uncertainty_information={
                "hac_se": _opt_finite(hac_res.hac_se),
                "bootstrap_se": _opt_finite(boot_res.trend_boot_se),
                "bootstrap_ci_95_lower": _opt_finite(boot_res.trend_ci_95_lower),
                "bootstrap_ci_95_upper": _opt_finite(boot_res.trend_boot_ci_95_upper),
                "hac_p_value": _opt_finite(hac_res.p_value),
                "se_choice": "auto",
            },
            sample_size={
                "n_timesteps": int(regional_summary.n_timesteps),
                "valid_cell_observations": valid_obs_count,
                "eligible_ocean_cells": int(regional_trend_res.eligible_ocean_cells),
                "valid_analyzed_cells": int(regional_trend_res.valid_analyzed_cells),
            },
            temporal_and_spatial_coverage={
                "start_date": tm.start_date,
                "end_date": tm.end_date,
                "bounding_box": base_cfg.representation.spatial.bounding_box,
                "mean_coverage_percentage": float(regional_summary.mean_coverage_percentage),
                "effective_ocean_area_km2": float(regional_summary.effective_ocean_area_km2),
                "spatial_coverage": float(regional_trend_res.spatial_coverage),
                "temporal_completeness": float(regional_trend_res.temporal_completeness),
            },
            analysis_version=analysis_lock.analysis_version,
            provenance_references={
                "baseline_dataset_sha256": dataset_sha_in,
                "prepared_baseline_sha256": work_sha,
                "config_hash": baseline_reg.config_hash,
                "analysis_lock_sha256": analysis_lock.lock_sha256,
            },
        ).finalize_hash()

        lineage = ReproducibilityLineage(
            baseline_config_id=baseline_reg.config_id,
            baseline_config_version=baseline_reg.version,
            baseline_config_hash=baseline_reg.config_hash,
            alternative_config_id=baseline_reg.config_id,
            alternative_config_version=baseline_reg.version,
            alternative_config_hash=baseline_reg.config_hash,
            dataset_id=dataset_ids[0],
            dataset_version="v02r01",
            dataset_sha256=dataset_sha_in,
            is_synthetic=is_synthetic_run,
            transformation_id=None,
            transformation_version=TRANSFORMATION_ENGINE_VERSION,
            transformation_hash=None,
            input_data_sha256=dataset_sha_in,
            output_data_sha256=work_sha,
            analysis_version=analysis_lock.analysis_version,
            model_specification=analysis_lock.model_specification,
            uncertainty_method=analysis_lock.uncertainty_method,
            statistical_parameters=analysis_lock.statistical_parameters,
            global_seed=int(global_seed),
            derived_rep_seed=derive_deterministic_seed(global_seed, "REP_0"),
            derived_paired_seed=None,
            sampling_seed=base_cfg.representation.sampling.sampling_seed,
        ).finalize_hash()

        completed_at = _utc_now()
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        baseline_run = AlternativeRunRecord(
            run_id=f"run_{uuid.uuid4().hex[:12]}",
            investigation_id=investigation_id,
            rep_id="REP_0",
            role="baseline",
            config_id=baseline_reg.config_id,
            config_version=baseline_reg.version,
            config_hash=baseline_reg.config_hash,
            parent_config_id=baseline_reg.config_id,
            changed_dimensions=[],
            outcome_status=InvestigationRunOutcome.SUCCESS,
            stability_status="BASELINE_REFERENCE",
            finding_direction=direction,
            effect_estimate=best_trend,
            delta_trend=0.0,
            uncertainty_se=float(boot_res.trend_boot_se),
            paired_se=None,
            tost_p_value=None,
            sample_size=int(regional_summary.n_timesteps),
            attempt_count=1,
            duration_ms=duration_ms,
            worker_id=worker_id,
            validation_outcome=val_res.overall_outcome.value,
            warnings=warnings,
            error_message=None,
            lineage=lineage,
            started_at_utc=started_at,
            completed_at_utc=completed_at,
        )

        return finding, baseline_run, work, regional_da, spatial_maps, dataset_sha_in


class RepeatedAnalysisRunner:
    """
    Executes controlled repeated analyses on a single validated alternative configuration
    while guaranteeing dataset isolation, methodology lock, and 7-way failure classification.
    """

    def __init__(
        self,
        validator: Optional["ScientificEvidenceValidator"] = None,
        transformation_registry: Optional["TransformationRegistry"] = None,
    ):
        if validator is None:
            from oceanx.oceanx_engine.evidence.validator import ScientificEvidenceValidator
            validator = ScientificEvidenceValidator()
        self.validator = validator
        self.transformation_registry = transformation_registry

    def run_alternative(
        self,
        *,
        investigation_id: str,
        rep_id: str,
        baseline_reg: RegisteredEvidenceConfig,
        baseline_ds: xr.Dataset,
        baseline_dataset_sha256: str,
        baseline_regional_da: xr.DataArray,
        baseline_maps: xr.Dataset,
        alternative_reg: RegisteredEvidenceConfig,
        analysis_spec: AnalysisSpecification,
        analysis_lock: AnalysisProcedureLock,
        global_seed: int,
        tenant_id: str,
        context: Optional[DatasetCapabilityContext] = None,
        attempt_count: int = 1,
        max_cell_timesteps: int = 50_000_000,
        cancel_event: Optional[threading.Event] = None,
        inject_failure_fn: Optional[Callable[[str, int], None]] = None,
    ) -> Tuple[AlternativeRunRecord, Optional[Any]]:
        started_at = _utc_now()
        t0 = time.perf_counter()
        worker_id = threading.current_thread().name
        from oceanx.oceanx_engine.evidence.validator import ValidationOutcome
        from oceanx.oceanx_engine.representation.generators.base import (
            TRANSFORMATION_ENGINE_VERSION,
            estimate_configuration_workload,
        )
        from oceanx.oceanx_engine.representation.generators.protocol import materialize_gridded_configuration

        base_cfg = baseline_reg.config
        alt_cfg = alternative_reg.config
        changed_dims = _changed_dimensions(base_cfg, alt_cfg)
        is_synthetic_run = bool(baseline_ds.attrs.get("is_synthetic", 0) in (1, "1", "true", "True", True))
        dataset_ids = [s.source_dataset_id for s in base_cfg.composition.sources if s.included] or ["noaa_oisst_v21_bob"]

        def _make_record(
            outcome: InvestigationRunOutcome,
            *,
            stability_status: Optional[str] = None,
            direction: Optional[str] = None,
            effect_est: Optional[float] = None,
            delta_trend: Optional[float] = None,
            unc_se: Optional[float] = None,
            paired_se: Optional[float] = None,
            effective_se: Optional[float] = None,
            independent_se_diff: Optional[float] = None,
            se_method: Optional[str] = None,
            paired_ci_90_vals: Optional[List[float]] = None,
            paired_ci_95_vals: Optional[List[float]] = None,
            tost_p: Optional[float] = None,
            sample_sz: Optional[int] = None,
            tx_id: Optional[str] = None,
            tx_hash: Optional[str] = None,
            out_data_sha: Optional[str] = None,
            paired_seed: Optional[int] = None,
            val_outcome_str: Optional[str] = None,
            warnings_list: Optional[List[str]] = None,
            err_msg: Optional[str] = None,
            support_summary: Optional[Dict[str, Any]] = None,
        ) -> AlternativeRunRecord:
            lineage = ReproducibilityLineage(
                baseline_config_id=baseline_reg.config_id,
                baseline_config_version=baseline_reg.version,
                baseline_config_hash=baseline_reg.config_hash,
                alternative_config_id=alternative_reg.config_id,
                alternative_config_version=alternative_reg.version,
                alternative_config_hash=alternative_reg.config_hash,
                dataset_id=dataset_ids[0],
                dataset_version="v02r01",
                dataset_sha256=baseline_dataset_sha256,
                is_synthetic=is_synthetic_run,
                transformation_id=tx_id,
                transformation_version=TRANSFORMATION_ENGINE_VERSION,
                transformation_hash=tx_hash,
                input_data_sha256=baseline_dataset_sha256,
                output_data_sha256=out_data_sha,
                analysis_version=analysis_lock.analysis_version,
                model_specification=analysis_lock.model_specification,
                uncertainty_method=analysis_lock.uncertainty_method,
                statistical_parameters=analysis_lock.statistical_parameters,
                global_seed=int(global_seed),
                derived_rep_seed=derive_deterministic_seed(global_seed, rep_id),
                derived_paired_seed=paired_seed,
                sampling_seed=alt_cfg.representation.sampling.sampling_seed,
            ).finalize_hash()

            return AlternativeRunRecord(
                run_id=f"run_{uuid.uuid4().hex[:12]}",
                investigation_id=investigation_id,
                rep_id=rep_id,
                role="alternative",
                config_id=alternative_reg.config_id,
                config_version=alternative_reg.version,
                config_hash=alternative_reg.config_hash,
                parent_config_id=baseline_reg.config_id,
                changed_dimensions=changed_dims,
                transformation_id=tx_id,
                transformation_hash=tx_hash,
                outcome_status=outcome,
                stability_status=stability_status,
                finding_direction=direction,
                effect_estimate=_opt_finite(effect_est),
                delta_trend=_opt_finite(delta_trend),
                uncertainty_se=_opt_finite(unc_se),
                paired_se=_opt_finite(paired_se),
                effective_se=_opt_finite(effective_se),
                independent_se_diff=_opt_finite(independent_se_diff),
                se_method=se_method,
                paired_ci_90=paired_ci_90_vals,
                paired_ci_95=paired_ci_95_vals,
                tost_p_value=_opt_finite(tost_p),
                sample_size=sample_sz,
                paired_support_summary=support_summary,
                attempt_count=attempt_count,
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                worker_id=worker_id,
                validation_outcome=val_outcome_str,
                warnings=warnings_list or [],
                error_message=err_msg,
                lineage=lineage,
                started_at_utc=started_at,
                completed_at_utc=_utc_now(),
            )

        try:
            verify_analysis_procedure_locked(analysis_lock, analysis_spec)
            if cancel_event is not None and cancel_event.is_set():
                return (
                    _make_record(
                        InvestigationRunOutcome.ANALYSIS_FAILURE,
                        err_msg=f"Cancelled prior to executing {rep_id}.",
                    ),
                    None,
                )

            if inject_failure_fn is not None:
                inject_failure_fn(alternative_reg.config_id, attempt_count)

            # 1. Scientific validity & unsupported checks BEFORE execution
            val_res = self.validator.validate(alt_cfg, baseline=base_cfg, context=context)
            if not val_res.is_executable:
                outcome = (
                    InvestigationRunOutcome.UNSUPPORTED_ANALYSIS
                    if val_res.overall_outcome == ValidationOutcome.UNSUPPORTED
                    else InvestigationRunOutcome.INVALID_CONFIGURATION
                )
                return (
                    _make_record(
                        outcome,
                        val_outcome_str=val_res.overall_outcome.value,
                        err_msg=val_res.primary_reason,
                    ),
                    None,
                )

            # Explicitly forbid depth inference on satellite OISST or heterogeneous cross-sensor TOST
            if alt_cfg.representation.depth.depth_scope != DepthScope.SATELLITE_SURFACE:
                return (
                    _make_record(
                        InvestigationRunOutcome.UNSUPPORTED_ANALYSIS,
                        val_outcome_str="UNSUPPORTED",
                        err_msg="Subsurface depth-resolved stability TOST on gridded NOAA OISST is unsupported.",
                    ),
                    None,
                )

            # 2. Resource / workload cap guard
            wl = estimate_configuration_workload(alt_cfg)
            if wl["effective_cell_timesteps"] > int(max_cell_timesteps):
                return (
                    _make_record(
                        InvestigationRunOutcome.INVALID_CONFIGURATION,
                        val_outcome_str=val_res.overall_outcome.value,
                        err_msg=(
                            f"Workload limit exceeded for {rep_id}: {wl['effective_cell_timesteps']} > "
                            f"{max_cell_timesteps} cell-timesteps."
                        ),
                    ),
                    None,
                )

            # 3. Apply registered transformation on isolated dataset copy
            tx_exec = materialize_gridded_configuration(
                baseline_ds.copy(deep=True),
                base_cfg,
                alt_cfg,
                validator=self.validator,
                context=context,
            )
            if tx_exec.dataset is None:
                return (
                    _make_record(
                        InvestigationRunOutcome.ANALYSIS_FAILURE,
                        val_outcome_str=val_res.overall_outcome.value,
                        err_msg="Transformation yielded no gridded dataset.",
                    ),
                    None,
                )

            if self.transformation_registry is not None:
                self.transformation_registry.record(tx_exec.provenance, tenant_id=tenant_id)

            alt_ds = tx_exec.dataset
            tx_id = tx_exec.provenance.transformation_id
            tx_hash = tx_exec.provenance.canonical_sha256
            out_data_sha = tx_exec.provenance.output_coverage.data_sha256

            # 4. Run exact locked analysis pipeline
            tm = alt_cfg.representation.temporal
            (
                alt_regional_da,
                _,
                alt_summary,
                alt_trend_res,
                alt_hac,
                alt_boot,
                _,
                sci_val,
                warnings_list,
            ) = _analyze_gridded_dataset(
                alt_ds,
                rep_id=rep_id,
                temporal_resolution=tm.aggregation,
                analysis_spec=analysis_spec,
                global_seed=global_seed,
                is_synthetic_run=is_synthetic_run,
            )

            if getattr(analysis_spec, "enforce_scientific_validity", True) and not sci_val.get("is_valid", False):
                return (
                    _make_record(
                        InvestigationRunOutcome.INSUFFICIENT_OBSERVATIONS,
                        tx_id=tx_id,
                        tx_hash=tx_hash,
                        out_data_sha=out_data_sha,
                        sample_sz=int(alt_summary.n_timesteps),
                        val_outcome_str=val_res.overall_outcome.value,
                        warnings_list=warnings_list,
                        err_msg="; ".join(sci_val.get("failure_reasons", [])),
                    ),
                    None,
                )

            # 5. Paired trend inference & TOST classification (unchanged approved methodology)
            comp_id = f"REP_0_vs_{rep_id}"
            paired_seed = derive_deterministic_seed(global_seed, comp_id)
            paired_inf = compute_paired_trend_inference(
                series_baseline=baseline_regional_da.values,
                timestamps_baseline=pd.to_datetime(baseline_regional_da["time"].values),
                series_alternative=alt_regional_da.values,
                timestamps_alternative=pd.to_datetime(alt_regional_da["time"].values),
                baseline_id="REP_0",
                alternative_id=rep_id,
                n_replications=analysis_spec.bootstrap_replications,
                random_seed=paired_seed,
                min_observations=analysis_spec.min_observations,
                model_specification=getattr(analysis_spec, "model_specification", "model_a"),
            )

            times_b = pd.to_datetime(baseline_regional_da["time"].values)
            times_a = pd.to_datetime(alt_regional_da["time"].values)
            ov_start = max(times_b[0], times_a[0])
            ov_end = min(times_b[-1], times_a[-1])
            overlap_days = (ov_end - ov_start).days + 1 if ov_end >= ov_start else 0

            base_ev = base_cfg.to_legacy_evidence_configuration()
            alt_ev = alt_cfg.to_legacy_evidence_configuration(
                representation_id=rep_id,
                representation_name=alt_cfg.name,
            )
            changed_str = "+".join(changed_dims) if changed_dims else "representation"
            # Method B / TOST label: preserve canonical dimension identity.
            # A multi-dimension comparison is labelled explicitly and never
            # masquerades as a single resolution axis.
            single_dim = single_dimension_or_none(changed_dims)
            if single_dim is RepresentationDimension.TEMPORAL_RESOLUTION:
                tost_dim = single_dim.value
                tx_name = "aggregate_temporal_resolution"
            elif single_dim is RepresentationDimension.SPATIAL_RESOLUTION:
                tost_dim = single_dim.value
                tx_name = "coarsen_spatial_representation"
            elif single_dim is not None:
                tost_dim = single_dim.value
                tx_name = "materialize_gridded_configuration"
            elif changed_dims == ["representation"]:
                tost_dim = "representation"
                tx_name = "materialize_gridded_configuration"
            else:
                tost_dim = changed_str
                tx_name = "multi_dimension_representation_change"

            stability_res = classify_finding_stability(
                paired_result=paired_inf,
                prot_threshold=analysis_spec.prot_threshold,
                base_evidence_cfg=base_ev,
                alt_evidence_cfg=alt_ev,
                changed_dimension=tost_dim,
                calendar_overlap_days=overlap_days,
                lineage_provenance={
                    "parent_representation_id": "REP_0",
                    "transformation": tx_name,
                    "changed_dimension": changed_str,
                    "is_deterministic": True,
                },
                is_lineage_verified=True,
            )

            alt_trend = (
                float(alt_trend_res.regional_trend)
                if np.isfinite(alt_trend_res.regional_trend)
                else float(alt_hac.trend)
            )
            direction = _direction_label(alt_trend)

            eff_se = (
                float(stability_res.tost_result.se)
                if getattr(stability_res, "tost_result", None) is not None
                else None
            )
            ind_se_diff = (
                float(paired_inf.independent_se_diff)
                if getattr(paired_inf, "independent_se_diff", None) is not None
                else None
            )
            sel_se_method = getattr(stability_res, "uncertainty_method_selected", None)
            support_summary = _investigation_support_summary(
                base_cfg, alt_cfg, times_b, times_a, paired_inf.effective_paired_sample_size, sel_se_method
            )
            ci90_pair = getattr(stability_res, "paired_ci_90", None)
            ci95_pair = getattr(stability_res, "paired_ci_95", None)
            ci90_vals = (
                [float(ci90_pair[0]), float(ci90_pair[1])]
                if ci90_pair and len(ci90_pair) == 2
                and math.isfinite(float(ci90_pair[0])) and math.isfinite(float(ci90_pair[1]))
                else None
            )
            ci95_vals = (
                [float(ci95_pair[0]), float(ci95_pair[1])]
                if ci95_pair and len(ci95_pair) == 2
                and math.isfinite(float(ci95_pair[0])) and math.isfinite(float(ci95_pair[1]))
                else None
            )

            if stability_res.status == StabilityStatus.INVALID:
                return (
                    _make_record(
                        InvestigationRunOutcome.ANALYSIS_FAILURE,
                        stability_status=stability_res.status.value,
                        direction=direction,
                        effect_est=alt_trend,
                        delta_trend=float(stability_res.delta_trend),
                        unc_se=float(alt_boot.trend_boot_se),
                        paired_se=float(paired_inf.paired_se),
                        effective_se=eff_se,
                        independent_se_diff=ind_se_diff,
                        se_method=sel_se_method,
                        paired_ci_90_vals=ci90_vals,
                        paired_ci_95_vals=ci95_vals,
                        tost_p=float(stability_res.tost_p_value),
                        sample_sz=int(alt_summary.n_timesteps),
                        tx_id=tx_id,
                        tx_hash=tx_hash,
                        out_data_sha=out_data_sha,
                        paired_seed=paired_seed,
                        val_outcome_str=val_res.overall_outcome.value,
                        warnings_list=warnings_list,
                        err_msg=stability_res.justification,
                        support_summary=support_summary,
                    ),
                    None,
                )

            outcome = (
                InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE
                if stability_res.status == StabilityStatus.INCONCLUSIVE
                else InvestigationRunOutcome.SUCCESS
            )

            return (
                _make_record(
                    outcome,
                    stability_status=stability_res.status.value,
                    direction=direction,
                    effect_est=alt_trend,
                    delta_trend=float(stability_res.delta_trend),
                    unc_se=float(alt_boot.trend_boot_se),
                    paired_se=float(paired_inf.paired_se),
                    effective_se=eff_se,
                    independent_se_diff=ind_se_diff,
                    se_method=sel_se_method,
                    paired_ci_90_vals=ci90_vals,
                    paired_ci_95_vals=ci95_vals,
                    tost_p=float(stability_res.tost_p_value),
                    sample_sz=int(alt_summary.n_timesteps),
                    tx_id=tx_id,
                    tx_hash=tx_hash,
                    out_data_sha=out_data_sha,
                    paired_seed=paired_seed,
                    val_outcome_str=val_res.overall_outcome.value,
                    warnings_list=warnings_list,
                    support_summary=support_summary,
                ),
                stability_res,
            )

        except Exception as exc:
            msg = str(exc)
            if "INSUFFICIENT_OBSERVATIONS" in msg or "Insufficient observations" in msg:
                outcome = InvestigationRunOutcome.INSUFFICIENT_OBSERVATIONS
            elif "DATA_INGESTION_FAILURE" in msg:
                outcome = InvestigationRunOutcome.DATA_INGESTION_FAILURE
            elif "UNSUPPORTED" in msg.upper():
                outcome = InvestigationRunOutcome.UNSUPPORTED_ANALYSIS
            else:
                outcome = InvestigationRunOutcome.ANALYSIS_FAILURE
            logger.warning(f"Alternative run {rep_id} [{alternative_reg.config_id}] failed ({outcome.value}): {msg}")
            return (
                _make_record(outcome, err_msg=msg),
                None,
            )


class InvestigationScheduler:
    """
    Bounded scheduler supporting sequential or thread-isolated parallel execution,
    retry policies, cooperative cancellation, timeout limits, and per-run DB sync.
    """

    def __init__(self, runner: RepeatedAnalysisRunner):
        self.runner = runner

    def execute_alternatives(
        self,
        *,
        investigation_id: str,
        items: List[Tuple[str, RegisteredEvidenceConfig]],
        baseline_reg: RegisteredEvidenceConfig,
        baseline_ds: xr.Dataset,
        baseline_dataset_sha256: str,
        baseline_regional_da: xr.DataArray,
        baseline_maps: xr.Dataset,
        analysis_spec: AnalysisSpecification,
        analysis_lock: AnalysisProcedureLock,
        global_seed: int,
        tenant_id: str,
        policy: SchedulePolicy,
        context: Optional[DatasetCapabilityContext] = None,
        cancel_event: Optional[threading.Event] = None,
        on_run_complete: Optional[Callable[[AlternativeRunRecord], None]] = None,
        inject_failure_fn: Optional[Callable[[str, int], None]] = None,
    ) -> Tuple[List[AlternativeRunRecord], Dict[str, Any], bool]:
        if len(items) > policy.max_runs:
            raise ValueError(
                f"Requested {len(items)} alternative configurations exceeds max_runs limit ({policy.max_runs})."
            )

        t_sched_start = time.perf_counter()
        records_by_idx: Dict[int, AlternativeRunRecord] = {}
        stability_by_rep: Dict[str, Any] = {}
        db_lock = threading.Lock()
        was_cancelled = False

        def _run_with_retry(idx: int, rep_id: str, alt_reg: RegisteredEvidenceConfig) -> Tuple[int, AlternativeRunRecord, Optional[Any]]:
            last_rec: Optional[AlternativeRunRecord] = None
            last_stab: Optional[Any] = None
            for attempt in range(1, policy.max_retries + 2):
                if cancel_event is not None and cancel_event.is_set():
                    break
                if policy.total_timeout_seconds and (time.perf_counter() - t_sched_start) > policy.total_timeout_seconds:
                    break
                rec, stab = self.runner.run_alternative(
                    investigation_id=investigation_id,
                    rep_id=rep_id,
                    baseline_reg=baseline_reg,
                    baseline_ds=baseline_ds,
                    baseline_dataset_sha256=baseline_dataset_sha256,
                    baseline_regional_da=baseline_regional_da,
                    baseline_maps=baseline_maps,
                    alternative_reg=alt_reg,
                    analysis_spec=analysis_spec,
                    analysis_lock=analysis_lock,
                    global_seed=global_seed,
                    tenant_id=tenant_id,
                    context=context,
                    attempt_count=attempt,
                    max_cell_timesteps=policy.max_cell_timesteps,
                    cancel_event=cancel_event,
                    inject_failure_fn=inject_failure_fn,
                )
                last_rec, last_stab = rec, stab
                if rec.outcome_status in NON_RETRYABLE_OUTCOMES:
                    break
            assert last_rec is not None
            if on_run_complete is not None:
                with db_lock:
                    on_run_complete(last_rec)
            return idx, last_rec, last_stab

        if policy.execution_mode == "sequential" or policy.max_workers <= 1 or len(items) <= 1:
            for idx, (rep_id, alt_reg) in enumerate(items):
                if cancel_event is not None and cancel_event.is_set():
                    was_cancelled = True
                    break
                if policy.total_timeout_seconds and (time.perf_counter() - t_sched_start) > policy.total_timeout_seconds:
                    was_cancelled = True
                    break
                _, rec, stab = _run_with_retry(idx, rep_id, alt_reg)
                records_by_idx[idx] = rec
                if stab is not None and rec.outcome_status in (
                    InvestigationRunOutcome.SUCCESS,
                    InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
                ):
                    stability_by_rep[rec.rep_id] = stab
                if (
                    not policy.continue_on_error
                    and rec.outcome_status not in (
                        InvestigationRunOutcome.SUCCESS,
                        InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
                    )
                ):
                    break
        else:
            workers = min(policy.max_workers, len(items))
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="oceanx-inv") as pool:
                pending: Dict[Future[Tuple[int, AlternativeRunRecord, Optional[Any]]], int] = {}
                for idx, (rep_id, alt_reg) in enumerate(items):
                    if cancel_event is not None and cancel_event.is_set():
                        was_cancelled = True
                        break
                    fut = pool.submit(_run_with_retry, idx, rep_id, alt_reg)
                    pending[fut] = idx

                while pending:
                    if cancel_event is not None and cancel_event.is_set():
                        was_cancelled = True
                        for pf in list(pending.keys()):
                            pf.cancel()
                        break
                    done, _ = wait(list(pending.keys()), timeout=0.1, return_when=FIRST_COMPLETED)
                    for fut in done:
                        pending.pop(fut, None)
                        idx, rec, stab = fut.result()
                        records_by_idx[idx] = rec
                        if stab is not None and rec.outcome_status in (
                            InvestigationRunOutcome.SUCCESS,
                            InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
                        ):
                            stability_by_rep[rec.rep_id] = stab
                    if policy.total_timeout_seconds and (time.perf_counter() - t_sched_start) > policy.total_timeout_seconds:
                        was_cancelled = True
                        for pf in list(pending.keys()):
                            pf.cancel()
                        break

        if cancel_event is not None and cancel_event.is_set():
            was_cancelled = True

        ordered_records = [records_by_idx[i] for i in sorted(records_by_idx.keys())]
        return ordered_records, stability_by_rep, was_cancelled


def _build_progress_snapshot(
    total_expected: int,
    runs: List[AlternativeRunRecord],
    *,
    was_cancelled: bool = False,
) -> ScheduleProgressSnapshot:
    alt_runs = [r for r in runs if r.role == "alternative"]
    completed = len(runs)
    succeeded = sum(1 for r in alt_runs if r.outcome_status == InvestigationRunOutcome.SUCCESS)
    inconclusive = sum(1 for r in alt_runs if r.outcome_status == InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE)
    unsupported = sum(1 for r in alt_runs if r.outcome_status == InvestigationRunOutcome.UNSUPPORTED_ANALYSIS)
    insufficient = sum(1 for r in alt_runs if r.outcome_status == InvestigationRunOutcome.INSUFFICIENT_OBSERVATIONS)
    invalid_cfg = sum(1 for r in alt_runs if r.outcome_status == InvestigationRunOutcome.INVALID_CONFIGURATION)
    failed = sum(
        1
        for r in alt_runs
        if r.outcome_status in (InvestigationRunOutcome.ANALYSIS_FAILURE, InvestigationRunOutcome.DATA_INGESTION_FAILURE)
    )
    pending = max(0, total_expected - completed)
    cancelled_cnt = pending if was_cancelled else 0
    if was_cancelled:
        pending = 0
    return ScheduleProgressSnapshot(
        total_runs=total_expected,
        completed_runs=completed,
        succeeded_runs=succeeded,
        inconclusive_runs=inconclusive,
        failed_runs=failed,
        unsupported_runs=unsupported,
        insufficient_obs_runs=insufficient,
        invalid_config_runs=invalid_cfg,
        cancelled_runs=cancelled_cnt,
        pending_runs=pending,
        total_duration_ms=round(sum(float(r.duration_ms) for r in runs), 3),
    )


def _build_metadata_comparison(runs: List[AlternativeRunRecord]) -> List[Dict[str, Any]]:
    return [
        {
            "run_id": r.run_id,
            "rep_id": r.rep_id,
            "role": r.role,
            "config_id": r.config_id,
            "config_version": r.config_version,
            "config_hash": r.config_hash,
            "changed_dimensions": r.changed_dimensions,
            "outcome_status": r.outcome_status.value,
            "stability_status": r.stability_status,
            "effect_estimate": r.effect_estimate,
            "delta_trend": r.delta_trend,
            "uncertainty_se": r.uncertainty_se,
            "paired_se": r.paired_se,
            "tost_p_value": r.tost_p_value,
            "sample_size": r.sample_size,
            "duration_ms": r.duration_ms,
            "attempt_count": r.attempt_count,
            "worker_id": r.worker_id,
            "transformation_id": r.transformation_id,
            "lineage_sha256": r.lineage.lineage_sha256 if r.lineage else None,
            "error_message": r.error_message,
        }
        for r in runs
    ]


#: Uncertainty values every replay must reproduce for an alternative run.
_RUN_NUMERIC_FIELDS = (
    "effect_estimate",
    "delta_trend",
    "uncertainty_se",
    "paired_se",
    "effective_se",
    "independent_se_diff",
    "tost_p_value",
    "sample_size",
)
_RUN_INTERVAL_FIELDS = ("paired_ci_90", "paired_ci_95")
_RUN_LABEL_FIELDS = ("outcome_status", "stability_status", "finding_direction", "se_method")


def _abs_diff(original: Optional[float], replayed: Optional[float]) -> Optional[float]:
    if original is None or replayed is None:
        return None
    return abs(float(original) - float(replayed))


def _compare_baseline_findings(
    check: ParityCheck, original: BaselineFindingRecord, replayed: BaselineFindingRecord
) -> bool:
    ok = check.same("baseline.finding_direction", original.finding_direction, replayed.finding_direction)
    for section in ("effect_estimate", "uncertainty_information"):
        before, after = getattr(original, section), getattr(replayed, section)
        for key in sorted(set(before) | set(after)):
            ok = _compare_value(check, f"baseline.{section}.{key}", before.get(key), after.get(key)) and ok
    return ok


def _compare_value(check: ParityCheck, label: str, original: Any, replayed: Any) -> bool:
    """Compare one baseline entry, which may be a number, an interval, a label or a nested record."""

    def is_number(value: Any) -> bool:
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    if is_number(original) or is_number(replayed):
        if all(v is None or is_number(v) for v in (original, replayed)):
            return check.number(label, original, replayed)
        return check.same(label, original, replayed)
    if isinstance(original, dict) and isinstance(replayed, dict):
        results = [
            _compare_value(check, f"{label}.{k}", original.get(k), replayed.get(k))
            for k in sorted(set(original) | set(replayed))
        ]
        return all(results)
    if isinstance(original, (list, tuple)) and isinstance(replayed, (list, tuple)):
        if not check.same(f"{label}.length", len(original), len(replayed)):
            return False
        results = [_compare_value(check, f"{label}[{i}]", a, b) for i, (a, b) in enumerate(zip(original, replayed))]
        return all(results)
    return check.same(label, original, replayed)


def _compare_alternative_runs(
    check: ParityCheck, original: AlternativeRunRecord, replayed: AlternativeRunRecord
) -> Tuple[bool, bool]:
    """Return (numbers match, labels match) for one alternative configuration."""
    cid = original.config_id
    numbers = [check.number(f"{cid}.{f}", getattr(original, f), getattr(replayed, f)) for f in _RUN_NUMERIC_FIELDS]
    numbers += [check.interval(f"{cid}.{f}", getattr(original, f), getattr(replayed, f)) for f in _RUN_INTERVAL_FIELDS]
    labels = [check.same(f"{cid}.{f}", getattr(original, f), getattr(replayed, f)) for f in _RUN_LABEL_FIELDS]
    # Runs stored before this record existed have nothing to compare.
    if original.paired_support_summary is not None:
        labels.append(
            check.same(
                f"{cid}.paired_support_summary",
                original.paired_support_summary,
                replayed.paired_support_summary,
            )
        )
    return all(numbers), all(labels)


class ControlledInvestigationEngine:
    """
    Persistence-backed orchestrator executing controlled investigations,
    preserving baseline/alternative runs, failures, lineage, resume, and replay.
    """

    def __init__(
        self,
        db: ExperimentDatabase,
        *,
        validator: Optional["ScientificEvidenceValidator"] = None,
        evidence_registry: Optional["EvidenceConfigurationRegistry"] = None,
        transformation_registry: Optional["TransformationRegistry"] = None,
    ):
        if validator is None:
            from oceanx.oceanx_engine.evidence.validator import ScientificEvidenceValidator
            validator = ScientificEvidenceValidator()
        if evidence_registry is None:
            from oceanx.oceanx_engine.evidence.registry import EvidenceConfigurationRegistry
            evidence_registry = EvidenceConfigurationRegistry(db, validator=validator)
        if transformation_registry is None:
            from oceanx.oceanx_engine.representation.generators.registry import TransformationRegistry
            transformation_registry = TransformationRegistry(db)
        self.db = db
        self.validator = validator
        self.evidence_registry = evidence_registry
        self.transformation_registry = transformation_registry
        self.baseline_executor = BaselineInvestigationExecutor(validator=self.validator)
        self.alt_runner = RepeatedAnalysisRunner(
            validator=self.validator,
            transformation_registry=self.transformation_registry,
        )
        self.scheduler = InvestigationScheduler(self.alt_runner)
        self._active_cancels: Dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def register_cancel_event(self, investigation_id: str) -> threading.Event:
        with self._lock:
            ev = self._active_cancels.get(investigation_id)
            if ev is None:
                ev = threading.Event()
                self._active_cancels[investigation_id] = ev
            return ev

    def cancel_investigation(self, investigation_id: str, *, tenant_id: str) -> ControlledInvestigationResult:
        row = self.db.get_controlled_investigation(tenant_id, investigation_id)
        if row is None:
            raise KeyError(f"Controlled investigation '{investigation_id}' not found.")
        with self._lock:
            ev = self._active_cancels.get(investigation_id)
            if ev is not None:
                ev.set()
        if row["status"] in (LifecycleState.QUEUED.value, LifecycleState.RUNNING.value, LifecycleState.CREATED.value):
            self.db.update_controlled_investigation_status(
                tenant_id=tenant_id,
                investigation_id=investigation_id,
                status=LifecycleState.CANCELLING.value,
                error_message="Cancellation requested by user.",
            )
        return self.get_investigation(investigation_id, tenant_id=tenant_id)

    def execute_investigation(
        self,
        *,
        investigation_id: Optional[str] = None,
        name: str,
        baseline_config_id: str,
        alternative_config_ids: List[str],
        baseline_ds: Optional[xr.Dataset],
        analysis_spec: Optional[AnalysisSpecification] = None,
        schedule_policy: Optional[SchedulePolicy] = None,
        global_seed: int = 42,
        tenant_id: str = "default_tenant",
        is_synthetic: bool = False,
        context: Optional[DatasetCapabilityContext] = None,
        cancel_event: Optional[threading.Event] = None,
        inject_failure_fn: Optional[Callable[[str, int], None]] = None,
        skip_config_ids: Optional[set[str]] = None,
        prior_runs: Optional[List[AlternativeRunRecord]] = None,
    ) -> ControlledInvestigationResult:
        inv_id = investigation_id or f"inv_{uuid.uuid4().hex[:12]}"
        spec = analysis_spec or AnalysisSpecification()
        policy = schedule_policy or SchedulePolicy()
        lock = build_analysis_procedure_lock(spec)
        created_at = _utc_now()
        started_at = _utc_now()
        t0 = time.perf_counter()

        ev = cancel_event or self.register_cancel_event(inv_id)
        baseline_reg = self.evidence_registry.get_configuration(baseline_config_id, tenant_id=tenant_id)
        if baseline_reg is None:
            raise KeyError(f"Baseline EvidenceConfigSpec '{baseline_config_id}' not found.")

        alt_regs: List[RegisteredEvidenceConfig] = []
        for aid in alternative_config_ids:
            reg = self.evidence_registry.get_configuration(aid, tenant_id=tenant_id)
            if reg is None:
                raise KeyError(f"Alternative EvidenceConfigSpec '{aid}' not found.")
            alt_regs.append(reg)

        total_expected = 1 + len(alt_regs)
        init_progress = ScheduleProgressSnapshot(total_runs=total_expected, pending_runs=total_expected)
        init_res = ControlledInvestigationResult(
            investigation_id=inv_id,
            name=name,
            research_question=baseline_reg.config.research_question or "",
            tenant_id=tenant_id,
            status=LifecycleState.RUNNING.value,
            execution_mode=policy.execution_mode,
            baseline_config_id=baseline_reg.config_id,
            alternative_config_ids=list(alternative_config_ids),
            schedule_policy=policy,
            progress=init_progress,
            analysis_lock=lock,
            baseline_finding=None,
            runs=[],
            overall_stability="UNAVAILABLE",
            rsi_score=None,
            execution_metadata_comparison=[],
            is_synthetic=is_synthetic,
            global_seed=int(global_seed),
            created_at_utc=created_at,
            started_at_utc=started_at,
        )
        self.db.save_controlled_investigation(init_res, baseline_config_id=baseline_reg.config_id, baseline_config_hash=baseline_reg.config_hash)

        runs: List[AlternativeRunRecord] = list(prior_runs or [])
        baseline_finding: Optional[BaselineFindingRecord] = None

        try:
            baseline_finding, base_run, clean_base_ds, base_da, base_maps, base_ds_sha = self.baseline_executor.execute(
                investigation_id=inv_id,
                baseline_reg=baseline_reg,
                baseline_ds=baseline_ds,
                analysis_spec=spec,
                analysis_lock=lock,
                global_seed=global_seed,
                context=context,
            )
            if not any(r.role == "baseline" and r.outcome_status == InvestigationRunOutcome.SUCCESS for r in runs):
                runs.append(base_run)
                self.db.save_controlled_investigation_run(base_run, tenant_id=tenant_id)
        except Exception as exc:
            err_msg = str(exc)
            outcome = (
                InvestigationRunOutcome.DATA_INGESTION_FAILURE
                if "DATA_INGESTION_FAILURE" in err_msg
                else InvestigationRunOutcome.INSUFFICIENT_OBSERVATIONS
                if "INSUFFICIENT_OBSERVATIONS" in err_msg
                else InvestigationRunOutcome.UNSUPPORTED_ANALYSIS
                if "UNSUPPORTED" in err_msg
                else InvestigationRunOutcome.INVALID_CONFIGURATION
                if "INVALID_CONFIGURATION" in err_msg
                else InvestigationRunOutcome.ANALYSIS_FAILURE
            )
            failed_base = AlternativeRunRecord(
                run_id=f"run_{uuid.uuid4().hex[:12]}",
                investigation_id=inv_id,
                rep_id="REP_0",
                role="baseline",
                config_id=baseline_reg.config_id,
                config_version=baseline_reg.version,
                config_hash=baseline_reg.config_hash,
                parent_config_id=baseline_reg.config_id,
                changed_dimensions=[],
                outcome_status=outcome,
                stability_status=None,
                attempt_count=1,
                duration_ms=round((time.perf_counter() - t0) * 1000.0, 3),
                worker_id=threading.current_thread().name,
                error_message=err_msg,
                started_at_utc=started_at,
                completed_at_utc=_utc_now(),
            )
            runs.append(failed_base)
            self.db.save_controlled_investigation_run(failed_base, tenant_id=tenant_id)
            fail_res = ControlledInvestigationResult(
                investigation_id=inv_id,
                name=name,
                research_question=baseline_reg.config.research_question or "",
                tenant_id=tenant_id,
                status=LifecycleState.FAILED.value,
                execution_mode=policy.execution_mode,
                baseline_config_id=baseline_reg.config_id,
                alternative_config_ids=list(alternative_config_ids),
                schedule_policy=policy,
                progress=_build_progress_snapshot(total_expected, runs),
                analysis_lock=lock,
                baseline_finding=None,
                runs=runs,
                overall_stability="UNAVAILABLE",
                rsi_score=None,
                execution_metadata_comparison=_build_metadata_comparison(runs),
                error_message=f"Baseline execution failed ({outcome.value}): {err_msg}",
                is_synthetic=is_synthetic,
                global_seed=int(global_seed),
                created_at_utc=created_at,
                started_at_utc=started_at,
                completed_at_utc=_utc_now(),
                duration_seconds=round(time.perf_counter() - t0, 4),
            )
            self.db.save_controlled_investigation(fail_res, baseline_config_id=baseline_reg.config_id, baseline_config_hash=baseline_reg.config_hash)
            return fail_res

        def _persist_run(rec: AlternativeRunRecord) -> None:
            self.db.save_controlled_investigation_run(rec, tenant_id=tenant_id)

        pending_items: List[Tuple[str, RegisteredEvidenceConfig]] = []
        skip_set = skip_config_ids or set()
        for idx, alt_reg in enumerate(alt_regs, start=1):
            if alt_reg.config_id in skip_set:
                continue
            pending_items.append((f"REP_ALT_{idx}", alt_reg))

        try:
            new_alt_runs, stability_by_rep, was_cancelled = self.scheduler.execute_alternatives(
                investigation_id=inv_id,
                items=pending_items,
                baseline_reg=baseline_reg,
                baseline_ds=clean_base_ds,
                baseline_dataset_sha256=base_ds_sha,
                baseline_regional_da=base_da,
                baseline_maps=base_maps,
                analysis_spec=spec,
                analysis_lock=lock,
                global_seed=global_seed,
                tenant_id=tenant_id,
                policy=policy,
                context=context,
                cancel_event=ev,
                on_run_complete=_persist_run,
                inject_failure_fn=inject_failure_fn,
            )
        except Exception as sched_exc:
            new_alt_runs = []
            stability_by_rep = {}
            was_cancelled = False
            runs.append(
                AlternativeRunRecord(
                    run_id=f"run_{uuid.uuid4().hex[:12]}",
                    investigation_id=inv_id,
                    rep_id="SCHEDULER",
                    role="alternative",
                    config_id=baseline_reg.config_id,
                    config_version=baseline_reg.version,
                    config_hash=baseline_reg.config_hash,
                    outcome_status=InvestigationRunOutcome.INVALID_CONFIGURATION,
                    error_message=str(sched_exc),
                    started_at_utc=started_at,
                    completed_at_utc=_utc_now(),
                )
            )

        runs.extend(new_alt_runs)
        alt_runs = [r for r in runs if r.role == "alternative"]
        progress = _build_progress_snapshot(total_expected, runs, was_cancelled=was_cancelled)

        rsi_score, term_status, overall_stab, err_summary = self._summarize_alternatives(
            alt_runs=alt_runs,
            stability_by_rep=stability_by_rep,
            n_alt_expected=len(alt_regs),
            was_cancelled=was_cancelled,
            spec=spec,
        )

        inv_lineage_hash = compute_canonical_sha256(
            {
                "investigation_id": inv_id,
                "baseline_finding_hash": baseline_finding.canonical_sha256,
                "analysis_lock_sha256": lock.lock_sha256,
                "run_lineage_hashes": [r.lineage.lineage_sha256 if r.lineage else None for r in runs],
                "global_seed": int(global_seed),
            }
        )

        final_res = ControlledInvestigationResult(
            investigation_id=inv_id,
            name=name,
            research_question=baseline_reg.config.research_question or "",
            tenant_id=tenant_id,
            status=term_status,
            execution_mode=policy.execution_mode,
            baseline_config_id=baseline_reg.config_id,
            alternative_config_ids=list(alternative_config_ids),
            schedule_policy=policy,
            progress=progress,
            analysis_lock=lock,
            baseline_finding=baseline_finding,
            runs=runs,
            overall_stability=overall_stab,
            rsi_score=rsi_score,
            execution_metadata_comparison=_build_metadata_comparison(runs),
            lineage_sha256=inv_lineage_hash,
            error_message=err_summary,
            is_synthetic=is_synthetic,
            global_seed=int(global_seed),
            start_date=getattr(getattr(getattr(baseline_reg.config, "representation", None), "temporal", None), "start_date", None),
            end_date=getattr(getattr(getattr(baseline_reg.config, "representation", None), "temporal", None), "end_date", None),
            created_at_utc=created_at,
            started_at_utc=started_at,
            completed_at_utc=_utc_now(),
            duration_seconds=round(time.perf_counter() - t0, 4),
        )
        self.db.save_controlled_investigation(
            final_res,
            baseline_config_id=baseline_reg.config_id,
            baseline_config_hash=baseline_reg.config_hash,
        )
        with self._lock:
            self._active_cancels.pop(inv_id, None)
        return final_res

    @staticmethod
    def _summarize_alternatives(
        *,
        alt_runs: List[AlternativeRunRecord],
        stability_by_rep: Dict[str, Any],
        n_alt_expected: int,
        was_cancelled: bool,
        spec: AnalysisSpecification,
    ) -> Tuple[Optional[float], str, str, Optional[str]]:
        """Derive RSI, terminal status, overall stability and error text from alternative runs.

        Shared by execution and replay so that a replay recomputes these values
        instead of trusting the stored ones.
        """
        # Compute overall stability & RSI strictly without masking failures (Phase 5)
        n_alt_failed_or_blocked = sum(
            1
            for r in alt_runs
            if r.outcome_status not in (
                InvestigationRunOutcome.SUCCESS,
                InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
            )
        )
        n_alt_valid_eval = sum(
            1
            for r in alt_runs
            if r.outcome_status in (
                InvestigationRunOutcome.SUCCESS,
                InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
            )
        )
        n_alt_unsupported = sum(
            1
            for r in alt_runs
            if r.outcome_status == InvestigationRunOutcome.UNSUPPORTED_ANALYSIS
        )

        rsi_score: Optional[float] = None
        for r in alt_runs:
            if (
                r.rep_id not in stability_by_rep
                and r.outcome_status in (InvestigationRunOutcome.SUCCESS, InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE)
                and r.stability_status
                and r.delta_trend is not None
                and r.tost_p_value is not None
            ):
                from oceanx.oceanx_engine.analysis.contracts import StabilityClassificationResult
                ci90 = (
                    (float(r.paired_ci_90[0]), float(r.paired_ci_90[1]))
                    if r.paired_ci_90 and len(r.paired_ci_90) == 2
                    else (0.0, 0.0)
                )
                ci95 = (
                    (float(r.paired_ci_95[0]), float(r.paired_ci_95[1]))
                    if r.paired_ci_95 and len(r.paired_ci_95) == 2
                    else ci90
                )
                stability_by_rep[r.rep_id] = StabilityClassificationResult(
                    baseline_id="REP_0",
                    alternative_id=r.rep_id,
                    delta_trend=float(r.delta_trend),
                    prot_threshold=spec.prot_threshold,
                    status=StabilityStatus(r.stability_status),
                    paired_ci_90=ci90,
                    paired_ci_95=ci95,
                    tost_p_value=float(r.tost_p_value),
                    is_directional_reversal=(r.stability_status == StabilityStatus.DIRECTIONAL_REVERSAL.value),
                    uncertainty_method_selected=r.se_method,
                    justification=f"Rehydrated prior run {r.rep_id}",
                )
        if stability_by_rep:
            dim_by_rep: Dict[str, str] = {}
            for r in alt_runs:
                if r.rep_id not in stability_by_rep:
                    continue
                # Canonical single-dimension identity only. A multi-dimension or
                # legacy-ambiguous record is marked unresolved rather than being
                # folded into a resolution sub-index.
                single = single_dimension_or_none(r.changed_dimensions)
                dim_by_rep[r.rep_id] = (
                    single.value if single is not None else UNRESOLVED_DIMENSION
                )
            rsi_res = compute_rsi(
                stability_by_rep,
                prot_threshold=spec.prot_threshold,
                # UNSUPPORTED alternatives are excluded from RSI evidence,
                # including the coverage denominator.
                total_expected_reps=max(1, n_alt_expected - n_alt_unsupported),
                dimension_by_rep=dim_by_rep,
            )
            rsi_score = float(rsi_res.rsi_final)

        if was_cancelled:
            term_status = LifecycleState.CANCELLED.value
            overall_stab = "UNAVAILABLE"
            err_summary = "Controlled investigation cancelled cleanly upon request; partial run results preserved."
        elif n_alt_expected > 0 and n_alt_unsupported == n_alt_expected:
            term_status = LifecycleState.COMPLETED.value
            overall_stab = "UNSUPPORTED"
            err_summary = (
                "All alternative configurations were scientifically UNSUPPORTED; no stability or "
                "instability evidence was produced. See per-run diagnostics for the unsupported reason."
            )
        elif n_alt_expected > 0 and n_alt_valid_eval == 0:
            term_status = LifecycleState.FAILED.value
            overall_stab = "UNAVAILABLE"
            err_summary = "; ".join(r.error_message for r in alt_runs if r.error_message) or "All alternative runs failed."
        elif n_alt_failed_or_blocked > 0 or len(alt_runs) < n_alt_expected:
            term_status = LifecycleState.PARTIAL_FAILURE.value
            # Phase 5: partial/failed experiment must NEVER silently become STABLE or UNSTABLE
            overall_stab = "UNAVAILABLE"
            err_summary = "; ".join(
                f"{r.rep_id} [{r.outcome_status.value}]: {r.error_message}"
                for r in alt_runs
                if r.outcome_status not in (InvestigationRunOutcome.SUCCESS, InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE)
            )
        else:
            term_status = LifecycleState.COMPLETED.value
            err_summary = None
            stabs = [r.stability_status for r in alt_runs if r.stability_status]
            if any(s == StabilityStatus.DIRECTIONAL_REVERSAL.value for s in stabs):
                overall_stab = "DIRECTIONAL_REVERSAL"
            elif stabs and all(s == StabilityStatus.STABLE.value for s in stabs):
                overall_stab = "STABLE"
            elif any(s == StabilityStatus.UNSTABLE.value for s in stabs):
                overall_stab = "UNSTABLE"
            elif any(s == StabilityStatus.INCONCLUSIVE.value for s in stabs):
                overall_stab = "INCONCLUSIVE"
            else:
                overall_stab = "UNAVAILABLE"
        return rsi_score, term_status, overall_stab, err_summary

    def get_investigation(self, investigation_id: str, *, tenant_id: str) -> ControlledInvestigationResult:
        row = self.db.get_controlled_investigation(tenant_id, investigation_id)
        if row is None:
            raise KeyError(f"Controlled investigation '{investigation_id}' not found.")
        return ControlledInvestigationResult.model_validate_json(row["result_json"])

    def list_investigations(self, *, tenant_id: str, limit: int = 50) -> List[ControlledInvestigationResult]:
        rows = self.db.list_controlled_investigations(tenant_id, limit=limit)
        return [ControlledInvestigationResult.model_validate_json(r["result_json"]) for r in rows]

    def resume_investigation(
        self,
        investigation_id: str,
        *,
        baseline_ds: xr.Dataset,
        tenant_id: str = "default_tenant",
        context: Optional[DatasetCapabilityContext] = None,
    ) -> ControlledInvestigationResult:
        """
        Resume an eligible CANCELLED, FAILED, or PARTIAL_FAILURE investigation while preserving
        and reusing already completed successful runs.
        """
        prior = self.get_investigation(investigation_id, tenant_id=tenant_id)
        if prior.status == LifecycleState.COMPLETED.value:
            raise ValueError(f"Investigation '{investigation_id}' is already COMPLETED.")
        if prior.status == LifecycleState.RUNNING.value:
            raise ValueError(f"Investigation '{investigation_id}' is currently RUNNING.")
        base_cfg_id = prior.baseline_config_id or (
            prior.baseline_finding.evidence_configuration["config_id"] if prior.baseline_finding else None
        )
        if not base_cfg_id:
            raise ValueError(f"Investigation '{investigation_id}' has no baseline configuration metadata to resume from.")

        spec = AnalysisSpecification(**prior.analysis_lock.statistical_parameters)
        completed_success_runs = [
            r
            for r in prior.runs
            if r.outcome_status in (InvestigationRunOutcome.SUCCESS, InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE)
        ]
        skip_ids = {r.config_id for r in completed_success_runs if r.role == "alternative"}
        alt_ids = list(prior.alternative_config_ids) or [r.config_id for r in prior.runs if r.role == "alternative"]

        return self.execute_investigation(
            investigation_id=prior.investigation_id,
            name=prior.name,
            baseline_config_id=base_cfg_id,
            alternative_config_ids=alt_ids,
            baseline_ds=baseline_ds,
            analysis_spec=spec,
            schedule_policy=prior.schedule_policy,
            global_seed=prior.global_seed,
            tenant_id=tenant_id,
            is_synthetic=prior.is_synthetic,
            context=context,
            skip_config_ids=skip_ids,
            prior_runs=completed_success_runs,
        )

    def list_investigation_replays(
        self,
        investigation_id: str,
        *,
        tenant_id: str = "default_tenant",
    ) -> List[InvestigationReplayVerification]:
        """Return persisted replay verification history for an investigation."""
        orig = self.get_investigation(investigation_id, tenant_id=tenant_id)
        return list(orig.replay_history or [])

    def replay_investigation(
        self,
        investigation_id: str,
        *,
        baseline_ds: Optional[xr.Dataset],
        tenant_id: str = "default_tenant",
        context: Optional[DatasetCapabilityContext] = None,
        tolerance: float = 1e-12,
        compatible_tolerance: float = 1e-6,
        idempotency_key: Optional[str] = None,
        replay_id: Optional[str] = None,
    ) -> InvestigationReplayVerification:
        """
        Re-execute a stored controlled investigation in a fresh ephemeral namespace,
        classify exact replay, compatible replay, mismatch, or unavailable inputs,
        and transactionally persist the replay outcome without altering original results.
        """
        orig = self.get_investigation(investigation_id, tenant_id=tenant_id)
        if idempotency_key:
            for existing in orig.replay_history:
                if existing.idempotency_key == idempotency_key:
                    return existing
        if replay_id:
            for existing in orig.replay_history:
                if existing.replay_id == replay_id:
                    return existing

        rep_id = replay_id or f"creplay_{orig.investigation_id}_{uuid.uuid4().hex[:8]}"

        def _persist_and_return(ver: InvestigationReplayVerification) -> InvestigationReplayVerification:
            saved = self.db.save_controlled_investigation_replay(
                tenant_id=tenant_id,
                investigation_id=orig.investigation_id,
                replay_verification=ver,
            )
            return InvestigationReplayVerification.model_validate(saved)

        if orig.baseline_finding is None:
            return _persist_and_return(
                InvestigationReplayVerification(
                    replay_id=rep_id,
                    idempotency_key=idempotency_key,
                    investigation_id=orig.investigation_id,
                    replay_verified=False,
                    replay_tier="UNAVAILABLE",
                    baseline_parity_verified=False,
                    run_parity_verified=False,
                    classification_parity_verified=False,
                    lineage_hash_verified=False,
                    max_abs_diff=0.0,
                    unavailability_reason="Original baseline finding record is missing; cannot reconstruct investigation.",
                    verified_at_utc=_utc_now(),
                )
            )
        if baseline_ds is None:
            return _persist_and_return(
                InvestigationReplayVerification(
                    replay_id=rep_id,
                    idempotency_key=idempotency_key,
                    investigation_id=orig.investigation_id,
                    replay_verified=False,
                    replay_tier="UNAVAILABLE",
                    baseline_parity_verified=False,
                    run_parity_verified=False,
                    classification_parity_verified=False,
                    lineage_hash_verified=False,
                    max_abs_diff=0.0,
                    unavailability_reason="Required baseline oceanographic dataset is unavailable locally for replay.",
                    verified_at_utc=_utc_now(),
                )
            )

        base_cfg_id = orig.baseline_config_id or orig.baseline_finding.evidence_configuration["config_id"]
        alt_ids = list(orig.alternative_config_ids) or [r.config_id for r in orig.runs if r.role == "alternative"]
        spec = AnalysisSpecification(**orig.analysis_lock.statistical_parameters)

        baseline_reg = self.evidence_registry.get_configuration(base_cfg_id, tenant_id=tenant_id)
        if baseline_reg is None:
            return _persist_and_return(
                InvestigationReplayVerification(
                    replay_id=rep_id,
                    idempotency_key=idempotency_key,
                    investigation_id=orig.investigation_id,
                    replay_verified=False,
                    replay_tier="UNAVAILABLE",
                    baseline_parity_verified=False,
                    run_parity_verified=False,
                    classification_parity_verified=False,
                    lineage_hash_verified=False,
                    max_abs_diff=0.0,
                    unavailability_reason=f"Baseline configuration '{base_cfg_id}' no longer exists in registry.",
                    verified_at_utc=_utc_now(),
                )
            )
        alt_regs = []
        for aid in alt_ids:
            reg = self.evidence_registry.get_configuration(aid, tenant_id=tenant_id)
            if reg is None:
                return _persist_and_return(
                    InvestigationReplayVerification(
                        replay_id=rep_id,
                        idempotency_key=idempotency_key,
                        investigation_id=orig.investigation_id,
                        replay_verified=False,
                        replay_tier="UNAVAILABLE",
                        baseline_parity_verified=False,
                        run_parity_verified=False,
                        classification_parity_verified=False,
                        lineage_hash_verified=False,
                        max_abs_diff=0.0,
                        unavailability_reason=f"Alternative configuration '{aid}' unavailable in registry.",
                        verified_at_utc=_utc_now(),
                    )
                )
            alt_regs.append(reg)

        exec_replay_ns = f"replay_{orig.investigation_id}_{uuid.uuid4().hex[:6]}"
        try:
            re_base_finding, _, clean_base_ds, base_da, base_maps, base_ds_sha = self.baseline_executor.execute(
                investigation_id=exec_replay_ns,
                baseline_reg=baseline_reg,
                baseline_ds=baseline_ds,
                analysis_spec=spec,
                analysis_lock=orig.analysis_lock,
                global_seed=orig.global_seed,
                context=context,
            )

            check = ParityCheck(tolerance)
            base_ok = _compare_baseline_findings(check, orig.baseline_finding, re_base_finding)

            re_alt_runs, re_stability_by_rep, _ = self.scheduler.execute_alternatives(
                investigation_id=exec_replay_ns,
                items=[(f"REP_ALT_{i}", reg) for i, reg in enumerate(alt_regs, start=1)],
                baseline_reg=baseline_reg,
                baseline_ds=clean_base_ds,
                baseline_dataset_sha256=base_ds_sha,
                baseline_regional_da=base_da,
                baseline_maps=base_maps,
                analysis_spec=spec,
                analysis_lock=orig.analysis_lock,
                global_seed=orig.global_seed,
                tenant_id=tenant_id,
                policy=orig.schedule_policy.model_copy(update={"execution_mode": "sequential"}),
                context=context,
            )
        except Exception as exc:
            logger.warning(f"Controlled investigation replay execution error for {orig.investigation_id}: {exc}")
            return _persist_and_return(
                InvestigationReplayVerification(
                    replay_id=rep_id,
                    idempotency_key=idempotency_key,
                    investigation_id=orig.investigation_id,
                    replay_verified=False,
                    replay_tier="UNAVAILABLE",
                    baseline_parity_verified=False,
                    run_parity_verified=False,
                    classification_parity_verified=False,
                    lineage_hash_verified=False,
                    max_abs_diff=0.0,
                    unavailability_reason=f"Replay execution failed: {exc}",
                    details={"error": str(exc)},
                    verified_at_utc=_utc_now(),
                )
            )

        orig_by_cfg = {r.config_id: r for r in orig.runs if r.role == "alternative"}
        re_by_cfg = {r.config_id: r for r in re_alt_runs}
        run_parity = check.same("alternative_configs", sorted(orig_by_cfg), sorted(re_by_cfg))
        cls_parity = True
        lineage_ok = check.same(
            "analysis_lock", orig.analysis_lock.lock_sha256, build_analysis_procedure_lock(spec).lock_sha256
        )
        per_run_diffs: Dict[str, Any] = {}

        for cfg_id, rr in re_by_cfg.items():
            o = orig_by_cfg.get(cfg_id)
            if o is None:
                continue
            numbers_ok, labels_ok = _compare_alternative_runs(check, o, rr)
            run_parity = run_parity and numbers_ok
            cls_parity = cls_parity and labels_ok
            lineage_match = check.same(
                f"{cfg_id}.lineage_sha256",
                o.lineage.lineage_sha256 if o.lineage else None,
                rr.lineage.lineage_sha256 if rr.lineage else None,
            )
            lineage_ok = lineage_ok and lineage_match
            per_run_diffs[cfg_id] = {
                "effect_diff": _abs_diff(o.effect_estimate, rr.effect_estimate),
                "delta_trend_diff": _abs_diff(o.delta_trend, rr.delta_trend),
                "outcome_match": rr.outcome_status == o.outcome_status,
                "stability_match": rr.stability_status == o.stability_status,
                "lineage_hash_match": lineage_match,
            }

        # RSI and overall stability are what a reader sees first, so recompute them
        # rather than trusting the stored values. A run that was cancelled part-way
        # has no complete result to compare with.
        re_rsi, _, re_overall, _ = self._summarize_alternatives(
            alt_runs=list(re_alt_runs),
            stability_by_rep=dict(re_stability_by_rep),
            n_alt_expected=len(alt_regs),
            was_cancelled=False,
            spec=spec,
        )
        rsi_ok = check.number("rsi_score", orig.rsi_score, re_rsi)
        run_parity = run_parity and rsi_ok
        overall_ok = check.same("overall_stability", orig.overall_stability, re_overall)
        cls_parity = cls_parity and overall_ok

        max_diff = check.max_diff
        exact_ok = bool(base_ok and run_parity and cls_parity and lineage_ok)
        # Compatible replay tolerates small numerical drift and nothing else: same
        # runs, same labels, same lineage, and no value missing on either side.
        compat_ok = bool(
            sorted(orig_by_cfg) == sorted(re_by_cfg)
            and cls_parity
            and lineage_ok
            and orig.baseline_finding.finding_direction == re_base_finding.finding_direction
            and not check.has_missing_value
            and max_diff <= compatible_tolerance
        )
        replay_tier: Literal["EXACT_REPLAY", "COMPATIBLE_REPLAY", "FAILED_MISMATCH", "UNAVAILABLE"] = (
            "EXACT_REPLAY"
            if exact_ok
            else "COMPATIBLE_REPLAY"
            if compat_ok
            else "FAILED_MISMATCH"
        )
        return _persist_and_return(
            InvestigationReplayVerification(
                replay_id=rep_id,
                idempotency_key=idempotency_key,
                investigation_id=orig.investigation_id,
                replay_verified=bool(exact_ok or compat_ok),
                replay_tier=replay_tier,
                baseline_parity_verified=bool(base_ok),
                run_parity_verified=bool(run_parity),
                classification_parity_verified=bool(cls_parity),
                lineage_hash_verified=bool(lineage_ok),
                max_abs_diff=float(max_diff),
                details={"runs": per_run_diffs, "mismatches": check.mismatches},
                verified_at_utc=_utc_now(),
            )
        )
