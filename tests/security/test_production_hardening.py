"""Production configuration hardening regression tests (Task 11).

Covers:
- interactive API documentation is disabled unless explicitly enabled;
- production startup rejects an enabled development mode;
- development credentials are rejected when development mode is off, while
  ordinary configured keys still load.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from oceanx.api.main import _validate_production_configuration, create_app
from oceanx.api.security import auth as auth_sec

ROOT = Path(__file__).resolve().parents[2]


def _compose_service_environment(filename: str) -> dict[str, str]:
    payload = yaml.safe_load((ROOT / filename).read_text(encoding="utf-8"))
    raw = payload["services"]["oceanx"]["environment"]
    if isinstance(raw, list):
        return dict(item.split("=", 1) for item in raw)
    return {str(k): str(v).lower() if isinstance(v, bool) else str(v) for k, v in raw.items()}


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


def test_compose_default_is_production_safe_even_with_a_development_dotenv():
    base = _compose_service_environment("docker-compose.yml")
    assert base["OCEANX_ENV"] == "production"
    assert base["OCEANX_DEV_MODE"] in {"0", "false"}
    assert base["OCEANX_DB_MIGRATION_POLICY"] == "manual"


def test_development_container_mode_requires_the_explicit_override_file():
    dev = _compose_service_environment("docker-compose.dev.yml")
    assert dev["OCEANX_ENV"] == "development"
    assert dev["OCEANX_DEV_MODE"] in {"1", "true"}
    assert dev["OCEANX_DB_MIGRATION_POLICY"] == "auto"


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


def test_every_dev_default_key_is_on_the_production_blocklist():
    """Drift guard: a key seeded by dev mode must be rejected when dev mode is off."""
    auth_sec.reset_default_keys(allow_dev_defaults=True)
    with auth_sec._KEY_REGISTRY_LOCK:
        seeded = set(auth_sec._KEY_REGISTRY)
    blocked = {auth_sec.hash_api_key(k) for k in auth_sec.KNOWN_DEVELOPMENT_API_KEYS}
    assert seeded, "dev defaults registered nothing; guard would pass vacuously"
    assert seeded <= blocked, "dev-mode key(s) missing from KNOWN_DEVELOPMENT_API_KEYS"


@pytest.mark.parametrize(
    "spec",
    [
        "key-tenant-auditor:tenant_alpha:auditor",
        "key-revoked-sample:tenant_alpha:researcher",
        # Published placeholder from .env.example; copying it verbatim must fail.
        "dev-key-replace-me:tenant_alpha:researcher",
        '{"dev-key-replace-me":{"tenant_id":"tenant_alpha","user_id":"alpha_user","role":"researcher"}}',
    ],
)
def test_published_and_seeded_dev_keys_rejected_without_dev_mode(monkeypatch, spec):
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    with pytest.raises(ValueError, match="Development API key"):
        auth_sec.load_api_keys_from_env(spec)
