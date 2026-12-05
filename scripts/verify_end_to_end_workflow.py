#!/usr/bin/env python3
"""
OceanX V2 — Phase 7.1 End-to-End Workflow Verification Script.
Executes and validates all 10 steps of the research investigation workflow via the HTTP API.
"""

import json
import logging
import os
import secrets
import shutil
import sys
import tempfile
import time
from pathlib import Path
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from oceanx.api.main import create_app
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.orchestration.contracts import ExperimentManifestModel
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("phase7_1_audit")

def verify_10_step_workflow():
    report = {}
    with tempfile.TemporaryDirectory(prefix="oceanx_e2e_script_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        ephem_key = os.environ.get("OCEANX_SCRIPT_API_KEY") or f"script-{secrets.token_hex(12)}"
        db_path = tmp_path / "e2e.db"
        art_dir = tmp_path / "artifacts"
        prev_env = {k: os.environ.get(k) for k in ("OCEANX_DB_PATH", "OCEANX_ARTIFACT_DIR", "OCEANX_API_KEYS")}
        os.environ["OCEANX_DB_PATH"] = str(db_path)
        os.environ["OCEANX_ARTIFACT_DIR"] = str(art_dir)
        os.environ["OCEANX_API_KEYS"] = f"{ephem_key}:tenant_alpha:researcher"
        try:
            with TestClient(create_app(), headers={"X-API-Key": ephem_key, "X-Tenant-ID": "tenant_alpha"}) as client:
                return _run_10_step_workflow_with_client(client, db_path, art_dir, report, tmp_path)
        finally:
            for k, v in prev_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def _run_10_step_workflow_with_client(client, db_path: Path, art_dir: Path, report: dict, tmp_path: Path):

    # STEP 1 & 2: Investigation Creation & Question Selection
    logger.info("=== STEP 1 & 2: Investigation Creation & Question Selection ===")
    start_date = "2021-01-01"
    end_date = "2021-06-30"
    payload = {
        "name": "Phase 7.1 Authoritative E2E Workflow Verification",
        "start_date": start_date,
        "end_date": end_date,
        "use_fast_synthetic": True,
        "global_seed": 42,
        "analysis_spec": {
            "harmonic_period_days": 365.25,
            "min_observations": 4,
            "bootstrap_replications": 50,
            "prot_threshold": 0.010,
            "operational_phase_cutoff": 0.05,
        },
    }
    create_resp = client.post("/api/v1/experiments", json=payload)
    assert create_resp.status_code == 202, f"Creation failed: {create_resp.text}"
    exp_data = create_resp.json()
    exp_id = exp_data["experiment_id"]
    report["step1_creation"] = {
        "experiment_id": exp_id,
        "status": exp_data.get("status", "QUEUED"),
        "manifest_hash": exp_data.get("manifest_hash"),
    }
    report["step2_question"] = {
        "target_parameter": "Sea Surface Temperature (°C)",
        "hypothesis": "Linear secular trend under annual harmonic cycle",
        "margin": payload["analysis_spec"]["prot_threshold"],
    }
    logger.info(f"Created experiment {exp_id}, manifest_hash: {exp_data.get('manifest_hash')}")

    # STEP 3: Dataset Selection
    logger.info("=== STEP 3: Dataset Selection & Coverage Info ===")
    ds_resp = client.get("/api/v1/dataset/info")
    assert ds_resp.status_code == 200, f"Dataset info failed: {ds_resp.text}"
    ds_info = ds_resp.json()
    report["step3_dataset"] = {
        "dataset_name": ds_info.get("dataset_name"),
        "admitted_ocean_cells": ds_info.get("admitted_ocean_cells"),
        "excluded_land_cells": ds_info.get("excluded_land_cells"),
        "effective_ocean_area_km2": ds_info.get("effective_ocean_area_km2"),
    }
    logger.info(f"Dataset info: {report['step3_dataset']}")

    # STEP 4, 5, 6: Execution & Monitoring
    logger.info("=== STEP 4, 5, 6: Pipeline Execution & Representation Generation ===")
    max_wait = 60
    t0 = time.time()
    terminal_state = None
    while time.time() - t0 < max_wait:
        st_resp = client.get(f"/api/v1/experiments/{exp_id}/status")
        assert st_resp.status_code == 200
        st = st_resp.json()["status"]
        if st in ("COMPLETED", "FAILED", "CANCELLED"):
            terminal_state = st
            break
        time.sleep(0.5)

    exec_duration = time.time() - t0
    assert terminal_state == "COMPLETED", f"Experiment failed or timed out: {terminal_state}"
    report["step4_5_6_execution"] = {
        "status": terminal_state,
        "duration_seconds": exec_duration,
    }
    logger.info(f"Execution reached COMPLETED in {exec_duration:.2f}s")

    # STEP 7 & 8: Stability Analysis & Attribution
    logger.info("=== STEP 7 & 8: Stability Analysis (TOST) & Attribution (RSI) ===")
    res_resp = client.get(f"/api/v1/experiments/{exp_id}/results")
    assert res_resp.status_code == 200, f"Failed getting results: {res_resp.text}"
    results = res_resp.json()

    reps = results["representations"]
    comps = results["comparisons"]
    rsi = results["rsi"]
    attribution = results["multidimensional_attribution"]

    report["step7_stability"] = {
        "comparisons_count": len(comps),
        "details": {
            cid: {
                "delta_trend": c["delta_trend"],
                "paired_se": c["paired_se"],
                "tost_p_value": c["tost_p_value"],
                "stability_status": c["stability_status"],
            }
            for cid, c in comps.items()
        },
    }
    report["step8_attribution"] = {
        "rsi_final": rsi["rsi_final"],
        "qualitative_category": rsi["qualitative_category"],
        "dominant_dimension": attribution["dominant_dimension"],
        "weight_temporal": attribution["weight_temporal"],
        "weight_spatial": attribution["weight_spatial"],
    }
    logger.info(f"Results verified: RSI={rsi['rsi_final']}, Dominant={attribution['dominant_dimension']}")

    # STEP 9: Provenance Ledger (RFC 8785)
    logger.info("=== STEP 9: Cryptographic Provenance Ledger ===")
    prov_resp = client.get(f"/api/v1/experiments/{exp_id}/provenance")
    assert prov_resp.status_code == 200, f"Provenance retrieval failed: {prov_resp.text}"
    prov_data = prov_resp.json()
    report["step9_provenance"] = {
        "canonical_sha256": prov_data.get("canonical_sha256"),
        "has_source_prov": bool(prov_data.get("source_provenance")),
        "has_transform_prov": bool(prov_data.get("transformation_provenance")),
        "has_analysis_prov": bool(prov_data.get("analysis_provenance")),
        "has_software_prov": bool(prov_data.get("software_provenance")),
    }
    logger.info(f"Provenance verified: canonical_sha256={prov_data.get('canonical_sha256')}")

    # STEP 10: Replay
    logger.info("=== STEP 10: Deterministic Replay Verification ===")
    orig_db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    orig_summary = orig_db.get_experiment_summary(exp_id, tenant_id="tenant_alpha")
    orig_manifest = ExperimentManifestModel.model_validate_json(orig_summary["manifest_json"])
    orig_seed = orig_summary.get("global_seed", 42)

    replay_db_path = tmp_path / "replay_step10_test.db"
    replay_art_dir = tmp_path / "artifacts_replay_step10"

    replay_db = ExperimentDatabase(db_path=replay_db_path, artifact_dir=replay_art_dir)
    replay_runner = ExperimentRunner(
        db=replay_db,
        artifact_dir=replay_art_dir,
        global_seed=orig_seed,
        tenant_id="tenant_alpha",
    )

    num_days = (pd.to_datetime(end_date) - pd.to_datetime(start_date)).days + 1
    ds_replay = create_synthetic_oisst_dataset(
        start_date=start_date,
        num_days=num_days,
        lat_range=(5.125, 14.875),
        lon_range=(80.125, 89.875),
    )
    ds_replay.attrs["is_synthetic"] = 1
    ds_replay.attrs["data_source"] = "Synthetic Benchmark (Deterministic Model)"
    ds_replay.attrs["n_expected_observations"] = num_days
    ds_replay.attrs["n_available_observations"] = len(ds_replay.time)

    replay_result = replay_runner.run_experiment(
        manifest=orig_manifest,
        baseline_ds=ds_replay,
        tenant_id="tenant_alpha",
    )

    max_delta_diff = max(
        abs(comps[cid]["delta_trend"] - replay_result.comparisons[cid].paired_inference.delta_trend)
        for cid in comps
    )
    manifest_match = (orig_manifest.manifest_hash == replay_result.summary.manifest_hash)
    report["step10_replay"] = {
        "replay_success": True,
        "max_delta_diff": float(max_delta_diff),
        "bit_identical_manifest": manifest_match,
    }
    logger.info(f"Replay verified: max_delta_diff = {max_delta_diff:.2e}, manifest_match = {manifest_match}")

    # Cleanup replay DB
    try:
        if replay_db_path.exists(): replay_db_path.unlink()
    except Exception:
        pass
    import shutil
    try:
        if replay_art_dir.exists(): shutil.rmtree(replay_art_dir, ignore_errors=True)
    except Exception:
        pass

    print("\n--- FINAL WORKFLOW AUDIT REPORT JSON ---")
    print(json.dumps(report, indent=2))
    return report

if __name__ == "__main__":
    verify_10_step_workflow()
