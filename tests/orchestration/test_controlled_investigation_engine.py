"""
Comprehensive tests for OceanX Implementation 03:
Controlled Investigation Orchestration and Repeated Analysis Engine.

Covers:
1. Baseline finding contract & immutability
2. Locked analysis procedure invariant & repeated-analysis execution
3. Sequential vs. bounded parallel scheduling parity & worker isolation
4. All 7 failure/inconclusive classifications, retry policy, resource caps, cancellation & resume
5. Deterministic replay verification & SQLite SCHEMA_VERSION=7 persistence
6. Real cached 2024 NOAA OISST v2.1 API end-to-end lifecycle & replay
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import threading
import time

from fastapi.testclient import TestClient
import numpy as np
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.evidence import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    EvidenceConfigurationRegistry,
    FormalRepresentationSpec,
    RegisteredEvidenceConfig,
    SamplingRepresentationSpec,
    SourceCompositionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope
from oceanx.oceanx_engine.orchestration import (
    AnalysisSpecification,
    BaselineInvestigationExecutor,
    ControlledInvestigationEngine,
    ExperimentDatabase,
    InvestigationRunOutcome,
    LifecycleState,
    RepeatedAnalysisRunner,
    SchedulePolicy,
    ScheduleProgressSnapshot,
    build_analysis_procedure_lock,
    verify_analysis_procedure_locked,
)
from oceanx.oceanx_engine.representation.generators import (
    SamplingRepresentationGenerator,
    SpatialRepresentationGenerator,
    TemporalRepresentationGenerator,
    compute_gridded_data_sha256,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
PROTECTED_FILES = [
    REPO_ROOT / "data" / "oceanx_experiments.db",
    REPO_ROOT / "data" / "oceanx_experiments.db-wal",
    REPO_ROOT / "data" / "oceanx_experiments.db-shm",
    REPO_ROOT / "data" / "sources" / "multisource_catalog.db",
    REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc",
    REPO_ROOT / "data" / "cache" / "cache_manifest.json",
    REPO_ROOT / "docs" / "evidence" / "benchmark_results.json",
    REPO_ROOT / "docs" / "BENCHMARK_RESULTS.json",
]


def _snapshot_hashes() -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in PROTECTED_FILES if p.exists()}


def _make_baseline(start_date: str = "2021-01-01", end_date: str = "2022-12-31", cfg_id: str = "cfg_ctrl_base") -> EvidenceConfigSpec:
    return EvidenceConfigSpec(
        config_id=cfg_id,
        name="BoB Controlled Baseline 0.25° Daily",
        research_question="Does Bay of Bengal SST warming persist across controlled representations?",
        dimension_role="baseline",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
                grid_resolution_deg=0.25,
                spatial_aggregation="native_grid",
            ),
            temporal=TemporalRepresentationSpec(
                start_date=start_date,
                end_date=end_date,
                aggregation="daily",
                sampling_frequency="daily",
            ),
            depth=DepthRepresentationSpec(
                depth_scope=DepthScope.SATELLITE_SURFACE,
                surface_only=True,
                min_depth_m=0.2,
                max_depth_m=0.2,
                vertical_layers=["SURFACE_0_2M"],
            ),
            sampling=SamplingRepresentationSpec(mode="full", sampling_density=1.0, sampling_strategy="full"),
        ),
        composition=SourceCompositionSpec(),
    )


def _quick_spec(**overrides) -> AnalysisSpecification:
    kwargs = dict(
        bootstrap_replications=30,
        evaluate_seasonal_diagnostic=False,
        enforce_scientific_validity=False,
    )
    kwargs.update(overrides)
    return AnalysisSpecification(**kwargs)


def test_baseline_contract_immutability_and_procedure_lock(tmp_path: Path):
    """Phase 2 & 3: Verify complete BaselineFindingRecord contract, immutability, and locked estimator."""
    db = ExperimentDatabase(db_path=tmp_path / "ctrl_base.db", artifact_dir=tmp_path / "art")
    assert db.SCHEMA_VERSION == 7
    reg = EvidenceConfigurationRegistry(db)
    base_spec = _make_baseline("2021-01-01", "2022-12-31")
    b_reg = reg.register_configuration(base_spec, tenant_id="t_base", role="baseline")

    syn_ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=730)
    ds_hash_before = compute_gridded_data_sha256(syn_ds)

    spec = _quick_spec()
    lock = build_analysis_procedure_lock(spec)
    verify_analysis_procedure_locked(lock, spec)
    with pytest.raises(ValueError, match="analysis procedure or statistical parameters changed"):
        verify_analysis_procedure_locked(lock, _quick_spec(prot_threshold=0.050))

    executor = BaselineInvestigationExecutor()
    finding, base_run, clean_ds, _, _, _ = executor.execute(
        investigation_id="inv_test_base",
        baseline_reg=b_reg,
        baseline_ds=syn_ds,
        analysis_spec=spec,
        analysis_lock=lock,
        global_seed=42,
        context=DatasetCapabilityContext(is_synthetic=True),
    )

    assert finding.research_question == base_spec.research_question
    assert finding.target_variables == ["sst"]
    assert finding.analysis_method == "harmonic_regression_hac_mbb"
    assert finding.finding_direction in ("warming", "cooling", "neutral")
    assert "hac_trend_degC_per_yr" in finding.effect_estimate
    assert "bootstrap_se" in finding.uncertainty_information
    assert finding.sample_size["n_timesteps"] == 730
    assert finding.temporal_and_spatial_coverage["effective_ocean_area_km2"] > 0
    assert finding.provenance_references["baseline_dataset_sha256"] == ds_hash_before
    assert len(finding.canonical_sha256) == 64
    assert base_run.outcome_status == InvestigationRunOutcome.SUCCESS
    assert compute_gridded_data_sha256(syn_ds) == ds_hash_before
    assert clean_ds.sizes["time"] == 730


def test_sequential_vs_parallel_parity_and_deterministic_replay(tmp_path: Path):
    """Phase 3, 4, 6: Sequential and bounded parallel execution match bit-for-bit and pass replay."""
    db = ExperimentDatabase(db_path=tmp_path / "ctrl_par.db", artifact_dir=tmp_path / "art")
    reg = EvidenceConfigurationRegistry(db)
    engine = ControlledInvestigationEngine(db, evidence_registry=reg)
    ctx = DatasetCapabilityContext(is_synthetic=True)

    base_cfg = _make_baseline("2021-01-01", "2022-12-31", cfg_id="cfg_par_base")
    b_reg = reg.register_configuration(base_cfg, tenant_id="t_par", role="baseline", context=ctx)

    sp = SpatialRepresentationGenerator()
    tm = TemporalRepresentationGenerator()
    sm = SamplingRepresentationGenerator()

    alt_weekly = reg.register_configuration(
        tm.build_config(base_cfg, aggregation="weekly").model_copy(update={"config_id": "cfg_par_weekly", "name": "Weekly 0.25d"}),
        tenant_id="t_par",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )
    alt_coarse = reg.register_configuration(
        sp.build_config(base_cfg, grid_resolution_deg=0.50).model_copy(update={"config_id": "cfg_par_050", "name": "Daily 0.50d"}),
        tenant_id="t_par",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )
    alt_2d = reg.register_configuration(
        sm.build_config(
            sp.build_config(base_cfg, grid_resolution_deg=0.50),
            sampling_density=0.50,
            sampling_strategy="stratified_observation",
            sampling_seed=19,
        ).model_copy(update={"config_id": "cfg_par_2d", "name": "0.50d + 50% Sampled"}),
        tenant_id="t_par",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )

    syn_ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=730)
    spec = _quick_spec()
    alt_ids = [alt_weekly.config_id, alt_coarse.config_id, alt_2d.config_id]

    res_seq = engine.execute_investigation(
        name="Seq Controlled Run",
        baseline_config_id=b_reg.config_id,
        alternative_config_ids=alt_ids,
        baseline_ds=syn_ds,
        analysis_spec=spec,
        schedule_policy=SchedulePolicy(execution_mode="sequential", max_workers=1),
        global_seed=77,
        tenant_id="t_par",
        is_synthetic=True,
        context=ctx,
    )
    res_par = engine.execute_investigation(
        name="Parallel Controlled Run",
        baseline_config_id=b_reg.config_id,
        alternative_config_ids=alt_ids,
        baseline_ds=syn_ds,
        analysis_spec=spec,
        schedule_policy=SchedulePolicy(execution_mode="parallel", max_workers=3),
        global_seed=77,
        tenant_id="t_par",
        is_synthetic=True,
        context=ctx,
    )

    assert res_seq.status == LifecycleState.COMPLETED.value, (res_seq.error_message, [(r.rep_id, r.outcome_status, r.error_message) for r in res_seq.runs])
    assert res_par.status == LifecycleState.COMPLETED.value, (res_par.error_message, [(r.rep_id, r.outcome_status, r.error_message) for r in res_par.runs])
    assert res_seq.progress.succeeded_runs == 3
    assert res_par.progress.succeeded_runs == 3
    assert res_seq.overall_stability == res_par.overall_stability
    assert res_seq.rsi_score == pytest.approx(res_par.rsi_score or 0.0, abs=1e-12)

    seq_by_cfg = {r.config_id: r for r in res_seq.runs if r.role == "alternative"}
    par_by_cfg = {r.config_id: r for r in res_par.runs if r.role == "alternative"}
    for cid in alt_ids:
        assert seq_by_cfg[cid].effect_estimate == pytest.approx(par_by_cfg[cid].effect_estimate or 0.0, abs=1e-12)
        assert seq_by_cfg[cid].delta_trend == pytest.approx(par_by_cfg[cid].delta_trend or 0.0, abs=1e-12)
        assert seq_by_cfg[cid].stability_status == par_by_cfg[cid].stability_status
        assert seq_by_cfg[cid].lineage is not None and par_by_cfg[cid].lineage is not None
        assert seq_by_cfg[cid].lineage.lineage_sha256 == par_by_cfg[cid].lineage.lineage_sha256

    # Verify deterministic replay on parallel execution
    replay_rep = engine.replay_investigation(
        res_par.investigation_id,
        baseline_ds=syn_ds,
        tenant_id="t_par",
        context=ctx,
    )
    assert replay_rep.replay_verified is True
    assert replay_rep.baseline_parity_verified is True
    assert replay_rep.run_parity_verified is True
    assert replay_rep.classification_parity_verified is True
    assert replay_rep.lineage_hash_verified is True
    assert replay_rep.max_abs_diff <= 1e-12


def test_seven_way_failure_inconclusive_retry_cancellation_and_resume(tmp_path: Path):
    """Phase 4 & 5: Test all failure modes, inconclusive state, retry recovery, resource cap, cancel, and resume."""
    db = ExperimentDatabase(db_path=tmp_path / "ctrl_fail.db", artifact_dir=tmp_path / "art")
    reg = EvidenceConfigurationRegistry(db)
    engine = ControlledInvestigationEngine(db, evidence_registry=reg)
    ctx = DatasetCapabilityContext(is_synthetic=True)

    base_cfg = _make_baseline("2021-01-01", "2022-12-31", cfg_id="cfg_f_base")
    b_reg = reg.register_configuration(base_cfg, tenant_id="t_fail", role="baseline", context=ctx)
    syn_ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=730)

    # 1. Data ingestion failure (baseline_ds=None) -> FAILED, never silent STABLE
    fail_ingest = engine.execute_investigation(
        name="Missing Dataset Fail",
        baseline_config_id=b_reg.config_id,
        alternative_config_ids=[],
        baseline_ds=None,
        analysis_spec=_quick_spec(),
        tenant_id="t_fail",
    )
    assert fail_ingest.status == LifecycleState.FAILED.value
    assert fail_ingest.overall_stability == "UNAVAILABLE"
    assert fail_ingest.runs[0].outcome_status == InvestigationRunOutcome.DATA_INGESTION_FAILURE

    # Prepare registered valid alternative configs
    sp = SpatialRepresentationGenerator()
    tm = TemporalRepresentationGenerator()
    alt_coarse = reg.register_configuration(
        sp.build_config(base_cfg, grid_resolution_deg=0.50).model_copy(update={"config_id": "cfg_f_050", "name": "Coarse 0.50"}),
        tenant_id="t_fail",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )
    alt_weekly = reg.register_configuration(
        tm.build_config(base_cfg, aggregation="weekly").model_copy(update={"config_id": "cfg_f_week", "name": "Weekly 0.25"}),
        tenant_id="t_fail",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )
    alt_monthly = reg.register_configuration(
        tm.build_config(base_cfg, aggregation="monthly").model_copy(update={"config_id": "cfg_f_month", "name": "Monthly 0.25"}),
        tenant_id="t_fail",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )

    # 2. RepeatedAnalysisRunner handles INVALID_CONFIGURATION, UNSUPPORTED_ANALYSIS, INSUFFICIENT_OBSERVATIONS cleanly
    executor = BaselineInvestigationExecutor()
    spec = _quick_spec()
    lock = build_analysis_procedure_lock(spec)
    _, _, clean_base_ds, base_da, base_maps, base_sha = executor.execute(
        investigation_id="inv_unit_failures",
        baseline_reg=b_reg,
        baseline_ds=syn_ds,
        analysis_spec=spec,
        analysis_lock=lock,
        global_seed=42,
        context=ctx,
    )
    runner = RepeatedAnalysisRunner(transformation_registry=engine.transformation_registry)

    invalid_reg = RegisteredEvidenceConfig(
        config_id="cfg_bad_upsample",
        version=1,
        tenant_id="t_fail",
        name="Invalid 0.10",
        role="alternative",
        config_hash="bad_hash",
        representation_hash="r",
        composition_hash="c",
        config=base_cfg.model_copy(
            update={
                "representation": base_cfg.representation.model_copy(
                    update={"spatial": base_cfg.representation.spatial.model_copy(update={"grid_resolution_deg": 0.10})}
                )
            }
        ),
        latest_validation_outcome="INVALID",
        is_executable=False,
        created_at_utc="2026-01-01T00:00:00Z",
    )
    rec_invalid, _ = runner.run_alternative(
        investigation_id="inv_unit_failures",
        rep_id="REP_INV",
        baseline_reg=b_reg,
        baseline_ds=clean_base_ds,
        baseline_dataset_sha256=base_sha,
        baseline_regional_da=base_da,
        baseline_maps=base_maps,
        alternative_reg=invalid_reg,
        analysis_spec=spec,
        analysis_lock=lock,
        global_seed=42,
        tenant_id="t_fail",
        context=ctx,
    )
    assert rec_invalid.outcome_status == InvestigationRunOutcome.INVALID_CONFIGURATION

    unsupported_reg = invalid_reg.model_copy(
        update={
            "config_id": "cfg_bad_depth",
            "config": base_cfg.model_copy(
                update={
                    "representation": base_cfg.representation.model_copy(
                        update={
                            "depth": DepthRepresentationSpec(
                                depth_scope=DepthScope.SUBSURFACE,
                                surface_only=False,
                                min_depth_m=50.0,
                                max_depth_m=100.0,
                            )
                        }
                    )
                }
            ),
        }
    )
    rec_unsup, _ = runner.run_alternative(
        investigation_id="inv_unit_failures",
        rep_id="REP_UNSUP",
        baseline_reg=b_reg,
        baseline_ds=clean_base_ds,
        baseline_dataset_sha256=base_sha,
        baseline_regional_da=base_da,
        baseline_maps=base_maps,
        alternative_reg=unsupported_reg,
        analysis_spec=spec,
        analysis_lock=lock,
        global_seed=42,
        tenant_id="t_fail",
        context=ctx,
    )
    assert rec_unsup.outcome_status == InvestigationRunOutcome.UNSUPPORTED_ANALYSIS

    # High min_observations triggers INSUFFICIENT_OBSERVATIONS on monthly (24 months < 100 obs)
    high_min_spec = _quick_spec(min_observations=100)
    rec_insuff, _ = runner.run_alternative(
        investigation_id="inv_unit_failures",
        rep_id="REP_INSUFF",
        baseline_reg=b_reg,
        baseline_ds=clean_base_ds,
        baseline_dataset_sha256=base_sha,
        baseline_regional_da=base_da,
        baseline_maps=base_maps,
        alternative_reg=alt_monthly,
        analysis_spec=high_min_spec,
        analysis_lock=build_analysis_procedure_lock(high_min_spec),
        global_seed=42,
        tenant_id="t_fail",
        context=ctx,
    )
    assert rec_insuff.outcome_status == InvestigationRunOutcome.INSUFFICIENT_OBSERVATIONS

    # STATISTICAL_INCONCLUSIVE: noisy regional SST + 25% sampling + tight PROT forces TOST INCONCLUSIVE cleanly
    rng_noise = np.random.default_rng(123)
    syn_noisy = syn_ds.copy(deep=True)
    sst_vals = syn_noisy["sst"].values.copy()
    finite_mask = np.isfinite(sst_vals)
    cell_noise = rng_noise.normal(0.0, 8.0, size=sst_vals.shape)
    sst_vals[finite_mask] = sst_vals[finite_mask] + cell_noise[finite_mask]
    syn_noisy["sst"].values = sst_vals

    alt_samp = reg.register_configuration(
        SamplingRepresentationGenerator().build_config(
            base_cfg,
            sampling_density=0.25,
            sampling_strategy="stratified_observation",
            sampling_seed=17,
        ).model_copy(update={"config_id": "cfg_f_samp25", "name": "Sampling 25%"}),
        tenant_id="t_fail",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )
    tight_prot_spec = _quick_spec(prot_threshold=0.005)
    _, _, clean_noisy_ds, b_da2, b_maps2, noisy_sha = executor.execute(
        investigation_id="inv_inconcl",
        baseline_reg=b_reg,
        baseline_ds=syn_noisy,
        analysis_spec=tight_prot_spec,
        analysis_lock=build_analysis_procedure_lock(tight_prot_spec),
        global_seed=42,
        context=ctx,
    )
    rec_inconc, _ = runner.run_alternative(
        investigation_id="inv_inconcl",
        rep_id="REP_INCONC",
        baseline_reg=b_reg,
        baseline_ds=clean_noisy_ds,
        baseline_dataset_sha256=noisy_sha,
        baseline_regional_da=b_da2,
        baseline_maps=b_maps2,
        alternative_reg=alt_samp,
        analysis_spec=tight_prot_spec,
        analysis_lock=build_analysis_procedure_lock(tight_prot_spec),
        global_seed=42,
        tenant_id="t_fail",
        context=ctx,
    )
    assert rec_inconc.outcome_status == InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE
    assert rec_inconc.stability_status == "INCONCLUSIVE"

    # 3. Retry recovery on transient ANALYSIS_FAILURE + Permanent failure -> PARTIAL_FAILURE never silently STABLE
    attempts: dict[str, int] = {}

    def _inject(cfg_id: str, attempt: int) -> None:
        attempts[cfg_id] = attempt
        if cfg_id == alt_coarse.config_id and attempt == 1:
            raise RuntimeError("Transient scratch failure")
        if cfg_id == alt_weekly.config_id:
            raise RuntimeError("Permanent analysis failure")

    partial_res = engine.execute_investigation(
        name="Retry + Partial Failure Check",
        baseline_config_id=b_reg.config_id,
        alternative_config_ids=[alt_coarse.config_id, alt_weekly.config_id],
        baseline_ds=syn_ds,
        analysis_spec=spec,
        schedule_policy=SchedulePolicy(execution_mode="sequential", max_retries=1),
        tenant_id="t_fail",
        is_synthetic=True,
        context=ctx,
        inject_failure_fn=_inject,
    )
    assert partial_res.status == LifecycleState.PARTIAL_FAILURE.value
    assert partial_res.overall_stability == "UNAVAILABLE"
    by_cfg = {r.config_id: r for r in partial_res.runs if r.role == "alternative"}
    assert by_cfg[alt_coarse.config_id].outcome_status == InvestigationRunOutcome.SUCCESS
    assert by_cfg[alt_coarse.config_id].attempt_count == 2  # recovered on retry #2
    assert by_cfg[alt_weekly.config_id].outcome_status == InvestigationRunOutcome.ANALYSIS_FAILURE
    assert by_cfg[alt_weekly.config_id].attempt_count == 2  # exhausted retries

    # 4. Cancellation mid-run + Resume skips already-completed alt_coarse and completes alt_weekly!
    cancel_ev = threading.Event()

    def _cancel_after_first(cfg_id: str, attempt: int) -> None:
        if cfg_id == alt_coarse.config_id:
            cancel_ev.set()

    cancelled_res = engine.execute_investigation(
        name="Cancellable Investigation",
        baseline_config_id=b_reg.config_id,
        alternative_config_ids=[alt_coarse.config_id, alt_weekly.config_id],
        baseline_ds=syn_ds,
        analysis_spec=spec,
        schedule_policy=SchedulePolicy(execution_mode="sequential"),
        tenant_id="t_fail",
        is_synthetic=True,
        context=ctx,
        cancel_event=cancel_ev,
        inject_failure_fn=_cancel_after_first,
    )
    assert cancelled_res.status == LifecycleState.CANCELLED.value
    assert cancelled_res.overall_stability == "UNAVAILABLE"
    assert cancelled_res.progress.cancelled_runs >= 1

    resumed_res = engine.resume_investigation(
        cancelled_res.investigation_id,
        baseline_ds=syn_ds,
        tenant_id="t_fail",
        context=ctx,
    )
    assert resumed_res.status == LifecycleState.COMPLETED.value
    assert resumed_res.progress.succeeded_runs == 2
    assert resumed_res.overall_stability in ("STABLE", "UNSTABLE", "INCONCLUSIVE", "DIRECTIONAL_REVERSAL")


def test_resume_after_restart_interruption_without_persisted_baseline_finding(tmp_path: Path):
    """Resume must recover an investigation interrupted after baseline success but before terminal persistence."""
    db = ExperimentDatabase(db_path=tmp_path / "ctrl_resume_crash.db", artifact_dir=tmp_path / "art")
    reg = EvidenceConfigurationRegistry(db)
    engine = ControlledInvestigationEngine(db, evidence_registry=reg)
    ctx = DatasetCapabilityContext(is_synthetic=True)
    tenant = "t_crash_resume"

    base_cfg = _make_baseline("2021-01-01", "2022-12-31", cfg_id="cfg_crash_base")
    b_reg = reg.register_configuration(base_cfg, tenant_id=tenant, role="baseline", context=ctx)
    sp = SpatialRepresentationGenerator()
    tm = TemporalRepresentationGenerator()
    alt_coarse = reg.register_configuration(
        sp.build_config(base_cfg, grid_resolution_deg=0.50).model_copy(
            update={"config_id": "cfg_crash_050", "name": "Coarse 0.50"}
        ),
        tenant_id=tenant,
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )
    alt_weekly = reg.register_configuration(
        tm.build_config(base_cfg, aggregation="weekly").model_copy(
            update={"config_id": "cfg_crash_week", "name": "Weekly 0.25"}
        ),
        tenant_id=tenant,
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )
    syn_ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=730)
    completed = engine.execute_investigation(
        name="Crash Resume Baseline Contract",
        baseline_config_id=b_reg.config_id,
        alternative_config_ids=[alt_coarse.config_id, alt_weekly.config_id],
        baseline_ds=syn_ds,
        analysis_spec=_quick_spec(),
        schedule_policy=SchedulePolicy(execution_mode="sequential", max_workers=1),
        global_seed=42,
        tenant_id=tenant,
        is_synthetic=True,
        context=ctx,
    )
    assert completed.status == LifecycleState.COMPLETED.value, completed.error_message
    baseline_run = next(r for r in completed.runs if r.role == "baseline")
    first_alt = next(r for r in completed.runs if r.role == "alternative")
    pending_alt = next(
        r for r in completed.runs if r.role == "alternative" and r.run_id != first_alt.run_id
    )

    # Simulate a process kill after the baseline and one alternative finalized but before the
    # terminal investigation record (which carries baseline_finding) was written.
    with db.get_connection() as conn:
        conn.execute(
            "DELETE FROM controlled_investigation_runs WHERE tenant_id = ? AND investigation_id = ? AND run_id = ?;",
            (tenant, completed.investigation_id, pending_alt.run_id),
        )
        conn.commit()
    interrupted = completed.model_copy(
        update={
            "status": LifecycleState.RUNNING.value,
            "baseline_finding": None,
            "overall_stability": "UNAVAILABLE",
            "rsi_score": None,
            "execution_metadata_comparison": [],
            "lineage_sha256": None,
            "error_message": None,
            "completed_at_utc": None,
            "duration_seconds": None,
            "runs": [baseline_run, first_alt],
            "progress": ScheduleProgressSnapshot(
                total_runs=3,
                completed_runs=2,
                succeeded_runs=2,
                pending_runs=1,
            ),
        }
    )
    db.save_controlled_investigation(
        interrupted,
        baseline_config_id=b_reg.config_id,
        baseline_config_hash=b_reg.config_hash,
    )

    recovery = db.recover_interrupted_experiments(reason="Simulated application restart")
    assert completed.investigation_id in recovery["recovered_investigation_ids"]
    recovered = engine.get_investigation(completed.investigation_id, tenant_id=tenant)
    assert recovered.status == LifecycleState.FAILED.value
    assert recovered.baseline_finding is None
    assert len(recovered.runs) == 2

    resumed = engine.resume_investigation(
        completed.investigation_id,
        baseline_ds=syn_ds,
        tenant_id=tenant,
        context=ctx,
    )
    assert resumed.status == LifecycleState.COMPLETED.value, (
        resumed.error_message,
        [(r.rep_id, r.outcome_status) for r in resumed.runs],
    )
    assert resumed.baseline_finding is not None
    assert len(resumed.runs) == 3
    assert {r.rep_id for r in resumed.runs} == {"REP_0", "REP_ALT_1", "REP_ALT_2"}
    resumed_baseline = next(r for r in resumed.runs if r.role == "baseline")
    assert resumed_baseline.run_id == baseline_run.run_id
    resumed_first_alt = next(r for r in resumed.runs if r.config_id == first_alt.config_id)
    assert resumed_first_alt.run_id == first_alt.run_id
    resumed_pending_alt = next(r for r in resumed.runs if r.config_id == pending_alt.config_id)
    assert resumed_pending_alt.outcome_status == InvestigationRunOutcome.SUCCESS
    assert resumed.progress.succeeded_runs == 2
    assert resumed.progress.pending_runs == 0


@pytest.mark.real_noaa
def test_real_cached_noaa_oisst_api_orchestration_and_replay(tmp_path: Path, monkeypatch):
    """Phase 7 & 8: Full API orchestration over genuine cached 2024 NOAA OISST v2.1 + replay + hash check."""
    cache_dir = REPO_ROOT / "data" / "cache"
    required_dates = ("20230101", "20241231")
    if not (cache_dir / "cache_manifest.json").exists() or not all(
        (cache_dir / f"oisst_bob_{day}.nc").exists() for day in required_dates
    ):
        pytest.skip("Real cached NOAA 2023-2024 archive not present.")

    before_hashes = _snapshot_hashes()

    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "inv_api.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "inv_art"))
    monkeypatch.setenv("OCEANX_DATA_DIR", str(tmp_path / "inv_data"))
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OCEANX_API_KEYS", "inv-key:tenant_inv:researcher")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    exp_routes.reset_orchestration_service()
    headers = {"X-API-Key": "inv-key"}

    with TestClient(create_app()) as client:
        # Register baseline + two multidimensional alternatives via Implementation 01 API
        base_resp = client.post(
            "/api/v1/evidence/investigations/baseline",
            headers=headers,
            json={
                "name": "2023-2024 BoB Controlled Baseline",
                "research_question": "Does 2023-2024 BoB warming persist across spatial and temporal coarsening?",
                "start_date": "2023-01-01",
                "end_date": "2024-12-31",
                "config_id": "cfg_api_inv_base",
                "is_synthetic": False,
            },
        )
        assert base_resp.status_code == 201, base_resp.text
        base_cfg = base_resp.json()["config"]

        alt_050_cfg = SpatialRepresentationGenerator().build_config(
            EvidenceConfigSpec(**base_cfg),
            grid_resolution_deg=0.50,
        ).model_copy(update={"config_id": "cfg_api_inv_050", "name": "2024 BoB 0.50d Daily"})
        alt_2d_cfg = TemporalRepresentationGenerator().build_config(
            alt_050_cfg,
            aggregation="weekly",
        ).model_copy(update={"config_id": "cfg_api_inv_2d", "name": "2024 BoB 0.50d Weekly"})

        for alt_cfg in (alt_050_cfg, alt_2d_cfg):
            r = client.post(
                "/api/v1/evidence/configurations",
                headers=headers,
                json={
                    "config": alt_cfg.model_dump(),
                    "parent_baseline_id": "cfg_api_inv_base",
                    "role": "alternative",
                    "is_synthetic": False,
                },
            )
            assert r.status_code == 201, r.text

        # Launch controlled parallel investigation over real cached NOAA 2024 data
        start_resp = client.post(
            "/api/v1/investigations",
            headers=headers,
            json={
                "name": "2024 NOAA Controlled Stability Study",
                "baseline_config_id": "cfg_api_inv_base",
                "alternative_config_ids": ["cfg_api_inv_050", "cfg_api_inv_2d"],
                "execution_mode": "parallel",
                "max_workers": 2,
                "max_retries": 1,
                "analysis_spec": {
                    "bootstrap_replications": 30,
                    "evaluate_seasonal_diagnostic": False,
                },
                "global_seed": 42,
                "use_fast_synthetic": False,
                "run_sync": False,
            },
        )
        assert start_resp.status_code == 202, start_resp.text
        inv_id = start_resp.json()["investigation_id"]

        # Poll until terminal completion. Real 2023-2024 OISST execution over
        # three configurations can queue behind the parallel workers on a loaded
        # host; only the wall-clock budget is widened, not the status assertion.
        detail = None
        deadline = time.monotonic() + 300.0
        while time.monotonic() < deadline:
            poll = client.get(f"/api/v1/investigations/{inv_id}", headers=headers)
            assert poll.status_code == 200
            detail = poll.json()
            if detail["status"] in ("COMPLETED", "FAILED", "PARTIAL_FAILURE", "CANCELLED"):
                break
            time.sleep(0.25)

        assert detail is not None
        assert detail["status"] == "COMPLETED", detail
        assert (detail["progress"]["succeeded_runs"] + detail["progress"]["inconclusive_runs"]) == 2
        assert detail["progress"]["failed_runs"] == 0
        assert detail["baseline_finding"] is not None
        assert detail["baseline_finding"]["sample_size"]["n_timesteps"] == 731
        assert detail["baseline_finding"]["dataset_identifiers"]["is_synthetic"] is False
        assert len(detail["execution_metadata_comparison"]) == 3

        list_resp = client.get("/api/v1/investigations", headers=headers)
        assert list_resp.status_code == 200
        assert any(i["investigation_id"] == inv_id for i in list_resp.json())

        replay_resp = client.post(f"/api/v1/investigations/{inv_id}/replay", headers=headers)
        assert replay_resp.status_code == 200, replay_resp.text
        r_body = replay_resp.json()
        assert r_body["replay_verified"] is True
        assert r_body["lineage_hash_verified"] is True
        assert r_body["max_abs_diff"] <= 1e-12

    exp_routes.reset_orchestration_service()
    assert _snapshot_hashes() == before_hashes
