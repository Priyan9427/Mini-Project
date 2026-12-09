"""Registered experiments must not silently drop temporal windows/seasons.

``ExperimentRunner`` builds each representation from resolution, bounding box,
and sampling only. It never applies ``temporal_windows`` or
``seasonal_selections``. A seasonal alternative launched through
``POST /api/v1/evidence/experiments`` was therefore computed on the full
baseline record while being labelled ``changed_dimension="temporal_window"``.
That yields a trivially STABLE comparison of the baseline against itself, which
is a false scientific result. Windowed and seasonal representations are
executable through controlled investigations (``/api/v1/investigations``),
whose protocol materializer applies them. The experiment path must refuse
them explicitly.
"""

from __future__ import annotations

import copy
from pathlib import Path

from fastapi.testclient import TestClient

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes


def test_seasonal_alternative_is_refused_by_registered_experiment_path(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "guard.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "art"))
    monkeypatch.setenv("OCEANX_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("OCEANX_API_KEYS", "alpha-key:tenant_alpha:researcher")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    exp_routes.reset_orchestration_service()
    h = {"X-API-Key": "alpha-key"}

    with TestClient(create_app()) as client:
        base = client.post(
            "/api/v1/evidence/investigations/baseline",
            headers=h,
            json={
                "name": "Window guard baseline",
                "research_question": "Is the BoB trend stable when restricted to JJAS?",
                "start_date": "2021-01-01",
                "end_date": "2021-12-31",
                "config_id": "cfg_guard_base",
                "is_synthetic": True,
            },
        )
        assert base.status_code == 201, base.text
        base_cfg = base.json()["config"]

        alt = copy.deepcopy(base_cfg)
        alt["config_id"] = "cfg_guard_jjas"
        alt["name"] = "JJAS seasonal alternative"
        alt["dimension_role"] = "temporal_window"
        alt["representation"]["temporal"]["seasonal_selections"] = ["JJAS"]
        reg = client.post(
            "/api/v1/evidence/configurations",
            headers=h,
            json={"config": alt, "role": "alternative", "parent_baseline_id": "cfg_guard_base", "is_synthetic": True},
        )
        assert reg.status_code == 201, reg.text

        sub = client.post(
            "/api/v1/evidence/experiments",
            headers=h,
            json={
                "name": "Seasonal alternative via experiment runner",
                "baseline_config_id": "cfg_guard_base",
                "alternative_config_ids": ["cfg_guard_jjas"],
                "use_fast_synthetic": True,
                "analysis_spec": {"min_observations": 4, "bootstrap_replications": 10},
            },
        )
        assert sub.status_code == 422, sub.text
        detail = sub.json()["detail"]
        assert "seasonal" in detail.lower() and "investigation" in detail.lower()
        assert client.get("/api/v1/experiments", headers=h).json() == []

    exp_routes.reset_orchestration_service()
