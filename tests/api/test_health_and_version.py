"""
Integration tests for health, version, and request-correlation endpoints.

Verifies:
- GET /api/v1/health returns 200 with correct shape (status, db_status, uptime_seconds).
- GET /api/v1/version returns 200 with python_version field.
- X-Request-ID response header is always present.
- Client-supplied X-Request-ID is echoed back unchanged.
- GET /api/v1/experiments list returns 200 with expected schema.
- Fetching an unknown experiment ID returns 404.
- Submitting an experiment with an invalid payload returns 422.
"""

import pytest
from fastapi.testclient import TestClient

from oceanx.api.main import create_app


@pytest.fixture(scope="module")
def client():
    """Authenticated TestClient shared across all tests in this module."""
    app = create_app()
    with TestClient(
        app,
        headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"},
    ) as tc:
        yield tc


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------

def test_health_returns_200(client: TestClient):
    """Health endpoint must respond with HTTP 200."""
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200


def test_health_status_field(client: TestClient):
    """Health response must include a 'status' field that is healthy or degraded."""
    data = client.get("/api/v1/health").json()
    assert "status" in data
    assert data["status"] in ("healthy", "degraded")


def test_health_includes_db_status(client: TestClient):
    """Health response must include 'db_status' (ok / unavailable / unknown)."""
    data = client.get("/api/v1/health").json()
    assert "db_status" in data
    assert data["db_status"] in ("ok", "unavailable", "unknown")


def test_health_includes_uptime(client: TestClient):
    """Health response must include non-negative 'uptime_seconds'."""
    data = client.get("/api/v1/health").json()
    assert "uptime_seconds" in data
    assert data["uptime_seconds"] is not None
    assert data["uptime_seconds"] >= 0


def test_health_includes_version(client: TestClient):
    """Health response must include a non-empty 'version' string."""
    data = client.get("/api/v1/health").json()
    assert "version" in data
    assert isinstance(data["version"], str)
    assert data["version"]


# ---------------------------------------------------------------------------
# Version endpoint
# ---------------------------------------------------------------------------

def test_version_returns_200(client: TestClient):
    """Version endpoint must respond with HTTP 200."""
    resp = client.get("/api/v1/version")
    assert resp.status_code == 200


def test_version_includes_python_version(client: TestClient):
    """Version response must include a non-empty 'python_version' string."""
    data = client.get("/api/v1/version").json()
    assert "python_version" in data
    assert isinstance(data["python_version"], str)
    assert data["python_version"]


def test_version_includes_platform(client: TestClient):
    """Version response must include a non-empty 'platform' string."""
    data = client.get("/api/v1/version").json()
    assert "platform" in data
    assert isinstance(data["platform"], str)
    assert data["platform"]


# ---------------------------------------------------------------------------
# X-Request-ID correlation
# ---------------------------------------------------------------------------

def test_request_id_header_present(client: TestClient):
    """Every response must carry an X-Request-ID response header."""
    resp = client.get("/api/v1/health")
    assert "x-request-id" in resp.headers


def test_request_id_echoed_from_client(client: TestClient):
    """A client-supplied X-Request-ID must be echoed back in the response header."""
    custom_id = "test-integration-abc123"
    resp = client.get("/api/v1/health", headers={"X-Request-ID": custom_id})
    assert resp.headers.get("x-request-id") == custom_id


def test_server_generates_request_id_when_absent(client: TestClient):
    """When no X-Request-ID is supplied, the server must generate one."""
    resp = client.get("/api/v1/version")
    assert "x-request-id" in resp.headers
    assert resp.headers["x-request-id"]  # non-empty


# ---------------------------------------------------------------------------
# Experiments list endpoint
# ---------------------------------------------------------------------------

def test_list_experiments_returns_200(client: TestClient):
    """GET /api/v1/experiments must return HTTP 200."""
    resp = client.get("/api/v1/experiments")
    assert resp.status_code == 200


def test_list_experiments_response_shape(client: TestClient):
    """Experiments list response must be a JSON array."""
    data = client.get("/api/v1/experiments").json()
    assert isinstance(data, list)


# ---------------------------------------------------------------------------
# Experiment not-found and validation error
# ---------------------------------------------------------------------------

def test_experiment_not_found_returns_404(client: TestClient):
    """Fetching a non-existent experiment by ID must return HTTP 404."""
    resp = client.get("/api/v1/experiments/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


def test_experiment_status_not_found_returns_404(client: TestClient):
    """Fetching status for a non-existent experiment must return HTTP 404."""
    resp = client.get("/api/v1/experiments/00000000-0000-0000-0000-000000000001/status")
    assert resp.status_code == 404


def test_invalid_experiment_payload_returns_422(client: TestClient):
    """Creating an experiment with lat_max <= lat_min must return HTTP 422 or 400."""
    bad_payload = {
        "name": "Bad Experiment",
        "lat_min": 20.0,
        "lat_max": 5.0,  # inverted bounding box — should fail validation
    }
    resp = client.post("/api/v1/experiments", json=bad_payload)
    assert resp.status_code in (400, 422)
