"""End-to-end API proof for an explicit nested spatial-subdomain experiment.

Runs only against an isolated temporary database and the explicit fast-synthetic
provider. The test proves the full path: request validation, manifest
persistence, subdomain materialization, paired inference, API result exposure,
and scientific-provenance-identical replay.
"""

from __future__ import annotations

from pathlib import Path
import time

from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.orchestration.contracts import ExperimentManifestModel
from oceanx.oceanx_engine.representation.subdomain import format_spatial_subdomain_rep_id

SUBDOMAIN = {"lat_min": 6.0, "lat_max": 12.0, "lon_min": 82.0, "lon_max": 88.0}
SUB_ID = format_spatial_subdomain_rep_id(SUBDOMAIN)


@pytest.fixture
def subdomain_client(tmp_path: Path):
    app = create_app()
    orch_service = OrchestrationService(
        db_path=tmp_path / "subdomain_e2e.db",
        artifact_dir=tmp_path / "subdomain_artifacts",
    )
    app.dependency_overrides[exp_routes.get_orchestration_service] = lambda: orch_service
    try:
        headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}
        with TestClient(app, headers=headers) as client:
            yield client, orch_service
    finally:
        app.dependency_overrides.clear()
        orch_service.shutdown(wait=True)


def _wait_for_terminal(client: TestClient, experiment_id: str, timeout_s: float) -> dict:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        response = client.get(f"/api/v1/experiments/{experiment_id}/status")
        assert response.status_code == 200, response.text
        status = response.json()
        if status["is_terminal"]:
            return status
        time.sleep(0.25)
    raise AssertionError(f"Experiment {experiment_id} did not reach a terminal state")


def test_nested_subdomain_experiment_end_to_end(subdomain_client):
    client, orch_service = subdomain_client
    payload = {
        "name": "Nested subdomain E2E",
        "start_date": "2021-01-01",
        "end_date": "2021-06-30",
        "lat_min": 5.0,
        "lat_max": 15.0,
        "lon_min": 80.0,
        "lon_max": 90.0,
        "use_fast_synthetic": True,
        "temporal_resolutions": [],
        "spatial_resolutions": [],
        "sampling_densities": [],
        "spatial_subdomains": [SUBDOMAIN],
        "analysis_spec": {
            "harmonic_period_days": 365.25,
            "min_observations": 4,
            "bootstrap_replications": 10,
            "prot_threshold": 0.010,
            "operational_phase_cutoff": 0.05,
            "evaluate_seasonal_diagnostic": False,
        },
        "global_seed": 42,
    }

    submission = client.post("/api/v1/experiments", json=payload)
    assert submission.status_code == 202, submission.text
    experiment_id = submission.json()["experiment_id"]

    terminal = _wait_for_terminal(client, experiment_id, timeout_s=120.0)
    assert terminal["status"] == "COMPLETED", terminal
    assert terminal["error_message"] is None

    summary = client.get(f"/api/v1/experiments/{experiment_id}").json()
    assert summary["is_full_success"] is True
    assert summary["is_partial_scientific_failure"] is False

    # Persisted manifest round-trips the explicit subdomain and its role.
    with orch_service.db.get_connection() as conn:
        row = conn.execute(
            "SELECT manifest_json FROM experiments WHERE experiment_id = ?;",
            (experiment_id,),
        ).fetchone()
    assert row is not None
    manifest = ExperimentManifestModel.model_validate_json(row["manifest_json"])
    assert set(manifest.representations) == {"REP_0", SUB_ID}
    persisted = manifest.representations[SUB_ID].representation
    assert persisted.bounding_box == SUBDOMAIN
    assert persisted.dimension_role == "spatial_subdomain"
    assert persisted.temporal_resolution == "daily"
    assert persisted.spatial_resolution == 0.25
    assert len(manifest.comparisons) == 1
    assert manifest.comparisons[0].changed_dimension == "spatial_subdomain"

    # Results expose both representations and a nested-support paired summary.
    results = client.get(f"/api/v1/experiments/{experiment_id}/results")
    assert results.status_code == 200, results.text
    body = results.json()
    assert set(body["representations"]) == {"REP_0", SUB_ID}
    for detail in body["representations"].values():
        assert detail["status"] == "SUCCESS"
        assert detail["regional_trend"] is not None

    comparison = body["comparisons"][f"REP_0_vs_{SUB_ID}"]
    assert comparison["changed_dimension"] == "spatial_subdomain"
    assert comparison["status"] == "SUCCESS"
    support = comparison["paired_support_summary"]
    assert support["support_relationship"] == "nested_subdomain"
    assert support["shared_unique_ocean_cells"] > 0
    assert support["shared_cell_day_observations"] > 0

    # Scientific provenance-identical replay of the subdomain experiment.
    replay = client.post(f"/api/v1/experiments/{experiment_id}/replay")
    assert replay.status_code == 200, replay.text
    replay_body = replay.json()
    assert replay_body["replay_status"] == "VERIFIED", replay_body
    assert replay_body["manifest_hash_verified"] is True
    assert replay_body["scientific_provenance_verified"] is True
    assert (
        replay_body["replay_scientific_provenance_sha256"]
        == replay_body["expected_scientific_provenance_sha256"]
    )
