"""
Isolated P0 Critical Integrity Remediation regression tests (F4C-007, F4C-009, F4C-010, F4C-011).

All database, cache, NetCDF, and auth state is strictly isolated to pytest `tmp_path`
and monkeypatched environment variables; protected production databases and archives
are never accessed or mutated.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr
from fastapi.testclient import TestClient

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.routes import sources as src_routes
from oceanx.api.security.auth import initialize_auth_registry
from oceanx.api.services.multisource_service import MultisourceService, NOAA_BASELINE_ID
from oceanx.oceanx_engine.config.settings import StudyPeriod
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthRange,
    DepthScope,
    ObservationGeometry,
    PointProfileObservation,
    QCAccounting,
    SourceDatasetRecord,
    SourceProvenanceRecord,
    SourceStationSummary,
    SourceSystem,
    SourceVariableSpec,
    SpatialExtentSummary,
    TemporalExtentSummary,
    VerticalLevelSummary,
)
from oceanx.oceanx_engine.ingestion.validation import validate_temporal_subset
from oceanx.oceanx_engine.preprocessing.temporal import (
    aggregate_temporal_resolution,
    extract_temporal_subset,
)
from oceanx.reporting.stability_report import StabilityReportGenerator


# ---------------------------------------------------------------------------
# Helpers (synthetic isolated fixtures only)
# ---------------------------------------------------------------------------

def _minimal_experiment_pkg(exp_id: str = "exp_iso_1") -> dict:
    return {
        "experiment": {
            "experiment_id": exp_id,
            "summary": {
                "experiment_id": exp_id,
                "name": "Isolated P0 Test Run",
                "status": "COMPLETED",
                "is_full_success": True,
                "is_partial_scientific_failure": False,
                "created_at_utc": "2026-11-28T00:00:00Z",
                "manifest_hash": "a" * 64,
                "global_seed": 42,
            },
            "config": {
                "start_date": "2021-01-01",
                "end_date": "2021-12-31",
                "lat_min": 5.0,
                "lat_max": 15.0,
                "lon_min": 80.0,
                "lon_max": 90.0,
                "prot_threshold": 0.01,
                "bootstrap_replications": 50,
            },
            "representations": {
                "REP_0": {
                    "rep_id": "REP_0",
                    "name": "Baseline Daily",
                    "hac_inference": {
                        "n_observations": 365,
                        "trend": 0.05,
                        "hac_se": 0.01,
                        "p_value": 0.002,
                        "amplitude": 0.7,
                        "phase": 2.4,
                        "rmse": 0.4,
                        "r_squared": 0.5,
                    },
                },
                "REP_1": {
                    "rep_id": "REP_1",
                    "name": "Weekly Mean",
                    "hac_inference": {"n_observations": 53, "trend": 0.051, "hac_se": 0.02},
                },
            },
            "comparisons": {
                "REP_0_vs_REP_1": {
                    "comparison_id": "REP_0_vs_REP_1",
                    "baseline_id": "REP_0",
                    "alternative_id": "REP_1",
                    "delta_trend": 0.001,
                    "se_method": "independent",
                    "effective_se": 0.025,
                    "tost_p_value": 0.12,
                    "stability_classification": {
                        "status": "INCONCLUSIVE",
                        "delta_trend": 0.001,
                        "tost_p_value": 0.12,
                        "prot_threshold": 0.01,
                        "paired_ci_90": [-0.04, 0.042],
                    },
                }
            },
            "rsi": {"rsi_final": 0.5, "qualitative_category": "Provisional"},
        },
        "provenance": {"specification_hash": "a" * 64, "random_seed": 42},
    }


def _submit_and_wait_synthetic(client: TestClient, headers: dict, name: str) -> str:
    import time

    resp = client.post(
        "/api/v1/experiments",
        headers=headers,
        json={
            "name": name,
            "start_date": "2024-01-01",
            "end_date": "2024-06-30",
            "use_fast_synthetic": True,
            "analysis_spec": {"min_observations": 4, "bootstrap_replications": 10},
            "global_seed": 42,
        },
    )
    assert resp.status_code == 202, resp.text
    exp_id = resp.json()["experiment_id"]
    deadline = time.perf_counter() + 180.0
    while time.perf_counter() < deadline:
        st = client.get(f"/api/v1/experiments/{exp_id}/status", headers=headers)
        assert st.status_code == 200
        body = st.json()
        if body["is_terminal"]:
            assert body["status"] == "COMPLETED", body
            return exp_id
        time.sleep(0.05)
    raise AssertionError(f"Synthetic experiment {exp_id} did not finish within 180s")


def _write_synthetic_noaa_nc(nc_path: Path, *, sst_value: float = 28.0) -> None:
    nc_path.parent.mkdir(parents=True, exist_ok=True)
    times = pd.to_datetime(["2024-01-05T12:00:00"])
    lats = np.array([10.125], dtype=np.float32)
    lons = np.array([85.125], dtype=np.float32)
    sst = np.array([[[sst_value]]], dtype=np.float32)
    ds = xr.Dataset(
        data_vars={"sst": (("time", "lat", "lon"), sst)},
        coords={"time": times, "lat": lats, "lon": lons},
    )
    ds.to_netcdf(nc_path, engine="netcdf4")


# ---------------------------------------------------------------------------
# P0-A: No Hardcoded Frontend Credentials + Fail-Closed Auth
# ---------------------------------------------------------------------------

def test_p0a_no_hardcoded_alpha_credentials_in_frontend_sources():
    """Verify P0-A removed key-tenant-alpha and tenant_alpha auto-login from frontend source and E2E config."""
    repo_root = Path(__file__).resolve().parents[1]
    main_tsx = (repo_root / "frontend" / "src" / "main.tsx").read_text(encoding="utf-8")
    assert "key-tenant-alpha" not in main_tsx
    assert "tenant_alpha" not in main_tsx
    assert "setAuthCredentials" not in main_tsx

    pw_cfg = (repo_root / "frontend" / "playwright.config.ts").read_text(encoding="utf-8")
    pw_spec = (repo_root / "frontend" / "e2e" / "oceanx.spec.ts").read_text(encoding="utf-8")
    assert "key-tenant-alpha" not in pw_cfg
    assert "key-tenant-alpha" not in pw_spec


def test_p0a_backend_auth_remains_fail_closed(tmp_path: Path, monkeypatch):
    """Verify API rejects unauthenticated access with 401 and refuses startup without keys when dev mode is off."""
    prev_dev = os.environ.get("OCEANX_DEV_MODE")
    prev_keys = os.environ.get("OCEANX_API_KEYS")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    monkeypatch.delenv("OCEANX_API_KEYS", raising=False)
    try:
        with pytest.raises(RuntimeError, match="OCEANX_API_KEYS"):
            initialize_auth_registry()

        monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "auth_check.db"))
        monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "artifacts"))
        monkeypatch.setenv("OCEANX_DATA_DIR", str(tmp_path / "data"))
        monkeypatch.setenv("OCEANX_CACHE_DIR", str(tmp_path / "cache"))
        monkeypatch.setenv("OCEANX_API_KEYS", "ephem-researcher-key:tenant_alpha:researcher,ephem-auditor-key:tenant_alpha:auditor")
        exp_routes.reset_orchestration_service()
        src_routes._shared_multisource_service = None

        with TestClient(create_app()) as client:
            assert client.get("/api/v1/experiments").status_code == 401
            assert client.post("/api/v1/experiments", json={}).status_code == 401
            assert client.get("/api/v1/sources/datasets").status_code == 401
            assert client.get("/api/v1/experiments", headers={"X-API-Key": "key-tenant-alpha"}).status_code == 401
            assert client.get("/api/v1/experiments", headers={"X-API-Key": "ephem-researcher-key"}).status_code == 200
            assert client.post(
                "/api/v1/experiments",
                headers={"X-API-Key": "ephem-auditor-key"},
                json={},
            ).status_code == 403
    finally:
        exp_routes.reset_orchestration_service()
        src_routes._shared_multisource_service = None
        if prev_dev is not None:
            os.environ["OCEANX_DEV_MODE"] = prev_dev
        else:
            os.environ.pop("OCEANX_DEV_MODE", None)
        if prev_keys is not None:
            os.environ["OCEANX_API_KEYS"] = prev_keys
        else:
            os.environ.pop("OCEANX_API_KEYS", None)
        initialize_auth_registry()


# ---------------------------------------------------------------------------
# P0-B: Strictly Evidence-Driven Replay Status (JSON, Markdown, Live API)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "replay_record,expected_status,expected_verified",
    [
        (None, "NOT_RUN", False),
        (
            {
                "replay_id": "rep_pass_1",
                "experiment_id": "exp_iso_1",
                "replay_status": "VERIFIED",
                "manifest_hash_verified": 1,
                "numerical_parity_verified": 1,
                "classification_parity_verified": 1,
                "max_numerical_diff": 3.12e-15,
                "replay_provenance_sha256": "c" * 64,
                "executed_at_utc": "2026-11-28T10:00:00Z",
                "details_json": json.dumps({"tolerance": 1e-12, "mismatches": []}),
            },
            "PASSED",
            True,
        ),
        (
            {
                "replay_id": "rep_fail_1",
                "experiment_id": "exp_iso_1",
                "replay_status": "NUMERICAL_MISMATCH",
                "manifest_hash_verified": 1,
                "numerical_parity_verified": 0,
                "classification_parity_verified": 1,
                "max_numerical_diff": 3.717272e-05,
                "executed_at_utc": "2026-11-28T11:00:00Z",
                "details_json": json.dumps({
                    "mismatches": ["[REP_1] Trend difference 3.717272e-05 exceeded 1e-12"],
                    "error_message": "AssertionError on REP_1",
                }),
            },
            "FAILED",
            False,
        ),
        (
            {
                "replay_id": "rep_run_1",
                "experiment_id": "exp_iso_1",
                "replay_status": "RUNNING",
                "manifest_hash_verified": 1,
                "numerical_parity_verified": 0,
                "classification_parity_verified": 0,
                "max_numerical_diff": None,
                "executed_at_utc": "2026-11-28T12:00:00Z",
                "details_json": json.dumps({"stage": "WORKER_RUNNING"}),
            },
            "RUNNING",
            False,
        ),
        (
            {
                "replay_id": "rep_corrupt_1",
                "experiment_id": "exp_iso_1",
                "replay_status": "VERIFIED",
                "manifest_hash_verified": 1,
                "numerical_parity_verified": 1,
                "classification_parity_verified": 1,
                "max_numerical_diff": 0.0,
                "executed_at_utc": "2026-11-28T12:30:00Z",
                "details_json": "{corrupt-json",
            },
            "ERROR",
            False,
        ),
        (
            {
                "replay_id": "rep_weird_1",
                "experiment_id": "exp_iso_1",
                "replay_status": "UNRECOGNIZED_STATE",
                "executed_at_utc": "2026-11-28T12:45:00Z",
                "details_json": "{}",
            },
            "UNKNOWN",
            False,
        ),
    ],
)
def test_p0b_replay_status_strictly_reflects_persisted_evidence(
    replay_record, expected_status: str, expected_verified: bool
):
    """Verify Section 16 & Section 18 strictly reflect persisted replay status and never default to PASSED."""
    pkg = _minimal_experiment_pkg()
    ms_ctx = {"catalog_checked": True, "replay_status": replay_record}
    gen = StabilityReportGenerator(pkg, multisource_data=ms_ctx)
    rep = gen.generate_json_report()
    md = gen.generate_markdown_report()

    sec16 = rep["section_16_replay_verification_status"]
    sec18 = rep["section_18_final_researcher_interpretation"]

    assert sec16["status"] == expected_status
    assert sec16["verified"] is expected_verified
    assert expected_status in sec18["reproducibility"] or (
        expected_status == "NOT_RUN" and "NOT RUN" in sec18["reproducibility"]
    )

    if expected_status == "NOT_RUN":
        assert sec16["numerical_discrepancy"] is None
        assert sec16["replay_id"] is None
        assert "PASSED" not in md
        assert "Authoritative Deterministic Replay Confirmed" not in md
    elif expected_status == "PASSED":
        assert sec16["numerical_discrepancy"] == pytest.approx(3.12e-15)
        assert sec16["replay_id"] == "rep_pass_1"
        assert "3.120e-15" in md
    elif expected_status == "FAILED":
        assert sec16["numerical_discrepancy"] == pytest.approx(3.717272e-05)
        assert sec16["raw_replay_status"] == "NUMERICAL_MISMATCH"
        assert "REP_1" in (sec16["failure_details"] or "")
        assert "FAILED" in md
        assert "3.717e-05" in md


def test_p0b_api_report_and_export_reflect_db_replay_rows_in_isolation(tmp_path: Path, monkeypatch):
    """Verify GET /report and GET /export reflect 0 rows -> NOT_RUN and NUMERICAL_MISMATCH -> FAILED."""
    db_path = tmp_path / "exp.db"
    art_dir = tmp_path / "artifacts"
    data_dir = tmp_path / "data"
    cache_dir = tmp_path / "cache"
    data_dir.mkdir(parents=True)
    cache_dir.mkdir(parents=True)

    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    monkeypatch.setenv("OCEANX_DATA_DIR", str(data_dir))
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OCEANX_API_KEYS", "test-alpha-key:tenant_alpha:researcher")
    exp_routes.reset_orchestration_service()
    src_routes._shared_multisource_service = None

    headers = {"X-API-Key": "test-alpha-key"}
    try:
        with TestClient(create_app()) as client:
            svc = exp_routes.get_orchestration_service()
            exp_id = _submit_and_wait_synthetic(client, headers, "Isolated API P0-B Report Run")

            # Case 1: 0 replay rows -> NOT_RUN
            r1 = client.get(f"/api/v1/experiments/{exp_id}/report", headers=headers)
            assert r1.status_code == 200
            j1 = r1.json()["json_report"]
            assert j1["section_16_replay_verification_status"]["status"] == "NOT_RUN"
            assert j1["section_16_replay_verification_status"]["numerical_discrepancy"] is None
            assert "PASSED" not in r1.json()["markdown"]

            e1 = client.get(f"/api/v1/experiments/{exp_id}/export?format=markdown", headers=headers)
            assert e1.status_code == 200
            assert "NOT_RUN" in e1.text
            assert "Authoritative Deterministic Replay Confirmed" not in e1.text

            # Case 2: Persist NUMERICAL_MISMATCH -> FAILED with actual diff preserved
            svc.db.save_replay_verification(
                replay_id="rep_mismatch_iso",
                experiment_id=exp_id,
                tenant_id="tenant_alpha",
                actor_user_id="tester",
                replay_status="NUMERICAL_MISMATCH",
                manifest_hash_verified=True,
                numerical_parity_verified=False,
                classification_parity_verified=True,
                max_numerical_diff=4.5e-5,
                replay_provenance_sha256="d" * 64,
                details={"mismatches": ["[REP_1] Drift 4.5e-05"]},
                executed_at_utc="2026-11-28T13:00:00Z",
            )
            r2 = client.get(f"/api/v1/experiments/{exp_id}/report", headers=headers)
            assert r2.status_code == 200
            j2 = r2.json()["json_report"]
            sec16 = j2["section_16_replay_verification_status"]
            assert sec16["status"] == "FAILED"
            assert sec16["replay_id"] == "rep_mismatch_iso"
            assert sec16["numerical_discrepancy"] == pytest.approx(4.5e-5)
            assert "REP_1" in (sec16["failure_details"] or "")
            assert "4.500e-05" in r2.json()["markdown"]
    finally:
        exp_routes.reset_orchestration_service()
        src_routes._shared_multisource_service = None


# ---------------------------------------------------------------------------
# P0-C: Multisource Cache Routing, Live/Missing Colocation & BOBOA Mapping
# ---------------------------------------------------------------------------

def _seed_multisource_catalog(data_dir: Path, tenant_id: str) -> Path:
    ms = MultisourceService(data_dir=data_dir)
    temp_var = SourceVariableSpec(name="temp", canonical_quantity="temperature", units="degree_Celsius", is_adjusted=True)
    sst_var = SourceVariableSpec(name="sst", canonical_quantity="temperature", units="degree_Celsius")

    noaa_rec = SourceDatasetRecord(
        source_dataset_id=NOAA_BASELINE_ID,
        source_system=SourceSystem.NOAA_OISST,
        dataset_label="NOAA Baseline",
        observation_geometry=ObservationGeometry.GRIDDED_2D,
        primary_variable=sst_var,
        variables=[sst_var],
        depth_range=DepthRange(
            min_depth_m=0.2,
            max_depth_m=0.2,
            depth_scope=DepthScope.SATELLITE_SURFACE,
            depth_derivation_method="oisst",
        ),
        spatial_extent=SpatialExtentSummary(lat_min=5.0, lat_max=15.0, lon_min=80.0, lon_max=90.0, inside_requested_domain_count=1),
        temporal_extent=TemporalExtentSummary(start_utc="2024-01-01T00:00:00Z", end_utc="2024-01-31T23:59:59Z", unique_dates=31),
        qc_accounting=QCAccounting(
            total_raw_measurements=31,
            accepted_measurements=31,
            rejected_qc_measurements=0,
            rejected_missing_or_nan=0,
            valid_fraction=1.0,
            adjusted_measurement_count=31,
            raw_fallback_measurement_count=0,
        ),
        provenance=SourceProvenanceRecord(
            source_system=SourceSystem.NOAA_OISST,
            provider="NOAA NCEI",
            dataset_name="NOAA OISST v2.1",
            combined_sha256="e" * 64,
        ),
    )
    ms.store.save_source_dataset(noaa_rec, observations=[], tenant_id=tenant_id)

    argo_rec = SourceDatasetRecord(
        source_dataset_id="argo_iso_full",
        source_system=SourceSystem.ARGO,
        dataset_label="ARGO BoB Full Isolated",
        observation_geometry=ObservationGeometry.LAGRANGIAN_PROFILE,
        primary_variable=temp_var,
        variables=[temp_var],
        depth_range=DepthRange(
            min_depth_m=2.0,
            max_depth_m=1500.0,
            depth_scope=DepthScope.DEPTH_RESOLVED,
            depth_derivation_method="pressure_to_depth",
        ),
        spatial_extent=SpatialExtentSummary(lat_min=5.0, lat_max=15.0, lon_min=80.0, lon_max=90.0, inside_requested_domain_count=1),
        temporal_extent=TemporalExtentSummary(start_utc="2024-01-01T00:00:00Z", end_utc="2024-01-31T23:59:59Z", unique_dates=1),
        qc_accounting=QCAccounting(
            total_raw_measurements=15,
            accepted_measurements=12,
            rejected_qc_measurements=2,
            rejected_missing_or_nan=1,
            valid_fraction=0.8,
            adjusted_measurement_count=12,
            raw_fallback_measurement_count=0,
        ),
        platform_or_station_count=2,
        vertical_bins=[
            VerticalLevelSummary(
                bin_id="BIN_0_5",
                label="Near-Surface (0-5 m)",
                min_depth_m=0.0,
                max_depth_m=5.0,
                measurement_count=2,
                valid_measurement_count=2,
                unique_profiles_or_stations=2,
                mean_value=28.5,
                min_value=28.3,
                max_value=28.7,
                std_value=0.2,
                units="degree_Celsius",
            )
        ],
        provenance=SourceProvenanceRecord(
            source_system=SourceSystem.ARGO,
            provider="Ifremer ERDDAP",
            dataset_name="ARGO Core",
            combined_sha256="f" * 64,
        ),
    )
    argo_obs = [
        PointProfileObservation(
            observation_id="obs_1",
            source_system=SourceSystem.ARGO,
            platform_or_station_id="2909999",
            cycle_number=1,
            timestamp_utc="2024-01-05T06:00:00Z",
            latitude=10.125,
            longitude=85.125,
            pressure_dbar=2.5,
            depth_m=2.5,
            depth_method="pressure_to_depth",
            variable_name="temp",
            value=28.5,
            units="degree_Celsius",
            qc_flag="1",
            is_adjusted=True,
        )
    ]
    ms.store.save_source_dataset(argo_rec, observations=argo_obs, tenant_id=tenant_id)

    boboa_rec = SourceDatasetRecord(
        source_dataset_id="rama_boboa_iso",
        source_system=SourceSystem.RAMA,
        dataset_label="PMEL BOBOA Isolated",
        observation_geometry=ObservationGeometry.FIXED_MOORING,
        primary_variable=temp_var,
        variables=[temp_var],
        depth_range=DepthRange(
            min_depth_m=1.0,
            max_depth_m=1.0,
            depth_scope=DepthScope.NEAR_SURFACE,
            depth_derivation_method="sensor_nominal_depth",
        ),
        spatial_extent=SpatialExtentSummary(lat_min=15.0, lat_max=15.0, lon_min=90.0, lon_max=90.0, inside_requested_domain_count=3),
        temporal_extent=TemporalExtentSummary(start_utc="2021-01-01T00:00:00Z", end_utc="2021-01-10T00:00:00Z", unique_dates=1),
        qc_accounting=QCAccounting(
            total_raw_measurements=45,
            accepted_measurements=3,
            rejected_qc_measurements=0,
            rejected_missing_or_nan=42,
            valid_fraction=3 / 45.0,
            adjusted_measurement_count=0,
            raw_fallback_measurement_count=3,
        ),
        station_summaries=[
            SourceStationSummary(
                platform_or_station_id="BOBOA",
                wmo_platform_code="23099",
                source_system=SourceSystem.RAMA,
                latitude=15.0,
                longitude=90.0,
                in_requested_bbox=True,
                available_depths_m=[1.0],
                total_measurements=45,
                valid_measurements=3,
                start_utc="2021-01-01T00:00:00Z",
                end_utc="2021-01-10T00:00:00Z",
            )
        ],
        provenance=SourceProvenanceRecord(
            source_system=SourceSystem.RAMA,
            provider="NOAA PMEL",
            dataset_name="BOBOA",
            combined_sha256="1" * 64,
        ),
    )
    ms.store.save_source_dataset(boboa_rec, observations=[], tenant_id=tenant_id)
    chk_conn = sqlite3.connect(str(ms.store.db_path))
    try:
        chk_conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        chk_conn.commit()
    finally:
        chk_conn.close()
    return ms.store.db_path


def test_p0c_cache_dir_routing_live_colocation_boboa_and_readonly_report(tmp_path: Path, monkeypatch):
    """Verify separated OCEANX_CACHE_DIR routes colocation live, computes ARGO - NOAA, maps BOBOA rejected_missing_or_nan, and never mutates multisource_catalog.db."""
    db_path = tmp_path / "isolated_db_dir" / "exp.db"
    art_dir = tmp_path / "artifacts"
    data_dir = tmp_path / "data_dir"
    ext_cache = tmp_path / "external_noaa_cache"
    db_path.parent.mkdir(parents=True)
    ext_cache.mkdir(parents=True)

    # Catalog lives under data_dir, whereas NetCDF lives in a separate ext_cache,
    # and experiments.db lives in isolated_db_dir (all 3 separate directories).
    catalog_db = _seed_multisource_catalog(data_dir, tenant_id="tenant_alpha")
    # NOAA SST = 28.0 C, ARGO near-surface = 28.5 C -> ARGO - NOAA = +0.5000 C
    _write_synthetic_noaa_nc(ext_cache / "oisst_bob_20240105.nc", sst_value=28.0)

    before_sha = hashlib.sha256(catalog_db.read_bytes()).hexdigest()

    monkeypatch.setenv("OCEANX_DB_PATH", str(db_path))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(art_dir))
    monkeypatch.setenv("OCEANX_DATA_DIR", str(data_dir))
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(ext_cache))
    monkeypatch.setenv("OCEANX_API_KEYS", "test-alpha-key:tenant_alpha:researcher")
    exp_routes.reset_orchestration_service()
    src_routes._shared_multisource_service = None

    headers = {"X-API-Key": "test-alpha-key"}
    try:
        with TestClient(create_app()) as client:
            exp_id = _submit_and_wait_synthetic(client, headers, "Isolated API P0-C Report Run")

            pre_report_sha = hashlib.sha256(catalog_db.read_bytes()).hexdigest()
            assert pre_report_sha == before_sha

            resp = client.get(f"/api/v1/experiments/{exp_id}/report", headers=headers)
            assert resp.status_code == 200
            j = resp.json()["json_report"]
            md = resp.json()["markdown"]

            sec9 = j["section_9_argo_ingestion_and_vertical_profile"]
            assert sec9["accepted_levels"] == 12
            assert sec9["rejected_nan"] == 1

            sec10 = j["section_10_noaa_argo_descriptive_diagnostic"]
            assert sec10["status"] == "DESCRIPTIVE_ONLY"
            assert sec10["available"] is True
            assert sec10["bias_convention"] == "ARGO - NOAA"
            assert sec10["colocated_pairs"] == 1
            assert sec10["noaa_observation_dates"] == 1
            assert sec10["mean_bias_degC"] == pytest.approx(0.5, abs=1e-4)
            assert sec10["rmse_degC"] == pytest.approx(0.5, abs=1e-4)
            assert sec10["min_diff_degC"] == pytest.approx(0.5, abs=1e-4)
            assert sec10["max_diff_degC"] == pytest.approx(0.5, abs=1e-4)
            assert "ARGO − NOAA" in md
            assert "+0.5000 °C" in md

            sec12 = j["section_12_boboa_evidence_and_limitations"]
            assert sec12["total_records"] == 45
            assert sec12["valid_observations"] == 3
            assert sec12["telemetry_nan_rejected"] == 42
            assert "`42` missing/NaN records rejected (`rejected_missing_or_nan`)" in md

            # Protected-DB invariance check: read-only /report must NOT modify multisource_catalog.db
            after_sha = hashlib.sha256(catalog_db.read_bytes()).hexdigest()
            assert after_sha == before_sha

            # Verify missing-cache case produces explicit UNAVAILABLE without fabricated 0.0729 / 294 / 734
            empty_cache = tmp_path / "empty_noaa_cache"
            empty_cache.mkdir()
            monkeypatch.setenv("OCEANX_CACHE_DIR", str(empty_cache))
            # Route dependency get_multisource_service also honors updated OCEANX_CACHE_DIR
            ms_reloaded = src_routes.get_multisource_service()
            assert ms_reloaded.cache_dir.resolve() == empty_cache.resolve()

            resp_empty = client.get(f"/api/v1/experiments/{exp_id}/report", headers=headers)
            assert resp_empty.status_code == 200
            sec10_empty = resp_empty.json()["json_report"]["section_10_noaa_argo_descriptive_diagnostic"]
            assert sec10_empty["available"] is False
            assert sec10_empty["colocated_pairs"] == 0
            assert sec10_empty["mean_bias_degC"] is None
            assert sec10_empty["rmse_degC"] is None
            assert sec10_empty["min_diff_degC"] is None
            assert sec10_empty["max_diff_degC"] is None
            assert "0.0729" not in resp_empty.json()["markdown"]
            assert "294" not in resp_empty.json()["markdown"]
    finally:
        exp_routes.reset_orchestration_service()
        src_routes._shared_multisource_service = None


# ---------------------------------------------------------------------------
# P0-D: Inclusive Noon-UTC End-Date Boundary Verification
# ---------------------------------------------------------------------------

def test_p0d_noon_utc_end_date_included_after_temporal_fix():
    """
    Verify F4C-011 remediation in temporal.py: validate_temporal_subset,
    extract_temporal_subset, and aggregate_temporal_resolution all treat end_date as an
    inclusive calendar day [start_date 00:00:00, end_date + 1 day), admitting 2025-12-31T12:00:00.
    """
    times_noon = pd.to_datetime([
        "2025-12-29T12:00:00",
        "2025-12-30T12:00:00",
        "2025-12-31T12:00:00",
    ])
    ds_noon = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), np.array([[[28.0]], [[28.2]], [[29.0]]], dtype=np.float64)),
            "geographic_ocean_mask": (("lat", "lon"), np.array([[True]])),
        },
        coords={"time": times_noon, "lat": [10.125], "lon": [85.125]},
    )
    period = StudyPeriod(start_date="2025-12-29", end_date="2025-12-31")

    # Contract check: validation, extraction, and aggregation include all 3 days
    validate_temporal_subset(ds_noon, study_period=period, check_cadence=True)
    subset = extract_temporal_subset(ds_noon, study_period=period, check_cadence=True)
    assert len(subset.time) == 3

    agg = aggregate_temporal_resolution(ds_noon, target_freq="weekly", study_period=period, min_valid_frac=0.50)
    assert agg.attrs["contributing_daily_observations_total"] == 3
    assert float(agg["sst"].values[0, 0, 0]) == pytest.approx(28.4)
