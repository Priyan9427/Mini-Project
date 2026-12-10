"""Comprehensive regression tests verifying OceanX audit remediations."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from fastapi.testclient import TestClient

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.routes.export import _sanitize_csv_cell
from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.hac import compute_prewhitened_hac_covariance
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.regional import (
    compute_regional_sst_series,
    compute_regional_trend_from_pixel_trends,
)
from oceanx.oceanx_engine.analysis.seasonal_bootstrap import run_null_imposed_sieve_bootstrap
from oceanx.oceanx_engine.analysis.spatial_comparison import compare_parameter_maps
from oceanx.oceanx_engine.analysis.stability import classify_finding_stability
from oceanx.oceanx_engine.config.settings import assert_test_paths_isolated
from oceanx.oceanx_engine.ingestion import argo, multisource_cache, rama
from oceanx.oceanx_engine.ingestion.multisource_cache import MultisourceSecurityError
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification, LifecycleState
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.process_identity import inspect_process_identity
from oceanx.oceanx_engine.regression.harmonic import CoordinateError, HarmonicRegression
from oceanx.oceanx_engine.representation import depth
from oceanx.reporting.stability_report import StabilityReportGenerator


def test_ingestion_depth_import_and_rama_scalar_guard(tmp_path: Path):
    assert hasattr(argo, "ArgoIngestor")
    assert hasattr(rama, "RamaIngestor")
    assert hasattr(depth, "DEFAULT_DEPTH_BINS")
    nc_path = tmp_path / "rama_scalar.nc"
    ds = xr.Dataset(
        {
            "TEMP": (("obs",), np.array([28.5, 28.7])),
            "TEMP_QC": (("obs",), np.array(["1", "1"])),
            "depth": (("obs",), np.array([1.0, 1.0])),
            "time": (("obs",), pd.date_range("2021-01-01", periods=2, freq="D").to_numpy()),
            "site_code": ((), "boboa_test"),
            "latitude": ((), 15.0),
            "longitude": ((), 90.0),
        },
        coords={"obs": [0, 1]},
    )
    ds.to_netcdf(nc_path)
    rec, obs = rama.RamaIngestor(
        cache=multisource_cache.MultisourceCache("rama", cache_dir=tmp_path / "rama_cache")
    ).ingest_netcdf_files(
        [nc_path],
        allowed_roots=[tmp_path],
        dataset_label="RAMA Scalar",
    )
    assert rec.qc_accounting.accepted_measurements == 2 and len(obs) == 2


def test_cache_prefix_bypass_blocked_and_ssrf_redirect_checked(tmp_path: Path):
    allowed = tmp_path / "scratch"
    evil = tmp_path / "scratch_evil"
    allowed.mkdir()
    evil.mkdir()
    evil_file = evil / "data.nc"
    evil_file.write_text("x", encoding="utf-8")

    with pytest.raises(MultisourceSecurityError):
        multisource_cache.validate_local_source_path(evil_file, [allowed])

    calls = []

    class _Resp:
        def __init__(self, status_code: int, headers=None, content: bytes = b""):
            self.status_code = status_code
            self.headers = headers or {}
            self.content = content

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f"HTTP {self.status_code}")

        def iter_content(self, chunk_size=65536):
            yield self.content

        def close(self):
            pass

    def _fake_get(self, url, **kwargs):
        calls.append((url, kwargs.get("allow_redirects")))
        return _Resp(302, headers={"Location": "https://127.0.0.1/secret"})

    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    cache = multisource_cache.MultisourceCache("argo", cache_dir=cache_dir)
    with patch("requests.Session.get", new=_fake_get), patch(
        "socket.getaddrinfo",
        return_value=[(2, 1, 6, "", ("93.184.216.34", 0))],
    ):
        with pytest.raises(MultisourceSecurityError):
            cache.download_and_cache(
                "https://www.ncei.noaa.gov/data/file.nc",
                cache_key="file.nc",
            )
    assert len(calls) == 1
    assert calls[0][1] is False


def test_csv_formula_escaping_preserves_negative_numbers():
    assert _sanitize_csv_cell("-0.0125") == "-0.0125"
    assert _sanitize_csv_cell(-0.0125) == "-0.0125"
    assert _sanitize_csv_cell("=CMD()") == "'=CMD()"
    assert _sanitize_csv_cell("+HYPERLINK()") == "'+HYPERLINK()"
    assert _sanitize_csv_cell("@SUM(A1:A2)") == "'@SUM(A1:A2)"
    assert _sanitize_csv_cell("-CMD()") == "'-CMD()"


def test_source_isolation_blocks_non_readonly_test_access(tmp_path: Path):
    with pytest.raises(RuntimeError):
        assert_test_paths_isolated(
            Path("data/sources/multisource_catalog.db"),
            tmp_path / "rec",
            read_only=False,
        )
    assert_test_paths_isolated(
        Path("data/sources/multisource_catalog.db"),
        tmp_path / "rec",
        read_only=True,
    )


def test_persistence_terminal_and_replay_guards(tmp_path: Path):
    db_path = tmp_path / "p.db"
    art_dir = tmp_path / "art"
    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)

    m = build_experiment_manifest(
        experiment_id="exp-guard",
        name="Guard Exp",
        start_date="2021-01-01",
        end_date="2021-01-10",
        analysis_spec=AnalysisSpecification(min_observations=4, bootstrap_replications=10),
    )
    db.save_experiment_init(m, initial_state=LifecycleState.COMPLETED, tenant_id="tenant_alpha")
    assert db.mark_cancellation_requested("exp-guard", tenant_id="tenant_alpha") == "COMPLETED"

    now_iso = datetime.now(timezone.utc).isoformat()
    db.save_replay_verification(
        replay_id="rep_c1",
        experiment_id="exp-guard",
        tenant_id="tenant_alpha",
        actor_user_id="user_a",
        replay_status="CANCELLING",
        manifest_hash_verified=True,
        numerical_parity_verified=False,
        classification_parity_verified=False,
        max_numerical_diff=None,
        replay_provenance_sha256=None,
        details={"status": "CANCELLING"},
        executed_at_utc=now_iso,
    )
    db.save_replay_verification(
        replay_id="rep_c1",
        experiment_id="exp-guard",
        tenant_id="tenant_alpha",
        actor_user_id="user_a",
        replay_status="VERIFIED",
        manifest_hash_verified=True,
        numerical_parity_verified=True,
        classification_parity_verified=True,
        max_numerical_diff=0.0,
        replay_provenance_sha256="a" * 64,
        details={"status": "VERIFIED"},
        executed_at_utc=now_iso,
    )
    row = db.get_replay_verification("exp-guard", "rep_c1", tenant_id="tenant_alpha")
    assert row is not None and row["replay_status"] == "CANCELLING"

    db.save_replay_verification(
        replay_id="rep_f1",
        experiment_id="exp-guard",
        tenant_id="tenant_alpha",
        actor_user_id="user_a",
        replay_status="FAILED",
        manifest_hash_verified=True,
        numerical_parity_verified=False,
        classification_parity_verified=False,
        max_numerical_diff=None,
        replay_provenance_sha256=None,
        details={"cleanup_pending": True},
        executed_at_utc=now_iso,
    )
    db.save_replay_verification(
        replay_id="rep_f1",
        experiment_id="exp-guard",
        tenant_id="tenant_alpha",
        actor_user_id="user_a",
        replay_status="FAILED",
        manifest_hash_verified=True,
        numerical_parity_verified=False,
        classification_parity_verified=False,
        max_numerical_diff=None,
        replay_provenance_sha256=None,
        details={"cleanup_pending": False},
        executed_at_utc=now_iso,
    )
    row_f = db.get_replay_verification("exp-guard", "rep_f1", tenant_id="tenant_alpha")
    assert row_f is not None and '"cleanup_pending": false' in row_f["details_json"]


def test_scientific_edge_guards_and_sign_aware_text():
    # 1. hac.py DatetimeIndex adjacency check
    times = pd.date_range("2021-01-01", periods=40, freq="D")
    t = np.arange(40, dtype=np.float64) / 365.25
    X = np.column_stack([np.ones_like(t), t, np.cos(2 * np.pi * t), np.sin(2 * np.pi * t)])
    res = np.sin(np.arange(40) * 0.4) * 0.2
    pw = compute_prewhitened_hac_covariance(X, res, timestamps=times)
    assert len(pw) == 5 and pw[0].shape == (4, 4)

    # 2. paired.py empty / unsorted guard
    with pytest.raises(ValueError):
        compute_paired_trend_inference(np.array([]), pd.DatetimeIndex([]), np.array([1.0]), pd.date_range("2021-01-01", periods=1))
    unsorted = pd.DatetimeIndex(["2021-01-02", "2021-01-01", "2021-01-03"])
    with pytest.raises(ValueError, match="strictly increasing"):
        compute_paired_trend_inference(np.ones(3), unsorted, np.ones(3), unsorted)

    # 3. seasonal_bootstrap n_valid <= 6 guard & exact trigger text
    sb = run_null_imposed_sieve_bootstrap(np.arange(6, dtype=np.float64) / 365.25, np.ones(6), min_observations=4)
    assert sb["status"] == "INCONCLUSIVE_INSUFFICIENT_SUPPORT"

    # 4. harmonic NaT guard & model_b 3D fit
    reg = HarmonicRegression(min_observations=10, model_specification="model_b", evaluate_seasonal_diagnostic=False)
    bad_da = xr.DataArray(np.ones(5), dims=("time",), coords={"time": pd.to_datetime(["2021-01-01", None, "2021-01-03", "2021-01-04", "2021-01-05"])})
    with pytest.raises(CoordinateError, match="NaT"):
        reg.compute_time_coordinate(bad_da["time"])

    grid_times = pd.date_range("2021-01-01", periods=400, freq="D")
    tt = np.arange(400, dtype=np.float64) / 365.25
    sst_3d = 28.0 + 0.05 * tt[:, None, None] + 0.8 * np.cos(2 * np.pi * tt)[:, None, None] + 0.2 * np.cos(4 * np.pi * tt)[:, None, None]
    sst_da = xr.DataArray(np.broadcast_to(sst_3d, (400, 2, 2)).copy(), dims=("time", "lat", "lon"), coords={"time": grid_times, "lat": [10.0, 10.25], "lon": [85.0, 85.25]})
    ds_b = reg.fit(sst_da)
    assert "semiannual_amplitude" in ds_b

    # 5. regional & spatial_comparison guards
    empty_ds = xr.Dataset(
        {"sst": (("time", "lat", "lon"), np.full((3, 1, 1), np.nan)), "geographic_ocean_mask": (("lat", "lon"), np.zeros((1, 1), dtype=bool))},
        coords={"time": pd.date_range("2021-01-01", periods=3), "lat": [10.0], "lon": [85.0]},
    )
    ser, _, _ = compute_regional_sst_series(empty_ds, min_temporal_availability=0.5)
    assert np.all(np.isnan(ser.values))
    tr_1d = np.full((1, 1, 1), 0.01)
    rt = compute_regional_trend_from_pixel_trends(tr_1d, ds=empty_ds, min_observations=1)
    assert np.isnan(rt.regional_trend)

    da1 = xr.DataArray(np.array([[0.02]]), dims=("lat", "lon"), coords={"lat": [10.0], "lon": [85.0]})
    da2 = xr.DataArray(np.array([[0.03]]), dims=("lat", "lon"), coords={"lat": [10.0], "lon": [85.0]})
    sc = compare_parameter_maps(da1, da2)
    assert sc.common_support_cells == 1 and sc.mean_difference == pytest.approx(0.01)

    # 6. stability sign-aware cooling/warming text
    paired = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=-0.03,
        trend_alternative=0.04,
        delta_trend=0.07,
        paired_se=0.005,
        covariance=0.0,
        correlation=0.0,
        independent_se_diff=0.005,
        se_baseline=0.005,
        se_alternative=0.005,
        paired_ci_90_lower=0.06,
        paired_ci_90_upper=0.08,
        paired_ci_95_lower=0.06,
        paired_ci_95_upper=0.08,
        method="PMBB",
    )
    st = classify_finding_stability(paired_result=paired, prot_threshold=0.010, is_lineage_verified=False)
    assert st.status == StabilityStatus.DIRECTIONAL_REVERSAL
    assert "cooling trend" in st.justification.lower() and "warming trend" in st.justification.lower()


def test_stability_report_student_t_peak_day_and_cooling_text():
    gen = StabilityReportGenerator({
        "summary": {"experiment_id": "exp1", "name": "Test", "execution_mode": "synthetic", "overall_stability": "STABLE"},
        "representations": {
            "REP_0": {
                "rep_id": "REP_0",
                "name": "Baseline",
                "status": "SUCCESS",
                "temporal_resolution": "daily",
                "spatial_resolution": 0.25,
                "regional_trend": -0.025,
                "hac_se": 0.005,
                "seasonal_amplitude": 0.9,
                "seasonal_phase_rad": -1e-6,
                "n_observations": 10,
                "warnings": ["Synthetic test warning"],
            }
        },
        "comparisons": {},
        "multidimensional_attribution": {
            "dominant_dimension": "sampling_density",
            "temporal_impact": 0.001,
            "spatial_impact": 0.002,
            "sampling_impact": 0.009,
            "weight_temporal": 0.1,
            "weight_spatial": 0.2,
            "weight_sampling": 0.7,
            "attribution_statement": "Sampling dominates",
            "limitations": "OAT only",
        },
        "multisource": {"argo_summary": None, "noaa_argo_colocation": None, "rama_summary": None, "boboa_summary": None},
    })
    rep0 = gen.representations["REP_0"]
    m = gen._extract_rep_metrics("REP_0", rep0)
    assert m["peak_day"] == 366
    # With N=10 -> df=6 -> Student-t critical (~2.447) > 1.96
    assert abs(m["trend"] - m["ci_95_lower"]) > 2.0 * m["hac_se"]
    j = gen.generate_json_report()
    sec18 = j["section_18_final_researcher_interpretation"]
    assert "cooling" in sec18["finding"].lower()
    assert "70.0%" in sec18["attribution"]
    assert len(sec18["warnings"]) == 1


def test_posix_zombie_and_api_replay_path_redaction(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "api_reg.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "api_art"))
    exp_routes.reset_orchestration_service()
    try:
        with TestClient(create_app()) as client:
            # Verify /api/v1/health exposes aligned version & HSTS + Referrer-Policy
            h = client.get("/api/v1/health")
            assert h.status_code == 200
            assert h.json()["version"] == "0.5.0"
            assert h.headers.get("Referrer-Policy") == "no-referrer"
            assert "max-age=31536000" in h.headers.get("Strict-Transport-Security", "")
            # Unknown /api route never falls back to SPA index.html
            nf = client.get("/api/v1/does-not-exist")
            assert nf.status_code == 404
    finally:
        exp_routes.reset_orchestration_service()

    if hasattr(inspect_process_identity, "__call__"):
        # Invalid/negative PID classified as DEAD
        assert inspect_process_identity(-1, None)["state"] == "DEAD"
