#!/usr/bin/env python3
"""Detect, and optionally restore, artifact metadata lost to the artifact-id collision.

Before the fix in ``ExperimentRunner._save_artifact``, artifact ids omitted the
experiment id (``art_{rep_id}_{type}_{sha8}``) and ``result_artifacts`` was
written with ``INSERT OR REPLACE``. When two experiments produced byte-identical
artifacts, the later experiment's row replaced the earlier one. The earlier
experiment's file stayed on disk, but its metadata row disappeared, so the
artifact vanished from listings and downloads.

This tool scans ``<artifact_root>/<tenant>/<experiment_id>/`` for runner-produced
files that no metadata row references and reports them. By default it is
**read-only**. With ``--apply`` it re-registers each orphan through
``ExperimentDatabase.save_artifact_metadata``, which enforces the tenant
directory, symlink, and traversal checks, under a new experiment-scoped id. The
SHA-256 is recomputed from the file. Files are never modified, moved, or deleted.

Back up the database before using ``--apply`` (``oceanx-migrate`` takes durable
backups, or copy the ``.db`` file while the service is stopped).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import sys
from typing import Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.orchestration.contracts import ArtifactMetadata  # noqa: E402
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase  # noqa: E402
from oceanx.oceanx_engine.orchestration.provenance import compute_file_sha256  # noqa: E402

# Filename patterns written by ExperimentRunner._save_artifact.
_PATTERNS = (
    (re.compile(r"^(?P<rep>REP_[A-Za-z0-9_]+?)_dataset\.nc$"), "netcdf_dataset"),
    (re.compile(r"^(?P<rep>REP_[A-Za-z0-9_]+?)_regional_timeseries\.json$"), "regional_timeseries_json"),
    (re.compile(r"^(?P<rep>REP_[A-Za-z0-9_]+?)_parameter_maps\.nc$"), "parameter_maps_nc"),
)


def classify(filename: str) -> Optional[Dict[str, str]]:
    for pattern, artifact_type in _PATTERNS:
        m = pattern.match(filename)
        if m:
            return {"associated_id": m.group("rep"), "artifact_type": artifact_type}
    return None


_ABORTED_STATES = ("FAILED", "CANCELLED")


def _referenced_path(stored: str, artifact_root: Path) -> str:
    """Resolve a stored artifact reference (canonical relative or legacy absolute)."""
    normalized = str(stored or "").replace("\\", "/")
    lowered = normalized.lower()
    base = artifact_root.resolve().as_posix().rstrip("/") + "/"
    if lowered.startswith(base.lower()):
        tail = normalized[len(base):]
    else:
        marker = "/data/artifacts/"
        index = lowered.rfind(marker)
        tail = normalized[index + len(marker):] if index != -1 else normalized
    return str((artifact_root / tail).resolve()).lower()


def scan(db_path: Path, artifact_root: Path) -> Dict[str, List[Dict[str, str]]]:
    """Classify unreferenced runner artifacts. Opens the database read-only.

    Returns three buckets:

    - ``collision_victims``: no metadata row references the file, and the legacy
      id ``art_{rep}_{type}_{sha8}`` is owned by a *different* experiment. That
      is positive evidence the row was overwritten. Only these are restorable.
    - ``aborted_unregistered``: the experiment is FAILED/CANCELLED. Persistence
      deliberately refuses late writes for aborted runs, so these were never
      registered. They are not collision losses.
    - ``unexplained``: unreferenced, but with no collision evidence. Reported
      only; never touched.
    """
    con = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        experiments = {
            row[0]: (row[1], row[2])
            for row in con.execute("SELECT experiment_id, tenant_id, status FROM experiments;")
        }
        referenced = {
            _referenced_path(row[0], artifact_root)
            for row in con.execute("SELECT file_path FROM result_artifacts;")
        }
        legacy_owner = {
            row[0]: row[1] for row in con.execute("SELECT artifact_id, experiment_id FROM result_artifacts;")
        }
    finally:
        con.close()

    buckets: Dict[str, List[Dict[str, str]]] = {
        "collision_victims": [],
        "aborted_unregistered": [],
        "unexplained": [],
    }
    if not artifact_root.is_dir():
        return buckets
    for tenant_dir in sorted(p for p in artifact_root.iterdir() if p.is_dir() and not p.is_symlink()):
        for exp_dir in sorted(p for p in tenant_dir.iterdir() if p.is_dir() and not p.is_symlink()):
            owner = experiments.get(exp_dir.name)
            if owner is None or owner[0] != tenant_dir.name:
                continue  # unknown experiment or tenant mismatch: never guess ownership
            for f in sorted(exp_dir.iterdir()):
                if not f.is_file() or f.is_symlink():
                    continue
                kind = classify(f.name)
                if kind is None or str(f.resolve()).lower() in referenced:
                    continue
                entry = {
                    "tenant_id": tenant_dir.name,
                    "experiment_id": exp_dir.name,
                    "file_path": str(f.resolve()),
                    **kind,
                }
                if owner[1] in _ABORTED_STATES:
                    buckets["aborted_unregistered"].append(entry)
                    continue
                legacy_id = f"art_{kind['associated_id']}_{kind['artifact_type']}_{compute_file_sha256(str(f))[:8]}"
                holder = legacy_owner.get(legacy_id)
                if holder is not None and holder != exp_dir.name:
                    buckets["collision_victims"].append({**entry, "overwritten_by": holder})
                else:
                    buckets["unexplained"].append(entry)
    return buckets


def find_orphans(db_path: Path, artifact_root: Path) -> List[Dict[str, str]]:
    """Restorable orphans: artifacts whose metadata row was overwritten by a collision."""
    return scan(db_path, artifact_root)["collision_victims"]


def restore(db: ExperimentDatabase, orphan: Dict[str, str]) -> ArtifactMetadata:
    path = Path(orphan["file_path"])
    sha = compute_file_sha256(str(path))
    meta = ArtifactMetadata(
        artifact_id=f"art_{orphan['experiment_id']}_{orphan['associated_id']}_{orphan['artifact_type']}_{sha[:8]}",
        experiment_id=orphan["experiment_id"],
        associated_id=orphan["associated_id"],
        artifact_type=orphan["artifact_type"],
        file_path=str(path),
        file_size_bytes=path.stat().st_size,
        sha256_checksum=sha,
        created_at_utc=datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat(),
    )
    db.save_artifact_metadata(meta)
    return meta


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db-path", type=Path, required=True)
    ap.add_argument("--artifact-dir", type=Path, required=True)
    ap.add_argument("--apply", action="store_true", help="Re-register orphans (default: report only).")
    ap.add_argument("--json", action="store_true", help="Emit a JSON report.")
    args = ap.parse_args(argv)

    buckets = scan(args.db_path, args.artifact_dir)
    orphans = buckets["collision_victims"]
    by_type: Dict[str, int] = {}
    for o in orphans:
        by_type[o["artifact_type"]] = by_type.get(o["artifact_type"], 0) + 1
    report = {
        "db_path": str(args.db_path),
        "artifact_dir": str(args.artifact_dir),
        "orphan_count": len(orphans),
        "orphans_by_type": by_type,
        "affected_experiments": len({o["experiment_id"] for o in orphans}),
        "aborted_unregistered": len(buckets["aborted_unregistered"]),
        "unexplained": len(buckets["unexplained"]),
        "mode": "apply" if args.apply else "dry-run",
        "restored": 0,
    }
    if args.apply and orphans:
        db = ExperimentDatabase(db_path=args.db_path, artifact_dir=args.artifact_dir)
        for o in orphans:
            restore(db, o)
        remaining = find_orphans(args.db_path, args.artifact_dir)
        report["restored"] = len(orphans) - len(remaining)
        report["remaining_orphans"] = len(remaining)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for k, v in report.items():
            print(f"{k:22s} {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
