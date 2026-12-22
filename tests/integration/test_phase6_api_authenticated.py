"""
Phase 6 Integration Tests: Authenticated API & Multi-Tenant Isolation.
Tests:
- Rejection of unauthenticated requests (HTTP 401).
- Multi-tenant data isolation (cross-tenant queries return HTTP 404).
- End-to-end experiment submission, execution monitoring, results querying,
  provenance retrieval, and export formats (JSON, CSV).
"""

import time
import pytest
from fastapi.testclient import TestClient

from oceanx.api.main import create_app
from oceanx.api.schemas import AnalysisSpecificationInput, ExperimentCreateRequest


@pytest.fixture(scope="module")
def app():
    return create_app()


@pytest.fixture(scope="module")
def client_alpha(app):
    """TestClient authenticated as Tenant Alpha."""
    with TestClient(app, headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}) as tc:
        yield tc


@pytest.fixture(scope="module")
def client_beta(app):
    """TestClient authenticated as Tenant Beta."""
    with TestClient(app, headers={"X-API-Key": "key-tenant-beta", "X-Tenant-ID": "tenant_beta"}) as tc:
        yield tc


@pytest.fixture(scope="module")
def unauthenticated_client(app):
    """TestClient with no authentication headers."""
    with TestClient(app) as tc:
        yield tc


def test_unauthenticated_request_rejected(unauthenticated_client: TestClient):
    """Verify that unauthenticated requests to protected endpoints return HTTP 401."""
    # List experiments requires auth
    resp = unauthenticated_client.get("/api/v1/experiments")
    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"

    # Create experiment requires auth
    payload = {
        "name": "Unauthorized Experiment",
        "start_date": "2021-01-01",
        "end_date": "2021-06-30",
    }
    resp = unauthenticated_client.post("/api/v1/experiments", json=payload)
    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"


def test_cross_tenant_isolation(client_alpha: TestClient, client_beta: TestClient):
    """Verify that Tenant Beta cannot access, see, or modify Tenant Alpha's experiments."""
    # 1. Tenant Alpha creates an experiment
    payload = {
        "name": "Tenant Alpha Isolated Experiment",
        "start_date": "2021-01-01",
        "end_date": "2021-06-30",
        "use_fast_synthetic": True,
        "global_seed": 101,
        "analysis_spec": {
            "harmonic_period_days": 365.25,
            "min_observations": 15,
            "bootstrap_replications": 20,
            "prot_threshold": 0.010,
        },
    }
    create_resp = client_alpha.post("/api/v1/experiments", json=payload)
    assert create_resp.status_code == 202, f"Failed creation: {create_resp.text}"
    exp_id = create_resp.json()["experiment_id"]

    # 2. Tenant Alpha can see it in their experiment list
    alpha_list = client_alpha.get("/api/v1/experiments")
    assert alpha_list.status_code == 200
    alpha_exp_ids = [e["experiment_id"] for e in alpha_list.json()]
    assert exp_id in alpha_exp_ids

    # 3. Tenant Beta DOES NOT see it in their experiment list
    beta_list = client_beta.get("/api/v1/experiments")
    assert beta_list.status_code == 200
    beta_exp_ids = [e["experiment_id"] for e in beta_list.json()]
    assert exp_id not in beta_exp_ids

    # 4. Direct GET /experiments/{exp_id} by Tenant Beta returns HTTP 404
    beta_get = client_beta.get(f"/api/v1/experiments/{exp_id}")
    assert beta_get.status_code == 404, f"Expected 404 for cross-tenant access, got {beta_get.status_code}"

    # 5. Direct GET /experiments/{exp_id}/results by Tenant Beta returns HTTP 404
    beta_results = client_beta.get(f"/api/v1/experiments/{exp_id}/results")
    assert beta_results.status_code == 404

    # 6. Direct GET /experiments/{exp_id}/provenance by Tenant Beta returns HTTP 404
    beta_prov = client_beta.get(f"/api/v1/experiments/{exp_id}/provenance")
    assert beta_prov.status_code == 404


def test_api_experiment_lifecycle_and_results(client_alpha: TestClient):
    """
    Verify complete experiment lifecycle through FastAPI:
    QUEUED -> RUNNING -> COMPLETED, representations, TOST equivalence, RSI, provenance, exports.
    """
    payload = {
        "name": "API Full Lifecycle Integration Test",
        "start_date": "2021-01-01",
        "end_date": "2021-06-30",
        "use_fast_synthetic": True,
        "global_seed": 42,
        "analysis_spec": {
            "harmonic_period_days": 365.25,
            "min_observations": 4,
            "bootstrap_replications": 25,
            "prot_threshold": 0.010,
            "operational_phase_cutoff": 0.05,
        },
    }
    create_resp = client_alpha.post("/api/v1/experiments", json=payload)
    assert create_resp.status_code == 202
    exp_id = create_resp.json()["experiment_id"]

    # Poll status until terminal state
    max_wait_seconds = 180
    t_start = time.time()
    terminal_state = None
    while time.time() - t_start < max_wait_seconds:
        status_resp = client_alpha.get(f"/api/v1/experiments/{exp_id}/status")
        assert status_resp.status_code == 200
        st = status_resp.json()["status"]
        if st in ("COMPLETED", "FAILED", "CANCELLED"):
            terminal_state = st
            break
        time.sleep(1.0)

    assert terminal_state == "COMPLETED", f"Experiment ended in {terminal_state}"

    # Query Results
    res_resp = client_alpha.get(f"/api/v1/experiments/{exp_id}/results")
    assert res_resp.status_code == 200
    res = res_resp.json()

    # Verify 5 representations
    assert "representations" in res
    assert len(res["representations"]) == 5
    for rep_id in ("REP_0", "REP_1", "REP_2", "REP_3", "REP_4"):
        assert rep_id in res["representations"]
        rep = res["representations"][rep_id]
        assert rep["status"] == "SUCCESS"
        assert rep["regional_trend"] is not None

    # Verify TOST and comparisons
    assert "comparisons" in res
    assert len(res["comparisons"]) == 4
    for comp_id in ("REP_0_vs_REP_1", "REP_0_vs_REP_2", "REP_0_vs_REP_3", "REP_0_vs_REP_4"):
        assert comp_id in res["comparisons"]
        comp = res["comparisons"][comp_id]
        assert comp["status"] == "SUCCESS"
        assert comp["stability_status"] in ("HIGHLY_STABLE", "STABLE", "CONDITIONALLY_STABLE", "UNSTABLE")
        assert comp["tost_result"] is not None
        assert "tost_p_value" in comp["tost_result"]

    # Verify RSI Option A
    assert "rsi" in res and res["rsi"] is not None
    assert 0.0 <= res["rsi"]["rsi_final"] <= 1.0
    assert res["rsi"]["coverage_ratio"] == 1.0

    # Verify Multidimensional Attribution
    assert "multidimensional_attribution" in res and res["multidimensional_attribution"] is not None
    attr = res["multidimensional_attribution"]
    assert attr["dominant_dimension"] in ("temporal_aggregation", "spatial_coarsening", "co_equal", "unavailable")

    # Verify Provenance
    prov_resp = client_alpha.get(f"/api/v1/experiments/{exp_id}/provenance")
    assert prov_resp.status_code == 200
    prov = prov_resp.json()
    assert len(prov["canonical_sha256"]) == 64
    assert prov["source_provenance"]["dataset_provider"] is not None

    # Verify Exports
    json_export = client_alpha.get(f"/api/v1/experiments/{exp_id}/export?format=json")
    assert json_export.status_code == 200
    assert "application/json" in json_export.headers["content-type"]

    csv_export = client_alpha.get(f"/api/v1/experiments/{exp_id}/export?format=csv")
    assert csv_export.status_code == 200
    assert "text/csv" in csv_export.headers["content-type"]
    assert "comparison_id" in csv_export.text
