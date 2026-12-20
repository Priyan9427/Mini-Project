"""Regression coverage for the explicit database migration policy (Task 11).

Verifies that:
- startup/construction never silently upgrades an existing database under the
  production ``manual`` policy;
- the explicit migration entry point reports versions, validates, backs up,
  migrates transactionally, and re-validates;
- failed backups prevent migration;
- the durable backup location stays inside the persistent ``data`` directory;
- the CLI surfaces success and failure with correct exit codes.

Every database is created inside ``tmp_path``. The production database is never
opened.
"""

import contextlib
import json
from pathlib import Path
import sqlite3

import pytest

from oceanx.oceanx_engine.orchestration.persistence import (
    ExperimentDatabase,
    MigrationBackupError,
    SchemaMigrationRequiredError,
    resolve_migration_policy,
)
from oceanx.oceanx_engine.orchestration import migrate as migrate_cli


_V4_TABLES = (
    "evidence_configurations",
    "evidence_validation_history",
    "experiment_evidence_links",
)
_V5_TABLES = ("transformation_records",)
_V6_TABLES = ("controlled_investigations", "controlled_investigation_runs")


def _connect_read_only(db_path: Path) -> sqlite3.Connection:
    uri = db_path.resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=30.0)


def _schema_versions(db_path: Path):
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        return [
            int(row[0])
            for row in conn.execute("SELECT version FROM schema_version ORDER BY version;").fetchall()
        ]


def _drop_schema_after(db_path: Path, version: int) -> None:
    tables = []
    if version < 6:
        tables.extend(_V6_TABLES)
    if version < 5:
        tables.extend(_V5_TABLES)
    if version < 4:
        tables.extend(_V4_TABLES)
    with sqlite3.connect(str(db_path), timeout=30.0) as conn:
        conn.execute("PRAGMA foreign_keys = OFF;")
        for table in tables:
            conn.execute(f'DROP TABLE IF EXISTS "{table}";')
        conn.execute("DELETE FROM schema_version WHERE version > ?;", (version,))
        conn.commit()


def _make_v3_database(db_path: Path, artifact_dir: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    ExperimentDatabase(db_path=db_path, artifact_dir=artifact_dir)
    _drop_schema_after(db_path, 3)
    with sqlite3.connect(str(db_path), timeout=30.0) as conn:
        conn.execute(
            """
            INSERT INTO experiments (
                experiment_id, tenant_id, name, manifest_hash, status, is_full_success,
                is_partial_scientific_failure, created_at_utc, global_seed, manifest_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                "exp-policy-1",
                "tenant_alpha",
                "policy-fixture",
                "a" * 64,
                "COMPLETED",
                1,
                0,
                "2026-11-25T10:00:00+00:00",
                42,
                "{}",
            ),
        )
        conn.commit()
    assert _schema_versions(db_path) == [1, 2, 3]


def _experiment_ids(db_path: Path):
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        return [str(row[0]) for row in conn.execute("SELECT experiment_id FROM experiments;")]


def test_policy_defaults_to_auto_in_development(monkeypatch):
    monkeypatch.setenv("OCEANX_DEV_MODE", "1")
    monkeypatch.delenv("OCEANX_DB_MIGRATION_POLICY", raising=False)
    assert resolve_migration_policy() == "auto"


def test_policy_defaults_to_manual_in_production(monkeypatch):
    monkeypatch.delenv("OCEANX_DEV_MODE", raising=False)
    monkeypatch.delenv("OCEANX_DB_MIGRATION_POLICY", raising=False)
    monkeypatch.delenv("OCEANX_ENFORCE_TEST_ISOLATION", raising=False)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert resolve_migration_policy() == "manual"


def test_policy_env_override_and_validation(monkeypatch):
    monkeypatch.setenv("OCEANX_DB_MIGRATION_POLICY", "manual")
    assert resolve_migration_policy() == "manual"
    monkeypatch.setenv("OCEANX_DB_MIGRATION_POLICY", "nonsense")
    with pytest.raises(ValueError, match="Invalid database migration policy"):
        resolve_migration_policy()


def test_manual_policy_refuses_pending_upgrade_without_touching_data(tmp_path):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    with pytest.raises(SchemaMigrationRequiredError, match="explicit migration"):
        ExperimentDatabase(
            db_path=db_path,
            artifact_dir=artifacts,
            migration_policy="manual",
        )

    assert _schema_versions(db_path) == [1, 2, 3]
    assert _experiment_ids(db_path) == ["exp-policy-1"]
    assert not (db_path.parent / "backups").exists()


def test_explicit_migration_upgrades_disposable_database(tmp_path):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    database = ExperimentDatabase(
        db_path=db_path,
        artifact_dir=artifacts,
        migration_policy="manual",
        initialize=False,
    )
    report = database.migrate_explicit()

    assert report["migrated"] is True
    assert report["source_schema_version"] == 3
    assert report["target_schema_version"] == 8
    assert _schema_versions(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert _experiment_ids(db_path) == ["exp-policy-1"]
    assert report["pre_validation"]["integrity_check"] == "ok"
    assert report["post_validation"]["integrity_check"] == "ok"
    assert report["post_validation"]["foreign_key_violations"] == 0
    backup = report["backup"]
    assert backup is not None
    assert Path(backup["path"]).exists()
    assert Path(backup["metadata_path"]).exists()
    metadata = json.loads(Path(backup["metadata_path"]).read_text(encoding="utf-8"))
    assert metadata["sha256"] == backup["sha256"]
    assert metadata["source_schema_version"] == 3
    assert metadata["target_schema_version"] == 8


def test_explicit_migration_dry_run_does_not_modify(tmp_path):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    database = ExperimentDatabase(
        db_path=db_path,
        artifact_dir=artifacts,
        migration_policy="manual",
        initialize=False,
    )
    report = database.migrate_explicit(dry_run=True)

    assert report["dry_run"] is True
    assert report["would_migrate"] is True
    assert report["migrated"] is False
    assert _schema_versions(db_path) == [1, 2, 3]
    assert not (db_path.parent / "backups").exists()


def test_explicit_migration_reports_already_current(tmp_path):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    report = ExperimentDatabase(
        db_path=db_path,
        artifact_dir=artifacts,
        migration_policy="manual",
        initialize=False,
    ).migrate_explicit()

    assert report["migrated"] is False
    assert report["source_schema_version"] == 8
    assert report["target_schema_version"] == 8
    assert report["backup"] is None


def test_failed_backup_prevents_migration(tmp_path, monkeypatch):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    def _fail_copy(self, destination):  # noqa: ARG001
        raise sqlite3.OperationalError("disk I/O error (simulated)")

    monkeypatch.setattr(ExperimentDatabase, "_copy_database_via_backup_api", _fail_copy)

    database = ExperimentDatabase(
        db_path=db_path,
        artifact_dir=artifacts,
        migration_policy="manual",
        initialize=False,
    )
    with pytest.raises(MigrationBackupError, match="disk I/O error"):
        database.migrate_explicit()

    assert _schema_versions(db_path) == [1, 2, 3]
    assert _experiment_ids(db_path) == ["exp-policy-1"]


def test_backup_directory_stays_inside_data_volume(tmp_path):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    database = ExperimentDatabase(
        db_path=db_path,
        artifact_dir=artifacts,
        migration_policy="manual",
        initialize=False,
    )
    assert database._resolve_backup_directory() == db_path.parent / "backups" / db_path.stem


def test_unwritable_backup_target_fails_closed(tmp_path):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)
    blocker = tmp_path / "blocked"
    blocker.write_text("not a directory", encoding="utf-8")

    database = ExperimentDatabase(
        db_path=db_path,
        artifact_dir=artifacts,
        backup_dir=blocker / "nested",
        migration_policy="manual",
        initialize=False,
    )
    with pytest.raises(MigrationBackupError):
        database.migrate_explicit()
    assert _schema_versions(db_path) == [1, 2, 3]


def test_cli_migrates_and_reports_json(tmp_path, capsys):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    exit_code = migrate_cli.main(
        [
            "--db-path",
            str(db_path),
            "--artifact-dir",
            str(artifacts),
            "--json",
        ]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["migrated"] is True
    assert payload["source_schema_version"] == 3
    assert _schema_versions(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]


def test_cli_dry_run_reports_without_modifying(tmp_path, capsys):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    exit_code = migrate_cli.main(
        ["--db-path", str(db_path), "--artifact-dir", str(artifacts), "--dry-run", "--json"]
    )

    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["would_migrate"] is True
    assert _schema_versions(db_path) == [1, 2, 3]


def test_cli_surfaces_validation_failure(tmp_path, capsys):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.write_bytes(b"this is not a sqlite database")

    exit_code = migrate_cli.main(["--db-path", str(db_path), "--json"])

    assert exit_code == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["error_type"] == "MigrationValidationError"


def test_cli_usage_error_exits_64_without_touching_database(tmp_path, capsys):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    with pytest.raises(SystemExit) as excinfo:
        migrate_cli.main(["--unknown-option"])

    assert excinfo.value.code == migrate_cli.EXIT_USAGE == 64
    assert _schema_versions(db_path) == [1, 2, 3]


def test_cli_maps_sqlite_error_to_migration_failure(tmp_path, capsys, monkeypatch):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    def _boom(self, cursor):
        raise sqlite3.OperationalError("injected schema failure")

    monkeypatch.setattr(ExperimentDatabase, "_apply_schema_v5", _boom)

    exit_code = migrate_cli.main(
        ["--db-path", str(db_path), "--artifact-dir", str(artifacts), "--json"]
    )

    assert exit_code == migrate_cli.EXIT_MIGRATION_FAILED == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["error_type"] == "OperationalError"
    assert _schema_versions(db_path) == [1, 2, 3]
    assert any((tmp_path / "data" / "backups").rglob("*.db"))


def test_cli_surfaces_post_commit_artifact_errors_as_attention(tmp_path, capsys, monkeypatch):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    def _artifact_errors(self):
        return {
            "migrated": 0,
            "skipped": 1,
            "files_migrated": 0,
            "rows_updated": 0,
            "errors": ["injected artifact reconciliation failure"],
        }

    monkeypatch.setattr(ExperimentDatabase, "migrate_legacy_artifacts", _artifact_errors)

    exit_code = migrate_cli.main(
        ["--db-path", str(db_path), "--artifact-dir", str(artifacts), "--json"]
    )

    assert exit_code == migrate_cli.EXIT_POST_MIGRATION_ATTENTION == 3
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["migration_ok"] is True
    assert payload["post_migration_attention"] is True
    assert payload["error_type"] == "ArtifactMigrationIncomplete"
    assert "injected artifact reconciliation failure" in payload["error"]
    assert _schema_versions(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]


def test_cli_keeps_unexpected_errors_distinct(tmp_path, capsys, monkeypatch):
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)

    def _unexpected(self, *, dry_run=False):
        raise RuntimeError("unexpected programmer failure")

    monkeypatch.setattr(ExperimentDatabase, "migrate_explicit", _unexpected)

    exit_code = migrate_cli.main(
        ["--db-path", str(db_path), "--artifact-dir", str(artifacts), "--json"]
    )

    assert exit_code == migrate_cli.EXIT_UNEXPECTED == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["error_type"] == "RuntimeError"
