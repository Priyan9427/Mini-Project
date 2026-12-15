"""Seed deterministic or real fixtures for the opt-in Playwright E2E suite.

Synthetic mode (default) builds an isolated data root containing the tracked
official NOAA land-sea mask and ten deterministic synthetic OISST days, then
initializes a fresh research database. No untracked developer files are read.

Real mode is opt-in via ``OCEANX_E2E_REAL_FIXTURES=1``. It copies the untracked
production research database, multisource catalog/records, and artifact tree into
the run-specific temporary directory using read-only SQLite access, and leaves
the genuine multi-year NOAA cache in ``data/cache`` untouched.

Safety contract
---------------
Every writable target (database, artifact root, sources root, and the synthetic
data root) must live inside ``--run-root``, which must be outside the repository.
The run root carries an ownership marker containing ``--run-id``; a non-empty
directory without a matching marker is never reset. Fixed ``scratch/e2e_pw*``
fixtures, the release database, backups, and ``frontend/test-results`` are
therefore unreachable from this script.
"""

from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Iterable, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

RUN_MARKER_NAME = ".oceanx-e2e-run.json"
RUN_MARKER_PURPOSE = "oceanx-playwright-e2e"
SYNTHETIC_DATES = tuple(f"2021-01-{day:02d}" for day in range(1, 11))
REAL_EXPERIMENT_ID = "exp_noaa_oisst_20210101_20251231"
REAL_COPIED_TABLES = (
    "experiments",
    "representations",
    "comparisons",
    "provenance_records",
    "lifecycle_events",
    "result_artifacts",
    "validation_diagnostics",
    "replay_verifications",
)


def _resolved(path: Path) -> Path:
    return Path(path).expanduser().resolve(strict=False)


def _is_relative_to(path: Path, base: Path) -> bool:
    try:
        Path(path).relative_to(base)
        return True
    except ValueError:
        return False


def _is_reparse(path: Path) -> bool:
    isjunction = getattr(os.path, "isjunction", lambda _p: False)
    return path.is_symlink() or bool(isjunction(path))


def _prepare_run_root(repo_root: Path, run_root: Path, run_id: str) -> Path:
    """Validate and mark a run-specific directory before any destructive reset.

    The marker makes reset permission explicit: a non-empty directory without a
    matching marker is never touched. Run directories inside the repository are
    rejected so fixed ``scratch/`` fixtures and release data cannot be reset.
    """
    repo = _resolved(repo_root)
    root = _resolved(run_root)
    if not run_id.strip():
        raise SystemExit("A non-empty --run-id is required for fixture isolation.")
    if root == Path(root.anchor):
        raise SystemExit(f"Refusing to use a filesystem root as the E2E run root: '{root}'.")
    if _is_relative_to(root, repo) or _is_relative_to(repo, root):
        raise SystemExit(
            f"E2E run root '{root}' must be outside the repository '{repo}'; "
            "the release database, backups, scratch fixtures and test-results are protected."
        )
    if root.exists() and not root.is_dir():
        raise SystemExit(f"E2E run root '{root}' exists and is not a directory.")
    if _is_reparse(root):
        raise SystemExit(f"E2E run root '{root}' is a symlink or reparse point; refusing.")

    marker = root / RUN_MARKER_NAME
    if root.exists():
        if marker.exists():
            try:
                payload = json.loads(marker.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise SystemExit(f"Unreadable E2E ownership marker '{marker}': {exc}") from exc
            if not isinstance(payload, dict) or payload.get("purpose") != RUN_MARKER_PURPOSE:
                raise SystemExit(f"Refusing to reset '{root}': unrecognized ownership marker.")
            if payload.get("run_id") != run_id:
                raise SystemExit(
                    f"Refusing to reset '{root}': it belongs to run "
                    f"'{payload.get('run_id')}', not '{run_id}'."
                )
        elif any(root.iterdir()):
            raise SystemExit(
                f"Refusing to reset non-empty directory '{root}': no E2E ownership marker."
            )
    root.mkdir(parents=True, exist_ok=True)
    temporary = marker.with_name(marker.name + f".{os.getpid()}.partial")
    temporary.write_text(
        json.dumps(
            {
                "purpose": RUN_MARKER_PURPOSE,
                "run_id": run_id,
                "created_at_utc": datetime.now(timezone.utc).isoformat(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    os.replace(temporary, marker)
    return root


def _guard_target(
    target: Path,
    run_root: Path,
    label: str,
    protected_roots: Iterable[Path],
) -> None:
    resolved = _resolved(target)
    if resolved == run_root or not _is_relative_to(resolved, run_root):
        raise SystemExit(
            f"{label} '{target}' must be a child of the isolated E2E run root '{run_root}'."
        )
    for protected in protected_roots:
        if resolved == protected or _is_relative_to(resolved, protected):
            raise SystemExit(
                f"{label} '{target}' targets protected repository path '{protected}'."
            )
    if _is_reparse(Path(target)) or _is_reparse(Path(target).parent):
        raise SystemExit(f"{label} '{target}' is a symlink or reparse point; refusing.")


def _reset_path(path: Path) -> None:
    if _is_reparse(path):
        raise SystemExit(f"Refusing to reset symlink or reparse point '{path}'.")
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def _reset_sqlite(path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(path) + suffix)
        if candidate.exists():
            candidate.unlink()


def _copy_sqlite_read_only(src: Path, dst: Path) -> None:
    _reset_sqlite(dst)
    src_uri = src.resolve().as_uri() + "?mode=ro&immutable=1"
    with contextlib.closing(sqlite3.connect(src_uri, uri=True)) as src_conn, contextlib.closing(
        sqlite3.connect(str(dst))
    ) as dst_conn:
        src_conn.backup(dst_conn)


def seed_synthetic(
    repo_root: Path,
    data_dir: Path,
    db_path: Path,
    artifact_dir: Path,
    sources_dir: Path,
) -> None:
    from oceanx.oceanx_engine.config.settings import settings
    from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
    from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask
    from tests.fixtures.synthetic_datasets import populate_synthetic_oisst_cache

    for subdir in ("cache", "ancillary", "sources", "raw_sample"):
        (data_dir / subdir).mkdir(parents=True, exist_ok=True)
    sources_dir.mkdir(parents=True, exist_ok=True)

    tracked_mask = repo_root / "data" / "ancillary" / "lsmask.oisst.nc"
    if not tracked_mask.is_file():
        raise SystemExit(
            f"Tracked official NOAA mask is missing at {tracked_mask}. "
            "A fresh clone should contain data/ancillary/lsmask.oisst.nc."
        )

    mask_path = data_dir / "ancillary" / "lsmask.oisst.nc"
    shutil.copy2(tracked_mask, mask_path)
    mask = load_official_noaa_land_sea_mask(mask_path=mask_path, bbox=settings.bbox)
    populate_synthetic_oisst_cache(data_dir / "cache", SYNTHETIC_DATES, mask=mask)
    ExperimentDatabase(db_path=db_path, artifact_dir=artifact_dir)
    print(f"Seeded synthetic E2E fixtures under {data_dir} ({len(SYNTHETIC_DATES)} days).")


def _copy_experiment_rows(src_db: Path, dst_db: Path) -> None:
    src_uri = src_db.resolve().as_uri() + "?mode=ro&immutable=1"
    with contextlib.closing(sqlite3.connect(src_uri, uri=True)) as src_conn, contextlib.closing(
        sqlite3.connect(str(dst_db))
    ) as dst_conn:
        found = src_conn.execute(
            "SELECT COUNT(*) FROM experiments WHERE experiment_id = ?",
            (REAL_EXPERIMENT_ID,),
        ).fetchone()[0]
        if not found:
            raise SystemExit(
                f"Production research database {src_db} does not contain {REAL_EXPERIMENT_ID}. "
                "Real-fixture E2E requires the published production study database."
            )
        for table in REAL_COPIED_TABLES:
            dst_cols = [row[1] for row in dst_conn.execute(f"PRAGMA table_info({table})").fetchall()]
            src_cols = [row[1] for row in src_conn.execute(f"PRAGMA table_info({table})").fetchall()]
            common = [column for column in dst_cols if column in src_cols]
            if not common:
                continue
            columns = ",".join(common)
            placeholders = ",".join(["?"] * len(common))
            rows = src_conn.execute(
                f"SELECT {columns} FROM {table} WHERE experiment_id = ?",
                (REAL_EXPERIMENT_ID,),
            ).fetchall()
            if rows:
                dst_conn.executemany(
                    f"INSERT OR REPLACE INTO {table} ({columns}) VALUES ({placeholders})",
                    rows,
                )
        dst_conn.commit()


def seed_real(
    repo_root: Path,
    db_path: Path,
    artifact_dir: Path,
    sources_dir: Path,
) -> None:
    from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase

    src_experiment_db = repo_root / "data" / "oceanx_experiments.db"
    src_sources_db = repo_root / "data" / "sources" / "multisource_catalog.db"
    missing = [str(path) for path in (src_experiment_db, src_sources_db) if not path.is_file()]
    if missing:
        raise SystemExit(
            "OCEANX_E2E_REAL_FIXTURES=1 requires untracked real fixtures that are not "
            "published in the repository: " + ", ".join(missing) + ". See frontend/e2e/README.md."
        )

    ExperimentDatabase(db_path=db_path, artifact_dir=artifact_dir)
    _copy_experiment_rows(src_experiment_db, db_path)

    src_artifacts = (
        repo_root / "data" / "artifacts" / "tenant_alpha" / REAL_EXPERIMENT_ID
    )
    if src_artifacts.is_dir():
        shutil.copytree(
            src_artifacts,
            artifact_dir / "tenant_alpha" / REAL_EXPERIMENT_ID,
            dirs_exist_ok=True,
        )

    sources_dir.mkdir(parents=True, exist_ok=True)
    _copy_sqlite_read_only(src_sources_db, sources_dir / "multisource_catalog.db")
    src_records = repo_root / "data" / "sources" / "records"
    dst_records = sources_dir / "records"
    if src_records.is_dir():
        shutil.copytree(src_records, dst_records, dirs_exist_ok=True)
        with contextlib.closing(
            sqlite3.connect(str(sources_dir / "multisource_catalog.db"))
        ) as conn:
            rows = conn.execute(
                "SELECT tenant_id, source_dataset_id, observation_file FROM source_datasets"
            ).fetchall()
            for tenant_id, dataset_id, observation_file in rows:
                relocated = (dst_records / tenant_id / Path(observation_file).name).resolve()
                if relocated.exists():
                    conn.execute(
                        "UPDATE source_datasets SET observation_file = ? "
                        "WHERE tenant_id = ? AND source_dataset_id = ?",
                        (str(relocated), tenant_id, dataset_id),
                    )
            conn.commit()
    print(f"Seeded real E2E fixtures into {db_path.parent} from untracked repository data.")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("synthetic", "real"), required=True)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--db-path", type=Path, required=True)
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--sources-dir", type=Path, required=True)
    args = parser.parse_args(argv)

    repo_root = _resolved(args.repo_root)
    data_dir = _resolved(args.data_dir)
    db_path = _resolved(args.db_path)
    artifact_dir = _resolved(args.artifact_dir)
    sources_dir = _resolved(args.sources_dir)

    run_root = _prepare_run_root(repo_root, args.run_root, args.run_id)
    protected_roots = (
        repo_root / "data",
        repo_root / "scratch",
        repo_root / "frontend" / "test-results",
    )
    _guard_target(db_path, run_root, "Database path", protected_roots)
    _guard_target(artifact_dir, run_root, "Artifact directory", protected_roots)
    _guard_target(sources_dir, run_root, "Sources directory", protected_roots)
    if args.mode == "synthetic":
        _guard_target(data_dir, run_root, "Synthetic data directory", protected_roots)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    _reset_sqlite(db_path)
    _reset_path(artifact_dir)
    _reset_path(sources_dir)

    if args.mode == "synthetic":
        _reset_path(data_dir)
        seed_synthetic(repo_root, data_dir, db_path, artifact_dir, sources_dir)
    else:
        seed_real(repo_root, db_path, artifact_dir, sources_dir)
    print(f"E2E run root: {run_root} (run_id={args.run_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
