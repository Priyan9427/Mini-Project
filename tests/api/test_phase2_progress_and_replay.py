"""Phase 2 regression tests for execution progress stages and async replay lifecycle."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification, LifecycleState
from oceanx.oceanx_engine.orchestration.lifecycle import LifecycleEvent
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest


ALPHA_HEADERS = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}


def _wait_experiment_terminal(client: TestClient, exp_id: str, timeout: float = 180.0) -> dict:
    deadline = time.perf_counter() + timeout
    last = {}
    while time.perf_counter() < deadline:
        resp = client.get(f"/api/v1/experiments/{exp_id}/status", headers=ALPHA_HEADERS)
        assert resp.status_code == 200
        last = resp.json()
        if last["is_terminal"]:
            return last
        time.sleep(0.05)
    raise AssertionError(f"Experiment {exp_id} did not reach terminal state within {timeout}s: {last}")


def _wait_replay_terminal(
    client: TestClient, exp_id: str, replay_id: str, timeout: float = 180.0
) -> tuple[dict, list[str]]:
    deadline = time.perf_counter() + timeout
    seen_statuses: list[str] = []
    last = {}
    while time.perf_counter() < deadline:
        resp = client.get(
            f"/api/v1/experiments/{exp_id}/replay/jobs/{replay_id}",
            headers=ALPHA_HEADERS,
        )
        assert resp.status_code == 200
        last = resp.json()
        seen_statuses.append(last["status"])
        if last["is_terminal"]:
            return last, seen_statuses
        time.sleep(0.05)
    raise AssertionError(f"Replay {replay_id} did not finish within {timeout}s: {last}")


def test_experiment_status_exposes_stage_metadata_elapsed_and_bootstrap(tmp_path: Path, monkeypatch):
    """Part 5: status endpoint exposes granular execution stages, timestamps, elapsed time, and bootstrap count."""
    db_path = tmp_path / "progress.db"
    art_dir = tmp_path / "progress_artifacts"
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    exp_routes.reset_orchestration_service()

    try:
        with TestClient(create_app()) as client:
            resp = client.post(
                "/api/v1/experiments",
                headers=ALPHA_HEADERS,
                json={
                    "name": "Phase 2 Stage Telemetry Run",
                    "start_date": "2021-01-01",
                    "end_date": "2021-06-30",
                    "use_fast_synthetic": True,
                    "analysis_spec": {"min_observations": 4, "bootstrap_replications": 17},
                    "global_seed": 42,
                },
            )
            assert resp.status_code == 202
            exp_id = resp.json()["experiment_id"]

            terminal = _wait_experiment_terminal(client, exp_id)
            assert terminal["status"] == "COMPLETED"
            assert terminal["current_stage"] == "COMPLETED"
            assert terminal["stage_label"]
            assert terminal["bootstrap_replications"] == 17
            assert terminal["created_at_utc"] is not None
            assert terminal["started_at_utc"] is not None
            assert terminal["completed_at_utc"] is not None
            assert terminal["last_updated_utc"] is not None
            assert terminal["elapsed_seconds"] is not None and terminal["elapsed_seconds"] >= 0.0
            assert terminal["cancellation_reason"] is None

            svc = exp_routes.get_orchestration_service()
            stage_rows = svc.db.get_stage_progress_history(exp_id, tenant_id="tenant_alpha")
            stage_types = [s["check_name"] for s in stage_rows]
            for expected_stage_evt in (
                "STAGE_DATASET_VALIDATED",
                "STAGE_BASELINE_ANALYSIS",
                "STAGE_ALTERNATIVE_CONSTRUCTION",
                "STAGE_COMPARISON_CLASSIFICATION",
                "STAGE_ATTRIBUTION_AND_PROFILE",
            ):
                assert expected_stage_evt in stage_types, f"Missing milestone {expected_stage_evt} in {stage_types}"

            assert svc._derive_experiment_stage("QUEUED", None, 0, 5, 0, 4)[0] == "WAITING_FOR_EXECUTION"
            assert (
                svc._derive_experiment_stage(
                    "RUNNING", None, 0, 5, 0, 4, latest_stage_event="STAGE_DATASET_VALIDATED"
                )[0]
                == "DATASET_VALIDATION"
            )
            assert (
                svc._derive_experiment_stage(
                    "RUNNING", None, 0, 5, 0, 4, latest_stage_event="STAGE_BASELINE_ANALYSIS"
                )[0]
                == "BASELINE_ANALYSIS"
            )
            assert (
                svc._derive_experiment_stage(
                    "RUNNING", None, 1, 5, 0, 4, latest_stage_event="STAGE_ALTERNATIVE_CONSTRUCTION"
                )[0]
                == "ALTERNATIVE_ANALYSIS"
            )
            assert (
                svc._derive_experiment_stage(
                    "RUNNING", None, 5, 5, 2, 4, latest_stage_event="STAGE_COMPARISON_CLASSIFICATION"
                )[0]
                == "COMPARISON_AND_CLASSIFICATION"
            )
            assert (
                svc._derive_experiment_stage(
                    "RUNNING", None, 5, 5, 4, 4, latest_stage_event="STAGE_ATTRIBUTION_AND_PROFILE"
                )[0]
                == "ATTRIBUTION_AND_PROFILE"
            )
            assert svc._derive_experiment_stage("FAILED", None, 0, 5, 0, 4)[0] == "FAILED"
            assert svc._derive_experiment_stage("PARTIAL_FAILURE", None, 4, 5, 3, 4)[0] == "PARTIAL_FAILURE"
            assert svc._derive_experiment_stage("CANCELLED", None, 1, 5, 0, 4)[0] == "CANCELLED"
    finally:
        exp_routes.reset_orchestration_service()


def test_cancelling_guard_does_not_clobber_state_on_stage_milestone(tmp_path: Path):
    """Part 5: same-state milestone recording must not overwrite CANCELLING back to RUNNING."""
    db_path = tmp_path / "cancel_guard.db"
    art_dir = tmp_path / "cancel_guard_art"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=1)
    try:
        from oceanx.api.schemas import AnalysisSpecificationInput, ExperimentCreateRequest

        req = ExperimentCreateRequest(
            name="Cancelling Guard Check",
            start_date="2021-01-01",
            end_date="2021-06-30",
            use_fast_synthetic=True,
            analysis_spec=AnalysisSpecificationInput(min_observations=4, bootstrap_replications=10),
        )
        # Seed initial row cleanly via DB directly without launching worker race
        exp_id = "exp_cancel_guard_01"
        manifest = build_experiment_manifest(
            experiment_id=exp_id,
            name=req.name,
            start_date=req.start_date,
            end_date=req.end_date,
            lat_min=req.lat_min,
            lat_max=req.lat_max,
            lon_min=req.lon_min,
            lon_max=req.lon_max,
            analysis_spec=AnalysisSpecification(min_observations=4, bootstrap_replications=10),
        )
        svc.db.save_experiment_init(
            manifest,
            initial_state=LifecycleState.QUEUED,
            global_seed=42,
            tenant_id="tenant_alpha",
        )
        svc.db.record_lifecycle_event(
            exp_id,
            LifecycleEvent(
                event_id="evt_run",
                experiment_id=exp_id,
                timestamp_utc="2026-01-01T00:00:01Z",
                previous_state=LifecycleState.QUEUED,
                new_state=LifecycleState.RUNNING,
                event_type="WORKER_STARTED",
            ),
        )
        svc.db.record_lifecycle_event(
            exp_id,
            LifecycleEvent(
                event_id="evt_cancelling",
                experiment_id=exp_id,
                timestamp_utc="2026-01-01T00:00:02Z",
                previous_state=LifecycleState.RUNNING,
                new_state=LifecycleState.CANCELLING,
                event_type="CANCEL_REQUESTED",
                diagnostic_info={"reason": "User requested cancellation"},
            ),
        )
        svc.db.record_lifecycle_event(
            exp_id,
            LifecycleEvent(
                event_id="evt_milestone",
                experiment_id=exp_id,
                timestamp_utc="2026-01-01T00:00:03Z",
                previous_state=LifecycleState.RUNNING,
                new_state=LifecycleState.RUNNING,
                event_type="STAGE_BASELINE_ANALYSIS",
            ),
        )
        summary = svc.db.get_experiment_summary(exp_id, tenant_id="tenant_alpha")
        assert summary is not None and summary["status"] == "CANCELLING"
        status = svc.get_experiment_status(exp_id, tenant_id="tenant_alpha")
        assert status.status == "CANCELLING"
        assert status.cancellation_reason == "User requested cancellation"
    finally:
        svc.shutdown(wait=True)


def test_async_replay_job_poll_reconnect_mismatch_and_tamper(tmp_path: Path, monkeypatch):
    """Part 6: async replay job returns 202, polls to VERIFIED, recovers via /replays, and detects mismatch/tamper."""
    db_path = tmp_path / "async_replay.db"
    art_dir = tmp_path / "async_replay_art"
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    exp_routes.reset_orchestration_service()

    try:
        with TestClient(create_app()) as client:
            create_resp = client.post(
                "/api/v1/experiments",
                headers=ALPHA_HEADERS,
                json={
                    "name": "Async Replay Parity Run",
                    "start_date": "2021-01-01",
                    "end_date": "2021-06-30",
                    "use_fast_synthetic": True,
                    "analysis_spec": {"min_observations": 4, "bootstrap_replications": 10},
                    "global_seed": 42,
                },
            )
            assert create_resp.status_code == 202
            exp_id = create_resp.json()["experiment_id"]
            st = _wait_experiment_terminal(client, exp_id)
            assert st["status"] == "COMPLETED"

            # 1. Start async replay -> immediate 202 non-blocking response
            job_resp = client.post(f"/api/v1/experiments/{exp_id}/replay/jobs", headers=ALPHA_HEADERS)
            assert job_resp.status_code == 202
            job_init = job_resp.json()
            replay_id = job_init["replay_id"]
            assert job_init["experiment_id"] == exp_id
            assert job_init["status"] in ("QUEUED", "RUNNING", "VERIFIED")

            # 2. Poll until VERIFIED
            final_job, seen_statuses = _wait_replay_terminal(client, exp_id, replay_id)
            assert final_job["status"] == "VERIFIED"
            assert final_job["is_terminal"] is True
            assert final_job["result"] is not None
            assert final_job["result"]["replay_status"] == "VERIFIED"
            assert final_job["result"]["manifest_hash_verified"] is True
            assert final_job["result"]["numerical_parity_verified"] is True
            assert (final_job["result"]["max_numerical_diff"] or 0.0) <= 1e-12
            assert final_job["elapsed_seconds"] is not None and final_job["elapsed_seconds"] >= 0.0
            assert len(seen_statuses) >= 1

            # 3. Reconnect lookup via GET /replays (browser refresh simulation)
            list_resp = client.get(f"/api/v1/experiments/{exp_id}/replays", headers=ALPHA_HEADERS)
            assert list_resp.status_code == 200
            jobs = list_resp.json()
            assert any(j["replay_id"] == replay_id and j["status"] == "VERIFIED" for j in jobs)

            # 4. Synchronous /replay compatibility still succeeds
            sync_resp = client.post(f"/api/v1/experiments/{exp_id}/replay", headers=ALPHA_HEADERS)
            assert sync_resp.status_code == 200
            assert sync_resp.json()["replay_status"] == "VERIFIED"

            # 5. Induce numerical drift -> async replay reports NUMERICAL_MISMATCH
            svc = exp_routes.get_orchestration_service()
            with svc.db.get_connection() as conn:
                conn.execute(
                    "UPDATE representations SET regional_trend = regional_trend + 0.05 WHERE experiment_id = ? AND rep_id = 'REP_0';",
                    (exp_id,),
                )
                conn.commit()
            drift_init = client.post(f"/api/v1/experiments/{exp_id}/replay/jobs", headers=ALPHA_HEADERS).json()
            drift_final, _ = _wait_replay_terminal(client, exp_id, drift_init["replay_id"])
            assert drift_final["status"] == "NUMERICAL_MISMATCH"
            assert drift_final["result"]["replay_status"] == "NUMERICAL_MISMATCH"

            # 6. Tamper manifest_hash -> async replay reports FAILED cleanly
            with svc.db.get_connection() as conn:
                conn.execute(
                    "UPDATE experiments SET manifest_hash = ? WHERE experiment_id = ?;",
                    ("0" * 64, exp_id),
                )
                conn.commit()
            tamper_init = client.post(f"/api/v1/experiments/{exp_id}/replay/jobs", headers=ALPHA_HEADERS).json()
            tamper_final, _ = _wait_replay_terminal(client, exp_id, tamper_init["replay_id"])
            assert tamper_final["status"] == "FAILED"
            assert tamper_final["result"]["manifest_hash_verified"] is False
    finally:
        exp_routes.reset_orchestration_service()


class _ControlledAsyncReplayProc:
    """Deterministic fake replay worker process for cancellation & reap-failure tests."""

    def __init__(self, pid: int = 77101, on_terminate_join: Exception | None = None):
        self.pid = pid
        self._alive = False
        self._terminate_called = False
        self._on_terminate_join = on_terminate_join
        self.exitcode = None

    def start(self):
        self._alive = True

    def is_alive(self) -> bool:
        return self._alive

    def terminate(self):
        self._terminate_called = True
        self._alive = False
        self.exitcode = -15

    def kill(self):
        self._alive = False
        self.exitcode = -9

    def join(self, timeout=None):
        if self._terminate_called and self._on_terminate_join is not None:
            raise self._on_terminate_join
        return None


class _BlockingEmptyQueue:
    def get_nowait(self):
        raise TimeoutError("empty")

    def close(self):
        pass

    def join_thread(self):
        pass


def test_async_replay_cancellation_cleanup_pending_and_startup_recovery(tmp_path: Path):
    """Part 6: async replay supports user cancellation, preserves cleanup_pending workspaces on reap failure, and recovers stale DB jobs on startup."""
    db_path = tmp_path / "replay_cancel_recov.db"
    art_dir = tmp_path / "replay_cancel_recov_art"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2, job_timeout_seconds=180.0)

    try:
        from oceanx.api.schemas import AnalysisSpecificationInput, ExperimentCreateRequest

        req = ExperimentCreateRequest(
            name="Async Replay Cancel & Recovery Base",
            start_date="2021-01-01",
            end_date="2021-06-30",
            use_fast_synthetic=True,
            analysis_spec=AnalysisSpecificationInput(min_observations=4, bootstrap_replications=10),
        )
        created = svc.submit_experiment(req, tenant_id="tenant_alpha")
        deadline = time.perf_counter() + 180.0
        while time.perf_counter() < deadline:
            if svc.get_experiment_status(created.experiment_id, tenant_id="tenant_alpha").is_terminal:
                break
            time.sleep(0.05)
        exp_id = created.experiment_id

        # 1. Explicit user cancellation while replay worker is active
        cancel_proc = _ControlledAsyncReplayProc(pid=77101)
        tmp_root = Path(tempfile.gettempdir())
        before_dirs = {p.name for p in tmp_root.glob("oceanx_replay_*")}

        with patch.object(svc._mp_ctx, "Process", return_value=cancel_proc), patch.object(
            svc._mp_ctx, "Queue", return_value=_BlockingEmptyQueue()
        ):
            job = svc.start_replay_job(exp_id, tenant_id="tenant_alpha")
            start_wait = time.perf_counter() + 5.0
            while not cancel_proc.is_alive() and time.perf_counter() < start_wait:
                time.sleep(0.01)
            assert cancel_proc.is_alive(), "Replay worker process did not enter active state in time"
            cancel_resp = svc.cancel_replay_job(exp_id, job.replay_id, tenant_id="tenant_alpha")
            assert cancel_resp.status in ("CANCELLING", "CANCELLED")
            t_wait = time.perf_counter() + 5.0
            final_cancel = cancel_resp
            while time.perf_counter() < t_wait:
                final_cancel = svc.get_replay_job_status(exp_id, job.replay_id, tenant_id="tenant_alpha")
                if final_cancel.is_terminal:
                    break
                time.sleep(0.05)

        assert final_cancel.status == "CANCELLED"
        assert cancel_proc._terminate_called is True
        assert final_cancel.cleanup_pending is False
        assert ({p.name for p in tmp_root.glob("oceanx_replay_*")} - before_dirs) == set()

        # 2. Timeout + reap failure preserves workspace with cleanup_pending=True until cleanup succeeds
        reap_fail_proc = _ControlledAsyncReplayProc(pid=77102, on_terminate_join=OSError("reap failure"))
        svc.job_timeout_seconds = 0.05
        with patch.object(svc._mp_ctx, "Process", return_value=reap_fail_proc), patch.object(
            svc._mp_ctx, "Queue", return_value=_BlockingEmptyQueue()
        ):
            rf_job = svc.start_replay_job(exp_id, tenant_id="tenant_alpha")
            t_wait2 = time.perf_counter() + 5.0
            rf_final = rf_job
            while time.perf_counter() < t_wait2:
                rf_final = svc.get_replay_job_status(exp_id, rf_job.replay_id, tenant_id="tenant_alpha")
                if rf_final.is_terminal:
                    break
                time.sleep(0.05)

        assert rf_final.status == "FAILED"
        assert rf_final.cleanup_pending is True
        preserved_dirs = {p.name for p in tmp_root.glob("oceanx_replay_*")} - before_dirs
        assert len(preserved_dirs) == 1
        preserved_ws = tmp_root / next(iter(preserved_dirs))
        assert preserved_ws.exists()

        # Release simulated reap failure so cleanup removes temp workspace cleanly
        reap_fail_proc._on_terminate_join = None
        cleanup_res = svc.cleanup_pending_replay_workspaces()
        assert rf_final.replay_id in cleanup_res["cleaned"]
        assert not preserved_ws.exists()

        # 3. Startup recovery converts interrupted RUNNING/QUEUED replay rows to FAILED without altering VERIFIED history
        svc.db.save_replay_verification(
            replay_id="rep_verified_hist",
            experiment_id=exp_id,
            tenant_id="tenant_alpha",
            actor_user_id="user_a",
            replay_status="VERIFIED",
            manifest_hash_verified=True,
            numerical_parity_verified=True,
            classification_parity_verified=True,
            max_numerical_diff=0.0,
            replay_provenance_sha256="b" * 64,
            details={"status": "VERIFIED", "stage": "VERIFIED", "stage_label": "Verified", "expected_manifest_hash": "a" * 64},
            executed_at_utc="2026-01-01T00:00:00Z",
        )
        svc.db.save_replay_verification(
            replay_id="rep_stale_running",
            experiment_id=exp_id,
            tenant_id="tenant_alpha",
            actor_user_id="user_a",
            replay_status="RUNNING",
            manifest_hash_verified=True,
            numerical_parity_verified=False,
            classification_parity_verified=False,
            max_numerical_diff=None,
            replay_provenance_sha256=None,
            details={"status": "RUNNING", "stage": "WORKER_RUNNING", "stage_label": "Running", "expected_manifest_hash": "a" * 64},
            executed_at_utc="2026-01-01T00:00:01Z",
        )
        svc.db.recover_interrupted_experiments()

        hist = svc.get_replay_job_status(exp_id, "rep_verified_hist", tenant_id="tenant_alpha")
        stale = svc.get_replay_job_status(exp_id, "rep_stale_running", tenant_id="tenant_alpha")
        assert hist.status == "VERIFIED"
        assert stale.status == "FAILED"
        assert "restart" in (stale.error_message or "").lower()
    finally:
        svc.shutdown(wait=True)
