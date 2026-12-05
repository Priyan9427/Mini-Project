"""CORS allowlist configuration tests.

Verifies the production override is parsed safely and that credentialed CORS
requests can never be opened to a wildcard origin.
"""

import pytest

from oceanx.api.main import _resolve_cors_origins


def test_default_cors_origins_are_local_development_hosts(monkeypatch):
    monkeypatch.delenv("OCEANX_CORS_ORIGINS", raising=False)

    origins = _resolve_cors_origins()

    assert "http://localhost:5173" in origins
    assert "http://127.0.0.1:8000" in origins
    assert "*" not in origins


def test_cors_origins_can_be_overridden_from_environment(monkeypatch):
    monkeypatch.setenv(
        "OCEANX_CORS_ORIGINS",
        "https://research.example.org, https://admin.example.org",
    )

    assert _resolve_cors_origins() == [
        "https://research.example.org",
        "https://admin.example.org",
    ]


def test_wildcard_cors_origin_is_rejected(monkeypatch):
    monkeypatch.setenv("OCEANX_CORS_ORIGINS", "https://research.example.org,*")

    with pytest.raises(ValueError, match="must not contain"):
        _resolve_cors_origins()


def test_blank_cors_override_is_rejected(monkeypatch):
    monkeypatch.setenv("OCEANX_CORS_ORIGINS", " , ")

    with pytest.raises(ValueError, match="at least one origin"):
        _resolve_cors_origins()
