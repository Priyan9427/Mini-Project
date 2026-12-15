"""
Tenant-Aware Artifact Isolation and CWE-22 Path Traversal Prevention Test Suite.
Verifies Phase 5 remediation of SEC-MED-01.

Covers:
- get_tenant_artifact_dir path containment and directory traversal rejection
- Artifact writes routed to data/artifacts/<tenant_id>/<experiment_id>/
- Cross-tenant artifact isolation in persistence and runner layers
- Safe, idempotent migration of legacy unpartitioned artifacts
"""

import gc
from pathlib import Path
import pytest

from oceanx.oceanx_engine.orchestration.contracts import ArtifactMetadata
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner


@pytest.fixture
def temp_db_and_artifacts(tmp_path):
    db_path = tmp_path / "test_experiments.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_path, artifact_dir=art_dir)
    yield db, art_dir
    gc.collect()


def test_tenant_artifact_dir_traversal_rejection(temp_db_and_artifacts):
    """Path traversal payloads in tenant_id or experiment_id must raise ValueError."""
    db, _ = temp_db_and_artifacts

    traversal_tenants = ["../../etc", "..\\..\\windows", "tenant/subtenant", "../evil"]
    for evil in traversal_tenants:
        with pytest.raises(ValueError, match="forbidden traversal sequences|Invalid characters"):
            db.get_tenant_artifact_dir(evil, "exp-123")

    traversal_exps = ["../../evil_exp", "..\\..\\system32", "exp/subexp", ""]
    for evil_exp in traversal_exps:
        with pytest.raises(ValueError):
            db.get_tenant_artifact_dir("tenant_alpha", evil_exp)


def test_tenant_artifact_directory_partitioning(temp_db_and_artifacts):
    """Artifact directories must be partitioned by tenant_id."""
    db, art_dir = temp_db_and_artifacts

    dir_alpha = db.get_tenant_artifact_dir("tenant_alpha", "exp-alpha-001")
    dir_beta = db.get_tenant_artifact_dir("tenant_beta", "exp-beta-001")

    assert dir_alpha == (art_dir / "tenant_alpha" / "exp-alpha-001").resolve()
    assert dir_beta == (art_dir / "tenant_beta" / "exp-beta-001").resolve()
    assert dir_alpha.exists()
    assert dir_beta.exists()


def test_runner_saves_artifacts_in_tenant_partition(temp_db_and_artifacts):
    """ExperimentRunner must save artifacts in the authenticated tenant's directory."""
    db, art_dir = temp_db_and_artifacts

    # Insert parent experiment record for foreign key integrity
    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO experiments (experiment_id, tenant_id, name, manifest_hash, status, global_seed, manifest_json, created_at_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            ("exp-100", "tenant_alpha", "Test Exp", "hash_test", "RUNNING", 42, "{}", "2026-01-01T00:00:00Z"),
        )
        conn.commit()

    runner = ExperimentRunner(db=db, artifact_dir=art_dir, tenant_id="tenant_alpha")
    meta = runner._save_artifact(
        experiment_id="exp-100",
        associated_id="REP_0",
        artifact_type="test_data",
        filename="test_file.txt",
        save_fn=lambda p: p.write_text("tenant alpha content"),
    )

    expected_path = (art_dir / "tenant_alpha" / "exp-100" / "test_file.txt").resolve()
    assert meta.file_path == "tenant_alpha/exp-100/test_file.txt"
    assert (art_dir / meta.file_path).resolve() == expected_path
    assert expected_path.exists()
    assert expected_path.read_text() == "tenant alpha content"


def test_cross_tenant_artifact_query_isolation(temp_db_and_artifacts):
    """get_result_artifacts must return empty list when queried by an unauthorized tenant."""
    db, art_dir = temp_db_and_artifacts

    # Create dummy experiment record under tenant_alpha
    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO experiments (experiment_id, tenant_id, name, manifest_hash, status, global_seed, manifest_json, created_at_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            ("exp-alpha-200", "tenant_alpha", "Alpha Exp", "hash123", "COMPLETED", 42, "{}", "2026-01-01T00:00:00Z"),
        )
        conn.commit()

    # Save artifact
    art = ArtifactMetadata(
        artifact_id="art-1",
        experiment_id="exp-alpha-200",
        associated_id="REP_0",
        artifact_type="netcdf",
        file_path=str(art_dir / "tenant_alpha" / "exp-alpha-200" / "data.nc"),
        file_size_bytes=100,
        sha256_checksum="abc12345",
        created_at_utc="2026-01-01T00:00:00Z",
    )
    db.save_artifact_metadata(art)

    # Tenant Alpha can access its own artifacts
    alpha_artifacts = db.get_experiment_artifacts("exp-alpha-200", tenant_id="tenant_alpha")
    assert len(alpha_artifacts) == 1

    # Tenant Beta querying Tenant Alpha's experiment gets empty list
    beta_artifacts = db.get_experiment_artifacts("exp-alpha-200", tenant_id="tenant_beta")
    assert len(beta_artifacts) == 0


def test_idempotent_legacy_migration(temp_db_and_artifacts):
    """Legacy unpartitioned artifacts must be idempotently migrated to tenant partition."""
    db, art_dir = temp_db_and_artifacts

    # Setup legacy flat artifact directory
    legacy_dir = art_dir / "exp-legacy-300"
    legacy_dir.mkdir(parents=True, exist_ok=True)
    legacy_file = legacy_dir / "output.txt"
    legacy_file.write_text("legacy payload")

    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO experiments (experiment_id, tenant_id, name, manifest_hash, status, global_seed, manifest_json, created_at_utc)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            ("exp-legacy-300", "tenant_gamma", "Legacy Exp", "hash456", "COMPLETED", 42, "{}", "2026-01-01T00:00:00Z"),
        )
        conn.commit()

    # Run migration
    res1 = db.migrate_legacy_artifacts()
    assert res1["migrated"] == 1
    assert not legacy_dir.exists()

    migrated_file = art_dir / "tenant_gamma" / "exp-legacy-300" / "output.txt"
    assert migrated_file.exists()
    assert migrated_file.read_text() == "legacy payload"

    # Second run should be a clean no-op
    res2 = db.migrate_legacy_artifacts()
    assert res2["migrated"] == 0
