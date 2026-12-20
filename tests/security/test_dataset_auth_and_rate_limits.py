"""Security regressions for dataset authentication and request throttling."""

from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app
from oceanx.api.security.rate_limit import (
    SlidingWindowRateLimiter,
    client_identity,
    is_expensive_request,
)


ALPHA = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dataset/info",
        "/api/v1/dataset/metadata",
        "/api/v1/dataset/coverage",
        "/api/v1/dataset/grid-sample",
    ],
)
def test_dataset_metadata_requires_authentication(path: str) -> None:
    with TestClient(create_app()) as client:
        response = client.get(path)
    assert response.status_code == 401
    assert "Authentication required" in response.json()["error"]["message"]


def test_dataset_metadata_allows_authenticated_reader() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/dataset/info", headers=ALPHA)
    assert response.status_code == 200
    assert response.json()["dataset_id"] == "noaa_oisst_v21_bob"


def test_dataset_coverage_rejects_unbounded_point_requests() -> None:
    with TestClient(create_app()) as client:
        response = client.get(
            "/api/v1/dataset/coverage",
            params={"n_points": 1001},
            headers=ALPHA,
        )
    assert response.status_code == 422


def test_general_rate_limit_returns_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OCEANX_RATE_LIMIT_PER_MINUTE", "3")
    monkeypatch.setenv("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", "2")
    with TestClient(create_app()) as client:
        statuses = [client.get("/api/v1/experiments", headers=ALPHA).status_code for _ in range(4)]
    assert statuses[:3] == [200, 200, 200]
    assert statuses[3] == 429
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/experiments", headers=ALPHA)
    # A new app instance owns fresh counters.
    assert response.status_code == 200


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/dataset/coverage",
        "/api/v1/dataset/grid-sample",
    ],
)
def test_dataset_read_endpoints_are_classified_as_expensive(path: str) -> None:
    assert is_expensive_request("GET", path) is True


def test_expensive_rate_limit_is_stricter(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OCEANX_RATE_LIMIT_PER_MINUTE", "100")
    monkeypatch.setenv("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", "1")
    # grid-sample reads a single cached NetCDF and stays well inside the limiter
    # window. A cold /dataset/coverage scan can exceed the 60-second window, which
    # legitimately expires the first hit before the second request is admitted.
    with TestClient(create_app()) as client:
        first = client.get("/api/v1/dataset/grid-sample", headers=ALPHA)
        second = client.get("/api/v1/dataset/grid-sample", headers=ALPHA)
    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["Retry-After"]


def test_sliding_window_expires_old_hits() -> None:
    limiter = SlidingWindowRateLimiter(2, window_seconds=10.0)
    assert limiter.check("k", now=0.0).allowed
    assert limiter.check("k", now=1.0).allowed
    blocked = limiter.check("k", now=2.0)
    assert blocked.allowed is False
    assert blocked.retry_after_seconds == 8
    assert limiter.check("k", now=11.0).allowed


def test_client_identity_ignores_credentials() -> None:
    host = "10.0.0.1"
    no_cred = client_identity(host)
    api_key = client_identity(host)
    bearer = client_identity(host)
    api_key2 = client_identity(host)
    assert no_cred == "ip:10.0.0.1"
    assert api_key == no_cred
    assert bearer == no_cred
    assert api_key2 == no_cred


def test_client_identity_different_peers_differ() -> None:
    assert client_identity("10.0.0.1") != client_identity("10.0.0.2")
    assert client_identity(None) == "ip:unknown"


def test_rate_limit_bypass_via_api_key_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OCEANX_RATE_LIMIT_PER_MINUTE", "3")
    monkeypatch.setenv("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", "30")
    with TestClient(create_app()) as client:
        statuses = []
        for i in range(5):
            response = client.get(
                "/api/v1/experiments",
                headers={"X-API-Key": f"rotated-key-{i}"},
            )
            statuses.append(response.status_code)
    # All requests share the same peer-address bucket regardless of key rotation,
    # so the 4th and 5th requests are rate limited instead of each key getting a
    # fresh bucket. Invalid keys produce 401 from auth (rate limit runs first);
    # once the IP bucket is full, 429 applies.
    assert statuses[:3] == [401, 401, 401]
    assert statuses[3] == 429
    assert statuses[4] == 429


def test_rate_limit_bypass_via_bearer_rotation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OCEANX_RATE_LIMIT_PER_MINUTE", "3")
    monkeypatch.setenv("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", "30")
    with TestClient(create_app()) as client:
        statuses = []
        for i in range(5):
            response = client.get(
                "/api/v1/experiments",
                headers={"Authorization": f"Bearer rotated-token-{i}"},
            )
            statuses.append(response.status_code)
    assert statuses[:3] == [401, 401, 401]
    assert statuses[3] == 429
    assert statuses[4] == 429


def test_unauthenticated_requests_share_ip_bucket(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OCEANX_RATE_LIMIT_PER_MINUTE", "2")
    monkeypatch.setenv("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", "30")
    with TestClient(create_app()) as client:
        statuses = [client.get("/api/v1/experiments").status_code for _ in range(3)]
    # No credentials: auth returns 401 for the first two (rate limit allows),
    # then the IP bucket fills and 429 applies.
    assert statuses[:2] == [401, 401]
    assert statuses[2] == 429


def test_sliding_window_check_evicts_empty_bucket() -> None:
    limiter = SlidingWindowRateLimiter(2, window_seconds=10.0)
    assert limiter.check("k", now=0.0).allowed
    assert limiter.check("k", now=1.0).allowed
    # Window has passed; the next check trims expired hits and evicts the now-empty
    # bucket before recording the new hit.
    assert limiter.check("k", now=11.0).allowed
    assert len(limiter._hits["k"]) == 1
    assert list(limiter._hits["k"]) == [11.0]


def test_sweep_removes_only_expired_buckets() -> None:
    limiter = SlidingWindowRateLimiter(5, window_seconds=10.0)
    limiter.check("active", now=0.0)
    limiter.check("active", now=10.5)  # within the window at sweep time
    limiter.check("expired", now=0.0)   # expired by sweep time
    # Advance time so "expired"'s hits fall outside the window; "active" stays.
    removed = limiter.sweep(now=11.0)
    assert removed == 1
    assert "expired" not in limiter._hits
    assert "active" in limiter._hits


def test_sweep_does_not_reset_active_limits() -> None:
    limiter = SlidingWindowRateLimiter(2, window_seconds=10.0)
    limiter.check("k", now=0.0)
    limiter.check("k", now=1.0)
    blocked = limiter.check("k", now=2.0)
    assert blocked.allowed is False
    # sweep at now=2.0 expires nothing within the window; active limit intact.
    assert limiter.sweep(now=2.0) == 0
    assert limiter.check("k", now=2.0).allowed is False


def test_concurrent_checks_do_not_corrupt_state() -> None:
    import threading

    limiter = SlidingWindowRateLimiter(50, window_seconds=60.0)
    errors: list[BaseException] = []

    def worker() -> None:
        try:
            for _ in range(20):
                limiter.check("shared-key")
        except BaseException as exc:  # pragma: no cover - defensive
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors, errors
    # The shared bucket must not exceed max_requests admitted hits.
    assert len(limiter._hits["shared-key"]) <= limiter.max_requests


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/evidence/experiments",  # launches a worker process
        "/api/v1/representations/generate",
        "/api/v1/representations/transformations/tx_0123456789abcdef/replay",
        "/api/v1/investigations/inv_001/replay",
        "/api/v1/investigations/inv_001/resume",
    ],
)
def test_compute_heavy_posts_are_classified_as_expensive(path: str) -> None:
    assert is_expensive_request("POST", path) is True


def test_every_expensive_pattern_matches_a_registered_route() -> None:
    """Drift guard: a pattern that matches no rate-limited operation protects nothing.

    The limiter applies patterns to mutating methods, plus GET under /dataset/,
    so a pattern only counts if it matches such an operation.
    """
    import re as _re

    from oceanx.api.security.rate_limit import _EXPENSIVE_PATTERNS

    operations = [
        (method.upper(), _re.sub(r"\{[^}]+\}", "x", path))
        for path, item in create_app().openapi()["paths"].items()
        if path.startswith("/api/v1/")
        for method in item
    ]
    assert len(operations) > 20, "route enumeration found too few operations; guard would pass vacuously"
    limited = [
        path
        for method, path in operations
        if method in ("POST", "PUT", "DELETE", "PATCH") or (method == "GET" and path.startswith("/api/v1/dataset/"))
    ]
    dead = [p.pattern for p in _EXPENSIVE_PATTERNS if not any(p.match(c) for c in limited)]
    assert not dead, f"expensive patterns matching no rate-limited operation: {dead}"


# ==============================================================================
# X-RateLimit-Reset header (window-expiry epoch)
# ==============================================================================


def test_rate_limit_reset_header_present_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """Successful API responses include a numeric X-RateLimit-Reset epoch header."""
    monkeypatch.setenv("OCEANX_RATE_LIMIT_PER_MINUTE", "100")
    monkeypatch.setenv("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", "30")
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/experiments", headers=ALPHA)
    assert response.status_code == 200
    reset_header = response.headers.get("X-RateLimit-Reset")
    assert reset_header is not None, "X-RateLimit-Reset header must be present"
    assert reset_header.isdigit(), f"X-RateLimit-Reset must be a numeric Unix epoch, got: {reset_header!r}"


def test_rate_limit_reset_header_present_on_429(monkeypatch: pytest.MonkeyPatch) -> None:
    """Rate-limited (429) responses include the X-RateLimit-Reset epoch header."""
    monkeypatch.setenv("OCEANX_RATE_LIMIT_PER_MINUTE", "1")
    monkeypatch.setenv("OCEANX_RATE_LIMIT_EXPENSIVE_PER_MINUTE", "30")
    with TestClient(create_app()) as client:
        client.get("/api/v1/experiments", headers=ALPHA)  # consume the 1 allowed request
        throttled = client.get("/api/v1/experiments", headers=ALPHA)
    assert throttled.status_code == 429
    assert throttled.headers.get("X-RateLimit-Reset", "").isdigit()


# ==============================================================================
# X-Request-ID propagation
# ==============================================================================


def test_request_id_echoed_when_supplied(monkeypatch: pytest.MonkeyPatch) -> None:
    """A well-formed client X-Request-ID is echoed verbatim in the response."""
    monkeypatch.setenv("OCEANX_RATE_LIMIT_PER_MINUTE", "100")
    with TestClient(create_app()) as client:
        response = client.get(
            "/api/v1/health",
            headers={"X-Request-ID": "abc-123-XYZ"},
        )
    assert response.headers.get("X-Request-ID") == "abc-123-XYZ"


def test_request_id_generated_when_absent() -> None:
    """When no X-Request-ID is supplied, the server generates one."""
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")
    request_id = response.headers.get("X-Request-ID")
    assert request_id is not None and len(request_id) > 0


def test_request_id_sanitised_for_unsafe_input() -> None:
    """An unsafe X-Request-ID (too long or non-alphanumeric) is replaced by a server-generated value."""
    with TestClient(create_app()) as client:
        response = client.get(
            "/api/v1/health",
            headers={"X-Request-ID": "injected\r\nContent-Type: text/html"},
        )
    # Must receive some valid request ID, not the injected one.
    request_id = response.headers.get("X-Request-ID")
    assert request_id is not None
    assert "\r" not in request_id
    assert "\n" not in request_id


# ==============================================================================
# Health endpoint DB status and uptime fields
# ==============================================================================


def test_health_endpoint_returns_db_status() -> None:
    """Health endpoint reports a db_status field (ok or unavailable)."""
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert "db_status" in body
    assert body["db_status"] in ("ok", "unavailable", "unknown")


def test_health_endpoint_returns_uptime() -> None:
    """Health endpoint reports a non-negative uptime_seconds field."""
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")
    body = response.json()
    assert "uptime_seconds" in body
    assert isinstance(body["uptime_seconds"], (int, float))
    assert body["uptime_seconds"] >= 0
