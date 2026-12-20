"""
Adversarial Security, Multi-Tenant Isolation, and Path Traversal Test Suite.

Verifies:
1. Multi-tenant data isolation:
   - Cross-tenant experiment read, status, results, provenance, export, and cancellation rejection (404/403).
   - Tenant-scoped listing isolation.
2. CWE-22 path traversal prevention:
   - Traversal in X-Tenant-ID headers.
   - Traversal in artifact directory paths.
3. Role-based access control (RBAC):
   - AUDITOR role prevented from mutating or creating state.
   - RESEARCHER and ADMIN authorized for operational workflows.
4. Security HTTP headers:
   - X-Content-Type-Options, X-Frame-Options, Strict-Transport-Security, CSP.
5. Error sanitization:
   - Zero internal stack traces or server file paths leaked in error responses.
"""

from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import app
from oceanx.api.security.auth import Role, TenantContext, validate_tenant_id
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase


@pytest.fixture
def client():
    """FastAPI TestClient fixture."""
    return TestClient(app)


# --- 1. Multi-Tenant Data Isolation Tests ---

def test_cross_tenant_experiment_isolation(client):
    """
    Tenant Alpha creates an experiment.
    Tenant Beta attempts to read, status-check, export, and cancel it.
    All cross-tenant access attempts must be strictly rejected with HTTP 404 (or 403).
    """
    # 1. Tenant Alpha creates an experiment
    create_payload = {
        "name": "Alpha Confidential Experiment",
        "start_date": "2021-01-01",
        "end_date": "2021-01-10",
        "use_fast_synthetic": True,
    }
    resp_alpha = client.post(
        "/api/v1/experiments",
        json=create_payload,
        headers={"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-alpha"},
    )
    assert resp_alpha.status_code == 202
    exp_id = resp_alpha.json()["experiment_id"]

    # 2. Tenant Alpha can see its own experiment
    get_alpha = client.get(
        f"/api/v1/experiments/{exp_id}",
        headers={"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-alpha"},
    )
    assert get_alpha.status_code == 200
    assert get_alpha.json()["experiment_id"] == exp_id

    # 3. Tenant Beta attempts to access Tenant Alpha's experiment summary -> 404
    get_beta = client.get(
        f"/api/v1/experiments/{exp_id}",
        headers={"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"},
    )
    assert get_beta.status_code == 404
    assert "not found" in get_beta.json()["error"]["message"].lower()

    # 4. Tenant Beta attempts to query live status -> 404
    status_beta = client.get(
        f"/api/v1/experiments/{exp_id}/status",
        headers={"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"},
    )
    assert status_beta.status_code == 404

    # 5. Tenant Beta attempts to query results -> 404
    results_beta = client.get(
        f"/api/v1/experiments/{exp_id}/results",
        headers={"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"},
    )
    assert results_beta.status_code == 404

    # 6. Tenant Beta attempts to query provenance -> 404
    prov_beta = client.get(
        f"/api/v1/experiments/{exp_id}/provenance",
        headers={"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"},
    )
    assert prov_beta.status_code == 404

    # 7. Tenant Beta attempts to export experiment -> 404
    export_beta = client.get(
        f"/api/v1/experiments/{exp_id}/export?format=json",
        headers={"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"},
    )
    assert export_beta.status_code == 404

    # 8. Tenant Beta attempts to cancel experiment -> 404
    cancel_beta = client.post(
        f"/api/v1/experiments/{exp_id}/cancel",
        headers={"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"},
    )
    assert cancel_beta.status_code == 404


def test_tenant_list_isolation(client):
    """
    Verify listing experiments only returns experiments belonging to the caller's tenant.
    """
    resp_alpha = client.get(
        "/api/v1/experiments?limit=50",
        headers={"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-alpha"},
    )
    assert resp_alpha.status_code == 200
    alpha_list = resp_alpha.json()

    resp_beta = client.get(
        "/api/v1/experiments?limit=50",
        headers={"X-Tenant-ID": "tenant_beta", "X-API-Key": "key-tenant-beta"},
    )
    assert resp_beta.status_code == 200
    beta_list = resp_beta.json()

    # IDs present in alpha must not appear in beta
    alpha_ids = {e["experiment_id"] for e in alpha_list}
    beta_ids = {e["experiment_id"] for e in beta_list}
    assert alpha_ids.isdisjoint(beta_ids)


# --- 2. Path Traversal & Identifier Validation Tests ---

def test_tenant_id_traversal_attempts_rejected(client):
    """
    Adversarial path traversal payloads in X-Tenant-ID header must be rejected with 400 Bad Request.
    """
    malicious_tenants = [
        "../../etc/passwd",
        "..\\..\\windows\\system32",
        "../../../var/data",
        "tenant/subtenant",
        "tenant\\subtenant",
        "ab",  # Too short (< 3 chars)
        "a" * 100,  # Too long (> 64 chars)
        "tenant;DROP TABLE experiments;--",
        "tenant%2e%2e%2f",
    ]

    for evil_tenant in malicious_tenants:
        resp = client.get(
            "/api/v1/experiments",
            headers={"X-Tenant-ID": evil_tenant},
        )
        assert resp.status_code == 400
        assert "Invalid tenant_id" in resp.json()["error"]["message"]


def test_persistence_artifact_directory_containment(tmp_path: Path):
    """
    Verify ExperimentDatabase.get_tenant_artifact_dir strictly enforces directory containment.
    """
    db = ExperimentDatabase(db_path=tmp_path / "test.db", artifact_dir=tmp_path / "artifacts")

    # Valid tenant directory succeeds
    valid_dir = db.get_tenant_artifact_dir("tenant_alpha", "exp_123")
    assert valid_dir.is_relative_to(db.artifact_dir.resolve())
    assert valid_dir.exists()

    # Traversal attempts raise ValueError
    with pytest.raises(ValueError, match="Artifact directory traversal attempt"):
        db.get_tenant_artifact_dir("../../etc", "exp_123")

    with pytest.raises(ValueError, match="Artifact directory traversal attempt"):
        db.get_tenant_artifact_dir("tenant_alpha", "../../../system")


# --- 3. Role-Based Access Control (RBAC) Tests ---

def test_auditor_role_mutation_prohibited(client):
    """
    Users with AUDITOR role must be prohibited from mutating state (create or cancel experiments).
    """
    # 1. Auditor attempts to create an experiment -> 403 Forbidden
    create_payload = {
        "name": "Unauthorized Auditor Creation",
        "start_date": "2021-01-01",
        "end_date": "2021-01-10",
        "use_fast_synthetic": True,
    }
    resp = client.post(
        "/api/v1/experiments",
        json=create_payload,
        headers={"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-auditor"},
    )
    assert resp.status_code == 403
    assert "Operation requires role" in resp.json()["error"]["message"]

    # 2. Auditor attempts to cancel an experiment -> 403 Forbidden
    resp_cancel = client.post(
        "/api/v1/experiments/exp_dummy_id/cancel",
        headers={"X-Tenant-ID": "tenant_alpha", "X-API-Key": "key-tenant-auditor"},
    )
    assert resp_cancel.status_code == 403
    assert "Operation requires role" in resp_cancel.json()["error"]["message"]


def test_invalid_api_key_rejected(client):
    """
    Requests with forged or invalid API keys must be rejected with 401 Unauthorized.
    """
    resp = client.post(
        "/api/v1/experiments",
        json={"name": "Bad Key Test", "start_date": "2021-01-01", "end_date": "2021-01-10"},
        headers={"X-API-Key": "forged-secret-key-12345"},
    )
    assert resp.status_code == 401
    assert "Invalid or expired" in resp.json()["error"]["message"]


# --- 4. Security HTTP Headers Tests ---

def test_security_headers_present_on_all_responses(client):
    """
    Verify security-hardening headers are present on API responses.
    """
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200

    headers = resp.headers
    assert headers.get("X-Content-Type-Options") == "nosniff"
    assert headers.get("X-Frame-Options") == "DENY"
    assert headers.get("X-XSS-Protection") == "1; mode=block"
    assert "max-age=31536000" in headers.get("Strict-Transport-Security", "")
    assert "default-src 'self'" in headers.get("Content-Security-Policy", "")


# --- 5. Error Sanitization & Information Leakage Prevention ---

def test_error_response_sanitization(client):
    """
    Verify 401, 404, 422, and 500 error responses return clean JSON payloads
    without exposing server stack traces or internal filesystem paths.
    """
    auth_headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}

    # 401 Unauthorized Error (Unauthenticated request)
    resp_401 = client.get("/api/v1/experiments/non_existent_id")
    assert resp_401.status_code == 401
    body_401 = resp_401.json()
    assert "error" in body_401
    assert "message" in body_401["error"]
    assert "traceback" not in body_401
    assert "File \"" not in str(body_401)

    # 404 Error (Authenticated request for non-existent resource)
    resp_404 = client.get("/api/v1/experiments/non_existent_id", headers=auth_headers)
    assert resp_404.status_code == 404
    body = resp_404.json()
    assert "error" in body
    assert "message" in body["error"]
    assert "traceback" not in body
    assert "File \"" not in str(body)

    # 422 Validation Error
    resp_422 = client.post(
        "/api/v1/experiments",
        json={"name": "x", "start_date": "2025-01-01", "end_date": "2021-01-01"},
        headers=auth_headers,
    )
    assert resp_422.status_code == 422
    body_422 = resp_422.json()
    assert "traceback" not in body_422
    assert "C:\\" not in str(body_422)
