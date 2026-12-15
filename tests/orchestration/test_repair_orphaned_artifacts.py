"""Tests for scripts/repair_orphaned_artifacts.py (recovery from the artifact-id collision)."""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

from oceanx.oceanx_engine.orchestration.contracts import ArtifactMetadata
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from scripts import repair_orphaned_artifacts as repair

PAYLOAD = b'[{"time":"2021-01-01","regional_sst":28.41}]'


def _legacy_collision(tmp_path: Path):
    """Reproduce the pre-fix state: two experiments, one surviving shared row."""
    db = ExperimentDatabase(db_path=tmp_path / "oceanx.db", artifact_dir=tmp_path / "artifacts")
    sha = hashlib.sha256(PAYLOAD).hexdigest()
    legacy_id = f"art_REP_0_regional_timeseries_json_{sha[:8]}"
    paths = {}
    for exp in ("exp_first", "exp_second"):
        db.save_experiment_init(build_experiment_manifest(experiment_id=exp), tenant_id="tenant_alpha")
        f = db.get_tenant_artifact_dir("tenant_alpha", exp) / "REP_0_regional_timeseries.json"
        f.write_bytes(PAYLOAD)
        paths[exp] = f
    # Old behaviour: the second write replaced the first experiment's row.
    with sqlite3.connect(db.db_path) as con:
        con.execute(
            "INSERT OR REPLACE INTO result_artifacts VALUES (?,?,?,?,?,?,?,?);",
            (legacy_id, "exp_second", "REP_0", "regional_timeseries_json",
             str(paths["exp_second"].resolve()), len(PAYLOAD), sha, "2026-11-27T00:00:00Z"),
        )
    # A FAILED run's file was never registered (persistence blocks late writes
    # for aborted runs); a lone file with no collision evidence is unexplained.
    for exp, body in (("exp_failed", PAYLOAD), ("exp_lonely", b'[{"x":1}]')):
        db.save_experiment_init(build_experiment_manifest(experiment_id=exp), tenant_id="tenant_alpha")
        (db.get_tenant_artifact_dir("tenant_alpha", exp) / "REP_1_regional_timeseries.json").write_bytes(body)
    with sqlite3.connect(db.db_path) as con:
        con.execute("UPDATE experiments SET status='FAILED' WHERE experiment_id='exp_failed';")
    # An unrelated non-runner file and a file of an unknown experiment are ignored.
    (paths["exp_first"].parent / "notes.txt").write_text("ignore me")
    stray = db.artifact_dir / "tenant_alpha" / "exp_unknown"
    stray.mkdir(parents=True)
    (stray / "REP_0_dataset.nc").write_bytes(b"x")
    return db, paths


def _table_snapshot(db_path: Path) -> dict:
    # WAL mode keeps recent writes outside the main file, so compare rows, not bytes.
    with sqlite3.connect(db_path) as con:
        return {t: sorted(con.execute(f"SELECT * FROM {t};").fetchall())
                for t in ("experiments", "result_artifacts")}


def test_dry_run_reports_orphan_without_modifying_database(tmp_path: Path, capsys):
    db, paths = _legacy_collision(tmp_path)
    before = _table_snapshot(db.db_path)

    buckets = repair.scan(db.db_path, db.artifact_dir)
    assert [(o["experiment_id"], o["artifact_type"], o["associated_id"], o["overwritten_by"])
            for o in buckets["collision_victims"]] == [
        ("exp_first", "regional_timeseries_json", "REP_0", "exp_second")
    ]
    assert [o["experiment_id"] for o in buckets["aborted_unregistered"]] == ["exp_failed"]
    assert [o["experiment_id"] for o in buckets["unexplained"]] == ["exp_lonely"]
    assert repair.find_orphans(db.db_path, db.artifact_dir) == buckets["collision_victims"]

    assert repair.main(["--db-path", str(db.db_path), "--artifact-dir", str(db.artifact_dir)]) == 0
    assert "orphan_count           1" in capsys.readouterr().out
    assert _table_snapshot(db.db_path) == before
    assert db.get_experiment_artifacts("exp_first", tenant_id="tenant_alpha") == []


def test_apply_restores_orphan_under_experiment_scoped_id(tmp_path: Path):
    db, paths = _legacy_collision(tmp_path)
    assert repair.main(
        ["--db-path", str(db.db_path), "--artifact-dir", str(db.artifact_dir), "--apply"]
    ) == 0

    restored = db.get_experiment_artifacts("exp_first", tenant_id="tenant_alpha")
    assert len(restored) == 1
    art: ArtifactMetadata = restored[0]
    assert art.artifact_id.startswith("art_exp_first_REP_0_regional_timeseries_json_")
    assert art.file_path == "tenant_alpha/exp_first/REP_0_regional_timeseries.json"
    assert (db.artifact_dir / art.file_path).resolve() == paths["exp_first"].resolve()
    assert art.sha256_checksum == hashlib.sha256(PAYLOAD).hexdigest()

    # The surviving row of the other experiment is untouched; nothing left to repair.
    assert [a.experiment_id for a in db.get_experiment_artifacts("exp_second", tenant_id="tenant_alpha")] == [
        "exp_second"
    ]
    assert repair.find_orphans(db.db_path, db.artifact_dir) == []
    assert paths["exp_first"].read_bytes() == PAYLOAD
    # Non-victims are never registered.
    assert db.get_experiment_artifacts("exp_failed", tenant_id="tenant_alpha") == []
    assert db.get_experiment_artifacts("exp_lonely", tenant_id="tenant_alpha") == []
