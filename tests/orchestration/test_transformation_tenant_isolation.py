"""Tenant-scoped transformation provenance identity (audit finding O1).

The transformation ID is deliberately content-addressed: identical parent and
output configurations produce the same ID for every caller. That is correct for
scientific provenance, but the SQLite registry keyed the table on the
``transformation_id`` alone and inserted with ``ON CONFLICT DO NOTHING``. A
second tenant recording a byte-identical transformation therefore succeeded
silently while persisting nothing, so it could not read or replay its own
record.

These tests pin the corrected contract:

1. two tenants can independently own the same content-addressed transformation;
2. one tenant can never read, overwrite, or claim another tenant's record;
3. a record is immutable for its owning tenant (duplicate save is a no-op);
4. an existing schema-v6 database is upgraded without losing records and gains
   the tenant-scoped key.

Every database is created inside ``tmp_path``. The production database is never
opened.
"""

from __future__ import annotations

from pathlib import Path
import sqlite3

import pytest

from oceanx.benchmarks.synthetic_oisst import create_synthetic_oisst_dataset
from oceanx.oceanx_engine.evidence import DatasetCapabilityContext, EvidenceConfigSpec
from oceanx.oceanx_engine.evidence.validator import ValidationOutcome
from oceanx.oceanx_engine.orchestration import ExperimentDatabase
from oceanx.oceanx_engine.representation.generators import (
    CoverageSnapshot,
    SpatialRepresentationGenerator,
    TransformationProvenanceRecord,
    TransformationRegistry,
    make_transformation_id,
    materialize_gridded_configuration,
)

TENANT_ALPHA = "tenant_alpha"
TENANT_BETA = "tenant_beta"

_LEGACY_TRANSFORMATION_DDL = """
CREATE TABLE transformation_records (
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
"""


def _configs() -> tuple[EvidenceConfigSpec, EvidenceConfigSpec]:
    baseline = EvidenceConfigSpec(name="Tenant Isolation Baseline")
    alternative = SpatialRepresentationGenerator().build_config(
        baseline, grid_resolution_deg=0.50
    )
    return baseline, alternative


def _provenance(
    baseline: EvidenceConfigSpec,
    alternative: EvidenceConfigSpec,
    *,
    transformation_id: str,
    output_config_id: str = "cfg_alt",
    timestamp_utc: str = "2026-12-10T00:00:00+00:00",
) -> TransformationProvenanceRecord:
    coverage = CoverageSnapshot(
        total_cells_or_records=12,
        valid_observations=10,
        missing_observations=2,
        missing_fraction=0.1666666667,
    )
    return TransformationProvenanceRecord(
        transformation_id=transformation_id,
        parent_config_id=baseline.config_id or "cfg_base",
        parent_config_hash=baseline.config_hash(),
        output_config_id=output_config_id,
        output_config_hash=alternative.config_hash(),
        dimension="spatial",
        changed_dimensions=["spatial"],
        input_coverage=coverage,
        output_coverage=coverage,
        input_observation_count=10,
        output_observation_count=10,
        validation_outcome=ValidationOutcome.VALID,
        timestamp_utc=timestamp_utc,
    )


def _raw_rows(db_path: Path, transformation_id: str) -> list[dict]:
    with sqlite3.connect(str(db_path)) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM transformation_records WHERE transformation_id = ? "
            "ORDER BY tenant_id;",
            (transformation_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def _schema_versions(db_path: Path) -> list[int]:
    with sqlite3.connect(str(db_path)) as conn:
        return [int(r[0]) for r in conn.execute("SELECT version FROM schema_version ORDER BY version;")]


def test_two_tenants_independently_own_the_same_content_addressed_transformation(tmp_path: Path):
    db = ExperimentDatabase(db_path=tmp_path / "o1.db", artifact_dir=tmp_path / "o1_art")
    registry = TransformationRegistry(db)
    baseline, alternative = _configs()
    dataset = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=30)
    result = materialize_gridded_configuration(
        dataset,
        baseline,
        alternative,
        context=DatasetCapabilityContext(is_synthetic=True),
    )
    transformation_id = result.provenance.transformation_id
    assert transformation_id == make_transformation_id(baseline, alternative, "spatial")

    registry.record(result.provenance, tenant_id=TENANT_ALPHA)
    registry.record(result.provenance, tenant_id=TENANT_BETA)

    assert registry.get(transformation_id, tenant_id=TENANT_ALPHA) is not None
    assert registry.get(transformation_id, tenant_id=TENANT_BETA) is not None

    rows = _raw_rows(db.db_path, transformation_id)
    assert [row["tenant_id"] for row in rows] == [TENANT_ALPHA, TENANT_BETA]
    assert {row["canonical_sha256"] for row in rows} == {result.provenance.canonical_sha256}

    assert len(registry.list(tenant_id=TENANT_ALPHA)) == 1
    assert len(registry.list(tenant_id=TENANT_BETA)) == 1

    replay = registry.replay_gridded_transformation(
        transformation_id,
        dataset,
        baseline,
        alternative,
        tenant_id=TENANT_BETA,
        context=DatasetCapabilityContext(is_synthetic=True),
    )
    assert replay.replay_verified is True
    assert replay.replay_status == "VERIFIED"


def test_tenant_cannot_read_overwrite_or_claim_another_tenants_record(tmp_path: Path):
    db = ExperimentDatabase(db_path=tmp_path / "o1_isolation.db", artifact_dir=tmp_path / "art")
    registry = TransformationRegistry(db)
    baseline, alternative = _configs()
    transformation_id = make_transformation_id(baseline, alternative, "spatial")
    alpha = _provenance(
        baseline,
        alternative,
        transformation_id=transformation_id,
        output_config_id="cfg_alpha",
    )
    registry.record(alpha, tenant_id=TENANT_ALPHA)
    alpha_before = registry.get(transformation_id, tenant_id=TENANT_ALPHA)
    assert alpha_before is not None

    # Beta can neither see the record nor replay it.
    assert registry.get(transformation_id, tenant_id=TENANT_BETA) is None
    assert registry.list(tenant_id=TENANT_BETA) == []
    with pytest.raises(KeyError):
        registry.replay_gridded_transformation(
            transformation_id,
            None,  # never reached: the record lookup fails first
            baseline,
            alternative,
            tenant_id=TENANT_BETA,
        )

    # Beta records a *different* payload under the same content-addressed ID.
    beta = _provenance(
        baseline,
        alternative,
        transformation_id=transformation_id,
        output_config_id="cfg_beta",
        timestamp_utc="2026-12-10T01:00:00+00:00",
    )
    registry.record(beta, tenant_id=TENANT_BETA)

    alpha_after = registry.get(transformation_id, tenant_id=TENANT_ALPHA)
    assert alpha_after is not None
    assert alpha_after.output_config_id == "cfg_alpha"
    assert alpha_after.canonical_sha256 == alpha_before.canonical_sha256
    beta_after = registry.get(transformation_id, tenant_id=TENANT_BETA)
    assert beta_after is not None
    assert beta_after.output_config_id == "cfg_beta"

    rows = _raw_rows(db.db_path, transformation_id)
    assert len(rows) == 2
    assert {row["tenant_id"] for row in rows} == {TENANT_ALPHA, TENANT_BETA}


def test_a_tenants_own_record_is_immutable_on_duplicate_save(tmp_path: Path):
    db = ExperimentDatabase(db_path=tmp_path / "o1_immutable.db", artifact_dir=tmp_path / "art")
    registry = TransformationRegistry(db)
    baseline, alternative = _configs()
    transformation_id = make_transformation_id(baseline, alternative, "spatial")
    original = _provenance(
        baseline,
        alternative,
        transformation_id=transformation_id,
        output_config_id="cfg_original",
    )
    registry.record(original, tenant_id=TENANT_ALPHA)
    stored_before = registry.get(transformation_id, tenant_id=TENANT_ALPHA)

    conflicting = _provenance(
        baseline,
        alternative,
        transformation_id=transformation_id,
        output_config_id="cfg_conflict",
        timestamp_utc="2026-12-10T02:00:00+00:00",
    )
    registry.record(conflicting, tenant_id=TENANT_ALPHA)

    stored_after = registry.get(transformation_id, tenant_id=TENANT_ALPHA)
    assert stored_after is not None
    assert stored_after.output_config_id == "cfg_original"
    assert stored_after.canonical_sha256 == stored_before.canonical_sha256
    assert len(_raw_rows(db.db_path, transformation_id)) == 1


def _downgrade_transformation_table_to_v6_shape(db_path: Path) -> None:
    """Rewrite a fresh table into the historical v5/v6 shape (single-column PK)."""
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("DROP TABLE transformation_records;")
        conn.execute(_LEGACY_TRANSFORMATION_DDL)
        conn.execute(
            "CREATE INDEX idx_trans_tenant_parent ON transformation_records "
            "(tenant_id, parent_config_id, created_at_utc DESC);"
        )
        conn.execute(
            "CREATE INDEX idx_trans_tenant_dim ON transformation_records "
            "(tenant_id, dimension, created_at_utc DESC);"
        )
        conn.execute("DELETE FROM schema_version WHERE version > 6;")
        conn.commit()


def test_v6_database_upgrades_to_v7_without_losing_records(tmp_path: Path):
    db_path = tmp_path / "o1_migrate.db"
    artifact_dir = tmp_path / "o1_migrate_art"
    ExperimentDatabase(db_path=db_path, artifact_dir=artifact_dir)
    _downgrade_transformation_table_to_v6_shape(db_path)
    assert _schema_versions(db_path) == [1, 2, 3, 4, 5, 6]

    baseline, alternative = _configs()
    transformation_id = make_transformation_id(baseline, alternative, "spatial")
    legacy = _provenance(
        baseline,
        alternative,
        transformation_id=transformation_id,
        output_config_id="cfg_legacy_alpha",
    ).finalize_hash()
    with sqlite3.connect(str(db_path)) as conn:
        conn.execute(
            """
            INSERT INTO transformation_records (
                transformation_id, tenant_id, parent_config_id, parent_config_hash,
                output_config_id, output_config_hash, dimension, transformation_version,
                validation_outcome, deterministic_seed, canonical_sha256,
                record_json, created_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                legacy.transformation_id,
                TENANT_ALPHA,
                legacy.parent_config_id,
                legacy.parent_config_hash,
                legacy.output_config_id,
                legacy.output_config_hash,
                legacy.dimension,
                legacy.transformation_version,
                legacy.validation_outcome.value,
                legacy.deterministic_seed,
                legacy.canonical_sha256,
                legacy.model_dump_json(),
                legacy.timestamp_utc,
            ),
        )
        conn.commit()

    migrated = ExperimentDatabase(db_path=db_path, artifact_dir=artifact_dir, migration_policy="auto")
    assert migrated.SCHEMA_VERSION == 8
    assert _schema_versions(db_path) == [1, 2, 3, 4, 5, 6, 7, 8]
    assert migrated.last_migration_backup is not None
    assert migrated.last_migration_backup.source_schema_version == 6
    assert migrated.last_migration_backup.target_schema_version in (7, 8)

    registry = TransformationRegistry(migrated)
    preserved = registry.get(transformation_id, tenant_id=TENANT_ALPHA)
    assert preserved is not None
    assert preserved.canonical_sha256 == legacy.canonical_sha256
    assert preserved.output_config_id == "cfg_legacy_alpha"

    # The tenant-scoped key now lets a second tenant record the same ID.
    beta = _provenance(
        baseline,
        alternative,
        transformation_id=transformation_id,
        output_config_id="cfg_beta_after_upgrade",
    )
    registry.record(beta, tenant_id=TENANT_BETA)
    assert registry.get(transformation_id, tenant_id=TENANT_BETA) is not None
    assert len(_raw_rows(db_path, transformation_id)) == 2
