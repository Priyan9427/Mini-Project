"""Seed deterministic or real fixtures for the opt-in Playwright E2E suite.

Synthetic mode (default) builds an isolated data root containing the tracked
official NOAA land-sea mask and ten deterministic synthetic OISST days, then
initializes a fresh research database. No untracked developer files are read.

Real mode is opt-in via ``OCEANX_E2E_REAL_FIXTURES=1``. It copies the untracked
production research database, multisource catalog/records, and artifact tree into
``scratch/`` using read-only SQLite access, and leaves the genuine multi-year NOAA
cache in ``data/cache`` untouched.
"""

from __future__ import annotations

import argparse
import contextlib
import shutil
import sqlite3
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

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


def _reset_path(path: Path) -> None:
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("synthetic", "real"), required=True)
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--db-path", type=Path, required=True)
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--sources-dir", type=Path, required=True)
    args = parser.parse_args()

    repo_root = args.repo_root.resolve()
    data_dir = args.data_dir.resolve()
    db_path = args.db_path.resolve()
    artifact_dir = args.artifact_dir.resolve()
    sources_dir = args.sources_dir.resolve()

    db_path.parent.mkdir(parents=True, exist_ok=True)
    _reset_sqlite(db_path)
    _reset_path(artifact_dir)
    _reset_path(sources_dir)

    if args.mode == "synthetic":
        _reset_path(data_dir)
        seed_synthetic(repo_root, data_dir, db_path, artifact_dir, sources_dir)
    else:
        seed_real(repo_root, db_path, artifact_dir, sources_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
