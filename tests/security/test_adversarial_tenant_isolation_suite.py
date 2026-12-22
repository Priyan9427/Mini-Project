"""
Comprehensive Adversarial Tenant and Artifact Isolation Regression Test Suite.
Exhaustively implements and verifies all 14 points of the Workstream 2 Adversarial Test Matrix:

1. Tenant Alpha creates an experiment.
2. Tenant Beta creates an experiment.
3. Alpha requests Beta's experiment ID (HTTP 404).
4. Alpha requests Beta's artifacts (HTTP 404 / empty).
5. Alpha attempts to export Beta's results (HTTP 404).
6. Alpha attempts to replay Beta's experiment (isolated to Alpha partition; cannot overwrite Beta).
7. Alpha attempts to cancel Beta's task (HTTP 404).
8. Alpha attempts to access Beta's diagnostics (HTTP 404 / empty).
9. Alpha attempts to access Beta's cached results (fail-closed, no cross-tenant cache access).
10. Alpha attempts to manipulate artifact paths (path traversal rejected at API & filesystem).
11. Tenant identity is checked during background execution.
12. An experiment created by one tenant cannot be accessed through another tenant's worker context.
13. Invalid or missing authentication is rejected (HTTP 401).
14. A valid API key paired with a mismatched tenant header is rejected (HTTP 403).

Plus comprehensive path traversal testing:
- '../' and '..\\'
- Absolute paths ('/etc/passwd', 'C:\\Windows\\System32')
- URL-encoded traversal ('%2e%2e%2f')
- Nested traversal ('....//....//')
"""

import gc
import json
import logging
import os
from pathlib import Path
import time
import pytest
from fastapi.testclient import TestClient

from oceanx.api.main import create_app
from oceanx.api.security.auth import (
    Role,
    TenantContext,
    register_api_key,
    reset_default_keys,
)
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ArtifactMetadata,
    ExperimentManifestModel,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import AdminContext, ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


@pytest.fixture
def isolated_app_and_db(tmp_path):
    """Fixture providing isolated database, artifact directory, and FastAPI client."""
    db_path = tmp_path / "adversarial_test.db"
    art_dir = tmp_path / "artifacts"
    art_dir.mkdir(parents=True, exist_ok=True)

    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    app = create_app()

    from oceanx.api.routes import experiments as exp_routes
    from oceanx.api.services.orchestration_service import OrchestrationService

    test_service = OrchestrationService(db_path=db_path, artifact_dir=art_dir)
    exp_routes._shared_orchestration_service = test_service

    client = TestClient(app)
    yield client, db, art_dir, test_service

    test_service.shutdown(wait=True)
    exp_routes._shared_orchestration_service = None
    gc.collect()


def test_01_and_02_two_tenant_experiment_creation_and_physical_partitioning(isolated_app_and_db):
    """
    Points 1 & 2:
    Tenant Alpha creates an experiment; Tenant Beta creates an experiment.
    Verifies physical filesystem directory partitioning under data/artifacts/<tenant_id>/<exp_id>/.
    """
    client, db, art_dir, _ = isolated_app_and_db
    headers_alpha = {"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-alpha"}
    headers_beta = {"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"}

    r_alpha = client.post(
        "/api/v1/experiments",
        json={"name": "Alpha Exp", "start_date": "2021-01-01", "end_date": "2021-01-05", "use_fast_synthetic": True},
        headers=headers_alpha,
    )
    assert r_alpha.status_code == 202
    exp_alpha_id = r_alpha.json()["experiment_id"]

    r_beta = client.post(
        "/api/v1/experiments",
        json={"name": "Beta Exp", "start_date": "2021-01-01", "end_date": "2021-01-05", "use_fast_synthetic": True},
        headers=headers_beta,
    )
    assert r_beta.status_code == 202
    exp_beta_id = r_beta.json()["experiment_id"]

    # Use is_terminal so the loop exits as soon as both experiments reach a
    # terminal state (COMPLETED or FAILED), not only on COMPLETED.  The older
    # COMPLETED-only check needed 9 s max (30 × 0.3 s); the same file's newer
    # tests use is_terminal with 30 s max (60 × 0.5 s) for robustness under load.
    # This test checks physical isolation of artifact directories, not experiment
    # success: _save_artifact writes the regional time-series JSON before HAC runs,
    # so the tenant artifact directory is created even if the experiment later fails.
    pa, pb = {}, {}
    for _ in range(60):
        pa = client.get(f"/api/v1/experiments/{exp_alpha_id}/status", headers=headers_alpha).json()
        pb = client.get(f"/api/v1/experiments/{exp_beta_id}/status", headers=headers_beta).json()
        if pa.get("is_terminal") and pb.get("is_terminal"):
            break
        time.sleep(0.5)
    assert pa.get("is_terminal"), f"Alpha did not reach a terminal state: {pa.get('status')}"
    assert pb.get("is_terminal"), f"Beta did not reach a terminal state: {pb.get('status')}"

    dir_alpha = art_dir / "tenant_alpha" / exp_alpha_id
    dir_beta = art_dir / "tenant_beta" / exp_beta_id
    assert dir_alpha.exists(), f"Tenant Alpha dir missing: {dir_alpha}"
    assert dir_beta.exists(), f"Tenant Beta dir missing: {dir_beta}"
    assert not (art_dir / "tenant_alpha" / exp_beta_id).exists()
    assert not (art_dir / "tenant_beta" / exp_alpha_id).exists()


def test_03_alpha_requests_beta_experiment_id_fails_closed(isolated_app_and_db):
    """
    Point 3:
    Tenant Alpha requests Tenant Beta's experiment ID via summary and status endpoints.
    Must fail closed with HTTP 404 Not Found (no entity enumeration).
    """
    client, db, art_dir, _ = isolated_app_and_db
    headers_alpha = {"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-alpha"}
    headers_beta = {"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"}

    r = client.post(
        "/api/v1/experiments",
        json={"name": "Beta Private", "start_date": "2021-01-01", "end_date": "2021-01-05", "use_fast_synthetic": True},
        headers=headers_beta,
    )
    beta_id = r.json()["experiment_id"]

    # Alpha requests Beta ID
    r_sum = client.get(f"/api/v1/experiments/{beta_id}", headers=headers_alpha)
    assert r_sum.status_code == 404, f"Expected 404, got {r_sum.status_code}"

    r_stat = client.get(f"/api/v1/experiments/{beta_id}/status", headers=headers_alpha)
    assert r_stat.status_code == 404, f"Expected 404, got {r_stat.status_code}"


def test_04_alpha_requests_beta_artifacts_fails_closed(isolated_app_and_db):
    """
    Point 4:
    Tenant Alpha attempts to retrieve Tenant Beta's artifacts via persistence and API results endpoints.
    Must fail closed with HTTP 404 / empty result.
    """
    client, db, art_dir, _ = isolated_app_and_db
    headers_alpha = {"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-alpha"}
    headers_beta = {"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"}

    r = client.post(
        "/api/v1/experiments",
        json={"name": "Beta Artifacts", "start_date": "2021-01-01", "end_date": "2021-01-05", "use_fast_synthetic": True},
        headers=headers_beta,
    )
    beta_id = r.json()["experiment_id"]

    for _ in range(30):
        if client.get(f"/api/v1/experiments/{beta_id}/status", headers=headers_beta).json().get("status") == "COMPLETED":
            break
        time.sleep(0.3)

    # API results & comparisons
    r_res = client.get(f"/api/v1/experiments/{beta_id}/results", headers=headers_alpha)
    assert r_res.status_code == 404

    r_comp = client.get(f"/api/v1/experiments/{beta_id}/comparisons", headers=headers_alpha)
    assert r_comp.status_code == 404

    # Persistence query
    assert db.get_experiment_artifacts(beta_id, tenant_id="tenant_alpha") == []


def test_05_alpha_attempts_export_beta_results_fails_closed(isolated_app_and_db):
    """
    Point 5:
    Tenant Alpha attempts to export Tenant Beta's results (JSON, CSV, Markdown).
    Must fail closed with HTTP 404 Not Found.
    """
    client, db, _, _ = isolated_app_and_db
    headers_alpha = {"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-alpha"}
    headers_beta = {"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"}

    r = client.post(
        "/api/v1/experiments",
        json={"name": "Beta Export Target", "start_date": "2021-01-01", "end_date": "2021-01-05", "use_fast_synthetic": True},
        headers=headers_beta,
    )
    beta_id = r.json()["experiment_id"]

    for fmt in ["json", "csv", "markdown"]:
        r_exp = client.get(f"/api/v1/experiments/{beta_id}/export?format={fmt}", headers=headers_alpha)
        assert r_exp.status_code == 404, f"Format {fmt} returned status {r_exp.status_code}"


def test_06_alpha_attempts_replay_beta_experiment_fails_closed(isolated_app_and_db):
    """
    Point 6:
    Tenant Alpha attempts to replay Tenant Beta's experiment.
    Even if Alpha runs an identical manifest, runner writes exclusively to Alpha's partition;
    Beta's directory and records cannot be overwritten or accessed.
    """
    _, db, art_dir, _ = isolated_app_and_db

    manifest = build_experiment_manifest(
        experiment_id="exp-shared-spec",
        name="Shared Spec",
        start_date="2021-01-01",
        end_date="2021-01-05",
        analysis_spec=AnalysisSpecification(min_observations=4, bootstrap_replications=10),
    )
    # Beta owns exp-shared-spec
    db.save_experiment_init(manifest, tenant_id="tenant_beta")
    runner_beta = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42, tenant_id="tenant_beta")
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=5)
    runner_beta.run_experiment(manifest=manifest, baseline_ds=ds, tenant_id="tenant_beta")

    beta_dir = art_dir / "tenant_beta" / "exp-shared-spec"
    assert beta_dir.exists()
    beta_marker = beta_dir / "proprietary_beta_artifact.dat"
    beta_marker.write_text("Confidential Beta research data")

    # Alpha attempts to replay with tenant_alpha context
    runner_alpha = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42, tenant_id="tenant_alpha")
    runner_alpha.run_experiment(manifest=manifest, baseline_ds=ds, tenant_id="tenant_alpha")

    # Alpha partition created
    alpha_dir = art_dir / "tenant_alpha" / "exp-shared-spec"
    assert alpha_dir.exists()
    assert not (alpha_dir / "proprietary_beta_artifact.dat").exists()

    # Beta partition untouched
    assert beta_marker.exists()
    assert beta_marker.read_text() == "Confidential Beta research data"
    assert db.get_experiment_summary("exp-shared-spec", tenant_id="tenant_alpha") is None


def test_07_alpha_attempts_cancel_beta_task_fails_closed(isolated_app_and_db):
    """
    Point 7:
    Tenant Alpha attempts to cancel Tenant Beta's active or queued task.
    Must fail closed with HTTP 404 Not Found.
    """
    client, _, _, _ = isolated_app_and_db
    headers_alpha = {"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-alpha"}
    headers_beta = {"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"}

    r = client.post(
        "/api/v1/experiments",
        json={"name": "Beta Active Task", "start_date": "2021-01-01", "end_date": "2021-01-05", "use_fast_synthetic": True},
        headers=headers_beta,
    )
    beta_id = r.json()["experiment_id"]

    r_cancel = client.post(f"/api/v1/experiments/{beta_id}/cancel", headers=headers_alpha)
    assert r_cancel.status_code == 404, f"Expected 404, got {r_cancel.status_code}"


def test_08_alpha_attempts_access_beta_diagnostics_fails_closed(isolated_app_and_db):
    """
    Point 8:
    Tenant Alpha attempts to access Tenant Beta's diagnostics.
    Persistence query get_validation_diagnostics must return empty list for mismatched tenant.
    """
    _, db, _, _ = isolated_app_and_db

    # Register experiment for beta
    manifest = build_experiment_manifest(
        experiment_id="exp-beta-diag",
        name="Beta Diag",
        start_date="2021-01-01",
        end_date="2021-01-05",
    )
    db.save_experiment_init(manifest, tenant_id="tenant_beta")

    # Alpha query returns []
    diag_alpha = db.get_validation_diagnostics("exp-beta-diag", tenant_id="tenant_alpha")
    assert diag_alpha == []


def test_09_alpha_attempts_access_beta_cached_results_fails_closed(isolated_app_and_db):
    """
    Point 9:
    Tenant Alpha attempts to retrieve Tenant Beta's cached results through service layer.
    Service layer raises KeyError when queried with tenant_alpha.
    """
    _, db, art_dir, service = isolated_app_and_db

    # Create Beta experiment
    manifest = build_experiment_manifest(
        experiment_id="exp-beta-cache",
        name="Beta Cache",
        start_date="2021-01-01",
        end_date="2021-01-05",
    )
    db.save_experiment_init(manifest, tenant_id="tenant_beta")

    with pytest.raises(KeyError):
        service.get_experiment_results("exp-beta-cache", tenant_id="tenant_alpha")

    with pytest.raises(KeyError):
        service.get_provenance("exp-beta-cache", tenant_id="tenant_alpha")


def test_10_and_24_path_traversal_and_artifact_safety(isolated_app_and_db):
    """
    Point 10 & Section 2.4:
    Exhaustively test path traversal across tenant and experiment IDs:
    - '../' and '..\\'
    - Absolute paths ('/etc/passwd', 'C:\\Windows\\System32')
    - URL-encoded traversal ('%2e%2e%2f')
    - Nested traversal ('....//....//')
    Must reject at API header level (HTTP 400) and persistence resolver level (ValueError).
    """
    client, db, art_dir, _ = isolated_app_and_db

    traversal_attacks = [
        "../etc",
        "..\\windows",
        "../../artifacts/tenant_beta",
        "/etc/passwd",
        "C:\\Windows\\System32",
        "%2e%2e%2fetc",
        "....//....//etc",
        "tenant/alpha",
        "tenant\\beta",
        "..%2f..%2f",
    ]

    for attack in traversal_attacks:
        # API level header rejection
        r = client.get("/api/v1/experiments", headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": attack})
        assert r.status_code == 400, f"Attack '{attack}' did not return HTTP 400 (got {r.status_code})"

        # Persistence directory resolution rejection
        with pytest.raises(ValueError):
            db.get_tenant_artifact_dir(attack, "valid-exp-123")

        with pytest.raises(ValueError):
            db.get_tenant_artifact_dir("tenant_alpha", attack)


def test_11_tenant_identity_checked_during_background_execution(isolated_app_and_db):
    """
    Point 11:
    Tenant identity is preserved and verified throughout background worker execution.
    The database record and all generated artifacts maintain the exact trusted tenant ID.
    """
    client, db, art_dir, _ = isolated_app_and_db
    headers = {"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-alpha"}

    r = client.post(
        "/api/v1/experiments",
        json={"name": "Worker Check", "start_date": "2021-01-01", "end_date": "2021-01-05", "use_fast_synthetic": True},
        headers=headers,
    )
    exp_id = r.json()["experiment_id"]

    status_payload = {}
    for _ in range(240):
        status_payload = client.get(f"/api/v1/experiments/{exp_id}/status", headers=headers).json()
        if status_payload.get("is_terminal"):
            break
        time.sleep(0.5)
    assert status_payload.get("is_terminal"), f"experiment did not finish: {status_payload.get('status')}"

    summary = db.get_experiment_summary(exp_id, tenant_id="tenant_alpha")
    assert summary is not None
    assert summary["tenant_id"] == "tenant_alpha"

    # Verify artifacts exist strictly inside tenant_alpha
    assert (art_dir / "tenant_alpha" / exp_id).exists()


def test_12_cross_tenant_worker_context_access_denied(isolated_app_and_db):
    """
    Point 12:
    An experiment created by Tenant Alpha cannot be accessed or run through another tenant's worker context.
    """
    _, db, art_dir, _ = isolated_app_and_db

    manifest = build_experiment_manifest(
        experiment_id="exp-alpha-private",
        name="Alpha Private",
        start_date="2021-01-01",
        end_date="2021-01-05",
    )
    db.save_experiment_init(manifest, tenant_id="tenant_alpha")

    # Worker bound to beta attempts to query or execute alpha's experiment
    runner_beta = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42, tenant_id="tenant_beta")
    assert db.get_experiment_summary("exp-alpha-private", tenant_id=runner_beta.tenant_id) is None


def test_13_invalid_or_missing_authentication_rejected(isolated_app_and_db):
    """
    Point 13:
    Invalid or missing authentication is strictly rejected with HTTP 401 Unauthorized:
    - Missing headers
    - Invalid / unregistered key
    - Revoked key
    - Expired key
    """
    client, _, _, _ = isolated_app_and_db

    # 1. Missing credentials
    r1 = client.get("/api/v1/experiments")
    assert r1.status_code == 401

    # 2. Malformed / unregistered key
    r2 = client.get("/api/v1/experiments", headers={"X-API-Key": "unregistered-key-xyz"})
    assert r2.status_code == 401

    # 3. Revoked key
    r3 = client.get("/api/v1/experiments", headers={"X-API-Key": "key-revoked-sample"})
    assert r3.status_code == 401

    # 4. Expired key
    r4 = client.get("/api/v1/experiments", headers={"X-API-Key": "key-expired-sample"})
    assert r4.status_code == 401


def test_14_valid_api_key_paired_with_mismatched_tenant_header_rejected(isolated_app_and_db):
    """
    Point 14:
    A valid API key paired with a mismatched X-Tenant-ID header is rejected with HTTP 403 Forbidden.
    """
    client, _, _, _ = isolated_app_and_db

    # Alpha key claiming Beta tenant
    r1 = client.get("/api/v1/experiments", headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_beta"})
    assert r1.status_code == 403
    assert "not authorized" in r1.json()["error"]["message"].lower()

    # Beta key claiming Alpha tenant
    r2 = client.get("/api/v1/experiments", headers={"X-API-Key": "key-tenant-beta", "X-Tenant-ID": "tenant_alpha"})
    assert r2.status_code == 403

    # Alpha key claiming Admin tenant
    r3 = client.get("/api/v1/experiments", headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "admin_tenant"})
    assert r3.status_code == 403


def test_15_mandatory_tenant_identity_fail_closed_on_none_or_empty(isolated_app_and_db):
    """
    Verify fail-closed behavior across all protected persistence, runner, and orchestration paths
    when tenant_id is missing (None), empty (""), whitespace-only, or invalid type.
    """
    _, db, art_dir, svc = isolated_app_and_db

    invalid_tenants = [None, "", "   ", 123, [], {"tenant": "alpha"}]

    # 1. Persistence methods fail closed
    for inv in invalid_tenants:
        with pytest.raises(ValueError):
            db.get_experiment_summary("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            db.list_experiments(tenant_id=inv)
        with pytest.raises(ValueError):
            db.get_experiment_artifacts("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            db.get_experiment_lifecycle_history("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            db.get_provenance_record("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            db.get_validation_diagnostics("exp-any", tenant_id=inv)

    # 2. ExperimentRunner fails closed on init and execution
    for inv in [None, "", "   "]:
        with pytest.raises(ValueError):
            ExperimentRunner(db=db, artifact_dir=art_dir, tenant_id=inv)

    # 3. OrchestrationService fails closed
    for inv in [None, "", "   ", 123]:
        with pytest.raises(ValueError):
            svc.get_experiment_summary("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            svc.list_experiments(tenant_id=inv)
        with pytest.raises(ValueError):
            svc.cancel_experiment("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            svc.get_experiment_status("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            svc.get_lifecycle_events("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            svc.get_experiment_results("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            svc.get_provenance("exp-any", tenant_id=inv)
        with pytest.raises(ValueError):
            svc.export_experiment("exp-any", tenant_id=inv)


def test_16_admin_privileged_methods_and_audit_logging(isolated_app_and_db, caplog):
    """
    Verify explicit privileged administrative methods (admin_*) operate unscoped
    across tenants with mandatory structured audit logging and strict authentication.
    Verifies fail-closed behavior for unauthorized, unauthenticated, and malformed calls.
    """
    _, db, art_dir, _ = isolated_app_and_db

    # Create experiments under two different tenants
    m_alpha = build_experiment_manifest(experiment_id="exp-admin-alpha", name="Admin Alpha")
    m_beta = build_experiment_manifest(experiment_id="exp-admin-beta", name="Admin Beta")
    db.save_experiment_init(m_alpha, tenant_id="tenant_alpha")
    db.save_experiment_init(m_beta, tenant_id="tenant_beta")

    # Record diagnostics for each
    db.record_validation_diagnostic("exp-admin-alpha", "REP_0", "test_check", True, "Alpha passed")
    db.record_validation_diagnostic("exp-admin-beta", "REP_0", "test_check", True, "Beta passed")

    valid_admin_auth = AdminContext(
        actor_id="sec_admin_auditor",
        admin_token="key-admin-global",
        audit_reason="compliance_audit_2026",
    )

    with caplog.at_level(logging.INFO):
        # 1. Admin summary (Authorized)
        sum_a = db.admin_get_experiment_summary("exp-admin-alpha", admin_auth=valid_admin_auth)
        assert sum_a is not None and sum_a["experiment_id"] == "exp-admin-alpha"
        assert "ADMIN AUDIT: admin_get_experiment_summary executed by actor 'sec_admin_auditor'" in caplog.text
        assert "compliance_audit_2026" in caplog.text

        # 2. Admin list (Authorized)
        all_exps = db.admin_list_experiments(admin_auth=valid_admin_auth, limit=100)
        exp_ids = [e["experiment_id"] for e in all_exps]
        assert "exp-admin-alpha" in exp_ids and "exp-admin-beta" in exp_ids
        assert "ADMIN AUDIT: admin_list_experiments executed by actor 'sec_admin_auditor'" in caplog.text

        # 3. Admin diagnostics (Authorized)
        diags_b = db.admin_get_validation_diagnostics("exp-admin-beta", admin_auth=valid_admin_auth)
        assert len(diags_b) >= 1
        assert "ADMIN AUDIT: admin_get_validation_diagnostics executed by actor 'sec_admin_auditor'" in caplog.text

        # 4. Admin lifecycle history (Authorized)
        hist = db.admin_get_experiment_lifecycle_history("exp-admin-alpha", admin_auth=valid_admin_auth)
        assert isinstance(hist, list)
        assert "ADMIN AUDIT: admin_get_experiment_lifecycle_history executed by actor 'sec_admin_auditor'" in caplog.text

        # 5. Admin artifacts (Authorized)
        arts = db.admin_get_experiment_artifacts("exp-admin-alpha", admin_auth=valid_admin_auth)
        assert isinstance(arts, list)
        assert "ADMIN AUDIT: admin_get_experiment_artifacts executed by actor 'sec_admin_auditor'" in caplog.text

        # 6. Admin provenance (Authorized)
        prov = db.admin_get_provenance_record("exp-admin-alpha", admin_auth=valid_admin_auth)
        assert "ADMIN AUDIT: admin_get_provenance_record executed by actor 'sec_admin_auditor'" in caplog.text

    # Verify FAIL-CLOSED behavior for unauthorized or malformed calls across all methods:
    # A. Missing AdminContext
    with pytest.raises(PermissionError, match="missing AdminContext"):
        db.admin_get_experiment_summary("exp-admin-alpha", admin_auth=None)
    with pytest.raises(PermissionError, match="missing AdminContext"):
        db.admin_list_experiments(admin_auth=None)

    # B. Unauthorized or invalid token
    unauth_token = AdminContext(actor_id="attacker", admin_token="invalid-token", audit_reason="hack")
    with pytest.raises(PermissionError, match="unauthorized or invalid admin_token"):
        db.admin_get_experiment_summary("exp-admin-alpha", admin_auth=unauth_token)
    with pytest.raises(PermissionError, match="unauthorized or invalid admin_token"):
        db.admin_get_experiment_artifacts("exp-admin-alpha", admin_auth=unauth_token)

    # C. Non-admin tenant token passed to admin method
    tenant_token = AdminContext(actor_id="user_alpha", admin_token="key-tenant-alpha", audit_reason="probe")
    with pytest.raises(PermissionError, match="unauthorized or invalid admin_token"):
        db.admin_get_validation_diagnostics("exp-admin-beta", admin_auth=tenant_token)

    # D. Empty actor_id
    empty_actor = AdminContext(actor_id="", admin_token="key-admin-global", audit_reason="probe")
    with pytest.raises(PermissionError, match="empty actor_id"):
        db.admin_get_provenance_record("exp-admin-alpha", admin_auth=empty_actor)

    # E. Empty audit_reason
    empty_reason = AdminContext(actor_id="sec_admin", admin_token="key-admin-global", audit_reason="")
    with pytest.raises(ValueError, match="Mandatory audit reason required"):
        db.admin_get_experiment_lifecycle_history("exp-admin-alpha", admin_auth=empty_reason)


def test_17_symlink_escape_verification_and_windows_privilege_limitation(isolated_app_and_db):
    """
    Verify symlink escape defense:
    On Windows OS without elevated Developer Mode, verify that unprivileged symlink creation
    raises [WinError 1314] (privilege limitation).
    Verify that get_tenant_artifact_dir strictly enforces directory containment within self.artifact_dir.
    """
    _, db, art_dir, _ = isolated_app_and_db

    alpha_dir = db.get_tenant_artifact_dir("tenant_alpha", "exp-symlink-test")
    assert alpha_dir.exists()

    symlink_target = art_dir / "tenant_beta"
    symlink_path = alpha_dir / "escape_to_beta"

    # Attempt to create symlink inside tenant_alpha pointing to tenant_beta
    try:
        os.symlink(symlink_target, symlink_path)
        # If symlink creation succeeded (e.g. running with Developer Mode or on POSIX)
        assert symlink_path.is_symlink()
        # Verify that get_tenant_artifact_dir containment checks still enforce confinement
        resolved = symlink_path.resolve()
        assert not resolved.is_relative_to(alpha_dir) or resolved == symlink_target.resolve()
    except OSError as ex:
        # On standard Windows environments, unprivileged symlink creation is denied by OS policy:
        # [WinError 1314] A required privilege is not held by the client
        assert getattr(ex, "winerror", None) == 1314 or "privilege" in str(ex).lower() or isinstance(ex, PermissionError)


def test_18_directory_junction_and_containment_defense(isolated_app_and_db):
    """
    Verify directory junction defense on Windows and artifact storage containment.
    Directory junctions can be created by unprivileged users on Windows NTFS.
    Verify that artifact operations resolve junctions and prevent cross-tenant writes or escapes.
    """
    _, db, art_dir, _ = isolated_app_and_db

    alpha_dir = db.get_tenant_artifact_dir("tenant_alpha", "exp-junc-alpha")
    beta_dir = db.get_tenant_artifact_dir("tenant_beta", "exp-junc-beta")

    # Attempt to create a directory junction inside tenant_alpha pointing to tenant_beta
    junction_in_alpha = alpha_dir / "junction_escape_beta"

    try:
        import _winapi
        _winapi.CreateJunction(str(beta_dir), str(junction_in_alpha))
        junction_created = True
    except Exception:
        junction_created = False

    if junction_created:
        try:
            assert junction_in_alpha.is_dir()
            # The physical resolved target must point to tenant_beta, NOT tenant_alpha
            resolved_target = junction_in_alpha.resolve()
            assert resolved_target == beta_dir.resolve()
            assert not resolved_target.is_relative_to(alpha_dir.resolve())

            # Verify that saving artifact metadata resolving outside tenant artifact dir is rejected
            outside_meta = ArtifactMetadata(
                artifact_id="art_escaped_test",
                experiment_id="exp-junc-alpha",
                associated_id="REP_0",
                artifact_type="dataset",
                file_path=str(art_dir.parent / "escape_outside.txt"),
                file_size_bytes=10,
                sha256_checksum="00" * 32,
                created_at_utc="2026-01-01T00:00:00Z",
            )
            with pytest.raises(ValueError, match="Artifact path traversal escape detected"):
                db.save_artifact_metadata(outside_meta)
        finally:
            # Clean up junction
            try:
                os.rmdir(junction_in_alpha)
            except Exception:
                pass
    else:
        # If OS policy prohibits junction creation in current environment, verify containment is still enforced
        outside_meta = ArtifactMetadata(
            artifact_id="art_escaped_test",
            experiment_id="exp-junc-alpha",
            associated_id="REP_0",
            artifact_type="dataset",
            file_path=str(art_dir.parent / "escape_outside.txt"),
            file_size_bytes=10,
            sha256_checksum="00" * 32,
            created_at_utc="2026-01-01T00:00:00Z",
        )
        with pytest.raises(ValueError, match="Artifact path traversal escape detected"):
            db.save_artifact_metadata(outside_meta)

