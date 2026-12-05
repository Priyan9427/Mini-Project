"""Phase 4A researcher workspace API tests: overview, history pagination, metadata, and report preview."""

from pathlib import Path
from fastapi.testclient import TestClient

from oceanx.api.main import app
from oceanx.api.routes.experiments import reset_orchestration_service
from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.orchestration.worker import verify_manifest_canonical_hash


def _seed_tenant_experiments(db_path: Path, art_dir: Path) -> tuple[str, str]:
    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    ds = create_synthetic_oisst_dataset(num_days=90, start_date="2021-01-01")
    spec_a = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=10,
        prot_threshold=0.025,
        evaluate_seasonal_diagnostic=False,
    )
    m1 = build_experiment_manifest(
        experiment_id="exp_p4a_run_1",
        name="Alpha BoB Stability Run",
        description="Initial synthetic benchmark verification",
        research_question="Does warming persist under weekly and 50% subsampling?",
        start_date="2021-01-01",
        end_date="2021-03-31",
        analysis_spec=spec_a,
        temporal_resolutions=["weekly"],
        spatial_resolutions=[0.50],
        sampling_densities=[0.50],
        sampling_strategy="stratified_observation",
        sampling_seed=42,
    )
    ok_hash, _, _ = verify_manifest_canonical_hash(m1)
    assert ok_hash is True

    ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42, tenant_id="tenant_alpha").run_experiment(
        manifest=m1,
        baseline_ds=ds,
        tenant_id="tenant_alpha",
    )

    m2 = build_experiment_manifest(
        experiment_id="exp_p4a_run_2",
        name="Beta Coarsening Check",
        start_date="2021-01-01",
        end_date="2021-03-31",
        analysis_spec=spec_a,
        temporal_resolutions=[],
        spatial_resolutions=[0.50, 1.00],
        sampling_densities=[],
    )
    ok_hash_2, _, _ = verify_manifest_canonical_hash(m2)
    assert ok_hash_2 is True

    ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42, tenant_id="tenant_alpha").run_experiment(
        manifest=m2,
        baseline_ds=ds,
        tenant_id="tenant_alpha",
    )
    return m1.experiment_id, m2.experiment_id


def test_phase4a_workspace_history_and_report_endpoints(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OCEANX_DB_PATH", str(tmp_path / "p4a.db"))
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", str(tmp_path / "p4a_art"))
    reset_orchestration_service()

    exp1, exp2 = _seed_tenant_experiments(tmp_path / "p4a.db", tmp_path / "p4a_art")
    alpha_headers = {"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}
    beta_headers = {"X-API-Key": "key-tenant-beta", "X-Tenant-ID": "tenant_beta"}

    with TestClient(app) as client:
        # 1. Unauthenticated access rejected on protected endpoints
        assert client.get("/api/v1/experiments/workspace-summary").status_code == 401
        assert client.get("/api/v1/experiments/history").status_code == 401

        # 2. Dataset info requires auth and exposes Phase 4A dataset_id and gridded observation note
        assert client.get("/api/v1/dataset/info").status_code == 401
        ds_info = client.get("/api/v1/dataset/info", headers=alpha_headers)
        assert ds_info.status_code == 200
        assert ds_info.json()["dataset_id"] == "noaa_oisst_v21_bob"
        assert "Unavailable" in ds_info.json()["observation_level_note"]

        # 3. Workspace summary returns authoritative counts & latest scientific metrics
        ws = client.get("/api/v1/experiments/workspace-summary", headers=alpha_headers)
        assert ws.status_code == 200
        ws_data = ws.json()
        assert ws_data["experiments"]["total"] == 2
        assert ws_data["experiments"]["completed"] == 2
        assert ws_data["latest_scientific"]["experiment_id"] in (exp1, exp2)
        assert ws_data["latest_scientific"]["rsi_final"] is not None
        assert "in_situ_argo" in ws_data["unsupported_dimensions"]

        # 4. Paginated history supports search, sort, filtering, and tenant isolation
        h1 = client.get(
            "/api/v1/experiments/history",
            headers=alpha_headers,
            params={"search": "Alpha", "limit": 1, "offset": 0, "sort_by": "name", "sort_dir": "asc"},
        )
        assert h1.status_code == 200
        h1_json = h1.json()
        assert h1_json["total"] == 1
        assert len(h1_json["items"]) == 1
        assert h1_json["items"][0]["experiment_id"] == exp1
        assert h1_json["items"][0]["research_question"] == "Does warming persist under weekly and 50% subsampling?"
        assert h1_json["items"][0]["execution_mode"] == "synthetic"

        h_page = client.get("/api/v1/experiments/history", headers=alpha_headers, params={"limit": 1, "offset": 0})
        assert h_page.status_code == 200
        assert h_page.json()["total"] == 2
        assert h_page.json()["has_more"] is True

        h_beta = client.get("/api/v1/experiments/history", headers=beta_headers)
        assert h_beta.status_code == 200
        assert h_beta.json()["total"] == 0

        # Invalid pagination/filter rejected with 422
        assert client.get("/api/v1/experiments/history", headers=alpha_headers, params={"sort_by": "invalid"}).status_code == 422

        # 5. Report preview includes research_question, synthetic evidence label, and canonical provenance hash
        rep = client.get(f"/api/v1/experiments/{exp1}/report", headers=alpha_headers)
        assert rep.status_code == 200
        rep_json = rep.json()
        assert rep_json["execution_mode"] == "synthetic"
        assert "Does warming persist under weekly and 50% subsampling?" in rep_json["markdown"]
        assert "SYNTHETIC DEMONSTRATION BENCHMARK" in rep_json["markdown"]
        assert "multi_sensor_satellite" in rep_json["markdown"]

        # Cross-tenant report access blocked with 404
        assert client.get(f"/api/v1/experiments/{exp1}/report", headers=beta_headers).status_code == 404

    reset_orchestration_service()
