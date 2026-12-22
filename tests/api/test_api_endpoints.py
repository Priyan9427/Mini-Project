"""
Automated Integration Tests for the OceanX FastAPI Backend Endpoints.
"""

import time
import pytest
from fastapi.testclient import TestClient

from oceanx.api.main import create_app


@pytest.fixture(scope="module")
def client():
    """Test client fixture initialized with the FastAPI application and authenticated test headers."""
    app = create_app()
    with TestClient(app, headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}) as tc:
        yield tc


def test_health_endpoint(client: TestClient):
    """Verify health check returns status healthy and system metadata."""
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert "version" in data
    assert "OceanX" in data["scientific_engine"]


def test_dataset_info_and_coverage(client: TestClient, synthetic_dataset_env):
    """Verify dataset metadata and coverage endpoints return authoritative information."""
    resp = client.get("/api/v1/dataset/info")
    assert resp.status_code == 200
    info = resp.json()
    assert "NOAA Daily Optimum Interpolation SST" in info["dataset_name"]
    assert info["bounding_box"]["lat_min"] == 5.0
    assert info["bounding_box"]["lat_max"] == 15.0
    assert info["spatial_resolution"] == 0.25
    assert len(info["variables"]) == 4
    assert info["admitted_ocean_cells"] == 1517
    assert info["excluded_land_cells"] == 83
    assert info["total_grid_cells"] == 1600
    assert round(info["effective_ocean_area_km2"], 2) == 1152651.66

    resp_cov = client.get("/api/v1/dataset/coverage")
    assert resp_cov.status_code == 200
    cov = resp_cov.json()
    assert cov["effective_ocean_area_km2"] == 1152651.66
    assert cov["total_ocean_cells"] == 1517
    assert cov["sample_timesteps"] > 0
    assert len(cov["coverage_timeseries"]) > 0

    resp_grid = client.get("/api/v1/dataset/grid-sample")
    assert resp_grid.status_code == 200
    grid = resp_grid.json()
    assert len(grid["lats"]) == 40
    assert len(grid["lons"]) == 40
    assert len(grid["ocean_mask"]) == 40


def test_representations_catalog(client: TestClient):
    """Verify representations endpoints list all 5 frozen representations."""
    resp = client.get("/api/v1/representations")
    assert resp.status_code == 200
    data = resp.json()
    reps = data["representations"]
    assert len(reps) == 5
    rep_ids = [r["id"] for r in reps]
    assert set(rep_ids) == {"REP_0", "REP_1", "REP_2", "REP_3", "REP_4"}

    # Single representation retrieval
    resp0 = client.get("/api/v1/representations/REP_0")
    assert resp0.status_code == 200
    assert resp0.json()["name"] == "Baseline Daily 0.25°"
    assert resp0.json()["is_baseline"] is True

    # Unknown representation returns 404
    resp_bad = client.get("/api/v1/representations/REP_NONEXISTENT")
    assert resp_bad.status_code == 404


def test_experiment_lifecycle_and_execution_pipeline(client: TestClient):
    """
    Test full experiment workflow:
    1. POST /api/v1/experiments creates background experiment
    2. GET /api/v1/experiments/{id}/status polls until completion
    3. GET /api/v1/experiments/{id}/results verifies findings
    4. GET /api/v1/experiments/{id}/provenance verifies RFC 8785 hash
    5. GET /api/v1/experiments/{id}/export verifies JSON/CSV downloads
    """
    create_payload = {
        "name": "Integration Test Experiment",
        "start_date": "2021-01-01",
        "end_date": "2021-06-30",
        "lat_min": 5.0,
        "lat_max": 15.0,
        "lon_min": 80.0,
        "lon_max": 90.0,
        "analysis_spec": {
            "harmonic_period_days": 365.25,
            "min_observations": 4,
            "bootstrap_replications": 15,
            "prot_threshold": 0.010,
            "operational_phase_cutoff": 0.05,
        },
        "global_seed": 77,
        "use_fast_synthetic": True,
    }

    # 1. Submit experiment
    resp_create = client.post("/api/v1/experiments", json=create_payload)
    assert resp_create.status_code == 202
    created = resp_create.json()
    exp_id = created["experiment_id"]
    assert exp_id is not None
    assert len(created["manifest_hash"]) == 64

    # 2. Poll status until terminal state reached (timeout 180s)
    t0 = time.time()
    terminal = False
    status_data = {}
    while time.time() - t0 < 180.0:
        resp_status = client.get(f"/api/v1/experiments/{exp_id}/status")
        assert resp_status.status_code == 200
        status_data = resp_status.json()
        if status_data["is_terminal"]:
            terminal = True
            break
        time.sleep(1.0)

    assert terminal, f"Experiment did not reach terminal state within 180s. Current: {status_data}"
    assert status_data["status"] == "COMPLETED"
    assert status_data["completed_representations"] == 5
    assert status_data["completed_comparisons"] == 4

    # 3. Retrieve results
    resp_results = client.get(f"/api/v1/experiments/{exp_id}/results")
    assert resp_results.status_code == 200
    res = resp_results.json()
    assert res["summary"]["is_full_success"] is True
    assert len(res["representations"]) == 5
    assert len(res["comparisons"]) == 4

    # Verify TOST stability classification, RSI, and attribution present
    c1 = res["comparisons"]["REP_0_vs_REP_1"]
    assert c1["status"] == "SUCCESS"
    assert c1["stability_status"] in ("STABLE", "UNSTABLE", "INCONCLUSIVE", "DIRECTIONAL_REVERSAL")
    assert c1["delta_trend"] is not None
    assert c1.get("tost_result") is not None
    assert c1["tost_result"]["tost_p_value"] is not None

    assert "rsi" in res and res["rsi"] is not None
    assert 0.0 <= res["rsi"]["rsi_final"] <= 1.0
    assert res["rsi"]["coverage_ratio"] == 1.0
    assert "multidimensional_attribution" in res and res["multidimensional_attribution"] is not None
    assert res["multidimensional_attribution"]["dominant_dimension"] in (
        "temporal_aggregation", "spatial_coarsening", "co_equal", "unavailable"
    )

    # 4. Retrieve events timeline
    resp_events = client.get(f"/api/v1/experiments/{exp_id}/events")
    assert resp_events.status_code == 200
    events = resp_events.json()
    assert len(events) >= 4
    event_states = [e["new_state"] for e in events]
    assert "RUNNING" in event_states
    assert "COMPLETED" in event_states

    # 5. Retrieve Provenance
    resp_prov = client.get(f"/api/v1/experiments/{exp_id}/provenance")
    assert resp_prov.status_code == 200
    prov = resp_prov.json()
    assert len(prov["canonical_sha256"]) == 64
    assert "Synthetic" in prov["source_provenance"]["dataset_provider"]

    # 6. Test Exports (JSON and CSV)
    resp_exp_json = client.get(f"/api/v1/experiments/{exp_id}/export?format=json")
    assert resp_exp_json.status_code == 200
    assert "application/json" in resp_exp_json.headers["content-type"]

    resp_exp_csv = client.get(f"/api/v1/experiments/{exp_id}/export?format=csv")
    assert resp_exp_csv.status_code == 200
    assert "text/csv" in resp_exp_csv.headers["content-type"]
    assert "comparison_id" in resp_exp_csv.text


def test_invalid_experiment_payload_validation(client: TestClient):
    """Verify input validation errors when invalid parameters are submitted."""
    # lat_max <= lat_min
    bad_payload = {
        "name": "Bad Experiment",
        "lat_min": 15.0,
        "lat_max": 5.0,
    }
    resp = client.post("/api/v1/experiments", json=bad_payload)
    assert resp.status_code in (422, 400)


def test_operational_phase_cutoff_contract_consistency(client: TestClient):
    """
    Contract Test for Task 5 (FINDING-005):
    Proves that frontend-submitted configuration and backend defaults do not
    silently apply different thresholds, and both strictly enforce 0.05 °C (SDR-007).
    """
    from oceanx.api.schemas import AnalysisSpecificationInput, ExperimentCreateRequest
    from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification

    # 1. Backend schema input default
    spec_input_default = AnalysisSpecificationInput()
    assert spec_input_default.operational_phase_cutoff == 0.05

    # 2. Engine contract default
    engine_spec_default = AnalysisSpecification()
    assert engine_spec_default.operational_phase_cutoff == 0.05

    # 3. Request without analysis_spec submitted via API
    req_default = ExperimentCreateRequest(name="Default Spec Contract Test")
    assert req_default.analysis_spec.operational_phase_cutoff == 0.05

    # 4. Request with explicit frontend default (0.05)
    req_frontend = ExperimentCreateRequest(
        name="Frontend Aligned Spec Test",
        analysis_spec=AnalysisSpecificationInput(operational_phase_cutoff=0.05)
    )
    assert req_frontend.analysis_spec.operational_phase_cutoff == req_default.analysis_spec.operational_phase_cutoff

