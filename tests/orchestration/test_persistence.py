"""
Unit tests for SQLite WAL Persistence Engine and Artifact Metadata Storage.
"""

from pathlib import Path
import tempfile
import pytest

from oceanx.oceanx_engine.analysis.contracts import (
    HACInferenceResult,
    PairedInferenceResult,
    RegionalTimeSeriesResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.orchestration.contracts import (
    ArtifactMetadata,
    ComparisonExecutionResult,
    ExperimentExecutionSummary,
    LifecycleEvent,
    LifecycleState,
    RepresentationExecutionResult,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase


@pytest.fixture
def temp_db(tmp_path: Path):
    """Fixture providing an isolated temporary ExperimentDatabase."""
    db_file = tmp_path / "test_oceanx.db"
    art_dir = tmp_path / "artifacts"
    return ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)


def test_sqlite_wal_mode_and_schema_initialization(temp_db: ExperimentDatabase):
    """Verify that database is created with WAL journal mode and schema tables exist."""
    with temp_db.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("PRAGMA journal_mode;")
        row = cursor.fetchone()
        assert row[0].lower() == "wal"

        cursor.execute("PRAGMA foreign_keys;")
        assert cursor.fetchone()[0] == 1

        # Check tables
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = {r[0] for r in cursor.fetchall()}
        assert "experiments" in tables
        assert "lifecycle_events" in tables
        assert "representations" in tables
        assert "comparisons" in tables
        assert "result_artifacts" in tables
        assert "schema_version" in tables


def test_experiment_save_and_lifecycle_history(temp_db: ExperimentDatabase):
    """Test saving an experiment and recording sequential lifecycle events."""
    manifest = build_experiment_manifest(experiment_id="exp_persist_01", name="Persistence Test")
    temp_db.save_experiment_init(manifest, initial_state=LifecycleState.CREATED, global_seed=42)

    exp_row = temp_db.get_experiment_summary("exp_persist_01", tenant_id="default_tenant")
    assert exp_row is not None
    assert exp_row["experiment_id"] == "exp_persist_01"
    assert exp_row["status"] == "CREATED"
    assert exp_row["global_seed"] == 42

    # Add lifecycle events
    e1 = LifecycleEvent(
        event_id="ev_01",
        timestamp_utc="2026-11-16T10:00:00Z",
        previous_state=LifecycleState.CREATED,
        new_state=LifecycleState.VALIDATING,
        event_type="VALIDATION_START",
        diagnostic_info={"step": 1},
    )
    temp_db.record_lifecycle_event("exp_persist_01", e1)

    e2 = LifecycleEvent(
        event_id="ev_02",
        timestamp_utc="2026-11-16T10:01:00Z",
        previous_state=LifecycleState.VALIDATING,
        new_state=LifecycleState.RUNNING,
        event_type="RUNNING_START",
        diagnostic_info={"step": 2},
    )
    temp_db.record_lifecycle_event("exp_persist_01", e2)

    # Verify status updated
    updated_exp = temp_db.get_experiment_summary("exp_persist_01", tenant_id="default_tenant")
    assert updated_exp["status"] == "RUNNING"

    history = temp_db.get_experiment_lifecycle_history("exp_persist_01", tenant_id="default_tenant")
    assert len(history) == 2
    assert history[0].new_state == LifecycleState.VALIDATING
    assert history[1].new_state == LifecycleState.RUNNING


def test_representation_and_comparison_persistence(temp_db: ExperimentDatabase):
    """Test persisting representation and comparison execution results."""
    manifest = build_experiment_manifest(experiment_id="exp_persist_02")
    temp_db.save_experiment_init(manifest, initial_state=LifecycleState.RUNNING)

    rep_cfg = manifest.representations["REP_0"]
    hac_mock = HACInferenceResult(
        rep_id="REP_0",
        trend=0.045,
        hac_se=0.005,
        t_stat=9.0,
        p_value=0.0001,
        ci_90_lower=0.036,
        ci_90_upper=0.054,
        ci_95_lower=0.035,
        ci_95_upper=0.055,
        bandwidth_lags=7,
        bandwidth_rule="frequency_aware",
        degrees_of_freedom=1822,
        effective_sample_size=1800.0,
        amplitude=1.2,
        amplitude_se=0.04,
        phase_radians=0.85,
        phase_se=0.03,
        rmse=0.25,
        r_squared=0.88,
    )
    reg_mock = RegionalTimeSeriesResult(
        rep_id="REP_0",
        n_timesteps=1826,
        mean_sst=28.5,
        min_sst=26.0,
        max_sst=31.0,
        std_sst=1.1,
        mean_valid_ocean_area_km2=500000.0,
        effective_ocean_area_km2=510000.0,
        mean_coverage_percentage=98.5,
    )

    rep_res = RepresentationExecutionResult(
        rep_id="REP_0",
        status="SUCCESS",
        config=rep_cfg,
        validation_passed=True,
        regional_summary=reg_mock,
        hac_inference=hac_mock,
    )
    temp_db.save_representation_result("exp_persist_02", rep_res)

    # Comparison result
    paired_mock = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.045,
        trend_alternative=0.043,
        delta_trend=-0.002,
        paired_se=0.001,
        covariance=0.00002,
        correlation=0.92,
        independent_se_diff=0.006,
        paired_ci_90_lower=-0.0036,
        paired_ci_90_upper=-0.0004,
        paired_ci_95_lower=-0.0040,
        paired_ci_95_upper=0.0000,
        method="Paired MBB",
    )
    stab_mock = StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        delta_trend=-0.002,
        prot_threshold=0.010,
        status=StabilityStatus.STABLE,
        paired_ci_90=(-0.0036, -0.0004),
        paired_ci_95=(-0.0040, 0.0000),
        tost_p_value=0.001,
        is_directional_reversal=False,
        justification="90% paired CI strictly within [-0.010, +0.010]",
    )

    comp_res = ComparisonExecutionResult(
        comparison_id="REP_0_vs_REP_1",
        baseline_id="REP_0",
        alternative_id="REP_1",
        changed_dimension="temporal_resolution",
        fixed_dimensions={"spatial_resolution": 0.25},
        status="SUCCESS",
        paired_inference=paired_mock,
        stability_classification=stab_mock,
    )
    temp_db.save_comparison_result("exp_persist_02", comp_res)

    # Check persistence in DB
    with temp_db.get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT rep_id, regional_trend, hac_se FROM representations WHERE experiment_id = ?;", ("exp_persist_02",))
        row_rep = cursor.fetchone()
        assert row_rep["rep_id"] == "REP_0"
        assert abs(row_rep["regional_trend"] - 0.045) < 1e-5

        cursor.execute("SELECT comparison_id, delta_trend, stability_status FROM comparisons WHERE experiment_id = ?;", ("exp_persist_02",))
        row_comp = cursor.fetchone()
        assert row_comp["comparison_id"] == "REP_0_vs_REP_1"
        assert row_comp["stability_status"] == "STABLE"


def test_artifact_metadata_persistence(temp_db: ExperimentDatabase):
    """Test saving and retrieving artifact metadata."""
    artifact = ArtifactMetadata(
        artifact_id="art_rep0_nc",
        experiment_id="exp_persist_03",
        associated_id="REP_0",
        artifact_type="netcdf_dataset",
        file_path=str(temp_db.artifact_dir / "default_tenant" / "exp_persist_03" / "REP_0.nc"),
        file_size_bytes=2048000,
        sha256_checksum="abcdef1234567890",
        created_at_utc="2026-11-16T12:00:00Z",
    )
    manifest = build_experiment_manifest(experiment_id="exp_persist_03")
    temp_db.save_experiment_init(manifest)
    temp_db.save_artifact_metadata(artifact)

    artifacts = temp_db.get_experiment_artifacts("exp_persist_03", tenant_id="default_tenant")
    assert len(artifacts) == 1
    assert artifacts[0].artifact_id == "art_rep0_nc"
    assert artifacts[0].file_size_bytes == 2048000
