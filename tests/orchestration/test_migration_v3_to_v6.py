"""
Regression coverage for the SQLite schema v3 -> v7 migration.

Covers the production migration path, pre-migration backup creation and
verification, rollback on failure, and version-history guards. Every database
is created inside ``tmp_path``; the production database is never opened or
constructed through ``ExperimentDatabase``.
"""

import contextlib
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sqlite3
import threading

import pytest

from oceanx.oceanx_engine.orchestration.persistence import (
    ExperimentDatabase,
    MigrationBackupError,
    MigrationSchemaError,
    MigrationSourceChangedError,
    SchemaVersionMismatchError,
)


V3_SEED_TABLES = (
    "experiments",
    "lifecycle_events",
    "representations",
    "comparisons",
    "provenance_records",
    "result_artifacts",
    "validation_diagnostics",
    "replay_verifications",
)

V4_V6_TABLES = (
    "evidence_configurations",
    "evidence_validation_history",
    "experiment_evidence_links",
    "transformation_records",
    "controlled_investigations",
    "controlled_investigation_runs",
)

NAMED_INDEXES = (
    "idx_evcfg_tenant_hash",
    "idx_evcfg_tenant_parent",
    "idx_evval_tenant_cfg",
    "idx_evlink_exp",
    "idx_trans_tenant_parent",
    "idx_trans_tenant_dim",
    "idx_ctrl_inv_tenant",
    "idx_ctrl_runs_inv",
)

CRITICAL_COLUMNS = {
    "evidence_configurations": (
        "tenant_id",
        "config_id",
        "version",
        "config_hash",
        "representation_hash",
        "composition_hash",
        "latest_validation_outcome",
        "is_executable",
    ),
    "evidence_validation_history": (
        "validation_id",
        "config_id",
        "overall_outcome",
        "is_executable",
        "result_json",
        "validated_at_utc",
    ),
    "experiment_evidence_links": (
        "experiment_id",
        "rep_id",
        "config_id",
        "config_version",
        "validation_id",
        "linked_at_utc",
    ),
    "transformation_records": (
        "transformation_id",
        "parent_config_id",
        "output_config_id",
        "dimension",
        "canonical_sha256",
        "record_json",
    ),
    "controlled_investigations": (
        "investigation_id",
        "research_question",
        "execution_mode",
        "analysis_lock_sha256",
        "overall_stability",
        "rsi_score",
        "result_json",
    ),
    "controlled_investigation_runs": (
        "run_id",
        "investigation_id",
        "rep_id",
        "outcome_status",
        "attempt_count",
        "worker_id",
        "run_json",
    ),
}

_EXPERIMENT_A = "exp-0001"
_EXPERIMENT_B = "exp-0002"

_MANIFEST_JSON = (
    '{"region": "Bay of Bengal", "unit": "\u00b0C", "corridor": 0.01, '
    '"nested": {"levels": [1, 2, 3]}}'
)
_COMPARISON_JSON = (
    '{"note": "\u00e9quivalence", "delta": -0.0012345678901234, "flags": [true, false, null]}'
)
_PROVENANCE_JSON = '{"source": "NOAA OISST v2.1", "steps": ["ingest", "regress"]}'
_REPLAY_JSON = '{"parity": {"trend": 0.0123456789, "status": "STABLE"}}'


# ---------------------------------------------------------------------------
# Helpers (read-only inspection only)
# ---------------------------------------------------------------------------


def _connect_read_only(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)


def _table_rows(db_path: Path, table: str):
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        return [tuple(row) for row in conn.execute(f'SELECT * FROM "{table}" ORDER BY rowid;')]


def _version_rows(db_path: Path):
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        return [int(row[0]) for row in conn.execute("SELECT version FROM schema_version ORDER BY version;")]


def _table_names(db_path: Path):
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        return {
            str(row[0])
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%';"
            )
        }


def _index_names(db_path: Path):
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        return {
            str(row[0])
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND name NOT LIKE 'sqlite_%';"
            )
        }


def _columns(db_path: Path, table: str):
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        return {str(row[1]) for row in conn.execute(f'PRAGMA table_info("{table}");')}


def _foreign_keys(db_path: Path, table: str):
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        rows = conn.execute(f'PRAGMA foreign_key_list("{table}");').fetchall()
    keys = ("id", "seq", "table", "from", "to", "on_update", "on_delete", "match")
    return [dict(zip(keys, row)) for row in rows]


def _backup_dir_for(db_path: Path) -> Path:
    if db_path.parent.name.lower() == "data":
        # Durable in-volume location: the database's parent directory is the
        # persistent data root (``/app/data/backups`` in the container).
        return db_path.parent / "backups" / db_path.stem
    return db_path.parent / "migration_backups" / db_path.stem


def _dump(db_path: Path):
    return {table: _table_rows(db_path, table) for table in V3_SEED_TABLES}


_V6_ONLY_TABLES = ("controlled_investigation_runs", "controlled_investigations")
_V5_ONLY_TABLES = ("transformation_records",)
_V4_ONLY_TABLES = ("experiment_evidence_links", "evidence_validation_history", "evidence_configurations")


def _drop_schema_after(db_path: Path, version: int) -> None:
    """Remove the additive v4-v6 tables and recorded versions.

    Used with version 3 to build a genuine schema-v3 fixture. With version 5 the
    v5-era transformation table keeps the current v7 composite-key shape; the
    legacy single-key upgrade is covered separately by
    ``test_transformation_tenant_isolation.py``.
    """
    tables = []
    if version < 6:
        tables.extend(_V6_ONLY_TABLES)
    if version < 5:
        tables.extend(_V5_ONLY_TABLES)
    if version < 4:
        tables.extend(_V4_ONLY_TABLES)
    # idx_experiments_tenant_date was added in a later session on the v1-era
    # experiments table (which survives _drop_schema_after). DROP TABLE only
    # cascades to indexes on DROPPED tables, so explicitly drop this index
    # when rolling back past the version that introduced it.
    _LATE_INDEXES_ON_EARLY_TABLES = [
        "idx_experiments_tenant_date",
    ]
    with sqlite3.connect(str(db_path), timeout=30.0) as conn:
        conn.execute("PRAGMA foreign_keys = OFF;")
        for table in tables:
            conn.execute(f'DROP TABLE IF EXISTS "{table}";')
        if version < 8:
            for idx in _LATE_INDEXES_ON_EARLY_TABLES:
                conn.execute(f'DROP INDEX IF EXISTS "{idx}";')
        conn.execute("DELETE FROM schema_version WHERE version > ?;", (version,))
        conn.commit()


def _all_index_count(db_path: Path) -> int:
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        return int(
            conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'index';").fetchone()[0]
        )


def _make_v3_database(db_path: Path, artifact_dir: Path) -> None:
    """
    Build a genuine, populated schema-v3 database.

    The v1-v3 schema is produced by the production DDL, then the v4-v7 objects
    are removed. The resulting inventory is asserted against the historical
    Gate-0 observation (10 sqlite objects / 16 index objects).
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    ExperimentDatabase(db_path=db_path, artifact_dir=artifact_dir)
    _drop_schema_after(db_path, 3)

    assert _version_rows(db_path) == [1, 2, 3]
    assert _table_names(db_path) == {
        "schema_version",
        "experiments",
        "lifecycle_events",
        "representations",
        "comparisons",
        "provenance_records",
        "result_artifacts",
        "validation_diagnostics",
        "replay_verifications",
    }
    assert _all_index_count(db_path) == 21


def _seed_v3_rows(db_path: Path) -> None:
    """Insert representative historical records into every v1-v3 table."""
    conn = sqlite3.connect(str(db_path), timeout=30.0)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executemany(
            """
            INSERT INTO experiments (
                experiment_id, tenant_id, name, manifest_hash, status, is_full_success,
                is_partial_scientific_failure, created_at_utc, started_at_utc, completed_at_utc,
                duration_seconds, global_seed, manifest_json, error_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            [
                (
                    _EXPERIMENT_A, "tenant_alpha", "historical-alpha", "a" * 64, "COMPLETED", 1, 0,
                    "2026-11-25T10:00:00+00:00", "2026-11-25T10:01:00+00:00",
                    "2026-11-25T10:05:00+00:00", 240.5, 42, _MANIFEST_JSON, None,
                ),
                (
                    _EXPERIMENT_B, "tenant_beta", "historical-beta", "b" * 64, "FAILED", 0, 1,
                    "2026-11-26T08:00:00+00:00", "2026-11-26T08:01:00+00:00", None,
                    None, 42, _MANIFEST_JSON, "synthetic failure for coverage",
                ),
            ],
        )
        conn.executemany(
            """
            INSERT INTO lifecycle_events (
                event_id, experiment_id, timestamp_utc, previous_state, new_state,
                event_type, diagnostic_info_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            [
                ("evt-1", _EXPERIMENT_A, "2026-11-25T10:00:00+00:00", None, "SUBMITTED", "state", "{}"),
                ("evt-2", _EXPERIMENT_A, "2026-11-25T10:05:00+00:00", "RUNNING", "COMPLETED", "state", "{}"),
                ("evt-3", _EXPERIMENT_B, "2026-11-26T08:00:00+00:00", None, "SUBMITTED", "state", "{}"),
            ],
        )
        conn.executemany(
            """
            INSERT INTO representations (
                experiment_id, rep_id, status, validation_passed, regional_trend, hac_se,
                seasonal_amplitude, seasonal_phase_rad, config_json, result_json,
                provenance_hash, error_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            [
                (_EXPERIMENT_A, "1x1", "COMPLETED", 1, 0.0123, 0.0011, 0.21, 1.5707963,
                 '{"cell_deg": 1.0}', '{"rsi": 0.91}', "p" * 64, None),
                (_EXPERIMENT_A, "2x2", "COMPLETED", 1, 0.0121, 0.0013, 0.22, 1.5800000,
                 '{"cell_deg": 2.0}', '{"rsi": 0.88}', "q" * 64, None),
                (_EXPERIMENT_B, "4x4", "FAILED", 0, None, None, None, None,
                 '{"cell_deg": 4.0}', "{}", None, "insufficient ocean cells"),
            ],
        )
        conn.executemany(
            """
            INSERT INTO comparisons (
                experiment_id, comparison_id, baseline_id, alternative_id, changed_dimension,
                status, delta_trend, paired_se, tost_p_value, stability_status,
                is_directional_reversal, details_json, error_message
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            [
                (_EXPERIMENT_A, "cmp-1", "1x1", "2x2", "spatial",
                 "COMPLETED", -0.000234, 0.00021, 0.0123, "STABLE", 0, _COMPARISON_JSON, None),
                (_EXPERIMENT_A, "cmp-2", "1x1", "4x4", "spatial",
                 "COMPLETED", -0.000900, 0.00051, 0.0001, "UNSTABLE", 0,
                 '{"note": "equivalence", "delta": -0.1290}', None),
            ],
        )
        conn.executemany(
            """
            INSERT INTO provenance_records (
                experiment_id, record_type, canonical_sha256, provenance_json
            ) VALUES (?, ?, ?, ?);
            """,
            [
                (_EXPERIMENT_A, "experiment", "c" * 64, _PROVENANCE_JSON),
                (_EXPERIMENT_B, "experiment", "d" * 64, _PROVENANCE_JSON),
            ],
        )
        conn.executemany(
            """
            INSERT INTO result_artifacts (
                artifact_id, experiment_id, associated_id, artifact_type, file_path,
                file_size_bytes, sha256_checksum, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """,
            [
                ("art-1", _EXPERIMENT_A, "1x1", "netcdf", "tenant_alpha/exp-0001/1x1.nc",
                 2048, "e" * 64, "2026-11-25T10:05:00+00:00"),
                ("art-2", _EXPERIMENT_A, "2x2", "json", "tenant_alpha/exp-0001/2x2.json",
                 512, "f" * 64, "2026-11-25T10:05:00+00:00"),
                ("art-3", _EXPERIMENT_B, "4x4", "json", "tenant_beta/exp-0002/4x4.json",
                 128, "0" * 64, "2026-11-26T08:02:00+00:00"),
            ],
        )
        conn.executemany(
            """
            INSERT INTO validation_diagnostics (
                experiment_id, rep_id, check_name, passed, message, timestamp_utc
            ) VALUES (?, ?, ?, ?, ?, ?);
            """,
            [
                (_EXPERIMENT_A, "1x1", "min_ocean_cells", 1, "ok", "2026-11-25T10:02:00+00:00"),
                (_EXPERIMENT_A, "1x1", "coverage", 1, "ok", "2026-11-25T10:02:00+00:00"),
                (_EXPERIMENT_A, "2x2", "coverage", 1, "ok", "2026-11-25T10:02:00+00:00"),
                (_EXPERIMENT_B, "4x4", "min_ocean_cells", 0, "83 land cells", "2026-11-26T08:01:00+00:00"),
            ],
        )
        conn.execute(
            """
            INSERT INTO replay_verifications (
                replay_id, experiment_id, tenant_id, actor_user_id, replay_status,
                manifest_hash_verified, numerical_parity_verified, classification_parity_verified,
                max_numerical_diff, replay_provenance_sha256, details_json, executed_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            ("rep-1", _EXPERIMENT_A, "tenant_alpha", "auditor", "VERIFIED", 1, 1, 1,
             1.5e-12, "1" * 64, _REPLAY_JSON, "2026-11-26T09:00:00+00:00"),
        )
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def v3_env(tmp_path: Path):
    """A realistic populated schema-v3 database plus its artifact directory."""
    db_path = tmp_path / "data" / "oceanx_experiments.db"
    artifacts = tmp_path / "artifacts"
    _make_v3_database(db_path, artifacts)
    _seed_v3_rows(db_path)
    return db_path, artifacts


# ---------------------------------------------------------------------------
# Phase B: v3 -> v7 migration behaviour
# ---------------------------------------------------------------------------


def test_v3_to_v7_migration_preserves_every_record(v3_env):
    db_path, artifacts = v3_env
    before = _dump(db_path)

    db = ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    for table, rows in before.items():
        assert _table_rows(db_path, table) == rows, f"rows changed in {table}"
    assert db.last_migration_backup is not None
    assert db.last_migration_backup.source_schema_version == 3
    assert db.last_migration_backup.target_schema_version == 8


def test_v4_v5_v6_tables_columns_and_indexes_created(v3_env):
    db_path, artifacts = v3_env
    ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    tables = _table_names(db_path)
    for table in V4_V6_TABLES:
        assert table in tables

    for table, required in CRITICAL_COLUMNS.items():
        missing = sorted(set(required) - _columns(db_path, table))
        assert not missing, f"{table} missing columns {missing}"

    missing_indexes = sorted(set(NAMED_INDEXES) - _index_names(db_path))
    assert not missing_indexes, f"missing indexes {missing_indexes}"


def test_foreign_keys_declared_on_new_tables(v3_env):
    db_path, artifacts = v3_env
    ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    link_fks = _foreign_keys(db_path, "experiment_evidence_links")
    assert any(
        fk["table"] == "experiments"
        and fk["from"] == "experiment_id"
        and fk["to"] == "experiment_id"
        and fk["on_delete"].upper() == "CASCADE"
        for fk in link_fks
    )

    run_fks = _foreign_keys(db_path, "controlled_investigation_runs")
    assert any(
        fk["table"] == "controlled_investigations"
        and fk["from"] == "investigation_id"
        and fk["to"] == "investigation_id"
        and fk["on_delete"].upper() == "CASCADE"
        for fk in run_fks
    )

    replay_fks = _foreign_keys(db_path, "replay_verifications")
    assert any(fk["table"] == "experiments" for fk in replay_fks)


def test_reinitializing_v6_is_idempotent(v3_env):
    db_path, artifacts = v3_env
    ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    tables_before = _table_names(db_path)
    indexes_before = _index_names(db_path)
    rows_before = _dump(db_path)
    backup_dir = _backup_dir_for(db_path)
    backups_before = sorted(backup_dir.glob("*.db"))

    again = ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert again.last_migration_backup is None
    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert _table_names(db_path) == tables_before
    assert _index_names(db_path) == indexes_before
    assert _dump(db_path) == rows_before
    assert sorted(backup_dir.glob("*.db")) == backups_before


def test_failed_migration_rolls_back_pending_transaction_and_keeps_fixture(v3_env):
    db_path, artifacts = v3_env
    before = _dump(db_path)

    def _explode(self, cursor):  # noqa: ARG001 - signature must match _apply_schema_v5
        raise RuntimeError("injected failure during schema v5")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ExperimentDatabase, "_apply_schema_v5", _explode)
        with pytest.raises(RuntimeError, match="injected failure during schema v5"):
            ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    # Entire pending transaction rolled back: v4 schema must be absent as well.
    assert _version_rows(db_path) == [1, 2, 3]
    tables = _table_names(db_path)
    assert "evidence_configurations" not in tables
    assert "transformation_records" not in tables
    assert "controlled_investigations" not in tables
    assert _dump(db_path) == before

    # The rolled-back database still migrates cleanly afterwards.
    ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)
    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert _dump(db_path) == before


def test_fresh_database_initializes_without_backup(tmp_path):
    db_path = tmp_path / "fresh" / "oceanx_experiments.db"
    artifacts = tmp_path / "fresh_artifacts"

    db = ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert db.last_migration_backup is None
    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert not (db_path.parent / "migration_backups").exists()


def test_missing_schema_version_table_is_bootstrapped(tmp_path):
    db_path = tmp_path / "legacy" / "oceanx_experiments.db"
    artifacts = tmp_path / "legacy_artifacts"
    _make_v3_database(db_path, artifacts)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO experiments (
                experiment_id, tenant_id, name, manifest_hash, status, is_full_success,
                is_partial_scientific_failure, created_at_utc, global_seed, manifest_json
            ) VALUES ('legacy-1', 'default_tenant', 'pre-versioned', ?, 'COMPLETED', 1, 0, ?, 7, '{}');
            """,
            ("9" * 64, "2026-11-16T00:00:00+00:00"),
        )
        conn.execute("DROP TABLE schema_version;")

    db = ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert db.last_migration_backup is not None
    assert db.last_migration_backup.source_schema_version == 0
    assert _table_rows(db_path, "experiments")[0][0] == "legacy-1"


def test_future_schema_version_is_rejected(tmp_path):
    db_path = tmp_path / "future" / "oceanx_experiments.db"
    artifacts = tmp_path / "future_artifacts"
    ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            "INSERT INTO schema_version (version, applied_at_utc) VALUES (9, '2028-01-01T00:00:00+00:00');"
        )

    tables_before = _table_names(db_path)
    with pytest.raises(SchemaVersionMismatchError, match="newer than the supported"):
        ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8, 9]
    assert _table_names(db_path) == tables_before


def test_non_contiguous_version_history_is_rejected(v3_env):
    db_path, artifacts = v3_env
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("DELETE FROM schema_version WHERE version = 2;")

    before = _dump(db_path)
    with pytest.raises(SchemaVersionMismatchError, match="Non-contiguous"):
        ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert _version_rows(db_path) == [1, 3]
    assert "evidence_configurations" not in _table_names(db_path)
    assert _dump(db_path) == before


def test_missing_columns_in_same_named_table_abort_migration(tmp_path):
    db_path = tmp_path / "drift" / "oceanx_experiments.db"
    artifacts = tmp_path / "drift_artifacts"
    ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)
    _drop_schema_after(db_path, 5)
    assert _version_rows(db_path) == [1, 2, 3, 4, 5]
    with sqlite3.connect(str(db_path)) as conn:
        # Same-named table with the indexed columns present but other columns absent.
        conn.execute(
            """
            CREATE TABLE controlled_investigations (
                investigation_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                created_at_utc TEXT NOT NULL
            );
            """
        )

    with pytest.raises(MigrationSchemaError, match="controlled_investigations"):
        ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert _version_rows(db_path) == [1, 2, 3, 4, 5]
    assert "controlled_investigation_runs" not in _table_names(db_path)


# ---------------------------------------------------------------------------
# Phase C: pre-migration backup
# ---------------------------------------------------------------------------


def test_backup_created_only_for_real_upgrade_and_identifies_source(v3_env):
    db_path, artifacts = v3_env
    db = ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    backup = db.last_migration_backup
    assert backup is not None
    assert backup.backup_path.exists()
    assert backup.metadata_path.exists()
    assert "__v3_to_v8__" in backup.backup_path.name
    assert backup.source_schema_version == 3
    assert backup.target_schema_version == 8
    assert backup.size_bytes == backup.backup_path.stat().st_size
    assert backup.sha256 == hashlib.sha256(backup.backup_path.read_bytes()).hexdigest()

    # Stored inside the persistent data directory, not the ephemeral image layer.
    assert db_path.parent.name == "data"
    assert backup.backup_path.parent == db_path.parent / "backups" / db_path.stem

    metadata = json.loads(backup.metadata_path.read_text(encoding="utf-8"))
    assert metadata["source_database"] == str(db_path.resolve())
    assert metadata["source_schema_version"] == 3
    assert metadata["target_schema_version"] == 8
    assert metadata["sha256"] == backup.sha256
    assert metadata["table_row_counts"]["experiments"] == 2
    assert metadata["verification"] == {"integrity_check": "ok", "foreign_key_violations": 0}

    # A second construction at v6 must not create another backup.
    ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)
    assert sorted(backup.backup_path.parent.glob("*.db")) == [backup.backup_path]


def test_backup_is_a_verified_consistent_snapshot(v3_env):
    db_path, artifacts = v3_env
    expected_counts = {table: len(_table_rows(db_path, table)) for table in V3_SEED_TABLES}

    db = ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)
    backup_path = db.last_migration_backup.backup_path

    with contextlib.closing(_connect_read_only(backup_path)) as conn:
        assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
        assert conn.execute("SELECT MAX(version) FROM schema_version;").fetchone()[0] == 3
        present = {str(row[0]) for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table';")}
        assert set(V3_SEED_TABLES).issubset(present)
        for table, expected in expected_counts.items():
            actual = conn.execute(f'SELECT COUNT(*) FROM "{table}";').fetchone()[0]
            assert actual == expected, f"backup row count mismatch for {table}"
        assert conn.execute("PRAGMA foreign_key_check;").fetchall() == []

    # The copy is self-contained: no WAL sidecar is required to read it.
    assert not Path(str(backup_path) + "-wal").exists()
    assert not Path(str(backup_path) + "-shm").exists()


def test_backup_captures_uncheckpointed_wal_frames(v3_env):
    db_path, artifacts = v3_env

    writer = sqlite3.connect(str(db_path), timeout=30.0, isolation_level=None)
    try:
        writer.execute("PRAGMA journal_mode = WAL;")
        writer.execute("PRAGMA wal_autocheckpoint = 0;")
        writer.execute(
            """
            INSERT INTO validation_diagnostics (
                experiment_id, rep_id, check_name, passed, message, timestamp_utc
            ) VALUES (?, ?, ?, ?, ?, ?);
            """,
            (_EXPERIMENT_A, "2x2", "wal_only", 1, "committed in WAL", "2026-11-27T22:05:00+00:00"),
        )
        wal_path = Path(str(db_path) + "-wal")
        assert wal_path.exists() and wal_path.stat().st_size > 0

        db = ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)
        backup = db.last_migration_backup
        assert backup is not None
        assert backup.table_row_counts["validation_diagnostics"] == 5

        with contextlib.closing(_connect_read_only(backup.backup_path)) as conn:
            assert conn.execute("SELECT COUNT(*) FROM validation_diagnostics;").fetchone()[0] == 5
            assert conn.execute(
                "SELECT COUNT(*) FROM validation_diagnostics WHERE check_name = 'wal_only';"
            ).fetchone()[0] == 1

        with contextlib.closing(_connect_read_only(db_path)) as conn:
            assert conn.execute("SELECT COUNT(*) FROM validation_diagnostics;").fetchone()[0] == 5
    finally:
        writer.close()


def test_backup_creation_failure_aborts_migration(v3_env, monkeypatch):
    db_path, artifacts = v3_env
    before = _dump(db_path)

    def _fail_copy(self, destination):  # noqa: ARG001
        raise sqlite3.OperationalError("disk I/O error (simulated)")

    monkeypatch.setattr(ExperimentDatabase, "_copy_database_via_backup_api", _fail_copy)

    with pytest.raises(MigrationBackupError, match="disk I/O error"):
        ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert _version_rows(db_path) == [1, 2, 3]
    assert "evidence_configurations" not in _table_names(db_path)
    assert _dump(db_path) == before
    assert list(_backup_dir_for(db_path).glob("*.db")) == []


def test_backup_validation_failure_aborts_migration(v3_env, monkeypatch):
    db_path, artifacts = v3_env
    before = _dump(db_path)

    def _reject(backup_path, **kwargs):  # noqa: ARG001
        raise MigrationBackupError(f"simulated invalid backup: {backup_path}")

    monkeypatch.setattr(ExperimentDatabase, "_verify_pre_migration_backup", staticmethod(_reject))

    with pytest.raises(MigrationBackupError, match="simulated invalid backup"):
        ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert _version_rows(db_path) == [1, 2, 3]
    assert _dump(db_path) == before
    # The failed backup must not be left behind as a valid-looking artifact.
    assert list(_backup_dir_for(db_path).glob("*.db")) == []
    assert list(_backup_dir_for(db_path).glob("*.json")) == []


def test_unwritable_backup_destination_aborts_migration(v3_env, monkeypatch, tmp_path):
    db_path, artifacts = v3_env
    before = _dump(db_path)
    blocker = tmp_path / "blocked-backup-root"
    blocker.write_text("not a directory", encoding="utf-8")

    monkeypatch.setattr(
        ExperimentDatabase, "_resolve_backup_directory", lambda self: blocker / "nested"
    )

    with pytest.raises(MigrationBackupError):
        ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert _version_rows(db_path) == [1, 2, 3]
    assert _dump(db_path) == before


def test_unique_backup_paths_never_overwrite(tmp_path):
    candidate = tmp_path / "oceanx_experiments__v3_to_v8__stamp__pid1.db"
    candidate.write_text("original", encoding="utf-8")

    second = ExperimentDatabase._unique_backup_path(candidate)
    second.write_text("second", encoding="utf-8")
    third = ExperimentDatabase._unique_backup_path(candidate)

    assert second.name.endswith("-1.db")
    assert third.name.endswith("-2.db")
    assert candidate.read_text(encoding="utf-8") == "original"


# ---------------------------------------------------------------------------
# Phase D: transaction and concurrency guarantees
# ---------------------------------------------------------------------------


def test_concurrent_initializers_migrate_once(v3_env):
    db_path, artifacts = v3_env
    before = _dump(db_path)
    barrier = threading.Barrier(2)

    def _initialize(_index: int):
        barrier.wait(timeout=15)
        return ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    with ThreadPoolExecutor(max_workers=2) as pool:
        instances = list(pool.map(_initialize, range(2)))

    assert len(instances) == 2
    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert _dump(db_path) == before

    backups = list(_backup_dir_for(db_path).glob("*.db"))
    assert 1 <= len(backups) <= 2
    for backup_path in backups:
        with contextlib.closing(_connect_read_only(backup_path)) as conn:
            assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"

# ---------------------------------------------------------------------------
# Backup freshness under concurrent writes
# ---------------------------------------------------------------------------


def _pause_after_first_snapshot(monkeypatch):
    """Pause the initializer immediately after its first backup snapshot completes."""
    snapshot_taken = threading.Event()
    resume = threading.Event()
    calls: list = []
    original = ExperimentDatabase._copy_database_via_backup_api

    def _hook(db_self, destination):
        original(db_self, destination)
        calls.append(1)
        if len(calls) == 1:
            snapshot_taken.set()
            if not resume.wait(timeout=15):
                raise AssertionError("test writer did not resume the initializer")

    monkeypatch.setattr(ExperimentDatabase, "_copy_database_via_backup_api", _hook)
    return snapshot_taken, resume, calls


def _assert_backup_is_consistent(backup_path: Path, source_path: Path):
    tables = V3_SEED_TABLES
    with contextlib.closing(_connect_read_only(backup_path)) as conn:
        assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
        assert conn.execute("PRAGMA foreign_key_check;").fetchall() == []
        for table in tables:
            backup_count = conn.execute(f'SELECT COUNT(*) FROM "{table}";').fetchone()[0]
            assert backup_count == len(_table_rows(source_path, table)), table


_INSERT_RACE_EXPERIMENT = """
INSERT INTO experiments (
    experiment_id, tenant_id, name, manifest_hash, status, is_full_success,
    is_partial_scientific_failure, created_at_utc, global_seed, manifest_json
) VALUES ('race-0003', 'tenant_alpha', 'committed-after-snapshot', ?, 'COMPLETED', 1, 0,
          '2026-11-27T22:10:00+00:00', 42, '{}');
"""


def test_concurrent_insert_after_snapshot_is_never_lost(v3_env, monkeypatch):
    """A commit between snapshot completion and the write lock must not yield a stale backup."""
    db_path, artifacts = v3_env
    snapshot_taken, resume, copy_calls = _pause_after_first_snapshot(monkeypatch)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(ExperimentDatabase, db_path=db_path, artifact_dir=artifacts)
        assert snapshot_taken.wait(timeout=15)
        with sqlite3.connect(str(db_path), timeout=30.0) as writer:
            writer.execute(_INSERT_RACE_EXPERIMENT, ("7" * 64,))
        resume.set()
        db = future.result(timeout=30)

    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert _table_rows(db_path, "experiments") != []
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM experiments WHERE experiment_id = 'race-0003';"
        ).fetchone()[0] == 1

    backup = db.last_migration_backup
    assert backup is not None
    with contextlib.closing(_connect_read_only(backup.backup_path)) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM experiments WHERE experiment_id = 'race-0003';"
        ).fetchone()[0] == 1
    _assert_backup_is_consistent(backup.backup_path, db_path)
    assert backup.table_row_counts["experiments"] == len(_table_rows(db_path, "experiments"))
    assert len(backup.table_row_counts) == len(V3_SEED_TABLES)

    # The raced snapshot is discarded and a fresh one is taken.
    assert len(copy_calls) >= 2
    surviving = sorted(_backup_dir_for(db_path).glob("*.db"))
    assert surviving == [backup.backup_path]
    assert list(_backup_dir_for(db_path).glob("*.partial")) == []


def test_concurrent_update_after_snapshot_is_never_lost(v3_env, monkeypatch):
    """Updates do not change row counts, so version/count checks alone cannot detect them."""
    db_path, artifacts = v3_env
    snapshot_taken, resume, _copy_calls = _pause_after_first_snapshot(monkeypatch)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(ExperimentDatabase, db_path=db_path, artifact_dir=artifacts)
        assert snapshot_taken.wait(timeout=15)
        with sqlite3.connect(str(db_path), timeout=30.0) as writer:
            writer.execute(
                "UPDATE experiments SET name = ?, error_message = ? WHERE experiment_id = ?;",
                ("updated-after-snapshot", "updated-after-snapshot", _EXPERIMENT_A),
            )
        resume.set()
        db = future.result(timeout=30)

    with contextlib.closing(_connect_read_only(db_path)) as conn:
        name, error = conn.execute(
            "SELECT name, error_message FROM experiments WHERE experiment_id = ?;",
            (_EXPERIMENT_A,),
        ).fetchone()
    assert (name, error) == ("updated-after-snapshot", "updated-after-snapshot")

    backup = db.last_migration_backup
    assert backup is not None
    with contextlib.closing(_connect_read_only(backup.backup_path)) as conn:
        backup_name, backup_error = conn.execute(
            "SELECT name, error_message FROM experiments WHERE experiment_id = ?;",
            (_EXPERIMENT_A,),
        ).fetchone()
    assert (backup_name, backup_error) == (name, error)
    _assert_backup_is_consistent(backup.backup_path, db_path)


def test_concurrent_writer_with_two_initializers_loses_nothing(v3_env, monkeypatch):
    db_path, artifacts = v3_env
    snapshot_taken, resume, _copy_calls = _pause_after_first_snapshot(monkeypatch)
    barrier = threading.Barrier(2)

    def _initialize(_index: int):
        barrier.wait(timeout=15)
        return ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(_initialize, index) for index in range(2)]
        assert snapshot_taken.wait(timeout=15)
        with sqlite3.connect(str(db_path), timeout=30.0) as writer:
            writer.execute(_INSERT_RACE_EXPERIMENT, ("7" * 64,))
        resume.set()
        instances = [future.result(timeout=60) for future in futures]

    assert len(instances) == 2
    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM experiments WHERE experiment_id = 'race-0003';"
        ).fetchone()[0] == 1
    assert len(_table_rows(db_path, "comparisons")) == 2

    backups = sorted(_backup_dir_for(db_path).glob("*.db"))
    assert 1 <= len(backups) <= 2
    for backup_path in backups:
        with contextlib.closing(_connect_read_only(backup_path)) as conn:
            assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
            assert conn.execute("PRAGMA foreign_key_check;").fetchall() == []
    assert list(_backup_dir_for(db_path).glob("*.partial")) == []


def test_migration_failure_after_successful_backup_retains_recovery_point(v3_env, monkeypatch):
    db_path, artifacts = v3_env
    before = _dump(db_path)

    def _explode(self, cursor):  # noqa: ARG001
        raise RuntimeError("injected v5 failure after backup")

    monkeypatch.setattr(ExperimentDatabase, "_apply_schema_v5", _explode)
    with pytest.raises(RuntimeError, match="injected v5 failure after backup"):
        ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert _version_rows(db_path) == [1, 2, 3]
    assert _dump(db_path) == before

    backups = sorted(_backup_dir_for(db_path).glob("*.db"))
    assert len(backups) == 1
    with contextlib.closing(_connect_read_only(backups[0])) as conn:
        assert conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
        assert conn.execute("SELECT MAX(version) FROM schema_version;").fetchone()[0] == 3
    _assert_backup_is_consistent(backups[0], db_path)
    assert len(json.loads((backups[0].with_name(backups[0].name + ".json")).read_text(encoding="utf-8"))) > 0


def test_unstable_source_fails_closed_after_retries(v3_env, monkeypatch):
    db_path, artifacts = v3_env
    before = _dump(db_path)
    attempts: list = []

    def _always_raced(self, source_version, **kwargs):  # noqa: ARG001
        attempts.append(source_version)
        raise MigrationSourceChangedError("simulated unstable source")

    monkeypatch.setattr(ExperimentDatabase, "_create_pre_migration_backup", _always_raced)

    with pytest.raises(MigrationBackupError, match="stable pre-migration snapshot"):
        ExperimentDatabase(db_path=db_path, artifact_dir=artifacts)

    assert len(attempts) == 3
    assert _version_rows(db_path) == [1, 2, 3]
    assert _dump(db_path) == before


def test_commit_after_verified_backup_before_write_lock_is_detected(v3_env, monkeypatch):
    """
    The exact reported window: the snapshot is complete and verified, a writer
    then commits, and only afterwards does the initializer acquire the write lock.

    The copy-time token check cannot see this commit; only the post-``BEGIN
    IMMEDIATE`` re-check can, so this proves the second guard is load-bearing.
    """
    db_path, artifacts = v3_env
    backup_ready = threading.Event()
    resume = threading.Event()
    attempts: list = []
    original = ExperimentDatabase._run_migration_transaction

    def _hook(db_self, **kwargs):
        attempts.append(kwargs.get("snapshot_token"))
        if len(attempts) == 1:
            backup_ready.set()
            if not resume.wait(timeout=15):
                raise AssertionError("test writer did not resume the initializer")
        return original(db_self, **kwargs)

    monkeypatch.setattr(ExperimentDatabase, "_run_migration_transaction", _hook)

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(ExperimentDatabase, db_path=db_path, artifact_dir=artifacts)
        assert backup_ready.wait(timeout=15)
        with sqlite3.connect(str(db_path), timeout=30.0) as writer:
            writer.execute(_INSERT_RACE_EXPERIMENT, ("7" * 64,))
        resume.set()
        db = future.result(timeout=30)

    # The first snapshot was rejected after the lock; the second attempt migrated.
    assert len(attempts) == 2
    assert _version_rows(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    with contextlib.closing(_connect_read_only(db_path)) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM experiments WHERE experiment_id = 'race-0003';"
        ).fetchone()[0] == 1

    backup = db.last_migration_backup
    assert backup is not None
    with contextlib.closing(_connect_read_only(backup.backup_path)) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM experiments WHERE experiment_id = 'race-0003';"
        ).fetchone()[0] == 1
    _assert_backup_is_consistent(backup.backup_path, db_path)
    assert backup.table_row_counts["experiments"] == 3

    surviving = sorted(_backup_dir_for(db_path).glob("*.db"))
    assert surviving == [backup.backup_path]
    assert list(_backup_dir_for(db_path).glob("*.partial")) == []
