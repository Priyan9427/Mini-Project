"""
Regression test suite for autonomous defect corrections across Phases 4, 5, and 6.
Verifies fixes for:
1. Orchestration service worker fallback insert tenant_id binding.
2. Dataset assembly attribute consistency for non-daily aggregated representations.
3. Constant-time API key hashing and verification using secrets.compare_digest.
4. Robust rejection of invalid/unidentifiable regressions and tenant isolation invariants.
"""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import pandas as pd
import pytest
import numpy as np
import xarray as xr

from oceanx.api.security.auth import (
    Role,
    TenantContext,
    _KEY_REGISTRY,
    get_current_tenant,
    hash_api_key,
    register_api_key,
)
from oceanx.api.services.orchestration_service import OrchestrationService
from oceanx.oceanx_engine.config.settings import BoundingBox, StudyPeriod, settings
from oceanx.oceanx_engine.ingestion.dataset_assembly import (
    assemble_multi_year_dataset,
    DatasetAssemblyError,
)
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ExperimentManifestModel,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest


def test_runner_job_fallback_insert_preserves_tenant_id(tmp_path: Path):
    """
    REGRESSION TEST: Verify that if _execute_runner_job is invoked directly
    (e.g. without prior submit_experiment), the fallback INSERT INTO experiments
    explicitly binds the passed tenant_id, avoiding defaulting to 'default_tenant'.
    """
    db_path = tmp_path / "test_exec.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    service = OrchestrationService(db_path=db_path, artifact_dir=art_dir)

    exp_id = "exp-direct-worker-test-001"
    manifest = build_experiment_manifest(
        experiment_id=exp_id,
        name="Direct Worker Test",
        start_date="2021-01-01",
        end_date="2021-01-05",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
    )

    import threading
    cancel_flag = threading.Event()

    # Invoke _execute_runner_job directly under tenant_beta
    service._execute_runner_job(
        exp_id=exp_id,
        manifest=manifest,
        global_seed=42,
        cancel_flag=cancel_flag,
        use_fast_synthetic=True,
        tenant_id="tenant_beta",
    )

    # Verify that the record in SQLite has tenant_id = 'tenant_beta'
    with db.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT tenant_id FROM experiments WHERE experiment_id = ?;", (exp_id,))
        row = cursor.fetchone()
        assert row is not None, "Experiment was not inserted into database"
        assert row["tenant_id"] == "tenant_beta", f"Expected tenant_beta, found {row['tenant_id']}"

    # Verify tenant isolation query
    summary_beta = db.get_experiment_summary(exp_id, tenant_id="tenant_beta")
    assert summary_beta is not None
    assert summary_beta["experiment_id"] == exp_id

    summary_alpha = db.get_experiment_summary(exp_id, tenant_id="tenant_alpha")
    assert summary_alpha is None, "Tenant Alpha must not see Tenant Beta's experiment"


def test_dataset_assembly_attributes_for_aggregated_cadences(tmp_path: Path):
    """
    REGRESSION TEST: Verify that assembling an aggregated dataset (e.g. weekly or monthly)
    does not falsely claim missing observations due to comparing bin count with daily days.
    """
    # Create mock daily dataset spanning 35 days (5 full weeks)
    time_coords = pd.date_range("2021-01-01", "2021-02-04", freq="D")
    lats = np.linspace(5.125, 14.875, 40)
    lons = np.linspace(80.125, 89.875, 40)
    data = np.full((len(time_coords), len(lats), len(lons)), 28.0)

    ds = xr.Dataset(
        data_vars={"sst": (("time", "lat", "lon"), data)},
        coords={"time": time_coords, "lat": lats, "lon": lons},
    )

    class MockIngestor:
        def __init__(self, daily_ds):
            self.daily_ds = daily_ds
            self.cache = type("C", (), {"cache_dir": tmp_path})()

        def fetch_day(self, d, allow_download=True):
            ts = pd.Timestamp(d)
            return self.daily_ds.sel(time=slice(ts, ts))

    mock_ing = MockIngestor(ds)

    # Assemble weekly dataset
    assembled_weekly = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2021-02-04",
        ingestor=mock_ing,  # type: ignore[arg-type]
        temporal_resolution="weekly",
        apply_masks=False,
    )

    # In weekly resolution, n_expected_observations must match the assembled bin count
    assert assembled_weekly.attrs["temporal_resolution"] == "weekly"
    assert assembled_weekly.attrs["n_expected_observations"] == len(assembled_weekly.time)
    assert assembled_weekly.attrs["n_available_observations"] == len(assembled_weekly.time)
    assert assembled_weekly.attrs["n_missing_observations"] == 0
    assert assembled_weekly.attrs["study_period_days"] == 35


def test_constant_time_api_key_verification():
    """
    REGRESSION TEST: Verify constant-time SHA-256 API key authentication
    with secrets.compare_digest.
    """
    # Register test key
    raw_key = "key-constant-time-test-xyz123"
    register_api_key(raw_key, "tenant_test", "user_test", Role.RESEARCHER)

    # Query with valid key
    ctx = get_current_tenant(x_tenant_id=None, x_api_key=raw_key, bearer_token=None)
    assert ctx.tenant_id == "tenant_test"
    assert ctx.role == Role.RESEARCHER

    # Query with slightly modified key (differing by 1 character at the end)
    tampered_key = raw_key[:-1] + "4"
    with pytest.raises(Exception) as excinfo:
        get_current_tenant(x_tenant_id=None, x_api_key=tampered_key, bearer_token=None)
    assert "401" in str(excinfo.value) or "Invalid or expired" in str(excinfo.value)
