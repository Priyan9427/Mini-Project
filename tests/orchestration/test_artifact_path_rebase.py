"""Disposable-database rehearsal tests for artifact path rebasing.

The repository release database is never opened. Every fixture is created under
``tmp_path``.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase

REPO_ROOT = Path(__file__).resolve().parents[2]
TENANT = "tenant_alpha"
EXPERIMENT = "exp-rebase"
PAYLOAD = b"rebase-artifact-payload"
LEGACY_PREFIX = r"C:\Users\someone\Desktop\Mini-Project\data\artifacts"


def _build(tmp_path: Path) -> tuple[ExperimentDatabase, Path]:
    db = ExperimentDatabase(
        db_path=tmp_path / "rebase.db",
        artifact_dir=tmp_path / "artifacts",
    )
    db.save_experiment_init(
        build_experiment_manifest(experiment_id=EXPERIMENT),
        tenant_id=TENANT,
    )
    path = db.get_tenant_artifact_dir(TENANT, EXPERIMENT) / "dataset.bin"
    path.write_bytes(PAYLOAD)
    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO result_artifacts (
                artifact_id, experiment_id, associated_id, artifact_type,
                file_path, file_size_bytes, sha256_checksum, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                "art_rebase_1",
                EXPERIMENT,
                "REP_0",
                "rebase_test",
                f"{LEGACY_PREFIX}\\{TENANT}\\{EXPERIMENT}\\dataset.bin",
                len(PAYLOAD),
                hashlib.sha256(PAYLOAD).hexdigest(),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
    return db, path


def _stored(db: ExperimentDatabase) -> str:
    with db.get_connection() as conn:
        return conn.execute(
            "SELECT file_path FROM result_artifacts WHERE artifact_id = 'art_rebase_1';"
        ).fetchone()[0]


def _rows(db: ExperimentDatabase) -> int:
    with db.get_connection() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM result_artifacts;").fetchone()[0])


def _reopened(db: ExperimentDatabase) -> ExperimentDatabase:
    return ExperimentDatabase(
        db_path=db.db_path,
        artifact_dir=db.artifact_dir,
        migration_policy="manual",
        initialize=False,
    )


def test_dry_run_reports_plan_without_writing(tmp_path: Path):
    db, _path = _build(tmp_path)
    before = _stored(db)
    report = _reopened(db).rebase_artifact_paths(dry_run=True)
    assert report["rows"] == 1
    assert report["planned_updates"] == 1
    assert report["updated"] == 0
    assert report["backup"] is None
    assert _stored(db) == before


def test_apply_rewrites_only_file_path_with_verified_backup(tmp_path: Path):
    db, path = _build(tmp_path)
    report = _reopened(db).rebase_artifact_paths(dry_run=False, backup_dir=tmp_path / "backup")

    assert report["updated"] == 1
    assert "error" not in report
    assert report["row_counts_preserved"] is True
    assert report["post_validation"]["integrity_check"] == "ok"
    assert report["post_validation"]["foreign_key_violations"] == 0
    assert _stored(db) == f"{TENANT}/{EXPERIMENT}/dataset.bin"
    assert _rows(db) == 1

    backup = Path(report["backup"]["path"])
    assert backup.is_file()
    assert hashlib.sha256(backup.read_bytes()).hexdigest() == report["backup"]["sha256"]
    with sqlite3.connect(str(backup)) as conn:
        assert conn.execute(
            "SELECT file_path FROM result_artifacts WHERE artifact_id = 'art_rebase_1';"
        ).fetchone()[0].startswith(LEGACY_PREFIX)

    inventory = _reopened(db).verify_artifact_inventory(check_hashes=False)
    assert inventory["verified"] == 1
    assert path.read_bytes() == PAYLOAD


def test_missing_file_fails_closed_without_backup_or_write(tmp_path: Path):
    db, path = _build(tmp_path)
    path.unlink()
    before = _stored(db)
    report = _reopened(db).rebase_artifact_paths(dry_run=False, backup_dir=tmp_path / "backup")
    assert report["error"]
    assert report["updated"] == 0
    assert report["backup"] is None
    assert _stored(db) == before


def test_partial_mode_rewrites_only_verified_rows(tmp_path: Path):
    db, path = _build(tmp_path)
    with db.get_connection() as conn:
        conn.execute(
            """
            INSERT INTO result_artifacts (
                artifact_id, experiment_id, associated_id, artifact_type,
                file_path, file_size_bytes, sha256_checksum, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                "art_rebase_missing",
                EXPERIMENT,
                "REP_1",
                "rebase_test",
                f"{LEGACY_PREFIX}\\{TENANT}\\{EXPERIMENT}\\missing.bin",
                10,
                "0" * 64,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()

    report = _reopened(db).rebase_artifact_paths(
        dry_run=False,
        backup_dir=tmp_path / "backup",
        require_all=False,
    )
    assert report["updated"] == 1
    assert report["failures"][0]["artifact_id"] == "art_rebase_missing"
    assert _stored(db) == f"{TENANT}/{EXPERIMENT}/dataset.bin"
    with sqlite3.connect(str(db.db_path)) as conn:
        missing = conn.execute(
            "SELECT file_path FROM result_artifacts WHERE artifact_id = 'art_rebase_missing';"
        ).fetchone()[0]
    assert missing.startswith(LEGACY_PREFIX)


def _run_cli(tmp_path: Path, *extra_args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    return subprocess.run(
        [
            sys.executable,
            "scripts/rebase_artifact_paths.py",
            "--db-path",
            str(tmp_path / "rebase.db"),
            "--artifact-dir",
            str(tmp_path / "artifacts"),
            *extra_args,
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_dry_run_flag_reports_plan_without_writing(tmp_path: Path):
    db, _path = _build(tmp_path)
    before = _stored(db)
    proc = _run_cli(tmp_path, "--dry-run", "--json")
    assert proc.returncode == 0, proc.stderr + proc.stdout
    report = json.loads(proc.stdout)
    assert report["rows"] == 1
    assert report["planned_updates"] == 1
    assert report["updated"] == 0
    assert report["backup"] is None
    assert _stored(db) == before


def test_cli_rejects_conflicting_apply_and_dry_run_flags(tmp_path: Path):
    db, _path = _build(tmp_path)
    before = _stored(db)
    proc = _run_cli(tmp_path, "--apply", "--dry-run")
    assert proc.returncode == 2
    assert "not allowed with argument" in proc.stderr
    assert _stored(db) == before
    assert not (tmp_path / "backup").exists()
