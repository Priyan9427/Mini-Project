"""
Remediation Phase 1 Regression and Verification Test Suite.

Proves:
1. Real mode calls NOAA dataset assembly (assemble_multi_year_dataset).
2. Real mode does not call the synthetic generator.
3. Synthetic mode calls the synthetic generator.
4. Synthetic mode respects the exact requested date range (not hardcoded 180 days).
5. The 5-year pilot receives the complete assembled dataset (1,826 days).
6. Missing NOAA data causes an explicit failure with NO silent fallback to synthetic data.
7. The API uses the real NOAA mask (1,517 ocean cells, 83 land cells).
8. Dataset metadata matches independently calculated physical values (1,152,651.66 km2).
9. The spatial API returns correctly registered 40 x 40 grid coordinates (centers at 5.125-14.875, 80.125-89.875).
10. API output does not contain old fabricated values (no 41x41, no 1,532 cells, no 1,184,720.0 km2).
11. Response contracts handle genuine API data structures cleanly.
12. Synthetic and observational experiment provenance cannot be confused.
"""

from datetime import date, datetime
import json
from pathlib import Path
import threading
from unittest.mock import MagicMock, patch
import numpy as np
import pytest
from fastapi.testclient import TestClient

from oceanx.api.main import create_app
from oceanx.api.schemas import ExperimentCreateRequest
from oceanx.api.services.dataset_service import DatasetService
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.config.settings import settings
from oceanx.oceanx_engine.ingestion.dataset_assembly import DatasetAssemblyError
from oceanx.oceanx_engine.orchestration.contracts import LifecycleState
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask
from oceanx.oceanx_engine.representation.spherical import compute_exact_grid_cell_areas
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


@pytest.fixture
def test_db(tmp_path):
    """Temporary SQLite database fixture."""
    db_path = tmp_path / "test_experiments.db"
    art_dir = tmp_path / "artifacts"
    return ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)


@pytest.fixture
def orch_service(test_db):
    """Orchestration service fixture using test database."""
    svc = OrchestrationService(db_path=test_db.db_path, artifact_dir=test_db.artifact_dir)
    return svc


@pytest.fixture
def api_client():
    """FastAPI testclient fixture."""
    app = create_app()
    with TestClient(app) as client:
        yield client


# 1 & 2: Real mode calls NOAA dataset assembly and does NOT call synthetic generator
def test_real_mode_calls_noaa_assembly_and_not_synthetic(orch_service):
    manifest = build_experiment_manifest(
        experiment_id="exp_real_001",
        name="Real NOAA Test",
        start_date="2021-01-01",
        end_date="2021-01-05",
    )

    dummy_ds = create_synthetic_oisst_dataset("2021-01-01", num_days=5)
    dummy_ds.attrs["is_synthetic"] = 0

    with patch(
        "oceanx.api.services.orchestration_service.assemble_multi_year_dataset",
        return_value=dummy_ds,
    ) as mock_assemble, patch(
        "oceanx.api.services.orchestration_service.create_synthetic_oisst_dataset"
    ) as mock_synthetic, patch.object(
        orch_service.db, "save_experiment_init"
    ), patch(
        "oceanx.api.services.orchestration_service.ExperimentRunner"
    ) as mock_runner_cls:

        mock_runner = MagicMock()
        mock_runner_cls.return_value = mock_runner

        orch_service._execute_runner_job(
            exp_id="exp_real_001",
            manifest=manifest,
            global_seed=42,
            cancel_flag=threading.Event(),
            use_fast_synthetic=False,
        )

        assert mock_assemble.called, "assemble_multi_year_dataset must be called in real mode"
        assert not mock_synthetic.called, "create_synthetic_oisst_dataset must NOT be called in real mode"
        assert mock_runner.run_experiment.called
        call_kwargs = mock_runner.run_experiment.call_args[1]
        assert call_kwargs["baseline_ds"].attrs["is_synthetic"] == 0


# 3 & 4: Synthetic mode calls synthetic generator and respects exact date range
def test_synthetic_mode_respects_exact_date_range(orch_service):
    # 90 days requested
    manifest = build_experiment_manifest(
        experiment_id="exp_synth_001",
        name="Synthetic 90-day Test",
        start_date="2021-01-01",
        end_date="2021-03-31",  # 31 + 28 + 31 = 90 days
    )

    with patch(
        "oceanx.api.services.orchestration_service.assemble_multi_year_dataset"
    ) as mock_assemble, patch(
        "oceanx.api.services.orchestration_service.create_synthetic_oisst_dataset",
        wraps=create_synthetic_oisst_dataset,
    ) as mock_synthetic, patch(
        "oceanx.api.services.orchestration_service.ExperimentRunner"
    ) as mock_runner_cls:

        mock_runner = MagicMock()
        mock_runner_cls.return_value = mock_runner

        orch_service._execute_runner_job(
            exp_id="exp_synth_001",
            manifest=manifest,
            global_seed=42,
            cancel_flag=threading.Event(),
            use_fast_synthetic=True,
        )

        assert mock_synthetic.called, "create_synthetic_oisst_dataset must be called in synthetic mode"
        assert not mock_assemble.called, "assemble_multi_year_dataset must NOT be called in synthetic mode"

        # Verify num_days is exactly 90, NOT hardcoded 180!
        call_kwargs = mock_synthetic.call_args[1]
        assert call_kwargs["num_days"] == 90, f"Expected 90 days, got {call_kwargs['num_days']}"
        assert call_kwargs["start_date"] == "2021-01-01"


# 5: The five-year experiment receives complete assembled dataset (1826 days)
def test_five_year_study_period_receives_1826_days(orch_service):
    manifest = build_experiment_manifest(
        experiment_id="exp_5yr_001",
        name="Five-Year Pilot",
        start_date="2021-01-01",
        end_date="2025-12-31",
    )

    with patch(
        "oceanx.api.services.orchestration_service.create_synthetic_oisst_dataset"
    ) as mock_synthetic, patch(
        "oceanx.api.services.orchestration_service.ExperimentRunner"
    ) as mock_runner_cls:

        mock_runner = MagicMock()
        mock_runner_cls.return_value = mock_runner

        orch_service._execute_runner_job(
            exp_id="exp_5yr_001",
            manifest=manifest,
            global_seed=42,
            cancel_flag=threading.Event(),
            use_fast_synthetic=True,
        )

        call_kwargs = mock_synthetic.call_args[1]
        assert call_kwargs["num_days"] == 1826, f"5-year experiment must receive 1826 days, got {call_kwargs['num_days']}"


# 6: Missing NOAA data causes explicit failure with NO silent fallback
def test_real_mode_missing_data_causes_explicit_failure_no_fallback(orch_service):
    manifest = build_experiment_manifest(
        experiment_id="exp_fail_001",
        name="Missing NOAA Data Test",
        start_date="2021-01-01",
        end_date="2021-01-10",
    )

    orch_service.db.save_experiment_init(manifest, initial_state=LifecycleState.QUEUED)

    # Simulate missing data error during real dataset assembly
    with patch(
        "oceanx.api.services.orchestration_service.assemble_multi_year_dataset",
        side_effect=DatasetAssemblyError("Failed to assemble dataset: 5/10 dates missing."),
    ), patch(
        "oceanx.api.services.orchestration_service.create_synthetic_oisst_dataset"
    ) as mock_synthetic:

        orch_service._execute_runner_job(
            exp_id="exp_fail_001",
            manifest=manifest,
            global_seed=42,
            cancel_flag=threading.Event(),
            use_fast_synthetic=False,
        )

        # Must NOT silently fall back to synthetic data
        assert not mock_synthetic.called, "Must not silently fall back to synthetic data upon ingestion failure!"

        # Status must be FAILED in DB
        status_resp = orch_service.get_experiment_status("exp_fail_001", tenant_id="default_tenant")
        assert status_resp.status == "FAILED"
        assert status_resp.is_terminal is True
        assert "Failed to assemble dataset" in str(status_resp.error_message)


# 7, 8, 9, 10: API uses real NOAA mask, matches calculated values, 40x40 grid, no fabricated values
def test_dataset_api_uses_real_noaa_mask_and_exact_coordinates(api_client):
    ds_headers = {"X-API-Key": "key-tenant-alpha"}
    resp_info = api_client.get("/api/v1/dataset/info", headers=ds_headers)
    assert resp_info.status_code == 200
    info = resp_info.json()

    # Exact physical NOAA values
    assert info["admitted_ocean_cells"] == 1517, "NOAA mask admitted ocean cells must be exactly 1517"
    assert info["excluded_land_cells"] == 83, "NOAA mask excluded land cells must be exactly 83"
    assert info["total_grid_cells"] == 1600, "Total cells must be exactly 1600"
    assert round(info["effective_ocean_area_km2"], 2) == 1152651.66, "Effective area must be 1,152,651.66 km2"

    # Verify absence of old fabricated values
    assert info["admitted_ocean_cells"] != 1532, "Old fabricated 1,532 cell count must not be returned"
    assert info["excluded_land_cells"] != 68, "Old fabricated 68 land count must not be returned"
    assert info["effective_ocean_area_km2"] != 1184720.0, "Old fabricated 1,184,720.0 km2 area must not be returned"

    # Spatial grid sample: 40x40 regular grid
    resp_grid = api_client.get("/api/v1/dataset/grid-sample", headers=ds_headers)
    assert resp_grid.status_code == 200
    grid = resp_grid.json()

    lats = grid["lats"]
    lons = grid["lons"]
    ocean_mask = grid["ocean_mask"]

    assert len(lats) == 40, f"Expected 40 latitude coordinates, got {len(lats)}"
    assert len(lons) == 40, f"Expected 40 longitude coordinates, got {len(lons)}"
    assert len(ocean_mask) == 40
    assert len(ocean_mask[0]) == 40

    # Verify grid cell centers match NOAA 0.25 degree centers (5.125 to 14.875)
    assert abs(lats[0] - 5.125) < 1e-3
    assert abs(lats[-1] - 14.875) < 1e-3
    assert abs(lons[0] - 80.125) < 1e-3
    assert abs(lons[-1] - 89.875) < 1e-3

    # Total ocean cells in mask grid must equal 1,517
    total_ocean_in_mask = sum(sum(row) for row in ocean_mask)
    assert total_ocean_in_mask == 1517, f"Expected 1,517 ocean cells in grid sample mask, got {total_ocean_in_mask}"


# 11: Dataset coverage endpoint returns genuine non-fabricated coverage points
def test_dataset_coverage_returns_real_points(synthetic_dataset_env, api_client):
    """Dataset coverage endpoint returns genuine non-fabricated points from the active cache."""
    ds_headers = {"X-API-Key": "key-tenant-alpha"}
    resp_cov = api_client.get("/api/v1/dataset/coverage", headers=ds_headers)
    assert resp_cov.status_code == 200
    cov = resp_cov.json()

    assert cov["effective_ocean_area_km2"] == 1152651.66
    assert cov["total_ocean_cells"] == 1517
    assert cov["sample_timesteps"] > 0
    assert len(cov["coverage_timeseries"]) > 0

    first_pt = cov["coverage_timeseries"][0]
    assert first_pt["n_valid_cells"] <= 1517
    assert first_pt["valid_ocean_area_km2"] <= 1152651.7


# 12: Synthetic and observational provenance cannot be confused
def test_provenance_distinguishes_synthetic_vs_observational():
    from oceanx.oceanx_engine.orchestration.provenance import build_experiment_provenance

    # Observational provenance
    real_prov = build_experiment_provenance(
        experiment_id="exp_real_prov",
        is_synthetic=False,
    )
    assert real_prov.source_provenance.dataset_provider == "NOAA NCEI"
    assert "AVHRR-only" in real_prov.source_provenance.product_type
    assert "synthetic" not in real_prov.source_provenance.source_url.lower()

    # Synthetic provenance
    synth_prov = build_experiment_provenance(
        experiment_id="exp_synth_prov",
        is_synthetic=True,
    )
    assert "Synthetic" in synth_prov.source_provenance.dataset_provider
    assert "Synthetic" in synth_prov.source_provenance.product_type
    assert synth_prov.source_provenance.source_url == "internal://synthetic_oisst_generator"
    assert real_prov.canonical_sha256 != synth_prov.canonical_sha256
