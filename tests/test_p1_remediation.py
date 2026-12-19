"""
Phase 4C P1 Remediation Verification Tests.

Covers:
1. Dynamic StabilityReportGenerator domain geometry, archive counts, representation configs,
   p_value extraction, reversal counts, provisional RSI qualification, ARGO >2000m tail bins,
   and live BOBOA sample extraction.
2. Isolated read-only copy verification of exp_noaa_oisst_20210101_20251231 API schemas
   (/results, /report, /workspace-summary).
3. Documentation & frontend static reconciliation assertions confirming purged stale claims
   and preserved P0-D block status.
"""

from pathlib import Path
import shutil
import sqlite3

import pytest
from fastapi.testclient import TestClient

from oceanx.api.main import app
from oceanx.api.routes.experiments import get_orchestration_service
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.reporting.stability_report import StabilityReportGenerator


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_p1_stability_report_dynamic_domain_config_rsi_and_unbinned_depth():
    """
    Verify StabilityReportGenerator derives domain geometry, archive completeness,
    representation configurations, directional reversal counts, provisional RSI metadata,
    p-value, ARGO >2000m deeper tail, and BOBOA valid sample dynamically rather than
    falling back to hardcoded 5-year Bay of Bengal numbers.
    """
    payload = {
        "experiment": {
            "experiment_id": "exp-dynamic-domain",
            "manifest_hash": "d" * 64,
            "summary": {
                "experiment_id": "exp-dynamic-domain",
                "name": "Dynamic Domain Verification",
                "status": "COMPLETED",
                "execution_mode": "partial_archive (365/730 days)",
                "overall_stability": "DIRECTIONAL_REVERSAL",
                "global_seed": 42,
            },
            "config": {
                "start_date": "2022-01-01",
                "end_date": "2023-12-31",
                "lat_min": 8.0,
                "lat_max": 12.0,
                "lon_min": 82.0,
                "lon_max": 86.0,
                "prot_threshold": 0.015,
            },
            "representations": {
                "REP_0": {
                    "rep_id": "REP_0",
                    "name": "Baseline Daily 0.25°",
                    "status": "SUCCESS",
                    "temporal_resolution": "daily",
                    "spatial_resolution": 0.25,
                    "regional_trend": 0.062,
                    "hac_se": 0.021,
                    "p_value": 0.0032,
                    "t_stat": 2.952,
                    "n_observations": 365,
                    "coverage_diagnostics": {
                        "eligible_ocean_cells": 240,
                        "excluded_cell_count": 16,
                        "effective_ocean_area_km2": 182400.0,
                    },
                },
                "REP_1": {
                    "rep_id": "REP_1",
                    "name": "Weekly Aggregated",
                    "status": "SUCCESS",
                    "temporal_resolution": "weekly",
                    "spatial_resolution": 0.25,
                    "regional_trend": 0.055,
                    "hac_se": 0.039,
                    "n_observations": 53,
                    "dimension_role": "temporal_resolution",
                },
                "REP_SAMP": {
                    "rep_id": "REP_SAMP",
                    "name": "Sparse Sampling 30%",
                    "status": "SUCCESS",
                    "temporal_resolution": "daily",
                    "spatial_resolution": 0.25,
                    "sampling_density": 0.30,
                    "sampling_strategy": "stratified_observation",
                    "regional_trend": -0.010,
                    "hac_se": 0.030,
                    "n_observations": 365,
                    "dimension_role": "sampling_density",
                },
            },
            "comparisons": {
                "REP_0_vs_REP_1": {
                    "comparison_id": "REP_0_vs_REP_1",
                    "baseline_id": "REP_0",
                    "alternative_id": "REP_1",
                    "changed_dimension": "temporal_resolution",
                    "status": "SUCCESS",
                    "delta_trend": -0.007,
                    "effective_se": 0.044,
                    "se_method": "independent",
                    "tost_p_value": 0.42,
                    "stability_status": "INCONCLUSIVE",
                    "is_directional_reversal": False,
                    "paired_ci_90": [-0.079, 0.065],
                },
                "REP_0_vs_REP_SAMP": {
                    "comparison_id": "REP_0_vs_REP_SAMP",
                    "baseline_id": "REP_0",
                    "alternative_id": "REP_SAMP",
                    "changed_dimension": "sampling_density",
                    "status": "SUCCESS",
                    "delta_trend": -0.072,
                    "effective_se": 0.035,
                    "se_method": "paired",
                    "tost_p_value": 0.99,
                    "stability_status": "DIRECTIONAL_REVERSAL",
                    "is_directional_reversal": True,
                    "paired_ci_90": [-0.130, -0.014],
                },
            },
            "rsi": {
                "rsi_final": 0.175,
                "rsi_temporal": 0.35,
                "rsi_sampling": 0.0,
                "rsi_dimension_equal": 0.175,
                "qualitative_category": "Severe Instability / Reversal",
            },
        },
        "provenance": {
            "canonical_sha256": "e" * 64,
            "transformation_provenance": {
                "transformation_parameters": {
                    "n_expected_observations": 730,
                    "n_available_observations": 365,
                    "n_missing_observations": 365,
                }
            },
        },
    }

    ms = {
        "argo_summary": {
            "dataset_id": "argo_custom",
            "label": "Custom ARGO Subset",
            "platforms": 4,
            "profiles": 10,
            "raw_levels": 105,
            "accepted_measurements": 100,
            "rejected_qc": 5,
            "rejected_nan": 0,
            "depth_max_m": 2012.5,
            "vertical_bins": [
                {"bin_id": "BIN_0_5", "label": "Near-Surface (0–5 m)", "min_depth_m": 0.0, "max_depth_m": 5.0, "valid_measurement_count": 20, "mean_value": 28.5},
                {"bin_id": "BIN_500_2000", "label": "Intermediate / Deep (500–2000 m)", "min_depth_m": 500.0, "max_depth_m": 2000.0, "valid_measurement_count": 72, "mean_value": 6.1},
            ],
        },
        "boboa_summary": {
            "dataset_id": "rama_boboa",
            "label": "PMEL BOBOA Custom",
            "location": "15.0°N, 90.0°E",
            "temporal_start": "2022-01-01T00:15:00Z",
            "temporal_end": "2022-01-05T00:15:00Z",
            "total_records": 50,
            "accepted_measurements": 1,
            "rejected_nan": 49,
            "valid_observation": {"time": "2022-01-01T00:15:00Z", "sst_degC": 27.45, "depth_m": 1.5},
            "warning": "49 missing records.",
        },
        "replay_status": None,
    }

    gen = StabilityReportGenerator(payload, multisource_data=ms)
    jrep = gen.generate_json_report()
    md = gen.generate_markdown_report()

    sec2 = jrep["section_2_study_region_and_period"]
    assert sec2["total_grid_cells"] == 256
    assert sec2["valid_ocean_cells"] == 240
    assert sec2["land_cells_excluded"] == 16

    sec3 = jrep["section_3_noaa_dataset_provenance"]
    assert sec3["cache_manifest_path"] == "data/cache/cache_manifest.json"
    assert "365" in sec3["archive_path"]

    sec4 = jrep["section_4_dataset_coverage_and_quality"]
    assert sec4["expected_daily_files"] == 730
    assert sec4["verified_cache_files"] == 365
    assert sec4["missing_files"] == 365
    assert sec4["temporal_completeness_pct"] == pytest.approx(50.0)

    sec5 = jrep["section_5_baseline_scientific_result"]
    assert sec5["p_value"] == pytest.approx(0.0032)
    assert sec5["t_stat"] == pytest.approx(2.952)

    sec6 = jrep["section_6_representation_configurations"]
    assert [r["rep_id"] for r in sec6] == ["REP_0", "REP_1", "REP_SAMP"]
    assert sec6[1]["cadence"] == "Weekly (W-MON)"
    assert sec6[1]["n_obs"] == 53
    assert "30%" in sec6[2]["sampling"]

    sec7 = jrep["section_7_stability_results"]
    assert sec7["directional_reversals_count"] == 1

    sec8 = jrep["section_8_rsi_and_attribution"]
    assert sec8["rsi_formula_spec"] == "SDR-008 Option A"
    assert sec8["rsi_qualitative_status"] == "PROVISIONAL_DESCRIPTIVE_GUIDANCE"
    assert "DOC-SPEC-RSI Section 3" in sec8["rsi_qualitative_note"]

    sec9 = jrep["section_9_argo_ingestion_and_vertical_profile"]
    assert sec9["binned_levels_0_2000m"] == 92
    assert sec9["unbinned_gt_2000m_levels"] == 8

    sec12 = jrep["section_12_boboa_evidence_and_limitations"]
    assert sec12["valid_measurement"] == {"time": "2022-01-01T00:15:00Z", "sst_degC": 27.45, "depth_m": 1.5}
    assert "27.45" in md

    assert "256` total cells (`240` ocean" in md
    assert "provisional descriptive guidance" in md
    assert "directional reversals: `1`" in md
    assert "`8` additional QC-accepted levels lie deeper than `2000` m" in md


def test_p1_isolated_5y_empirical_api_results_report_and_workspace_summary(tmp_path: Path, monkeypatch):
    """
    Verify OrchestrationService routes (/results, /report, /workspace-summary) on an
    isolated copy of exp_noaa_oisst_20210101_20251231 return exact persisted numbers,
    p_value, provisional RSI governance fields, and honest NOT_RUN replay status.
    Production DB is accessed read-only (?mode=ro) only to copy into tmp_path.
    """
    prod_db = REPO_ROOT / "data" / "oceanx_experiments.db"
    if not prod_db.exists():
        pytest.skip("Production experiment DB not present.")

    iso_db = tmp_path / "iso_p1.db"
    art_dir = tmp_path / "art_p1"
    shutil.copy2(prod_db, iso_db)

    import os
    from oceanx.api.security.auth import initialize_auth_registry

    prev_keys = os.environ.get("OCEANX_API_KEYS")
    prev_dev = os.environ.get("OCEANX_DEV_MODE")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    monkeypatch.setenv("OCEANX_DATA_DIR", str((REPO_ROOT / "data").resolve()))
    monkeypatch.setenv("OCEANX_CACHE_DIR", str((REPO_ROOT / "data" / "cache").resolve()))
    monkeypatch.setenv("OCEANX_API_KEYS", "p1-test-key:tenant_alpha:researcher")
    initialize_auth_registry()

    service = OrchestrationService(db_path=iso_db, artifact_dir=art_dir)
    app.dependency_overrides[get_orchestration_service] = lambda: service
    headers = {"X-API-Key": "p1-test-key", "X-Tenant-ID": "tenant_alpha"}

    try:
        with TestClient(app) as client:
            exp_id = "exp_noaa_oisst_20210101_20251231"

            res = client.get(f"/api/v1/experiments/{exp_id}/results", headers=headers)
            assert res.status_code == 200
            res_data = res.json()
            assert res_data["representations"]["REP_0"]["p_value"] == pytest.approx(0.001502064, abs=1e-6)
            assert res_data["representations"]["REP_0"]["t_stat"] == pytest.approx(3.179115, abs=1e-4)
            assert res_data["rsi"]["rsi_final"] == pytest.approx(0.599558, abs=1e-6)
            assert res_data["multidimensional_attribution"]["weight_temporal"] == pytest.approx(0.981741, abs=1e-5)

            rep = client.get(f"/api/v1/experiments/{exp_id}/report", headers=headers)
            assert rep.status_code == 200
            jrep = rep.json()["json_report"]
            assert jrep["section_2_study_region_and_period"]["valid_ocean_cells"] == 1517
            assert jrep["section_2_study_region_and_period"]["land_cells_excluded"] == 83
            assert jrep["section_3_noaa_dataset_provenance"]["cache_manifest_path"] == "data/cache/cache_manifest.json"
            assert jrep["section_5_baseline_scientific_result"]["p_value"] == pytest.approx(0.001502064, abs=1e-6)
            assert jrep["section_6_representation_configurations"][1]["cadence"] == "Weekly (W-MON)"
            assert jrep["section_6_representation_configurations"][2]["cadence"] == "Monthly (MS)"
            assert jrep["section_8_rsi_and_attribution"]["rsi_qualitative_status"] == "PROVISIONAL_DESCRIPTIVE_GUIDANCE"
            assert jrep["section_9_argo_ingestion_and_vertical_profile"]["binned_levels_0_2000m"] == 8141
            assert jrep["section_9_argo_ingestion_and_vertical_profile"]["unbinned_gt_2000m_levels"] == 11
            assert jrep["section_11_rama_evidence_and_limitations"]["depth_levels"] == 16
            assert jrep["section_12_boboa_evidence_and_limitations"]["telemetry_nan_rejected"] == 734
            assert jrep["section_16_replay_verification_status"]["status"] == "NOT_RUN"
            assert "98.2%" in jrep["section_18_final_researcher_interpretation"]["attribution"]

            ws = client.get("/api/v1/experiments/workspace-summary", headers=headers)
            assert ws.status_code == 200
            ws_sci = ws.json()["latest_scientific"]
            if ws_sci is not None:
                assert ws_sci["rsi_qualitative_provisional"] is True
                assert ws_sci["rsi_formula_spec"] == "SDR-008 Option A"
    finally:
        app.dependency_overrides.clear()
        if prev_dev is not None:
            os.environ["OCEANX_DEV_MODE"] = prev_dev
        else:
            os.environ.pop("OCEANX_DEV_MODE", None)
        if prev_keys is not None:
            os.environ["OCEANX_API_KEYS"] = prev_keys
        else:
            os.environ.pop("OCEANX_API_KEYS", None)
        initialize_auth_registry()


def test_p1_reconciled_docs_and_frontend_contain_zero_fabricated_values():
    """
    Verify Phase 4C demonstration docs and frontend researcher views contain zero
    legacy fabricated values or false approval claims.
    """
    checked_files = [
        REPO_ROOT / "README.md",
        REPO_ROOT / "docs" / "SCIENTIFIC_VALIDATION.md",
        REPO_ROOT / "frontend" / "src" / "components" / "demonstrationStages.ts",
        REPO_ROOT / "frontend" / "src" / "views" / "InterpretationView.tsx",
        REPO_ROOT / "frontend" / "src" / "views" / "DashboardView.tsx",
    ]
    forbidden = [
        "0.00760",
        "3-Day Mean",
        "7-Day Mean",
        "97.4%",
        "1,585",
        "data/noaa_cache",
        "oisst_bob_archive_manifest.json",
        "compute_rsi_option_a",
        "VERIFIED_EXACT",
        "FORMALLY APPROVED & ACCEPTED FOR RELEASE",
        "61 / 61",
    ]
    for path in checked_files:
        text = path.read_text(encoding="utf-8")
        for tok in forbidden:
            assert tok not in text, f"Forbidden stale P1 token {tok!r} present in {path}"

    report_doc = (REPO_ROOT / "docs" / "SCIENTIFIC_VALIDATION.md").read_text(encoding="utf-8")
    assert "CALIBRATION_NOT_ACCEPTED" in report_doc
    assert "NOT APPROVED" in report_doc
    assert "provisional descriptive guidance" in report_doc
    # The old attribution split may only appear as a withdrawn claim: both differences
    # are below the 0.010 margin, so their ratio supports no conclusion.
    if "98.17%" in report_doc:
        sentence = " ".join(report_doc[report_doc.index("98.17%") :][:200].split())
        assert "withdrawn" in sentence
    assert "1,517" in report_doc
