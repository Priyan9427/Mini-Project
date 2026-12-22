"""
SQLite WAL Persistence Engine for OceanX experiments and scientific metadata.

Implements transactional metadata storage with WAL journaling:
- experiments
- lifecycle_events
- representations
- comparisons
- provenance_records
- result_artifacts
- validation_diagnostics

Large scientific arrays (NetCDF datasets, NumPy parameter fields) are preserved
in the filesystem artifact store, while cryptographic hashes and metadata paths
are persisted in SQLite.
"""

import contextlib
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import sqlite3
import tempfile
import threading
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid

from oceanx.oceanx_engine.config.settings import (
    assert_test_paths_isolated,
    get_artifact_dir,
    get_db_path,
    get_legacy_artifact_roots,
    is_test_isolation_enforced,
)
from oceanx.oceanx_engine.orchestration.process_identity import (
    ProcessIdentityInspector,
    inspect_process_identity,
)

from oceanx.oceanx_engine.orchestration.contracts import (
    ArtifactMetadata,
    ComparisonExecutionResult,
    ExperimentExecutionSummary,
    ExperimentManifestModel,
    ExperimentProvenanceRecord,
    ExperimentResult,
    LifecycleEvent,
    LifecycleState,
    RepresentationExecutionResult,
)

logger = logging.getLogger(__name__)


class _AutoClosingConnection(sqlite3.Connection):
    """SQLite connection that commits/rolls back AND closes its OS handle when exiting a `with` block."""

    def __exit__(self, exc_type, exc_val, exc_tb):  # type: ignore[override]
        try:
            return super().__exit__(exc_type, exc_val, exc_tb)
        finally:
            self.close()


class ArtifactIntegrityError(Exception):
    """Raised when an artifact's on-disk SHA-256 digest fails verification against persisted metadata."""


class MigrationBackupError(RuntimeError):
    """Raised when a pre-migration backup cannot be created or verified; migration must abort."""


class MigrationSourceChangedError(RuntimeError):
    """Internal: the source database changed between version preflight and backup creation."""


class SchemaVersionMismatchError(RuntimeError):
    """Raised when the persisted schema history is newer, non-contiguous, or otherwise unsupported."""


class SchemaMigrationRequiredError(RuntimeError):
    """Raised when a pending schema upgrade requires an explicit migration entry point.

    Application startup must never silently rewrite a production database. When the
    migration policy is ``manual`` (the production default) and an existing database
    is below the supported schema version, construction fails with this error so the
    operator can run ``python -m oceanx.oceanx_engine.orchestration.migrate``.
    """


class MigrationValidationError(RuntimeError):
    """Raised when pre- or post-migration integrity validation of the database fails."""


class MigrationSchemaError(RuntimeError):
    """Raised when post-migration schema verification finds missing tables or columns."""


DEFAULT_DB_PATH = Path("data/oceanx_experiments.db")
DEFAULT_ARTIFACT_DIR = Path("data/artifacts")

MIGRATION_BACKUP_DIR_ENV = "OCEANX_MIGRATION_BACKUP_DIR"
MIGRATION_POLICY_ENV = "OCEANX_DB_MIGRATION_POLICY"
MIGRATION_POLICY_AUTO = "auto"
MIGRATION_POLICY_MANUAL = "manual"
_VALID_MIGRATION_POLICIES = frozenset({MIGRATION_POLICY_AUTO, MIGRATION_POLICY_MANUAL})


def _is_dev_mode_enabled() -> bool:
    """Return True when explicit local-development mode is enabled."""
    return os.environ.get("OCEANX_DEV_MODE", "").strip().lower() in ("1", "true", "yes", "on")


def resolve_migration_policy(explicit: Optional[str] = None) -> str:
    """
    Resolve the effective database migration policy.

    Order of precedence:
    1. Explicit argument (programmatic callers / the migration CLI).
    2. ``OCEANX_DB_MIGRATION_POLICY`` (``auto`` or ``manual``).
    3. ``auto`` under explicit development mode or enforced test isolation.
    4. ``manual`` — the safe production default.

    ``auto`` applies pending upgrades during construction. ``manual`` refuses pending
    upgrades and raises :class:`SchemaMigrationRequiredError`. Fresh database creation
    and already-current databases are unaffected by this policy.
    """
    if explicit is not None:
        normalized = str(explicit).strip().lower()
    else:
        env_value = os.environ.get(MIGRATION_POLICY_ENV, "").strip().lower()
        if env_value:
            normalized = env_value
        elif _is_dev_mode_enabled() or is_test_isolation_enforced():
            normalized = MIGRATION_POLICY_AUTO
        else:
            normalized = MIGRATION_POLICY_MANUAL
    if normalized not in _VALID_MIGRATION_POLICIES:
        raise ValueError(
            f"Invalid database migration policy '{normalized}'. "
            f"Expected one of: {sorted(_VALID_MIGRATION_POLICIES)}."
        )
    return normalized


DEFAULT_ADMIN_TOKENS = {
    "key-admin-global",
    "admin-root-token-2026",
    "secret-admin-token",
}


@dataclass
class AdminContext:
    """Explicit privileged administrative execution context with actor and audit tracking."""

    actor_id: str
    admin_token: str
    audit_reason: str


@dataclass(frozen=True)
class MigrationBackup:
    """Metadata describing a verified pre-migration database backup."""

    database_path: Path
    backup_path: Path
    metadata_path: Path
    source_schema_version: int
    target_schema_version: int
    size_bytes: int
    sha256: str
    table_row_counts: Dict[str, int]


# Tables introduced by each schema version. Used to bound pre-migration backup
# verification and post-migration shape verification to the expected inventory.
_TABLES_BY_SCHEMA_VERSION: Dict[int, Tuple[str, ...]] = {
    1: (
        "experiments",
        "lifecycle_events",
        "representations",
        "comparisons",
        "provenance_records",
        "result_artifacts",
        "validation_diagnostics",
    ),
    3: ("replay_verifications",),
    4: (
        "evidence_configurations",
        "evidence_validation_history",
        "experiment_evidence_links",
    ),
    5: ("transformation_records",),
    6: (
        "controlled_investigations",
        "controlled_investigation_runs",
    ),
}

# Required columns for tables that can pre-exist a pending migration. Detection
# only: the migration system never rewrites or repairs an existing table.
_EXPECTED_COLUMNS: Dict[str, Tuple[str, ...]] = {
    "experiments": ("experiment_id", "tenant_id", "manifest_json", "created_at_utc"),
    "replay_verifications": (
        "replay_id",
        "experiment_id",
        "tenant_id",
        "replay_status",
        "manifest_hash_verified",
        "numerical_parity_verified",
        "classification_parity_verified",
        "details_json",
        "executed_at_utc",
    ),
    "evidence_configurations": (
        "id",
        "tenant_id",
        "config_id",
        "version",
        "name",
        "role",
        "config_hash",
        "representation_hash",
        "composition_hash",
        "config_json",
        "transformation_metadata_json",
        "latest_validation_outcome",
        "is_executable",
        "created_at_utc",
    ),
    "evidence_validation_history": (
        "validation_id",
        "tenant_id",
        "config_id",
        "config_version",
        "config_hash",
        "overall_outcome",
        "is_executable",
        "primary_reason",
        "result_json",
        "validated_at_utc",
    ),
    "experiment_evidence_links": (
        "id",
        "tenant_id",
        "experiment_id",
        "rep_id",
        "config_id",
        "config_version",
        "config_hash",
        "role",
        "validation_id",
        "linked_at_utc",
    ),
    "transformation_records": (
        "transformation_id",
        "tenant_id",
        "parent_config_id",
        "parent_config_hash",
        "output_config_id",
        "output_config_hash",
        "dimension",
        "transformation_version",
        "validation_outcome",
        "deterministic_seed",
        "canonical_sha256",
        "record_json",
        "created_at_utc",
    ),
    "controlled_investigations": (
        "investigation_id",
        "tenant_id",
        "name",
        "research_question",
        "status",
        "execution_mode",
        "baseline_config_id",
        "baseline_config_hash",
        "analysis_lock_sha256",
        "overall_stability",
        "rsi_score",
        "lineage_sha256",
        "error_message",
        "result_json",
        "created_at_utc",
        "started_at_utc",
        "completed_at_utc",
        "duration_seconds",
    ),
    "controlled_investigation_runs": (
        "run_id",
        "investigation_id",
        "tenant_id",
        "rep_id",
        "role",
        "config_id",
        "config_version",
        "config_hash",
        "outcome_status",
        "stability_status",
        "attempt_count",
        "duration_ms",
        "worker_id",
        "lineage_sha256",
        "run_json",
        "started_at_utc",
        "completed_at_utc",
    ),
}


class ExperimentDatabase:
    """
    Transactional SQLite persistence layer with Write-Ahead Logging (WAL) enabled.
    """

    SCHEMA_VERSION = 8

    def __init__(
        self,
        db_path: Optional[Path] = None,
        artifact_dir: Optional[Path] = None,
        backup_dir: Optional[Path] = None,
        migration_policy: Optional[str] = None,
        initialize: bool = True,
    ):
        self.db_path = Path(db_path) if db_path else get_db_path()
        self.artifact_dir = Path(artifact_dir) if artifact_dir else get_artifact_dir()
        self._backup_dir = Path(backup_dir) if backup_dir else None
        assert_test_paths_isolated(self.db_path, self.artifact_dir)
        self._dir_lock = threading.RLock()
        self.last_migration_backup: Optional[MigrationBackup] = None
        self.migration_policy = resolve_migration_policy(migration_policy)

        # Ensure parent directories exist
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.artifact_dir.mkdir(parents=True, exist_ok=True)

        if initialize:
            self._init_database()

    def get_connection(self) -> sqlite3.Connection:
        """
        Create a connection configured with foreign keys enabled and auto-closing context behavior.
        """
        conn = sqlite3.connect(
            str(self.db_path),
            timeout=30.0,
            factory=_AutoClosingConnection,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        return conn

    # ------------------------------------------------------------------
    # Schema versioning, pre-migration backup, and schema verification
    # ------------------------------------------------------------------

    @staticmethod
    def _expected_tables_at_version(version: int) -> Tuple[str, ...]:
        """Return the tables expected to exist once ``version`` has been applied."""
        tables: List[str] = []
        for schema_version, table_names in _TABLES_BY_SCHEMA_VERSION.items():
            if schema_version <= version:
                tables.extend(table_names)
        return tuple(tables)

    def _connect_read_only(self) -> sqlite3.Connection:
        """Open the existing database without write intent for preflight inspection."""
        uri = self.db_path.resolve().as_uri() + "?mode=ro"
        try:
            return sqlite3.connect(uri, uri=True, timeout=30.0)
        except sqlite3.OperationalError:
            logger.warning(
                "Read-only URI open failed for '%s'; falling back to a normal connection for "
                "preflight inspection only.",
                self.db_path,
            )
            return sqlite3.connect(str(self.db_path), timeout=30.0)

    def _read_persisted_schema_version(self) -> int:
        """Read ``MAX(version)`` without modifying the database; 0 when uninitialised."""
        if not self.db_path.exists() or self.db_path.stat().st_size == 0:
            return 0
        with contextlib.closing(self._connect_read_only()) as conn:
            try:
                row = conn.execute("SELECT MAX(version) FROM schema_version;").fetchone()
            except sqlite3.OperationalError as exc:
                if "no such table" not in str(exc).lower():
                    raise
                return 0
        if not row or row[0] is None:
            return 0
        return int(row[0])

    def _should_create_pre_migration_backup(self, current_version: int) -> bool:
        """Only back up when an existing, non-empty database actually requires an upgrade."""
        if current_version >= self.SCHEMA_VERSION:
            return False
        if not self.db_path.exists() or self.db_path.stat().st_size == 0:
            return False
        return True

    def _resolve_backup_directory(self) -> Path:
        """
        Resolve the durable pre-migration backup destination.

        Precedence:
        1. Explicit ``backup_dir`` constructor argument.
        2. ``OCEANX_MIGRATION_BACKUP_DIR``.
        3. ``<db parent>/backups/<db stem>`` when the database lives in a ``data``
           directory. Because the database itself is the persistent artifact, its
           parent directory is the volume the operator already backs up
           (``/app/data/backups/...`` in the container), never the ephemeral image
           layer.
        4. ``<db parent>/migration_backups/<db stem>`` for any other layout (tests,
           scratch databases).
        """
        if self._backup_dir is not None:
            return self._backup_dir
        env_dir = os.environ.get(MIGRATION_BACKUP_DIR_ENV, "").strip()
        if env_dir:
            return Path(env_dir)
        db_parent = self.db_path.parent
        if db_parent.name.lower() == "data":
            return db_parent / "backups" / self.db_path.stem
        return db_parent / "migration_backups" / self.db_path.stem

    @staticmethod
    def _ensure_directory_writable(directory: Path) -> None:
        """Create ``directory`` and prove it is writable, failing closed otherwise."""
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise MigrationBackupError(
                f"Migration backup directory '{directory}' cannot be created: {exc}"
            ) from exc
        probe = directory / f".oceanx_write_probe_{os.getpid()}_{uuid.uuid4().hex}"
        try:
            with open(probe, "wb") as handle:
                handle.write(b"oceanx-backup-probe")
            probe.unlink()
        except OSError as exc:
            try:
                probe.unlink(missing_ok=True)
            except OSError:
                pass
            raise MigrationBackupError(
                f"Migration backup directory '{directory}' is not writable: {exc}"
            ) from exc

    @staticmethod
    def _unique_backup_path(candidate: Path) -> Path:
        """Return a non-existing path so an existing backup is never overwritten."""
        if not candidate.exists():
            return candidate
        counter = 1
        while True:
            alternative = candidate.with_name(f"{candidate.stem}-{counter}{candidate.suffix}")
            if not alternative.exists():
                return alternative
            counter += 1

    def _table_row_counts(self, version: int) -> Dict[str, int]:
        """Count rows of every table expected at ``version`` using a read-only connection."""
        counts: Dict[str, int] = {}
        tables = self._expected_tables_at_version(version)
        if not tables:
            return counts
        with contextlib.closing(self._connect_read_only()) as conn:
            for table in tables:
                counts[table] = int(conn.execute(f'SELECT COUNT(*) FROM "{table}";').fetchone()[0])
        return counts

    @staticmethod
    def _read_data_version(connection: sqlite3.Connection) -> int:
        """
        Read SQLite's per-connection change token.

        ``PRAGMA data_version`` changes whenever another connection commits a
        write to this database, including updates that do not alter row counts
        or the schema version. It is unaffected by the reading connection's own
        commits, which makes it a reliable "has anything external changed?" token.
        """
        row = connection.execute("PRAGMA data_version;").fetchone()
        return int(row[0]) if row and row[0] is not None else -1

    def _discard_backup(self, backup: MigrationBackup) -> None:
        """Remove a snapshot that was rejected as stale, plus its metadata sidecar."""
        candidates = (
            backup.backup_path,
            backup.metadata_path,
            backup.backup_path.with_name(backup.backup_path.name + ".partial"),
        )
        for candidate in candidates:
            try:
                candidate.unlink(missing_ok=True)
            except OSError:  # pragma: no cover - best-effort cleanup
                logger.warning("Could not remove stale backup artifact '%s'.", candidate)

    def _copy_database_via_backup_api(self, destination: Path) -> None:
        """
        Create a transactionally consistent copy with SQLite's online backup API.

        The copy is normalised to a self-contained single-file database so that
        verification and restoration never depend on uncheckpointed WAL frames.
        """
        source = self._connect_read_only()
        try:
            target = sqlite3.connect(str(destination))
            try:
                source.backup(target)
            finally:
                target.close()
        finally:
            source.close()

        normalizer = sqlite3.connect(str(destination))
        try:
            normalizer.execute("PRAGMA journal_mode = DELETE;")
            normalizer.commit()
        finally:
            normalizer.close()

    @staticmethod
    def _sha256_file(path: Path) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            while chunk := handle.read(1 << 20):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _write_backup_metadata(metadata_path: Path, metadata: Dict[str, Any]) -> None:
        payload = json.dumps(metadata, indent=2, sort_keys=True)
        tmp_path = metadata_path.with_name(metadata_path.name + ".tmp")
        tmp_path.write_text(payload + "\n", encoding="utf-8")
        os.replace(tmp_path, metadata_path)

    @staticmethod
    def _verify_pre_migration_backup(
        backup_path: Path,
        *,
        expected_version: int,
        expected_tables: Tuple[str, ...],
        expected_row_counts: Dict[str, int],
    ) -> None:
        """Independently verify a backup using a read-only connection to the backup only."""
        if not backup_path.exists() or backup_path.stat().st_size == 0:
            raise MigrationBackupError(f"Backup '{backup_path}' was not created or is empty.")

        uri = backup_path.resolve().as_uri() + "?mode=ro"
        with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=30.0)) as conn:
            integrity = conn.execute("PRAGMA integrity_check;").fetchone()
            if not integrity or str(integrity[0]).lower() != "ok":
                raise MigrationBackupError(
                    f"Backup '{backup_path}' failed integrity_check: {integrity}"
                )

            try:
                row = conn.execute("SELECT MAX(version) FROM schema_version;").fetchone()
                backup_version = int(row[0]) if row and row[0] is not None else 0
            except sqlite3.OperationalError as exc:
                if "no such table" not in str(exc).lower():
                    raise
                backup_version = 0

            if backup_version != expected_version:
                raise MigrationBackupError(
                    f"Backup '{backup_path}' reports schema version {backup_version}, "
                    f"expected {expected_version}."
                )

            present = {
                str(r[0])
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table';").fetchall()
            }
            missing = [table for table in expected_tables if table not in present]
            if missing:
                raise MigrationBackupError(
                    f"Backup '{backup_path}' is missing expected tables: {missing}."
                )

            for table, expected_count in expected_row_counts.items():
                actual = int(conn.execute(f'SELECT COUNT(*) FROM "{table}";').fetchone()[0])
                if actual != expected_count:
                    # The expected counts are captured just before the snapshot. A
                    # mismatch means the source moved underneath us, so this is a
                    # retryable stale-snapshot condition rather than a hard failure.
                    raise MigrationSourceChangedError(
                        f"Backup '{backup_path}' row count mismatch for '{table}': "
                        f"{actual} != {expected_count}."
                    )

            violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
            if violations:
                raise MigrationBackupError(
                    f"Backup '{backup_path}' failed foreign_key_check with "
                    f"{len(violations)} violation(s)."
                )

    def _create_pre_migration_backup(
        self,
        source_version: int,
        *,
        snapshot_guard: Optional[sqlite3.Connection] = None,
        snapshot_token: Optional[int] = None,
    ) -> MigrationBackup:
        """
        Create and verify a pre-migration backup.

        ``snapshot_guard`` is a connection opened *before* the copy whose
        ``PRAGMA data_version`` token is re-checked immediately after the copy.
        Any external commit during the copy invalidates the snapshot and raises
        ``MigrationSourceChangedError`` so the caller can retry.
        """
        staging_path: Optional[Path] = None
        backup_path: Optional[Path] = None
        metadata_path: Optional[Path] = None
        try:
            backup_dir = self._resolve_backup_directory()
            self._ensure_directory_writable(backup_dir)

            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            filename = (
                f"{self.db_path.stem}__v{source_version}_to_v{self.SCHEMA_VERSION}"
                f"__{stamp}__pid{os.getpid()}__{uuid.uuid4().hex[:12]}.db"
            )
            backup_path = self._unique_backup_path(backup_dir / filename)
            metadata_path = backup_path.with_name(backup_path.name + ".json")
            staging_path = backup_path.with_name(backup_path.name + ".partial")

            expected_tables = self._expected_tables_at_version(source_version)
            expected_counts = self._table_row_counts(source_version)

            self._copy_database_via_backup_api(staging_path)

            # Check the change token before publishing the copy: if anything was
            # committed after the snapshot began, the copy is already stale.
            if snapshot_guard is not None and snapshot_token is not None:
                observed_token = self._read_data_version(snapshot_guard)
                if observed_token != snapshot_token:
                    raise MigrationSourceChangedError(
                        f"Database '{self.db_path}' changed while the pre-migration backup "
                        f"was being copied (data_version {snapshot_token} -> {observed_token})."
                    )

            os.replace(staging_path, backup_path)
            staging_path = None

            if self._read_persisted_schema_version() != source_version:
                raise MigrationSourceChangedError(
                    "Source schema version changed while the backup was being created."
                )

            sha256 = self._sha256_file(backup_path)
            self._verify_pre_migration_backup(
                backup_path,
                expected_version=source_version,
                expected_tables=expected_tables,
                expected_row_counts=expected_counts,
            )
            metadata = {
                "schema": "oceanx.migration_backup.v1",
                "source_database": str(self.db_path.resolve()),
                "backup_path": str(backup_path.resolve()),
                "source_schema_version": source_version,
                "target_schema_version": self.SCHEMA_VERSION,
                "created_at_utc": datetime.now(timezone.utc).isoformat(),
                "size_bytes": backup_path.stat().st_size,
                "sha256": sha256,
                "table_row_counts": expected_counts,
                "snapshot_state_token": snapshot_token,
                "verification": {"integrity_check": "ok", "foreign_key_violations": 0},
            }
            self._write_backup_metadata(metadata_path, metadata)
            size_bytes = backup_path.stat().st_size
        except MigrationSourceChangedError:
            for leftover in (staging_path, backup_path, metadata_path):
                if leftover is not None:
                    try:
                        leftover.unlink(missing_ok=True)
                    except OSError:
                        pass
            raise
        except Exception as exc:
            for leftover in (staging_path, backup_path, metadata_path):
                if leftover is not None:
                    try:
                        leftover.unlink(missing_ok=True)
                    except OSError:
                        pass
            raise MigrationBackupError(
                f"Pre-migration backup failed for '{self.db_path}' "
                f"(v{source_version} -> v{self.SCHEMA_VERSION}): {exc}"
            ) from exc

        return MigrationBackup(
            database_path=self.db_path,
            backup_path=backup_path,
            metadata_path=metadata_path,
            source_schema_version=source_version,
            target_schema_version=self.SCHEMA_VERSION,
            size_bytes=size_bytes,
            sha256=sha256,
            table_row_counts=dict(expected_counts),
        )

    @staticmethod
    def _assert_version_continuity(cursor: sqlite3.Cursor) -> None:
        """Refuse to migrate a database whose recorded history has gaps."""
        rows = [
            int(row[0])
            for row in cursor.execute("SELECT version FROM schema_version ORDER BY version;").fetchall()
        ]
        expected = list(range(1, len(rows) + 1))
        if rows != expected:
            raise SchemaVersionMismatchError(
                f"Non-contiguous schema_version history: found {rows}, expected {expected}. "
                "Refusing to migrate."
            )

    def _verify_expected_schema_shape(self, cursor: sqlite3.Cursor) -> None:
        """Fail the pending transaction if expected tables/columns are absent after migration."""
        problems: List[str] = []
        for table in self._expected_tables_at_version(self.SCHEMA_VERSION):
            info = cursor.execute(f'PRAGMA table_info("{table}");').fetchall()
            if not info:
                problems.append(f"missing table '{table}'")
                continue
            present = {str(row[1]) for row in info}
            missing = sorted(set(_EXPECTED_COLUMNS.get(table, ())) - present)
            if missing:
                problems.append(f"table '{table}' missing columns {missing}")
        if problems:
            raise MigrationSchemaError(
                "Post-migration schema verification failed: " + "; ".join(problems)
            )

    def _init_database(self) -> None:
        """
        Initialize the schema, honouring the configured migration policy.

        Fresh databases are always created and already-current databases are a
        no-op. A *pending upgrade of an existing database* is only applied when the
        policy is ``auto``; under the production default ``manual`` construction
        fails with :class:`SchemaMigrationRequiredError` so startup can never rewrite
        production data implicitly.
        """
        preflight_version = self._read_persisted_schema_version()

        if not self._should_create_pre_migration_backup(preflight_version):
            # Fresh database or already current: nothing to preserve.
            self.last_migration_backup = None
            self._run_migration_transaction()
            return

        if self.migration_policy != MIGRATION_POLICY_AUTO:
            raise SchemaMigrationRequiredError(
                f"Database '{self.db_path}' is at schema version {preflight_version}, "
                f"but this build requires version {self.SCHEMA_VERSION}. Automatic "
                "startup migration is disabled (OCEANX_DB_MIGRATION_POLICY=manual). "
                "Run the explicit migration first: "
                f"python -m oceanx.oceanx_engine.orchestration.migrate "
                f"--db-path \"{self.db_path}\""
            )

        self._apply_pending_schema_upgrade(preflight_version)

    def _apply_pending_schema_upgrade(self, preflight_version: int) -> Dict[str, Any]:
        """
        Apply a pending upgrade with a verified, fresh pre-migration backup.

        The backup and the migration are tied together by a change token captured
        on a dedicated read-only "guard" connection *before* the snapshot. The
        token is re-checked immediately after the copy and again once the
        ``BEGIN IMMEDIATE`` write lock is held, closing the window in which a
        concurrent writer could commit data that the snapshot never saw.
        """
        max_attempts = 3
        last_error: Optional[BaseException] = None

        for attempt in range(1, max_attempts + 1):
            preflight_version = self._read_persisted_schema_version()
            if not self._should_create_pre_migration_backup(preflight_version):
                # Fresh database or already current: nothing to preserve.
                self.last_migration_backup = None
                return self._run_migration_transaction()

            guard = self._connect_read_only()
            try:
                snapshot_token = self._read_data_version(guard)
                backup = self._create_pre_migration_backup(
                    preflight_version,
                    snapshot_guard=guard,
                    snapshot_token=snapshot_token,
                )
                # Record the recovery point before migrating so it is discoverable
                # even if the migration itself fails.
                self.last_migration_backup = backup
                logger.info(
                    "Pre-migration backup verified: %s (v%s -> v%s, %s bytes)",
                    backup.backup_path,
                    backup.source_schema_version,
                    backup.target_schema_version,
                    backup.size_bytes,
                )
                return self._run_migration_transaction(
                    snapshot_guard=guard,
                    snapshot_token=snapshot_token,
                    expected_backup_counts=backup.table_row_counts,
                )
            except MigrationSourceChangedError as exc:
                logger.warning(
                    "Pre-migration snapshot of '%s' became stale (attempt %d/%d): %s",
                    self.db_path,
                    attempt,
                    max_attempts,
                    exc,
                )
                if self.last_migration_backup is not None:
                    self._discard_backup(self.last_migration_backup)
                    self.last_migration_backup = None
                last_error = exc
                continue
            finally:
                guard.close()

        raise MigrationBackupError(
            f"Could not obtain a stable pre-migration snapshot of '{self.db_path}' "
            f"after {max_attempts} attempts."
        ) from last_error

    def verify_database_integrity(self) -> Dict[str, Any]:
        """
        Validate SQLite structural integrity and referential integrity.

        Raises :class:`MigrationValidationError` when either check fails. Safe to
        call against a live WAL database: it uses a read-only connection.
        """
        if not self.db_path.exists() or self.db_path.stat().st_size == 0:
            raise MigrationValidationError(
                f"Database '{self.db_path}' does not exist or is empty."
            )
        try:
            with contextlib.closing(self._connect_read_only()) as conn:
                integrity_row = conn.execute("PRAGMA integrity_check;").fetchone()
                integrity = str(integrity_row[0]) if integrity_row else "unknown"
                foreign_key_violations = len(conn.execute("PRAGMA foreign_key_check;").fetchall())
        except sqlite3.DatabaseError as exc:
            raise MigrationValidationError(
                f"Database '{self.db_path}' is not a valid SQLite database: {exc}"
            ) from exc
        if integrity.lower() != "ok" or foreign_key_violations:
            raise MigrationValidationError(
                f"Database '{self.db_path}' failed integrity validation "
                f"(integrity_check={integrity}, foreign_key_violations={foreign_key_violations})."
            )
        return {
            "db_path": str(self.db_path.resolve()),
            "integrity_check": integrity,
            "foreign_key_violations": foreign_key_violations,
        }

    def migrate_explicit(self, *, dry_run: bool = False) -> Dict[str, Any]:
        """
        Explicit migration entry point used by the CLI and operator runbooks.

        Reports source/target versions, validates the existing database, creates and
        verifies a durable backup, applies pending migrations transactionally, then
        re-validates integrity and foreign keys. Any failure is surfaced; this method
        never continues silently.
        """
        target_version = self.SCHEMA_VERSION
        exists = self.db_path.exists() and self.db_path.stat().st_size > 0
        pre_validation = self.verify_database_integrity() if exists else None
        source_version = self._read_persisted_schema_version() if exists else 0

        report: Dict[str, Any] = {
            "db_path": str(self.db_path.resolve()),
            "backup_dir": str(self._resolve_backup_directory().resolve()),
            "source_schema_version": source_version,
            "target_schema_version": target_version,
            "migrated": False,
            "would_migrate": False,
            "dry_run": dry_run,
            "backup": None,
            "pre_validation": pre_validation,
            "post_validation": None,
            "artifact_migration": None,
        }

        if source_version > target_version:
            raise SchemaVersionMismatchError(
                f"Database '{self.db_path}' reports schema version {source_version}, which is "
                f"newer than the supported version {target_version}. Refusing to modify it."
            )

        if not exists:
            if dry_run:
                report["would_migrate"] = True
                return report
            transaction_result = self._run_migration_transaction()
            report["migrated"] = True
            report["source_schema_version"] = 0
            report["post_validation"] = self.verify_database_integrity()
            report["artifact_migration"] = transaction_result.get("artifact_migration")
            return report

        if source_version == target_version:
            report["post_validation"] = report["pre_validation"]
            return report

        report["would_migrate"] = True
        if dry_run:
            return report

        transaction_result = self._apply_pending_schema_upgrade(source_version)
        report["migrated"] = True
        report["artifact_migration"] = transaction_result.get("artifact_migration")
        if self.last_migration_backup is not None:
            backup = self.last_migration_backup
            report["backup"] = {
                "path": str(backup.backup_path.resolve()),
                "metadata_path": str(backup.metadata_path.resolve()),
                "sha256": backup.sha256,
                "size_bytes": backup.size_bytes,
                "source_schema_version": backup.source_schema_version,
                "target_schema_version": backup.target_schema_version,
            }
        report["post_validation"] = self.verify_database_integrity()
        return report

    def _run_migration_transaction(
        self,
        *,
        snapshot_guard: Optional[sqlite3.Connection] = None,
        snapshot_token: Optional[int] = None,
        expected_backup_counts: Optional[Dict[str, int]] = None,
    ) -> Dict[str, Any]:
        """Apply all pending migrations in a single atomic transaction.

        Returns the post-commit artifact-migration report. The schema transaction
        is committed before the artifact mover runs; callers must surface artifact
        errors as a distinct partial-completion outcome rather than rolling back
        or silently reporting full success.
        """
        with self.get_connection() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("BEGIN IMMEDIATE;")
            cursor = conn.cursor()

            # The write lock is held: no external commit can occur from here on.
            # Re-check the snapshot identity captured before the backup so a
            # commit made between snapshot and lock is never accepted silently.
            if snapshot_guard is not None and snapshot_token is not None:
                observed_token = self._read_data_version(snapshot_guard)
                if observed_token != snapshot_token:
                    conn.rollback()
                    raise MigrationSourceChangedError(
                        f"Database '{self.db_path}' changed after the pre-migration "
                        f"snapshot (data_version {snapshot_token} -> {observed_token})."
                    )

            # Secondary check: the backup must describe exactly the frozen state
            # about to be migrated. Row-count drift is retryable; the data_version
            # token above also catches updates that leave counts unchanged.
            if expected_backup_counts:
                for table, expected_count in expected_backup_counts.items():
                    row = cursor.execute(f'SELECT COUNT(*) FROM "{table}";').fetchone()
                    actual = int(row[0]) if row and row[0] is not None else 0
                    if actual != expected_count:
                        conn.rollback()
                        raise MigrationSourceChangedError(
                            f"Row count for '{table}' changed after the pre-migration "
                            f"snapshot ({expected_count} -> {actual})."
                        )

            # Schema version table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at_utc TEXT NOT NULL
                );
            """)

            cursor.execute("SELECT MAX(version) FROM schema_version;")
            row = cursor.fetchone()
            current_version = row[0] if row and row[0] is not None else 0

            if current_version > self.SCHEMA_VERSION:
                raise SchemaVersionMismatchError(
                    f"Database '{self.db_path}' reports schema version {current_version}, which is "
                    f"newer than the supported version {self.SCHEMA_VERSION}. Refusing to modify it."
                )
            self._assert_version_continuity(cursor)

            if current_version < 1:
                self._apply_schema_v1(cursor)
                now_utc = datetime.now(timezone.utc).isoformat()
                cursor.execute(
                    "INSERT INTO schema_version (version, applied_at_utc) VALUES (1, ?);",
                    (now_utc,),
                )

            if current_version < 2:
                self._apply_schema_v2(cursor)
                now_utc = datetime.now(timezone.utc).isoformat()
                cursor.execute(
                    "INSERT INTO schema_version (version, applied_at_utc) VALUES (2, ?);",
                    (now_utc,),
                )

            if current_version < 3:
                self._apply_schema_v3(cursor)
                now_utc = datetime.now(timezone.utc).isoformat()
                cursor.execute(
                    "INSERT INTO schema_version (version, applied_at_utc) VALUES (3, ?);",
                    (now_utc,),
                )

            if current_version < 4:
                self._apply_schema_v4(cursor)
                now_utc = datetime.now(timezone.utc).isoformat()
                cursor.execute(
                    "INSERT INTO schema_version (version, applied_at_utc) VALUES (4, ?);",
                    (now_utc,),
                )

            if current_version < 5:
                self._apply_schema_v5(cursor)
                now_utc = datetime.now(timezone.utc).isoformat()
                cursor.execute(
                    "INSERT INTO schema_version (version, applied_at_utc) VALUES (5, ?);",
                    (now_utc,),
                )

            if current_version < 6:
                self._apply_schema_v6(cursor)
                now_utc = datetime.now(timezone.utc).isoformat()
                cursor.execute(
                    "INSERT INTO schema_version (version, applied_at_utc) VALUES (6, ?);",
                    (now_utc,),
                )

            if current_version < 7:
                self._apply_schema_v7(cursor)
                now_utc = datetime.now(timezone.utc).isoformat()
                cursor.execute(
                    "INSERT INTO schema_version (version, applied_at_utc) VALUES (7, ?);",
                    (now_utc,),
                )

            if current_version < 8:
                self._apply_schema_v8(cursor)
                now_utc = datetime.now(timezone.utc).isoformat()
                cursor.execute(
                    "INSERT INTO schema_version (version, applied_at_utc) VALUES (8, ?);",
                    (now_utc,),
                )

            if current_version < self.SCHEMA_VERSION:
                # Verify inside the transaction: version rows must never commit ahead
                # of the schema objects they claim to describe.
                self._verify_expected_schema_shape(cursor)

            conn.commit()

        # Idempotently migrate legacy unpartitioned artifact directories. The
        # schema transaction above is already committed; report, never discard.
        artifact_result = self.migrate_legacy_artifacts()
        return {"artifact_migration": artifact_result}


    def _apply_schema_v5(self, cursor: sqlite3.Cursor) -> None:
        """Apply schema version 5: Transformation Registry & deterministic replay provenance."""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS transformation_records (
                transformation_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                parent_config_id TEXT NOT NULL,
                parent_config_hash TEXT NOT NULL,
                output_config_id TEXT NOT NULL,
                output_config_hash TEXT NOT NULL,
                dimension TEXT NOT NULL,
                transformation_version TEXT NOT NULL,
                validation_outcome TEXT NOT NULL,
                deterministic_seed INTEGER,
                canonical_sha256 TEXT NOT NULL,
                record_json TEXT NOT NULL,
                created_at_utc TEXT NOT NULL
            );
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_trans_tenant_parent ON transformation_records (tenant_id, parent_config_id, created_at_utc DESC);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_trans_tenant_dim ON transformation_records (tenant_id, dimension, created_at_utc DESC);"
        )

    def _apply_schema_v6(self, cursor: sqlite3.Cursor) -> None:
        """Apply schema version 6: Controlled Investigation Orchestration & Repeated Runs."""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS controlled_investigations (
                investigation_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                name TEXT NOT NULL,
                research_question TEXT NOT NULL,
                status TEXT NOT NULL,
                execution_mode TEXT NOT NULL,
                baseline_config_id TEXT NOT NULL,
                baseline_config_hash TEXT NOT NULL,
                analysis_lock_sha256 TEXT NOT NULL,
                overall_stability TEXT,
                rsi_score REAL,
                lineage_sha256 TEXT,
                error_message TEXT,
                result_json TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                started_at_utc TEXT,
                completed_at_utc TEXT,
                duration_seconds REAL
            );
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_ctrl_inv_tenant ON controlled_investigations (tenant_id, created_at_utc DESC);"
        )
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS controlled_investigation_runs (
                run_id TEXT PRIMARY KEY,
                investigation_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                rep_id TEXT NOT NULL,
                role TEXT NOT NULL,
                config_id TEXT NOT NULL,
                config_version INTEGER NOT NULL,
                config_hash TEXT NOT NULL,
                outcome_status TEXT NOT NULL,
                stability_status TEXT,
                attempt_count INTEGER NOT NULL DEFAULT 1,
                duration_ms REAL NOT NULL DEFAULT 0.0,
                worker_id TEXT NOT NULL,
                lineage_sha256 TEXT,
                run_json TEXT NOT NULL,
                started_at_utc TEXT NOT NULL,
                completed_at_utc TEXT,
                FOREIGN KEY (investigation_id) REFERENCES controlled_investigations (investigation_id) ON DELETE CASCADE,
                UNIQUE (investigation_id, rep_id, config_id)
            );
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_ctrl_runs_inv ON controlled_investigation_runs (tenant_id, investigation_id, started_at_utc ASC);"
        )

    def _apply_schema_v7(self, cursor: sqlite3.Cursor) -> None:
        """Apply schema version 7: tenant-scoped transformation record identity.

        ``transformation_id`` is content-addressed, so two tenants generating
        identical transformations derive the same ID. The v5 table keyed on that
        ID alone, which made the second tenant's insert a silent no-op. The
        record is therefore re-keyed on ``(tenant_id, transformation_id)``; the
        public ID keeps its content-addressed meaning and whatever a caller
        already stored is preserved verbatim.
        """
        cursor.execute("""
            CREATE TABLE transformation_records_v7 (
                transformation_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                parent_config_id TEXT NOT NULL,
                parent_config_hash TEXT NOT NULL,
                output_config_id TEXT NOT NULL,
                output_config_hash TEXT NOT NULL,
                dimension TEXT NOT NULL,
                transformation_version TEXT NOT NULL,
                validation_outcome TEXT NOT NULL,
                deterministic_seed INTEGER,
                canonical_sha256 TEXT NOT NULL,
                record_json TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                PRIMARY KEY (tenant_id, transformation_id)
            );
        """)
        cursor.execute("""
            INSERT INTO transformation_records_v7 (
                transformation_id, tenant_id, parent_config_id, parent_config_hash,
                output_config_id, output_config_hash, dimension, transformation_version,
                validation_outcome, deterministic_seed, canonical_sha256,
                record_json, created_at_utc
            )
            SELECT
                transformation_id, tenant_id, parent_config_id, parent_config_hash,
                output_config_id, output_config_hash, dimension, transformation_version,
                validation_outcome, deterministic_seed, canonical_sha256,
                record_json, created_at_utc
            FROM transformation_records;
        """)
        cursor.execute("DROP TABLE transformation_records;")
        cursor.execute("ALTER TABLE transformation_records_v7 RENAME TO transformation_records;")
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_trans_tenant_parent ON transformation_records (tenant_id, parent_config_id, created_at_utc DESC);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_trans_tenant_dim ON transformation_records (tenant_id, dimension, created_at_utc DESC);"
        )

    def _apply_schema_v8(self, cursor: sqlite3.Cursor) -> None:
        """Apply schema version 8: performance indexes for common hot-path query patterns.

        Adds covering/composite indexes that are missing from the v1–v7 schema
        definitions and are exercised on every request path:

        - ``validation_diagnostics (experiment_id, rep_id)``: the two
          ``get_validation_diagnostics`` / ``get_stage_progress_history`` queries
          both filter on ``(experiment_id, rep_id)``; the existing
          ``idx_val_exp`` only covers ``experiment_id``.

        - ``provenance_records (experiment_id, record_type)``: the
          ``get_provenance_record`` query adds ``record_type = 'MASTER_PROVENANCE'``;
          the existing ``idx_prov_exp`` covers only ``experiment_id``.

        - ``replay_verifications (replay_status)``: startup recovery scans
          ``WHERE replay_status IN ('QUEUED','RUNNING','CANCELLING')`` without an
          index; the existing index covers ``(experiment_id, executed_at_utc)`` only.

        - ``controlled_investigations (tenant_id, status)``: startup recovery and
          the ``_recover_interrupted_controlled_investigations_in_tx`` scan filter
          on ``status IN (...)``.  The existing index covers only
          ``(tenant_id, created_at_utc)``.

        - ``experiments (tenant_id, status, created_at_utc DESC)``: the filtered
          experiment-history endpoint in ``orchestration_service`` issues
          ``WHERE tenant_id = ? AND status = ? ORDER BY created_at_utc DESC``;
          this composite index covers all three predicates in one scan.

        - ``result_artifacts (experiment_id, artifact_type)``: artifact-type
          filters on a per-experiment basis lack a targeted index.
        """
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_val_exp_rep ON validation_diagnostics (experiment_id, rep_id);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_prov_exp_type ON provenance_records (experiment_id, record_type);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_replay_status ON replay_verifications (replay_status, replay_id);"
        )
        try:
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_ctrl_inv_status ON controlled_investigations (tenant_id, status, created_at_utc DESC);"
            )
        except sqlite3.OperationalError as exc:
            raise MigrationSchemaError(
                f"v8 index on controlled_investigations failed — missing column: {exc}"
            ) from exc
        try:
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_experiments_tenant_status ON experiments (tenant_id, status, created_at_utc DESC);"
            )
        except sqlite3.OperationalError as exc:
            raise MigrationSchemaError(
                f"v8 index on experiments failed — missing column: {exc}"
            ) from exc
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_artifacts_exp_type ON result_artifacts (experiment_id, artifact_type);"
        )
        # Optimise unfiltered history sort (tenant+date without status constraint)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_experiments_tenant_date ON experiments (tenant_id, created_at_utc DESC);"
        )

    def _apply_schema_v4(self, cursor: sqlite3.Cursor) -> None:
        """Apply schema version 4: Versioned Evidence Configuration Registry & validation history."""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS evidence_configurations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                config_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                name TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'standalone',
                parent_baseline_id TEXT,
                parent_baseline_version INTEGER,
                config_hash TEXT NOT NULL,
                representation_hash TEXT NOT NULL,
                composition_hash TEXT NOT NULL,
                config_json TEXT NOT NULL,
                transformation_metadata_json TEXT NOT NULL DEFAULT '{}',
                latest_validation_outcome TEXT NOT NULL,
                is_executable INTEGER NOT NULL DEFAULT 0,
                created_at_utc TEXT NOT NULL,
                UNIQUE (tenant_id, config_id, version)
            );
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_evcfg_tenant_hash ON evidence_configurations (tenant_id, config_hash);"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_evcfg_tenant_parent ON evidence_configurations (tenant_id, parent_baseline_id, created_at_utc DESC);"
        )

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS evidence_validation_history (
                validation_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                config_id TEXT NOT NULL,
                config_version INTEGER,
                config_hash TEXT NOT NULL,
                baseline_config_id TEXT,
                overall_outcome TEXT NOT NULL,
                is_executable INTEGER NOT NULL,
                primary_reason TEXT NOT NULL,
                result_json TEXT NOT NULL,
                validated_at_utc TEXT NOT NULL
            );
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_evval_tenant_cfg ON evidence_validation_history (tenant_id, config_id, validated_at_utc DESC);"
        )

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS experiment_evidence_links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tenant_id TEXT NOT NULL,
                experiment_id TEXT NOT NULL,
                rep_id TEXT NOT NULL,
                config_id TEXT NOT NULL,
                config_version INTEGER NOT NULL,
                config_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                validation_id TEXT,
                linked_at_utc TEXT NOT NULL,
                FOREIGN KEY (experiment_id) REFERENCES experiments (experiment_id) ON DELETE CASCADE,
                UNIQUE (experiment_id, rep_id)
            );
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_evlink_exp ON experiment_evidence_links (tenant_id, experiment_id);"
        )

    def _apply_schema_v3(self, cursor: sqlite3.Cursor) -> None:
        """Apply schema version 3: Replay verification and provenance audit storage."""
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS replay_verifications (
                replay_id TEXT PRIMARY KEY,
                experiment_id TEXT NOT NULL,
                tenant_id TEXT NOT NULL,
                actor_user_id TEXT,
                replay_status TEXT NOT NULL,
                manifest_hash_verified INTEGER NOT NULL,
                numerical_parity_verified INTEGER NOT NULL,
                classification_parity_verified INTEGER NOT NULL,
                max_numerical_diff REAL,
                replay_provenance_sha256 TEXT,
                details_json TEXT NOT NULL,
                executed_at_utc TEXT NOT NULL,
                FOREIGN KEY (experiment_id) REFERENCES experiments (experiment_id) ON DELETE CASCADE
            );
        """)
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_replay_exp ON replay_verifications (experiment_id, executed_at_utc);"
        )

    def _apply_schema_v2(self, cursor: sqlite3.Cursor) -> None:
        """Apply schema version 2: Multi-tenant isolation and tenant-scoped indexing."""
        cursor.execute("PRAGMA table_info(experiments);")
        existing_cols = [col[1] for col in cursor.fetchall()]
        if "tenant_id" not in existing_cols:
            cursor.execute("ALTER TABLE experiments ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'default_tenant';")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_experiments_tenant ON experiments (tenant_id, created_at_utc);")

    def _apply_schema_v1(self, cursor: sqlite3.Cursor) -> None:
        """Apply schema version 1 tables and indexes."""
        # 1. Experiments
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS experiments (
                experiment_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL DEFAULT 'default_tenant',
                name TEXT NOT NULL,
                manifest_hash TEXT NOT NULL,
                status TEXT NOT NULL,
                is_full_success INTEGER NOT NULL DEFAULT 0,
                is_partial_scientific_failure INTEGER NOT NULL DEFAULT 0,
                created_at_utc TEXT NOT NULL,
                started_at_utc TEXT,
                completed_at_utc TEXT,
                duration_seconds REAL,
                global_seed INTEGER NOT NULL,
                manifest_json TEXT NOT NULL,
                error_message TEXT
            );
        """)
        # Backward-compatible column migration for existing databases
        cursor.execute("PRAGMA table_info(experiments);")
        existing_cols = [col[1] for col in cursor.fetchall()]
        if "tenant_id" not in existing_cols:
            cursor.execute("ALTER TABLE experiments ADD COLUMN tenant_id TEXT NOT NULL DEFAULT 'default_tenant';")

        cursor.execute("CREATE INDEX IF NOT EXISTS idx_experiments_status ON experiments (status);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_experiments_created ON experiments (created_at_utc);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_experiments_tenant ON experiments (tenant_id, created_at_utc);")

        # 2. Lifecycle Events
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS lifecycle_events (
                event_id TEXT PRIMARY KEY,
                experiment_id TEXT NOT NULL,
                timestamp_utc TEXT NOT NULL,
                previous_state TEXT,
                new_state TEXT NOT NULL,
                event_type TEXT NOT NULL,
                diagnostic_info_json TEXT NOT NULL,
                FOREIGN KEY (experiment_id) REFERENCES experiments (experiment_id) ON DELETE CASCADE
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_lifecycle_exp ON lifecycle_events (experiment_id, timestamp_utc);")

        # 3. Representations
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS representations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experiment_id TEXT NOT NULL,
                rep_id TEXT NOT NULL,
                status TEXT NOT NULL,
                validation_passed INTEGER NOT NULL,
                regional_trend REAL,
                hac_se REAL,
                seasonal_amplitude REAL,
                seasonal_phase_rad REAL,
                config_json TEXT NOT NULL,
                result_json TEXT NOT NULL,
                provenance_hash TEXT,
                error_message TEXT,
                FOREIGN KEY (experiment_id) REFERENCES experiments (experiment_id) ON DELETE CASCADE,
                UNIQUE (experiment_id, rep_id)
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_reps_exp ON representations (experiment_id);")

        # 4. Comparisons
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS comparisons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experiment_id TEXT NOT NULL,
                comparison_id TEXT NOT NULL,
                baseline_id TEXT NOT NULL,
                alternative_id TEXT NOT NULL,
                changed_dimension TEXT NOT NULL,
                status TEXT NOT NULL,
                delta_trend REAL,
                paired_se REAL,
                tost_p_value REAL,
                stability_status TEXT,
                is_directional_reversal INTEGER,
                details_json TEXT NOT NULL,
                error_message TEXT,
                FOREIGN KEY (experiment_id) REFERENCES experiments (experiment_id) ON DELETE CASCADE,
                UNIQUE (experiment_id, comparison_id)
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_comps_exp ON comparisons (experiment_id);")

        # 5. Provenance Records
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS provenance_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experiment_id TEXT NOT NULL,
                record_type TEXT NOT NULL,
                canonical_sha256 TEXT NOT NULL,
                provenance_json TEXT NOT NULL,
                FOREIGN KEY (experiment_id) REFERENCES experiments (experiment_id) ON DELETE CASCADE
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_prov_exp ON provenance_records (experiment_id);")

        # 6. Result Artifacts
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS result_artifacts (
                artifact_id TEXT PRIMARY KEY,
                experiment_id TEXT NOT NULL,
                associated_id TEXT NOT NULL,
                artifact_type TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL,
                sha256_checksum TEXT NOT NULL,
                created_at_utc TEXT NOT NULL,
                FOREIGN KEY (experiment_id) REFERENCES experiments (experiment_id) ON DELETE CASCADE
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_artifacts_exp ON result_artifacts (experiment_id);")

        # 7. Validation Diagnostics
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS validation_diagnostics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                experiment_id TEXT NOT NULL,
                rep_id TEXT NOT NULL,
                check_name TEXT NOT NULL,
                passed INTEGER NOT NULL,
                message TEXT NOT NULL,
                timestamp_utc TEXT NOT NULL,
                FOREIGN KEY (experiment_id) REFERENCES experiments (experiment_id) ON DELETE CASCADE
            );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_val_exp ON validation_diagnostics (experiment_id);")

    def save_experiment_init(
        self,
        manifest: ExperimentManifestModel,
        initial_state: LifecycleState = LifecycleState.CREATED,
        global_seed: int = 42,
        tenant_id: str = "default_tenant",
    ) -> None:
        """Record the initial experiment record in SQLite if not already present."""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT status FROM experiments WHERE experiment_id = ?;", (manifest.experiment_id,))
            if cursor.fetchone() is not None:
                # Experiment record already exists; do not overwrite or reset state
                return
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, tenant_id, name, manifest_hash, status, is_full_success,
                    is_partial_scientific_failure, created_at_utc, global_seed,
                    manifest_json
                ) VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, ?);
                """,
                (
                    manifest.experiment_id,
                    tenant_id,
                    manifest.name,
                    manifest.manifest_hash,
                    initial_state.value,
                    manifest.created_at_utc,
                    global_seed,
                    manifest.model_dump_json(),
                ),
            )
            conn.commit()

    def record_lifecycle_event(
        self,
        experiment_id: str,
        event: LifecycleEvent,
        allow_if_terminal: bool = False,
    ) -> None:
        """Record a lifecycle state transition in SQLite, ignoring stale events once already terminal."""
        with self.get_connection() as conn:
            if not allow_if_terminal:
                row = conn.execute(
                    "SELECT status FROM experiments WHERE experiment_id = ?;",
                    (experiment_id,),
                ).fetchone()
                if row and row["status"] in ("COMPLETED", "FAILED", "PARTIAL_FAILURE", "CANCELLED"):
                    return
            conn.execute(
                """
                INSERT INTO lifecycle_events (
                    event_id, experiment_id, timestamp_utc, previous_state,
                    new_state, event_type, diagnostic_info_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    event.event_id,
                    experiment_id,
                    event.timestamp_utc,
                    event.previous_state.value if event.previous_state else None,
                    event.new_state.value,
                    event.event_type,
                    json.dumps(event.diagnostic_info),
                ),
            )
            # Update status on experiments table only on genuine state change while non-terminal
            if event.previous_state != event.new_state:
                conn.execute(
                    """
                    UPDATE experiments SET status = ?
                    WHERE experiment_id = ?
                      AND status NOT IN ('COMPLETED', 'FAILED', 'PARTIAL_FAILURE', 'CANCELLED')
                      AND NOT (
                          status = 'CANCELLING'
                          AND ? IN ('RUNNING', 'QUEUED', 'VALIDATING', 'COMPLETED', 'PARTIAL_FAILURE')
                      );
                    """,
                    (event.new_state.value, experiment_id, event.new_state.value),
                )
            conn.commit()

    def _is_aborted_terminal_conn(self, conn: sqlite3.Connection, experiment_id: str) -> bool:
        """Return True if an experiment is already marked FAILED or CANCELLED (blocks late/stale worker writes)."""
        row = conn.execute(
            "SELECT status FROM experiments WHERE experiment_id = ?;",
            (experiment_id,),
        ).fetchone()
        return bool(row and row["status"] in (LifecycleState.FAILED.value, LifecycleState.CANCELLED.value))

    def save_representation_result(
        self,
        experiment_id: str,
        res: RepresentationExecutionResult,
    ) -> None:
        """Persist representation execution results unless the experiment was aborted/timed out."""
        trend = res.hac_inference.trend if res.hac_inference else None
        hac_se = res.hac_inference.hac_se if res.hac_inference else None
        amp = res.hac_inference.amplitude if res.hac_inference else None
        phase = res.hac_inference.phase_radians if res.hac_inference else None

        with self.get_connection() as conn:
            if self._is_aborted_terminal_conn(conn, experiment_id):
                return
            conn.execute(
                """
                INSERT OR REPLACE INTO representations (
                    experiment_id, rep_id, status, validation_passed,
                    regional_trend, hac_se, seasonal_amplitude, seasonal_phase_rad,
                    config_json, result_json, provenance_hash, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    experiment_id,
                    res.rep_id,
                    res.status,
                    1 if res.validation_passed else 0,
                    trend,
                    hac_se,
                    amp,
                    phase,
                    res.config.model_dump_json(),
                    res.model_dump_json(),
                    res.provenance_hash,
                    res.error_message,
                ),
            )
            conn.commit()

    def save_comparison_result(
        self,
        experiment_id: str,
        res: ComparisonExecutionResult,
    ) -> None:
        """Persist comparison and stability classification results."""
        delta_trend = res.paired_inference.delta_trend if res.paired_inference else None
        paired_se = res.paired_inference.paired_se if res.paired_inference else None
        tost_p = res.stability_classification.tost_p_value if res.stability_classification else None
        stab_status = res.stability_classification.status.value if res.stability_classification else None
        dir_rev = 1 if (res.stability_classification and res.stability_classification.is_directional_reversal) else 0

        with self.get_connection() as conn:
            if self._is_aborted_terminal_conn(conn, experiment_id):
                return
            conn.execute(
                """
                INSERT OR REPLACE INTO comparisons (
                    experiment_id, comparison_id, baseline_id, alternative_id,
                    changed_dimension, status, delta_trend, paired_se,
                    tost_p_value, stability_status, is_directional_reversal,
                    details_json, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    experiment_id,
                    res.comparison_id,
                    res.baseline_id,
                    res.alternative_id,
                    res.changed_dimension,
                    res.status,
                    delta_trend,
                    paired_se,
                    tost_p,
                    stab_status,
                    dir_rev,
                    res.model_dump_json(),
                    res.error_message,
                ),
            )
            conn.commit()

    def save_provenance_record(
        self,
        experiment_id: str,
        record: ExperimentProvenanceRecord,
    ) -> None:
        """Persist master provenance record in SQLite."""
        with self.get_connection() as conn:
            if self._is_aborted_terminal_conn(conn, experiment_id):
                return
            conn.execute(
                """
                INSERT INTO provenance_records (
                    experiment_id, record_type, canonical_sha256, provenance_json
                ) VALUES (?, 'MASTER_PROVENANCE', ?, ?);
                """,
                (
                    experiment_id,
                    record.canonical_sha256,
                    record.model_dump_json(),
                ),
            )
            conn.commit()

    def _is_reparse_or_symlink(self, target: Path, stop_at: Optional[Path] = None) -> bool:
        """Return True if target or any intermediate parent below stop_at is a symlink or NTFS junction."""
        isjunction_fn = getattr(os.path, "isjunction", lambda _p: False)
        current = target
        stop_resolved = stop_at.resolve() if stop_at is not None else None
        visited = set()
        while True:
            key = str(current)
            if key in visited:
                break
            visited.add(key)
            if stop_resolved is not None:
                try:
                    if current == stop_resolved or current.resolve() == stop_resolved:
                        break
                except OSError:
                    pass
            if os.path.islink(current) or isjunction_fn(current):
                return True
            parent = current.parent
            if parent == current:
                break
            current = parent
        return False

    def _artifact_relative_reference(
        self,
        stored_path: str,
        *,
        tenant_id: Optional[str] = None,
        experiment_id: Optional[str] = None,
    ) -> Path:
        """Return the canonical root-relative artifact path for a stored reference.

        Accepts canonical relative references (``tenant/experiment/file``) and
        legacy absolute paths. Legacy absolute paths are mapped deterministically
        through ``OCEANX_LEGACY_ARTIFACT_ROOTS`` or a ``data/artifacts`` path
        segment. The mapped reference must still start with the owning tenant and
        experiment and may not contain traversal components.
        """
        raw = str(stored_path or "").strip()
        if not raw or "\x00" in raw:
            raise ValueError("Artifact path must be a non-empty path without NUL bytes.")
        normalized = raw.replace("\\", "/")
        lowered = normalized.lower()
        if "%2e" in lowered or "%2f" in lowered:
            raise ValueError(
                f"Artifact path contains encoded traversal sequences: '{stored_path}'."
            )

        is_absolute = normalized.startswith("/") or bool(re.match(r"^[A-Za-z]:", normalized))
        if is_absolute:
            base_prefix = self.artifact_dir.resolve().as_posix().rstrip("/") + "/"
            if lowered.startswith(base_prefix.lower()):
                tail = normalized[len(base_prefix):]
            else:
                tail = None
                for legacy_root in get_legacy_artifact_roots():
                    prefix = str(legacy_root).replace("\\", "/").rstrip("/") + "/"
                    if lowered.startswith(prefix.lower()):
                        tail = normalized[len(prefix):]
                        break
                if tail is None:
                    marker = "/data/artifacts/"
                    marker_index = lowered.rfind(marker)
                    if marker_index == -1:
                        raise ValueError(
                            f"Stored artifact path '{stored_path}' is outside the configured "
                            "artifact root and has no recognized legacy mapping."
                        )
                    tail = normalized[marker_index + len(marker):]
        else:
            tail = normalized

        if not tail:
            raise ValueError(f"Stored artifact path '{stored_path}' has no root-relative component.")
        relative = PurePosixPath(tail)
        if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
            raise ValueError(f"Stored artifact path '{stored_path}' contains traversal components.")
        if ":" in tail:
            raise ValueError(f"Stored artifact path '{stored_path}' contains a drive or stream separator.")
        if len(relative.parts) < 3:
            raise ValueError(
                f"Stored artifact path '{stored_path}' must include tenant, experiment and filename components."
            )
        if tenant_id is not None and relative.parts[0] != tenant_id:
            raise PermissionError(
                "Artifact path tenant does not match the owning experiment tenant."
            )
        if experiment_id is not None and relative.parts[1] != experiment_id:
            raise PermissionError(
                "Artifact path experiment does not match the owning experiment."
            )
        return Path(*relative.parts)

    def _expected_experiment_artifact_dir(self, tenant_id: str, experiment_id: str) -> Path:
        """Return the resolved tenant/experiment artifact directory without creating it."""
        base = self.artifact_dir.resolve()
        expected = (base / tenant_id / experiment_id).resolve()
        if not expected.is_relative_to(base):
            raise ValueError("Artifact directory escapes the configured artifact root.")
        return expected

    def canonical_artifact_reference(
        self,
        path: Path,
        *,
        tenant_id: str,
        experiment_id: str,
    ) -> str:
        """Validate an on-disk artifact path and return its portable canonical reference.

        New database records store this root-relative POSIX reference instead of a
        machine-specific absolute path. The path must resolve inside the tenant's
        experiment directory and must not traverse a symlink or reparse point.
        """
        base_dir = self.artifact_dir.resolve()
        candidate = Path(path)
        if not candidate.is_absolute():
            candidate = base_dir / candidate
        if self._is_reparse_or_symlink(candidate, stop_at=base_dir):
            raise ValueError(f"Artifact symlink or junction escape detected: '{path}'.")
        resolved = candidate.resolve()
        expected_dir = self._expected_experiment_artifact_dir(tenant_id, experiment_id)
        if not resolved.is_relative_to(expected_dir):
            raise ValueError(
                f"Artifact path traversal escape detected: '{path}' resolves outside '{expected_dir}'."
            )
        return resolved.relative_to(base_dir).as_posix()

    def save_artifact_metadata(
        self,
        artifact: ArtifactMetadata,
    ) -> None:
        """Persist artifact metadata with strict containment and portable path storage."""
        safe_exp_id = self._validate_safe_identifier(artifact.experiment_id, "experiment_id")
        # Enforce containment before the ownership lookup so traversal attempts are
        # rejected identically whether or not the target experiment exists.
        base_dir = self.artifact_dir.resolve()
        raw_candidate = Path(artifact.file_path)
        if raw_candidate.is_absolute():
            resolved_candidate = raw_candidate.resolve()
            if not resolved_candidate.is_relative_to(base_dir):
                legacy_roots = [root.resolve() for root in get_legacy_artifact_roots()]
                has_marker = "/data/artifacts/" in raw_candidate.as_posix().lower()
                if not has_marker and not any(
                    resolved_candidate.is_relative_to(root) for root in legacy_roots
                ):
                    raise ValueError(
                        f"Artifact path traversal escape detected: '{artifact.file_path}' resolves "
                        f"outside '{base_dir}'."
                    )
        with self.get_connection() as conn:
            owner_row = conn.execute(
                "SELECT tenant_id FROM experiments WHERE experiment_id = ?;",
                (safe_exp_id,),
            ).fetchone()
            if owner_row is None:
                raise ValueError(
                    f"Cannot persist artifact for unknown experiment '{safe_exp_id}'."
                )
            tenant_id = self._validate_tenant_id(owner_row["tenant_id"])
            relative = self._artifact_relative_reference(
                artifact.file_path,
                tenant_id=tenant_id,
                experiment_id=safe_exp_id,
            )
            raw_path = base_dir / relative
            if self._is_reparse_or_symlink(raw_path, stop_at=base_dir):
                raise ValueError(
                    f"Artifact symlink or junction escape detected: '{artifact.file_path}'."
                )
            art_path = raw_path.resolve()
            expected_dir = self._expected_experiment_artifact_dir(tenant_id, safe_exp_id)
            if not art_path.is_relative_to(expected_dir):
                raise ValueError(
                    f"Artifact path traversal escape detected: '{artifact.file_path}' resolves "
                    f"outside '{expected_dir}'."
                )
            canonical_reference = relative.as_posix()

            if self._is_aborted_terminal_conn(conn, artifact.experiment_id):
                return
            # Never let a write re-point an existing artifact row at another
            # experiment. ``INSERT OR REPLACE`` previously did exactly that when
            # two experiments produced the same artifact id, silently removing
            # the artifact from the first experiment. Re-saving the same
            # experiment's artifact (resume/replay) stays idempotent.
            owner = conn.execute(
                "SELECT experiment_id FROM result_artifacts WHERE artifact_id = ?;",
                (artifact.artifact_id,),
            ).fetchone()
            if owner is not None and owner[0] != artifact.experiment_id:
                raise ValueError(
                    f"Artifact id '{artifact.artifact_id}' already belongs to experiment "
                    f"'{owner[0]}'; refusing to reassign it to '{artifact.experiment_id}'."
                )
            cursor = conn.execute(
                """
                INSERT INTO result_artifacts (
                    artifact_id, experiment_id, associated_id, artifact_type,
                    file_path, file_size_bytes, sha256_checksum, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(artifact_id) DO UPDATE SET
                    associated_id = excluded.associated_id,
                    artifact_type = excluded.artifact_type,
                    file_path = excluded.file_path,
                    file_size_bytes = excluded.file_size_bytes,
                    sha256_checksum = excluded.sha256_checksum,
                    created_at_utc = excluded.created_at_utc
                WHERE result_artifacts.experiment_id = excluded.experiment_id;
                """,
                (
                    artifact.artifact_id,
                    artifact.experiment_id,
                    artifact.associated_id,
                    artifact.artifact_type,
                    canonical_reference,
                    artifact.file_size_bytes,
                    artifact.sha256_checksum,
                    artifact.created_at_utc,
                ),
            )
            # The owner check above runs outside a write lock, so a concurrent
            # writer could claim the id between the check and the upsert. The
            # conditional DO UPDATE then changes nothing; refuse loudly rather
            # than report a save that did not happen.
            if cursor.rowcount == 0:
                conn.rollback()
                raise ValueError(
                    f"Artifact id '{artifact.artifact_id}' already belongs to another "
                    f"experiment; refusing to reassign it to '{artifact.experiment_id}'."
                )
            conn.commit()

    def update_experiment_completion(
        self,
        experiment_id: str,
        summary: ExperimentExecutionSummary,
        terminal_event: Optional[LifecycleEvent] = None,
    ) -> None:
        """
        Update experiment final status, timing, and error details atomically
        (including optional terminal lifecycle event) while never overwriting a
        different already-terminal state (e.g., WORKER_TIMEOUT -> FAILED).
        """
        target_status = summary.lifecycle_state.value
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.execute(
                """
                UPDATE experiments SET
                    status = ?,
                    is_full_success = ?,
                    is_partial_scientific_failure = ?,
                    started_at_utc = ?,
                    completed_at_utc = ?,
                    duration_seconds = ?,
                    error_message = COALESCE(?, error_message)
                WHERE experiment_id = ?
                  AND (
                      status NOT IN ('COMPLETED', 'FAILED', 'PARTIAL_FAILURE', 'CANCELLED', 'CANCELLING')
                      OR (status = 'CANCELLING' AND ? = 'CANCELLED')
                      OR (status = ? AND completed_at_utc IS NULL)
                  );
                """,
                (
                    target_status,
                    1 if summary.is_full_success else 0,
                    1 if summary.is_partial_scientific_failure else 0,
                    summary.started_at_utc,
                    summary.completed_at_utc,
                    summary.duration_seconds,
                    "\n".join(summary.error_details) if summary.error_details else None,
                    experiment_id,
                    target_status,
                    target_status,
                ),
            )
            if terminal_event is not None and cur.rowcount > 0:
                conn.execute(
                    """
                    INSERT INTO lifecycle_events (
                        event_id, experiment_id, timestamp_utc, previous_state,
                        new_state, event_type, diagnostic_info_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        terminal_event.event_id,
                        experiment_id,
                        terminal_event.timestamp_utc,
                        terminal_event.previous_state.value if terminal_event.previous_state else None,
                        terminal_event.new_state.value,
                        terminal_event.event_type,
                        json.dumps(terminal_event.diagnostic_info),
                    ),
                )
            conn.commit()

    def record_terminal_failure(
        self,
        *,
        experiment_id: str,
        tenant_id: str,
        error_message: str,
        now_utc: str,
        event_type: str = "EXPERIMENT_FAILED",
        diagnostic_info: Optional[Dict[str, Any]] = None,
        duration_seconds: Optional[float] = None,
    ) -> bool:
        """
        Atomically mark a non-terminal experiment FAILED and append its terminal
        lifecycle event in a single SQLite transaction so pollers never observe
        FAILED status before the corresponding lifecycle transition exists.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            row = conn.execute(
                "SELECT status FROM experiments WHERE experiment_id = ? AND tenant_id = ?;",
                (experiment_id, valid_tenant),
            ).fetchone()
            if not row or row["status"] in ("COMPLETED", "FAILED", "PARTIAL_FAILURE", "CANCELLED"):
                return False
            prev_status = row["status"]
            if duration_seconds is not None:
                cur = conn.execute(
                    """
                    UPDATE experiments
                    SET status = ?, error_message = ?, completed_at_utc = COALESCE(completed_at_utc, ?), duration_seconds = ?
                    WHERE experiment_id = ? AND tenant_id = ?
                      AND status NOT IN ('COMPLETED', 'FAILED', 'PARTIAL_FAILURE', 'CANCELLED');
                    """,
                    (LifecycleState.FAILED.value, error_message, now_utc, duration_seconds, experiment_id, valid_tenant),
                )
            else:
                cur = conn.execute(
                    """
                    UPDATE experiments
                    SET status = ?, error_message = ?, completed_at_utc = COALESCE(completed_at_utc, ?)
                    WHERE experiment_id = ? AND tenant_id = ?
                      AND status NOT IN ('COMPLETED', 'FAILED', 'PARTIAL_FAILURE', 'CANCELLED');
                    """,
                    (LifecycleState.FAILED.value, error_message, now_utc, experiment_id, valid_tenant),
                )
            if cur.rowcount == 0:
                return False
            conn.execute(
                """
                INSERT INTO lifecycle_events (
                    event_id, experiment_id, timestamp_utc, previous_state,
                    new_state, event_type, diagnostic_info_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    f"evt_{uuid.uuid4().hex[:12]}",
                    experiment_id,
                    now_utc,
                    prev_status,
                    LifecycleState.FAILED.value,
                    event_type,
                    json.dumps(diagnostic_info or {}),
                ),
            )
            conn.commit()
            return True

    def record_validation_diagnostic(
        self,
        experiment_id: str,
        rep_id: str,
        check_name: str,
        passed: bool,
        message: str,
    ) -> None:
        """Record an explicit validation check result unless the experiment was aborted/timed out."""
        now = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            if self._is_aborted_terminal_conn(conn, experiment_id):
                return
            conn.execute(
                """
                INSERT INTO validation_diagnostics (
                    experiment_id, rep_id, check_name, passed, message, timestamp_utc
                ) VALUES (?, ?, ?, ?, ?, ?);
                """,
                (experiment_id, rep_id, check_name, 1 if passed else 0, message, now),
            )
            conn.commit()

    def _validate_tenant_id(self, tenant_id: str) -> str:
        """
        Enforce that tenant_id is a non-empty string without path traversal or forbidden characters.
        Raises ValueError if invalid, missing, or empty (fail-closed).
        """
        if tenant_id is None:
            raise ValueError("tenant_id is required and cannot be None.")
        if not isinstance(tenant_id, str):
            raise ValueError(f"tenant_id must be a string, got {type(tenant_id).__name__}.")
        clean = tenant_id.strip()
        if not clean:
            raise ValueError("tenant_id cannot be empty or whitespace.")
        if any(seq in clean for seq in ("..", "/", "\\", "%2e", "%2f")):
            raise ValueError(f"Tenant identifier contains forbidden traversal sequences: '{tenant_id}'.")
        if not re.match(r"^[a-zA-Z0-9_\-]+$", clean):
            raise ValueError(f"Invalid characters in tenant_id '{clean}'. Must be alphanumeric, underscores, or hyphens.")
        return clean

    def get_validation_diagnostics(
        self,
        experiment_id: str,
        tenant_id: str,
    ) -> List[Dict[str, Any]]:
        """Retrieve all recorded validation diagnostics for an experiment, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        if not self.get_experiment_summary(experiment_id, tenant_id=valid_tenant):
            return []

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, experiment_id, rep_id, check_name, passed, message, timestamp_utc
                FROM validation_diagnostics
                WHERE experiment_id = ? AND rep_id != '__STAGE__'
                ORDER BY id ASC;
                """,
                (experiment_id,),
            )
            rows = cursor.fetchall()
            return [
                {
                    "id": r[0],
                    "experiment_id": r[1],
                    "rep_id": r[2],
                    "check_name": r[3],
                    "passed": bool(r[4]),
                    "message": r[5],
                    "timestamp_utc": r[6],
                }
                for r in rows
            ]

    def record_stage_progress(
        self,
        experiment_id: str,
        stage_event: str,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Record an intra-RUNNING pipeline stage milestone without polluting state-transition lifecycle_events."""
        self.record_validation_diagnostic(
            experiment_id=experiment_id,
            rep_id="__STAGE__",
            check_name=stage_event,
            passed=True,
            message=json.dumps(details or {}),
        )

    def get_stage_progress_history(
        self,
        experiment_id: str,
        tenant_id: str,
    ) -> List[Dict[str, Any]]:
        """Retrieve ordered intra-RUNNING execution stage milestones for an experiment."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        if not self.get_experiment_summary(experiment_id, tenant_id=valid_tenant):
            return []
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, check_name, message, timestamp_utc
                FROM validation_diagnostics
                WHERE experiment_id = ? AND rep_id = '__STAGE__'
                ORDER BY id ASC;
                """,
                (experiment_id,),
            )
            rows = cursor.fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                try:
                    info = json.loads(r[2]) if r[2] else {}
                except Exception:
                    info = {}
                out.append(
                    {
                        "id": r[0],
                        "check_name": r[1],
                        "details": info,
                        "timestamp_utc": r[3],
                    }
                )
            return out

    def get_tenant_artifact_dir(self, tenant_id: str, experiment_id: str) -> Path:
        """
        Return a safely contained directory path for a tenant's experiment artifacts.
        Guarantees path remains strictly inside self.artifact_dir and raises ValueError on traversal or invalid IDs.
        """
        if not tenant_id or not experiment_id:
            raise ValueError(f"tenant_id and experiment_id are required (got tenant='{tenant_id}', exp='{experiment_id}').")

        # Explicit check for path traversal patterns and directory separators
        if any(seq in str(tenant_id) for seq in ("..", "/", "\\", "%2e", "%2f")) or any(
            seq in str(experiment_id) for seq in ("..", "/", "\\", "%2e", "%2f")
        ):
            raise ValueError(f"Artifact directory traversal attempt: '{tenant_id}/{experiment_id}' contains forbidden traversal sequences.")

        # Enforce alphanumeric, hyphen, underscore pattern
        if not re.match(r"^[a-zA-Z0-9_\-]+$", tenant_id):
            raise ValueError(f"Invalid characters in tenant_id '{tenant_id}'. Must be alphanumeric, underscores, or hyphens.")
        if not re.match(r"^[a-zA-Z0-9_\-]+$", experiment_id):
            raise ValueError(f"Invalid characters in experiment_id '{experiment_id}'. Must be alphanumeric, underscores, or hyphens.")

        with self._dir_lock:
            base = self.artifact_dir.resolve()
            target = (base / tenant_id / experiment_id).resolve()
            if not target.is_relative_to(base):
                raise ValueError(f"Artifact directory traversal attempt: '{tenant_id}/{experiment_id}' resolves outside '{base}'.")
            target.mkdir(parents=True, exist_ok=True)
            return target

    def _tree_contains_reparse(self, root: Path) -> bool:
        """Return True if ``root`` or any entry below it is a symlink/reparse point."""
        if self._is_reparse_or_symlink(root):
            return True
        isjunction_fn = getattr(os.path, "isjunction", lambda _p: False)
        for current, dirnames, filenames in os.walk(root, followlinks=False):
            current_path = Path(current)
            for name in list(dirnames) + list(filenames):
                candidate = current_path / name
                if os.path.islink(candidate) or isjunction_fn(candidate):
                    return True
        return False

    def migrate_legacy_artifacts(self) -> Dict[str, Any]:
        """
        Safely and idempotently migrate unpartitioned artifacts into
        ``<artifact_root>/<tenant_id>/<experiment_id>/``.

        Safety properties:
        - symlinks, junctions and Windows reparse points are rejected, never traversed;
        - files are copied and checksum-verified before any database row is rewritten;
        - database rows for one experiment are updated in a single transaction;
        - source files are deleted only after the database commit succeeds;
        - conflicting destinations are preserved and reported, never overwritten;
        - a rerun is idempotent and completes an interrupted operation.
        """
        base = self.artifact_dir.resolve()
        if not base.exists():
            return {"migrated": 0, "skipped": 0, "errors": []}

        if self._is_reparse_or_symlink(base):
            return {
                "migrated": 0,
                "skipped": 0,
                "errors": [f"Artifact root '{base}' is a symlink or reparse point; refusing to migrate."],
            }

        # Query all experiments to map experiment_id -> tenant_id
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT experiment_id, tenant_id FROM experiments;")
            exp_to_tenant = dict(cursor.fetchall())

        known_tenant_dirs = {
            "default_tenant",
            "tenant_alpha",
            "tenant_beta",
            "admin_tenant",
            "unassigned",
            "legacy",
        } | {t for t in exp_to_tenant.values() if t}

        migrated_count = 0
        skipped_count = 0
        files_migrated = 0
        rows_updated = 0
        errors: List[str] = []

        def _calc_sha(fpath: Path) -> str:
            hasher = hashlib.sha256()
            with open(fpath, "rb") as handle:
                while chunk := handle.read(65536):
                    hasher.update(chunk)
            return hasher.hexdigest()

        # Find direct subdirectories of artifact_dir that match experiment_ids.
        for child in sorted(base.iterdir()):
            if child.name in known_tenant_dirs:
                continue
            if not child.is_dir():
                continue
            if self._is_reparse_or_symlink(child, stop_at=base):
                errors.append(
                    f"Refusing to migrate legacy artifact directory '{child.name}': symlink or reparse point."
                )
                continue

            exp_id = child.name
            tenant_id = exp_to_tenant.get(exp_id)
            if not tenant_id:
                # Preserve unmapped directories without following any nested link.
                if self._tree_contains_reparse(child):
                    errors.append(
                        f"Refusing to move unmapped directory '{child.name}': contains a symlink or reparse point."
                    )
                    continue
                unassigned_dir = base / "unassigned" / exp_id
                unassigned_dir.parent.mkdir(parents=True, exist_ok=True)
                if not unassigned_dir.exists():
                    try:
                        shutil.move(str(child), str(unassigned_dir))
                    except Exception as exc:
                        errors.append(f"Could not move unmapped dir {child.name}: {exc}")
                skipped_count += 1
                continue

            try:
                target_dir = self.get_tenant_artifact_dir(tenant_id, exp_id)
            except Exception as exc:
                errors.append(f"Failed resolving target directory for '{exp_id}': {exc}")
                continue

            staged: List[Tuple[Path, Path, str]] = []
            try:
                with self._dir_lock:
                    for item in sorted(child.iterdir()):
                        if self._is_reparse_or_symlink(item, stop_at=base):
                            errors.append(
                                f"Refusing artifact '{item.name}' in '{exp_id}': symlink or reparse point."
                            )
                            continue
                        if item.is_dir():
                            errors.append(
                                f"Refusing nested directory '{item.name}' in legacy artifact dir '{exp_id}'."
                            )
                            continue
                        if not item.is_file():
                            errors.append(f"Refusing non-regular artifact '{item.name}' in '{exp_id}'.")
                            continue

                        destination = target_dir / item.name
                        if self._is_reparse_or_symlink(destination, stop_at=base):
                            errors.append(
                                f"Refusing existing destination '{destination.name}': symlink or reparse point."
                            )
                            continue
                        try:
                            source_sha = _calc_sha(item)
                        except OSError as exc:
                            errors.append(f"Could not hash source '{item.name}': {exc}")
                            continue

                        if destination.exists():
                            if not destination.is_file():
                                errors.append(
                                    f"Conflicting non-file destination for '{item.name}'; source preserved."
                                )
                                continue
                            destination_sha = _calc_sha(destination)
                            if destination_sha != source_sha:
                                errors.append(
                                    f"Checksum mismatch for existing target '{item.name}': "
                                    f"{source_sha} vs {destination_sha}; source preserved."
                                )
                                continue
                            staged.append((item, destination, source_sha))
                            continue

                        temporary = destination.with_name(
                            destination.name + f".{uuid.uuid4().hex}.partial"
                        )
                        try:
                            shutil.copy2(item, temporary)
                            if temporary.stat().st_size != item.stat().st_size:
                                raise OSError("copied size does not match source")
                            copied_sha = _calc_sha(temporary)
                            if copied_sha != source_sha:
                                raise OSError("copied SHA-256 does not match source")
                            os.replace(temporary, destination)
                        except OSError as exc:
                            errors.append(f"Failed copying '{item.name}' for '{exp_id}': {exc}")
                            if temporary.exists():
                                try:
                                    temporary.unlink()
                                except OSError:
                                    pass
                            continue
                        staged.append((item, destination, source_sha))

                    if not staged:
                        continue

                    # One transaction per experiment. The verified destination files
                    # already exist, so a rollback leaves the source files intact.
                    with self.get_connection() as conn:
                        conn.execute("BEGIN IMMEDIATE;")
                        for _source, destination, _sha in staged:
                            escaped_name = (
                                destination.name.replace("\\", "\\\\")
                                .replace("%", "\\%")
                                .replace("_", "\\_")
                            )
                            cursor = conn.execute(
                                """
                                UPDATE result_artifacts
                                SET file_path = ?
                                WHERE experiment_id = ?
                                  AND (file_path LIKE ? ESCAPE '\\' OR file_path LIKE ? ESCAPE '\\');
                                """,
                                (
                                    destination.relative_to(base).as_posix(),
                                    exp_id,
                                    f"%/{escaped_name}",
                                    f"%\\{escaped_name}",
                                ),
                            )
                            rows_updated += max(cursor.rowcount, 0)
                        conn.commit()

                    # Delete sources only after the database commit succeeded.
                    for source, _destination, _sha in staged:
                        try:
                            source.unlink()
                            files_migrated += 1
                        except OSError as exc:
                            errors.append(
                                f"Migrated '{source.name}' but could not remove the legacy source: {exc}"
                            )

                    try:
                        child.rmdir()
                    except OSError:
                        pass
                migrated_count += 1
            except Exception as exc:
                errors.append(f"Failed migrating legacy artifact dir {child.name}: {exc}")

        logger.info(
            "Artifact migration completed: %d directories, %d files, %d rows updated, "
            "%d unassigned, %d errors.",
            migrated_count,
            files_migrated,
            rows_updated,
            skipped_count,
            len(errors),
        )
        return {
            "migrated": migrated_count,
            "skipped": skipped_count,
            "files_migrated": files_migrated,
            "rows_updated": rows_updated,
            "errors": errors,
        }

    def _inspect_artifact_reference(
        self,
        stored_path: str,
        tenant_id: str,
        experiment_id: str,
        expected_sha256: str,
        expected_size: int,
        *,
        check_hash: bool,
    ) -> Tuple[str, Optional[Path], Optional[Path]]:
        """Classify one stored artifact reference without writing anything."""
        try:
            relative = self._artifact_relative_reference(
                stored_path,
                tenant_id=tenant_id,
                experiment_id=experiment_id,
            )
        except PermissionError:
            return "identity_mismatch", None, None
        except ValueError:
            return "invalid_path", None, None

        base = self.artifact_dir.resolve()
        expected_dir = self._expected_experiment_artifact_dir(tenant_id, experiment_id)
        candidate = base / relative
        if self._is_reparse_or_symlink(candidate, stop_at=base):
            return "access_blocked", relative, None
        try:
            resolved = candidate.resolve(strict=True)
        except FileNotFoundError:
            return "missing", relative, None
        except OSError:
            return "access_blocked", relative, None
        if not resolved.is_relative_to(expected_dir):
            return "identity_mismatch", relative, resolved
        if not resolved.is_file():
            return "missing", relative, resolved
        if expected_size and resolved.stat().st_size != expected_size:
            return "size_mismatch", relative, resolved
        if check_hash:
            expected = (expected_sha256 or "").strip().lower()
            if not expected:
                return "checksum_mismatch", relative, resolved
            hasher = hashlib.sha256()
            with open(resolved, "rb") as handle:
                while chunk := handle.read(1024 * 1024):
                    hasher.update(chunk)
            if not secrets.compare_digest(hasher.hexdigest().lower(), expected):
                return "checksum_mismatch", relative, resolved
        return "verified", relative, resolved

    def _artifact_rows_with_tenants(self) -> List[sqlite3.Row]:
        """Read artifact rows with their owning tenant using a read-only connection."""
        with contextlib.closing(self._connect_read_only()) as conn:
            conn.row_factory = sqlite3.Row
            return conn.execute(
                """
                SELECT ra.artifact_id, ra.experiment_id, ra.associated_id,
                       ra.artifact_type, ra.file_path, ra.file_size_bytes,
                       ra.sha256_checksum, e.tenant_id
                FROM result_artifacts AS ra
                JOIN experiments AS e ON e.experiment_id = ra.experiment_id
                ORDER BY ra.experiment_id, ra.artifact_id;
                """
            ).fetchall()

    def verify_artifact_inventory(
        self,
        *,
        check_hashes: bool = True,
        tenant_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Verify every artifact reference resolves inside its tenant scope.

        Returns per-status counts and the identifiers that failed. ``check_hashes``
        re-reads every file; callers may disable it for a fast containment-only
        preflight.
        """
        valid_tenant = self._validate_tenant_id(tenant_id) if tenant_id is not None else None
        counts: Dict[str, int] = {}
        failures: List[Dict[str, Any]] = []
        total = 0
        for row in self._artifact_rows_with_tenants():
            if valid_tenant is not None and row["tenant_id"] != valid_tenant:
                continue
            total += 1
            status, relative, resolved = self._inspect_artifact_reference(
                row["file_path"],
                row["tenant_id"],
                row["experiment_id"],
                row["sha256_checksum"],
                int(row["file_size_bytes"] or 0),
                check_hash=check_hashes,
            )
            counts[status] = counts.get(status, 0) + 1
            if status != "verified":
                failures.append(
                    {
                        "artifact_id": row["artifact_id"],
                        "experiment_id": row["experiment_id"],
                        "tenant_id": row["tenant_id"],
                        "stored_path": row["file_path"],
                        "relative_path": relative.as_posix() if relative is not None else None,
                        "resolved_path": str(resolved) if resolved is not None else None,
                        "status": status,
                    }
                )
        return {
            "db_path": str(self.db_path.resolve()),
            "artifact_dir": str(self.artifact_dir.resolve()),
            "rows": total,
            "verified": counts.get("verified", 0),
            "status_counts": dict(sorted(counts.items())),
            "failures": failures,
            "check_hashes": check_hashes,
        }

    def _create_verified_database_backup(self, backup_dir: Optional[Path] = None) -> Dict[str, Any]:
        """Create and verify a durable copy of the database before a path rewrite."""
        base_dir = (
            Path(backup_dir)
            if backup_dir is not None
            else self.db_path.parent / "backups" / f"artifact_path_rebase_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
        )
        base_dir.mkdir(parents=True, exist_ok=True)
        target = base_dir / "release_pre_artifact_path_rebase.db"
        counter = 0
        while target.exists():
            counter += 1
            target = base_dir / f"release_pre_artifact_path_rebase_{counter}.db"
        source = sqlite3.connect(
            self.db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=30.0
        )
        try:
            destination = sqlite3.connect(str(target))
            try:
                source.backup(destination)
                destination.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            finally:
                destination.close()
        finally:
            source.close()

        hasher = hashlib.sha256()
        with open(target, "rb") as handle:
            while chunk := handle.read(1024 * 1024):
                hasher.update(chunk)
        digest = hasher.hexdigest()
        with contextlib.closing(sqlite3.connect(str(target))) as conn:
            integrity = str(conn.execute("PRAGMA integrity_check;").fetchone()[0])
            violations = len(conn.execute("PRAGMA foreign_key_check;").fetchall())
        if integrity.lower() != "ok" or violations:
            raise MigrationValidationError(
                f"Pre-rebase backup '{target}' failed validation "
                f"(integrity={integrity}, foreign_key_violations={violations})."
            )
        return {
            "path": str(target.resolve()),
            "sha256": digest,
            "size_bytes": target.stat().st_size,
            "integrity_check": integrity,
            "foreign_key_violations": violations,
        }

    def rebase_artifact_paths(
        self,
        *,
        dry_run: bool = True,
        backup_dir: Optional[Path] = None,
        require_all: bool = True,
    ) -> Dict[str, Any]:
        """Rewrite verified legacy absolute artifact paths to canonical references.

        Only ``result_artifacts.file_path`` is changed, inside one transaction,
        after every planned destination has been verified against its recorded
        size and SHA-256 and a verified database backup has been created. The
        caller is responsible for running this against a disposable copy first;
        the release database must not be modified without explicit authorization.
        """
        rows = self._artifact_rows_with_tenants()
        planned: List[sqlite3.Row] = []
        counts: Dict[str, int] = {}
        failures: List[Dict[str, Any]] = []
        already_canonical = 0

        for row in rows:
            status, relative, _resolved = self._inspect_artifact_reference(
                row["file_path"],
                row["tenant_id"],
                row["experiment_id"],
                row["sha256_checksum"],
                int(row["file_size_bytes"] or 0),
                check_hash=True,
            )
            if status != "verified" or relative is None:
                counts[status] = counts.get(status, 0) + 1
                failures.append(
                    {
                        "artifact_id": row["artifact_id"],
                        "experiment_id": row["experiment_id"],
                        "tenant_id": row["tenant_id"],
                        "stored_path": row["file_path"],
                        "status": status,
                    }
                )
                continue
            canonical = relative.as_posix()
            if row["file_path"] == canonical:
                already_canonical += 1
                counts["already_canonical"] = counts.get("already_canonical", 0) + 1
                continue
            planned.append(row)
            counts["ready"] = counts.get("ready", 0) + 1

        report: Dict[str, Any] = {
            "db_path": str(self.db_path.resolve()),
            "artifact_dir": str(self.artifact_dir.resolve()),
            "dry_run": dry_run,
            "rows": len(rows),
            "already_canonical": already_canonical,
            "planned_updates": len(planned),
            "status_counts": dict(sorted(counts.items())),
            "failures": failures,
            "backup": None,
            "updated": 0,
            "post_validation": None,
            "verified_after": None,
        }
        if require_all and (failures or len(planned) + already_canonical != len(rows)):
            report["error"] = "Not every artifact reference verified; refusing to rewrite any row."
            return report
        if dry_run or not planned:
            return report

        report["backup"] = self._create_verified_database_backup(backup_dir)
        pre_counts = {"result_artifacts": len(rows)}
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            inside_count = int(
                conn.execute("SELECT COUNT(*) FROM result_artifacts;").fetchone()[0]
            )
            if inside_count != len(rows):
                conn.rollback()
                raise MigrationValidationError(
                    f"Artifact row count changed before the rewrite transaction "
                    f"({len(rows)} -> {inside_count}); transaction rolled back."
                )
            for row in planned:
                canonical = self._artifact_relative_reference(
                    row["file_path"],
                    tenant_id=row["tenant_id"],
                    experiment_id=row["experiment_id"],
                ).as_posix()
                cursor = conn.execute(
                    """
                    UPDATE result_artifacts
                    SET file_path = ?
                    WHERE artifact_id = ? AND experiment_id = ? AND file_path = ?;
                    """,
                    (canonical, row["artifact_id"], row["experiment_id"], row["file_path"]),
                )
                if cursor.rowcount != 1:
                    conn.rollback()
                    raise MigrationValidationError(
                        f"Artifact path update for '{row['artifact_id']}' affected "
                        f"{cursor.rowcount} rows; transaction rolled back."
                    )
            conn.commit()

        report["updated"] = len(planned)
        report["post_validation"] = self.verify_database_integrity()
        with contextlib.closing(self._connect_read_only()) as conn:
            conn.row_factory = sqlite3.Row
            post_count = int(
                conn.execute("SELECT COUNT(*) FROM result_artifacts;").fetchone()[0]
            )
        post_counts = {"result_artifacts": post_count}
        report["pre_row_counts"] = pre_counts
        report["post_row_counts"] = post_counts
        report["row_counts_preserved"] = post_counts == pre_counts
        if post_counts != pre_counts:
            report["error"] = (
                f"Artifact row count changed during rebase: {pre_counts} -> {post_counts}."
            )
        post_inventory = self.verify_artifact_inventory(check_hashes=False)
        report["verified_after"] = {
            "rows": post_inventory["rows"],
            "verified": post_inventory["verified"],
            "status_counts": post_inventory["status_counts"],
        }
        return report

    def get_experiment_summary(
        self,
        experiment_id: str,
        tenant_id: str,
    ) -> Optional[Dict[str, Any]]:
        """Retrieve high-level experiment details by UUID, strictly bounded by tenant."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM experiments WHERE experiment_id = ? AND tenant_id = ?;",
                (experiment_id, valid_tenant),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return dict(row)

    def list_experiments(
        self,
        tenant_id: str,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """List experiments ordered by creation timestamp, strictly bounded by tenant."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM experiments WHERE tenant_id = ? ORDER BY created_at_utc DESC LIMIT ?;",
                (valid_tenant, limit),
            )
            return [dict(r) for r in cursor.fetchall()]

    def get_experiment_artifacts(
        self,
        experiment_id: str,
        tenant_id: str,
    ) -> List[ArtifactMetadata]:
        """Retrieve all registered artifacts for an experiment, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        if not self.get_experiment_summary(experiment_id, tenant_id=valid_tenant):
            return []

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM result_artifacts WHERE experiment_id = ?;",
                (experiment_id,),
            )
            rows = cursor.fetchall()
            return [ArtifactMetadata(**dict(r)) for r in rows]

    def get_experiment_lifecycle_history(
        self,
        experiment_id: str,
        tenant_id: str,
    ) -> List[LifecycleEvent]:
        """Retrieve recorded lifecycle events in chronological order, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        if not self.get_experiment_summary(experiment_id, tenant_id=valid_tenant):
            return []

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM lifecycle_events WHERE experiment_id = ? ORDER BY timestamp_utc ASC;",
                (experiment_id,),
            )
            rows = cursor.fetchall()
            events = []
            for r in rows:
                diag = json.loads(r["diagnostic_info_json"]) if r["diagnostic_info_json"] else {}
                events.append(
                    LifecycleEvent(
                        event_id=r["event_id"],
                        timestamp_utc=r["timestamp_utc"],
                        previous_state=LifecycleState(r["previous_state"]) if r["previous_state"] else None,
                        new_state=LifecycleState(r["new_state"]),
                        event_type=r["event_type"],
                        diagnostic_info=diag,
                    )
                )
            return events

    def get_provenance_record(
        self,
        experiment_id: str,
        tenant_id: str,
    ) -> Optional[ExperimentProvenanceRecord]:
        """Retrieve master provenance record for an experiment, strictly enforcing tenant isolation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        if not self.get_experiment_summary(experiment_id, tenant_id=valid_tenant):
            return None

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT provenance_json FROM provenance_records WHERE experiment_id = ? AND record_type = 'MASTER_PROVENANCE' ORDER BY id DESC LIMIT 1;",
                (experiment_id,),
            )
            row = cursor.fetchone()
            if not row:
                cursor.execute(
                    "SELECT provenance_json FROM provenance_records WHERE experiment_id = ? ORDER BY id DESC LIMIT 1;",
                    (experiment_id,),
                )
                row = cursor.fetchone()
            if not row:
                return None
            return ExperimentProvenanceRecord.model_validate_json(row["provenance_json"])

    def _validate_safe_identifier(self, value: str, field_name: str = "identifier") -> str:
        """Reject empty identifiers or path traversal sequences."""
        if not value or not isinstance(value, str):
            raise ValueError(f"Invalid {field_name}: must be a non-empty string.")
        clean = value.strip()
        if not clean or any(seq in clean for seq in ("..", "/", "\\", "%2e", "%2f", "\x00")):
            raise ValueError(f"Invalid {field_name} '{value}': contains forbidden traversal characters.")
        return clean

    def claim_experiment_for_execution(
        self,
        experiment_id: str,
        tenant_id: str,
        worker_pid: int,
    ) -> bool:
        """
        Atomically verify tenant ownership and claim a QUEUED experiment for execution.
        Raises PermissionError if the experiment belongs to a different tenant.
        Returns True if claimed, False if already claimed or already terminal (preventing duplicate execution).
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        now_utc = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT tenant_id, status FROM experiments WHERE experiment_id = ?;",
                (experiment_id,),
            )
            row = cursor.fetchone()
            if row is None:
                raise KeyError(f"Experiment '{experiment_id}' not found.")
            if row["tenant_id"] != valid_tenant:
                raise PermissionError(
                    f"Worker execution denied: experiment '{experiment_id}' is not owned by tenant '{valid_tenant}'."
                )
            if row["status"] != LifecycleState.QUEUED.value:
                return False

            res = conn.execute(
                """
                UPDATE experiments
                SET status = ?, started_at_utc = COALESCE(started_at_utc, ?)
                WHERE experiment_id = ? AND tenant_id = ? AND status = ?;
                """,
                (
                    LifecycleState.RUNNING.value,
                    now_utc,
                    experiment_id,
                    valid_tenant,
                    LifecycleState.QUEUED.value,
                ),
            )
            if res.rowcount != 1:
                conn.rollback()
                return False

            evt = LifecycleEvent(
                event_id=f"evt_{uuid.uuid4().hex[:12]}",
                experiment_id=experiment_id,
                timestamp_utc=now_utc,
                previous_state=LifecycleState.QUEUED,
                new_state=LifecycleState.RUNNING,
                event_type="WORKER_STARTED",
                diagnostic_info={"worker_pid": int(worker_pid), "execution_mode": "process_pool"},
            )
            conn.execute(
                """
                INSERT INTO lifecycle_events (
                    event_id, experiment_id, timestamp_utc, previous_state,
                    new_state, event_type, diagnostic_info_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    evt.event_id,
                    experiment_id,
                    evt.timestamp_utc,
                    evt.previous_state.value if evt.previous_state else None,
                    evt.new_state.value,
                    evt.event_type,
                    json.dumps(evt.diagnostic_info),
                ),
            )
            conn.commit()
            return True

    def mark_cancellation_requested(
        self,
        experiment_id: str,
        tenant_id: str,
        reason: str = "User requested cancellation",
    ) -> str:
        """
        Persist cooperative cancellation state in SQLite for cross-process visibility.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        now_utc = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            cursor = conn.cursor()
            cursor.execute(
                "SELECT status FROM experiments WHERE experiment_id = ? AND tenant_id = ?;",
                (experiment_id, valid_tenant),
            )
            row = cursor.fetchone()
            if not row:
                raise KeyError(f"Experiment '{experiment_id}' not found.")

            curr = row["status"]
            if curr in (
                LifecycleState.COMPLETED.value,
                LifecycleState.FAILED.value,
                LifecycleState.PARTIAL_FAILURE.value,
                LifecycleState.CANCELLED.value,
            ):
                return curr

            if curr in (LifecycleState.CREATED.value, LifecycleState.VALIDATING.value, LifecycleState.QUEUED.value):
                new_state = LifecycleState.CANCELLED
                evt_type = "CANCELLED"
            else:
                new_state = LifecycleState.CANCELLING
                evt_type = "CANCEL_REQUEST"

            evt = LifecycleEvent(
                event_id=f"evt_{uuid.uuid4().hex[:12]}",
                experiment_id=experiment_id,
                timestamp_utc=now_utc,
                previous_state=LifecycleState(curr),
                new_state=new_state,
                event_type=evt_type,
                diagnostic_info={"reason": reason},
            )
            if new_state == LifecycleState.CANCELLED:
                cur_upd = conn.execute(
                    """
                    UPDATE experiments
                    SET status = ?, completed_at_utc = COALESCE(completed_at_utc, ?), error_message = ?
                    WHERE experiment_id = ? AND tenant_id = ?
                      AND status NOT IN ('COMPLETED', 'FAILED', 'PARTIAL_FAILURE', 'CANCELLED');
                    """,
                    (new_state.value, now_utc, reason, experiment_id, valid_tenant),
                )
            else:
                cur_upd = conn.execute(
                    """
                    UPDATE experiments
                    SET status = ?
                    WHERE experiment_id = ? AND tenant_id = ?
                      AND status NOT IN ('COMPLETED', 'FAILED', 'PARTIAL_FAILURE', 'CANCELLED');
                    """,
                    (new_state.value, experiment_id, valid_tenant),
                )
            if cur_upd.rowcount == 0:
                cursor.execute(
                    "SELECT status FROM experiments WHERE experiment_id = ? AND tenant_id = ?;",
                    (experiment_id, valid_tenant),
                )
                latest = cursor.fetchone()
                return latest["status"] if latest else curr

            conn.execute(
                """
                INSERT INTO lifecycle_events (
                    event_id, experiment_id, timestamp_utc, previous_state,
                    new_state, event_type, diagnostic_info_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    evt.event_id,
                    experiment_id,
                    evt.timestamp_utc,
                    evt.previous_state.value if evt.previous_state else None,
                    evt.new_state.value,
                    evt.event_type,
                    json.dumps(evt.diagnostic_info),
                ),
            )
            conn.commit()
            return new_state.value

    def is_cancellation_requested(self, experiment_id: str, tenant_id: str) -> bool:
        """Check whether an experiment has entered CANCELLING or CANCELLED state."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT status FROM experiments WHERE experiment_id = ? AND tenant_id = ?;",
                (experiment_id, valid_tenant),
            )
            row = cursor.fetchone()
            if not row:
                return False
            return row["status"] in (LifecycleState.CANCELLING.value, LifecycleState.CANCELLED.value)

    @staticmethod
    def _safe_cleanup_replay_workspace(ws_str: Optional[str], replay_id: str) -> bool:
        """Delete a replay workspace only if it resides in system temp with the expected prefix."""
        if not ws_str:
            return True
        try:
            ws_path = Path(ws_str)
            if not ws_path.exists():
                return True
            if not ws_path.name.startswith(f"oceanx_replay_{replay_id}_"):
                return False
            temp_root = Path(tempfile.gettempdir()).resolve()
            if not ws_path.resolve().is_relative_to(temp_root):
                return False
            shutil.rmtree(ws_path)
            return not ws_path.exists()
        except Exception:
            return False

    def recover_interrupted_experiments(
        self,
        reason: str = "Application restarted while experiment execution was incomplete.",
        active_experiment_ids: Optional[Set[str]] = None,
        active_replay_ids: Optional[Set[str]] = None,
        active_investigation_ids: Optional[Set[str]] = None,
        process_inspector: Optional[ProcessIdentityInspector] = None,
    ) -> Dict[str, Any]:
        """
        Mark genuinely interrupted experiments, replay jobs, and controlled investigations as
        terminal FAILED/CANCELLED upon startup recovery while respecting active ownership and
        preserving already-completed run records.
        """
        inspector: ProcessIdentityInspector = process_inspector or inspect_process_identity
        active_exp_set = set(active_experiment_ids or ())
        active_rep_set = set(active_replay_ids or ())
        active_inv_set = set(active_investigation_ids or ())
        now_utc = datetime.now(timezone.utc).isoformat()
        non_terminal = (
            LifecycleState.CREATED.value,
            LifecycleState.VALIDATING.value,
            LifecycleState.QUEUED.value,
            LifecycleState.RUNNING.value,
            LifecycleState.CANCELLING.value,
        )
        placeholders = ",".join("?" for _ in non_terminal)
        recovered_ids: List[str] = []
        recovered_replay_ids: List[str] = []
        skipped_active_replay_ids: List[str] = []
        recovery_pending_replay_ids: List[str] = []
        recovered_investigation_ids: List[str] = []
        skipped_active_investigation_ids: List[str] = []
        corrupted_investigation_ids: List[str] = []

        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            cursor = conn.cursor()
            cursor.execute(
                f"SELECT experiment_id, status FROM experiments WHERE status IN ({placeholders});",
                non_terminal,
            )
            stale_rows = cursor.fetchall()
            for r in stale_rows:
                exp_id = r["experiment_id"]
                if exp_id in active_exp_set:
                    continue
                prev_status = r["status"]
                err_msg = f"Interrupted during {prev_status} state: {reason}"
                cur_upd = conn.execute(
                    f"""
                    UPDATE experiments
                    SET status = ?,
                        is_full_success = 0,
                        completed_at_utc = COALESCE(completed_at_utc, ?),
                        error_message = CASE
                            WHEN error_message IS NULL OR error_message = '' THEN ?
                            ELSE error_message || '; ' || ?
                        END
                    WHERE experiment_id = ?
                      AND status IN ({placeholders});
                    """,
                    (LifecycleState.FAILED.value, now_utc, err_msg, err_msg, exp_id, *non_terminal),
                )
                if cur_upd.rowcount == 0:
                    continue
                evt = LifecycleEvent(
                    event_id=f"evt_{uuid.uuid4().hex[:12]}",
                    experiment_id=exp_id,
                    timestamp_utc=now_utc,
                    previous_state=LifecycleState(prev_status),
                    new_state=LifecycleState.FAILED,
                    event_type="INTERRUPTED_RECOVERY",
                    diagnostic_info={
                        "reason": reason,
                        "interrupted_state": prev_status,
                        "recovered_at_utc": now_utc,
                    },
                )
                conn.execute(
                    """
                    INSERT INTO lifecycle_events (
                        event_id, experiment_id, timestamp_utc, previous_state,
                        new_state, event_type, diagnostic_info_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        evt.event_id,
                        exp_id,
                        evt.timestamp_utc,
                        evt.previous_state.value if evt.previous_state else None,
                        evt.new_state.value,
                        evt.event_type,
                        json.dumps(evt.diagnostic_info),
                    ),
                )
                recovered_ids.append(exp_id)

            cursor.execute(
                "SELECT replay_id, experiment_id, replay_status, details_json FROM replay_verifications WHERE replay_status IN ('QUEUED', 'RUNNING', 'CANCELLING');"
            )
            stale_replays = cursor.fetchall()
            for rr in stale_replays:
                rep_id = str(rr["replay_id"])
                try:
                    dtl = json.loads(rr["details_json"]) if rr["details_json"] else {}
                except Exception:
                    dtl = {}
                if not isinstance(dtl, dict):
                    dtl = {}

                # 1. Active in-process supervisor owns this replay -> never mark failed
                if rep_id in active_rep_set:
                    skipped_active_replay_ids.append(rep_id)
                    continue

                # 2. Check recorded external supervisor PID + creation identity
                sup_pid = dtl.get("supervisor_pid")
                sup_ct = dtl.get("supervisor_create_time_ns")
                w_pid = dtl.get("worker_pid")
                w_ct = dtl.get("worker_create_time_ns")
                ws_path = dtl.get("workspace_path")

                if sup_pid is not None:
                    sup_info = inspector(sup_pid, sup_ct)
                    if sup_info.get("state") == "ALIVE_MATCHED":
                        # Live external supervisor still owns this replay (including VERIFYING_PARITY after worker exit)
                        skipped_active_replay_ids.append(rep_id)
                        continue

                prev_rep_status = str(rr["replay_status"])
                dtl.setdefault("replay_id", rep_id)
                dtl.setdefault("experiment_id", str(rr["experiment_id"]))
                dtl["status"] = "FAILED"
                dtl["is_terminal"] = True
                dtl["completed_at_utc"] = now_utc
                dtl["updated_at_utc"] = now_utc

                if w_pid is None:
                    cleaned_ok = self._safe_cleanup_replay_workspace(ws_path, rep_id)
                    dtl["stage"] = "FAILED"
                    dtl["stage_label"] = "Interrupted before worker launch — recovered as FAILED"
                    dtl["cleanup_pending"] = bool(ws_path and not cleaned_ok)
                    dtl["recovery_pending"] = bool(ws_path and not cleaned_ok)
                    dtl["recovery_state"] = "PRE_SPAWN_INTERRUPTED"
                    dtl["error_message"] = (
                        f"Replay interrupted during {prev_rep_status} state before spawning worker: {reason}"
                    )
                    if ws_path and not cleaned_ok:
                        recovery_pending_replay_ids.append(rep_id)
                else:
                    w_info = inspector(w_pid, w_ct)
                    w_state = str(w_info.get("state", "UNKNOWN"))
                    w_reason = str(w_info.get("reason", ""))

                    if w_state in ("DEAD", "PID_REUSED_OR_MISMATCH"):
                        cleaned_ok = self._safe_cleanup_replay_workspace(ws_path, rep_id)
                        rec_code = (
                            "WORKER_PID_REUSED_RECOVERED"
                            if w_state == "PID_REUSED_OR_MISMATCH"
                            else "WORKER_DEAD_RECOVERED"
                        )
                        dtl["stage"] = "FAILED"
                        dtl["stage_label"] = f"Interrupted ({w_state}) — recovered as FAILED on startup"
                        dtl["cleanup_pending"] = bool(ws_path and not cleaned_ok)
                        dtl["recovery_pending"] = bool(ws_path and not cleaned_ok)
                        dtl["recovery_state"] = rec_code
                        dtl["worker_reaped"] = False
                        dtl["error_message"] = (
                            f"Replay interrupted during {prev_rep_status} state "
                            f"(worker PID {w_pid} {w_state}: {w_reason}): {reason}"
                        )
                        if not cleaned_ok:
                            recovery_pending_replay_ids.append(rep_id)
                    elif w_state == "ALIVE_MATCHED":
                        # Orphaned worker is still alive while supervisor is unavailable:
                        # strictly preserve workspace and never claim reaped.
                        dtl["stage"] = "RECOVERY_PENDING"
                        dtl["stage_label"] = "Orphaned worker still active — workspace preserved pending safe exit"
                        dtl["cleanup_pending"] = True
                        dtl["recovery_pending"] = True
                        dtl["recovery_state"] = "ORPHAN_WORKER_ALIVE_CLEANUP_PENDING"
                        dtl["worker_reaped"] = False
                        dtl["error_message"] = (
                            f"Replay supervisor unavailable while orphaned worker PID {w_pid} remains alive "
                            f"(not reaped; workspace preserved pending worker exit): {reason}"
                        )
                        recovery_pending_replay_ids.append(rep_id)
                    else:
                        # Liveness or identity could not be verified safely -> preserve workspace fail-closed.
                        dtl["stage"] = "RECOVERY_PENDING"
                        dtl["stage_label"] = "Process liveness unconfirmed — workspace preserved pending verification"
                        dtl["cleanup_pending"] = True
                        dtl["recovery_pending"] = True
                        dtl["recovery_state"] = "PROCESS_LIVENESS_UNAVAILABLE"
                        dtl["worker_reaped"] = False
                        dtl["error_message"] = (
                            f"Replay interrupted during {prev_rep_status} state; OS liveness/identity for PID {w_pid} "
                            f"is unavailable ({w_reason}); workspace preserved: {reason}"
                        )
                        recovery_pending_replay_ids.append(rep_id)

                cur_rep_upd = conn.execute(
                    """
                    UPDATE replay_verifications
                    SET replay_status = 'FAILED',
                        details_json = ?
                    WHERE replay_id = ?
                      AND replay_status IN ('QUEUED', 'RUNNING', 'CANCELLING');
                    """,
                    (json.dumps(dtl), rep_id),
                )
                if cur_rep_upd.rowcount > 0:
                    recovered_replay_ids.append(rep_id)

            (
                recovered_investigation_ids,
                skipped_active_investigation_ids,
                corrupted_investigation_ids,
            ) = self._recover_interrupted_controlled_investigations_in_tx(
                conn,
                now_utc=now_utc,
                reason=reason,
                non_terminal=non_terminal,
                active_inv_set=active_inv_set,
            )

            if recovered_ids or recovered_replay_ids or recovered_investigation_ids:
                conn.commit()
            if recovered_ids:
                logger.warning(
                    f"Startup recovery marked {len(recovered_ids)} interrupted experiment(s) as FAILED: {recovered_ids}"
                )
            if recovered_replay_ids:
                logger.warning(
                    f"Startup recovery transitioned {len(recovered_replay_ids)} interrupted replay job(s): {recovered_replay_ids}"
                )
            if recovered_investigation_ids:
                logger.warning(
                    f"Startup recovery reconciled {len(recovered_investigation_ids)} interrupted controlled investigation(s): {recovered_investigation_ids}"
                )
            if skipped_active_replay_ids:
                logger.info(
                    f"Startup recovery preserved {len(skipped_active_replay_ids)} active replay job(s): {skipped_active_replay_ids}"
                )
            if skipped_active_investigation_ids:
                logger.info(
                    f"Startup recovery preserved {len(skipped_active_investigation_ids)} active controlled investigation(s): {skipped_active_investigation_ids}"
                )
        return {
            "recovered_count": len(recovered_ids),
            "recovered_experiment_ids": recovered_ids,
            "recovered_replay_ids": recovered_replay_ids,
            "skipped_active_replay_ids": skipped_active_replay_ids,
            "recovery_pending_replay_ids": recovery_pending_replay_ids,
            "recovered_investigation_count": len(recovered_investigation_ids),
            "recovered_investigation_ids": recovered_investigation_ids,
            "skipped_active_investigation_ids": skipped_active_investigation_ids,
            "corrupted_investigation_ids": corrupted_investigation_ids,
        }

    def _recover_interrupted_controlled_investigations_in_tx(
        self,
        conn: sqlite3.Connection,
        *,
        now_utc: str,
        reason: str,
        non_terminal: Tuple[str, ...],
        active_inv_set: Set[str],
    ) -> Tuple[List[str], List[str], List[str]]:
        """Reconcile interrupted controlled_investigations rows inside an active BEGIN IMMEDIATE transaction."""
        placeholders = ",".join("?" for _ in non_terminal)
        recovered_inv_ids: List[str] = []
        skipped_active_inv_ids: List[str] = []
        corrupted_inv_ids: List[str] = []

        cursor = conn.cursor()
        cursor.execute(
            f"""
            SELECT investigation_id, tenant_id, status, error_message, result_json, completed_at_utc
            FROM controlled_investigations
            WHERE status IN ({placeholders});
            """,
            non_terminal,
        )
        stale_invs = cursor.fetchall()
        for row in stale_invs:
            inv_id = str(row["investigation_id"])
            tenant_id = str(row["tenant_id"])
            prev_status = str(row["status"])
            if inv_id in active_inv_set:
                skipped_active_inv_ids.append(inv_id)
                continue

            target_status = (
                LifecycleState.CANCELLED.value
                if prev_status == LifecycleState.CANCELLING.value
                else LifecycleState.FAILED.value
            )
            diag_msg = (
                f"Interrupted during {prev_status} state: {reason}"
                if target_status == LifecycleState.FAILED.value
                else f"Interrupted during CANCELLING state; recovered cleanly as CANCELLED: {reason}"
            )
            existing_err = str(row["error_message"]).strip() if row["error_message"] else ""
            combined_err = f"{existing_err}; {diag_msg}" if existing_err else diag_msg

            # Collect persisted runs for this investigation so partial completed evidence is preserved
            run_rows = cursor.execute(
                """
                SELECT run_id, rep_id, config_id, run_json
                FROM controlled_investigation_runs
                WHERE tenant_id = ? AND investigation_id = ?
                ORDER BY started_at_utc ASC, rowid ASC;
                """,
                (tenant_id, inv_id),
            ).fetchall()
            persisted_runs: List[Dict[str, Any]] = []
            corrupt_run_count = 0
            for rr in run_rows:
                try:
                    parsed_run = json.loads(rr["run_json"]) if rr["run_json"] else None
                    if isinstance(parsed_run, dict):
                        persisted_runs.append(parsed_run)
                    else:
                        corrupt_run_count += 1
                except Exception:
                    corrupt_run_count += 1

            raw_result = row["result_json"]
            parsed_payload: Optional[Dict[str, Any]] = None
            payload_corrupt = False
            if raw_result:
                try:
                    candidate = json.loads(raw_result)
                    if isinstance(candidate, dict):
                        parsed_payload = candidate
                    else:
                        payload_corrupt = True
                except Exception:
                    payload_corrupt = True
            else:
                payload_corrupt = True

            if payload_corrupt or parsed_payload is None:
                corrupt_diag = (
                    f"Startup recovery detected corrupted or incomplete investigation payload during {prev_status} state: {reason}"
                )
                full_err = f"{existing_err}; {corrupt_diag}" if existing_err else corrupt_diag
                cur_upd = conn.execute(
                    f"""
                    UPDATE controlled_investigations
                    SET status = ?,
                        overall_stability = 'UNAVAILABLE',
                        completed_at_utc = COALESCE(completed_at_utc, ?),
                        error_message = ?
                    WHERE tenant_id = ? AND investigation_id = ?
                      AND status IN ({placeholders});
                    """,
                    (LifecycleState.FAILED.value, now_utc, full_err, tenant_id, inv_id, *non_terminal),
                )
                if cur_upd.rowcount > 0:
                    corrupted_inv_ids.append(inv_id)
                    recovered_inv_ids.append(inv_id)
                continue

            # Merge any persisted runs into payload['runs'] without overwriting existing SDR-009 metadata
            existing_runs = parsed_payload.get("runs")
            if not isinstance(existing_runs, list):
                existing_runs = []
            merged_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
            ordered_keys: List[Tuple[str, str]] = []
            for r_dict in existing_runs:
                if isinstance(r_dict, dict):
                    k = (str(r_dict.get("rep_id", "")), str(r_dict.get("config_id", "")))
                    if k not in merged_by_key:
                        ordered_keys.append(k)
                    merged_by_key[k] = r_dict
            for r_dict in persisted_runs:
                k = (str(r_dict.get("rep_id", "")), str(r_dict.get("config_id", "")))
                if k not in merged_by_key:
                    ordered_keys.append(k)
                    merged_by_key[k] = r_dict
            merged_runs = [merged_by_key[k] for k in ordered_keys]
            parsed_payload["runs"] = merged_runs

            if corrupt_run_count > 0:
                combined_err = f"{combined_err} ({corrupt_run_count} corrupted child run record(s) skipped)"

            # Recompute progress snapshot counts safely without guessing missing values
            prog = parsed_payload.get("progress")
            if isinstance(prog, dict):
                alt_cnt = len(parsed_payload.get("alternative_config_ids") or [])
                total_runs = int(prog.get("total_runs") or (1 + alt_cnt))
                succ = sum(1 for r in merged_runs if r.get("outcome_status") == "SUCCESS")
                inc = sum(1 for r in merged_runs if r.get("outcome_status") == "STATISTICAL_INCONCLUSIVE")
                unsup = sum(1 for r in merged_runs if r.get("outcome_status") == "UNSUPPORTED_ANALYSIS")
                insuff = sum(1 for r in merged_runs if r.get("outcome_status") == "INSUFFICIENT_OBSERVATIONS")
                inval = sum(1 for r in merged_runs if r.get("outcome_status") == "INVALID_CONFIGURATION")
                canc = sum(1 for r in merged_runs if r.get("outcome_status") == "CANCELLED")
                known_fail = {"RESOURCE_LIMIT_EXCEEDED", "DATA_INGESTION_FAILURE", "ANALYSIS_FAILURE"}
                fail = sum(1 for r in merged_runs if r.get("outcome_status") in known_fail)
                prog.update(
                    {
                        "total_runs": total_runs,
                        "completed_runs": len(merged_runs),
                        "succeeded_runs": succ,
                        "inconclusive_runs": inc,
                        "failed_runs": fail,
                        "unsupported_runs": unsup,
                        "insufficient_obs_runs": insuff,
                        "invalid_config_runs": inval,
                        "cancelled_runs": canc,
                        "pending_runs": max(0, total_runs - len(merged_runs)),
                    }
                )
                parsed_payload["progress"] = prog

            parsed_payload["status"] = target_status
            parsed_payload["overall_stability"] = "UNAVAILABLE"
            if not parsed_payload.get("completed_at_utc"):
                parsed_payload["completed_at_utc"] = now_utc
            prior_payload_err = parsed_payload.get("error_message")
            parsed_payload["error_message"] = (
                f"{prior_payload_err}; {diag_msg}"
                if prior_payload_err and diag_msg not in str(prior_payload_err)
                else (prior_payload_err or combined_err)
            )

            # Validate partially persisted dicts against ControlledInvestigationResult so unrecoverable
            # schema corruption is flagged explicitly instead of leaving broken JSON disguised as healthy.
            try:
                from oceanx.oceanx_engine.orchestration.investigation_contracts import (
                    ControlledInvestigationResult,
                )

                validated_model = ControlledInvestigationResult.model_validate(parsed_payload)
                updated_json = validated_model.model_dump_json()
                sql_status = validated_model.status
                sql_completed = validated_model.completed_at_utc or now_utc
                sql_err = validated_model.error_message or combined_err
            except Exception as val_exc:
                corrupt_note = f"Partial/invalid investigation payload detected during startup recovery ({val_exc}): {combined_err}"
                parsed_payload["status"] = LifecycleState.FAILED.value
                parsed_payload["overall_stability"] = "UNAVAILABLE"
                parsed_payload["completed_at_utc"] = parsed_payload.get("completed_at_utc") or now_utc
                parsed_payload["error_message"] = corrupt_note
                updated_json = json.dumps(parsed_payload)
                sql_status = LifecycleState.FAILED.value
                sql_completed = parsed_payload["completed_at_utc"]
                sql_err = corrupt_note
                corrupted_inv_ids.append(inv_id)

            cur_upd = conn.execute(
                f"""
                UPDATE controlled_investigations
                SET status = ?,
                    overall_stability = 'UNAVAILABLE',
                    completed_at_utc = COALESCE(completed_at_utc, ?),
                    error_message = ?,
                    result_json = ?
                WHERE tenant_id = ? AND investigation_id = ?
                  AND status IN ({placeholders});
                """,
                (sql_status, sql_completed, sql_err, updated_json, tenant_id, inv_id, *non_terminal),
            )
            if cur_upd.rowcount > 0:
                recovered_inv_ids.append(inv_id)

        return recovered_inv_ids, skipped_active_inv_ids, corrupted_inv_ids

    def recover_interrupted_controlled_investigations(
        self,
        *,
        reason: str = "Application restarted while controlled investigation execution was incomplete.",
        active_investigation_ids: Optional[Set[str]] = None,
    ) -> Dict[str, Any]:
        """Atomically reconcile interrupted controlled investigations into safe terminal states."""
        now_utc = datetime.now(timezone.utc).isoformat()
        active_inv_set = set(active_investigation_ids or ())
        non_terminal = (
            LifecycleState.CREATED.value,
            LifecycleState.VALIDATING.value,
            LifecycleState.QUEUED.value,
            LifecycleState.RUNNING.value,
            LifecycleState.CANCELLING.value,
        )
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            rec_ids, skip_ids, corrupt_ids = self._recover_interrupted_controlled_investigations_in_tx(
                conn,
                now_utc=now_utc,
                reason=reason,
                non_terminal=non_terminal,
                active_inv_set=active_inv_set,
            )
            if rec_ids:
                conn.commit()
        return {
            "recovered_investigation_count": len(rec_ids),
            "recovered_investigation_ids": rec_ids,
            "skipped_active_investigation_ids": skip_ids,
            "corrupted_investigation_ids": corrupt_ids,
        }

    def resolve_artifact_file(
        self,
        experiment_id: str,
        artifact_id: str,
        tenant_id: str,
    ) -> Tuple[ArtifactMetadata, Path]:
        """
        Look up an artifact for a tenant's experiment and validate strict filesystem containment.

        Raises:
        - ValueError: Traversal sequences in identifiers.
        - KeyError: Missing experiment or artifact (including cross-tenant requests).
        - PermissionError: Stored path escapes tenant experiment directory or uses symlink/junction.
        - FileNotFoundError: File missing on disk.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_exp_id = self._validate_safe_identifier(experiment_id, "experiment_id")
        safe_art_id = self._validate_safe_identifier(artifact_id, "artifact_id")

        if not self.get_experiment_summary(safe_exp_id, tenant_id=valid_tenant):
            raise KeyError(f"Experiment '{safe_exp_id}' not found.")

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM result_artifacts WHERE experiment_id = ? AND artifact_id = ?;",
                (safe_exp_id, safe_art_id),
            )
            row = cursor.fetchone()
            if not row:
                raise KeyError(f"Artifact '{safe_art_id}' not found for experiment '{safe_exp_id}'.")
            meta = ArtifactMetadata(**dict(row))

        base_art_dir = self.artifact_dir.resolve()
        expected_exp_dir = self._expected_experiment_artifact_dir(valid_tenant, safe_exp_id)
        relative = self._artifact_relative_reference(
            meta.file_path,
            tenant_id=valid_tenant,
            experiment_id=safe_exp_id,
        )
        raw_path = base_art_dir / relative

        if self._is_reparse_or_symlink(raw_path, stop_at=base_art_dir):
            raise PermissionError("Artifact access blocked: symlink or junction containment violation.")

        try:
            resolved_file = raw_path.resolve(strict=True)
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"Artifact '{safe_art_id}' file missing from storage.") from exc

        if not resolved_file.is_relative_to(expected_exp_dir):
            raise PermissionError("Artifact access blocked: resolved path outside tenant experiment scope.")
        if not resolved_file.is_file():
            raise FileNotFoundError(f"Artifact '{safe_art_id}' is not a regular file.")

        # Verify file SHA-256 integrity against stored checksum before serving
        expected_sha = (meta.sha256_checksum or "").strip().lower()
        if not expected_sha:
            raise ValueError(f"Artifact '{safe_art_id}' lacks a recorded SHA-256 integrity checksum.")
        hasher = hashlib.sha256()
        with open(resolved_file, "rb") as f:
            while chunk := f.read(65536):
                hasher.update(chunk)
        actual_sha = hasher.hexdigest().lower()
        if not secrets.compare_digest(actual_sha, expected_sha):
            raise ArtifactIntegrityError(
                f"Artifact '{safe_art_id}' failed SHA-256 integrity check before download."
            )

        return meta, resolved_file

    def save_replay_provenance_record(
        self,
        experiment_id: str,
        canonical_sha256: str,
        payload: Dict[str, Any],
    ) -> None:
        """Persist replay verification provenance record cleanly alongside master provenance."""
        with self.get_connection() as conn:
            if self._is_aborted_terminal_conn(conn, experiment_id):
                return
            conn.execute(
                """
                INSERT INTO provenance_records (
                    experiment_id, record_type, canonical_sha256, provenance_json
                ) VALUES (?, 'REPLAY_PROVENANCE', ?, ?);
                """,
                (experiment_id, canonical_sha256, json.dumps(payload)),
            )
            conn.commit()

    def save_replay_verification(
        self,
        replay_id: str,
        experiment_id: str,
        tenant_id: str,
        actor_user_id: Optional[str],
        replay_status: str,
        manifest_hash_verified: bool,
        numerical_parity_verified: bool,
        classification_parity_verified: bool,
        max_numerical_diff: Optional[float],
        replay_provenance_sha256: Optional[str],
        details: Dict[str, Any],
        executed_at_utc: str,
    ) -> None:
        """Persist or update replay verification outcome and provenance reference."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO replay_verifications (
                    replay_id, experiment_id, tenant_id, actor_user_id, replay_status,
                    manifest_hash_verified, numerical_parity_verified, classification_parity_verified,
                    max_numerical_diff, replay_provenance_sha256, details_json, executed_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(replay_id) DO UPDATE SET
                    replay_status = excluded.replay_status,
                    manifest_hash_verified = excluded.manifest_hash_verified,
                    numerical_parity_verified = excluded.numerical_parity_verified,
                    classification_parity_verified = excluded.classification_parity_verified,
                    max_numerical_diff = excluded.max_numerical_diff,
                    replay_provenance_sha256 = excluded.replay_provenance_sha256,
                    details_json = excluded.details_json,
                    executed_at_utc = excluded.executed_at_utc
                WHERE replay_verifications.tenant_id = excluded.tenant_id
                AND (
                    (
                        replay_verifications.replay_status IN ('QUEUED', 'RUNNING', 'CANCELLING')
                        AND NOT (
                            replay_verifications.replay_status = 'CANCELLING'
                            AND excluded.replay_status IN ('QUEUED', 'RUNNING', 'VERIFIED', 'NUMERICAL_MISMATCH')
                        )
                    ) OR (
                        replay_verifications.replay_status = excluded.replay_status
                        AND replay_verifications.replay_status IN ('FAILED', 'CANCELLED')
                    )
                );
                """,
                (
                    replay_id,
                    experiment_id,
                    valid_tenant,
                    actor_user_id,
                    replay_status,
                    1 if manifest_hash_verified else 0,
                    1 if numerical_parity_verified else 0,
                    1 if classification_parity_verified else 0,
                    max_numerical_diff,
                    replay_provenance_sha256,
                    json.dumps(details),
                    executed_at_utc,
                ),
            )
            if cursor.rowcount == 0:
                existing = conn.execute(
                    "SELECT tenant_id FROM replay_verifications WHERE replay_id = ?;",
                    (replay_id,),
                ).fetchone()
                if existing is not None and existing["tenant_id"] != valid_tenant:
                    conn.rollback()
                    raise PermissionError(
                        f"Replay verification '{replay_id}' belongs to a different tenant; "
                        "refusing cross-tenant overwrite."
                    )
            conn.commit()

    def get_replay_verification(self, experiment_id: str, replay_id: str, tenant_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single tenant-isolated replay verification record."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        if not self.get_experiment_summary(experiment_id, tenant_id=valid_tenant):
            return None
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM replay_verifications
                WHERE experiment_id = ? AND replay_id = ? AND tenant_id = ?;
                """,
                (experiment_id, replay_id, valid_tenant),
            )
            row = cursor.fetchone()
            return dict(row) if row else None

    def get_replay_verifications(self, experiment_id: str, tenant_id: str) -> List[Dict[str, Any]]:
        """Retrieve tenant-isolated replay verification audit history for an experiment."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        if not self.get_experiment_summary(experiment_id, tenant_id=valid_tenant):
            return []
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM replay_verifications
                WHERE experiment_id = ? AND tenant_id = ?
                ORDER BY executed_at_utc DESC;
                """,
                (experiment_id, valid_tenant),
            )
            return [dict(r) for r in cursor.fetchall()]

    # ---------------------------------------------------------
    # Privileged Administrative Operations (Explicit Audit Log)
    # ---------------------------------------------------------

    def _verify_admin_authorization(
        self,
        admin_auth: Optional[AdminContext],
        operation: str,
    ) -> AdminContext:
        """
        Verify explicit privileged administrative identity before allowing unscoped access.
        Enforces fail-closed security: missing, unauthenticated, or empty identity raises PermissionError.
        """
        if admin_auth is None:
            raise PermissionError(
                f"Administrative authorization required: {operation} denied (missing AdminContext)."
            )
        if not isinstance(admin_auth, AdminContext):
            raise PermissionError(
                f"Administrative authorization required: {operation} denied (invalid context type; must be AdminContext)."
            )
        if not admin_auth.actor_id or not admin_auth.actor_id.strip():
            raise PermissionError(
                f"Administrative authorization required: {operation} denied (empty actor_id)."
            )

        is_dev_mode = os.environ.get("OCEANX_DEV_MODE", "").strip().lower() in ("1", "true", "yes", "on")
        valid_tokens = set()
        if is_dev_mode:
            valid_tokens.update(DEFAULT_ADMIN_TOKENS)
        env_token = os.environ.get("OCEANX_ADMIN_TOKEN", "").strip()
        if env_token:
            valid_tokens.add(env_token)
        if not valid_tokens:
            raise PermissionError(
                f"Administrative authorization unavailable: {operation} denied "
                "(OCEANX_ADMIN_TOKEN must be configured in production)."
            )

        is_authorized = any(
            secrets.compare_digest(admin_auth.admin_token, vt)
            for vt in valid_tokens
        )
        if not is_authorized:
            raise PermissionError(
                f"Administrative authorization required: {operation} denied (unauthorized or invalid admin_token)."
            )
        if not admin_auth.audit_reason or not admin_auth.audit_reason.strip():
            raise ValueError(
                f"Mandatory audit reason required for administrative operation: {operation}."
            )
        return admin_auth

    def admin_get_experiment_summary(
        self,
        experiment_id: str,
        admin_auth: AdminContext,
    ) -> Optional[Dict[str, Any]]:
        """Privileged unscoped query across all tenants with mandatory audit log and actor verification."""
        auth = self._verify_admin_authorization(admin_auth, "admin_get_experiment_summary")
        logger.info(
            f"ADMIN AUDIT: admin_get_experiment_summary executed by actor '{auth.actor_id}' "
            f"for experiment '{experiment_id}' [reason='{auth.audit_reason}']"
        )
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM experiments WHERE experiment_id = ?;", (experiment_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def admin_list_experiments(
        self,
        admin_auth: AdminContext,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Privileged unscoped listing across all tenants with mandatory audit log and actor verification."""
        auth = self._verify_admin_authorization(admin_auth, "admin_list_experiments")
        logger.info(
            f"ADMIN AUDIT: admin_list_experiments executed by actor '{auth.actor_id}' (limit={limit}) "
            f"[reason='{auth.audit_reason}']"
        )
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM experiments ORDER BY created_at_utc DESC LIMIT ?;", (limit,))
            return [dict(r) for r in cursor.fetchall()]

    def admin_get_experiment_artifacts(
        self,
        experiment_id: str,
        admin_auth: AdminContext,
    ) -> List[ArtifactMetadata]:
        """Privileged unscoped artifact retrieval across all tenants with mandatory audit log and actor verification."""
        auth = self._verify_admin_authorization(admin_auth, "admin_get_experiment_artifacts")
        logger.info(
            f"ADMIN AUDIT: admin_get_experiment_artifacts executed by actor '{auth.actor_id}' "
            f"for experiment '{experiment_id}' [reason='{auth.audit_reason}']"
        )
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM result_artifacts WHERE experiment_id = ?;", (experiment_id,))
            return [ArtifactMetadata(**dict(r)) for r in cursor.fetchall()]

    def admin_get_experiment_lifecycle_history(
        self,
        experiment_id: str,
        admin_auth: AdminContext,
    ) -> List[LifecycleEvent]:
        """Privileged unscoped lifecycle retrieval across all tenants with mandatory audit log and actor verification."""
        auth = self._verify_admin_authorization(admin_auth, "admin_get_experiment_lifecycle_history")
        logger.info(
            f"ADMIN AUDIT: admin_get_experiment_lifecycle_history executed by actor '{auth.actor_id}' "
            f"for experiment '{experiment_id}' [reason='{auth.audit_reason}']"
        )
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM lifecycle_events WHERE experiment_id = ? ORDER BY timestamp_utc ASC;",
                (experiment_id,),
            )
            rows = cursor.fetchall()
            events = []
            for r in rows:
                diag = json.loads(r["diagnostic_info_json"]) if r["diagnostic_info_json"] else {}
                events.append(
                    LifecycleEvent(
                        event_id=r["event_id"],
                        timestamp_utc=r["timestamp_utc"],
                        previous_state=LifecycleState(r["previous_state"]) if r["previous_state"] else None,
                        new_state=LifecycleState(r["new_state"]),
                        event_type=r["event_type"],
                        diagnostic_info=diag,
                    )
                )
            return events

    def admin_get_provenance_record(
        self,
        experiment_id: str,
        admin_auth: AdminContext,
    ) -> Optional[ExperimentProvenanceRecord]:
        """Privileged unscoped provenance retrieval across all tenants with mandatory audit log and actor verification."""
        auth = self._verify_admin_authorization(admin_auth, "admin_get_provenance_record")
        logger.info(
            f"ADMIN AUDIT: admin_get_provenance_record executed by actor '{auth.actor_id}' "
            f"for experiment '{experiment_id}' [reason='{auth.audit_reason}']"
        )
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT provenance_json FROM provenance_records WHERE experiment_id = ? AND record_type = 'MASTER_PROVENANCE' ORDER BY id DESC LIMIT 1;",
                (experiment_id,),
            )
            row = cursor.fetchone()
            if not row:
                return None
            return ExperimentProvenanceRecord.model_validate_json(row["provenance_json"])

    def admin_get_validation_diagnostics(
        self,
        experiment_id: str,
        admin_auth: AdminContext,
    ) -> List[Dict[str, Any]]:
        """Privileged unscoped validation diagnostics retrieval across all tenants with mandatory audit log and actor verification."""
        auth = self._verify_admin_authorization(admin_auth, "admin_get_validation_diagnostics")
        logger.info(
            f"ADMIN AUDIT: admin_get_validation_diagnostics executed by actor '{auth.actor_id}' "
            f"for experiment '{experiment_id}' [reason='{auth.audit_reason}']"
        )
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT id, experiment_id, rep_id, check_name, passed, message, timestamp_utc
                FROM validation_diagnostics
                WHERE experiment_id = ? AND rep_id != '__STAGE__'
                ORDER BY id ASC;
                """,
                (experiment_id,),
            )
            rows = cursor.fetchall()
            return [
                {
                    "id": r[0],
                    "experiment_id": r[1],
                    "rep_id": r[2],
                    "check_name": r[3],
                    "passed": bool(r[4]),
                    "message": r[5],
                    "timestamp_utc": r[6],
                }
                for r in rows
            ]

    # -----------------------------------------------------------------------
    # Schema V4: Versioned Evidence Configuration Registry & History
    # -----------------------------------------------------------------------

    def save_evidence_configuration_version(
        self,
        *,
        tenant_id: str,
        config_id: str,
        name: str,
        role: str,
        parent_baseline_id: Optional[str],
        parent_baseline_version: Optional[int],
        config_hash: str,
        representation_hash: str,
        composition_hash: str,
        config_json: str,
        transformation_metadata_json: str,
        latest_validation_outcome: str,
        is_executable: bool,
        created_at_utc: str,
    ) -> Tuple[int, bool]:
        """
        Persist a configuration version cleanly.
        If `config_id` already has a latest version with the exact same `config_hash` and
        `parent_baseline_id`, returns `(existing_version, False)` idempotently while updating
        validation metadata. Otherwise creates `max_version + 1` and returns `(new_version, True)`.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_cfg_id = self._validate_safe_identifier(config_id, "config_id")
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.cursor()
            cur.execute(
                """
                SELECT version, config_hash, parent_baseline_id, parent_baseline_version
                FROM evidence_configurations
                WHERE tenant_id = ? AND config_id = ?
                ORDER BY version DESC LIMIT 1;
                """,
                (valid_tenant, safe_cfg_id),
            )
            latest = cur.fetchone()
            if (
                latest is not None
                and latest["config_hash"] == config_hash
                and latest["parent_baseline_id"] == parent_baseline_id
                and latest["parent_baseline_version"] == parent_baseline_version
            ):
                cur.execute(
                    """
                    UPDATE evidence_configurations
                    SET latest_validation_outcome = ?, is_executable = ?, transformation_metadata_json = ?
                    WHERE tenant_id = ? AND config_id = ? AND version = ?;
                    """,
                    (
                        latest_validation_outcome,
                        1 if is_executable else 0,
                        transformation_metadata_json,
                        valid_tenant,
                        safe_cfg_id,
                        int(latest["version"]),
                    ),
                )
                conn.commit()
                return int(latest["version"]), False

            next_version = (int(latest["version"]) + 1) if latest is not None else 1
            cur.execute(
                """
                INSERT INTO evidence_configurations (
                    tenant_id, config_id, version, name, role,
                    parent_baseline_id, parent_baseline_version,
                    config_hash, representation_hash, composition_hash,
                    config_json, transformation_metadata_json,
                    latest_validation_outcome, is_executable, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    valid_tenant,
                    safe_cfg_id,
                    next_version,
                    name,
                    role,
                    parent_baseline_id,
                    parent_baseline_version,
                    config_hash,
                    representation_hash,
                    composition_hash,
                    config_json,
                    transformation_metadata_json,
                    latest_validation_outcome,
                    1 if is_executable else 0,
                    created_at_utc,
                ),
            )
            conn.commit()
            return next_version, True

    def get_evidence_configuration(
        self,
        tenant_id: str,
        config_id: str,
        version: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Retrieve a specific or latest version of a tenant-owned evidence configuration."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_cfg_id = self._validate_safe_identifier(config_id, "config_id")
        with self.get_connection() as conn:
            cur = conn.cursor()
            if version is not None:
                cur.execute(
                    """
                    SELECT * FROM evidence_configurations
                    WHERE tenant_id = ? AND config_id = ? AND version = ?;
                    """,
                    (valid_tenant, safe_cfg_id, int(version)),
                )
            else:
                cur.execute(
                    """
                    SELECT * FROM evidence_configurations
                    WHERE tenant_id = ? AND config_id = ?
                    ORDER BY version DESC LIMIT 1;
                    """,
                    (valid_tenant, safe_cfg_id),
                )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def get_evidence_configuration_by_hash(
        self,
        tenant_id: str,
        config_hash: str,
    ) -> Optional[Dict[str, Any]]:
        """Retrieve most recent configuration version matching a canonical config_hash."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT * FROM evidence_configurations
                WHERE tenant_id = ? AND config_hash = ?
                ORDER BY id DESC LIMIT 1;
                """,
                (valid_tenant, config_hash),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def list_evidence_configuration_versions(
        self,
        tenant_id: str,
        config_id: str,
    ) -> List[Dict[str, Any]]:
        """List all immutable versions registered under a `config_id`."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_cfg_id = self._validate_safe_identifier(config_id, "config_id")
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT * FROM evidence_configurations
                WHERE tenant_id = ? AND config_id = ?
                ORDER BY version ASC;
                """,
                (valid_tenant, safe_cfg_id),
            )
            return [dict(r) for r in cur.fetchall()]

    def list_evidence_configurations(
        self,
        tenant_id: str,
        *,
        parent_baseline_id: Optional[str] = None,
        role: Optional[str] = None,
        outcome: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """List latest version of each tenant-owned evidence configuration matching optional filters."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        clauses = ["ec.tenant_id = ?"]
        params: List[Any] = [valid_tenant]
        if parent_baseline_id is not None:
            clauses.append("ec.parent_baseline_id = ?")
            params.append(self._validate_safe_identifier(parent_baseline_id, "parent_baseline_id"))
        if role is not None:
            clauses.append("ec.role = ?")
            params.append(str(role))
        if outcome is not None:
            clauses.append("ec.latest_validation_outcome = ?")
            params.append(str(outcome))

        where_sql = " AND ".join(clauses)
        params.append(int(limit))
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT ec.*
                FROM evidence_configurations ec
                INNER JOIN (
                    SELECT tenant_id, config_id, MAX(version) AS max_ver
                    FROM evidence_configurations
                    WHERE tenant_id = ?
                    GROUP BY tenant_id, config_id
                ) latest
                ON ec.tenant_id = latest.tenant_id
                   AND ec.config_id = latest.config_id
                   AND ec.version = latest.max_ver
                WHERE {where_sql}
                ORDER BY ec.id DESC
                LIMIT ?;
                """,
                [valid_tenant, *params],
            )
            return [dict(r) for r in cur.fetchall()]

    def save_evidence_validation_record(
        self,
        *,
        validation_id: str,
        tenant_id: str,
        config_id: str,
        config_version: Optional[int],
        config_hash: str,
        baseline_config_id: Optional[str],
        overall_outcome: str,
        is_executable: bool,
        primary_reason: str,
        result_json: str,
        validated_at_utc: str,
    ) -> None:
        """Append a validation evaluation record (including rejected candidates) to audit history."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_cfg_id = self._validate_safe_identifier(config_id, "config_id")
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO evidence_validation_history (
                    validation_id, tenant_id, config_id, config_version, config_hash,
                    baseline_config_id, overall_outcome, is_executable, primary_reason,
                    result_json, validated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    validation_id,
                    valid_tenant,
                    safe_cfg_id,
                    config_version,
                    config_hash,
                    baseline_config_id,
                    overall_outcome,
                    1 if is_executable else 0,
                    primary_reason,
                    result_json,
                    validated_at_utc,
                ),
            )
            conn.commit()

    def list_evidence_validation_history(
        self,
        tenant_id: str,
        *,
        config_id: Optional[str] = None,
        config_hash: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Retrieve chronological validation history for a tenant or specific configuration."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        clauses = ["tenant_id = ?"]
        params: List[Any] = [valid_tenant]
        if config_id is not None:
            clauses.append("config_id = ?")
            params.append(self._validate_safe_identifier(config_id, "config_id"))
        if config_hash is not None:
            clauses.append("config_hash = ?")
            params.append(config_hash)
        where_sql = " AND ".join(clauses)
        params.append(int(limit))
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT * FROM evidence_validation_history
                WHERE {where_sql}
                ORDER BY validated_at_utc DESC, rowid DESC
                LIMIT ?;
                """,
                params,
            )
            return [dict(r) for r in cur.fetchall()]

    def link_experiment_evidence_config(
        self,
        *,
        tenant_id: str,
        experiment_id: str,
        rep_id: str,
        config_id: str,
        config_version: int,
        config_hash: str,
        role: str,
        validation_id: Optional[str],
        linked_at_utc: str,
    ) -> None:
        """Associate an executed representation in an experiment with its registered evidence config version."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_exp_id = self._validate_safe_identifier(experiment_id, "experiment_id")
        safe_cfg_id = self._validate_safe_identifier(config_id, "config_id")
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO experiment_evidence_links (
                    tenant_id, experiment_id, rep_id, config_id, config_version,
                    config_hash, role, validation_id, linked_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(experiment_id, rep_id) DO UPDATE SET
                    config_id = excluded.config_id,
                    config_version = excluded.config_version,
                    config_hash = excluded.config_hash,
                    role = excluded.role,
                    validation_id = excluded.validation_id,
                    linked_at_utc = excluded.linked_at_utc
                WHERE experiment_evidence_links.tenant_id = excluded.tenant_id;
                """,
                (
                    valid_tenant,
                    safe_exp_id,
                    rep_id,
                    safe_cfg_id,
                    int(config_version),
                    config_hash,
                    role,
                    validation_id,
                    linked_at_utc,
                ),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                raise PermissionError(
                    f"Evidence link for experiment '{safe_exp_id}' rep '{rep_id}' belongs to a different tenant; "
                    "refusing cross-tenant overwrite."
                )
            conn.commit()

    def get_experiment_evidence_links(
        self,
        tenant_id: str,
        experiment_id: str,
    ) -> List[Dict[str, Any]]:
        """Return registered evidence configurations linked to a tenant's experiment."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_exp_id = self._validate_safe_identifier(experiment_id, "experiment_id")
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT * FROM experiment_evidence_links
                WHERE tenant_id = ? AND experiment_id = ?
                ORDER BY rep_id ASC;
                """,
                (valid_tenant, safe_exp_id),
            )
            return [dict(r) for r in cur.fetchall()]

    # -----------------------------------------------------------------------
    # Schema V5: Transformation Registry & Deterministic Provenance
    # -----------------------------------------------------------------------

    def save_transformation_record(
        self,
        *,
        transformation_id: str,
        tenant_id: str,
        parent_config_id: str,
        parent_config_hash: str,
        output_config_id: str,
        output_config_hash: str,
        dimension: str,
        transformation_version: str,
        validation_outcome: str,
        deterministic_seed: Optional[int],
        canonical_sha256: str,
        record_json: str,
        created_at_utc: str,
    ) -> None:
        """Persist an immutable transformation provenance record."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_tx_id = self._validate_safe_identifier(transformation_id, "transformation_id")
        with self.get_connection() as conn:
            conn.execute(
                """
                INSERT INTO transformation_records (
                    transformation_id, tenant_id, parent_config_id, parent_config_hash,
                    output_config_id, output_config_hash, dimension, transformation_version,
                    validation_outcome, deterministic_seed, canonical_sha256,
                    record_json, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tenant_id, transformation_id) DO NOTHING;
                """,
                (
                    safe_tx_id,
                    valid_tenant,
                    parent_config_id,
                    parent_config_hash,
                    output_config_id,
                    output_config_hash,
                    dimension,
                    transformation_version,
                    validation_outcome,
                    deterministic_seed,
                    canonical_sha256,
                    record_json,
                    created_at_utc,
                ),
            )
            conn.commit()

    def get_transformation_record(
        self,
        tenant_id: str,
        transformation_id: str,
    ) -> Optional[Dict[str, Any]]:
        """Retrieve a tenant-owned transformation provenance record by ID."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_tx_id = self._validate_safe_identifier(transformation_id, "transformation_id")
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT * FROM transformation_records
                WHERE tenant_id = ? AND transformation_id = ?;
                """,
                (valid_tenant, safe_tx_id),
            )
            row = cur.fetchone()
            return dict(row) if row is not None else None

    def list_transformation_records(
        self,
        tenant_id: str,
        *,
        parent_config_id: Optional[str] = None,
        dimension: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """List tenant-owned transformation provenance records ordered newest first."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        clauses = ["tenant_id = ?"]
        params: List[Any] = [valid_tenant]
        if parent_config_id is not None:
            clauses.append("parent_config_id = ?")
            params.append(self._validate_safe_identifier(parent_config_id, "parent_config_id"))
        if dimension is not None:
            clauses.append("dimension = ?")
            params.append(str(dimension))
        where_sql = " AND ".join(clauses)
        params.append(int(limit))
        with self.get_connection() as conn:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT * FROM transformation_records
                WHERE {where_sql}
                ORDER BY created_at_utc DESC, rowid DESC
                LIMIT ?;
                """,
                params,
            )
            return [dict(r) for r in cur.fetchall()]

    # -----------------------------------------------------------------------
    # Schema V6: Controlled Investigation Orchestration & Repeated Runs
    # -----------------------------------------------------------------------

    def save_controlled_investigation(
        self,
        investigation: Any,
        *,
        baseline_config_id: str,
        baseline_config_hash: str,
    ) -> None:
        """Upsert a controlled investigation state & serialized payload."""
        valid_tenant = self._validate_tenant_id(investigation.tenant_id)
        safe_inv_id = self._validate_safe_identifier(investigation.investigation_id, "investigation_id")
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            if (
                not getattr(investigation, "replay_history", None)
                and getattr(investigation, "latest_replay_verification", None) is None
            ):
                existing = conn.execute(
                    "SELECT result_json FROM controlled_investigations WHERE tenant_id = ? AND investigation_id = ?;",
                    (valid_tenant, safe_inv_id),
                ).fetchone()
                if existing and existing["result_json"]:
                    try:
                        prior_payload = json.loads(existing["result_json"])
                        if isinstance(prior_payload, dict) and prior_payload.get("replay_history"):
                            investigation = investigation.model_copy(
                                update={
                                    "latest_replay_verification": prior_payload.get("latest_replay_verification"),
                                    "replay_history": prior_payload.get("replay_history") or [],
                                }
                            )
                    except Exception:
                        pass
            result_json = investigation.model_dump_json()
            cursor = conn.execute(
                """
                INSERT INTO controlled_investigations (
                    investigation_id, tenant_id, name, research_question, status,
                    execution_mode, baseline_config_id, baseline_config_hash,
                    analysis_lock_sha256, overall_stability, rsi_score, lineage_sha256,
                    error_message, result_json, created_at_utc, started_at_utc,
                    completed_at_utc, duration_seconds
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(investigation_id) DO UPDATE SET
                    status = excluded.status,
                    overall_stability = excluded.overall_stability,
                    rsi_score = excluded.rsi_score,
                    lineage_sha256 = excluded.lineage_sha256,
                    error_message = excluded.error_message,
                    result_json = excluded.result_json,
                    started_at_utc = excluded.started_at_utc,
                    completed_at_utc = excluded.completed_at_utc,
                    duration_seconds = excluded.duration_seconds
                WHERE controlled_investigations.tenant_id = excluded.tenant_id;
                """,
                (
                    safe_inv_id,
                    valid_tenant,
                    investigation.name,
                    investigation.research_question,
                    investigation.status,
                    investigation.execution_mode,
                    baseline_config_id,
                    baseline_config_hash,
                    investigation.analysis_lock.lock_sha256,
                    investigation.overall_stability,
                    investigation.rsi_score,
                    investigation.lineage_sha256,
                    investigation.error_message,
                    result_json,
                    investigation.created_at_utc,
                    investigation.started_at_utc,
                    investigation.completed_at_utc,
                    investigation.duration_seconds,
                ),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                raise PermissionError(
                    f"Controlled investigation '{safe_inv_id}' belongs to a different tenant; "
                    "refusing cross-tenant overwrite."
                )
            conn.commit()

    def update_controlled_investigation_status(
        self,
        *,
        tenant_id: str,
        investigation_id: str,
        status: str,
        error_message: Optional[str] = None,
    ) -> None:
        """Update status and JSON snapshot of an active non-terminal controlled investigation."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_inv_id = self._validate_safe_identifier(investigation_id, "investigation_id")
        terminal_statuses = {
            LifecycleState.COMPLETED.value,
            LifecycleState.FAILED.value,
            LifecycleState.PARTIAL_FAILURE.value,
            LifecycleState.CANCELLED.value,
        }
        now_utc = datetime.now(timezone.utc).isoformat()
        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            row = conn.execute(
                "SELECT status, result_json, completed_at_utc FROM controlled_investigations WHERE tenant_id = ? AND investigation_id = ?;",
                (valid_tenant, safe_inv_id),
            ).fetchone()
            if row is None:
                return
            if str(row["status"]) in terminal_statuses:
                # Never overwrite an already-terminal controlled investigation
                return
            payload = json.loads(row["result_json"])
            payload["status"] = status
            if error_message is not None:
                payload["error_message"] = error_message
            completed_val = row["completed_at_utc"]
            if status in terminal_statuses:
                completed_val = completed_val or now_utc
                payload["completed_at_utc"] = payload.get("completed_at_utc") or completed_val
                if status in (LifecycleState.FAILED.value, LifecycleState.CANCELLED.value):
                    payload["overall_stability"] = "UNAVAILABLE"
            conn.execute(
                """
                UPDATE controlled_investigations
                SET status = ?,
                    overall_stability = COALESCE(?, overall_stability),
                    completed_at_utc = COALESCE(completed_at_utc, ?),
                    error_message = COALESCE(?, error_message),
                    result_json = ?
                WHERE tenant_id = ? AND investigation_id = ?
                  AND status NOT IN ('COMPLETED', 'FAILED', 'PARTIAL_FAILURE', 'CANCELLED');
                """,
                (
                    status,
                    payload.get("overall_stability"),
                    completed_val,
                    error_message,
                    json.dumps(payload),
                    valid_tenant,
                    safe_inv_id,
                ),
            )
            conn.commit()

    def save_controlled_investigation_replay(
        self,
        *,
        tenant_id: str,
        investigation_id: str,
        replay_verification: Any,
    ) -> Dict[str, Any]:
        """
        Transactionally persist a controlled investigation replay verification into `result_json`
        without modifying original investigation runs, stability outcomes, or SDR-009 metadata.
        Deduplicates by `replay_id` and non-empty `idempotency_key`.
        """
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_inv_id = self._validate_safe_identifier(investigation_id, "investigation_id")
        replay_dict = (
            replay_verification.model_dump()
            if hasattr(replay_verification, "model_dump")
            else dict(replay_verification)
        )
        rep_id = replay_dict.get("replay_id")
        idem_key = replay_dict.get("idempotency_key")

        with self.get_connection() as conn:
            conn.execute("BEGIN IMMEDIATE;")
            row = conn.execute(
                "SELECT result_json FROM controlled_investigations WHERE tenant_id = ? AND investigation_id = ?;",
                (valid_tenant, safe_inv_id),
            ).fetchone()
            if row is None:
                raise KeyError(f"Controlled investigation '{safe_inv_id}' not found.")
            payload = json.loads(row["result_json"])
            history = list(payload.get("replay_history") or [])

            for existing in history:
                if not isinstance(existing, dict):
                    continue
                if rep_id and existing.get("replay_id") == rep_id:
                    return dict(existing)
                if idem_key and existing.get("idempotency_key") == idem_key:
                    return dict(existing)

            history.append(replay_dict)
            payload["replay_history"] = history
            payload["latest_replay_verification"] = replay_dict
            conn.execute(
                """
                UPDATE controlled_investigations
                SET result_json = ?
                WHERE tenant_id = ? AND investigation_id = ?;
                """,
                (json.dumps(payload), valid_tenant, safe_inv_id),
            )
            conn.commit()
        return replay_dict

    def list_controlled_investigation_replays(
        self,
        *,
        tenant_id: str,
        investigation_id: str,
    ) -> List[Dict[str, Any]]:
        """Retrieve persisted replay verification history for a controlled investigation."""
        row = self.get_controlled_investigation(tenant_id, investigation_id)
        if row is None:
            raise KeyError(f"Controlled investigation '{investigation_id}' not found.")
        payload = json.loads(row["result_json"])
        history = payload.get("replay_history") or []
        return [dict(item) for item in history if isinstance(item, dict)]

    def save_controlled_investigation_run(
        self,
        run_rec: Any,
        *,
        tenant_id: str,
    ) -> None:
        """Persist or update a single controlled investigation run record."""
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_inv_id = self._validate_safe_identifier(run_rec.investigation_id, "investigation_id")
        safe_run_id = self._validate_safe_identifier(run_rec.run_id, "run_id")
        with self.get_connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO controlled_investigation_runs (
                    run_id, investigation_id, tenant_id, rep_id, role,
                    config_id, config_version, config_hash, outcome_status,
                    stability_status, attempt_count, duration_ms, worker_id,
                    lineage_sha256, run_json, started_at_utc, completed_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(investigation_id, rep_id, config_id) DO UPDATE SET
                    run_id = excluded.run_id,
                    outcome_status = excluded.outcome_status,
                    stability_status = excluded.stability_status,
                    attempt_count = excluded.attempt_count,
                    duration_ms = excluded.duration_ms,
                    worker_id = excluded.worker_id,
                    lineage_sha256 = excluded.lineage_sha256,
                    run_json = excluded.run_json,
                    completed_at_utc = excluded.completed_at_utc
                WHERE controlled_investigation_runs.tenant_id = excluded.tenant_id;
                """,
                (
                    safe_run_id,
                    safe_inv_id,
                    valid_tenant,
                    run_rec.rep_id,
                    run_rec.role,
                    run_rec.config_id,
                    int(run_rec.config_version),
                    run_rec.config_hash,
                    run_rec.outcome_status.value,
                    run_rec.stability_status,
                    int(run_rec.attempt_count),
                    float(run_rec.duration_ms),
                    run_rec.worker_id,
                    run_rec.lineage.lineage_sha256 if run_rec.lineage else None,
                    run_rec.model_dump_json(),
                    run_rec.started_at_utc,
                    run_rec.completed_at_utc,
                ),
            )
            if cursor.rowcount == 0:
                conn.rollback()
                raise PermissionError(
                    f"Controlled investigation run for '{safe_inv_id}' belongs to a different tenant; "
                    "refusing cross-tenant overwrite."
                )
            conn.commit()

    def get_controlled_investigation(
        self,
        tenant_id: str,
        investigation_id: str,
    ) -> Optional[Dict[str, Any]]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_inv_id = self._validate_safe_identifier(investigation_id, "investigation_id")
        with self.get_connection() as conn:
            row = conn.execute(
                "SELECT * FROM controlled_investigations WHERE tenant_id = ? AND investigation_id = ?;",
                (valid_tenant, safe_inv_id),
            ).fetchone()
            return dict(row) if row is not None else None

    def list_controlled_investigations(
        self,
        tenant_id: str,
        *,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        with self.get_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM controlled_investigations
                WHERE tenant_id = ?
                ORDER BY created_at_utc DESC, rowid DESC
                LIMIT ?;
                """,
                (valid_tenant, int(limit)),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_controlled_investigation_runs(
        self,
        tenant_id: str,
        investigation_id: str,
    ) -> List[Dict[str, Any]]:
        valid_tenant = self._validate_tenant_id(tenant_id)
        safe_inv_id = self._validate_safe_identifier(investigation_id, "investigation_id")
        with self.get_connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM controlled_investigation_runs
                WHERE tenant_id = ? AND investigation_id = ?
                ORDER BY started_at_utc ASC, rowid ASC;
                """,
                (valid_tenant, safe_inv_id),
            ).fetchall()
            return [dict(r) for r in rows]
