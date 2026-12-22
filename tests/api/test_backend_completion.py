"""
Prompt 3 Backend, Orchestration, Database, Replay, Environment & Security Completion Suite.

Covers:
1. Absence of `tests.*` imports across production `oceanx/` package.
2. Process-pool worker execution (`ProcessPoolExecutor`, Windows spawn PID isolation),
   concurrent execution, duplicate guard, worker authorization, worker timeout, and
   FastAPI lifespan startup/shutdown cleanly across sequential app lifecycles.
3. Interrupted (`QUEUED` / `RUNNING`) experiment startup recovery preserving artifacts and
   marking `FAILED` with explicit `INTERRUPTED_RECOVERY` events.
4. `PARTIAL_FAILURE` terminal handling across `LifecycleManager`, status polling, and cancel.
5. Tenant-scoped artifact listing and download with path traversal & Windows junction/symlink
   containment enforcement (`400`/`403`/`404`).
6. Real child-process `POST /api/v1/experiments/{id}/replay` numerical parity (`1e-12`),
   canonical manifest hash tampering (`FAILED`), result tampering (`NUMERICAL_MISMATCH`),
   and replay provenance persistence.
7. Dynamic scientific configuration (`prot_threshold`, representation/comparison counts) read
   from stored manifests rather than hardcoded constants.
8. Functional environment variables (`OCEANX_DATA_DIR`, `OCEANX_DB_PATH`,
   `OCEANX_ARTIFACT_DIR`, `OCEANX_CACHE_DIR`, `OCEANX_API_KEYS`) and fail-closed auth/RBAC.
"""

import ast
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
import time
from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.schemas import AnalysisSpecificationInput, ExperimentCreateRequest
from oceanx.api.security import auth as auth_sec
from oceanx.api.services.dataset_service import DatasetService
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.config.settings import get_data_dir, settings, validate_runtime_environment
from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ArtifactMetadata,
    ExperimentExecutionSummary,
    LifecycleEvent,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.lifecycle import LifecycleManager
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import AdminContext, ExperimentDatabase
from oceanx.oceanx_engine.orchestration.worker import run_experiment_process_worker
from tests.fixtures.synthetic_datasets import populate_synthetic_oisst_cache


def _wait_terminal(client: TestClient, exp_id: str, headers: dict, timeout_s: float = 240.0) -> dict:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout_s:
        resp = client.get(f"/api/v1/experiments/{exp_id}/status", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        if data["is_terminal"]:
            return data
        time.sleep(0.2)
    raise TimeoutError(f"Experiment {exp_id} did not terminate within {timeout_s}s")


def test_no_test_dependencies_in_production_package():
    """Verify no module inside `oceanx/` imports from `tests`."""
    oceanx_root = Path("oceanx")
    violations = []
    for py_file in oceanx_root.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "tests" or alias.name.startswith("tests."):
                        violations.append(f"{py_file}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if node.module and (node.module == "tests" or node.module.startswith("tests.")):
                    violations.append(f"{py_file}: from {node.module} import ...")
    assert violations == [], f"Found forbidden test imports in production code: {violations}"


def test_process_pool_execution_pid_concurrency_and_duplicate_guard(tmp_path: Path, monkeypatch):
    """Verify real ProcessPoolExecutor execution in separate PIDs, concurrency, and duplicate prevention."""
    db_path = tmp_path / "proc.db"
    art_dir = tmp_path / "proc_art"
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    exp_routes.reset_orchestration_service()

    alpha_h = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}
    beta_h = {"X-API-Key": "key-tenant-beta", "X-Tenant-ID": "tenant_beta"}

    try:
        with TestClient(create_app()) as client:
            payload = {
                "name": "Process Pool Concurrent Test",
                "start_date": "2021-01-01",
                "end_date": "2021-06-30",
                "use_fast_synthetic": True,
                "analysis_spec": {"min_observations": 4, "bootstrap_replications": 10},
                "global_seed": 42,
            }
            r1 = client.post("/api/v1/experiments", json=payload, headers=alpha_h)
            r2 = client.post("/api/v1/experiments", json=payload, headers=beta_h)
            assert r1.status_code == 202 and r2.status_code == 202
            id1, id2 = r1.json()["experiment_id"], r2.json()["experiment_id"]

            st1 = _wait_terminal(client, id1, alpha_h)
            st2 = _wait_terminal(client, id2, beta_h)
            assert st1["status"] == "COMPLETED"
            assert st2["status"] == "COMPLETED"

            events = client.get(f"/api/v1/experiments/{id1}/events", headers=alpha_h).json()
            worker_evts = [e for e in events if e["event_type"] == "WORKER_STARTED"]
            assert worker_evts, "Expected WORKER_STARTED event"
            worker_pid = worker_evts[0]["diagnostic_info"].get("worker_pid")
            assert worker_pid is not None and worker_pid != os.getpid()
            assert worker_evts[0]["diagnostic_info"].get("execution_mode") == "process_pool"

            # Duplicate execution guard via direct DB claim and service submit
            svc = exp_routes.get_orchestration_service()
            assert svc.db.claim_experiment_for_execution(id1, "tenant_alpha", worker_pid=os.getpid()) is False
            with pytest.raises(ValueError, match="already exists"):
                svc.submit_experiment(
                    ExperimentCreateRequest(
                        name="Dup", start_date="2021-01-01", end_date="2021-02-01", use_fast_synthetic=True
                    ),
                    tenant_id="tenant_alpha",
                    experiment_id=id1,
                )
    finally:
        exp_routes.reset_orchestration_service()


def _is_pid_running(pid: int) -> bool:
    if os.name == "nt":
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            if ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return exit_code.value == 259
            return False
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def test_worker_authorization_and_timeout_handling(tmp_path: Path):
    """Verify worker rejects cross-tenant mismatch, kills timed-out worker OS PIDs, and blocks stale overwrites."""
    db_path = tmp_path / "auth_worker.db"
    art_dir = tmp_path / "auth_art"
    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)

    manifest = build_experiment_manifest(
        experiment_id="exp-worker-auth-01",
        name="Worker Ownership Test",
        start_date="2021-01-01",
        end_date="2021-01-10",
    )
    db.save_experiment_init(manifest, initial_state=LifecycleState.QUEUED, tenant_id="tenant_alpha")

    # Worker invoked with wrong tenant must fail-closed
    with pytest.raises(PermissionError, match="unauthorized|not owned"):
        run_experiment_process_worker(
            {
                "exp_id": "exp-worker-auth-01",
                "manifest_json": manifest.model_dump_json(),
                "global_seed": 42,
                "use_fast_synthetic": True,
                "tenant_id": "tenant_beta",
                "db_path": str(db_path),
                "artifact_dir": str(art_dir),
            }
        )

    # Timeout handling test using very short job_timeout_seconds
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=1, job_timeout_seconds=0.05)
    try:
        req = ExperimentCreateRequest(
            name="Timeout Trigger Experiment",
            start_date="2021-01-01",
            end_date="2021-06-30",
            use_fast_synthetic=True,
            analysis_spec=AnalysisSpecificationInput(min_observations=4, bootstrap_replications=50),
        )
        resp = svc.submit_experiment(req, tenant_id="tenant_alpha")
        t0 = time.perf_counter()
        st = None
        while time.perf_counter() - t0 < 10.0:
            st = svc.get_experiment_status(resp.experiment_id, tenant_id="tenant_alpha")
            if st.is_terminal:
                break
            time.sleep(0.05)
        assert st is not None and st.is_terminal is True
        assert st.status == "FAILED"
        events = svc.get_lifecycle_events(resp.experiment_id, tenant_id="tenant_alpha")
        timeout_evts = [e for e in events if e.event_type == "WORKER_TIMEOUT"]
        assert len(timeout_evts) == 1
        assert len([e for e in events if e.new_state == LifecycleState.FAILED]) == 1
        terminated_pid = timeout_evts[0].diagnostic_info.get("terminated_worker_pid")
        assert terminated_pid is not None and terminated_pid != os.getpid()
        assert timeout_evts[0].diagnostic_info.get("worker_alive_after_termination") is False
        assert _is_pid_running(int(terminated_pid)) is False
        assert svc.db.get_experiment_artifacts(resp.experiment_id, tenant_id="tenant_alpha") == []

        # Concurrent job submitted on a normal timeout service continues succeeding
        svc_ok = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2, job_timeout_seconds=180.0)
        try:
            ok_resp = svc_ok.submit_experiment(
                ExperimentCreateRequest(
                    name="Concurrent Sibling After Timeout",
                    start_date="2021-01-01",
                    end_date="2021-06-30",
                    use_fast_synthetic=True,
                    analysis_spec=AnalysisSpecificationInput(min_observations=4, bootstrap_replications=10),
                ),
                tenant_id="tenant_alpha",
            )
            t_ok = time.perf_counter()
            while time.perf_counter() - t_ok < 180.0:
                st_ok = svc_ok.get_experiment_status(ok_resp.experiment_id, tenant_id="tenant_alpha")
                if st_ok.is_terminal:
                    break
                time.sleep(0.1)
            assert st_ok.status == "COMPLETED"
        finally:
            svc_ok.shutdown(wait=True)

        # Terminal state guard: stale completion write must not overwrite FAILED
        from oceanx.oceanx_engine.orchestration.contracts import ExperimentExecutionSummary
        summary_row = svc.get_experiment_summary(resp.experiment_id, tenant_id="tenant_alpha")
        svc.db.update_experiment_completion(
            resp.experiment_id,
            ExperimentExecutionSummary(
                experiment_id=resp.experiment_id,
                name=summary_row.name,
                created_at_utc=summary_row.created_at_utc,
                manifest_hash=summary_row.manifest_hash,
                global_seed=42,
                lifecycle_state=LifecycleState.COMPLETED,
                is_full_success=True,
                is_partial_scientific_failure=False,
                started_at_utc="2026-01-01T00:00:00Z",
                completed_at_utc="2026-01-01T00:00:05Z",
                duration_seconds=5.0,
            ),
        )
        assert svc.get_experiment_status(resp.experiment_id, tenant_id="tenant_alpha").status == "FAILED"

        # Stale lifecycle event (e.g. dying worker COMPLETION) must be ignored once FAILED
        svc.db.record_lifecycle_event(
            resp.experiment_id,
            LifecycleEvent(
                event_id="evt_stale_completion_01",
                experiment_id=resp.experiment_id,
                timestamp_utc="2026-01-01T00:00:06Z",
                previous_state=LifecycleState.RUNNING,
                new_state=LifecycleState.COMPLETED,
                event_type="COMPLETION",
                diagnostic_info={"stale": True},
            ),
        )
        post_events = svc.get_lifecycle_events(resp.experiment_id, tenant_id="tenant_alpha")
        assert all(e.event_id != "evt_stale_completion_01" for e in post_events)
        assert svc.get_experiment_status(resp.experiment_id, tenant_id="tenant_alpha").status == "FAILED"
    finally:
        svc.shutdown(wait=True)


def test_startup_recovery_and_partial_failure_terminal_contract(tmp_path: Path, monkeypatch):
    """Verify QUEUED/RUNNING recovery on startup preserves artifacts and treats PARTIAL_FAILURE as terminal."""
    db_path = tmp_path / "recovery.db"
    art_dir = tmp_path / "recovery_art"
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    exp_routes.reset_orchestration_service()

    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)

    m_running = build_experiment_manifest("exp-stale-running", "Stale Running", "2021-01-01", "2021-01-10")
    m_queued = build_experiment_manifest("exp-stale-queued", "Stale Queued", "2021-01-01", "2021-01-10")
    m_partial = build_experiment_manifest("exp-partial-term", "Partial Terminal", "2021-01-01", "2021-01-10")

    db.save_experiment_init(m_running, initial_state=LifecycleState.RUNNING, tenant_id="tenant_alpha")
    db.save_experiment_init(m_queued, initial_state=LifecycleState.QUEUED, tenant_id="tenant_alpha")
    db.save_experiment_init(m_partial, initial_state=LifecycleState.PARTIAL_FAILURE, tenant_id="tenant_alpha")

    # Preserve existing artifact on stale RUNNING job
    exp_art_dir = db.get_tenant_artifact_dir("tenant_alpha", "exp-stale-running")
    preserved_file = exp_art_dir / "REP_0_partial.txt"
    preserved_file.write_text("preserved partial output")
    db.save_artifact_metadata(
        ArtifactMetadata(
            artifact_id="art_preserved_1",
            experiment_id="exp-stale-running",
            associated_id="REP_0",
            artifact_type="partial_log",
            file_path=str(preserved_file),
            file_size_bytes=preserved_file.stat().st_size,
            sha256_checksum=hashlib.sha256(preserved_file.read_bytes()).hexdigest(),
            created_at_utc="2026-01-01T00:00:00Z",
        )
    )

    # Confirm PARTIAL_FAILURE is terminal in LifecycleManager
    lm = LifecycleManager(initial_state=LifecycleState.RUNNING)
    lm.transition_to(LifecycleState.PARTIAL_FAILURE, event_type="PARTIAL_FAILURE")
    assert lm.is_terminal() is True

    headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}
    try:
        # Boot app lifespan -> triggers startup recovery
        with TestClient(create_app()) as client:
            for stale_id in ("exp-stale-running", "exp-stale-queued"):
                st = client.get(f"/api/v1/experiments/{stale_id}/status", headers=headers).json()
                assert st["status"] == "FAILED"
                assert st["is_terminal"] is True
                summary = client.get(f"/api/v1/experiments/{stale_id}", headers=headers).json()
                assert summary["is_full_success"] is False
                events = client.get(f"/api/v1/experiments/{stale_id}/events", headers=headers).json()
                assert any(e["event_type"] == "INTERRUPTED_RECOVERY" for e in events)

            # Preserved artifact remains intact & downloadable
            arts = client.get("/api/v1/experiments/exp-stale-running/artifacts", headers=headers)
            assert arts.status_code == 200 and len(arts.json()) == 1
            dl = client.get("/api/v1/experiments/exp-stale-running/artifacts/art_preserved_1/download", headers=headers)
            assert dl.status_code == 200 and dl.text == "preserved partial output"

            # PARTIAL_FAILURE untouched & terminal in status and cancel
            st_p = client.get("/api/v1/experiments/exp-partial-term/status", headers=headers).json()
            assert st_p["status"] == "PARTIAL_FAILURE"
            assert st_p["is_terminal"] is True
            cancel_p = client.post("/api/v1/experiments/exp-partial-term/cancel", headers=headers).json()
            assert cancel_p["status"] == "PARTIAL_FAILURE"
            assert "terminal" in cancel_p["message"].lower()

        # Verify app can start cleanly a second time after lifespan shutdown
        with TestClient(create_app()) as client2:
            assert client2.get("/api/v1/health").status_code == 200
    finally:
        exp_routes.reset_orchestration_service()


def test_artifact_api_containment_junction_and_replay_parity(tmp_path: Path, monkeypatch):
    """
    Verify:
    1. Artifact listing & download (content types, checksums, cross-tenant 404, traversal 400/404,
       symlink/junction containment 403).
    2. Real process-based replay parity within 1e-12, manifest hash mismatch (`FAILED`),
       and stored result tampering (`NUMERICAL_MISMATCH`).
    """
    db_path = tmp_path / "replay.db"
    art_dir = tmp_path / "replay_art"
    outside_dir = tmp_path / "outside_secret"
    outside_dir.mkdir(parents=True, exist_ok=True)
    secret_file = outside_dir / "secret.txt"
    secret_file.write_text("TOP_SECRET_DATA")

    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    exp_routes.reset_orchestration_service()

    alpha_h = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}
    beta_h = {"X-API-Key": "key-tenant-beta", "X-Tenant-ID": "tenant_beta"}
    auditor_h = {"X-API-Key": "key-tenant-auditor", "X-Tenant-ID": "tenant_alpha"}

    try:
        with TestClient(create_app()) as client:
            payload = {
                "name": "Replay & Artifact Verification",
                "start_date": "2021-01-01",
                "end_date": "2021-06-30",
                "use_fast_synthetic": True,
                "analysis_spec": {
                    "min_observations": 4,
                    "bootstrap_replications": 15,
                    "prot_threshold": 0.025,  # Non-default PROT for dynamic config check
                },
                "global_seed": 77,
            }
            resp = client.post("/api/v1/experiments", json=payload, headers=alpha_h)
            assert resp.status_code == 202
            exp_id = resp.json()["experiment_id"]

            st = _wait_terminal(client, exp_id, alpha_h)
            assert st["status"] == "COMPLETED"

            # Dynamic scientific configuration check: prot_threshold=0.025 read dynamically
            results_data = client.get(f"/api/v1/experiments/{exp_id}/results", headers=alpha_h).json()
            c1 = results_data["comparisons"]["REP_0_vs_REP_1"]
            assert c1["tost_result"]["prot_threshold"] == pytest.approx(0.025)

            # Artifact listing (no server path leaked)
            arts = client.get(f"/api/v1/experiments/{exp_id}/artifacts", headers=alpha_h)
            assert arts.status_code == 200
            art_list = arts.json()
            assert len(art_list) > 0
            assert "file_path" not in art_list[0]
            json_art = [a for a in art_list if a["filename"].endswith(".json")][0]

            # Valid download
            dl = client.get(
                f"/api/v1/experiments/{exp_id}/artifacts/{json_art['artifact_id']}/download",
                headers=alpha_h,
            )
            assert dl.status_code == 200
            assert "application/json" in dl.headers["content-type"]
            assert dl.headers.get("x-artifact-sha256") == json_art["sha256_checksum"]

            # Cross-tenant artifact isolation -> 404
            assert client.get(f"/api/v1/experiments/{exp_id}/artifacts", headers=beta_h).status_code == 404
            assert (
                client.get(
                    f"/api/v1/experiments/{exp_id}/artifacts/{json_art['artifact_id']}/download",
                    headers=beta_h,
                ).status_code
                == 404
            )

            # Path traversal attempt in artifact_id -> 400 or 404
            assert (
                client.get(
                    f"/api/v1/experiments/{exp_id}/artifacts/%2e%2e%2fsecret/download",
                    headers=alpha_h,
                ).status_code
                in (400, 404)
            )

            # Symlink / NTFS Junction escape detection -> 403
            svc = exp_routes.get_orchestration_service()
            exp_art_dir = svc.db.get_tenant_artifact_dir("tenant_alpha", exp_id)
            junction_dir = exp_art_dir / "escape_junc"
            if os.name == "nt":
                mk = subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(junction_dir), str(outside_dir)],
                    capture_output=True,
                    text=True,
                )
                created_link = mk.returncode == 0
            else:
                os.symlink(outside_dir, junction_dir)
                created_link = True

            if created_link:
                escaped_file = junction_dir / "secret.txt"
                with svc.db.get_connection() as conn:
                    conn.execute(
                        """
                        INSERT INTO result_artifacts (
                            artifact_id, experiment_id, associated_id, artifact_type,
                            file_path, file_size_bytes, sha256_checksum, created_at_utc
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                        """,
                        ("art_escape_1", exp_id, "REP_0", "escape", str(escaped_file), 15, "b" * 64, "2026-01-01T00:00:00Z"),
                    )
                    conn.commit()
                r_esc = client.get(f"/api/v1/experiments/{exp_id}/artifacts/art_escape_1/download", headers=alpha_h)
                assert r_esc.status_code == 403

            # Auth & RBAC checks on replay
            assert client.post(f"/api/v1/experiments/{exp_id}/replay").status_code == 401
            assert client.post(f"/api/v1/experiments/{exp_id}/replay", headers=auditor_h).status_code == 403
            assert client.post(f"/api/v1/experiments/{exp_id}/replay", headers=beta_h).status_code == 404

            # Real re-execution replay -> VERIFIED within 1e-12
            r_replay = client.post(f"/api/v1/experiments/{exp_id}/replay", headers=alpha_h)
            assert r_replay.status_code == 200
            rep_data = r_replay.json()
            assert rep_data["replay_status"] == "VERIFIED", f"Unexpected replay outcome: {rep_data}"
            assert rep_data["manifest_hash_verified"] is True
            assert rep_data["numerical_parity_verified"] is True
            assert rep_data["classification_parity_verified"] is True
            assert rep_data["max_numerical_diff"] <= 1e-12
            assert rep_data["worker_pid"] != os.getpid()
            assert len(rep_data["replay_provenance_sha256"]) == 64

            # Result tampering -> NUMERICAL_MISMATCH (distinguished from FAILED)
            with svc.db.get_connection() as conn:
                conn.execute(
                    "UPDATE representations SET regional_trend = regional_trend + 0.5 WHERE experiment_id = ? AND rep_id = 'REP_0';",
                    (exp_id,),
                )
                conn.commit()
            r_mismatch = client.post(f"/api/v1/experiments/{exp_id}/replay", headers=alpha_h).json()
            assert r_mismatch["replay_status"] == "NUMERICAL_MISMATCH"
            assert r_mismatch["manifest_hash_verified"] is True
            assert r_mismatch["numerical_parity_verified"] is False

            # Manifest tampering -> FAILED with manifest_hash_verified=False
            with svc.db.get_connection() as conn:
                row_m = conn.execute("SELECT manifest_json FROM experiments WHERE experiment_id = ?;", (exp_id,)).fetchone()
                tampered = json.loads(row_m["manifest_json"])
                tampered["name"] = "Tampered Manifest Name"
                conn.execute("UPDATE experiments SET manifest_json = ? WHERE experiment_id = ?;", (json.dumps(tampered), exp_id))
                conn.commit()
            r_fail = client.post(f"/api/v1/experiments/{exp_id}/replay", headers=alpha_h).json()
            assert r_fail["replay_status"] == "FAILED"
            assert r_fail["manifest_hash_verified"] is False
    finally:
        exp_routes.reset_orchestration_service()


def test_environment_config_and_api_keys_security(tmp_path: Path, monkeypatch, caplog):
    """
    Verify OCEANX_DATA_DIR, OCEANX_DB_PATH, OCEANX_ARTIFACT_DIR, OCEANX_CACHE_DIR,
    and OCEANX_API_KEYS work end-to-end without leaking API keys in logs/responses.
    """
    data_dir = tmp_path / "env_data"
    cache_dir = tmp_path / "env_cache"
    db_path = tmp_path / "env_db" / "custom.db"
    art_dir = tmp_path / "env_artifacts"
    (data_dir / "ancillary").mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)

    # Copy real lsmask & build one deterministic synthetic NOAA-shaped day so
    # DatasetService works under custom env paths without ignored production cache files.
    shutil.copy(get_data_dir() / "ancillary" / "lsmask.oisst.nc", data_dir / "ancillary" / "lsmask.oisst.nc")
    mask = load_official_noaa_land_sea_mask(
        mask_path=data_dir / "ancillary" / "lsmask.oisst.nc", bbox=settings.bbox
    )
    populate_synthetic_oisst_cache(cache_dir, ["2021-01-01"], mask=mask)

    secret_custom_key = "super-secret-env-key-999"
    monkeypatch.setenv("OCEANX_DATA_DIR", str(data_dir))
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    monkeypatch.setenv("OCEANX_API_KEYS", f"{secret_custom_key}:tenant_custom:researcher")

    exp_routes.reset_orchestration_service()
    try:
        paths = validate_runtime_environment()
        assert paths["data_dir"] == data_dir
        assert paths["cache_dir"] == cache_dir
        assert paths["db_path"] == db_path
        assert paths["artifact_dir"] == art_dir

        ds_svc = DatasetService()
        cov = ds_svc.get_dataset_coverage(start_date="2021-01-01", end_date="2021-01-02")
        assert cov.unique_available_valid_dates == 1

        with caplog.at_level("INFO"):
            with TestClient(create_app()) as client:
                # Default key rejected once OCEANX_API_KEYS overrides registry
                assert client.get("/api/v1/experiments", headers={"X-API-Key": "key-tenant-alpha"}).status_code == 401
                # Custom key accepted
                assert client.get("/api/v1/experiments", headers={"X-API-Key": secret_custom_key}).status_code == 200
                # Cross-tenant header rejected
                assert (
                    client.get(
                        "/api/v1/experiments",
                        headers={"X-API-Key": secret_custom_key, "X-Tenant-ID": "tenant_other"},
                    ).status_code
                    == 403
                )
                assert db_path.exists()
                assert art_dir.exists()

        assert secret_custom_key not in caplog.text

        # Malformed OCEANX_API_KEYS fails closed
        with pytest.raises(ValueError):
            auth_sec.load_api_keys_from_env("bad_entry_missing_colons")
    finally:
        exp_routes.reset_orchestration_service()
        monkeypatch.delenv("OCEANX_API_KEYS", raising=False)
        auth_sec.reset_default_keys()


def test_admin_persistence_fails_closed_without_context(tmp_path: Path):
    """Verify privileged DB admin queries fail closed without valid AdminContext."""
    db = ExperimentDatabase(db_path=tmp_path / "admin.db", artifact_dir=tmp_path / "art")
    with pytest.raises(PermissionError):
        db.admin_list_experiments(admin_auth=None)  # type: ignore[arg-type]
    with pytest.raises(PermissionError):
        db.admin_list_experiments(
            admin_auth=AdminContext(actor_id="attacker", admin_token="forged-token", audit_reason="test")
        )


def test_dataset_routes_domain_checksums_and_no_synthetic_sst_fallback(tmp_path: Path, monkeypatch):
    """
    Verify Prompt 4 dataset endpoints:
    1. Domain bounding-box filtering works on /dataset/info, /dataset/coverage, and /dataset/grid-sample.
    2. Checksum provenance fields are surfaced on /dataset/coverage and /dataset/grid-sample.
    3. When local NetCDF SST cache is empty, /dataset/grid-sample returns sst_available=False and
       sample_sst=None instead of fabricating synthetic SST data.
    """
    exp_routes.reset_orchestration_service()
    ds_headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}
    try:
        # Part A: isolated synthetic repository data with custom sub-domain +
        # date bounds + SHA-256 checksums. The official NOAA mask is real; the
        # five daily SST files are deterministic synthetic observations written
        # through NetCDFCache so the manifest checksums are genuine.
        route_data_dir = tmp_path / "route_data"
        (route_data_dir / "ancillary").mkdir(parents=True, exist_ok=True)
        shutil.copy(
            get_data_dir() / "ancillary" / "lsmask.oisst.nc",
            route_data_dir / "ancillary" / "lsmask.oisst.nc",
        )
        route_cache_dir = route_data_dir / "cache"
        route_mask = load_official_noaa_land_sea_mask(
            mask_path=route_data_dir / "ancillary" / "lsmask.oisst.nc",
            bbox=settings.bbox,
        )
        populate_synthetic_oisst_cache(
            route_cache_dir,
            [f"2021-01-0{day}" for day in range(1, 6)],
            mask=route_mask,
        )
        monkeypatch.setenv("OCEANX_DATA_DIR", str(route_data_dir))
        monkeypatch.setenv("OCEANX_CACHE_DIR", str(route_cache_dir))
        monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "ds_routes.db"))
        monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "ds_routes_art"))
        exp_routes.reset_orchestration_service()

        with TestClient(create_app()) as client:
            info_resp = client.get(
                "/api/v1/dataset/info",
                params={"lat_min": 6.0, "lat_max": 12.0, "lon_min": 82.0, "lon_max": 88.0},
                headers=ds_headers,
            )
            assert info_resp.status_code == 200
            info_data = info_resp.json()
            assert info_data["bounding_box"] == {"lat_min": 6.0, "lat_max": 12.0, "lon_min": 82.0, "lon_max": 88.0}
            assert info_data["total_grid_cells"] == 576

            cov_resp = client.get(
                "/api/v1/dataset/coverage",
                params={
                    "start_date": "2021-01-01",
                    "end_date": "2021-01-05",
                    "lat_min": 6.0,
                    "lat_max": 12.0,
                    "lon_min": 82.0,
                    "lon_max": 88.0,
                },
                headers=ds_headers,
            )
            assert cov_resp.status_code == 200
            cov_data = cov_resp.json()
            assert cov_data["total_expected_days"] == 5
            assert cov_data["unique_available_valid_dates"] == 5
            assert cov_data["cache_manifest_present"] is True
            assert cov_data["manifest_checksum_count"] > 0
            assert len(cov_data["coverage_timeseries"]) == 5
            assert cov_data["coverage_timeseries"][0]["sha256_checksum"]

            grid_resp = client.get(
                "/api/v1/dataset/grid-sample",
                params={"lat_min": 6.0, "lat_max": 12.0, "lon_min": 82.0, "lon_max": 88.0},
                headers=ds_headers,
            )
            assert grid_resp.status_code == 200
            grid_data = grid_resp.json()
            assert grid_data["lat_bounds"] == [6.0, 12.0]
            assert grid_data["lon_bounds"] == [82.0, 88.0]
            assert grid_data["sst_available"] is True
            assert grid_data["sample_sst"] is not None
            assert grid_data["sample_sha256"]

        # Part B: Empty SST cache must never fabricate synthetic SST
        empty_data_dir = tmp_path / "empty_sst_data"
        empty_cache_dir = tmp_path / "empty_sst_cache"
        (empty_data_dir / "ancillary").mkdir(parents=True, exist_ok=True)
        empty_cache_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(get_data_dir() / "ancillary" / "lsmask.oisst.nc", empty_data_dir / "ancillary" / "lsmask.oisst.nc")

        monkeypatch.setenv("OCEANX_DATA_DIR", str(empty_data_dir))
        monkeypatch.setenv("OCEANX_CACHE_DIR", str(empty_cache_dir))
        monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "ds_empty.db"))
        monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "ds_art"))
        exp_routes.reset_orchestration_service()

        with TestClient(create_app()) as empty_client:
            no_sst = empty_client.get("/api/v1/dataset/grid-sample", headers=ds_headers)
            assert no_sst.status_code == 200
            payload = no_sst.json()
            assert payload["sst_available"] is False
            assert payload["sample_sst"] is None
            assert payload["sst_unavailable_reason"]
            assert len(payload["ocean_mask"]) > 0
    finally:
        exp_routes.reset_orchestration_service()


def test_artifact_listing_api_never_exposes_legacy_server_paths(tmp_path: Path, monkeypatch):
    """Legacy Windows rows must be reduced to basenames by the HTTP listing API."""
    db_path = tmp_path / "legacy_listing.db"
    art_dir = tmp_path / "legacy_listing_art"
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    exp_routes.reset_orchestration_service()

    tenant = "tenant_alpha"
    experiment_id = "exp-legacy-listing-api"
    artifact_id = "art_legacy_listing_api"
    payload = b"legacy-listing-payload"

    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    db.save_experiment_init(
        build_experiment_manifest(experiment_id=experiment_id),
        tenant_id=tenant,
    )
    stored_file = db.get_tenant_artifact_dir(tenant, experiment_id) / "REP_0_dataset.nc"
    stored_file.parent.mkdir(parents=True, exist_ok=True)
    stored_file.write_bytes(payload)
    legacy_path = (
        r"C:\Users\someone\Desktop\Mini-Project\data\artifacts"
        f"\\{tenant}\\{experiment_id}\\REP_0_dataset.nc"
    )
    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO result_artifacts (
                artifact_id, experiment_id, associated_id, artifact_type,
                file_path, file_size_bytes, sha256_checksum, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                artifact_id,
                experiment_id,
                "REP_0",
                "netcdf_dataset",
                legacy_path,
                len(payload),
                hashlib.sha256(payload).hexdigest(),
                "2026-01-01T00:00:00Z",
            ),
        )
        conn.commit()

    headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": tenant}
    try:
        with TestClient(create_app()) as client:
            from oceanx.api.services import orchestration_service as service_module

            with monkeypatch.context() as posix_semantics:
                posix_semantics.setattr(service_module, "Path", PurePosixPath)
                response = client.get(
                    f"/api/v1/experiments/{experiment_id}/artifacts",
                    headers=headers,
                )
    finally:
        exp_routes.reset_orchestration_service()

    assert response.status_code == 200
    artifacts = response.json()
    assert len(artifacts) == 1
    item = artifacts[0]
    assert item["artifact_id"] == artifact_id
    assert item["filename"] == "REP_0_dataset.nc"
    assert all(separator not in item["filename"] for separator in ("/", "\\", ":"))
    assert item["content_type"] == "application/x-netcdf"
    assert "file_path" not in item
    assert "C:" not in response.text
    assert r"data\\artifacts" not in response.text


def test_custom_tenant_artifacts_preserved_across_restart_migration(tmp_path: Path, monkeypatch):
    """
    Regression test: custom tenants configured via OCEANX_API_KEYS must retain their
    <artifact_dir>/<tenant_id>/<experiment_id> layout across server restarts without
    migrate_unscoped_artifacts() relocating them into <artifact_dir>/unassigned/.
    """
    db_path = tmp_path / "custom_restart.db"
    art_dir = tmp_path / "custom_artifacts"
    custom_key = "key-custom-restart-001"
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    monkeypatch.setenv("OCEANX_API_KEYS", f"{custom_key}:tenant_pilot_custom:researcher")
    exp_routes.reset_orchestration_service()

    headers = {"X-API-Key": custom_key, "X-Tenant-ID": "tenant_pilot_custom"}
    try:
        with TestClient(create_app()) as client1:
            create_resp = client1.post(
                "/api/v1/experiments",
                headers=headers,
                json={
                    "name": "Custom Tenant Restart Test",
                    "start_date": "2021-01-01",
                    "end_date": "2021-06-30",
                    "use_fast_synthetic": True,
                    "analysis_spec": {"min_observations": 4, "bootstrap_replications": 10},
                    "global_seed": 42,
                },
            )
            assert create_resp.status_code == 202
            exp_id = create_resp.json()["experiment_id"]
            term = _wait_terminal(client1, exp_id, headers)
            assert term["status"] == "COMPLETED"

        # Simulate complete backend restart on same DB + artifact_dir + OCEANX_API_KEYS
        exp_routes.reset_orchestration_service()
        with TestClient(create_app()) as client2:
            assert not (art_dir / "unassigned" / "tenant_pilot_custom").exists()
            assert (art_dir / "tenant_pilot_custom" / exp_id).is_dir()

            list_resp = client2.get(f"/api/v1/experiments/{exp_id}/artifacts", headers=headers)
            assert list_resp.status_code == 200
            artifacts = list_resp.json()
            assert len(artifacts) >= 5

            dl_resp = client2.get(
                f"/api/v1/experiments/{exp_id}/artifacts/{artifacts[0]['artifact_id']}/download",
                headers=headers,
            )
            assert dl_resp.status_code == 200
            assert len(dl_resp.content) > 0
    finally:
        exp_routes.reset_orchestration_service()
        monkeypatch.delenv("OCEANX_API_KEYS", raising=False)
        auth_sec.reset_default_keys()


def test_artifact_download_verifies_sha256_integrity_and_replay_timeout_cleanup(tmp_path: Path, monkeypatch):
    """
    Verify:
    1. Artifact download recalculates SHA-256 against persisted metadata and rejects tampered files.
    2. Replay worker timeout terminates the replay child process before deleting the temporary workspace.
    """
    db_path = tmp_path / "integrity_replay.db"
    art_dir = tmp_path / "integrity_art"
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    exp_routes.reset_orchestration_service()
    alpha_h = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}

    try:
        with TestClient(create_app()) as client:
            resp = client.post(
                "/api/v1/experiments",
                headers=alpha_h,
                json={
                    "name": "Integrity & Replay Timeout Test",
                    "start_date": "2021-01-01",
                    "end_date": "2021-06-30",
                    "use_fast_synthetic": True,
                    "analysis_spec": {"min_observations": 4, "bootstrap_replications": 10},
                    "global_seed": 42,
                },
            )
            assert resp.status_code == 202
            exp_id = resp.json()["experiment_id"]
            st = _wait_terminal(client, exp_id, alpha_h)
            assert st["status"] == "COMPLETED"

            arts = client.get(f"/api/v1/experiments/{exp_id}/artifacts", headers=alpha_h).json()
            target_art = [a for a in arts if a["filename"].endswith(".json")][0]

            # Corrupt file on disk without updating DB checksum
            svc = exp_routes.get_orchestration_service()
            _meta, resolved = svc.db.resolve_artifact_file(exp_id, target_art["artifact_id"], "tenant_alpha")
            resolved.write_bytes(b'{"tampered": true}')

            bad_dl = client.get(
                f"/api/v1/experiments/{exp_id}/artifacts/{target_art['artifact_id']}/download",
                headers=alpha_h,
            )
            assert bad_dl.status_code == 500
            assert "integrity" in bad_dl.json()["error"]["message"].lower()

            # Force replay timeout -> child PID must be killed and temp dir cleanly removed; original artifacts intact
            tmp_root = Path(tempfile.gettempdir())
            before_dirs = {p.name for p in tmp_root.glob("oceanx_replay_*")}
            orig_arts_before = [(a["artifact_id"], a["sha256_checksum"]) for a in arts]

            orig_timeout = svc.job_timeout_seconds
            svc.job_timeout_seconds = 0.05
            try:
                timeout_replay = client.post(f"/api/v1/experiments/{exp_id}/replay", headers=alpha_h)
            finally:
                svc.job_timeout_seconds = orig_timeout

            assert timeout_replay.status_code == 200
            rdata = timeout_replay.json()
            assert rdata["replay_status"] == "FAILED"
            assert "timed out" in (rdata["error_message"] or "").lower()
            assert rdata["worker_pid"] is not None and rdata["worker_pid"] != os.getpid()
            assert _is_pid_running(int(rdata["worker_pid"])) is False
            after_dirs = {p.name for p in tmp_root.glob("oceanx_replay_*")}
            assert (after_dirs - before_dirs) == set()

            # Empty (0-byte) and multi-chunk large (> 256 KB) artifact SHA-256 verification
            exp_art_dir = svc.db.get_tenant_artifact_dir("tenant_alpha", exp_id)
            empty_f = exp_art_dir / "empty_valid.txt"
            empty_f.write_bytes(b"")
            large_bytes = b"OCEANX_STREAM_BLOCK_" * 15000  # 300 KB (> 64 KB chunk size)
            large_f = exp_art_dir / "large_valid.bin"
            large_f.write_bytes(large_bytes)
            for aid, fpath, data_b in (
                ("art_empty_ok", empty_f, b""),
                ("art_large_ok", large_f, large_bytes),
            ):
                svc.db.save_artifact_metadata(
                    ArtifactMetadata(
                        artifact_id=aid,
                        experiment_id=exp_id,
                        associated_id="REP_0",
                        artifact_type="binary_test",
                        file_path=str(fpath),
                        file_size_bytes=len(data_b),
                        sha256_checksum=hashlib.sha256(data_b).hexdigest(),
                        created_at_utc="2026-01-01T00:00:00Z",
                    )
                )
            r_empty = client.get(f"/api/v1/experiments/{exp_id}/artifacts/art_empty_ok/download", headers=alpha_h)
            assert r_empty.status_code == 200 and r_empty.content == b""
            r_large = client.get(f"/api/v1/experiments/{exp_id}/artifacts/art_large_ok/download", headers=alpha_h)
            assert r_large.status_code == 200 and r_large.content == large_bytes

            # Missing artifact file on disk returns 404
            large_f.unlink()
            assert client.get(f"/api/v1/experiments/{exp_id}/artifacts/art_large_ok/download", headers=alpha_h).status_code == 404
            assert [(a["artifact_id"], a["sha256_checksum"]) for a in arts] == orig_arts_before

            # Concurrent replays run independently without sharing temp workspaces and clean up completely
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=2) as tp:
                f_rep1 = tp.submit(svc.replay_experiment, exp_id, "tenant_alpha", "user_1")
                f_rep2 = tp.submit(svc.replay_experiment, exp_id, "tenant_alpha", "user_2")
                res_rep1 = f_rep1.result(timeout=60)
                res_rep2 = f_rep2.result(timeout=60)
            assert res_rep1.replay_status == "VERIFIED" and res_rep2.replay_status == "VERIFIED"
            assert res_rep1.replay_id != res_rep2.replay_id
            assert ({p.name for p in tmp_root.glob("oceanx_replay_*")} - before_dirs) == set()
    finally:
        exp_routes.reset_orchestration_service()


class _ControlledProcessDouble:
    """Deterministic process double exercising all OS process termination & reaping edge cases."""

    def __init__(
        self,
        pid: int = 99999,
        alive_sequence=None,
        join_sequence=None,
        exitcode_value=0,
        raise_on_terminate: Exception | None = None,
        raise_on_kill: Exception | None = None,
        raise_on_exitcode: bool = False,
        on_terminate_alive: bool | None = None,
        on_kill_alive: bool | None = None,
        on_terminate_join: Exception | None = None,
    ):
        self.pid = pid
        self._alive_sequence = list(alive_sequence) if alive_sequence is not None else [False]
        self._join_sequence = list(join_sequence) if join_sequence is not None else [None]
        self._exitcode_value = exitcode_value
        self._raise_on_terminate = raise_on_terminate
        self._raise_on_kill = raise_on_kill
        self._raise_on_exitcode = raise_on_exitcode
        self._on_terminate_alive = on_terminate_alive
        self._on_kill_alive = on_kill_alive
        self._on_terminate_join = on_terminate_join
        self.terminate_calls = 0
        self.kill_calls = 0
        self.join_calls = []

    def start(self):
        return None

    def is_alive(self) -> bool:
        val = self._alive_sequence.pop(0) if len(self._alive_sequence) > 1 else self._alive_sequence[0]
        if isinstance(val, BaseException):
            raise val
        return bool(val)

    def terminate(self):
        self.terminate_calls += 1
        if self._on_terminate_alive is not None:
            self._alive_sequence = [self._on_terminate_alive]
        if self._on_terminate_join is not None:
            self._join_sequence = [self._on_terminate_join]
        if self._raise_on_terminate is not None:
            raise self._raise_on_terminate

    def kill(self):
        self.kill_calls += 1
        if self._on_kill_alive is not None:
            self._alive_sequence = [self._on_kill_alive]
        if self._raise_on_kill is not None:
            raise self._raise_on_kill

    def join(self, timeout=None):
        self.join_calls.append(timeout)
        eff = self._join_sequence.pop(0) if len(self._join_sequence) > 1 else self._join_sequence[0]
        if isinstance(eff, BaseException):
            raise eff

    @property
    def exitcode(self):
        if self._raise_on_exitcode:
            raise OSError("exitcode unavailable")
        return self._exitcode_value


def test_verified_process_termination_helper_edge_cases():
    """Verify _terminate_and_join_process across normal exit, terminate, kill, exceptions, and stubborn alive PIDs."""
    from oceanx.api.services.orchestration_service import (
        ProcessTerminationError,
        _terminate_and_join_process,
    )

    # 1. None / already dead -> reaped without terminate/kill
    assert _terminate_and_join_process(None) is None
    dead_proc = _ControlledProcessDouble(pid=101, alive_sequence=[False, False], exitcode_value=0)
    assert _terminate_and_join_process(dead_proc, grace_seconds=0.05) == 0
    assert dead_proc.terminate_calls == 0 and dead_proc.kill_calls == 0
    assert len(dead_proc.join_calls) == 1

    # 2. Exits gracefully after terminate() -> kill() not invoked
    graceful = _ControlledProcessDouble(pid=102, alive_sequence=[True], on_terminate_alive=False, exitcode_value=-15)
    assert _terminate_and_join_process(graceful, grace_seconds=0.05) == -15
    assert graceful.terminate_calls == 1 and graceful.kill_calls == 0

    # 3. Ignores terminate(), exits after forceful kill()
    stubborn = _ControlledProcessDouble(
        pid=103, alive_sequence=[True], on_terminate_alive=True, on_kill_alive=False, exitcode_value=-9
    )
    assert _terminate_and_join_process(stubborn, grace_seconds=0.05) == -9
    assert stubborn.terminate_calls == 1 and stubborn.kill_calls == 1

    # 4. Remains alive even after forceful kill() -> must raise ProcessTerminationError
    unkillable = _ControlledProcessDouble(
        pid=104, alive_sequence=[True], on_terminate_alive=True, on_kill_alive=True
    )
    with pytest.raises(ProcessTerminationError, match="remained alive") as exc_info:
        _terminate_and_join_process(unkillable, grace_seconds=0.02)
    assert exc_info.value.pid == 104 and exc_info.value.alive is True

    # 5. terminate() raises, process exits between checks -> succeeds & reaps cleanly
    race_dead = _ControlledProcessDouble(
        pid=105,
        alive_sequence=[True],
        raise_on_terminate=ProcessLookupError("already exited"),
        on_terminate_alive=False,
        exitcode_value=0,
    )
    assert _terminate_and_join_process(race_dead, grace_seconds=0.02) == 0
    assert race_dead.kill_calls == 0

    # 6. terminate() AND kill() both raise while still alive -> raises ProcessTerminationError preserving cause
    both_fail = _ControlledProcessDouble(
        pid=106,
        alive_sequence=[True],
        raise_on_terminate=PermissionError("denied terminate"),
        raise_on_kill=PermissionError("denied kill"),
        on_terminate_alive=True,
        on_kill_alive=True,
    )
    with pytest.raises(ProcessTerminationError) as err_both:
        _terminate_and_join_process(both_fail, grace_seconds=0.02)
    assert isinstance(err_both.value.cause, PermissionError)

    # 7. Exit code unavailable while confirmed exited & reaped -> returns None without failing
    no_exitcode = _ControlledProcessDouble(
        pid=107, alive_sequence=[True], on_terminate_alive=False, raise_on_exitcode=True
    )
    assert _terminate_and_join_process(no_exitcode, grace_seconds=0.02) is None


def test_experiment_and_replay_termination_failure_semantics_and_late_write_blocking(tmp_path: Path):
    """
    Verify:
    1. When experiment worker termination fails, supervisor records WORKER_TERMINATION_FAILED (not success),
       marks worker_alive_after_termination=True, and blocks any late representation/comparison/artifact writes.
    2. When replay worker termination fails, its temporary workspace is NOT deleted (cleanup pending) and
       cleanup_pending_replay_workspaces() refuses deletion until the worker is confirmed dead.
    3. OrchestrationService.shutdown(wait=False) raises ProcessTerminationError if an active worker refuses exit.
    """
    from unittest.mock import patch
    from oceanx.api.services.orchestration_service import ProcessTerminationError
    from oceanx.oceanx_engine.orchestration.contracts import RepresentationExecutionResult

    db_path = tmp_path / "term_fail.db"
    art_dir = tmp_path / "term_art"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2, job_timeout_seconds=0.05)

    class _FakeQueue:
        def get_nowait(self):
            raise TimeoutError("no output")
        def close(self):
            pass
        def join_thread(self):
            pass

    try:
        # Part A: Experiment worker stays alive after terminate & kill
        unkillable_exp_proc = _ControlledProcessDouble(
            pid=44401, alive_sequence=[True], on_terminate_alive=True, on_kill_alive=True
        )
        with patch.object(svc._mp_ctx, "Process", return_value=unkillable_exp_proc), patch.object(
            svc._mp_ctx, "Queue", return_value=_FakeQueue()
        ):
            req = ExperimentCreateRequest(
                name="Unkillable Worker Timeout",
                start_date="2021-01-01",
                end_date="2021-06-30",
                use_fast_synthetic=True,
                analysis_spec=AnalysisSpecificationInput(min_observations=4, bootstrap_replications=10),
            )
            resp = svc.submit_experiment(req, tenant_id="tenant_alpha")
            t0 = time.perf_counter()
            while time.perf_counter() - t0 < 5.0:
                st = svc.get_experiment_status(resp.experiment_id, tenant_id="tenant_alpha")
                if st.is_terminal:
                    break
                time.sleep(0.02)

        assert st.status == "FAILED"
        events = svc.get_lifecycle_events(resp.experiment_id, tenant_id="tenant_alpha")
        term_fail_evts = [e for e in events if e.event_type == "WORKER_TERMINATION_FAILED"]
        assert len(term_fail_evts) == 1
        assert term_fail_evts[0].diagnostic_info.get("worker_alive_after_termination") is True
        assert not any(e.event_type == "WORKER_TIMEOUT" for e in events)

        # Late representation & artifact writes from orphan worker are blocked once FAILED
        late_manifest = build_experiment_manifest(
            experiment_id=resp.experiment_id,
            name="Unkillable Worker Timeout",
            start_date="2021-01-01",
            end_date="2021-06-30",
        )
        svc.db.save_representation_result(
            resp.experiment_id,
            RepresentationExecutionResult(
                rep_id="REP_0",
                config=late_manifest.representations["REP_0"],
                status="SUCCESS",
                validation_passed=True,
                provenance_hash="a" * 64,
            ),
        )
        orphan_file = svc.db.get_tenant_artifact_dir("tenant_alpha", resp.experiment_id) / "late_orphan.txt"
        orphan_file.write_text("late orphan output")
        svc.db.save_artifact_metadata(
            ArtifactMetadata(
                artifact_id="art_orphan_late",
                experiment_id=resp.experiment_id,
                associated_id="REP_0",
                artifact_type="late",
                file_path=str(orphan_file),
                file_size_bytes=orphan_file.stat().st_size,
                sha256_checksum=hashlib.sha256(orphan_file.read_bytes()).hexdigest(),
                created_at_utc="2026-01-01T00:00:00Z",
            )
        )
        assert svc.db.get_experiment_artifacts(resp.experiment_id, tenant_id="tenant_alpha") == []
        assert svc.get_experiment_status(resp.experiment_id, tenant_id="tenant_alpha").completed_representations == 0

        # Late validation diagnostics and late FAILED completion overwrites must also be blocked after terminal timeout
        svc.db.record_validation_diagnostic(resp.experiment_id, "REP_0", "late_check", True, "Should be blocked")
        assert svc.db.get_validation_diagnostics(resp.experiment_id, tenant_id="tenant_alpha") == []
        orig_summary = svc.get_experiment_summary(resp.experiment_id, tenant_id="tenant_alpha")
        svc.db.update_experiment_completion(
            resp.experiment_id,
            ExperimentExecutionSummary(
                experiment_id=resp.experiment_id,
                name="Overwrite Attempt",
                lifecycle_state=LifecycleState.FAILED,
                is_full_success=False,
                is_partial_scientific_failure=False,
                created_at_utc=orig_summary.created_at_utc,
                started_at_utc=orig_summary.created_at_utc,
                completed_at_utc="2099-01-01T00:00:00Z",
                duration_seconds=999.0,
                manifest_hash=orig_summary.manifest_hash,
                global_seed=42,
                error_details=["Stale late overwrite"],
                overall_stability="UNAVAILABLE",
            ),
        )
        after_summary = svc.get_experiment_summary(resp.experiment_id, tenant_id="tenant_alpha")
        assert after_summary.completed_at_utc != "2099-01-01T00:00:00Z"
        assert "Stale late overwrite" not in (after_summary.error_message or "")

        # Part B: Seed a valid completed experiment, then test replay termination failure preserves workspace
        svc_real = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2, job_timeout_seconds=180.0)
        try:
            ok_req = ExperimentCreateRequest(
                name="Completed Baseline For Replay Fail",
                start_date="2021-01-01",
                end_date="2021-06-30",
                use_fast_synthetic=True,
                analysis_spec=AnalysisSpecificationInput(min_observations=4, bootstrap_replications=10),
            )
            ok_resp = svc_real.submit_experiment(ok_req, tenant_id="tenant_alpha")
            t1 = time.perf_counter()
            while time.perf_counter() - t1 < 180.0:
                if svc_real.get_experiment_status(ok_resp.experiment_id, tenant_id="tenant_alpha").is_terminal:
                    break
                time.sleep(0.05)
            orig_arts = svc_real.list_artifacts(ok_resp.experiment_id, tenant_id="tenant_alpha")
            assert len(orig_arts) >= 5

            tmp_root = Path(tempfile.gettempdir())
            before_dirs = {p.name for p in tmp_root.glob("oceanx_replay_*")}
            unkillable_replay_proc = _ControlledProcessDouble(
                pid=44402, alive_sequence=[True], on_terminate_alive=True, on_kill_alive=True
            )
            svc_real.job_timeout_seconds = 0.05
            with patch.object(svc_real._mp_ctx, "Process", return_value=unkillable_replay_proc), patch.object(
                svc_real._mp_ctx, "Queue", return_value=_FakeQueue()
            ):
                rep_fail = svc_real.replay_experiment(ok_resp.experiment_id, tenant_id="tenant_alpha")

            assert rep_fail.replay_status == "FAILED"
            assert "cleanup pending" in (rep_fail.error_message or "").lower()
            after_dirs = {p.name for p in tmp_root.glob("oceanx_replay_*")}
            preserved_dirs = after_dirs - before_dirs
            assert len(preserved_dirs) == 1, f"Expected preserved workspace while worker alive, got {preserved_dirs}"
            preserved_ws = tmp_root / next(iter(preserved_dirs))
            assert preserved_ws.exists()

            # Deferred cleanup MUST NOT delete workspace while worker is still alive
            c1 = svc_real.cleanup_pending_replay_workspaces()
            assert rep_fail.replay_id in c1["still_pending"]
            assert preserved_ws.exists()

            # Once worker finally dies, deferred cleanup safely removes workspace
            unkillable_replay_proc._alive_sequence = [False]
            c2 = svc_real.cleanup_pending_replay_workspaces()
            assert rep_fail.replay_id in c2["cleaned"]
            assert not preserved_ws.exists()

            # Original artifacts untouched
            assert [(a.artifact_id, a.sha256_checksum) for a in svc_real.list_artifacts(ok_resp.experiment_id, tenant_id="tenant_alpha")] == [
                (a.artifact_id, a.sha256_checksum) for a in orig_arts
            ]

            # Part C: shutdown(wait=False) propagates ProcessTerminationError if active experiment or replay workers cannot be killed
            unkillable_shutdown_proc = _ControlledProcessDouble(
                pid=44403, alive_sequence=[True], on_terminate_alive=True, on_kill_alive=True
            )
            svc_real._active_tasks["exp-shutdown-stubborn"] = {"process": unkillable_shutdown_proc}
            with pytest.raises(ProcessTerminationError, match="Failed to terminate"):
                svc_real.shutdown(wait=False)
            svc_real._active_tasks.pop("exp-shutdown-stubborn", None)

            unkillable_replay_shutdown = _ControlledProcessDouble(
                pid=44404, alive_sequence=[True], on_terminate_alive=True, on_kill_alive=True
            )
            svc_real._active_replay_processes["rep-shutdown-stubborn"] = unkillable_replay_shutdown
            with pytest.raises(ProcessTerminationError, match="Failed to terminate"):
                svc_real.shutdown(wait=False)
            svc_real._active_replay_processes.pop("rep-shutdown-stubborn", None)
        finally:
            svc_real.shutdown(wait=True)
    finally:
        svc.shutdown(wait=True)


def test_process_reap_failures_and_is_alive_errors(tmp_path: Path):
    """
    Deterministic verification of all process-reaping and liveness-confirmation failure paths:
    1. join() raising while process remains alive -> escalates & raises ProcessTerminationError(alive=True, reaped=False).
    2. join() raising after process exits -> raises ProcessTerminationError(pid=..., alive=False, reaped=False, cause=join_exc).
    3. is_alive() raising during final confirmation -> raises ProcessTerminationError(alive=None, reaped=False), never reports success.
    4. Successful join and confirmed process exit -> returns exitcode cleanly without error.
    5. Experiment timeout handling when reaping fails -> records WORKER_TERMINATION_FAILED (EXITED_REAP_FAILED), not WORKER_TIMEOUT.
    6. Replay workspace preserved when reaping fails; cleanup_pending_replay_workspaces() refuses deletion until reaping succeeds.
    """
    from unittest.mock import patch
    from oceanx.api.services.orchestration_service import (
        ProcessTerminationError,
        _terminate_and_join_process,
    )

    # 1. join() raises while process remains alive even after kill() -> alive=True, reaped=False
    join_fail_alive = _ControlledProcessDouble(
        pid=5101,
        alive_sequence=[True],
        join_sequence=[OSError("waitpid ECHILD during term"), OSError("waitpid EIO during kill")],
        on_terminate_alive=True,
        on_kill_alive=True,
    )
    with pytest.raises(ProcessTerminationError, match="remained alive") as exc1:
        _terminate_and_join_process(join_fail_alive, grace_seconds=0.02)
    assert exc1.value.pid == 5101
    assert exc1.value.alive is True
    assert exc1.value.reaped is False
    assert isinstance(exc1.value.cause, OSError)

    # 1b. Transient join() error during terminate(), then kill() succeeds & second join() reaps cleanly -> succeeds
    join_transient_then_reaped = _ControlledProcessDouble(
        pid=5102,
        alive_sequence=[True],
        join_sequence=[OSError("transient EINTR on term join"), None],
        on_terminate_alive=True,
        on_kill_alive=False,
        exitcode_value=-9,
    )
    assert _terminate_and_join_process(join_transient_then_reaped, grace_seconds=0.02) == -9
    assert join_transient_then_reaped.kill_calls == 1

    # 2a. Already-exited process where join() fails -> must raise ProcessTerminationError(alive=False, reaped=False, cause=...)
    already_exited_unreaped = _ControlledProcessDouble(
        pid=5103,
        alive_sequence=[False, False],
        join_sequence=[OSError("waitpid failed on exited PID 5103")],
    )
    with pytest.raises(ProcessTerminationError, match="failed to join/reap") as exc2a:
        _terminate_and_join_process(already_exited_unreaped, grace_seconds=0.02)
    assert exc2a.value.pid == 5103
    assert exc2a.value.alive is False
    assert exc2a.value.reaped is False
    assert isinstance(exc2a.value.cause, OSError)

    # 2b. Exited after terminate() but join() raises -> raises ProcessTerminationError(alive=False, reaped=False, cause=...)
    term_exited_unreaped = _ControlledProcessDouble(
        pid=5104,
        alive_sequence=[True],
        on_terminate_alive=False,
        join_sequence=[RuntimeError("reap failure post-terminate")],
    )
    with pytest.raises(ProcessTerminationError, match="failed to join/reap") as exc2b:
        _terminate_and_join_process(term_exited_unreaped, grace_seconds=0.02)
    assert exc2b.value.pid == 5104
    assert exc2b.value.alive is False
    assert exc2b.value.reaped is False
    assert isinstance(exc2b.value.cause, RuntimeError)
    assert term_exited_unreaped.kill_calls == 0

    # 3. is_alive() raises during final post-kill confirmation -> cannot confirm termination
    alive_probe_broken = _ControlledProcessDouble(
        pid=5105,
        alive_sequence=[True, True, RuntimeError("is_alive Handle closed unexpectedly")],
        join_sequence=[None, None],
        on_terminate_alive=None,
        on_kill_alive=None,
    )
    with pytest.raises(ProcessTerminationError, match="Unable to confirm liveness") as exc3:
        _terminate_and_join_process(alive_probe_broken, grace_seconds=0.02)
    assert exc3.value.pid == 5105
    assert exc3.value.alive is None
    assert exc3.value.reaped is False
    assert isinstance(exc3.value.cause, RuntimeError)

    # 4. Successful join and confirmed process exit -> returns exitcode cleanly
    clean_reaped = _ControlledProcessDouble(
        pid=5106,
        alive_sequence=[True],
        join_sequence=[None],
        on_terminate_alive=False,
        exitcode_value=0,
    )
    assert _terminate_and_join_process(clean_reaped, grace_seconds=0.02) == 0

    # 5 & 6. Supervisor timeout & replay cleanup preservation when reaping fails, then deferred cleanup when reaping succeeds
    db_path = tmp_path / "reap_fail.db"
    art_dir = tmp_path / "reap_art"
    svc = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2, job_timeout_seconds=0.05)

    class _FakeQueue:
        def get_nowait(self):
            raise TimeoutError("no output")
        def close(self):
            pass
        def join_thread(self):
            pass

    try:
        # Part 5: Experiment worker times out, exits on terminate, but join() raises during reaping
        exp_reap_fail_proc = _ControlledProcessDouble(
            pid=55101,
            alive_sequence=[True],
            on_terminate_alive=False,
            on_terminate_join=OSError("supervisor reap failure"),
        )
        with patch.object(svc._mp_ctx, "Process", return_value=exp_reap_fail_proc), patch.object(
            svc._mp_ctx, "Queue", return_value=_FakeQueue()
        ):
            req = ExperimentCreateRequest(
                name="Timeout Reap Fail",
                start_date="2021-01-01",
                end_date="2021-06-30",
                use_fast_synthetic=True,
                analysis_spec=AnalysisSpecificationInput(min_observations=4, bootstrap_replications=10),
            )
            resp = svc.submit_experiment(req, tenant_id="tenant_alpha")
            t0 = time.perf_counter()
            while time.perf_counter() - t0 < 5.0:
                st = svc.get_experiment_status(resp.experiment_id, tenant_id="tenant_alpha")
                if st.is_terminal:
                    break
                time.sleep(0.02)

        assert st.status == "FAILED"
        events = svc.get_lifecycle_events(resp.experiment_id, tenant_id="tenant_alpha")
        fail_evts = [e for e in events if e.event_type == "WORKER_TERMINATION_FAILED"]
        assert len(fail_evts) == 1
        assert fail_evts[0].diagnostic_info.get("worker_alive_after_termination") is False
        assert fail_evts[0].diagnostic_info.get("worker_reaped") is False
        assert fail_evts[0].diagnostic_info.get("recovery_state") == "EXITED_REAP_FAILED"
        assert not any(e.event_type == "WORKER_TIMEOUT" for e in events)

        # Part 6: Seed valid experiment, then verify replay preserves workspace when join() or is_alive() fails on reap
        # Allow generous time for valid baseline synthesis before exercising strict 0.05s reap failure below.
        svc_ok = OrchestrationService(db_path=db_path, artifact_dir=art_dir, max_workers=2, job_timeout_seconds=180.0)
        try:
            ok_req = ExperimentCreateRequest(
                name="Completed Baseline For Reap Fail",
                start_date="2021-01-01",
                end_date="2021-06-30",
                use_fast_synthetic=True,
                analysis_spec=AnalysisSpecificationInput(min_observations=4, bootstrap_replications=10),
            )
            ok_resp = svc_ok.submit_experiment(ok_req, tenant_id="tenant_alpha")
            t1 = time.perf_counter()
            ok_status = svc_ok.get_experiment_status(ok_resp.experiment_id, tenant_id="tenant_alpha")
            while time.perf_counter() - t1 < 180.0:
                ok_status = svc_ok.get_experiment_status(ok_resp.experiment_id, tenant_id="tenant_alpha")
                if ok_status.is_terminal:
                    break
                time.sleep(0.05)
            assert ok_status.is_terminal
            assert getattr(ok_status.status, "value", ok_status.status) == "COMPLETED"

            tmp_root = Path(tempfile.gettempdir())
            before_dirs = {p.name for p in tmp_root.glob("oceanx_replay_*")}
            # Exited after terminate(), but join() raises persistently -> must NOT delete workspace!
            unreaped_replay_proc = _ControlledProcessDouble(
                pid=55201,
                alive_sequence=[True],
                on_terminate_alive=False,
                join_sequence=[None, OSError("replay reap failure")],
            )
            svc_ok.job_timeout_seconds = 0.05
            with patch.object(svc_ok._mp_ctx, "Process", return_value=unreaped_replay_proc), patch.object(
                svc_ok._mp_ctx, "Queue", return_value=_FakeQueue()
            ):
                rep_reap_fail = svc_ok.replay_experiment(ok_resp.experiment_id, tenant_id="tenant_alpha")

            assert rep_reap_fail.replay_status == "FAILED"
            assert "cleanup pending" in (rep_reap_fail.error_message or "").lower()
            after_dirs = {p.name for p in tmp_root.glob("oceanx_replay_*")}
            preserved_dirs = after_dirs - before_dirs
            assert len(preserved_dirs) == 1
            preserved_ws = tmp_root / next(iter(preserved_dirs))
            assert preserved_ws.exists()

            # Deferred cleanup MUST refuse deletion while join() keeps raising
            c_still = svc_ok.cleanup_pending_replay_workspaces()
            assert rep_reap_fail.replay_id in c_still["still_pending"]
            assert preserved_ws.exists()

            # Once join() succeeds and is_alive() returns False, deferred cleanup removes workspace safely
            unreaped_replay_proc._join_sequence = [None]
            unreaped_replay_proc._alive_sequence = [False]
            c_done = svc_ok.cleanup_pending_replay_workspaces()
            assert rep_reap_fail.replay_id in c_done["cleaned"]
            assert not preserved_ws.exists()
        finally:
            svc_ok.shutdown(wait=True)
    finally:
        svc.shutdown(wait=True)
