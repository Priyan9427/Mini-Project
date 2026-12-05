"""
Backend Orchestration P0 Remediation Regression Tests:
1. Controlled investigation startup recovery (idempotence, concurrency, partial/corrupted rows, SDR-009 preservation).
2. Worker semaphore timeout enforcement (acquire, timeout, no execution after timeout, exception/cancellation release, max concurrency).
3. Investigation replay persistence & 11-section report integration (SQLite persistence, restart reload, history, failure diagnostics, idempotent API retries, original/SDR-009 immutability).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time
from typing import Any, Dict, List

from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.schemas import ControlledInvestigationCreateRequest
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.evidence import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    EvidenceConfigurationRegistry,
    FormalRepresentationSpec,
    SamplingRepresentationSpec,
    SourceCompositionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import DepthScope
from oceanx.oceanx_engine.orchestration import (
    AlternativeRunRecord,
    AnalysisProcedureLock,
    AnalysisSpecification,
    BaselineFindingRecord,
    ControlledInvestigationEngine,
    ControlledInvestigationResult,
    ExperimentDatabase,
    InvestigationRunOutcome,
    LifecycleState,
    SchedulePolicy,
    ScheduleProgressSnapshot,
)
from oceanx.oceanx_engine.representation.generators import (
    SpatialRepresentationGenerator,
    TemporalRepresentationGenerator,
)
from oceanx.oceanx_engine.stability import analyze_controlled_investigation_stability


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_base_spec(cfg_id: str = "cfg_p0_base", start: str = "2021-01-01", end: str = "2022-12-31") -> EvidenceConfigSpec:
    return EvidenceConfigSpec(
        config_id=cfg_id,
        name="BoB P0 Baseline 0.25d Daily",
        research_question="Does BoB SST warming persist across controlled representations?",
        dimension_role="baseline",
        representation=FormalRepresentationSpec(
            spatial=SpatialRepresentationSpec(
                bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
                grid_resolution_deg=0.25,
                spatial_aggregation="native_grid",
            ),
            temporal=TemporalRepresentationSpec(
                start_date=start,
                end_date=end,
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


def _wait_terminal(svc: OrchestrationService, inv_id: str, tenant_id: str = "t_p0", timeout_s: float = 10.0) -> ControlledInvestigationResult:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        inv = svc.get_controlled_investigation(inv_id, tenant_id=tenant_id)
        if inv.status in ("COMPLETED", "FAILED", "PARTIAL_FAILURE", "CANCELLED"):
            return inv
        time.sleep(0.05)
    return svc.get_controlled_investigation(inv_id, tenant_id=tenant_id)


def _make_stub_investigation(
    inv_id: str,
    *,
    status: str,
    tenant_id: str = "t_rec",
    overall_stability: str = "UNAVAILABLE",
    rsi_score: float | None = None,
    runs: List[AlternativeRunRecord] | None = None,
    alt_ids: List[str] | None = None,
) -> ControlledInvestigationResult:
    ts = _now_iso()
    run_list = list(runs or [])
    a_ids = list(alt_ids or ["cfg_alt_1"])
    return ControlledInvestigationResult(
        investigation_id=inv_id,
        name=f"Investigation {inv_id}",
        research_question="Does BoB SST warming persist?",
        tenant_id=tenant_id,
        status=status,
        execution_mode="sequential",
        baseline_config_id="cfg_base",
        alternative_config_ids=a_ids,
        schedule_policy=SchedulePolicy(),
        progress=ScheduleProgressSnapshot(
            total_runs=1 + len(a_ids),
            completed_runs=len(run_list),
            pending_runs=max(0, 1 + len(a_ids) - len(run_list)),
        ),
        analysis_lock=AnalysisProcedureLock(
            lock_hash="lock_p0",
            analysis_version="v1",
            model_specification="harmonic_regression",
            uncertainty_method="mbb",
            statistical_parameters={"prot_threshold": 0.010},
        ),
        runs=run_list,
        overall_stability=overall_stability,
        rsi_score=rsi_score,
        is_synthetic=True,
        global_seed=42,
        created_at_utc=ts,
        started_at_utc=ts,
        completed_at_utc=ts if status in ("COMPLETED", "FAILED", "PARTIAL_FAILURE", "CANCELLED") else None,
    )


# ---------------------------------------------------------------------------
# 1. Controlled Investigation Startup Recovery Tests
# ---------------------------------------------------------------------------


def test_recovery_interrupted_and_terminal_states_idempotent(tmp_path: Path) -> None:
    """Interrupted QUEUED/RUNNING/CANCELLING investigations reconcile safely; COMPLETED stays unchanged; repeat recovery is idempotent."""
    db = ExperimentDatabase(db_path=tmp_path / "rec1.db", artifact_dir=tmp_path / "art")

    inv_queued = _make_stub_investigation("inv_queued", status=LifecycleState.QUEUED.value)
    inv_running = _make_stub_investigation("inv_running", status=LifecycleState.RUNNING.value)
    inv_cancelling = _make_stub_investigation("inv_cancelling", status=LifecycleState.CANCELLING.value)
    inv_completed = _make_stub_investigation(
        "inv_completed",
        status=LifecycleState.COMPLETED.value,
        overall_stability="STABLE",
        rsi_score=0.95,
    )

    for inv in (inv_queued, inv_running, inv_cancelling, inv_completed):
        db.save_controlled_investigation(inv, baseline_config_id="cfg_base", baseline_config_hash="h_base")

    res1 = db.recover_interrupted_experiments(reason="Simulated unclean shutdown")
    assert res1["recovered_investigation_count"] == 3
    assert set(res1["recovered_investigation_ids"]) == {"inv_queued", "inv_running", "inv_cancelling"}

    r_q = ControlledInvestigationResult.model_validate_json(db.get_controlled_investigation("t_rec", "inv_queued")["result_json"])
    r_r = ControlledInvestigationResult.model_validate_json(db.get_controlled_investigation("t_rec", "inv_running")["result_json"])
    r_c = ControlledInvestigationResult.model_validate_json(db.get_controlled_investigation("t_rec", "inv_cancelling")["result_json"])
    r_done = ControlledInvestigationResult.model_validate_json(db.get_controlled_investigation("t_rec", "inv_completed")["result_json"])

    assert r_q.status == LifecycleState.FAILED.value
    assert r_q.overall_stability == "UNAVAILABLE"
    assert r_q.completed_at_utc is not None
    assert "QUEUED" in (r_q.error_message or "")

    assert r_r.status == LifecycleState.FAILED.value
    assert r_r.overall_stability == "UNAVAILABLE"
    assert r_r.completed_at_utc is not None
    assert "RUNNING" in (r_r.error_message or "")

    assert r_c.status == LifecycleState.CANCELLED.value
    assert r_c.overall_stability == "UNAVAILABLE"
    assert r_c.completed_at_utc is not None

    # Completed investigation untouched
    assert r_done.model_dump_json() == inv_completed.model_dump_json()

    # Repeated recovery must be strictly idempotent
    res2 = db.recover_interrupted_experiments(reason="Second restart")
    assert res2["recovered_investigation_count"] == 0
    assert res2["recovered_investigation_ids"] == []
    assert (
        ControlledInvestigationResult.model_validate_json(
            db.get_controlled_investigation("t_rec", "inv_running")["result_json"]
        ).model_dump_json()
        == r_r.model_dump_json()
    )


def test_recovery_partial_runs_and_sdr009_metadata_preserved(tmp_path: Path) -> None:
    """Interrupted RUNNING investigation with persisted child runs merges runs and preserves SDR-009 SE metadata verbatim."""
    db = ExperimentDatabase(db_path=tmp_path / "rec_partial.db", artifact_dir=tmp_path / "art")
    reg = EvidenceConfigurationRegistry(db)
    ctx = DatasetCapabilityContext(is_synthetic=True)

    base_spec = _make_base_spec("cfg_rec_base")
    b_reg = reg.register_configuration(base_spec, tenant_id="t_rec", role="baseline", context=ctx)
    alt_weekly_spec = TemporalRepresentationGenerator().build_config(base_spec, aggregation="weekly").model_copy(
        update={"config_id": "cfg_rec_weekly"}
    )
    alt_reg = reg.register_configuration(
        alt_weekly_spec,
        tenant_id="t_rec",
        role="alternative",
        parent_baseline_id=b_reg.config_id,
        context=ctx,
    )

    ts = _now_iso()
    bf = BaselineFindingRecord(
        finding_id="f_base",
        investigation_id="inv_part",
        research_question=base_spec.research_question,
        dataset_identifiers={"dataset_id": "noaa_oisst", "dataset_sha256": "sha_b"},
        evidence_configuration={
            "config_id": b_reg.config_id,
            "temporal_aggregation": "daily",
            "spatial_resolution_deg": 0.25,
            "sampling_density": 1.0,
            "depth_scope": "satellite_surface",
            "included_sources": ["noaa_oisst"],
            "bounding_box": {"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
        },
        statistical_parameters={"prot_threshold": 0.010},
        finding_direction="warming",
        effect_estimate={"effective_trend_degC_per_yr": 0.020},
        uncertainty_information={
            "bootstrap_se": 0.050,
            "bootstrap_ci_95_lower": -0.078,
            "bootstrap_ci_95_upper": 0.118,
            "hac_p_value": 0.01,
        },
        sample_size={"n_timesteps": 730},
    )

    # Simulate crash while DB header says RUNNING with empty runs[], while 2 runs already persisted to controlled_investigation_runs
    stub = _make_stub_investigation(
        "inv_part",
        status=LifecycleState.RUNNING.value,
        runs=[],
        alt_ids=[alt_reg.config_id, "cfg_rec_spatial_unfinished"],
    ).model_copy(update={"baseline_config_id": b_reg.config_id, "baseline_finding": bf})
    db.save_controlled_investigation(stub, baseline_config_id=b_reg.config_id, baseline_config_hash=b_reg.config_hash)

    base_run = AlternativeRunRecord(
        run_id="run_b0",
        investigation_id="inv_part",
        rep_id="REP_0",
        role="baseline",
        config_id=b_reg.config_id,
        config_version=1,
        config_hash=b_reg.config_hash,
        outcome_status=InvestigationRunOutcome.SUCCESS,
        stability_status="STABLE",
        finding_direction="warming",
        effect_estimate=0.020,
        delta_trend=0.0,
        uncertainty_se=0.050,
        sample_size=730,
        started_at_utc=ts,
        completed_at_utc=ts,
    )
    cross_run = AlternativeRunRecord(
        run_id="run_alt1",
        investigation_id="inv_part",
        rep_id="REP_ALT_1",
        role="alternative",
        config_id=alt_reg.config_id,
        config_version=1,
        config_hash=alt_reg.config_hash,
        parent_config_id=b_reg.config_id,
        changed_dimensions=["temporal"],
        outcome_status=InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE,
        stability_status="INCONCLUSIVE",
        finding_direction="warming",
        effect_estimate=0.016,
        delta_trend=-0.004,
        uncertainty_se=0.055,
        paired_se=0.0010,
        effective_se=0.0750,
        independent_se_diff=0.0750,
        se_method="independent",
        paired_ci_90=[-0.12736, 0.11936],
        paired_ci_95=[-0.150997, 0.142997],
        tost_p_value=0.4681,
        sample_size=104,
        started_at_utc=ts,
        completed_at_utc=ts,
    )
    db.save_controlled_investigation_run(base_run, tenant_id="t_rec")
    db.save_controlled_investigation_run(cross_run, tenant_id="t_rec")

    rec = db.recover_interrupted_experiments(reason="Simulated worker kill")
    assert rec["recovered_investigation_count"] == 1

    row = db.get_controlled_investigation("t_rec", "inv_part")
    assert row is not None
    recovered = ControlledInvestigationResult.model_validate_json(row["result_json"])
    assert recovered.status == LifecycleState.FAILED.value
    assert recovered.overall_stability == "UNAVAILABLE"
    assert len(recovered.runs) == 2
    assert recovered.progress.completed_runs == 2
    assert recovered.progress.pending_runs == 1

    alt_rec = next(r for r in recovered.runs if r.rep_id == "REP_ALT_1")
    assert alt_rec.paired_se == pytest.approx(0.0010, abs=1e-12)
    assert alt_rec.effective_se == pytest.approx(0.0750, abs=1e-12)
    assert alt_rec.independent_se_diff == pytest.approx(0.0750, abs=1e-12)
    assert alt_rec.se_method == "independent"
    assert alt_rec.paired_ci_95 == pytest.approx([-0.150997, 0.142997], abs=1e-12)

    # SDR-009 profile recomputation on recovered record still uses effective_se=0.0750 (NOT paired_se=0.0010)
    prof = analyze_controlled_investigation_stability(
        recovered,
        config_lookup={b_reg.config_id: b_reg.config, alt_reg.config_id: alt_reg.config},
    )
    assert prof.supporting_comparisons[0].effective_se == pytest.approx(0.0750, abs=1e-12)
    assert prof.supporting_comparisons[0].se_method == "independent"


def test_recovery_corrupted_and_partial_payload_and_concurrent_calls(tmp_path: Path) -> None:
    """Corrupted/partial result_json gets explicit diagnostic state; concurrent recovery is serialized and race-free."""
    db_path = tmp_path / "rec_corrupt_conc.db"
    db = ExperimentDatabase(db_path=db_path, artifact_dir=tmp_path / "art")

    # Insert 1 valid interrupted row and 1 corrupted-JSON RUNNING row
    inv_valid = _make_stub_investigation("inv_conc_valid", status=LifecycleState.RUNNING.value)
    inv_corrupt = _make_stub_investigation("inv_conc_corrupt", status=LifecycleState.RUNNING.value)
    db.save_controlled_investigation(inv_valid, baseline_config_id="cfg_base", baseline_config_hash="h_base")
    db.save_controlled_investigation(inv_corrupt, baseline_config_id="cfg_base", baseline_config_hash="h_base")

    with db.get_connection() as conn:
        conn.execute(
            "UPDATE controlled_investigations SET result_json = '{broken_json' WHERE investigation_id = 'inv_conc_corrupt';"
        )
        conn.commit()

    def _run_rec(_: int) -> Dict[str, Any]:
        local_db = ExperimentDatabase(db_path=db_path, artifact_dir=tmp_path / "art")
        return local_db.recover_interrupted_experiments(reason="Concurrent startup")

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(_run_rec, range(4)))

    total_recovered = sum(r["recovered_investigation_count"] for r in results)
    assert total_recovered == 2

    corrupt_row = db.get_controlled_investigation("t_rec", "inv_conc_corrupt")
    assert corrupt_row is not None
    assert corrupt_row["status"] == LifecycleState.FAILED.value
    assert corrupt_row["overall_stability"] == "UNAVAILABLE"
    assert "corrupted" in (corrupt_row["error_message"] or "").lower()


def test_recovery_skips_active_in_memory_investigation(tmp_path: Path) -> None:
    """Active in-memory investigation in OrchestrationService is not marked failed by startup recovery."""
    svc = OrchestrationService(db_path=tmp_path / "rec_active.db", artifact_dir=tmp_path / "art", max_workers=1)
    try:
        inv = _make_stub_investigation("inv_live", status=LifecycleState.RUNNING.value)
        svc.db.save_controlled_investigation(inv, baseline_config_id="cfg_base", baseline_config_hash="h_base")
        with svc._lock:
            svc._active_investigations["inv_live"] = {"thread": threading.current_thread(), "cancel_event": threading.Event()}

        rec = svc.recover_interrupted_experiments(reason="Should skip live job")
        assert rec["recovered_investigation_count"] == 0
        assert "inv_live" in rec["skipped_active_investigation_ids"]
        row = svc.db.get_controlled_investigation("t_rec", "inv_live")
        assert row is not None and row["status"] == LifecycleState.RUNNING.value
    finally:
        with svc._lock:
            svc._active_investigations.pop("inv_live", None)
        svc.shutdown(wait=False)


# ---------------------------------------------------------------------------
# 2. Worker Semaphore Timeout Enforcement Tests
# ---------------------------------------------------------------------------


def _register_pair(svc: OrchestrationService, tenant_id: str = "t_sem") -> tuple[str, str]:
    ctx = DatasetCapabilityContext(is_synthetic=True)
    base = svc.evidence_registry.register_configuration(
        _make_base_spec("cfg_sem_base"), tenant_id=tenant_id, role="baseline", context=ctx
    )
    alt = svc.evidence_registry.register_configuration(
        SpatialRepresentationGenerator().build_config(base.config, grid_resolution_deg=0.50).model_copy(
            update={"config_id": "cfg_sem_alt"}
        ),
        tenant_id=tenant_id,
        role="alternative",
        parent_baseline_id=base.config_id,
        context=ctx,
    )
    return base.config_id, alt.config_id


def test_semaphore_acquire_success_and_permit_restored(tmp_path: Path, monkeypatch) -> None:
    """Successful background execution acquires permit and releases cleanly on completion."""
    svc = OrchestrationService(
        db_path=tmp_path / "sem_ok.db",
        artifact_dir=tmp_path / "art",
        max_workers=1,
        worker_acquire_timeout_seconds=1.0,
    )
    try:
        base_id, alt_id = _register_pair(svc)
        exec_calls: List[str] = []

        def _fake_exec(**kwargs):
            exec_calls.append(kwargs["investigation_id"])
            res = _make_stub_investigation(kwargs["investigation_id"], status=LifecycleState.COMPLETED.value, tenant_id="t_sem")
            svc.db.save_controlled_investigation(res, baseline_config_id=base_id, baseline_config_hash="hb")
            return res

        monkeypatch.setattr(svc, "_load_baseline_dataset_for_config", lambda *a, **kw: None)
        monkeypatch.setattr(svc.investigation_engine, "execute_investigation", _fake_exec)

        queued = svc.start_controlled_investigation(
            ControlledInvestigationCreateRequest(
                name="Sem OK",
                baseline_config_id=base_id,
                alternative_config_ids=[alt_id],
                use_fast_synthetic=True,
                run_sync=False,
            ),
            tenant_id="t_sem",
        )
        done = _wait_terminal(svc, queued.investigation_id, tenant_id="t_sem")
        assert done.status == LifecycleState.COMPLETED.value
        assert exec_calls == [queued.investigation_id]

        # Wait briefly for worker finally block to release semaphore, then assert full capacity available
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            if svc._worker_semaphore.acquire(blocking=False):
                svc._worker_semaphore.release()
                break
            time.sleep(0.02)
        else:
            pytest.fail("Worker semaphore permit was not released after successful completion.")
    finally:
        svc.shutdown(wait=True)


def test_semaphore_timeout_aborts_without_executing_worker(tmp_path: Path, monkeypatch) -> None:
    """When semaphore acquisition times out, worker NEVER enters protected execution and marks FAILED."""
    svc = OrchestrationService(
        db_path=tmp_path / "sem_timeout.db",
        artifact_dir=tmp_path / "art",
        max_workers=1,
        worker_acquire_timeout_seconds=0.12,
    )
    exec_calls = 0
    load_calls = 0

    def _never_exec(**kwargs):
        nonlocal exec_calls
        exec_calls += 1
        raise AssertionError("execute_investigation must not run on semaphore timeout")

    def _never_load(*args, **kwargs):
        nonlocal load_calls
        load_calls += 1
        raise AssertionError("_load_baseline_dataset_for_config must not run on semaphore timeout")

    assert svc._worker_semaphore.acquire(blocking=False)  # hold sole permit
    try:
        base_id, alt_id = _register_pair(svc)
        monkeypatch.setattr(svc, "_load_baseline_dataset_for_config", _never_load)
        monkeypatch.setattr(svc.investigation_engine, "execute_investigation", _never_exec)

        queued = svc.start_controlled_investigation(
            ControlledInvestigationCreateRequest(
                name="Sem Timeout",
                baseline_config_id=base_id,
                alternative_config_ids=[alt_id],
                use_fast_synthetic=True,
                run_sync=False,
            ),
            tenant_id="t_sem",
        )
        done = _wait_terminal(svc, queued.investigation_id, tenant_id="t_sem", timeout_s=5.0)
        assert done.status == LifecycleState.FAILED.value
        assert done.overall_stability == "UNAVAILABLE"
        assert "timed out" in (done.error_message or "").lower()
        assert exec_calls == 0
        assert load_calls == 0
    finally:
        svc._worker_semaphore.release()
        svc.shutdown(wait=True)


def test_semaphore_exception_and_cancellation_do_not_leak_permits(tmp_path: Path, monkeypatch) -> None:
    """Exceptions after acquisition and queued cancellation both transition cleanly and never leak permits."""
    svc = OrchestrationService(
        db_path=tmp_path / "sem_leak.db",
        artifact_dir=tmp_path / "art",
        max_workers=1,
        worker_acquire_timeout_seconds=0.5,
    )
    try:
        base_id, alt_id = _register_pair(svc)

        # 1. Exception inside execute_investigation after semaphore acquired
        def _boom(**kwargs):
            raise RuntimeError("Simulated execution failure")

        monkeypatch.setattr(svc, "_load_baseline_dataset_for_config", lambda *a, **kw: None)
        monkeypatch.setattr(svc.investigation_engine, "execute_investigation", _boom)

        q1 = svc.start_controlled_investigation(
            ControlledInvestigationCreateRequest(
                name="Sem Boom",
                baseline_config_id=base_id,
                alternative_config_ids=[alt_id],
                use_fast_synthetic=True,
                run_sync=False,
            ),
            tenant_id="t_sem",
        )
        d1 = _wait_terminal(svc, q1.investigation_id, tenant_id="t_sem", timeout_s=5.0)
        assert d1.status == LifecycleState.FAILED.value
        assert "Simulated execution failure" in (d1.error_message or "")

        # Permit MUST be released despite exception
        assert svc._worker_semaphore.acquire(timeout=1.0) is True
        # While holding permit, test queued cancellation
        cancel_exec_calls = 0

        def _should_not_run(**kwargs):
            nonlocal cancel_exec_calls
            cancel_exec_calls += 1
            return _make_stub_investigation(kwargs["investigation_id"], status=LifecycleState.COMPLETED.value)

        monkeypatch.setattr(svc.investigation_engine, "execute_investigation", _should_not_run)
        q2 = svc.start_controlled_investigation(
            ControlledInvestigationCreateRequest(
                name="Sem Cancel While Queued",
                baseline_config_id=base_id,
                alternative_config_ids=[alt_id],
                use_fast_synthetic=True,
                run_sync=False,
            ),
            tenant_id="t_sem",
        )
        svc.cancel_controlled_investigation(q2.investigation_id, tenant_id="t_sem")
        svc._worker_semaphore.release()

        d2 = _wait_terminal(svc, q2.investigation_id, tenant_id="t_sem", timeout_s=5.0)
        assert d2.status == LifecycleState.CANCELLED.value
        assert cancel_exec_calls == 0

        # Permit MUST still be free
        assert svc._worker_semaphore.acquire(timeout=1.0) is True
        svc._worker_semaphore.release()
    finally:
        svc.shutdown(wait=True)


def test_semaphore_concurrency_limit_never_exceeded(tmp_path: Path, monkeypatch) -> None:
    """Concurrent queued workers never exceed configured max_workers limit."""
    svc = OrchestrationService(
        db_path=tmp_path / "sem_conc.db",
        artifact_dir=tmp_path / "art",
        max_workers=2,
        worker_acquire_timeout_seconds=5.0,
    )
    try:
        base_id, alt_id = _register_pair(svc)
        state_lock = threading.Lock()
        active_cnt = 0
        peak_cnt = 0

        def _slow_exec(**kwargs):
            nonlocal active_cnt, peak_cnt
            with state_lock:
                active_cnt += 1
                peak_cnt = max(peak_cnt, active_cnt)
            try:
                time.sleep(0.15)
            finally:
                with state_lock:
                    active_cnt -= 1
            res = _make_stub_investigation(kwargs["investigation_id"], status=LifecycleState.COMPLETED.value, tenant_id="t_sem")
            svc.db.save_controlled_investigation(res, baseline_config_id=base_id, baseline_config_hash="hb")
            return res

        monkeypatch.setattr(svc, "_load_baseline_dataset_for_config", lambda *a, **kw: None)
        monkeypatch.setattr(svc.investigation_engine, "execute_investigation", _slow_exec)

        inv_ids = []
        for idx in range(4):
            q = svc.start_controlled_investigation(
                ControlledInvestigationCreateRequest(
                    name=f"Concurrent {idx}",
                    baseline_config_id=base_id,
                    alternative_config_ids=[alt_id],
                    use_fast_synthetic=True,
                    run_sync=False,
                ),
                tenant_id="t_sem",
            )
            inv_ids.append(q.investigation_id)

        for iid in inv_ids:
            res = _wait_terminal(svc, iid, tenant_id="t_sem", timeout_s=10.0)
            assert res.status == LifecycleState.COMPLETED.value

        assert peak_cnt <= 2
        assert peak_cnt >= 1
    finally:
        svc.shutdown(wait=True)


# ---------------------------------------------------------------------------
# 3. Investigation Replay Persistence, Report Integration & SDR-009 Tests
# ---------------------------------------------------------------------------


def test_replay_persistence_history_restart_report_idempotency_and_sdr009(tmp_path: Path, monkeypatch) -> None:
    """
    End-to-end API replay persistence:
    - Saved to SQLite & survives restart
    - Preserves history across multiple replays (including UNAVAILABLE diagnostic replay)
    - Deduplicates repeated API retries via Idempotency-Key
    - Populates 11-section report (JSON & Markdown) without fabrication before replay
    - Preserves original status, RSI, lineage_sha256, and SDR-009 SE fields untouched
    """
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "replay_p0.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "art"))
    monkeypatch.setenv("OCEANX_API_KEYS", "p0-key:t_rep:researcher")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    exp_routes.reset_orchestration_service()
    headers = {"X-API-Key": "p0-key"}

    with TestClient(create_app()) as client:
        # Register synthetic baseline (730d daily) + cross-cadence weekly alt to exercise SDR-009 too
        svc = exp_routes.get_orchestration_service()
        ctx = DatasetCapabilityContext(is_synthetic=True)
        base_spec = _make_base_spec("cfg_rep_base", start="2021-01-01", end="2022-12-31")
        b_reg = svc.evidence_registry.register_configuration(base_spec, tenant_id="t_rep", role="baseline", context=ctx)
        w_reg = svc.evidence_registry.register_configuration(
            TemporalRepresentationGenerator().build_config(base_spec, aggregation="weekly").model_copy(
                update={"config_id": "cfg_rep_weekly"}
            ),
            tenant_id="t_rep",
            role="alternative",
            parent_baseline_id=b_reg.config_id,
            context=ctx,
        )

        # Launch synchronous investigation so baseline + cross-cadence run persist cleanly
        create_resp = client.post(
            "/api/v1/investigations",
            headers=headers,
            json={
                "name": "Replay P0 Test",
                "baseline_config_id": b_reg.config_id,
                "alternative_config_ids": [w_reg.config_id],
                "analysis_spec": {"bootstrap_replications": 20, "evaluate_seasonal_diagnostic": False},
                "global_seed": 19,
                "use_fast_synthetic": True,
                "run_sync": True,
            },
        )
        assert create_resp.status_code == 202, create_resp.text
        orig_body = create_resp.json()
        inv_id = orig_body["investigation_id"]
        orig_alt = next(r for r in orig_body["runs"] if r["role"] == "alternative")
        assert orig_alt["se_method"] == "independent"
        assert orig_alt["effective_se"] is not None
        assert orig_alt["independent_se_diff"] is not None
        assert orig_alt["paired_ci_95"] is not None

        # Before replay: Section 11 must have replay_verification=None and empty replay_history (no fabrication)
        rpt_before = client.get(f"/api/v1/investigations/{inv_id}/report", headers=headers).json()
        sec11_before = rpt_before["report"]["11_provenance_and_replay"]
        assert sec11_before["replay_verification"] is None
        assert sec11_before["replay_history"] == []

        # Replay #1 with Idempotency-Key + duplicate retry -> only 1 persisted record
        r1 = client.post(
            f"/api/v1/investigations/{inv_id}/replay",
            headers={**headers, "Idempotency-Key": "retry-key-1"},
        )
        assert r1.status_code == 200, r1.text
        rep1 = r1.json()
        assert rep1["replay_verified"] is True
        assert rep1["replay_tier"] == "EXACT_REPLAY"
        assert rep1["replay_id"]

        r1_retry = client.post(
            f"/api/v1/investigations/{inv_id}/replay",
            headers={**headers, "Idempotency-Key": "retry-key-1"},
        )
        assert r1_retry.status_code == 200
        assert r1_retry.json()["replay_id"] == rep1["replay_id"]

        # Simulate failed/UNAVAILABLE replay #2 (without overwriting original results) -> preserved in history
        def _fail_load(*args, **kwargs):
            raise FileNotFoundError("Simulated missing archive during replay audit")

        monkeypatch.setattr(svc, "_load_baseline_dataset_for_config", _fail_load)
        r2 = client.post(
            f"/api/v1/investigations/{inv_id}/replay",
            headers={**headers, "Idempotency-Key": "retry-key-2"},
        )
        assert r2.status_code == 200, r2.text
        rep2 = r2.json()
        assert rep2["replay_verified"] is False
        assert rep2["replay_tier"] == "UNAVAILABLE"
        assert "unavailable" in (rep2["unavailability_reason"] or "").lower()

    # Simulate FULL application restart against same SQLite DB
    exp_routes.reset_orchestration_service()
    with TestClient(create_app()) as client2:
        # 1. GET /{id} still has full persisted replay metadata AND identical original findings / SDR-009 fields
        reloaded = client2.get(f"/api/v1/investigations/{inv_id}", headers=headers)
        assert reloaded.status_code == 200, reloaded.text
        rel_body = reloaded.json()

        assert rel_body["status"] == orig_body["status"]
        assert rel_body["overall_stability"] == orig_body["overall_stability"]
        assert rel_body["rsi_score"] == pytest.approx(orig_body["rsi_score"], abs=1e-12)
        assert rel_body["lineage_sha256"] == orig_body["lineage_sha256"]

        rel_alt = next(r for r in rel_body["runs"] if r["role"] == "alternative")
        assert rel_alt["effective_se"] == pytest.approx(orig_alt["effective_se"], abs=1e-12)
        assert rel_alt["independent_se_diff"] == pytest.approx(orig_alt["independent_se_diff"], abs=1e-12)
        assert rel_alt["se_method"] == orig_alt["se_method"]
        assert rel_alt["paired_ci_95"] == pytest.approx(orig_alt["paired_ci_95"], abs=1e-12)

        assert rel_body["latest_replay_verification"]["replay_id"] == rep2["replay_id"]
        assert rel_body["latest_replay_verification"]["replay_tier"] == "UNAVAILABLE"
        assert len(rel_body["replay_history"]) == 2
        assert rel_body["replay_history"][0]["replay_id"] == rep1["replay_id"]
        assert rel_body["replay_history"][1]["replay_id"] == rep2["replay_id"]

        # 2. Dedicated /replays endpoint returns persisted history
        replays_resp = client2.get(f"/api/v1/investigations/{inv_id}/replays", headers=headers)
        assert replays_resp.status_code == 200
        assert len(replays_resp.json()) == 2

        # 3. 11-section report after restart exposes persisted replay verification + history + diagnostics
        rpt_after = client2.get(f"/api/v1/investigations/{inv_id}/report", headers=headers)
        assert rpt_after.status_code == 200
        rpt_json = rpt_after.json()
        sec11 = rpt_json["report"]["11_provenance_and_replay"]
        assert sec11["replay_verification"]["replay_id"] == rep2["replay_id"]
        assert sec11["replay_verification"]["replay_tier"] == "UNAVAILABLE"
        assert len(sec11["replay_history"]) == 2
        assert "Replay Verification" in rpt_json["markdown"]
        assert rep2["replay_id"] in rpt_json["markdown"]

    exp_routes.reset_orchestration_service()
