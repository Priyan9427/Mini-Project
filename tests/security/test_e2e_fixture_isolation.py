"""Regression tests for run-isolated Playwright fixture seeding.

These tests prove the fixture seeder can only reset directories that live inside
a marked, run-specific temporary directory. Fixed ``scratch/e2e_pw*`` fixtures,
the release database, backups, and ``frontend/test-results`` are unreachable.

Every fixture is created under ``tmp_path``; no repository data is touched.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import seed_e2e_fixtures as seed


def _layout(tmp_path: Path) -> tuple[Path, Path, Path]:
    repo = tmp_path / "repo"
    (repo / "data" / "backups").mkdir(parents=True)
    (repo / "scratch" / "e2e_pw_artifacts").mkdir(parents=True)
    (repo / "frontend" / "test-results").mkdir(parents=True)
    run_root = tmp_path / "run"
    return repo, run_root, run_root / "e2e_pw_artifacts"


def _seed_args(repo: Path, run_root: Path, run_id: str = "run-1") -> list[str]:
    return [
        "--mode",
        "synthetic",
        "--repo-root",
        str(repo),
        "--run-root",
        str(run_root),
        "--run-id",
        run_id,
        "--data-dir",
        str(run_root / "e2e_pw_data"),
        "--db-path",
        str(run_root / "e2e_pw.db"),
        "--artifact-dir",
        str(run_root / "e2e_pw_artifacts"),
        "--sources-dir",
        str(run_root / "e2e_pw_sources"),
    ]


def test_nonempty_unowned_run_directory_is_refused(tmp_path: Path):
    repo, run_root, _artifact = _layout(tmp_path)
    run_root.mkdir()
    sentinel = run_root / "keep.txt"
    sentinel.write_text("do not delete", encoding="utf-8")

    with pytest.raises(SystemExit, match="no E2E ownership marker"):
        seed._prepare_run_root(repo, run_root, "run-1")

    assert sentinel.read_text(encoding="utf-8") == "do not delete"
    assert not (run_root / seed.RUN_MARKER_NAME).exists()


def test_marker_from_another_run_is_refused(tmp_path: Path):
    repo, run_root, _artifact = _layout(tmp_path)
    run_root.mkdir()
    (run_root / seed.RUN_MARKER_NAME).write_text(
        json.dumps(
            {
                "purpose": seed.RUN_MARKER_PURPOSE,
                "run_id": "different-run",
                "created_at_utc": "2026-01-01T00:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    sentinel = run_root / "keep.txt"
    sentinel.write_text("do not delete", encoding="utf-8")

    with pytest.raises(SystemExit, match="belongs to run"):
        seed._prepare_run_root(repo, run_root, "run-1")

    assert sentinel.exists()


def test_run_root_inside_repository_is_refused(tmp_path: Path):
    repo, _run_root, _artifact = _layout(tmp_path)
    inside = repo / "scratch" / "e2e_run_inside_repo"

    with pytest.raises(SystemExit, match="outside the repository"):
        seed._prepare_run_root(repo, inside, "run-1")

    assert not inside.exists()


@pytest.mark.parametrize(
    "target_factory",
    [
        lambda repo, run: repo / "data" / "oceanx_experiments.db",
        lambda repo, run: repo / "data" / "backups" / "release.db",
        lambda repo, run: repo / "scratch" / "e2e_pw_artifacts",
        lambda repo, run: repo / "frontend" / "test-results" / ".last-run.json",
        lambda repo, run: run.parent / "outside-run",
    ],
)
def test_protected_or_outside_targets_are_refused(tmp_path: Path, target_factory):
    repo, run_root, _artifact = _layout(tmp_path)
    run_root = seed._prepare_run_root(repo, run_root, "run-1")
    protected = (
        repo / "data",
        repo / "scratch",
        repo / "frontend" / "test-results",
    )

    with pytest.raises(SystemExit, match="must be a child|targets protected"):
        seed._guard_target(target_factory(repo, run_root), run_root, "Target", protected)


def test_run_owned_targets_are_accepted(tmp_path: Path):
    repo, run_root, artifact = _layout(tmp_path)
    run_root = seed._prepare_run_root(repo, run_root, "run-1")
    protected = (
        repo / "data",
        repo / "scratch",
        repo / "frontend" / "test-results",
    )

    seed._guard_target(artifact, run_root, "Artifact directory", protected)
    seed._guard_target(run_root / "e2e_pw.db", run_root, "Database path", protected)


def test_cli_refuses_fixed_scratch_target_without_touching_it(tmp_path: Path):
    repo, run_root, _artifact = _layout(tmp_path)
    fixed_scratch = repo / "scratch" / "e2e_pw_artifacts"
    sentinel = fixed_scratch / "keep.txt"
    sentinel.write_text("existing developer fixture", encoding="utf-8")
    args = _seed_args(repo, run_root)
    args[args.index("--artifact-dir") + 1] = str(fixed_scratch)

    with pytest.raises(SystemExit, match="must be a child|targets protected"):
        seed.main(args)

    assert sentinel.read_text(encoding="utf-8") == "existing developer fixture"
    assert not (run_root / "e2e_pw.db").exists()


def test_cli_resets_only_run_owned_fixtures_and_preserves_repository_sentinels(
    tmp_path: Path, monkeypatch
):
    repo, run_root, artifact = _layout(tmp_path)
    release_db = repo / "data" / "oceanx_experiments.db"
    release_db.write_bytes(b"release-db-sentinel")
    last_run = repo / "frontend" / "test-results" / ".last-run.json"
    last_run.write_text('{"status":"passed"}', encoding="utf-8")
    fixed_scratch = repo / "scratch" / "e2e_pw_artifacts"
    fixed_sentinel = fixed_scratch / "keep.txt"
    fixed_sentinel.write_text("existing developer fixture", encoding="utf-8")

    run_root = seed._prepare_run_root(repo, run_root, "run-1")
    for path, payload in (
        (run_root / "e2e_pw.db", b"stale-db"),
        (run_root / "e2e_pw_artifacts" / "stale.bin", b"stale-artifact"),
        (run_root / "e2e_pw_sources" / "stale.db", b"stale-sources"),
        (run_root / "e2e_pw_data" / "stale.nc", b"stale-data"),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)

    seeded: list[Path] = []

    def _fake_seed_synthetic(repo_root, data_dir, db_path, artifact_dir, sources_dir):
        seeded.append(data_dir)
        assert repo_root == repo.resolve()
        for directory in (data_dir, artifact_dir, sources_dir):
            directory.mkdir(parents=True, exist_ok=True)
        assert db_path.parent.is_dir()

    monkeypatch.setattr(seed, "seed_synthetic", _fake_seed_synthetic)
    assert seed.main(_seed_args(repo, run_root, "run-1")) == 0

    assert seeded == [(run_root / "e2e_pw_data").resolve()]
    assert not (run_root / "e2e_pw_artifacts" / "stale.bin").exists()
    assert not (run_root / "e2e_pw_sources" / "stale.db").exists()
    assert not (run_root / "e2e_pw_data" / "stale.nc").exists()
    assert (run_root / seed.RUN_MARKER_NAME).is_file()
    assert release_db.read_bytes() == b"release-db-sentinel"
    assert last_run.read_text(encoding="utf-8") == '{"status":"passed"}'
    assert fixed_sentinel.read_text(encoding="utf-8") == "existing developer fixture"
