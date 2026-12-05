"""
Transactional SQLite WAL Store & Filesystem Artifact Store for Multisource Datasets.

Stores ingested ARGO, RAMA, BOBOA, and depth-resolved source dataset metadata,
observation JSON payloads, SHA-256 provenance, and compatibility evaluations
under `<data_dir>/sources/multisource_catalog.db`.

Architecturally separated from `data/oceanx_experiments.db` so NOAA experiment
history, schema hashes, and production experiment records are never mutated.
"""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import uuid
from typing import List, Optional

from oceanx.oceanx_engine.config.settings import assert_test_paths_isolated, resolve_sources_dir
from oceanx.oceanx_engine.ingestion.multisource_cache import (
    sanitize_cache_key,
    validate_multisource_tenant_id,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    CompatibilityReport,
    PointProfileObservation,
    SourceDatasetRecord,
)


class MultisourceStore:
    """Tenant-scoped SQLite WAL catalog + SHA-256 verified observation store."""

    SCHEMA_VERSION = 1

    def __init__(
        self,
        data_dir: Optional[Path] = None,
        read_only: bool = False,
        sources_dir: Optional[Path] = None,
    ):
        self.sources_dir = resolve_sources_dir(sources_dir=sources_dir, data_dir=data_dir)
        self.db_path = self.sources_dir / "multisource_catalog.db"
        self.records_dir = self.sources_dir / "records"
        self.read_only = read_only
        assert_test_paths_isolated(self.db_path, self.records_dir, read_only=self.read_only)
        self._lock = threading.Lock()
        if not self.read_only:
            self.sources_dir.mkdir(parents=True, exist_ok=True)
            self.records_dir.mkdir(parents=True, exist_ok=True)
            self._init_db()

    def _connect(self) -> sqlite3.Connection:
        if self.read_only:
            if not self.db_path.exists():
                raise FileNotFoundError(f"Multisource catalog database not found: {self.db_path}")
            # WAL-aware read-only connection: omit immutable=1 so committed WAL frames are visible.
            uri = f"{self.db_path.resolve().as_uri()}?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=30.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA query_only = ON;")
            return conn
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_db(self) -> None:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY,
                    applied_at_utc TEXT NOT NULL
                );
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS source_datasets (
                    tenant_id TEXT NOT NULL,
                    source_dataset_id TEXT NOT NULL,
                    source_system TEXT NOT NULL,
                    dataset_label TEXT NOT NULL,
                    observation_geometry TEXT NOT NULL,
                    depth_scope TEXT NOT NULL,
                    combined_sha256 TEXT NOT NULL,
                    observation_file TEXT NOT NULL,
                    observation_sha256 TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    created_at_utc TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, source_dataset_id)
                );
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS compatibility_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    baseline_dataset_id TEXT NOT NULL,
                    comparison_dataset_id TEXT NOT NULL,
                    overall_status TEXT NOT NULL,
                    inference_policy_status TEXT NOT NULL,
                    report_json TEXT NOT NULL,
                    evaluated_at_utc TEXT NOT NULL
                );
            """)
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_src_ds_tenant ON source_datasets (tenant_id, created_at_utc DESC);"
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_compat_tenant ON compatibility_evaluations (tenant_id, evaluated_at_utc DESC);"
            )
            cur.execute(
                "INSERT OR IGNORE INTO schema_version (version, applied_at_utc) VALUES (?, ?);",
                (self.SCHEMA_VERSION, datetime.now(timezone.utc).isoformat()),
            )
            conn.commit()
        finally:
            conn.close()

    def save_source_dataset(
        self,
        record: SourceDatasetRecord,
        observations: List[PointProfileObservation],
        tenant_id: str = "default_tenant",
    ) -> SourceDatasetRecord:
        """Persist source metadata record and its observations with SHA-256 verification."""
        valid_tenant = validate_multisource_tenant_id(tenant_id)
        safe_tenant = sanitize_cache_key(valid_tenant)
        safe_ds = sanitize_cache_key(record.source_dataset_id)
        tenant_dir = (self.records_dir / safe_tenant).resolve()
        tenant_dir.mkdir(parents=True, exist_ok=True)
        obs_path = (tenant_dir / f"{safe_ds}.observations.json").resolve()
        if not obs_path.is_relative_to(self.records_dir.resolve()):
            raise ValueError("Unsafe observation storage path.")

        obs_payload = json.dumps([o.model_dump() for o in observations], separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        obs_sha = hashlib.sha256(obs_payload).hexdigest()

        with self._lock:
            fd, tmp_name = tempfile.mkstemp(prefix=".obs_", suffix=".json", dir=str(tenant_dir))
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(obs_payload)
                os.replace(tmp_name, obs_path)
            finally:
                if os.path.exists(tmp_name):
                    try:
                        os.remove(tmp_name)
                    except OSError:
                        pass

            now_utc = datetime.now(timezone.utc).isoformat()
            conn = self._connect()
            try:
                conn.execute(
                    """
                    INSERT INTO source_datasets (
                        tenant_id, source_dataset_id, source_system, dataset_label,
                        observation_geometry, depth_scope, combined_sha256,
                        observation_file, observation_sha256, record_json, created_at_utc
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(tenant_id, source_dataset_id) DO UPDATE SET
                        source_system = excluded.source_system,
                        dataset_label = excluded.dataset_label,
                        observation_geometry = excluded.observation_geometry,
                        depth_scope = excluded.depth_scope,
                        combined_sha256 = excluded.combined_sha256,
                        observation_file = excluded.observation_file,
                        observation_sha256 = excluded.observation_sha256,
                        record_json = excluded.record_json,
                        created_at_utc = excluded.created_at_utc;
                    """,
                    (
                        tenant_id,
                        record.source_dataset_id,
                        record.source_system.value,
                        record.dataset_label,
                        record.observation_geometry.value,
                        record.depth_range.depth_scope.value,
                        record.provenance.combined_sha256,
                        str(obs_path),
                        obs_sha,
                        record.model_dump_json(),
                        now_utc,
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return record

    def list_source_datasets(self, tenant_id: str = "default_tenant") -> List[SourceDatasetRecord]:
        if self.read_only and not self.db_path.exists():
            return []
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT record_json FROM source_datasets WHERE tenant_id = ? ORDER BY created_at_utc DESC;",
                (tenant_id,),
            ).fetchall()
        finally:
            conn.close()
        return [SourceDatasetRecord.model_validate_json(r["record_json"]) for r in rows]

    def get_source_dataset(self, source_dataset_id: str, tenant_id: str = "default_tenant") -> SourceDatasetRecord:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT record_json FROM source_datasets WHERE tenant_id = ? AND source_dataset_id = ?;",
                (tenant_id, source_dataset_id),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            raise KeyError(f"Source dataset '{source_dataset_id}' not found.")
        return SourceDatasetRecord.model_validate_json(row["record_json"])

    def load_observations(
        self,
        source_dataset_id: str,
        tenant_id: str = "default_tenant",
    ) -> List[PointProfileObservation]:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT observation_file, observation_sha256 FROM source_datasets WHERE tenant_id = ? AND source_dataset_id = ?;",
                (tenant_id, source_dataset_id),
            ).fetchone()
        finally:
            conn.close()
        if row is None:
            raise KeyError(f"Source dataset '{source_dataset_id}' not found.")
        obs_path = Path(row["observation_file"])
        if not obs_path.exists():
            raise FileNotFoundError(f"Observation payload missing for '{source_dataset_id}'.")
        raw = obs_path.read_bytes()
        actual_sha = hashlib.sha256(raw).hexdigest()
        if actual_sha != row["observation_sha256"]:
            raise ValueError(f"Observation integrity checksum mismatch for '{source_dataset_id}'.")
        items = json.loads(raw.decode("utf-8"))
        return [PointProfileObservation.model_validate(item) for item in items]

    def save_compatibility_report(
        self,
        report: CompatibilityReport,
        tenant_id: str = "default_tenant",
    ) -> str:
        eval_id = f"compat_{uuid.uuid4().hex[:12]}"
        conn = self._connect()
        try:
            conn.execute(
                """
                INSERT INTO compatibility_evaluations (
                    evaluation_id, tenant_id, baseline_dataset_id, comparison_dataset_id,
                    overall_status, inference_policy_status, report_json, evaluated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    eval_id,
                    tenant_id,
                    report.baseline_dataset_id,
                    report.comparison_dataset_id,
                    report.overall_status.value,
                    report.inference_policy_status,
                    report.model_dump_json(),
                    report.evaluated_at_utc,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return eval_id
