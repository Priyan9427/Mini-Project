"""
Genuine NOAA OISST v2.1 Real-Data Integration Tests (DEF-042 Hybrid Strategy).

Exercises the end-to-end ingestion, physics/mask fidelity, API execution, export,
observational study runner, and independent provenance replay paths against bounded
windows of the locally cached genuine NOAA OISST v2.1 archive (2021-2025) without
network downloads and without mutating production databases or historical artifacts.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import time
from typing import Dict

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.oceanx_engine.config.settings import (
    OceanXSettings,
    get_cache_dir,
    get_mask_path,
    settings,
)
from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from scripts import execute_real_observational_study as obs_study
from scripts import verify_real_provenance_replay as prov_replay


REPO_ROOT = Path(__file__).resolve().parents[2]
ALPHA_HEADERS = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}


def require_cached_noaa_archive(start_date: str, end_date: str) -> Path:
    """
    Explicitly verify that genuine NOAA OISST NetCDFs and official land-sea mask
    exist on disk for `[start_date, end_date]`. Never falls back to synthetic data.
    """
    mask_path = get_mask_path()
    if not mask_path.exists() or mask_path.stat().st_size == 0:
        pytest.skip(f"NOAA prerequisite missing: land-sea mask not found at '{mask_path}'.")

    cache_dir = get_cache_dir()
    if not cache_dir.exists():
        pytest.skip(f"NOAA prerequisite missing: cache directory '{cache_dir}' not found.")

    dates = pd.date_range(start=start_date, end=end_date, freq="D")
    missing = [
        f"oisst_bob_{d.strftime('%Y%m%d')}.nc"
        for d in dates
        if not (cache_dir / f"oisst_bob_{d.strftime('%Y%m%d')}.nc").exists()
        or (cache_dir / f"oisst_bob_{d.strftime('%Y%m%d')}.nc").stat().st_size == 0
    ]
    if missing:
        pytest.skip(
            f"NOAA prerequisite missing: {len(missing)}/{len(dates)} NetCDF files absent in '{cache_dir}' "
            f"(first missing: {missing[0]})."
        )
    return cache_dir


def _snapshot_protected_hashes() -> Dict[Path, str]:
    targets = [
        REPO_ROOT / "data" / "oceanx_experiments.db",
        REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc",
        REPO_ROOT / "data" / "cache" / "cache_manifest.json",
    ]
    return {
        p: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in targets
        if p.exists()
    }


@pytest.mark.integration
@pytest.mark.real_noaa
def test_real_noaa_assembly_temporal_variation_and_mask_fidelity():
    """Verify genuine cached NOAA OISST data exhibits real day-to-day physical variation and 1,517/83 masking."""
    start_date, end_date = "2021-01-01", "2022-03-31"
    cache_dir = require_cached_noaa_archive(start_date, end_date)

    ingestor = OISSTIngestor(config=OceanXSettings(cache_dir=cache_dir, allow_remote_downloads=False))
    ds = assemble_multi_year_dataset(
        start_date=start_date,
        end_date=end_date,
        ingestor=ingestor,
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=True,
        allow_download=False,
    )

    assert len(ds.time) == 455
    assert ds.attrs.get("is_synthetic") == 0
    assert "NOAA" in str(ds.attrs.get("data_source", ""))
    assert int(ds["geographic_ocean_mask"].sum()) == 1517
    assert int(ds["geographic_ocean_mask"].size) == 1600

    # Unlike create_synthetic_oisst_dataset (constant across days), genuine NOAA SST varies day-to-day
    sst_vals = ds["sst"].values
    valid_sst = sst_vals[np.isfinite(sst_vals)]
    assert float(valid_sst.min()) >= 20.0
    assert float(valid_sst.max()) <= 35.0

    spatial_dims = tuple(d for d in ds["sst"].dims if d != "time")
    daily_spatial_means = ds["sst"].mean(dim=spatial_dims, skipna=True).values
    assert len(daily_spatial_means) == 455
    assert float(np.std(daily_spatial_means)) > 0.30
    day_to_day_diffs = np.abs(np.diff(daily_spatial_means))
    assert float(np.max(day_to_day_diffs)) > 0.01
    assert np.count_nonzero(day_to_day_diffs > 0.0) == len(day_to_day_diffs)


@pytest.mark.integration
@pytest.mark.real_noaa
def test_real_noaa_api_full_lifecycle_exports_and_replay_parity(tmp_path: Path, monkeypatch):
    """Execute authenticated API lifecycle, exports, and replay against a bounded 455-day genuine NOAA window."""
    start_date, end_date = "2021-01-01", "2022-03-31"
    require_cached_noaa_archive(start_date, end_date)

    db_path = tmp_path / "real_noaa_api.db"
    art_dir = tmp_path / "real_noaa_api_art"
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    before_hashes = _snapshot_protected_hashes()

    orig_allow = settings.allow_remote_downloads
    settings.allow_remote_downloads = False
    exp_routes.reset_orchestration_service()
    try:
        with TestClient(create_app()) as client:
            resp = client.post(
                "/api/v1/experiments",
                headers=ALPHA_HEADERS,
                json={
                    "name": "DEF-042 Genuine NOAA Integration Window (2021-2022)",
                    "start_date": start_date,
                    "end_date": end_date,
                    "use_fast_synthetic": False,
                    "global_seed": 42,
                    "analysis_spec": {
                        "min_observations": 10,
                        "bootstrap_replications": 20,
                        "prot_threshold": 0.010,
                        "evaluate_seasonal_diagnostic": False,
                    },
                },
            )
            assert resp.status_code == 202, resp.text
            exp_id = resp.json()["experiment_id"]

            deadline = time.monotonic() + 120.0
            terminal = None
            while time.monotonic() < deadline:
                st = client.get(f"/api/v1/experiments/{exp_id}/status", headers=ALPHA_HEADERS)
                assert st.status_code == 200
                body = st.json()
                if body["is_terminal"]:
                    terminal = body
                    break
                time.sleep(0.2)

            assert terminal is not None
            assert terminal["status"] == "COMPLETED", terminal

            res = client.get(f"/api/v1/experiments/{exp_id}/results", headers=ALPHA_HEADERS).json()
            assert len(res["representations"]) == 5
            for rep_id in ("REP_0", "REP_1", "REP_2", "REP_3", "REP_4"):
                rep = res["representations"][rep_id]
                assert rep["status"] == "SUCCESS"
                assert rep["seasonal_amplitude"] is not None and rep["seasonal_amplitude"] > 0.5

            assert len(res["comparisons"]) == 4
            for comp in res["comparisons"].values():
                assert comp["status"] == "SUCCESS"
                assert comp["effective_se"] is not None
                assert comp["se_method"] in ("paired", "independent", "upper_bound")

            prov = client.get(f"/api/v1/experiments/{exp_id}/provenance", headers=ALPHA_HEADERS).json()
            assert prov["source_provenance"]["dataset_provider"] == "NOAA NCEI"
            assert "synthetic" not in prov["source_provenance"]["source_url"].lower()

            exp_json = client.get(f"/api/v1/experiments/{exp_id}/export?format=json", headers=ALPHA_HEADERS)
            assert exp_json.status_code == 200
            exp_csv = client.get(f"/api/v1/experiments/{exp_id}/export?format=csv", headers=ALPHA_HEADERS)
            assert exp_csv.status_code == 200 and "comparison_id" in exp_csv.text

            replay = client.post(f"/api/v1/experiments/{exp_id}/replay", headers=ALPHA_HEADERS)
            assert replay.status_code == 200
            replay_body = replay.json()
            assert replay_body["replay_status"] == "VERIFIED", replay_body
            assert replay_body["manifest_hash_verified"] is True
            assert replay_body["numerical_parity_verified"] is True
            assert replay_body["classification_parity_verified"] is True
            assert (replay_body["max_numerical_diff"] or 0.0) <= 1e-12
    finally:
        settings.allow_remote_downloads = orig_allow
        exp_routes.reset_orchestration_service()

    assert _snapshot_protected_hashes() == before_hashes


@pytest.mark.integration
@pytest.mark.real_noaa
def test_real_noaa_standalone_provenance_replay_without_synthetic_mock(tmp_path: Path, monkeypatch):
    """Run standalone verify_real_provenance_replay end-to-end on genuine NOAA observations."""
    start_date, end_date = "2021-01-01", "2022-03-31"
    cache_dir = require_cached_noaa_archive(start_date, end_date)

    orig_db_path = tmp_path / "real_replay_orig.db"
    orig_art_dir = tmp_path / "real_replay_orig_art"
    replay_db_path = tmp_path / "real_replay_copy.db"
    replay_art_dir = tmp_path / "real_replay_copy_art"
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(orig_db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(orig_art_dir))

    ingestor = OISSTIngestor(config=OceanXSettings(cache_dir=cache_dir, allow_remote_downloads=False))
    ds = assemble_multi_year_dataset(
        start_date=start_date,
        end_date=end_date,
        ingestor=ingestor,
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=True,
        allow_download=False,
    )
    ds.attrs["is_synthetic"] = 0
    ds.attrs["data_source"] = "NOAA High-Resolution Daily OISST v2.1 AVHRR-only"

    spec = AnalysisSpecification(
        min_observations=10,
        bootstrap_replications=20,
        prot_threshold=0.010,
        evaluate_seasonal_diagnostic=False,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_def042_real_noaa_replay",
        name="Real NOAA Standalone Replay",
        start_date=start_date,
        end_date=end_date,
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        analysis_spec=spec,
    )

    db = ExperimentDatabase(db_path=orig_db_path, artifact_dir=orig_art_dir)
    runner = ExperimentRunner(db=db, artifact_dir=orig_art_dir, global_seed=42, tenant_id="tenant_alpha")
    orig_result = runner.run_experiment(manifest=manifest, baseline_ds=ds, tenant_id="tenant_alpha")
    assert orig_result.summary.is_full_success is True
    assert orig_result.representations["REP_0"].hac_inference.amplitude > 0.5

    assert (
        prov_replay.replay_experiment(
            experiment_id="exp_def042_real_noaa_replay",
            tenant_id="tenant_alpha",
            orig_db_path=orig_db_path,
            orig_art_dir=orig_art_dir,
            replay_db_path=replay_db_path,
            replay_art_dir=replay_art_dir,
        )
        is True
    )


@pytest.mark.integration
@pytest.mark.real_noaa
def test_real_noaa_execute_observational_study_script_isolated_window(tmp_path: Path, monkeypatch):
    """Execute scripts/execute_real_observational_study.py on genuine 2024-2025 NOAA files into isolated storage."""
    start_date, end_date = "2024-01-01", "2025-03-31"
    cache_dir = require_cached_noaa_archive(start_date, end_date)
    before_hashes = _snapshot_protected_hashes()

    iso_db = tmp_path / "real_study_2024_2025.db"
    iso_art = tmp_path / "real_study_2024_2025_art"
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")

    result = obs_study.run_observational_study(
        start_date=start_date,
        end_date=end_date,
        tenant_id="tenant_alpha",
        experiment_id="exp_def042_real_study_2024_2025",
        bootstrap_reps=20,
        min_observations=10,
        db_path=iso_db,
        artifact_dir=iso_art,
        cache_dir=cache_dir,
    )

    assert result.summary.is_full_success is True
    assert len(result.representations) == 5
    assert result.representations["REP_0"].hac_inference.amplitude > 0.5
    assert result.rsi is not None and 0.0 <= result.rsi.rsi_final <= 1.0
    assert iso_db.exists()
    assert _snapshot_protected_hashes() == before_hashes
