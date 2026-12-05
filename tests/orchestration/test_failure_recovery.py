"""
Unit and integration tests for Failure Handling, Error Recovery, and Cooperative Cancellation.
"""

from pathlib import Path
import pytest
import xarray as xr

from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_corrupt_baseline_dataset_fails_gracefully(tmp_path: Path):
    """Verify that an invalid baseline dataset (missing 'sst' variable) fails gracefully with explicit diagnostics."""
    db_file = tmp_path / "test_corrupt.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    manifest = build_experiment_manifest(experiment_id="exp_corrupt_test")
    # Dataset missing 'sst'
    corrupt_ds = xr.Dataset(coords={"time": [1], "lat": [10.0], "lon": [85.0]})

    runner = ExperimentRunner(db=db, artifact_dir=art_dir)
    result = runner.run_experiment(manifest=manifest, baseline_ds=corrupt_ds)

    assert result.summary.lifecycle_state == LifecycleState.FAILED
    assert result.summary.is_full_success is False
    assert len(result.summary.error_details) > 0
    assert "sst" in result.summary.error_details[0]

    # No fake uncertainty or representations created
    assert len(result.representations) == 0


def test_cooperative_cancellation_during_execution(tmp_path: Path):
    """Verify that a cancel callback triggers clean transition to CANCELLED."""
    db_file = tmp_path / "test_cancel.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    manifest = build_experiment_manifest(experiment_id="exp_cancel_test")
    ds = create_synthetic_oisst_dataset(num_days=10)

    # Cancel check triggers immediately after validation
    runner = ExperimentRunner(db=db, artifact_dir=art_dir)
    result = runner.run_experiment(
        manifest=manifest,
        baseline_ds=ds,
        cancel_check=lambda: True,  # Signal immediate cancel
    )

    assert result.summary.lifecycle_state == LifecycleState.CANCELLED
    assert result.summary.is_full_success is False

    # Check lifecycle events contain CANCELLED
    states = [e.new_state for e in result.lifecycle_history]
    assert LifecycleState.CANCELLED in states


def test_partial_scientific_failure_handling(tmp_path: Path, monkeypatch):
    """
    Simulate a failure in one representation (e.g., REP_3 fails).
    Verify that:
    1. Successful representations (REP_0, REP_1, REP_2, REP_4) succeed.
    2. REP_3 is explicitly recorded with status='FAILED' and error message.
    3. Comparisons involving REP_3 (REP_0 vs REP_3) fail with diagnostic error message.
    4. Failed comparison has NO stability label.
    5. Experiment is NOT marked as full success; is_partial_scientific_failure is True.
    """
    db_file = tmp_path / "test_partial.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    spec = AnalysisSpecification(min_observations=4, bootstrap_replications=10)
    manifest = build_experiment_manifest(
        experiment_id="exp_partial_test",
        start_date="2021-01-01",
        end_date="2021-06-30",
        analysis_spec=spec,
    )
    ds = create_synthetic_oisst_dataset(num_days=180)

    import oceanx.oceanx_engine.orchestration.runner as runner_mod

    # Patch build_representation so REP_3 fails intentionally
    orig_build = runner_mod.build_representation

    def mock_build(baseline_ds, rep_id, study_period=None):
        if rep_id == "REP_3":
            raise RuntimeError("Simulated spatial coarsening failure for REP_3")
        return orig_build(baseline_ds, rep_id=rep_id, study_period=study_period)

    monkeypatch.setattr(runner_mod, "build_representation", mock_build)

    runner = ExperimentRunner(db=db, artifact_dir=art_dir)
    result = runner.run_experiment(manifest=manifest, baseline_ds=ds)

    # Overall state should be FAILED (not COMPLETED)
    assert result.summary.lifecycle_state == LifecycleState.FAILED
    assert result.summary.is_full_success is False
    assert result.summary.is_partial_scientific_failure is True

    # Check representations
    assert result.representations["REP_0"].status == "SUCCESS"
    assert result.representations["REP_1"].status == "SUCCESS"
    assert result.representations["REP_2"].status == "SUCCESS"
    assert result.representations["REP_3"].status == "FAILED"
    assert "Simulated spatial coarsening failure" in result.representations["REP_3"].error_message
    assert result.representations["REP_4"].status == "SUCCESS"

    # Check comparisons
    assert result.comparisons["REP_0_vs_REP_1"].status == "SUCCESS"
    assert result.comparisons["REP_0_vs_REP_3"].status == "FAILED"
    assert "One or both representations failed" in result.comparisons["REP_0_vs_REP_3"].error_message
    assert result.comparisons["REP_0_vs_REP_3"].stability_classification is None
