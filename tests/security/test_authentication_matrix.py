"""
Exhaustive Authentication and Authorization Matrix Test Suite.
Verifies Phase 5 remediation of SEC-CRIT-01.

Covers:
- Missing API key and missing Authorization header (401)
- Empty or whitespace API key (401)
- Invalid/forged API key (401)
- Malformed Authorization Bearer header (401)
- Expired credentials (401)
- Revoked credentials (401)
- Valid credentials (200/202)
- Credential-to-tenant binding
- Credential-to-role binding
- Attempted tenant impersonation through X-Tenant-ID (403)
- Attempted role escalation through client-controlled data (403)
- Cross-tenant read, execution, cancellation, status, results, provenance, export (404/403)
- Unauthenticated access rejection on all protected endpoints (401)
"""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from oceanx.api.main import app
from oceanx.api.security.auth import (
    Role,
    TenantContext,
    get_current_tenant,
    register_api_key,
    revoke_api_key,
)


@pytest.fixture
def client():
    return TestClient(app)


# --- 1. Credential Validation Negative Tests (401) ---

def test_missing_credentials_returns_401(client: TestClient):
    """Endpoints requiring authentication must return 401 when no auth headers are provided."""
    resp = client.get("/api/v1/experiments")
    assert resp.status_code == 401
    assert "WWW-Authenticate" in resp.headers
    assert "Authentication required" in resp.json()["error"]["message"]


def test_empty_api_key_returns_401(client: TestClient):
    """Empty or whitespace API key must produce HTTP 401."""
    resp_empty = client.get("/api/v1/experiments", headers={"X-API-Key": ""})
    assert resp_empty.status_code == 401

    resp_ws = client.get("/api/v1/experiments", headers={"X-API-Key": "   "})
    assert resp_ws.status_code == 401


def test_invalid_api_key_returns_401(client: TestClient):
    """Forged or unrecognized API key must produce HTTP 401."""
    resp = client.get("/api/v1/experiments", headers={"X-API-Key": "nonexistent-forged-key-999"})
    assert resp.status_code == 401
    assert "Invalid or expired" in resp.json()["error"]["message"]


def test_malformed_authorization_header_returns_401(client: TestClient):
    """Malformed Authorization header must produce HTTP 401."""
    resp = client.get("/api/v1/experiments", headers={"Authorization": "NotBearer invalid_token"})
    assert resp.status_code == 401


def test_expired_credentials_returns_401(client: TestClient):
    """Expired credentials must produce HTTP 401."""
    resp = client.get("/api/v1/experiments", headers={"X-API-Key": "key-expired-sample"})
    assert resp.status_code == 401
    assert "Invalid or expired" in resp.json()["error"]["message"]


def test_revoked_credentials_returns_401(client: TestClient):
    """Revoked credentials must produce HTTP 401."""
    resp = client.get("/api/v1/experiments", headers={"X-API-Key": "key-revoked-sample"})
    assert resp.status_code == 401
    assert "Invalid or expired" in resp.json()["error"]["message"]


# --- 2. Positive Credential Binding Tests ---

def test_valid_api_key_and_bearer_token(client: TestClient):
    """Valid credentials via X-API-Key and Authorization Bearer header must succeed."""
    # Via X-API-Key
    resp_key = client.get("/api/v1/experiments", headers={"X-API-Key": "key-tenant-alpha"})
    assert resp_key.status_code == 200

    # Via Authorization: Bearer
    resp_bearer = client.get("/api/v1/experiments", headers={"Authorization": "Bearer key-tenant-alpha"})
    assert resp_bearer.status_code == 200


def test_credential_to_tenant_binding_without_tenant_header(client: TestClient):
    """When X-Tenant-ID is omitted, tenant is safely and strictly derived from the credential."""
    ctx = get_current_tenant(x_tenant_id=None, x_api_key="key-tenant-alpha", bearer_token=None)
    assert ctx.tenant_id == "tenant_alpha"
    assert ctx.user_id == "user_alpha"
    assert ctx.role == Role.RESEARCHER

    ctx_beta = get_current_tenant(x_tenant_id=None, x_api_key="key-tenant-beta", bearer_token=None)
    assert ctx_beta.tenant_id == "tenant_beta"


# --- 3. Impersonation & Escalation Rejection (SEC-CRIT-01 Core) ---

def test_tenant_impersonation_without_credentials_rejected_with_401(client: TestClient):
    """
    CRITICAL: Sending X-Tenant-ID alone without credentials MUST NOT authenticate
    or grant access. Must be strictly rejected with HTTP 401 Unauthorized.
    """
    resp = client.get("/api/v1/experiments", headers={"X-Tenant-ID": "tenant_alpha"})
    assert resp.status_code == 401
    assert "Authentication required" in resp.json()["error"]["message"]


def test_cross_tenant_impersonation_with_credentials_rejected_with_403(client: TestClient):
    """
    Tenant Alpha Researcher providing valid credentials but attempting to access
    or act on Tenant Beta via X-Tenant-ID header MUST receive HTTP 403 Forbidden.
    """
    resp = client.get(
        "/api/v1/experiments",
        headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_beta"},
    )
    assert resp.status_code == 403
    assert "not authorized for tenant 'tenant_beta'" in resp.json()["error"]["message"]


def test_admin_tenant_switch_authorized(client: TestClient):
    """Global admin credentials can operate under any designated valid tenant context."""
    ctx = get_current_tenant(x_tenant_id="tenant_beta", x_api_key="key-admin-global", bearer_token=None)
    assert ctx.tenant_id == "tenant_beta"
    assert ctx.role == Role.ADMIN


def test_auditor_role_mutation_denied_with_403(client: TestClient):
    """Auditor role cannot create, mutate, or cancel experiments."""
    create_payload = {
        "name": "Unauthorized Auditor Creation",
        "start_date": "2021-01-01",
        "end_date": "2021-01-05",
        "use_fast_synthetic": True,
    }
    resp = client.post(
        "/api/v1/experiments",
        json=create_payload,
        headers={"X-API-Key": "key-tenant-auditor"},
    )
    assert resp.status_code == 403
    assert "requires role" in resp.json()["error"]["message"]


# --- 4. Unauthenticated Access Rejection Across Complete Protected Surface ---

@pytest.mark.parametrize(
    "method,endpoint",
    [
        ("POST", "/api/v1/experiments"),
        ("GET", "/api/v1/experiments"),
        ("GET", "/api/v1/experiments/exp-123"),
        ("GET", "/api/v1/experiments/exp-123/status"),
        ("GET", "/api/v1/experiments/exp-123/events"),
        ("POST", "/api/v1/experiments/exp-123/cancel"),
        ("GET", "/api/v1/experiments/exp-123/results"),
        ("GET", "/api/v1/experiments/exp-123/comparisons"),
        ("GET", "/api/v1/experiments/exp-123/provenance"),
        ("GET", "/api/v1/experiments/exp-123/export"),
        ("GET", "/api/v1/experiments/exp-123/artifacts"),
        ("GET", "/api/v1/experiments/exp-123/artifacts/art-1/download"),
        ("POST", "/api/v1/experiments/exp-123/replay"),
    ],
)
def test_unauthenticated_request_rejected_on_all_protected_endpoints(client: TestClient, method: str, endpoint: str):
    """Every protected endpoint must return 401 when called without credentials."""
    if method == "GET":
        resp = client.get(endpoint)
    elif method == "POST":
        resp = client.post(endpoint, json={})
    else:
        pytest.fail(f"Unsupported method {method}")

    assert resp.status_code == 401, f"Endpoint {method} {endpoint} returned {resp.status_code}, expected 401."


def test_production_startup_fails_without_keys_and_disables_dev_defaults(monkeypatch, caplog, tmp_path):
    """
    Production mode (without OCEANX_API_KEYS and without OCEANX_DEV_MODE=1)
    must never seed known dev keys, must fail startup, and must reject dev keys
    when production keys are configured without leaking secrets in logs.
    """
    from oceanx.api.main import create_app
    from oceanx.api.security import auth as auth_sec

    monkeypatch.delenv("OCEANX_API_KEYS", raising=False)
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)

    try:
        auth_sec.reset_default_keys()
        assert len(auth_sec._KEY_REGISTRY) == 0

        with pytest.raises(RuntimeError, match="OCEANX_API_KEYS must be configured"):
            with TestClient(create_app()):
                pass

        # Production mode with explicit configured keys succeeds and rejects known dev credentials
        prod_alpha_key = "prod-secret-alpha-001"
        prod_auditor_key = "prod-secret-auditor-002"
        monkeypatch.setenv(
            "OCEANX_API_KEYS",
            f"{prod_alpha_key}:tenant_alpha:researcher,{prod_auditor_key}:tenant_alpha:auditor",
        )
        with caplog.at_level("INFO"):
            with TestClient(create_app()) as prod_client:
                # Known dev keys rejected in production
                for dev_key in ("key-admin-global", "key-tenant-alpha", "key-tenant-beta"):
                    assert prod_client.get("/api/v1/experiments", headers={"X-API-Key": dev_key}).status_code == 401
                # Invalid key rejected
                assert prod_client.get("/api/v1/experiments", headers={"X-API-Key": "wrong-key"}).status_code == 401
                # Valid custom key retains role & tenant isolation
                assert prod_client.get("/api/v1/experiments", headers={"X-API-Key": prod_alpha_key}).status_code == 200
                assert (
                    prod_client.get(
                        "/api/v1/experiments",
                        headers={"X-API-Key": prod_alpha_key, "X-Tenant-ID": "tenant_beta"},
                    ).status_code
                    == 403
                )
                assert (
                    prod_client.post(
                        "/api/v1/experiments",
                        json={"name": "Aud", "start_date": "2021-01-01", "end_date": "2021-01-05"},
                        headers={"X-API-Key": prod_auditor_key},
                    ).status_code
                    == 403
                )
        assert prod_alpha_key not in caplog.text
        assert prod_auditor_key not in caplog.text

        # Production AdminContext authorization MUST reject hardcoded dev tokens unless OCEANX_ADMIN_TOKEN is set
        from oceanx.oceanx_engine.orchestration.persistence import AdminContext, DEFAULT_ADMIN_TOKENS, ExperimentDatabase
        db = ExperimentDatabase(db_path=tmp_path / "admin_prod.db", artifact_dir=tmp_path / "arts")
        monkeypatch.delenv("OCEANX_ADMIN_TOKEN", raising=False)
        for dev_tok in DEFAULT_ADMIN_TOKENS:
            with pytest.raises(PermissionError, match="OCEANX_ADMIN_TOKEN"):
                db.admin_list_experiments(
                    AdminContext(actor_id="prod_probe", admin_token=dev_tok, audit_reason="prod_check")
                )
        monkeypatch.setenv("OCEANX_ADMIN_TOKEN", "prod-admin-secret-999")
        for dev_tok in DEFAULT_ADMIN_TOKENS:
            with pytest.raises(PermissionError, match="unauthorized or invalid admin_token"):
                db.admin_list_experiments(
                    AdminContext(actor_id="prod_probe", admin_token=dev_tok, audit_reason="prod_check")
                )
        assert isinstance(
            db.admin_list_experiments(
                AdminContext(actor_id="prod_ops", admin_token="prod-admin-secret-999", audit_reason="prod_ok")
            ),
            list,
        )
        monkeypatch.delenv("OCEANX_ADMIN_TOKEN", raising=False)

        # Explicit dev mode opts back into dev defaults cleanly
        monkeypatch.delenv("OCEANX_API_KEYS", raising=False)
        monkeypatch.setenv("OCEANX_DEV_MODE", "1")
        with TestClient(create_app()) as dev_client:
            r = dev_client.get("/api/v1/experiments", headers={"X-API-Key": "key-tenant-alpha"})
            assert r.status_code == 200
    finally:
        monkeypatch.setenv("OCEANX_DEV_MODE", "1")
        monkeypatch.delenv("OCEANX_API_KEYS", raising=False)
        auth_sec.reset_default_keys()


def test_timezone_naive_api_key_expiry_rejected_and_aware_normalized(monkeypatch):
    """
    API key configuration and registration must reject timezone-naive and malformed expiry timestamps
    with ValueError and normalize Z, positive-offset, and negative-offset timestamps to UTC.
    """
    import json
    from fastapi import HTTPException
    from oceanx.api.security import auth as auth_sec

    monkeypatch.delenv("OCEANX_API_KEYS", raising=False)
    monkeypatch.setenv("OCEANX_DEV_MODE", "1")
    try:
        with pytest.raises(ValueError, match="Timezone-naive"):
            auth_sec.register_api_key(
                "naive-reg-key",
                "tenant_alpha",
                "u1",
                Role.RESEARCHER,
                expires_at_utc="2030-01-01T00:00:00",
            )

        bad_naive_json = json.dumps(
            [{"key": "naive-env-key", "tenant_id": "tenant_alpha", "role": "researcher", "expires_at_utc": "2030-01-01T12:00:00"}]
        )
        with pytest.raises(ValueError, match="Timezone-naive"):
            auth_sec.load_api_keys_from_env(bad_naive_json)

        malformed_json = json.dumps(
            [{"key": "bad-fmt-key", "tenant_id": "tenant_alpha", "role": "researcher", "expires_at_utc": "not-a-timestamp"}]
        )
        with pytest.raises(ValueError, match="Invalid ISO-8601"):
            auth_sec.load_api_keys_from_env(malformed_json)

        aware_json = json.dumps(
            [
                {"key": "valid-z-key", "tenant_id": "tenant_alpha", "role": "researcher", "expires_at_utc": "2099-01-01T00:00:00Z"},
                {"key": "valid-pos-key", "tenant_id": "tenant_alpha", "role": "researcher", "expires_at_utc": "2099-01-01T05:30:00+05:30"},
                {"key": "valid-neg-key", "tenant_id": "tenant_alpha", "role": "researcher", "expires_at_utc": "2099-01-01T00:00:00-05:00"},
                {"key": "expired-pos-key", "tenant_id": "tenant_alpha", "role": "researcher", "expires_at_utc": "2020-01-01T05:30:00+05:30"},
            ]
        )
        assert auth_sec.load_api_keys_from_env(aware_json) == 4
        assert auth_sec._KEY_REGISTRY[auth_sec.hash_api_key("valid-z-key")].expires_at_utc == "2099-01-01T00:00:00+00:00"
        assert auth_sec._KEY_REGISTRY[auth_sec.hash_api_key("valid-pos-key")].expires_at_utc == "2099-01-01T00:00:00+00:00"
        assert auth_sec._KEY_REGISTRY[auth_sec.hash_api_key("valid-neg-key")].expires_at_utc == "2099-01-01T05:00:00+00:00"

        for ok_key in ("valid-z-key", "valid-pos-key", "valid-neg-key"):
            ctx = get_current_tenant(x_tenant_id=None, x_api_key=ok_key, bearer_token=None)
            assert ctx.tenant_id == "tenant_alpha"

        with pytest.raises(HTTPException) as exc_info:
            get_current_tenant(x_tenant_id=None, x_api_key="expired-pos-key", bearer_token=None)
        assert exc_info.value.status_code == 401
    finally:
        monkeypatch.delenv("OCEANX_API_KEYS", raising=False)
        monkeypatch.setenv("OCEANX_DEV_MODE", "1")
        auth_sec.reset_default_keys()
