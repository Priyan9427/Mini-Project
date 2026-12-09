"""Regression: artifact identity must be scoped to its experiment.

Before the fix, ``ExperimentRunner._save_artifact`` built
``art_{rep_id}_{artifact_type}_{sha[:8]}``. ``rep_id`` is the generic
``REP_0``..``REP_n`` and deterministic artifacts (e.g. the regional time-series
JSON) are byte-identical across experiments with the same domain and period, so
two experiments produced the same ``artifact_id``. ``result_artifacts`` keys on
``artifact_id`` alone and was written with ``INSERT OR REPLACE``, so the later
experiment silently took over the earlier one's row. The earlier experiment then
lost the artifact from its listing and its download returned 404. This was
observed in a production database copy: 874 time-series files on disk had no
surviving metadata row.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from oceanx.oceanx_engine.orchestration.contracts import ArtifactMetadata
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner

PAYLOAD = b'[{"time":"2021-01-01","regional_sst":28.41}]'


@pytest.fixture
def db(tmp_path: Path) -> ExperimentDatabase:
    return ExperimentDatabase(db_path=tmp_path / "oceanx.db", artifact_dir=tmp_path / "artifacts")


def _save_identical_artifact(db: ExperimentDatabase, tenant: str, exp_id: str) -> ArtifactMetadata:
    db.save_experiment_init(build_experiment_manifest(experiment_id=exp_id), tenant_id=tenant)
    runner = ExperimentRunner(db=db, artifact_dir=db.artifact_dir, tenant_id=tenant)
    return runner._save_artifact(
        experiment_id=exp_id,
        associated_id="REP_0",
        artifact_type="regional_timeseries_json",
        filename="REP_0_regional_timeseries.json",
        save_fn=lambda p: Path(p).write_bytes(PAYLOAD),
    )


@pytest.mark.parametrize(
    "tenant_a,tenant_b",
    [("tenant_alpha", "tenant_beta"), ("tenant_alpha", "tenant_alpha")],
    ids=["cross-tenant", "same-tenant-rerun"],
)
def test_identical_artifacts_in_two_experiments_are_both_retained(db, tenant_a, tenant_b):
    meta_a = _save_identical_artifact(db, tenant_a, "exp_first")
    meta_b = _save_identical_artifact(db, tenant_b, "exp_second")

    assert meta_a.sha256_checksum == meta_b.sha256_checksum, "probe requires byte-identical artifacts"
    assert meta_a.artifact_id != meta_b.artifact_id

    listed_a = db.get_experiment_artifacts("exp_first", tenant_id=tenant_a)
    listed_b = db.get_experiment_artifacts("exp_second", tenant_id=tenant_b)
    assert [a.artifact_id for a in listed_a] == [meta_a.artifact_id]
    assert [a.artifact_id for a in listed_b] == [meta_b.artifact_id]
    assert Path(listed_a[0].file_path).parent.name == "exp_first"
    assert Path(listed_b[0].file_path).parent.name == "exp_second"


def test_persistence_refuses_to_reassign_an_artifact_to_another_experiment(db):
    meta_a = _save_identical_artifact(db, "tenant_alpha", "exp_owner")
    db.save_experiment_init(build_experiment_manifest(experiment_id="exp_thief"), tenant_id="tenant_alpha")
    thief_dir = db.get_tenant_artifact_dir("tenant_alpha", "exp_thief")
    thief_file = thief_dir / "x.json"
    thief_file.write_bytes(PAYLOAD)

    hijack = meta_a.model_copy(update={"experiment_id": "exp_thief", "file_path": str(thief_file.resolve())})
    with pytest.raises(ValueError, match="already belongs to experiment"):
        db.save_artifact_metadata(hijack)

    still = db.get_experiment_artifacts("exp_owner", tenant_id="tenant_alpha")
    assert [a.artifact_id for a in still] == [meta_a.artifact_id]


def test_resaving_the_same_artifact_for_the_same_experiment_is_idempotent(db):
    meta = _save_identical_artifact(db, "tenant_alpha", "exp_resume")
    db.save_artifact_metadata(meta)  # resume/replay writes the same row again
    listed = db.get_experiment_artifacts("exp_resume", tenant_id="tenant_alpha")
    assert [a.artifact_id for a in listed] == [meta.artifact_id]


class _OwnerCheckBlindConnection:
    """Proxy that hides the current owner from the pre-check, as a racing writer would."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, *args):
        if sql.strip().startswith("SELECT experiment_id FROM result_artifacts WHERE artifact_id"):
            return self._conn.execute("SELECT NULL WHERE 0;")
        return self._conn.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def __enter__(self):
        self._conn.__enter__()
        return self

    def __exit__(self, *exc):
        return self._conn.__exit__(*exc)


def test_upsert_refuses_reassignment_even_if_owner_check_is_raced(db, monkeypatch):
    meta_a = _save_identical_artifact(db, "tenant_alpha", "exp_owner")
    db.save_experiment_init(build_experiment_manifest(experiment_id="exp_racer"), tenant_id="tenant_alpha")
    racer_file = db.get_tenant_artifact_dir("tenant_alpha", "exp_racer") / "x.json"
    racer_file.write_bytes(PAYLOAD)
    hijack = meta_a.model_copy(update={"experiment_id": "exp_racer", "file_path": str(racer_file.resolve())})

    real_get_connection = db.get_connection
    monkeypatch.setattr(db, "get_connection", lambda: _OwnerCheckBlindConnection(real_get_connection()))
    with pytest.raises(ValueError, match="already belongs to another experiment"):
        db.save_artifact_metadata(hijack)
    monkeypatch.undo()

    still = db.get_experiment_artifacts("exp_owner", tenant_id="tenant_alpha")
    assert [(a.artifact_id, a.file_path) for a in still] == [(meta_a.artifact_id, meta_a.file_path)]
