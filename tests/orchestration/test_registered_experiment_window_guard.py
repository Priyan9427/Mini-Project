"""Registered experiments apply temporal windows and seasonal selections.

Historical defect: ``ExperimentRunner`` built each representation from
resolution, bounding box, and sampling only. It never applied
``temporal_windows`` or ``seasonal_selections``. A seasonal alternative launched
through ``POST /api/v1/evidence/experiments`` was therefore computed on the full
baseline record while being labelled ``changed_dimension="temporal_window"``,
producing a trivially STABLE comparison of the baseline against itself.

The registered experiment path now applies window/season filtering through
``ExperimentRunner``. These tests prove the alternative is genuinely subsetted
(not a baseline self-comparison), that the paired comparison uses the shared
windowed timesteps, and that an empty retained window fails cleanly and is
persisted rather than silently running on the full record.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest
import xarray as xr

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ComparisonSpecification,
    EvidenceConfiguration,
    ExperimentManifestModel,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.manifest import create_frozen_evidence_configurations
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def _build_window_manifest(
    *,
    experiment_id: str,
    seasonal_selections: list[str] | None = None,
    temporal_windows: list[dict[str, str]] | None = None,
) -> ExperimentManifestModel:
    """Build a minimal 2-representation manifest (REP_0 + windowed alternative)."""
    base_all = create_frozen_evidence_configurations(
        start_date="2021-01-01",
        end_date="2021-12-31",
    )
    base_cfg = base_all["REP_0"]
    alt_rep = base_cfg.representation.model_copy(
        update={
            "representation_id": "REP_ALT_WINDOW",
            "representation_name": "Windowed Temporal Alternative",
            "dimension_role": "temporal_window",
            "seasonal_selections": list(seasonal_selections or []),
            "temporal_windows": list(temporal_windows or []),
        }
    )
    alt_cfg = base_cfg.model_copy(update={"representation": alt_rep})
    configs = {"REP_0": base_cfg, "REP_ALT_WINDOW": alt_cfg}

    analysis_spec = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=10,
        prot_threshold=0.010,
        evaluate_seasonal_diagnostic=False,
    )
    comparison = ComparisonSpecification(
        comparison_id="REP_0_vs_REP_ALT_WINDOW",
        baseline_id="REP_0",
        alternative_id="REP_ALT_WINDOW",
        changed_dimension="temporal_window",
        fixed_dimensions={
            "spatial_resolution": base_cfg.representation.spatial_resolution,
            "bounding_box": base_cfg.representation.bounding_box,
            "study_period": base_cfg.representation.study_period,
            "min_valid_fraction": base_cfg.representation.min_valid_fraction,
            "source_dataset": base_cfg.composition.source_dataset,
        },
        source_identity=base_cfg.composition.source_dataset,
        expected_comparability="Windowed alternative restricts support within the frozen baseline period.",
    )
    now_utc = datetime.now(timezone.utc).isoformat()
    payload = {
        "manifest_version": "1.0.0",
        "experiment_id": experiment_id,
        "name": "Temporal Window Execution Proof",
        "created_at_utc": now_utc,
        "representations": {k: v.to_canonical_manifest_dict() for k, v in configs.items()},
        "analysis_specification": analysis_spec.to_canonical_manifest_dict(profile="v3_seasonal_26"),
        "comparisons": [comparison.model_dump()],
    }
    manifest = ExperimentManifestModel(
        manifest_version="1.0.0",
        experiment_id=experiment_id,
        name="Temporal Window Execution Proof",
        created_at_utc=now_utc,
        representations=configs,
        analysis_specification=analysis_spec,
        comparisons=[comparison],
        manifest_hash=compute_canonical_sha256(payload),
    )
    manifest.set_verified_profile_id("v3_seasonal_26")
    return manifest


def _artifact_dataset(result, artifact_dir: Path, rep_id: str) -> xr.Dataset:
    art = next(
        a
        for a in result.artifacts
        if a.associated_id == rep_id and a.artifact_type == "netcdf_dataset"
    )
    return xr.open_dataset(artifact_dir / art.file_path)


def test_experiment_runner_applies_jjas_window_and_compares_shared_support(tmp_path: Path):
    """Alternative is subsetted to JJAS (122 days), not silently computed on all 365 days."""
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=365)
    assert ds.sizes["time"] == 365
    db = ExperimentDatabase(db_path=tmp_path / "win.db", artifact_dir=tmp_path / "art")
    manifest = _build_window_manifest(
        experiment_id="exp_window_jjas",
        seasonal_selections=["JJAS"],
    )

    runner = ExperimentRunner(db=db, artifact_dir=tmp_path / "art", global_seed=42)
    result = runner.run_experiment(manifest=manifest, baseline_ds=ds)

    assert result.summary.lifecycle_state == LifecycleState.COMPLETED
    assert result.representations["REP_0"].status == "SUCCESS"
    assert result.representations["REP_ALT_WINDOW"].status == "SUCCESS"

    # The alt representation must actually contain only the 122 JJAS timesteps.
    alt_res = result.representations["REP_ALT_WINDOW"]
    assert alt_res.regional_summary is not None
    assert alt_res.regional_summary.n_timesteps == 122
    assert result.representations["REP_0"].regional_summary.n_timesteps == 365

    alt_ds = _artifact_dataset(result, tmp_path / "art", "REP_ALT_WINDOW")
    try:
        times = alt_ds["time"].values
        months = {int(str(t)[5:7]) for t in times}
        assert len(times) == 122
        assert months == {6, 7, 8, 9}
    finally:
        alt_ds.close()

    # Paired inference must run on the 122 common timesteps, proving non-self comparison.
    comp = result.comparisons["REP_0_vs_REP_ALT_WINDOW"]
    assert comp.status == "SUCCESS"
    assert comp.paired_inference is not None
    assert comp.paired_inference.effective_paired_sample_size == 122
    assert comp.paired_support_summary["paired_timesteps"] == 122
    assert comp.attribution is not None
    assert comp.attribution.dimension == "temporal_window"


def test_experiment_runner_persists_failure_when_window_retains_no_observations(tmp_path: Path):
    """An empty window must fail the alternative and comparison explicitly, not fall back."""
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=365)
    db = ExperimentDatabase(db_path=tmp_path / "win_empty.db", artifact_dir=tmp_path / "art_empty")
    manifest = _build_window_manifest(
        experiment_id="exp_window_empty",
        temporal_windows=[{"label": "Outside record", "start_date": "2022-06-01", "end_date": "2022-06-30"}],
    )

    runner = ExperimentRunner(db=db, artifact_dir=tmp_path / "art_empty", global_seed=42)
    result = runner.run_experiment(manifest=manifest, baseline_ds=ds)

    assert result.representations["REP_0"].status == "SUCCESS"
    failed_rep = result.representations["REP_ALT_WINDOW"]
    assert failed_rep.status == "FAILED"
    assert failed_rep.validation_passed is False
    assert failed_rep.error_message is not None
    assert "does not overlap" in failed_rep.error_message or "retained zero observations" in failed_rep.error_message

    failed_comp = result.comparisons["REP_0_vs_REP_ALT_WINDOW"]
    assert failed_comp.status == "FAILED"
    assert result.summary.lifecycle_state == LifecycleState.FAILED
    assert result.summary.is_partial_scientific_failure is True

    # Failure records are persisted in SQLite, not discarded.
    import sqlite3

    with sqlite3.connect(tmp_path / "win_empty.db") as conn:
        rep_row = conn.execute(
            "SELECT status, error_message FROM representations WHERE experiment_id = ? AND rep_id = ?",
            ("exp_window_empty", "REP_ALT_WINDOW"),
        ).fetchone()
        comp_row = conn.execute(
            "SELECT status, error_message FROM comparisons WHERE experiment_id = ? AND comparison_id = ?",
            ("exp_window_empty", "REP_0_vs_REP_ALT_WINDOW"),
        ).fetchone()
    assert rep_row is not None
    assert rep_row[0] == "FAILED"
    assert "does not overlap" in (rep_row[1] or "") or "retained zero observations" in (rep_row[1] or "")
    assert comp_row is not None
    assert comp_row[0] == "FAILED"


def test_seasonal_alternative_executes_through_registered_experiment_api(tmp_path: Path, monkeypatch):
    """POST /api/v1/evidence/experiments accepts and executes a JJAS seasonal alternative."""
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
                "name": "Window execution baseline",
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
                "analysis_spec": {
                    "min_observations": 4,
                    "bootstrap_replications": 10,
                    "evaluate_seasonal_diagnostic": False,
                },
            },
        )
        assert sub.status_code == 202, sub.text
        exp_id = sub.json()["experiment_id"]

        links_resp = client.get(f"/api/v1/evidence/experiments/{exp_id}/links", headers=h)
        assert links_resp.status_code == 200
        links = {item["rep_id"]: item for item in links_resp.json()}
        assert links["REP_0"]["config_id"] == "cfg_guard_base"
        alt_rep_id = next(
            rid for rid, item in links.items() if item["config_id"] == "cfg_guard_jjas"
        )
        assert alt_rep_id.startswith("REP_ALT_")

        deadline = time.perf_counter() + 180.0
        terminal_status = None
        while time.perf_counter() < deadline:
            st = client.get(f"/api/v1/experiments/{exp_id}/status", headers=h)
            assert st.status_code == 200
            if st.json()["is_terminal"]:
                terminal_status = st.json()["status"]
                break
            time.sleep(0.1)
        assert terminal_status == "COMPLETED"

        # Verify the persisted alt artifact is a real subset of the synthetic year.
        artifacts_resp = client.get(f"/api/v1/experiments/{exp_id}/artifacts", headers=h)
        assert artifacts_resp.status_code == 200
        alt_art = next(
            a
            for a in artifacts_resp.json()
            if a["associated_id"] == alt_rep_id and a["artifact_type"] == "netcdf_dataset"
        )
        dl = client.get(
            f"/api/v1/experiments/{exp_id}/artifacts/{alt_art['artifact_id']}/download",
            headers=h,
        )
        assert dl.status_code == 200
        out_nc = tmp_path / "alt_subset.nc"
        out_nc.write_bytes(dl.content)
        with xr.open_dataset(out_nc) as alt_ds:
            assert alt_ds.sizes["time"] == 122
            months = {int(str(t)[5:7]) for t in alt_ds["time"].values}
            assert months == {6, 7, 8, 9}

    exp_routes.reset_orchestration_service()
