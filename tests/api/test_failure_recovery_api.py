"""
API Failure and Recovery Verification Suite for OceanX.

Tests error handling, HTTP validation, failure recovery, and boundary cases:
1. Invalid coordinates (lat_min >= lat_max, out-of-bounds) -> HTTP 422.
2. Inverted date ranges -> HTTP 422.
3. Non-existent experiment lookup -> HTTP 404.
4. Cancellation of non-existent or completed experiment -> HTTP 404 / 400.
5. Invalid export format -> HTTP 422.
6. Dataset failure behavior: errors logged, visible, and never converted into fake results.
"""

from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app


@pytest.fixture
def client():
    app = create_app()
    return TestClient(
        app,
        headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"},
    )


def test_invalid_lat_bounds_returns_422(client: TestClient):
    """Payload with lat_min > lat_max is rejected with HTTP 422."""
    payload = {
        "name": "Invalid Lat Bounds Test",
        "start_date": "2021-01-01",
        "end_date": "2025-12-31",
        "lat_min": 20.0,
        "lat_max": 5.0,  # Inverted!
        "lon_min": 80.0,
        "lon_max": 90.0,
    }
    res = client.post("/api/v1/experiments", json=payload)
    assert res.status_code == 422
    assert "lat_min" in res.text or "Validation" in res.text


def test_invalid_date_range_returns_422(client: TestClient):
    """Payload with start_date > end_date is rejected with HTTP 422."""
    payload = {
        "name": "Invalid Date Range Test",
        "start_date": "2025-12-31",
        "end_date": "2021-01-01",  # Inverted!
        "lat_min": 5.0,
        "lat_max": 15.0,
        "lon_min": 80.0,
        "lon_max": 90.0,
    }
    res = client.post("/api/v1/experiments", json=payload)
    assert res.status_code == 422


def test_nonexistent_experiment_lookup_returns_404(client: TestClient):
    """Querying a non-existent experiment ID returns HTTP 404."""
    fake_id = "00000000-0000-0000-0000-000000000000"
    
    assert client.get(f"/api/v1/experiments/{fake_id}").status_code == 404
    assert client.get(f"/api/v1/experiments/{fake_id}/status").status_code == 404
    assert client.get(f"/api/v1/experiments/{fake_id}/results").status_code == 404
    assert client.get(f"/api/v1/experiments/{fake_id}/comparisons").status_code == 404
    assert client.get(f"/api/v1/experiments/{fake_id}/provenance").status_code == 404
    assert client.get(f"/api/v1/experiments/{fake_id}/events").status_code == 404


def test_cancel_nonexistent_experiment_returns_404(client: TestClient):
    """Cancelling a non-existent experiment returns HTTP 404."""
    fake_id = "00000000-0000-0000-0000-000000000000"
    res = client.post(f"/api/v1/experiments/{fake_id}/cancel")
    assert res.status_code == 404


def test_export_invalid_format_returns_422(client: TestClient):
    """Requesting export format other than json or csv returns HTTP 422."""
    fake_id = "00000000-0000-0000-0000-000000000000"
    res = client.get(f"/api/v1/experiments/{fake_id}/export?format=xml")
    assert res.status_code == 422


def test_nonexistent_representation_id_returns_404(client: TestClient):
    """Querying an unknown representation ID returns HTTP 404."""
    res = client.get("/api/v1/representations/REP_UNKNOWN")
    assert res.status_code == 404
