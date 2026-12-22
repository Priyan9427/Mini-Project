"""Targeted Phase 2 regression tests for replay startup recovery safety and late cancellation races."""

from __future__ import annotations

import multiprocessing
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

from oceanx.api.schemas import AnalysisSpecificationInput, ExperimentCreateRequest, ReplayJobStatusResponse
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.orchestration.process_identity import (
    get_process_creation_time_ns,
    inspect_process_identity,
)


def _sleep_short_proc():
    return None


def _seed_completed_experiment(svc: OrchestrationService) -> str:
    req = ExperimentCreateRequest(
        name="Phase 2 Remediation Base Run",
        start_date="2021-01-01",
        end_date="2021-06-30",
        use_fast_synthetic=True,
        analysis_spec=AnalysisSpecificationInput(min_observations=4, bootstrap_replications=10),
    )
    created = svc.submit_experiment(req, tenant_id="tenant_alpha")
    # Fast-synthetic execution is normally quick, but the suite may run it under
    # heavy CPU load. Widen the wait budget; the terminal-status assertion is
    # unchanged.
    deadline = time.perf_counter() + 180.0
    while time.perf_counter() < deadline:
        st = svc.get_experiment_status(created.experiment_id, tenant_id="tenant_alpha")
        if st.is_terminal:
            assert st.status == "COMPLETED"
            return created.experiment_id
        time.sleep(0.05)
    raise AssertionError("Base experiment did not complete in time.")


def test_os_process_identity_helper_real_process_and_pid_reuse():
    """Verify stdlib OS identity checks distinguish live matched, dead, reused PID, and missing identity."""
    pid = os.getpid()
    ct = get_process_creation_time_ns(pid)
    assert ct is not None and ct > 0

    assert inspect_process_identity(pid, ct)["state"] == "ALIVE_MATCHED"
    assert inspect_process_identity(pid, ct + 100)["state"] == "PID_REUSED_OR_MISMATCH"
    assert inspect_process_identity(pid, None)["state"] == "UNKNOWN"
    assert inspect_process_identity(None, ct)["state"] == "DEAD"

    ctx = multiprocessing.get_context("spawn")
    p = ctx.Process(target=_sleep_short_proc)
    p.start()
    child_pid = p.pid
    try:
        # Spawn can be slow while the suite is under load; the exit-code
        # assertion is unchanged.
        p.join(timeout=120.0)
        assert p.exitcode == 0
    finally:
        if p.is_alive():
            p.terminate()
            p.join(timeout=5.0)
    assert inspect_process_identity(child_pid, ct)["state"] == "DEAD"


def test_startup_recovery_ownership_orphans_pid_reuse_and_unavailable_liveness(tmp_path: Path):
    """Startup recovery preserves active/owned jobs & live/unknown workspaces while safely recovering dead/reused jobs."""
    db_path = tmp_path / "recov_safety.db"
    art_dir = tmp_path / "recov_safety_art"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2)

    created_ws: list[Path] = []
    try:
        exp_id = _seed_completed_experiment(svc)
        tmp_root = Path(tempfile.gettempdir())

        def _mk_ws(rep_id: str) -> Path:
            ws = Path(tempfile.mkdtemp(prefix=f"oceanx_replay_{rep_id}_", dir=tmp_root))
            (ws / "marker.txt").write_text(rep_id, encoding="utf-8")
            created_ws.append(ws)
            return ws

        ws_orphan = _mk_ws("rep_orphan_alive")
        ws_dead = _mk_ws("rep_dead")
        ws_reused = _mk_ws("rep_reused")
        ws_unknown = _mk_ws("rep_unknown")
        ws_ext = _mk_ws("rep_ext_sup")

        def _seed_replay(
            rep_id: str,
            status: str,
            sup_pid: Optional[int],
            sup_ct: Optional[int],
            w_pid: Optional[int],
            w_ct: Optional[int],
            ws: Optional[Path],
            *,
            manifest_ok: bool = True,
        ) -> None:
            dtl: Dict[str, Any] = {
                "replay_id": rep_id,
                "experiment_id": exp_id,
                "status": status,
                "stage": "RE_EXECUTING_WORKER" if status == "RUNNING" else status,
                "stage_label": f"State {status}",
                "is_terminal": status in ("VERIFIED", "NUMERICAL_MISMATCH", "FAILED", "CANCELLED"),
                "worker_pid": w_pid,
                "worker_create_time_ns": w_ct,
                "supervisor_pid": sup_pid,
                "supervisor_create_time_ns": sup_ct,
                "workspace_path": str(ws) if ws is not None else None,
                "started_at_utc": "2026-01-01T00:00:00Z",
                "updated_at_utc": "2026-01-01T00:00:05Z",
                "cleanup_pending": False,
            }
            svc.db.save_replay_verification(
                replay_id=rep_id,
                experiment_id=exp_id,
                tenant_id="tenant_alpha",
                actor_user_id="user_a",
                replay_status=status,
                manifest_hash_verified=manifest_ok,
                numerical_parity_verified=(status == "VERIFIED"),
                classification_parity_verified=(status == "VERIFIED"),
                max_numerical_diff=0.0 if status == "VERIFIED" else None,
                replay_provenance_sha256="c" * 64 if status == "VERIFIED" else None,
                details=dtl,
                executed_at_utc="2026-01-01T00:00:00Z",
            )

        # 1. Completed replay must be preserved untouched
        _seed_replay("rep_done_hist", "VERIFIED", 1001, 111, 2001, 222, None)
        # 2. Active replay owned in-memory by this supervisor
        _seed_replay("rep_inproc_active", "RUNNING", os.getpid(), svc._supervisor_create_time_ns, 2002, 222, None)
        with svc._replay_state_lock:
            svc._active_replay_jobs["rep_inproc_active"] = {"status": "RUNNING", "terminal_committed": False}
        # 3. External active supervisor process + active matched worker (e.g., overlapping app startup)
        _seed_replay("rep_ext_sup", "RUNNING", 3001, 333, 3002, 444, ws_ext)
        # 4. Orphaned live worker (supervisor dead, worker ALIVE_MATCHED) -> preserve workspace!
        _seed_replay("rep_orphan_alive", "RUNNING", 4001, 444, 4002, 555, ws_orphan)
        # 5. Confirmed dead worker (supervisor dead, worker DEAD) -> FAILED + clean workspace
        _seed_replay("rep_dead", "RUNNING", 5001, 555, 5002, 666, ws_dead)
        # 6. PID reused mismatch (supervisor dead, worker PID_REUSED_OR_MISMATCH) -> FAILED + clean workspace
        _seed_replay("rep_reused", "RUNNING", 6001, 666, 6002, 777, ws_reused)
        # 7. Process liveness unavailable (UNKNOWN) -> FAILED + RECOVERY_PENDING + preserve workspace!
        _seed_replay("rep_unknown", "CANCELLING", 7001, 777, 7002, 888, ws_unknown)

        orphan_alive_flag = {"alive": True}

        def _fake_inspector(pid: Optional[int], expected_ct: Optional[int]) -> Dict[str, Any]:
            mapping = {
                (3001, 333): "ALIVE_MATCHED",
                (3002, 444): "ALIVE_MATCHED",
                (4001, 444): "DEAD",
                (4002, 555): "ALIVE_MATCHED" if orphan_alive_flag["alive"] else "DEAD",
                (5001, 555): "DEAD",
                (5002, 666): "DEAD",
                (6001, 666): "DEAD",
                (6002, 777): "PID_REUSED_OR_MISMATCH",
                (7001, 777): "DEAD",
                (7002, 888): "UNKNOWN",
            }
            st = mapping.get((pid, expected_ct), "UNKNOWN")
            return {"state": st, "pid": pid, "actual_create_time_ns": expected_ct, "expected_create_time_ns": expected_ct, "reason": f"sim_{st.lower()}"}

        svc._process_inspector = _fake_inspector
        summary = svc.recover_interrupted_experiments(process_inspector=_fake_inspector)
        assert "rep_inproc_active" in summary["skipped_active_replay_ids"]
        assert "rep_ext_sup" in summary["skipped_active_replay_ids"]
        assert "rep_orphan_alive" in summary["recovery_pending_replay_ids"]
        assert "rep_unknown" in summary["recovery_pending_replay_ids"]

        # Active & completed jobs remain unharmed
        assert svc.get_replay_job_status(exp_id, "rep_done_hist", "tenant_alpha").status == "VERIFIED"
        assert svc.get_replay_job_status(exp_id, "rep_inproc_active", "tenant_alpha").status == "RUNNING"
        assert svc.get_replay_job_status(exp_id, "rep_ext_sup", "tenant_alpha").status == "RUNNING"
        assert ws_ext.exists()

        # Dead & PID-reused jobs are FAILED and safely cleaned
        dead_st = svc.get_replay_job_status(exp_id, "rep_dead", "tenant_alpha")
        assert dead_st.status == "FAILED"
        assert dead_st.recovery_state == "WORKER_DEAD_RECOVERED"
        assert dead_st.cleanup_pending is False
        assert not ws_dead.exists()

        reused_st = svc.get_replay_job_status(exp_id, "rep_reused", "tenant_alpha")
        assert reused_st.status == "FAILED"
        assert reused_st.recovery_state == "WORKER_PID_REUSED_RECOVERED"
        assert reused_st.cleanup_pending is False
        assert not ws_reused.exists()

        # Orphan alive & unknown liveness preserve workspaces with explicit recovery_pending diagnostics
        orp_st = svc.get_replay_job_status(exp_id, "rep_orphan_alive", "tenant_alpha")
        assert orp_st.status == "FAILED"
        assert orp_st.stage == "RECOVERY_PENDING"
        assert orp_st.cleanup_pending is True
        assert orp_st.recovery_pending is True
        assert orp_st.recovery_state == "ORPHAN_WORKER_ALIVE_CLEANUP_PENDING"
        assert ws_orphan.exists()

        unk_st = svc.get_replay_job_status(exp_id, "rep_unknown", "tenant_alpha")
        assert unk_st.status == "FAILED"
        assert unk_st.stage == "RECOVERY_PENDING"
        assert unk_st.cleanup_pending is True
        assert unk_st.recovery_pending is True
        assert unk_st.recovery_state == "PROCESS_LIVENESS_UNAVAILABLE"
        assert ws_unknown.exists()

        # Cleanup refuses to delete while orphan alive or liveness unknown
        res_still = svc.cleanup_pending_replay_workspaces(process_inspector=_fake_inspector)
        assert "rep_orphan_alive" in res_still["still_pending"]
        assert "rep_unknown" in res_still["still_pending"]
        assert ws_orphan.exists() and ws_unknown.exists()

        # Once orphaned worker actually exits, deferred cleanup removes its workspace & clears flags in DB
        orphan_alive_flag["alive"] = False
        res_done = svc.cleanup_pending_replay_workspaces(process_inspector=_fake_inspector)
        assert "rep_orphan_alive" in res_done["cleaned"]
        assert not ws_orphan.exists()
        assert ws_unknown.exists()
        orp_after = svc.get_replay_job_status(exp_id, "rep_orphan_alive", "tenant_alpha")
        assert orp_after.cleanup_pending is False
        assert orp_after.recovery_pending is False
        assert orp_after.recovery_state == "DEFERRED_CLEANUP_COMPLETED"
    finally:
        with svc._replay_state_lock:
            svc._active_replay_jobs.pop("rep_inproc_active", None)
        svc.shutdown(wait=True)
        for ws in created_ws:
            if ws.exists():
                import shutil
                shutil.rmtree(ws, ignore_errors=True)


@pytest.mark.parametrize("cancel_phase", ["before_parity", "during_parity", "before_final_persist"])
def test_late_cancellation_races_during_parity_verification(tmp_path: Path, cancel_phase: str):
    """Deterministic barrier tests verifying late cancellation wins cleanly and never reverts to RUNNING or VERIFIED."""
    db_path = tmp_path / f"late_cancel_{cancel_phase}.db"
    art_dir = tmp_path / f"late_cancel_art_{cancel_phase}"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2)

    try:
        exp_id = _seed_completed_experiment(svc)
        tmp_root = Path(tempfile.gettempdir())
        before_ws = {p.name for p in tmp_root.glob("oceanx_replay_*")}

        reached = threading.Event()
        release = threading.Event()
        observed_after_cancel_status: list[str] = []

        def _hook(phase: str, replay_id: str) -> None:
            if phase == cancel_phase:
                reached.set()
                assert release.wait(timeout=15.0), f"Timed out waiting on barrier for {cancel_phase}"
            elif phase == "during_parity" and cancel_phase == "before_parity":
                raise AssertionError("VERIFYING_PARITY ran after cancellation before_parity")

        svc._replay_parity_hook = _hook
        job = svc.start_replay_job(exp_id, tenant_id="tenant_alpha")

        assert reached.wait(timeout=120.0), f"Replay never reached hook phase {cancel_phase}"
        c_resp = svc.cancel_replay_job(exp_id, job.replay_id, tenant_id="tenant_alpha")
        assert c_resp.status == "CANCELLING"
        observed_after_cancel_status.append(
            svc.get_replay_job_status(exp_id, job.replay_id, "tenant_alpha").status
        )
        release.set()

        deadline = time.perf_counter() + 15.0
        final = c_resp
        while time.perf_counter() < deadline:
            final = svc.get_replay_job_status(exp_id, job.replay_id, "tenant_alpha")
            observed_after_cancel_status.append(final.status)
            if final.is_terminal:
                break
            time.sleep(0.02)

        assert final.status == "CANCELLED"
        assert final.is_terminal is True
        assert final.result is None
        assert "RUNNING" not in observed_after_cancel_status
        # Temp workspace must be cleanly deleted once worker exited & was reaped.
        # Cleanup may be asynchronous (subprocess reaping takes time under load), so retry briefly.
        ws_deadline = time.perf_counter() + 10.0
        after_ws: set = set()
        while time.perf_counter() < ws_deadline:
            after_ws = {p.name for p in tmp_root.glob("oceanx_replay_*")} - before_ws
            if not after_ws:
                break
            time.sleep(0.1)
        assert after_ws == set(), f"Replay workspace not cleaned up: {after_ws}"
        # Verify replay provenance audit does not claim VERIFIED
        prov_rows = svc.db.get_connection().execute(
            "SELECT provenance_json FROM provenance_records WHERE experiment_id = ? AND record_type = 'REPLAY_PROVENANCE';",
            (exp_id,),
        ).fetchall()
        assert all('"VERIFIED"' not in str(r["provenance_json"]) for r in prov_rows)
    finally:
        svc.shutdown(wait=True)


def test_cancel_after_terminal_completion_cannot_overwrite_verified(tmp_path: Path):
    """Cancellation after terminal VERIFIED returns VERIFIED unchanged and never clobbers DB state."""
    db_path = tmp_path / "cancel_after_done.db"
    art_dir = tmp_path / "cancel_after_done_art"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2)

    try:
        exp_id = _seed_completed_experiment(svc)
        job = svc.start_replay_job(exp_id, tenant_id="tenant_alpha")

        deadline = time.perf_counter() + 180.0
        final = job
        while time.perf_counter() < deadline:
            final = svc.get_replay_job_status(exp_id, job.replay_id, "tenant_alpha")
            if final.is_terminal:
                break
            time.sleep(0.05)

        assert final.status == "VERIFIED"
        assert final.result is not None and final.result.replay_status == "VERIFIED"

        after_cancel = svc.cancel_replay_job(exp_id, job.replay_id, "tenant_alpha")
        assert after_cancel.status == "VERIFIED"
        assert after_cancel.is_terminal is True
        assert after_cancel.result is not None and after_cancel.result.replay_status == "VERIFIED"

        persisted = svc.get_replay_job_status(exp_id, job.replay_id, "tenant_alpha")
        assert persisted.status == "VERIFIED"
        assert persisted.result is not None
    finally:
        svc.shutdown(wait=True)


def test_stale_nonterminal_row_cannot_surface_terminal_verified_without_result(tmp_path: Path):
    """A stale DB snapshot must not be combined with a terminal live status."""
    db_path = tmp_path / "stale_replay_snapshot.db"
    art_dir = tmp_path / "stale_replay_snapshot_art"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=1)
    replay_id = "rep_stale_snapshot"

    try:
        exp_id = _seed_completed_experiment(svc)
        stale = ReplayJobStatusResponse(
            replay_id=replay_id,
            experiment_id=exp_id,
            status="RUNNING",
            stage="RE_EXECUTING_WORKER",
            stage_label="Executing isolated replay verification",
            is_terminal=False,
            started_at_utc="2026-01-01T00:00:00Z",
            updated_at_utc="2026-01-01T00:00:01Z",
            elapsed_seconds=1.0,
        )
        svc.db.save_replay_verification(
            replay_id=replay_id,
            experiment_id=exp_id,
            tenant_id="tenant_alpha",
            actor_user_id=None,
            replay_status="RUNNING",
            manifest_hash_verified=False,
            numerical_parity_verified=False,
            classification_parity_verified=False,
            max_numerical_diff=None,
            replay_provenance_sha256=None,
            details=stale.model_dump(),
            executed_at_utc="2026-01-01T00:00:00Z",
        )
        with svc._replay_state_lock:
            svc._active_replay_jobs[replay_id] = {
                "status": "VERIFIED",
                "stage": "VERIFIED",
                "stage_label": "Verified — numerical & classification parity confirmed",
                "terminal_committed": True,
                "updated_at_utc": "2026-01-01T00:00:02Z",
            }

        observed = svc.get_replay_job_status(exp_id, replay_id, "tenant_alpha")
        assert observed.is_terminal is False
        assert observed.status == "RUNNING"
        assert observed.result is None
    finally:
        with svc._replay_state_lock:
            svc._active_replay_jobs.pop(replay_id, None)
        svc.shutdown(wait=True)


def test_committed_terminal_result_cannot_be_downgraded_by_stale_live_status(tmp_path: Path):
    """A committed VERIFIED row must win over a stale non-terminal live entry."""
    db_path = tmp_path / "terminal_wins.db"
    art_dir = tmp_path / "terminal_wins_art"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=1)

    try:
        exp_id = _seed_completed_experiment(svc)
        job = svc.start_replay_job(exp_id, tenant_id="tenant_alpha")

        deadline = time.perf_counter() + 180.0
        final = job
        while time.perf_counter() < deadline:
            final = svc.get_replay_job_status(exp_id, job.replay_id, "tenant_alpha")
            if final.is_terminal:
                break
            time.sleep(0.05)

        assert final.status == "VERIFIED"
        assert final.result is not None

        with svc._replay_state_lock:
            svc._active_replay_jobs[job.replay_id] = {
                "status": "RUNNING",
                "stage": "RE_EXECUTING_WORKER",
                "stage_label": "Stale live entry",
                "updated_at_utc": "2026-01-01T00:00:03Z",
            }

        observed = svc.get_replay_job_status(exp_id, job.replay_id, "tenant_alpha")
        assert observed.status == "VERIFIED"
        assert observed.is_terminal is True
        assert observed.result is not None
    finally:
        with svc._replay_state_lock:
            svc._active_replay_jobs.pop(job.replay_id, None)
        svc.shutdown(wait=True)


def test_replay_rejects_non_terminal_experiment(tmp_path: Path):
    """Replay must refuse a still-running experiment so persisted artifacts cannot change mid-verification."""
    db_path = tmp_path / "replay_guard.db"
    art_dir = tmp_path / "replay_guard_art"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2)

    try:
        exp_id = _seed_completed_experiment(svc)
        conn = svc.db.get_connection()
        conn.execute("UPDATE experiments SET status = 'RUNNING' WHERE experiment_id = ?;", (exp_id,))
        conn.commit()

        with pytest.raises(ValueError, match="requires a terminal experiment"):
            svc.replay_experiment(exp_id, tenant_id="tenant_alpha")
        with pytest.raises(ValueError, match="requires a terminal experiment"):
            svc.start_replay_job(exp_id, tenant_id="tenant_alpha")
    finally:
        svc.shutdown(wait=True)
