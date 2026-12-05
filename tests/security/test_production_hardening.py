"""Production configuration hardening regression tests (Task 11).

Covers:
- interactive API documentation is disabled unless explicitly enabled;
- production startup rejects an enabled development mode;
- development credentials are rejected when development mode is off, while
  ordinary configured keys still load.
"""

from __future__ import annotations

import pytest

from oceanx.api.main import _validate_production_configuration, create_app
from oceanx.api.security import auth as auth_sec


@pytest.fixture(autouse=True)
def _restore_auth_registry():
    """Keep credential-loading tests from leaking global registry state."""
    with auth_sec._KEY_REGISTRY_LOCK:
        snapshot = dict(auth_sec._KEY_REGISTRY)
    try:
        yield
    finally:
        with auth_sec._KEY_REGISTRY_LOCK:
            auth_sec._KEY_REGISTRY.clear()
            auth_sec._KEY_REGISTRY.update(snapshot)


def test_docs_disabled_by_default_outside_development(monkeypatch):
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    monkeypatch.delenv("OCEANX_ENABLE_DOCS", raising=False)

    app = create_app()

    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None


def test_docs_enabled_by_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    monkeypatch.setenv("OCEANX_ENABLE_DOCS", "1")

    app = create_app()

    assert app.docs_url == "/docs"
    assert app.redoc_url == "/redoc"
    assert app.openapi_url == "/openapi.json"


def test_docs_enabled_in_development_mode(monkeypatch):
    monkeypatch.setenv("OCEANX_DEV_MODE", "1")
    monkeypatch.delenv("OCEANX_ENABLE_DOCS", raising=False)

    app = create_app()

    assert app.docs_url == "/docs"


def test_production_rejects_development_mode(monkeypatch):
    monkeypatch.setenv("OCEANX_ENV", "production")
    monkeypatch.setenv("OCEANX_DEV_MODE", "1")

    with pytest.raises(RuntimeError, match="OCEANX_DEV_MODE is enabled"):
        _validate_production_configuration()


def test_production_configuration_passes_with_safe_values(monkeypatch):
    monkeypatch.setenv("OCEANX_ENV", "production")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    monkeypatch.setenv("OCEANX_ADMIN_TOKEN", "production-admin-placeholder")
    monkeypatch.setenv("OCEANX_CORS_ORIGINS", "https://oceanx.example.org")

    _validate_production_configuration()


def test_development_keys_rejected_when_dev_mode_disabled(monkeypatch):
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)

    with pytest.raises(ValueError, match="Development API key"):
        auth_sec.load_api_keys_from_env("key-admin-global:tenant_alpha:admin")


def test_non_development_keys_still_load(monkeypatch):
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)

    loaded = auth_sec.load_api_keys_from_env(
        "production-key-placeholder:tenant_alpha:researcher"
    )

    assert loaded == 1
