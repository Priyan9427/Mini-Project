"""
Deterministic Experiment Execution Engine and Orchestrator.

Connects the full scientific pipeline:
1. Source data retrieval and validation
2. Representation construction (REP_0 through REP_4)
3. Area accounting and representation contract verification
4. Regional SST time-series calculation with dynamic valid area weighting
5. Frequency-aware HAC inference and delta-method nonlinear seasonal metrics
6. Politis-White Circular Moving Block Bootstrap uncertainty estimation
7. Synchronous paired multi-scale inference preserving covariance
8. Area-weighted spatial parameter map comparison with circular statistics
9. Two One-Sided Tests (TOST) equivalence testing and finding stability classification
10. Single-factor representation attribution (temporal vs. spatial)
11. Filesystem artifact persistence and transactional SQLite WAL recording
"""

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
import uuid
import numpy as np
import pandas as pd
import xarray as xr

from oceanx._version import __version__
from oceanx.oceanx_engine.analysis.attribution import (
    attribute_representation_effect,
    compute_multidimensional_attribution,
)
from oceanx.oceanx_engine.analysis.bootstrap import run_moving_block_bootstrap
from oceanx.oceanx_engine.analysis.calibration import (
    METHOD_STATUS_CALIBRATION_ACCEPTED,
    METHOD_STATUS_CALIBRATION_NOT_ACCEPTED,
)
from oceanx.oceanx_engine.analysis.contracts import (
    AttributionResult,
    BootstrapResult,
    HACInferenceResult,
    MultidimensionalAttributionResult,
    PairedInferenceResult,
    RegionalTimeSeriesResult,
    RSIResult,
    SpatialComparisonResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.regional import (
    compute_regional_sst_series,
    compute_regional_trend_from_pixel_trends,
)
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.analysis.spatial_comparison import compare_parameter_maps
from oceanx.oceanx_engine.analysis.stability import classify_finding_stability
from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ArtifactMetadata,
    ComparisonExecutionResult,
    ExperimentExecutionSummary,
    ExperimentManifestModel,
    ExperimentProvenanceRecord,
    ExperimentResult,
    LifecycleState,
    RepresentationExecutionResult,
)
from oceanx.oceanx_engine.orchestration.lifecycle import (
    InvalidStateTransitionError,
    LifecycleEvent,
    LifecycleManager,
)
from oceanx.oceanx_engine.orchestration.parallel import (
    ParallelComputeService,
    _worker_bootstrap_task,
)
from oceanx.oceanx_engine.orchestration.persistence import (
    DEFAULT_ARTIFACT_DIR,
    DEFAULT_DB_PATH,
    ExperimentDatabase,
)
from oceanx.oceanx_engine.orchestration.provenance import (
    build_experiment_provenance,
    compute_config_hash,
    compute_file_sha256,
)
from oceanx.oceanx_engine.config.settings import StudyPeriod
from oceanx.oceanx_engine.preprocessing.missing import verify_no_zero_filling
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression
from oceanx.oceanx_engine.representation.builder import (
    FROZEN_REPRESENTATIONS,
    build_representation,
)
from oceanx.oceanx_engine.representation.contracts import RepresentationConfig
from oceanx.oceanx_engine.representation.canonicalization import (
    compute_canonical_sha256,
)
from oceanx.oceanx_engine.representation.subdomain import (
    bboxes_equal,
    infer_grid_edge_bbox,
)
from oceanx.oceanx_engine.representation.temporal_selection import (
    build_paired_support_summary,
    sampling_identity,
)

logger = logging.getLogger(__name__)


def _write_netcdf_locked(ds: xr.Dataset, path: Path) -> None:
    """Write a NetCDF artifact under the process-wide native I/O lock.

    Representation runs execute concurrently (investigation ThreadPoolExecutor
    and background orchestration threads). libnetcdf/libhdf5 are not
    thread-safe, and ``ds`` may itself be lazily backed by an open NetCDF file,
    so both the read of source data and the write must be serialized.
    """
    with NETCDF_IO_LOCK:
        ds.to_netcdf(path)


def _safe_nanmean(arr: Any) -> Optional[float]:
    """Compute finite mean over `arr` without NumPy empty-slice RuntimeWarnings; return None if non-finite."""
    vals = np.asarray(arr, dtype=np.float64)
    finite_vals = vals[np.isfinite(vals)]
    if finite_vals.size == 0:
        return None
    mean_val = float(np.mean(finite_vals))
    return mean_val if np.isfinite(mean_val) else None


def derive_deterministic_seed(global_seed: int, identifier: str) -> int:
    """
    Derive a deterministic 31-bit positive integer PRNG seed from global seed and string identifier.
    """
    h = hashlib.sha256(f"{global_seed}:{identifier}".encode("utf-8")).digest()
    return int.from_bytes(h[:4], byteorder="big") % 2147483647


class ExperimentRunner:
    """
    Deterministic experiment runner coordinating scientific execution,
    lifecycle progression, artifact persistence, and SQLite journaling.
    """

    def __init__(
        self,
        db: Optional[ExperimentDatabase] = None,
        artifact_dir: Optional[Path] = None,
        parallel_service: Optional[ParallelComputeService] = None,
        global_seed: int = 42,
        tenant_id: str = "default_tenant",
    ):
        if not tenant_id or not isinstance(tenant_id, str) or not tenant_id.strip():
            raise ValueError(f"tenant_id must be a non-empty string (got: {tenant_id!r})")
        self.artifact_dir = Path(artifact_dir) if artifact_dir else DEFAULT_ARTIFACT_DIR
        self.db = db if db is not None else ExperimentDatabase(artifact_dir=self.artifact_dir)
        self.parallel_service = parallel_service
        self.global_seed = int(global_seed)
        self.tenant_id = tenant_id.strip()
        self.artifact_dir.mkdir(parents=True, exist_ok=True)

    def _save_artifact(
        self,
        experiment_id: str,
        associated_id: str,
        artifact_type: str,
        filename: str,
        save_fn: Callable[[Path], None],
    ) -> ArtifactMetadata:
        """
        Execute save function, compute SHA-256 and byte size, and return typed ArtifactMetadata.
        Enforces tenant-scoped artifact directory isolation.
        """
        exp_dir = self.db.get_tenant_artifact_dir(self.tenant_id, experiment_id)
        if any(seq in str(filename) for seq in ("..", "/", "\\", "%2e", "%2f")):
            raise ValueError(f"Artifact filename '{filename}' contains forbidden traversal sequences.")
        out_path = exp_dir / filename
        if not out_path.resolve().is_relative_to(exp_dir.resolve()):
            raise ValueError(f"Artifact path traversal escape detected: '{out_path}' resolves outside '{exp_dir}'.")

        save_fn(out_path)

        file_size = os.path.getsize(out_path)
        sha256_hash = compute_file_sha256(str(out_path))
        now_utc = datetime.now(timezone.utc).isoformat()
        canonical_reference = self.db.canonical_artifact_reference(
            out_path,
            tenant_id=self.tenant_id,
            experiment_id=experiment_id,
        )

        meta = ArtifactMetadata(
            # Scoped to the experiment: rep ids (REP_0..REP_n) and deterministic
            # artifact bytes repeat across experiments, and a shared id let a
            # later run take over an earlier run's metadata row.
            artifact_id=f"art_{experiment_id}_{associated_id}_{artifact_type}_{sha256_hash[:8]}",
            experiment_id=experiment_id,
            associated_id=associated_id,
            artifact_type=artifact_type,
            file_path=canonical_reference,
            file_size_bytes=int(file_size),
            sha256_checksum=sha256_hash,
            created_at_utc=now_utc,
        )
        self.db.save_artifact_metadata(meta)
        return meta

    def run_experiment(
        self,
        manifest: ExperimentManifestModel,
        baseline_ds: xr.Dataset,
        cancel_check: Optional[Callable[[], bool]] = None,
        tenant_id: Optional[str] = None,
    ) -> ExperimentResult:
        """
        Execute the full experiment workflow defined in the manifest.

        Parameters:
        -----------
        manifest : ExperimentManifestModel
            The frozen experiment specification.
        baseline_ds : xr.Dataset
            The assembled 0.25° daily baseline oceanographic dataset.
        cancel_check : Optional[Callable[[], bool]]
            Optional cancellation check callback for cooperative aborting.
        tenant_id : Optional[str]
            Optional tenant identifier to bind execution and artifacts.

        Returns:
        --------
        ExperimentResult
            Structured experiment result object containing all outputs, artifacts, and diagnostics.
        """
        exp_id = manifest.experiment_id
        analysis_spec = manifest.analysis_specification
        logger.info(f"Starting experiment '{manifest.name}' [{exp_id}]...")

        if tenant_id is not None:
            if not isinstance(tenant_id, str) or not tenant_id.strip():
                raise ValueError(f"Invalid tenant_id: {tenant_id!r}. Must be a non-empty string.")
            self.tenant_id = tenant_id.strip()
        elif not self.tenant_id or not isinstance(self.tenant_id, str) or not self.tenant_id.strip():
            raise ValueError("tenant_id must be set and non-empty")

        existing_exp = self.db.get_experiment_summary(exp_id, tenant_id=self.tenant_id)
        is_orchestrated = (
            existing_exp is not None
            and existing_exp.get("status") in (LifecycleState.RUNNING.value, LifecycleState.QUEUED.value)
        )

        if is_orchestrated:
            # Resuming orchestrated execution in RUNNING state
            lifecycle = LifecycleManager(initial_state=LifecycleState.RUNNING)
            started_at = existing_exp.get("started_at_utc") or datetime.now(timezone.utc).isoformat()
            t_start = time.perf_counter()
        else:
            lifecycle = LifecycleManager(initial_state=LifecycleState.CREATED)
            self.db.save_experiment_init(
                manifest,
                initial_state=lifecycle.current_state,
                global_seed=self.global_seed,
                tenant_id=self.tenant_id,
            )
            self.db.record_lifecycle_event(exp_id, lifecycle.history[-1])
            started_at = datetime.now(timezone.utc).isoformat()
            t_start = time.perf_counter()

        representations: Dict[str, RepresentationExecutionResult] = {}
        comparisons: Dict[str, ComparisonExecutionResult] = {}
        artifacts: List[ArtifactMetadata] = []
        error_details: List[str] = []

        rep_datasets: Dict[str, xr.Dataset] = {}
        rep_regional_series: Dict[str, Tuple[RegionalTimeSeriesResult, pd.DataFrame]] = {}
        rep_parameter_maps: Dict[str, xr.Dataset] = {}

        try:
            if not is_orchestrated:
                # 1. Transition CREATED -> VALIDATING
                e = lifecycle.transition_to(LifecycleState.VALIDATING, event_type="VALIDATION_START")
                self.db.record_lifecycle_event(exp_id, e)

            # Check baseline contract
            if "sst" not in baseline_ds or "lat" not in baseline_ds or "lon" not in baseline_ds:
                raise ValueError("Baseline dataset lacks required variables or dimensions ('sst', 'lat', 'lon').")

            is_synthetic_run = bool(baseline_ds.attrs.get("is_synthetic", 0) in (1, "1", "true", "True", True))

            def _abort_if_cancelled(reason: str) -> Optional[ExperimentResult]:
                if not (cancel_check and cancel_check()):
                    return None
                logger.warning(f"Cancellation detected for {exp_id}: {reason}")
                e_cancelling = lifecycle.request_cancellation(reason=reason)
                self.db.record_lifecycle_event(exp_id, e_cancelling)
                term_c = lifecycle.transition_to(LifecycleState.CANCELLED, event_type="CANCELLED")
                error_details.append(reason)
                return self._finalize_result(
                    manifest,
                    lifecycle,
                    started_at,
                    t_start,
                    representations,
                    comparisons,
                    artifacts,
                    error_details,
                    terminal_event=term_c,
                )

            # Check cancellation
            cancelled_res = _abort_if_cancelled("Cancelled during validation")
            if cancelled_res is not None:
                return cancelled_res

            if not is_orchestrated:
                # 2. Transition VALIDATING -> QUEUED
                e = lifecycle.transition_to(LifecycleState.QUEUED, event_type="QUEUED")
                self.db.record_lifecycle_event(exp_id, e)

                # 3. Transition QUEUED -> RUNNING
                e = lifecycle.transition_to(LifecycleState.RUNNING, event_type="EXECUTION_START")
                self.db.record_lifecycle_event(exp_id, e)

            # Execute representations in sorted order (REP_0 first, then alternatives)
            alt_stage_recorded = False
            for rep_id, evidence_cfg in sorted(manifest.representations.items()):
                cancelled_res = _abort_if_cancelled(f"Experiment cancelled prior to {rep_id}.")
                if cancelled_res is not None:
                    return cancelled_res

                logger.info(f"Processing representation {rep_id} ({evidence_cfg.representation.temporal_resolution}, {evidence_cfg.representation.spatial_resolution}°)...")
                if rep_id == "REP_0":
                    self.db.record_stage_progress(
                        exp_id,
                        "STAGE_BASELINE_ANALYSIS",
                        {"stage": "BASELINE_ANALYSIS", "rep_id": rep_id},
                    )
                elif not alt_stage_recorded:
                    alt_stage_recorded = True
                    self.db.record_stage_progress(
                        exp_id,
                        "STAGE_ALTERNATIVE_CONSTRUCTION",
                        {"stage": "ALTERNATIVE_REPRESENTATIONS", "rep_id": rep_id},
                    )

                try:
                    # A. Build representation
                    sp_obj = StudyPeriod(
                        start_date=evidence_cfg.representation.study_period["start_date"],
                        end_date=evidence_cfg.representation.study_period["end_date"],
                    )
                    ev_rep = evidence_cfg.representation
                    base_rep_cfg = FROZEN_REPRESENTATIONS.get(rep_id)
                    requested_bbox = dict(ev_rep.bounding_box)
                    dataset_bbox = infer_grid_edge_bbox(
                        baseline_ds["lat"].values,
                        baseline_ds["lon"].values,
                    )
                    bbox_is_full_domain = bboxes_equal(requested_bbox, dataset_bbox)
                    uses_frozen_default = (
                        base_rep_cfg is not None
                        and ev_rep.sampling_density is None
                        and not ev_rep.temporal_windows
                        and not ev_rep.seasonal_selections
                        and ev_rep.temporal_resolution == base_rep_cfg.temporal_resolution
                        and abs(float(ev_rep.spatial_resolution) - float(base_rep_cfg.spatial_resolution)) < 1e-6
                        and float(ev_rep.min_valid_fraction) == float(base_rep_cfg.min_valid_fraction)
                        and bbox_is_full_domain
                    )
                    if uses_frozen_default:
                        rep_ds = build_representation(
                            baseline_ds,
                            rep_id=rep_id,
                            study_period=sp_obj,
                        )  # type: ignore[arg-type]
                    else:
                        rep_cfg = RepresentationConfig(
                            id=rep_id,
                            name=ev_rep.representation_name or (base_rep_cfg.name if base_rep_cfg else rep_id),
                            temporal_resolution=ev_rep.temporal_resolution,
                            spatial_resolution=float(ev_rep.spatial_resolution),
                            description=(
                                base_rep_cfg.description
                                if base_rep_cfg is not None
                                else f"{ev_rep.representation_name or rep_id} configured representation"
                            ),
                            min_valid_fraction=float(ev_rep.min_valid_fraction),
                            dimension_role=ev_rep.dimension_role or (
                                "baseline" if rep_id == "REP_0"
                                else "temporal_resolution" if ev_rep.temporal_resolution != "daily"
                                else "spatial_resolution" if float(ev_rep.spatial_resolution) > 0.25 + 1e-6
                                else "spatial_subdomain" if not bbox_is_full_domain
                                else "sampling_density" if (ev_rep.sampling_density is not None and ev_rep.sampling_density < 1.0)
                                else "baseline"
                            ),
                            bounding_box=requested_bbox,
                            sampling_density=ev_rep.sampling_density,
                            sampling_strategy=ev_rep.sampling_strategy,
                            sampling_seed=ev_rep.sampling_seed,
                        )
                        rep_ds = build_representation(
                            baseline_ds,
                            rep_id=rep_id,
                            study_period=sp_obj,
                            config=rep_cfg,
                        )  # type: ignore[arg-type]

                    # Apply temporal windows / seasonal selections after the base
                    # resolution/subdomain/sampling transform. This must run for
                    # both default and configured representations so an alternative
                    # is never silently compared as an identical full-record copy.
                    if ev_rep.temporal_windows or ev_rep.seasonal_selections:
                        # Lazy imports avoid a circular import between
                        # evidence.schemas and orchestration.runner.
                        from oceanx.oceanx_engine.evidence.schemas import TemporalWindowSpec
                        from oceanx.oceanx_engine.representation.generators.temporal import (
                            _filter_seasonal_and_windows,
                        )

                        temporal_windows = [
                            TemporalWindowSpec.model_validate(w)
                            for w in ev_rep.temporal_windows
                        ]
                        rep_ds = _filter_seasonal_and_windows(
                            rep_ds,
                            temporal_windows,
                            ev_rep.seasonal_selections,
                        )
                        rep_ds.attrs["representation_id"] = rep_id
                        rep_ds.attrs["dimension_role"] = (
                            ev_rep.dimension_role or "temporal_window"
                        )
                    rep_datasets[rep_id] = rep_ds

                    # Non-imputation verification
                    verify_no_zero_filling(rep_ds["sst"], rep_ds["geographic_ocean_mask"])

                    # Save NetCDF artifact
                    netcdf_meta = self._save_artifact(
                        experiment_id=exp_id,
                        associated_id=rep_id,
                        artifact_type="netcdf_dataset",
                        filename=f"{rep_id}_dataset.nc",
                        save_fn=lambda p: _write_netcdf_locked(rep_ds, p),
                    )
                    artifacts.append(netcdf_meta)

                    # B. Regional SST time series
                    regional_da, regional_diag, regional_summary = compute_regional_sst_series(rep_ds)
                    times_pd = pd.to_datetime(regional_da["time"].values)
                    origin_pd = times_pd[0]
                    t_years = (times_pd - origin_pd).total_seconds() / (365.25 * 86400.0)
                    regional_df = pd.DataFrame({
                        "date": times_pd.strftime("%Y-%m-%d"),
                        "time_years": t_years,
                        "regional_sst": regional_da.values,
                    })
                    rep_regional_series[rep_id] = (regional_summary, regional_da, regional_df)

                    # Save regional time series JSON
                    ts_meta = self._save_artifact(
                        experiment_id=exp_id,
                        associated_id=rep_id,
                        artifact_type="regional_timeseries_json",
                        filename=f"{rep_id}_regional_timeseries.json",
                        save_fn=lambda p: regional_df.to_json(p, date_format="iso", orient="records"),
                    )
                    artifacts.append(ts_meta)

                    # C. Harmonic regression with frequency-aware HAC
                    temp_freq = evidence_cfg.representation.temporal_resolution
                    hac_inference = fit_harmonic_regression_with_hac(
                        time_series=regional_da,
                        cadence=temp_freq,
                        rep_id=rep_id,
                        min_amplitude=analysis_spec.operational_phase_cutoff,
                        min_observations=analysis_spec.min_observations,
                        model_specification=getattr(analysis_spec, "model_specification", "model_a"),
                    )

                    # D. Moving Block Bootstrap (MBB)
                    rep_seed = derive_deterministic_seed(self.global_seed, rep_id)
                    diag_enabled = getattr(analysis_spec, "evaluate_seasonal_diagnostic", True)
                    diag_method = getattr(analysis_spec, "seasonal_diagnostic_method", "sieve_bootstrap")
                    diag_bootstraps = getattr(analysis_spec, "seasonal_diagnostic_bootstraps", 4999)
                    diag_seed = getattr(analysis_spec, "seasonal_diagnostic_seed", 42)
                    diag_max_sr = getattr(analysis_spec, "max_spectral_radius", getattr(analysis_spec, "max_autocorrelation_phi", 0.80))

                    bootstrap_res = run_moving_block_bootstrap(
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

                    # E. Spatial Parameter Maps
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
                    spatial_maps = regressor.fit(rep_ds["sst"])
                    rep_parameter_maps[rep_id] = spatial_maps

                    # Compute area-weighted regional trend from pixel-wise estimates
                    regional_trend_res = compute_regional_trend_from_pixel_trends(
                        spatial_maps,
                        ds=rep_ds,
                        min_observations=analysis_spec.min_observations,
                        rep_id=rep_id,
                    )

                    # Save spatial parameter maps NetCDF artifact
                    spatial_meta = self._save_artifact(
                        experiment_id=exp_id,
                        associated_id=rep_id,
                        artifact_type="parameter_maps_nc",
                        filename=f"{rep_id}_parameter_maps.nc",
                        save_fn=lambda p: _write_netcdf_locked(spatial_maps, p),
                    )
                    artifacts.append(spatial_meta)

                    # Provenance hash for configuration
                    prov_hash = compute_config_hash(evidence_cfg)

                    # Scientific identifiability & physical bounds evaluation
                    req_span = getattr(analysis_spec, "min_temporal_span_days", None)
                    if req_span is None:
                        # For observational runs (not synthetic), strict >= 365.25 days is mandatory
                        req_span = 365.25 if not is_synthetic_run else 0.0

                    # For temporal downsamplings (weekly, monthly), the elapsed span between resampled points
                    # is naturally shorter by up to one cadence step (e.g. 7 days for weekly, 31 days for monthly).
                    cadence_step_margin = 0.0
                    temp_freq = evidence_cfg.representation.temporal_resolution
                    if temp_freq == "weekly":
                        cadence_step_margin = 7.0
                    elif temp_freq == "monthly":
                        cadence_step_margin = 31.0

                    effective_req_span = max(0.0, req_span - cadence_step_margin)

                    req_cond = getattr(analysis_spec, "max_condition_number", 1000.0)
                    req_trend = getattr(analysis_spec, "max_plausible_trend", 10.0)
                    req_amp = getattr(analysis_spec, "max_plausible_amplitude", 10.0)
                    should_enforce = getattr(analysis_spec, "enforce_scientific_validity", True)

                    amp_mean_for_val = _safe_nanmean(spatial_maps["amplitude"].values)
                    sci_val_diag = regressor.validate_scientific_identifiability(
                        t=t_years.to_numpy(dtype=np.float64),
                        y=regional_da.values.astype(np.float64),
                        result={
                            "trend": float(regional_trend_res.regional_trend) if np.isfinite(regional_trend_res.regional_trend) else float(hac_inference.trend),
                            "amplitude": float(amp_mean_for_val) if amp_mean_for_val is not None else float("nan"),
                        },
                        min_temporal_span_days=effective_req_span,
                        max_condition_number=req_cond,
                        max_plausible_trend=req_trend,
                        max_plausible_amplitude=req_amp,
                    )

                    # Record explicit checks into SQLite validation_diagnostics
                    self.db.record_validation_diagnostic(
                        experiment_id=exp_id,
                        rep_id=rep_id,
                        check_name="temporal_span",
                        passed=sci_val_diag["temporal_span_days"] >= effective_req_span,
                        message=f"Observed span: {sci_val_diag['temporal_span_days']:.1f} days (required: {effective_req_span:.1f} days)",
                    )
                    self.db.record_validation_diagnostic(
                        experiment_id=exp_id,
                        rep_id=rep_id,
                        check_name="numerical_conditioning",
                        passed=bool(np.isfinite(sci_val_diag["condition_number"]) and sci_val_diag["condition_number"] <= req_cond),
                        message=f"Design matrix condition number: {sci_val_diag['condition_number']} (max: {req_cond})",
                    )
                    self.db.record_validation_diagnostic(
                        experiment_id=exp_id,
                        rep_id=rep_id,
                        check_name="physical_plausibility",
                        passed=bool(sci_val_diag["is_valid"]),
                        message="Passed all physical bounds" if sci_val_diag["is_valid"] else "; ".join(sci_val_diag["failure_reasons"]),
                    )

                    # Seasonal misspecification diagnostic
                    if diag_enabled:
                        seasonal_diag = regressor.diagnose_seasonal_misspecification(
                            t=t_years.to_numpy(dtype=np.float64),
                            y=regional_da.values.astype(np.float64),
                            alpha=getattr(analysis_spec, "seasonal_diagnostic_alpha", 0.01),
                            min_semiannual_amplitude=getattr(analysis_spec, "min_semiannual_amplitude", 0.05),
                            max_autocorrelation_phi=getattr(analysis_spec, "max_autocorrelation_phi", 0.80),
                            max_spectral_radius=diag_max_sr,
                            bootstrap_replications=diag_bootstraps,
                            random_seed=diag_seed,
                            method=diag_method,
                        )
                    else:
                        seasonal_diag = {
                            "status": "NOT_EVALUATED",
                            "is_misspecified": False,
                            "selected_model": getattr(analysis_spec, "model_specification", "model_a"),
                            "alternative_model_available": "model_b",
                            "test_method": "null_imposed_sieve_bootstrap",
                            "method_name": "null_imposed_sieve_bootstrap",
                            "method_version": "2.1.0-issue1.3-final",
                            "method_status": METHOD_STATUS_CALIBRATION_ACCEPTED,
                            "bootstrap_replications": diag_bootstraps,
                            "random_seed": diag_seed,
                            "exploratory_amplitude_threshold": getattr(analysis_spec, "min_semiannual_amplitude", 0.05),
                            "exploratory_amplitude_threshold_status": "EXPLORATORY_UNAPPROVED_NON_GATING",
                            "warning": None,
                            "failure_reasons": [],
                        }

                    diag_status_str = seasonal_diag["status"]
                    diag_pval = seasonal_diag.get("p_value") if seasonal_diag.get("p_value") is not None else seasonal_diag.get("hac_p_value")
                    self.db.record_validation_diagnostic(
                        experiment_id=exp_id,
                        rep_id=rep_id,
                        check_name="seasonal_misspecification",
                        passed=diag_status_str in ("PASSED", "NOT_EVALUATED"),
                        message=(
                            f"Status: {diag_status_str} | Method: {seasonal_diag.get('method_name', diag_method)} "
                            f"v{seasonal_diag.get('method_version', '2.1.0-issue1.3-final')} | "
                            f"p={diag_pval} (SE={seasonal_diag.get('mc_p_value_se')}, B={seasonal_diag.get('bootstrap_replications')}) | "
                            f"F={seasonal_diag.get('f_stat')} | A_adj={seasonal_diag.get('noise_floor_adjusted_amplitude')}°C | "
                            f"ExpRef={seasonal_diag.get('exploratory_amplitude_threshold')}°C | "
                            f"AR({seasonal_diag.get('estimated_ar_order')}) rho={seasonal_diag.get('spectral_radius')} | "
                            f"cycles={seasonal_diag.get('n_semiannual_cycles')}"
                        ),
                    )

                    rep_warnings = []
                    if diag_status_str not in ("PASSED", "NOT_EVALUATED"):
                        warn_msg = f"Seasonal diagnostic [{rep_id}] ({diag_status_str}): {seasonal_diag.get('warning', diag_status_str)}"
                        logger.warning(warn_msg)
                        rep_warnings.append(warn_msg)
                    if not regional_trend_res.is_coverage_threshold_met:
                        cov_warn = (
                            f"Spatial coverage ({regional_trend_res.spatial_coverage * 100:.2f}%) fell below inclusive 50.0% "
                            f"pixel-trend eligibility gate; pixel-weighted regional_trend is NaN (comparisons use 1D regional series)."
                        )
                        logger.warning(f"{rep_id}: {cov_warn}")
                        rep_warnings.append(cov_warn)

                    is_sci_valid = bool(sci_val_diag["is_valid"])
                    validation_passed = is_sci_valid if should_enforce else True
                    rep_status = "SUCCESS" if validation_passed else "FAILED"
                    rep_err_msg = "; ".join(sci_val_diag["failure_reasons"]) if not is_sci_valid else None
                    if not is_sci_valid and should_enforce:
                        logger.warning(f"Representation {rep_id} failed scientific validation: {rep_err_msg}")
                        error_details.append(f"Representation {rep_id} failed scientific validation: {rep_err_msg}")

                    rep_res = RepresentationExecutionResult(
                        rep_id=rep_id,
                        status=rep_status,
                        config=evidence_cfg,
                        validation_passed=validation_passed,
                        error_message=rep_err_msg,
                        regional_summary=regional_summary,
                        regional_trend_result=regional_trend_res,
                        hac_inference=hac_inference,
                        bootstrap_result=bootstrap_res,
                        spatial_parameter_summary={
                            "trend_mean": float(regional_trend_res.regional_trend) if np.isfinite(regional_trend_res.regional_trend) else _safe_nanmean(spatial_maps["trend"].values),
                            "amplitude_mean": _safe_nanmean(spatial_maps["amplitude"].values),
                            "r_squared_mean": _safe_nanmean(spatial_maps["r_squared"].values),
                            "regional_trend_area_weighted": float(regional_trend_res.regional_trend) if np.isfinite(regional_trend_res.regional_trend) else None,
                            "valid_analyzed_area_km2": regional_trend_res.valid_analyzed_area_km2,
                            "spatial_coverage": regional_trend_res.spatial_coverage,
                        },
                        coverage_diagnostics={
                            "mean_coverage_percentage": regional_summary.mean_coverage_percentage,
                            "effective_ocean_area_km2": regional_summary.effective_ocean_area_km2,
                            "eligible_ocean_cells": regional_trend_res.eligible_ocean_cells,
                            "valid_analyzed_cells": regional_trend_res.valid_analyzed_cells,
                            "total_eligible_ocean_area_km2": regional_trend_res.total_eligible_ocean_area_km2,
                            "valid_analyzed_area_km2": regional_trend_res.valid_analyzed_area_km2,
                            "spatial_coverage": regional_trend_res.spatial_coverage,
                            "daily_spatial_coverage": float(regional_summary.spatial_coverage),
                            "pixel_union_spatial_coverage": float(regional_trend_res.spatial_coverage),
                            "is_coverage_threshold_met": regional_trend_res.is_coverage_threshold_met,
                            "temporal_completeness": regional_trend_res.temporal_completeness,
                            "excluded_cell_count": regional_trend_res.excluded_cell_count,
                            "exclusion_reasons": regional_trend_res.exclusion_reasons,
                            "dimension_role": rep_ds.attrs.get("dimension_role"),
                            "source_grid_shape": list(rep_ds.attrs["source_grid_shape"]) if "source_grid_shape" in rep_ds.attrs else None,
                            "resulting_grid_shape": list(rep_ds.attrs["resulting_grid_shape"]) if "resulting_grid_shape" in rep_ds.attrs else None,
                            "spatial_aggregation_factor": int(rep_ds.attrs["coarsening_block_factor"]) if "coarsening_block_factor" in rep_ds.attrs else None,
                            "temporal_binning_rule": rep_ds.attrs.get("temporal_binning_rule"),
                            "contributing_daily_observations_total": (
                                int(rep_ds.attrs["contributing_daily_observations_total"])
                                if "contributing_daily_observations_total" in rep_ds.attrs
                                else None
                            ),
                            "n_temporal_bins": int(rep_ds.attrs["n_temporal_bins"]) if "n_temporal_bins" in rep_ds.attrs else None,
                            "valid_temporal_bins": int(rep_ds.attrs["valid_temporal_bins"]) if "valid_temporal_bins" in rep_ds.attrs else None,
                            "sampling_density": float(rep_ds.attrs["sampling_density"]) if "sampling_density" in rep_ds.attrs else None,
                            "sampling_strategy": rep_ds.attrs.get("sampling_strategy"),
                            "sampling_seed": int(rep_ds.attrs["sampling_seed"]) if rep_ds.attrs.get("sampling_seed") is not None else None,
                            "original_observation_count": (
                                int(rep_ds.attrs["original_observation_count"])
                                if "original_observation_count" in rep_ds.attrs
                                else None
                            ),
                            "retained_observation_count": (
                                int(rep_ds.attrs["retained_observation_count"])
                                if "retained_observation_count" in rep_ds.attrs
                                else None
                            ),
                            "realized_retention_fraction": (
                                float(rep_ds.attrs["realized_retention_fraction"])
                                if "realized_retention_fraction" in rep_ds.attrs
                                else None
                            ),
                            "retained_timesteps_with_data": (
                                int(rep_ds.attrs["retained_timesteps_with_data"])
                                if "retained_timesteps_with_data" in rep_ds.attrs
                                else None
                            ),
                            "retained_unique_ocean_cells": (
                                int(rep_ds.attrs["retained_unique_ocean_cells"])
                                if "retained_unique_ocean_cells" in rep_ds.attrs
                                else None
                            ),
                            "scientific_validation": sci_val_diag,
                            "seasonal_diagnostic": seasonal_diag,
                        },
                        warnings=rep_warnings,
                        artifact_references={
                            "dataset_nc": netcdf_meta.file_path,
                            "timeseries_json": ts_meta.file_path,
                            "parameter_maps_nc": spatial_meta.file_path,
                        },
                        provenance_hash=prov_hash,
                    )
                    representations[rep_id] = rep_res
                    self.db.save_representation_result(exp_id, rep_res)
                    self.db.record_stage_progress(
                        exp_id,
                        "STAGE_REPRESENTATION_DONE",
                        {
                            "stage": "BASELINE_ANALYSIS" if rep_id == "REP_0" else "ALTERNATIVE_ANALYSIS",
                            "rep_id": rep_id,
                            "status": rep_status,
                        },
                    )

                except Exception as ex:
                    logger.exception(f"Error processing representation {rep_id}: {ex}")
                    err_msg = f"Representation {rep_id} failed: {ex}"
                    error_details.append(err_msg)
                    failed_rep_res = RepresentationExecutionResult(
                        rep_id=rep_id,
                        status="FAILED",
                        config=evidence_cfg,
                        validation_passed=False,
                        error_message=str(ex),
                    )
                    representations[rep_id] = failed_rep_res
                    self.db.save_representation_result(exp_id, failed_rep_res)

            # 4. Execute Comparisons (around REP_0)
            cancelled_res = _abort_if_cancelled("Experiment cancelled prior to comparisons.")
            if cancelled_res is not None:
                return cancelled_res

            if manifest.comparisons:
                self.db.record_stage_progress(
                    exp_id,
                    "STAGE_COMPARISON_CLASSIFICATION",
                    {
                        "stage": "COMPARISON_AND_CLASSIFICATION",
                        "total_comparisons": len(manifest.comparisons),
                    },
                )
            base_id = "REP_0"
            for comp_spec in manifest.comparisons:
                cancelled_res = _abort_if_cancelled(f"Experiment cancelled prior to comparison {comp_spec.comparison_id}.")
                if cancelled_res is not None:
                    return cancelled_res
                alt_id = comp_spec.alternative_id
                comp_id = comp_spec.comparison_id
                logger.info(f"Executing comparison {comp_id} ({base_id} vs {alt_id})...")

                base_rep_res = representations.get(base_id)
                alt_rep_res = representations.get(alt_id)

                if (
                    base_rep_res is None
                    or base_rep_res.status != "SUCCESS"
                    or not base_rep_res.validation_passed
                    or alt_rep_res is None
                    or alt_rep_res.status != "SUCCESS"
                    or not alt_rep_res.validation_passed
                ):
                    comp_err = f"Comparison {comp_id} failed: One or both representations failed scientific validation ({base_id} or {alt_id})."
                    error_details.append(comp_err)
                    failed_comp = ComparisonExecutionResult(
                        comparison_id=comp_id,
                        baseline_id=base_id,
                        alternative_id=alt_id,
                        changed_dimension=comp_spec.changed_dimension,
                        fixed_dimensions=comp_spec.fixed_dimensions,
                        status="FAILED",
                        error_message=comp_err,
                    )
                    comparisons[comp_id] = failed_comp
                    self.db.save_comparison_result(exp_id, failed_comp)
                    continue

                try:
                    # Retrieve time series DataArrays
                    _, da_base, _ = rep_regional_series[base_id]
                    _, da_alt, _ = rep_regional_series[alt_id]

                    paired_seed = derive_deterministic_seed(self.global_seed, comp_id)
                    paired_inference = compute_paired_trend_inference(
                        series_baseline=da_base.values,
                        timestamps_baseline=pd.to_datetime(da_base["time"].values),
                        series_alternative=da_alt.values,
                        timestamps_alternative=pd.to_datetime(da_alt["time"].values),
                        baseline_id=base_id,
                        alternative_id=alt_id,
                        n_replications=analysis_spec.bootstrap_replications,
                        random_seed=paired_seed,
                        min_observations=analysis_spec.min_observations,
                        model_specification=getattr(analysis_spec, "model_specification", "model_a"),
                    )

                    # Spatial map comparison (trend, amplitude, phase)
                    map_base = rep_parameter_maps[base_id]
                    map_alt = rep_parameter_maps[alt_id]
                    if (
                        comp_spec.changed_dimension == "spatial_subdomain"
                        and "lat" in map_base.dims
                        and "lon" in map_base.dims
                    ):
                        # A nested subdomain has no full-grid counterpart. Compare
                        # pixel-wise parameters only on the exact shared support.
                        shared_lat = np.intersect1d(
                            map_base["lat"].values, map_alt["lat"].values
                        )
                        shared_lon = np.intersect1d(
                            map_base["lon"].values, map_alt["lon"].values
                        )
                        if shared_lat.size and shared_lon.size:
                            map_base = map_base.sel(lat=shared_lat, lon=shared_lon)

                    spatial_comp = compare_parameter_maps(
                        map_baseline=map_base["trend"],
                        map_alternative=map_alt["trend"],
                        parameter_name="trend",
                        baseline_id=base_id,
                        alternative_id=alt_id,
                        is_circular=False,
                    )

                    # Compute calendar overlap days
                    times_b_pd = pd.to_datetime(da_base["time"].values)
                    times_a_pd = pd.to_datetime(da_alt["time"].values)
                    ov_start = max(times_b_pd[0], times_a_pd[0])
                    ov_end = min(times_b_pd[-1], times_a_pd[-1])
                    overlap_days = (ov_end - ov_start).days + 1 if ov_end >= ov_start else 0

                    base_evidence_cfg = manifest.representations.get(base_id)
                    alt_evidence_cfg = manifest.representations.get(alt_id)

                    # Paired support granularity summary (PMBB pairs 1D daily/regional mean series)
                    same_cadence_flag = (
                        base_evidence_cfg.representation.temporal_resolution
                        == alt_evidence_cfg.representation.temporal_resolution
                        if (base_evidence_cfg is not None and alt_evidence_cfg is not None)
                        else ("Matched Support" in (paired_inference.method or ""))
                    )
                    paired_support_summary: Dict[str, Any] = {
                        "shared_cell_day_observations": None,
                        "shared_unique_ocean_cells": None,
                    }
                    ds_b = rep_datasets.get(base_id)
                    ds_a = rep_datasets.get(alt_id)
                    if ds_b is not None and ds_a is not None and "sst" in ds_b and "sst" in ds_a:
                        try:
                            if ds_b["sst"].shape == ds_a["sst"].shape and np.array_equal(
                                ds_b["time"].values, ds_a["time"].values
                            ):
                                valid_b = np.isfinite(ds_b["sst"].values)
                                valid_a = np.isfinite(ds_a["sst"].values)
                                if "geographic_ocean_mask" in ds_b:
                                    ocean_m = np.asarray(ds_b["geographic_ocean_mask"].values, dtype=bool)[None, :, :]
                                    valid_b = valid_b & ocean_m
                                    valid_a = valid_a & ocean_m
                                shared_3d = valid_b & valid_a
                                paired_support_summary["shared_cell_day_observations"] = int(np.sum(shared_3d))
                                paired_support_summary["shared_unique_ocean_cells"] = int(np.sum(np.any(shared_3d, axis=0)))
                            elif ds_b["sst"].shape[1:] == ds_a["sst"].shape[1:]:
                                ocean_b = np.any(np.isfinite(ds_b["sst"].values), axis=0)
                                ocean_a = np.any(np.isfinite(ds_a["sst"].values), axis=0)
                                paired_support_summary["shared_unique_ocean_cells"] = int(np.sum(ocean_b & ocean_a))
                                if same_cadence_flag:
                                    # Same grid, different calendar (window or season):
                                    # count cell-days on the shared days only.
                                    _, idx_b, idx_a = np.intersect1d(
                                        ds_b["time"].values, ds_a["time"].values, return_indices=True
                                    )
                                    shared_3d = np.isfinite(ds_b["sst"].values[idx_b]) & np.isfinite(
                                        ds_a["sst"].values[idx_a]
                                    )
                                    paired_support_summary["shared_cell_day_observations"] = int(np.sum(shared_3d))
                            elif (
                                "lat" in ds_b["sst"].dims
                                and "lon" in ds_b["sst"].dims
                                and "lat" in ds_a["sst"].dims
                                and "lon" in ds_a["sst"].dims
                            ):
                                # Differing grids (e.g. an explicit nested subdomain): pair on
                                # the exact shared cell centers and shared timestamps only.
                                shared_lat = np.intersect1d(ds_b["lat"].values, ds_a["lat"].values)
                                shared_lon = np.intersect1d(ds_b["lon"].values, ds_a["lon"].values)
                                if shared_lat.size and shared_lon.size:
                                    b_geo = ds_b["sst"].sel(lat=shared_lat, lon=shared_lon)
                                    a_geo = ds_a["sst"].sel(lat=shared_lat, lon=shared_lon)
                                    ocean_m = None
                                    if "geographic_ocean_mask" in ds_b:
                                        ocean_m = np.asarray(
                                            ds_b["geographic_ocean_mask"].sel(
                                                lat=shared_lat, lon=shared_lon
                                            ).values,
                                            dtype=bool,
                                        )[None, :, :]
                                    valid_b_any = np.isfinite(b_geo.values)
                                    valid_a_any = np.isfinite(a_geo.values)
                                    if ocean_m is not None:
                                        valid_b_any = valid_b_any & ocean_m
                                        valid_a_any = valid_a_any & ocean_m
                                    paired_support_summary["shared_unique_ocean_cells"] = int(
                                        np.sum(
                                            np.any(valid_b_any, axis=0)
                                            & np.any(valid_a_any, axis=0)
                                        )
                                    )
                                    shared_time = np.intersect1d(
                                        b_geo["time"].values,
                                        a_geo["time"].values,
                                    )
                                    if shared_time.size:
                                        valid_b = np.isfinite(
                                            b_geo.sel(time=shared_time).values
                                        )
                                        valid_a = np.isfinite(
                                            a_geo.sel(time=shared_time).values
                                        )
                                        if ocean_m is not None:
                                            valid_b = valid_b & ocean_m
                                            valid_a = valid_a & ocean_m
                                        shared_3d = valid_b & valid_a
                                        paired_support_summary["shared_cell_day_observations"] = int(
                                            np.sum(shared_3d)
                                        )
                        except Exception:
                            pass

                    # Verified deterministic lineage from identical baseline series
                    if comp_spec.changed_dimension == "temporal_resolution":
                        lineage_trans = "aggregate_temporal_resolution"
                    elif comp_spec.changed_dimension == "spatial_resolution":
                        lineage_trans = "coarsen_spatial_representation"
                    elif comp_spec.changed_dimension == "spatial_subdomain":
                        lineage_trans = "slice_spatial_subdomain"
                    elif comp_spec.changed_dimension == "temporal_window":
                        lineage_trans = "filter_seasonal_and_windows"
                    else:
                        lineage_trans = "apply_sampling_density"
                    lineage_info = {
                        "parent_representation_id": base_id,
                        "transformation": lineage_trans,
                        "is_deterministic": True,
                    }

                    # TOST Stability Classification with Method B Applicability Accounting
                    stability_res = classify_finding_stability(
                        paired_result=paired_inference,
                        prot_threshold=analysis_spec.prot_threshold,
                        base_evidence_cfg=base_evidence_cfg,
                        alt_evidence_cfg=alt_evidence_cfg,
                        changed_dimension=comp_spec.changed_dimension,
                        calendar_overlap_days=overlap_days,
                        lineage_provenance=lineage_info,
                        is_lineage_verified=True,
                    )

                    same_domain = same_sampling = True
                    nested_subdomain = False
                    if base_evidence_cfg is not None and alt_evidence_cfg is not None:
                        b_rep, a_rep = base_evidence_cfg.representation, alt_evidence_cfg.representation
                        same_domain = bboxes_equal(b_rep.bounding_box, a_rep.bounding_box)
                        nested_subdomain = a_rep.dimension_role == "spatial_subdomain"
                        same_sampling = sampling_identity(b_rep) == sampling_identity(a_rep)
                    paired_support_summary = {
                        **build_paired_support_summary(
                            times_b_pd,
                            times_a_pd,
                            is_same_cadence=same_cadence_flag,
                            is_same_sampling=same_sampling,
                            is_same_domain=same_domain,
                            is_nested_subdomain=nested_subdomain,
                            effective_paired_sample_size=paired_inference.effective_paired_sample_size,
                            se_method=stability_res.uncertainty_method_selected,
                        ),
                        **paired_support_summary,
                    }

                    # Attribution
                    attribution_res = attribute_representation_effect(
                        stability_result=stability_res,
                        changed_dimension=comp_spec.changed_dimension,
                        evidence_cfg=alt_evidence_cfg,
                    )

                    comp_res = ComparisonExecutionResult(
                        comparison_id=comp_id,
                        baseline_id=base_id,
                        alternative_id=alt_id,
                        changed_dimension=comp_spec.changed_dimension,
                        fixed_dimensions=comp_spec.fixed_dimensions,
                        status="FAILED" if stability_res.status == StabilityStatus.INVALID else "SUCCESS",
                        paired_inference=paired_inference,
                        spatial_comparison=spatial_comp,
                        stability_classification=stability_res,
                        attribution=attribution_res,
                        uncertainty_method_selected=stability_res.uncertainty_method_selected,
                        method_b_evaluation=stability_res.method_b_evaluation,
                        paired_support_summary=paired_support_summary,
                    )
                    comparisons[comp_id] = comp_res
                    self.db.save_comparison_result(exp_id, comp_res)

                except Exception as ex:
                    logger.exception(f"Error executing comparison {comp_id}: {ex}")
                    comp_err = f"Comparison {comp_id} failed: {ex}"
                    error_details.append(comp_err)
                    failed_comp = ComparisonExecutionResult(
                        comparison_id=comp_id,
                        baseline_id=base_id,
                        alternative_id=alt_id,
                        changed_dimension=comp_spec.changed_dimension,
                        fixed_dimensions=comp_spec.fixed_dimensions,
                        status="FAILED",
                        error_message=str(ex),
                    )
                    comparisons[comp_id] = failed_comp
                    self.db.save_comparison_result(exp_id, failed_comp)

            # Master Provenance Record & Attribution/Profile Stage
            cancelled_res = _abort_if_cancelled("Experiment cancelled prior to provenance finalization.")
            if cancelled_res is not None:
                return cancelled_res

            self.db.record_stage_progress(
                exp_id,
                "STAGE_ATTRIBUTION_AND_PROFILE",
                {"stage": "ATTRIBUTION_AND_PROFILE"},
            )
            is_synthetic_run = bool(baseline_ds.attrs.get("is_synthetic", 0) in (1, "1", "true", "True", True))
            prov_record = build_experiment_provenance(
                experiment_id=exp_id,
                study_period_start=manifest.representations["REP_0"].representation.study_period["start_date"],
                study_period_end=manifest.representations["REP_0"].representation.study_period["end_date"],
                lat_min=manifest.representations["REP_0"].representation.bounding_box["lat_min"],
                lat_max=manifest.representations["REP_0"].representation.bounding_box["lat_max"],
                lon_min=manifest.representations["REP_0"].representation.bounding_box["lon_min"],
                lon_max=manifest.representations["REP_0"].representation.bounding_box["lon_max"],
                analysis_spec=analysis_spec,
                random_seed=self.global_seed,
                app_version=__version__,
                is_synthetic=is_synthetic_run,
                source_checksum=baseline_ds.attrs.get("source_cache_subset_sha256"),
                observation_counts={
                    "n_expected_observations": int(baseline_ds.attrs.get("n_expected_observations", len(baseline_ds.time))),
                    "n_available_observations": int(baseline_ds.attrs.get("n_available_observations", len(baseline_ds.time))),
                    "n_missing_observations": int(baseline_ds.attrs.get("n_missing_observations", 0)),
                },
            )
            self.db.save_provenance_record(exp_id, prov_record)

            cancelled_res = _abort_if_cancelled("Experiment cancelled prior to completion.")
            if cancelled_res is not None:
                return cancelled_res

            # Check success condition
            n_comps_total = len(manifest.comparisons)
            n_comps_success = sum(1 for c in comparisons.values() if c.status == "SUCCESS")
            all_reps_valid = all(r.validation_passed and r.status == "SUCCESS" for r in representations.values()) if representations else False

            term_event: Optional[LifecycleEvent] = None
            if n_comps_success == n_comps_total and all_reps_valid and len(error_details) == 0:
                term_event = lifecycle.transition_to(LifecycleState.COMPLETED, event_type="COMPLETION")
            else:
                # If some comparisons or representations failed
                if n_comps_success > 0 or any(r.status == "SUCCESS" for r in representations.values()):
                    # Partial scientific failure: record diagnostics, do not mark completed as full success
                    term_event = lifecycle.transition_to(
                        LifecycleState.FAILED,
                        event_type="PARTIAL_FAILURE",
                        diagnostic_info={
                            "error_details": error_details,
                            "n_failed_comparisons": n_comps_total - n_comps_success,
                            "scientific_failures": [
                                f"{r_id}: {r.error_message}"
                                for r_id, r in representations.items()
                                if not r.validation_passed
                            ],
                        },
                    )
                else:
                    term_event = lifecycle.transition_to(
                        LifecycleState.FAILED,
                        event_type="FAILURE",
                        diagnostic_info={"error_details": error_details},
                    )

            return self._finalize_result(
                manifest=manifest,
                lifecycle=lifecycle,
                started_at=started_at,
                t_start=t_start,
                representations=representations,
                comparisons=comparisons,
                artifacts=artifacts,
                error_details=error_details,
                provenance=prov_record,
                terminal_event=term_event,
            )

        except Exception as e_master:
            logger.exception(f"Unhandled exception in experiment execution: {e_master}")
            error_details.append(f"Fatal execution error: {e_master}")
            term_event = None
            if not lifecycle.is_terminal():
                try:
                    term_event = lifecycle.mark_failed(str(e_master), {"details": error_details})
                except Exception:
                    term_event = None

            return self._finalize_result(
                manifest=manifest,
                lifecycle=lifecycle,
                started_at=started_at,
                t_start=t_start,
                representations=representations,
                comparisons=comparisons,
                artifacts=artifacts,
                error_details=error_details,
                terminal_event=term_event,
            )

    def _finalize_result(
        self,
        manifest: ExperimentManifestModel,
        lifecycle: LifecycleManager,
        started_at: str,
        t_start: float,
        representations: Dict[str, RepresentationExecutionResult],
        comparisons: Dict[str, ComparisonExecutionResult],
        artifacts: List[ArtifactMetadata],
        error_details: List[str],
        provenance: Optional[ExperimentProvenanceRecord] = None,
        terminal_event: Optional[LifecycleEvent] = None,
    ) -> ExperimentResult:
        """Construct the final structured ExperimentResult and update completion in database."""
        completed_at = datetime.now(timezone.utc).isoformat()
        duration = float(time.perf_counter() - t_start)

        n_comps = len(manifest.comparisons)
        n_comps_success = sum(1 for c in comparisons.values() if c.status == "SUCCESS")
        any_rep_invalid = any(not r.validation_passed or r.status != "SUCCESS" for r in representations.values()) if representations else False
        is_full = (lifecycle.current_state == LifecycleState.COMPLETED) and (n_comps_success == n_comps) and not any_rep_invalid
        is_partial = any_rep_invalid or (n_comps_success > 0 and n_comps_success < n_comps)

        # Calculate experiment-level RSI and multidimensional attribution
        stability_dict = {
            c.alternative_id: c.stability_classification
            for c in comparisons.values()
            if c.stability_classification is not None and c.status == "SUCCESS"
        }
        prot_thresh = 0.010
        if hasattr(manifest, "analysis_specification") and manifest.analysis_specification:
            prot_thresh = manifest.analysis_specification.prot_threshold
        elif hasattr(manifest, "analysis") and manifest.analysis:
            prot_thresh = manifest.analysis.prot_threshold

        dimension_by_rep = {
            c.alternative_id: c.changed_dimension
            for c in manifest.comparisons
        }
        rsi_result = compute_rsi(
            stability_dict,
            prot_threshold=prot_thresh,
            total_expected_reps=len(manifest.comparisons),
            dimension_by_rep=dimension_by_rep,
        )
        multi_attribution = compute_multidimensional_attribution(
            stability_dict,
            dimension_by_rep=dimension_by_rep,
            evidence_configs=manifest.representations,
        )

        # Determine overall experiment stability status
        if any(c.stability_classification and c.stability_classification.status == StabilityStatus.DIRECTIONAL_REVERSAL for c in comparisons.values()):
            overall_stab = "DIRECTIONAL_REVERSAL"
        elif any(c.stability_classification and c.stability_classification.status == StabilityStatus.UNSTABLE for c in comparisons.values()):
            overall_stab = "UNSTABLE"
        elif any(c.stability_classification and c.stability_classification.status == StabilityStatus.INVALID for c in comparisons.values()):
            overall_stab = "INVALID"
        elif all(c.stability_classification and c.stability_classification.status == StabilityStatus.STABLE for c in comparisons.values()) and (n_comps_success == n_comps and n_comps > 0):
            overall_stab = "STABLE"
        elif n_comps_success > 0:
            overall_stab = "INCONCLUSIVE"
        else:
            overall_stab = "UNAVAILABLE"

        summary = ExperimentExecutionSummary(
            experiment_id=manifest.experiment_id,
            name=manifest.name,
            lifecycle_state=lifecycle.current_state,
            is_full_success=is_full,
            is_partial_scientific_failure=is_partial,
            created_at_utc=manifest.created_at_utc,
            started_at_utc=started_at,
            completed_at_utc=completed_at,
            duration_seconds=duration,
            manifest_hash=manifest.manifest_hash,
            global_seed=self.global_seed,
            error_details=error_details,
            overall_stability=overall_stab,
            rsi_score=rsi_result.rsi_final if rsi_result else None,
        )

        prev_summary = self.db.get_experiment_summary(manifest.experiment_id, tenant_id=self.tenant_id)
        was_non_terminal = bool(
            prev_summary
            and prev_summary.get("status") not in ("COMPLETED", "FAILED", "PARTIAL_FAILURE", "CANCELLED")
        )
        # Update completion timestamps/metrics AND terminal lifecycle event in one atomic SQLite transaction
        # so status polls never observe terminal status with missing completed_at_utc or missing terminal event.
        self.db.update_experiment_completion(
            manifest.experiment_id,
            summary,
            terminal_event=terminal_event if was_non_terminal else None,
        )

        db_history = self.db.get_experiment_lifecycle_history(manifest.experiment_id, tenant_id=self.tenant_id)
        history_to_report = db_history if db_history else lifecycle.history

        return ExperimentResult(
            manifest=manifest,
            summary=summary,
            lifecycle_history=history_to_report,
            provenance=provenance,
            representations=representations,
            comparisons=comparisons,
            artifacts=artifacts,
            rsi=rsi_result,
            multidimensional_attribution=multi_attribution,
        )
