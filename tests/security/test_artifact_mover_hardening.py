"""Security and recovery tests for the legacy artifact mover.

Every artifact root and database is a disposable ``tmp_path`` fixture.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase

TENANT = "tenant_alpha"
EXPERIMENT = "exp-mover"
PAYLOAD = b"legacy-artifact-payload"


@pytest.fixture
def db(tmp_path: Path) -> ExperimentDatabase:
    database = ExperimentDatabase(
        db_path=tmp_path / "mover.db",
        artifact_dir=tmp_path / "artifacts",
    )
    database.save_experiment_init(
        build_experiment_manifest(experiment_id=EXPERIMENT),
        tenant_id=TENANT,
    )
    return database


def _legacy_file(db: ExperimentDatabase, name: str = "output.bin", payload: bytes = PAYLOAD) -> Path:
    legacy_dir = db.artifact_dir / EXPERIMENT
    legacy_dir.mkdir(parents=True, exist_ok=True)
    path = legacy_dir / name
    path.write_bytes(payload)
    return path


def _insert_reference(db: ExperimentDatabase, path: Path, payload: bytes = PAYLOAD) -> None:
    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO result_artifacts (
                artifact_id, experiment_id, associated_id, artifact_type,
                file_path, file_size_bytes, sha256_checksum, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                "art_mover_1",
                EXPERIMENT,
                "REP_0",
                "legacy_test",
                str(path.resolve()),
                len(payload),
                hashlib.sha256(payload).hexdigest(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()


def _stored_path(db: ExperimentDatabase) -> str:
    with db.get_connection() as conn:
        return conn.execute(
            "SELECT file_path FROM result_artifacts WHERE artifact_id = 'art_mover_1';"
        ).fetchone()[0]


def test_successful_migration_updates_row_to_portable_reference(db: ExperimentDatabase):
    source = _legacy_file(db)
    _insert_reference(db, source)

    result = db.migrate_legacy_artifacts()

    destination = db.artifact_dir / TENANT / EXPERIMENT / "output.bin"
    assert result["errors"] == []
    assert result["migrated"] == 1
    assert result["files_migrated"] == 1
    assert result["rows_updated"] == 1
    assert destination.read_bytes() == PAYLOAD
    assert not source.exists()
    assert _stored_path(db) == f"{TENANT}/{EXPERIMENT}/output.bin"


def test_second_run_is_a_clean_noop(db: ExperimentDatabase):
    source = _legacy_file(db)
    _insert_reference(db, source)
    db.migrate_legacy_artifacts()
    result = db.migrate_legacy_artifacts()
    assert result["migrated"] == 0
    assert result["errors"] == []
    assert _stored_path(db) == f"{TENANT}/{EXPERIMENT}/output.bin"


def test_identical_destination_is_reused_and_source_removed(db: ExperimentDatabase):
    source = _legacy_file(db)
    _insert_reference(db, source)
    destination = db.artifact_dir / TENANT / EXPERIMENT / source.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(PAYLOAD)

    result = db.migrate_legacy_artifacts()
    assert result["errors"] == []
    assert destination.read_bytes() == PAYLOAD
    assert not source.exists()
    assert _stored_path(db) == f"{TENANT}/{EXPERIMENT}/output.bin"


def test_conflicting_destination_is_never_overwritten(db: ExperimentDatabase):
    source = _legacy_file(db)
    _insert_reference(db, source)
    destination = db.artifact_dir / TENANT / EXPERIMENT / source.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(b"different-bytes")

    result = db.migrate_legacy_artifacts()
    assert result["errors"]
    assert "Checksum mismatch" in result["errors"][0]
    assert source.read_bytes() == PAYLOAD
    assert destination.read_bytes() == b"different-bytes"
    assert _stored_path(db) == str(source.resolve())


def test_unmapped_directory_is_preserved_under_unassigned(db: ExperimentDatabase):
    unknown = db.artifact_dir / "exp-unknown"
    unknown.mkdir()
    (unknown / "file.bin").write_bytes(PAYLOAD)

    result = db.migrate_legacy_artifacts()
    assert result["errors"] == []
    assert result["skipped"] == 1
    assert (db.artifact_dir / "unassigned" / "exp-unknown" / "file.bin").read_bytes() == PAYLOAD
    assert not unknown.exists()


def test_nested_directory_is_rejected_without_data_loss(db: ExperimentDatabase):
    source = _legacy_file(db)
    _insert_reference(db, source)
    nested = source.parent / "nested"
    nested.mkdir()
    (nested / "child.bin").write_bytes(b"child")

    result = db.migrate_legacy_artifacts()
    assert any("nested directory" in error for error in result["errors"])
    assert nested.exists()
    assert (db.artifact_dir / TENANT / EXPERIMENT / "output.bin").read_bytes() == PAYLOAD
    assert _stored_path(db) == f"{TENANT}/{EXPERIMENT}/output.bin"


def test_symlink_file_is_rejected_and_target_preserved(db: ExperimentDatabase, tmp_path: Path):
    source = _legacy_file(db)
    _insert_reference(db, source)
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"outside")
    link = source.parent / "link.bin"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation is not permitted on this host")

    result = db.migrate_legacy_artifacts()
    assert any("symlink or reparse" in error for error in result["errors"])
    assert link.exists()
    assert outside.read_bytes() == b"outside"
    assert (db.artifact_dir / TENANT / EXPERIMENT / "output.bin").read_bytes() == PAYLOAD
    assert _stored_path(db) == f"{TENANT}/{EXPERIMENT}/output.bin"


@pytest.mark.skipif(os.name != "nt", reason="NTFS junction test requires Windows")
def test_junction_experiment_directory_is_rejected(db: ExperimentDatabase, tmp_path: Path):
    outside = tmp_path / "outside-experiment"
    outside.mkdir()
    (outside / "secret.bin").write_bytes(b"secret")
    junction = db.artifact_dir / "exp-junction"
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(junction), str(outside)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.skip("junction creation is not permitted on this host")

    migration = db.migrate_legacy_artifacts()
    assert any("symlink or reparse" in error for error in migration["errors"])
    assert (outside / "secret.bin").read_bytes() == b"secret"
    assert (db.artifact_dir / "unassigned" / "exp-junction").exists() is False


def test_database_failure_preserves_sources_and_rolls_back_rows(db: ExperimentDatabase):
    source = _legacy_file(db)
    _insert_reference(db, source)
    with sqlite3.connect(str(db.db_path)) as conn:
        conn.execute(
            """
            CREATE TRIGGER fail_artifact_update
            BEFORE UPDATE ON result_artifacts
            BEGIN
                SELECT RAISE(ABORT, 'injected artifact update failure');
            END;
            """
        )
        conn.commit()

    result = db.migrate_legacy_artifacts()
    assert result["errors"]
    assert source.read_bytes() == PAYLOAD
    assert _stored_path(db) == str(source.resolve())

    # Recovery: removing the fault lets the idempotent rerun complete.
    with sqlite3.connect(str(db.db_path)) as conn:
        conn.execute("DROP TRIGGER fail_artifact_update;")
        conn.commit()
    retry = db.migrate_legacy_artifacts()
    assert retry["errors"] == []
    assert _stored_path(db) == f"{TENANT}/{EXPERIMENT}/output.bin"
    assert not source.exists()
