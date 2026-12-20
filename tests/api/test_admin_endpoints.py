"""
Tests for admin-only endpoints: cache stats, cache clear, experiment summary, system info.

Verifies:
- GET /api/v1/admin/cache/stats returns 200 with correct shape (admin role).
- GET /api/v1/admin/cache/stats returns 403 with researcher-role key.
- POST /api/v1/admin/cache/clear returns 200 and clears caches (admin role).
- GET /api/v1/admin/experiments/summary returns 200 with correct shape (admin role).
- GET /api/v1/admin/system returns 200 with uptime, python_version, platform, db_size_kb fields.
- Non-admin roles are refused (403) on all admin endpoints.
"""

import pytest
from fastapi.testclient import TestClient

from oceanx.api.main import create_app


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def admin_client():
    """TestClient authenticated with the admin-role key."""
    app = create_app()
    with TestClient(
        app,
        headers={"X-API-Key": "key-admin-global", "X-Tenant-ID": "admin_tenant"},
    ) as tc:
        yield tc


@pytest.fixture(scope="module")
def researcher_client():
    """TestClient authenticated with a researcher-role key (non-admin)."""
    app = create_app()
    with TestClient(
        app,
        headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"},
    ) as tc:
        yield tc


# ---------------------------------------------------------------------------
# GET /admin/cache/stats — admin access
# ---------------------------------------------------------------------------

def test_cache_stats_returns_200_for_admin(admin_client: TestClient):
    """Admin cache/stats endpoint must return HTTP 200 for an admin-role key."""
    resp = admin_client.get("/api/v1/admin/cache/stats")
    assert resp.status_code == 200


def test_cache_stats_response_has_caches_list(admin_client: TestClient):
    """cache/stats response must include a 'caches' list."""
    data = admin_client.get("/api/v1/admin/cache/stats").json()
    assert "caches" in data
    assert isinstance(data["caches"], list)


def test_cache_stats_response_has_total_entries(admin_client: TestClient):
    """cache/stats response must include a non-negative 'total_entries' integer."""
    data = admin_client.get("/api/v1/admin/cache/stats").json()
    assert "total_entries" in data
    assert isinstance(data["total_entries"], int)
    assert data["total_entries"] >= 0


def test_cache_stats_response_has_hit_miss_counters(admin_client: TestClient):
    """cache/stats response must include cache_hits and cache_misses counters."""
    data = admin_client.get("/api/v1/admin/cache/stats").json()
    assert "cache_hits" in data
    assert "cache_misses" in data
    assert isinstance(data["cache_hits"], int)
    assert isinstance(data["cache_misses"], int)
    assert data["cache_hits"] >= 0
    assert data["cache_misses"] >= 0


def test_cache_stats_response_has_reported_at_utc(admin_client: TestClient):
    """cache/stats response must include a non-empty ISO-8601 'reported_at_utc' string."""
    data = admin_client.get("/api/v1/admin/cache/stats").json()
    assert "reported_at_utc" in data
    assert isinstance(data["reported_at_utc"], str)
    assert "T" in data["reported_at_utc"]


def test_cache_stats_per_instance_names(admin_client: TestClient):
    """Each entry in 'caches' must have 'name' and non-negative 'size' fields."""
    data = admin_client.get("/api/v1/admin/cache/stats").json()
    for entry in data["caches"]:
        assert "name" in entry
        assert "size" in entry
        assert isinstance(entry["size"], int)
        assert entry["size"] >= 0


def test_cache_stats_total_equals_sum_of_sizes(admin_client: TestClient):
    """total_entries must equal the sum of individual cache sizes."""
    data = admin_client.get("/api/v1/admin/cache/stats").json()
    expected = sum(e["size"] for e in data["caches"])
    assert data["total_entries"] == expected


# ---------------------------------------------------------------------------
# GET /admin/cache/stats — researcher access is denied
# ---------------------------------------------------------------------------

def test_cache_stats_returns_403_for_researcher(researcher_client: TestClient):
    """cache/stats must return HTTP 403 when called with a researcher-role key."""
    resp = researcher_client.get("/api/v1/admin/cache/stats")
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# POST /admin/cache/clear — admin access
# ---------------------------------------------------------------------------

def test_cache_clear_returns_200_for_admin(admin_client: TestClient):
    """Admin cache/clear endpoint must return HTTP 200 for an admin-role key."""
    resp = admin_client.post("/api/v1/admin/cache/clear")
    assert resp.status_code == 200


def test_cache_clear_response_has_cleared_entries(admin_client: TestClient):
    """cache/clear response must include a non-negative 'cleared_entries' integer."""
    data = admin_client.post("/api/v1/admin/cache/clear").json()
    assert "cleared_entries" in data
    assert isinstance(data["cleared_entries"], int)
    assert data["cleared_entries"] >= 0


def test_cache_clear_response_has_caches_cleared_list(admin_client: TestClient):
    """cache/clear response must include a non-empty 'caches_cleared' list."""
    data = admin_client.post("/api/v1/admin/cache/clear").json()
    assert "caches_cleared" in data
    assert isinstance(data["caches_cleared"], list)
    assert len(data["caches_cleared"]) > 0


def test_cache_clear_response_has_cleared_at_utc(admin_client: TestClient):
    """cache/clear response must include a valid ISO-8601 'cleared_at_utc' timestamp."""
    data = admin_client.post("/api/v1/admin/cache/clear").json()
    assert "cleared_at_utc" in data
    assert isinstance(data["cleared_at_utc"], str)
    assert "T" in data["cleared_at_utc"]


def test_cache_clear_caches_become_empty(admin_client: TestClient):
    """After POST cache/clear, the cache stats endpoint should report total_entries == 0."""
    admin_client.post("/api/v1/admin/cache/clear")
    stats = admin_client.get("/api/v1/admin/cache/stats").json()
    assert stats["total_entries"] == 0


def test_cache_clear_returns_403_for_researcher(researcher_client: TestClient):
    """cache/clear must return HTTP 403 when called with a researcher-role key."""
    resp = researcher_client.post("/api/v1/admin/cache/clear")
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /admin/experiments/summary — admin access
# ---------------------------------------------------------------------------

def test_experiments_summary_returns_200_for_admin(admin_client: TestClient):
    """Admin experiments/summary endpoint must return HTTP 200 for an admin-role key."""
    resp = admin_client.get("/api/v1/admin/experiments/summary")
    assert resp.status_code == 200


def test_experiments_summary_has_total(admin_client: TestClient):
    """experiments/summary response must include a non-negative 'total' integer."""
    data = admin_client.get("/api/v1/admin/experiments/summary").json()
    assert "total" in data
    assert isinstance(data["total"], int)
    assert data["total"] >= 0


def test_experiments_summary_has_by_status_list(admin_client: TestClient):
    """experiments/summary response must include a 'by_status' list."""
    data = admin_client.get("/api/v1/admin/experiments/summary").json()
    assert "by_status" in data
    assert isinstance(data["by_status"], list)


def test_experiments_summary_has_tenant_count(admin_client: TestClient):
    """experiments/summary response must include a non-negative 'tenant_count' integer."""
    data = admin_client.get("/api/v1/admin/experiments/summary").json()
    assert "tenant_count" in data
    assert isinstance(data["tenant_count"], int)
    assert data["tenant_count"] >= 0


def test_experiments_summary_has_reported_at_utc(admin_client: TestClient):
    """experiments/summary response must include a valid ISO-8601 'reported_at_utc' timestamp."""
    data = admin_client.get("/api/v1/admin/experiments/summary").json()
    assert "reported_at_utc" in data
    assert isinstance(data["reported_at_utc"], str)
    assert "T" in data["reported_at_utc"]


def test_experiments_summary_total_matches_by_status(admin_client: TestClient):
    """experiments/summary 'total' must equal the sum of counts in 'by_status'."""
    data = admin_client.get("/api/v1/admin/experiments/summary").json()
    computed = sum(s["count"] for s in data["by_status"])
    assert data["total"] == computed


def test_experiments_summary_returns_403_for_researcher(researcher_client: TestClient):
    """experiments/summary must return HTTP 403 when called with a researcher-role key."""
    resp = researcher_client.get("/api/v1/admin/experiments/summary")
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /admin/system — admin access
# ---------------------------------------------------------------------------

def test_system_info_returns_200_for_admin(admin_client: TestClient):
    """Admin system endpoint must return HTTP 200 for an admin-role key."""
    resp = admin_client.get("/api/v1/admin/system")
    assert resp.status_code == 200


def test_system_info_has_uptime_seconds(admin_client: TestClient):
    """system response must include a positive 'uptime_seconds' float."""
    data = admin_client.get("/api/v1/admin/system").json()
    assert "uptime_seconds" in data
    assert isinstance(data["uptime_seconds"], (int, float))
    assert data["uptime_seconds"] > 0


def test_system_info_has_python_version(admin_client: TestClient):
    """system response must include a non-empty 'python_version' string."""
    data = admin_client.get("/api/v1/admin/system").json()
    assert "python_version" in data
    assert isinstance(data["python_version"], str)
    assert data["python_version"]


def test_system_info_has_platform(admin_client: TestClient):
    """system response must include a non-empty 'platform' string."""
    data = admin_client.get("/api/v1/admin/system").json()
    assert "platform" in data
    assert isinstance(data["platform"], str)
    assert data["platform"]


def test_system_info_has_db_size_kb_field(admin_client: TestClient):
    """system response must include a 'db_size_kb' field (may be null if DB not yet created)."""
    data = admin_client.get("/api/v1/admin/system").json()
    assert "db_size_kb" in data
    # db_size_kb may be null before first DB write, or a non-negative float after
    if data["db_size_kb"] is not None:
        assert isinstance(data["db_size_kb"], (int, float))
        assert data["db_size_kb"] >= 0


def test_system_info_has_reported_at_utc(admin_client: TestClient):
    """system response must include a valid ISO-8601 'reported_at_utc' timestamp."""
    data = admin_client.get("/api/v1/admin/system").json()
    assert "reported_at_utc" in data
    assert isinstance(data["reported_at_utc"], str)
    assert "T" in data["reported_at_utc"]


def test_system_info_returns_403_for_researcher(researcher_client: TestClient):
    """system endpoint must return HTTP 403 when called with a researcher-role key."""
    resp = researcher_client.get("/api/v1/admin/system")
    assert resp.status_code == 403
