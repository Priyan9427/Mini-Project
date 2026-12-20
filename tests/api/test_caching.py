"""
Tests for TTL cache behavior: unit tests for the TTLCache class and integration
tests verifying X-Cache and Cache-Control response headers on cached API endpoints.

Covers:
- TTLCache.set/get returns correct value.
- Expired entry returns None.
- TTLCache.invalidate removes a specific entry.
- TTLCache.clear empties the cache.
- TTLCache.size property is accurate.
- TTLCache.evict_expired removes only expired entries.
- X-Cache: MISS on first request to a cached endpoint.
- X-Cache: HIT on second request (same key, within TTL).
- Cache-Control header present on cached endpoint responses.
"""

import time
import pytest
from unittest.mock import patch

from fastapi.testclient import TestClient

from oceanx.api.cache import TTLCache
from oceanx.api.main import create_app


# ---------------------------------------------------------------------------
# Unit tests: TTLCache class
# ---------------------------------------------------------------------------

def test_ttlcache_set_get_returns_correct_value():
    """set() followed by get() within TTL must return the stored value."""
    cache = TTLCache(default_ttl=60)
    cache.set("key1", {"result": 42})
    assert cache.get("key1") == {"result": 42}


def test_ttlcache_get_missing_key_returns_none():
    """get() on a key that was never set must return None."""
    cache = TTLCache(default_ttl=60)
    assert cache.get("nonexistent") is None


def test_ttlcache_expired_entry_returns_none():
    """get() on an entry past its TTL must return None."""
    cache = TTLCache(default_ttl=60)
    # Set the entry with a future expiry, then advance time past the TTL.
    cache.set("expiring", "value", ttl=1)
    # Monkeypatch time.monotonic to simulate expiry without sleeping.
    original_time = time.monotonic()
    with patch("time.monotonic", return_value=original_time + 10):
        result = cache.get("expiring")
    assert result is None


def test_ttlcache_invalidate_removes_entry():
    """invalidate() must remove a specific key from the cache."""
    cache = TTLCache(default_ttl=60)
    cache.set("remove_me", "data")
    assert cache.get("remove_me") == "data"
    cache.invalidate("remove_me")
    assert cache.get("remove_me") is None


def test_ttlcache_invalidate_nonexistent_key_is_safe():
    """invalidate() on a key that does not exist must not raise any exception."""
    cache = TTLCache(default_ttl=60)
    cache.invalidate("does-not-exist")  # must not raise


def test_ttlcache_clear_removes_all_entries():
    """clear() must empty the cache completely."""
    cache = TTLCache(default_ttl=60)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("c", 3)
    cache.clear()
    assert cache.size == 0
    assert cache.get("a") is None
    assert cache.get("b") is None


def test_ttlcache_size_reflects_live_entries():
    """size property must equal the count of non-expired entries."""
    cache = TTLCache(default_ttl=60)
    assert cache.size == 0
    cache.set("x", 1)
    assert cache.size == 1
    cache.set("y", 2)
    assert cache.size == 2
    cache.invalidate("x")
    assert cache.size == 1


def test_ttlcache_overwrite_updates_value():
    """set() on an existing key must replace the stored value."""
    cache = TTLCache(default_ttl=60)
    cache.set("key", "old")
    cache.set("key", "new")
    assert cache.get("key") == "new"


def test_ttlcache_evict_expired_removes_stale_entries():
    """evict_expired() must remove only the expired entries and return their count."""
    cache = TTLCache(default_ttl=60)
    cache.set("live", "value", ttl=60)
    cache.set("stale", "old", ttl=1)

    original_time = time.monotonic()
    with patch("time.monotonic", return_value=original_time + 10):
        removed = cache.evict_expired()

    assert removed == 1
    # The 'live' entry must still be reachable with the real clock
    # (it won't be expired in wall-clock time since we used monkeypatch)
    # Verify by checking size is 1 after eviction
    assert cache.size == 1


def test_ttlcache_per_key_ttl_overrides_default():
    """set() with an explicit ttl must override the instance default_ttl."""
    cache = TTLCache(default_ttl=600)
    cache.set("short", "value", ttl=1)

    original_time = time.monotonic()
    with patch("time.monotonic", return_value=original_time + 5):
        result = cache.get("short")
    assert result is None


# ---------------------------------------------------------------------------
# Integration tests: X-Cache and Cache-Control headers on the sources catalog
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def api_client():
    """Authenticated TestClient for integration cache header tests."""
    app = create_app()
    with TestClient(
        app,
        headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"},
    ) as tc:
        yield tc


@pytest.fixture(scope="module")
def admin_client_cache():
    """Admin TestClient for cache management during integration tests."""
    app = create_app()
    with TestClient(
        app,
        headers={"X-API-Key": "key-admin-global", "X-Tenant-ID": "admin_tenant"},
    ) as tc:
        yield tc


def test_catalog_first_request_is_cache_miss(api_client: TestClient, admin_client_cache: TestClient):
    """First request to sources/catalog after clearing caches must return X-Cache: MISS."""
    # Ensure cache is empty before this test.
    admin_client_cache.post("/api/v1/admin/cache/clear")
    resp = api_client.get("/api/v1/sources/catalog")
    assert resp.status_code == 200
    assert resp.headers.get("x-cache", "").upper() == "MISS"


def test_catalog_second_request_is_cache_hit(api_client: TestClient, admin_client_cache: TestClient):
    """Second request to sources/catalog (same key, within TTL) must return X-Cache: HIT."""
    # Ensure clean state then make two consecutive requests.
    admin_client_cache.post("/api/v1/admin/cache/clear")
    api_client.get("/api/v1/sources/catalog")          # warms the cache
    resp = api_client.get("/api/v1/sources/catalog")   # should be a hit
    assert resp.status_code == 200
    assert resp.headers.get("x-cache", "").upper() == "HIT"


def test_catalog_response_has_cache_control_header(api_client: TestClient):
    """sources/catalog response must include a Cache-Control header."""
    resp = api_client.get("/api/v1/sources/catalog")
    assert resp.status_code == 200
    assert "cache-control" in resp.headers


def test_catalog_cache_control_contains_max_age(api_client: TestClient):
    """Cache-Control header on sources/catalog must contain 'max-age'."""
    resp = api_client.get("/api/v1/sources/catalog")
    assert resp.status_code == 200
    assert "max-age" in resp.headers.get("cache-control", "")


def test_cache_clear_then_miss_again(api_client: TestClient, admin_client_cache: TestClient):
    """After clearing caches, the next request must return X-Cache: MISS again."""
    # Warm the cache.
    api_client.get("/api/v1/sources/catalog")
    # Clear and verify the next request is a miss.
    admin_client_cache.post("/api/v1/admin/cache/clear")
    resp = api_client.get("/api/v1/sources/catalog")
    assert resp.status_code == 200
    assert resp.headers.get("x-cache", "").upper() == "MISS"
