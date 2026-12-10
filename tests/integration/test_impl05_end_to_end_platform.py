"""
OceanX Implementation 05 — Phase 10:
End-to-End Platform Workflow Tests on Genuine Cached NOAA OISST v2.1 Data.

Tests all 12 steps end-to-end:
1. Inspect dataset metadata
2. Define baseline investigation on real cached 2023-2024 NOAA OISST
3. Generate & validate accepted + rejected representations (1D/2D + invalid upsampling + depth guard)
4. Launch & monitor parallel controlled investigation
5. Compare conclusions & attribute instability
6. Retrieve multidimensional stability profile (ensuring unsupported/untested remain NOT_ASSESSED)
7. Verify EXACT_REPLAY tier & UNAVAILABLE replay tier on missing input
8. Preview 11-section report & download JSON, CSV (CWE-1236 safe), and Markdown exports
9. Query /api/v1/investigations/evaluation/summary verifying synthetic vs real-data separation
10. Assert protected databases/caches/benchmarks remain SHA-256 identical
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import time

from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.oceanx_engine.evidence import EvidenceConfigSpec


REPO_ROOT = Path(__file__).resolve().parents[2]
PROTECTED_FILES = [
    REPO_ROOT / "data" / "oceanx_experiments.db",
    REPO_ROOT / "data" / "oceanx_experiments.db-wal",
    REPO_ROOT / "data" / "oceanx_experiments.db-shm",
    REPO_ROOT / "data" / "sources" / "multisource_catalog.db",
    REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc",
    REPO_ROOT / "data" / "cache" / "cache_manifest.json",
    REPO_ROOT / "docs" / "evidence" / "benchmark_results.json",
    REPO_ROOT / "docs" / "BENCHMARK_RESULTS.json",
]


def _snapshot_hashes() -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in PROTECTED_FILES if p.exists()}


@pytest.mark.real_noaa
def test_complete_end_to_end_researcher_platform_real_noaa_workflow(tmp_path: Path, monkeypatch):
    cache_dir = REPO_ROOT / "data" / "cache"
    required_dates = ("20230101", "20241231")
    if not (cache_dir / "cache_manifest.json").exists() or not all(
        (cache_dir / f"oisst_bob_{day}.nc").exists() for day in required_dates
    ):
        pytest.skip("Real cached NOAA 2023-2024 archive not present.")

    before_hashes = _snapshot_hashes()

    e2e_data = tmp_path / "e2e_data"
    e2e_anc = e2e_data / "ancillary"
    e2e_anc.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc", e2e_anc / "lsmask.oisst.nc")

    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "e2e_impl05.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "e2e_art"))
    monkeypatch.setenv("OCEANX_DATA_DIR", str(e2e_data))
    monkeypatch.setenv("OCEANX_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("OCEANX_API_KEYS", "e2e-key:tenant_e2e:researcher")
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    exp_routes.reset_orchestration_service()
    headers = {"X-API-Key": "e2e-key"}

    with TestClient(create_app()) as client:
        # Step 1 & 2: Inspect dataset metadata
        ds_info = client.get("/api/v1/dataset/info", headers=headers)
        assert ds_info.status_code == 200
        assert ds_info.json()["spatial_resolution"] == 0.25

        # Step 3: Define & register baseline investigation (real cached 2023-2024 NOAA OISST)
        b_resp = client.post(
            "/api/v1/evidence/investigations/baseline",
            headers=headers,
            json={
                "name": "2023-2024 E2E BoB Investigation",
                "research_question": "Does Bay of Bengal SST warming persist across scale and sampling representations?",
                "start_date": "2023-01-01",
                "end_date": "2024-12-31",
                "config_id": "cfg_e2e_base",
                "is_synthetic": False,
            },
        )
        assert b_resp.status_code == 201, b_resp.text

        # Step 4 & 5: Generate & validate alternative representations (accepted + rejected)
        gen_resp = client.post(
            "/api/v1/representations/generate",
            headers=headers,
            json={
                "baseline_config_id": "cfg_e2e_base",
                "protocol": {
                    "spatial_resolutions": [0.10, 0.50],
                    "temporal_resolutions": ["weekly"],
                    "depth_bins": ["BIN_50_100"],
                    "sampling_densities": [0.50],
                    "sampling_strategy": "stratified_observation",
                    "sampling_seed": 42,
                    "include_2d_combinations": True,
                    "max_generated": 8,
                },
                "is_synthetic": False,
                "register_accepted": True,
            },
        )
        assert gen_resp.status_code == 200, gen_resp.text
        gen_body = gen_resp.json()
        assert gen_body["accepted_count"] >= 4
        assert gen_body["rejected_count"] >= 2  # 0.10° upsampling + depth BIN_50_100 on OISST
        alt_ids = [entry["config"]["config_id"] for entry in gen_body["accepted"][:4]]

        # Step 6: Execute repeated analyses via parallel controlled investigation
        inv_resp = client.post(
            "/api/v1/investigations",
            headers=headers,
            json={
                "name": "E2E Controlled Stability Run",
                "baseline_config_id": "cfg_e2e_base",
                "alternative_config_ids": alt_ids,
                "execution_mode": "parallel",
                "max_workers": 2,
                "max_retries": 1,
                "analysis_spec": {
                    "bootstrap_replications": 30,
                    "evaluate_seasonal_diagnostic": False,
                },
                "global_seed": 42,
                "use_fast_synthetic": False,
                "run_sync": False,
            },
        )
        assert inv_resp.status_code == 202, inv_resp.text
        inv_id = inv_resp.json()["investigation_id"]

        detail = None
        # Real 2-year OISST execution across four alternatives can exceed 60 s
        # on a loaded academic host. The assertion still requires COMPLETED;
        # only the wall-clock budget is widened to avoid a false negative.
        deadline = time.monotonic() + 240.0
        while time.monotonic() < deadline:
            poll = client.get(f"/api/v1/investigations/{inv_id}", headers=headers)
            assert poll.status_code == 200
            detail = poll.json()
            if detail["status"] in ("COMPLETED", "FAILED", "PARTIAL_FAILURE", "CANCELLED"):
                break
            time.sleep(0.25)
        assert detail is not None and detail["status"] == "COMPLETED", detail
        assert detail["baseline_finding"] is not None
        assert detail["baseline_finding"]["dataset_identifiers"]["is_synthetic"] is False

        # Step 7, 8, 9: Stability profile, attribution & NOT_ASSESSED preservation
        prof_resp = client.get(f"/api/v1/investigations/{inv_id}/stability-profile", headers=headers)
        assert prof_resp.status_code == 200, prof_resp.text
        prof = prof_resp.json()
        assert prof["tested_configurations_count"] == len(alt_ids)
        assert prof["dimension_profiles"]["depth"]["rating"] == "NOT_ASSESSED"
        assert prof["dimension_profiles"]["source_dependency"]["rating"] == "NOT_ASSESSED"
        assert prof["rsi_result"] is not None

        # Step 10 & 11: Investigation Replay (EXACT_REPLAY)
        rep_resp = client.post(f"/api/v1/investigations/{inv_id}/replay", headers=headers)
        assert rep_resp.status_code == 200, rep_resp.text
        rep_body = rep_resp.json()
        assert rep_body["replay_verified"] is True
        assert rep_body["replay_tier"] == "EXACT_REPLAY"
        assert rep_body["max_abs_diff"] <= 1e-12

        # Also verify UNAVAILABLE tier when dataset cannot be loaded (e.g. pointing cache to empty dir)
        empty_cache = tmp_path / "empty_cache"
        empty_cache.mkdir()
        monkeypatch.setenv("OCEANX_CACHE_DIR", str(empty_cache))
        rep_unavail = client.post(f"/api/v1/investigations/{inv_id}/replay", headers=headers)
        assert rep_unavail.status_code == 200, rep_unavail.text
        assert rep_unavail.json()["replay_verified"] is False
        assert rep_unavail.json()["replay_tier"] == "UNAVAILABLE"
        assert rep_unavail.json()["unavailability_reason"]

        # Step 12: Structured report + JSON, CSV & Markdown exports
        rpt_resp = client.get(f"/api/v1/investigations/{inv_id}/report", headers=headers)
        assert rpt_resp.status_code == 200, rpt_resp.text
        rpt_json = rpt_resp.json()
        assert rpt_json["evidence_origin"] == "REAL_NOAA_OISST_EMPIRICAL"
        assert rpt_json["is_synthetic"] is False
        assert "11_provenance_and_replay" in rpt_json["report"]

        exp_json = client.get(f"/api/v1/investigations/{inv_id}/export?format=json", headers=headers)
        assert exp_json.status_code == 200
        parsed_exp = json.loads(exp_json.text)
        assert parsed_exp["evidence_origin"] == "REAL_NOAA_OISST_EMPIRICAL"

        exp_csv = client.get(f"/api/v1/investigations/{inv_id}/export?format=csv", headers=headers)
        assert exp_csv.status_code == 200
        assert "REAL_NOAA_OISST_EMPIRICAL" in exp_csv.text

        exp_md = client.get(f"/api/v1/investigations/{inv_id}/export?format=markdown", headers=headers)
        assert exp_md.status_code == 200
        assert "# OceanX Scientific Stability Report" in exp_md.text

        # Evaluation Platform summary
        eval_resp = client.get("/api/v1/investigations/evaluation/summary", headers=headers)
        assert eval_resp.status_code == 200, eval_resp.text
        ev = eval_resp.json()
        assert ev["synthetic_benchmark"]["stability_classification_accuracy"] == 1.0
        assert ev["real_data_summary"]["total_empirical_investigations"] >= 1
        assert len(ev["workflow_comparison"]) >= 4

    exp_routes.reset_orchestration_service()
    assert _snapshot_hashes() == before_hashes
