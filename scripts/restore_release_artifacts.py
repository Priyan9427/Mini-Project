"""Restore verified release artifacts into the canonical repository artifact root.

This script reconciles every ``result_artifacts`` row in a read-only SQLite
database against one or more recovery sources (the original checkout artifact
tree and/or the Phase 5B artifact backup) and copies only files whose size and
SHA-256 match the database record into ``<artifact_dir>/<tenant>/<experiment>/``.

Properties
----------
* Read-only on the database and every recovery source.
* Idempotent and resumable: an already-present destination with the expected
  checksum is left untouched.
* Never overwrites a conflicting destination file; conflicts are reported.
* Copies through a uniquely named temporary file in the destination directory,
  verifies the checksum, then atomically replaces the final path.
* Writes a per-artifact JSON manifest recording the source and outcome.
* Exits non-zero unless every database reference is verified in the active
  root after the run.

Usage
-----
    python scripts/restore_release_artifacts.py --dry-run
    python scripts/restore_release_artifacts.py --apply
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = REPO_ROOT / "data" / "oceanx_experiments.db"
DEFAULT_ARTIFACT_DIR = REPO_ROOT / "data" / "artifacts"
DEFAULT_SOURCES = (
    Path(r"C:\Users\admin\Desktop\Mini-Project\data\artifacts"),
    REPO_ROOT / "data" / "backups" / "phase5b_20261214T054757Z" / "artifacts_backup",
)
DEFAULT_LEGACY_PREFIX = r"C:\Users\admin\Desktop\Mini-Project\data\artifacts"
DEFAULT_MANIFEST = REPO_ROOT / "docs" / "validation" / "artifact-reconciliation-manifest.json"
MIN_FREE_HEADROOM_BYTES = 512 * 1024 * 1024


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def is_reparse_or_symlink(path: Path) -> bool:
    """Return True when any existing component is a symlink or reparse point."""
    isjunction_fn = getattr(os.path, "isjunction", lambda _p: False)
    current = Path(path)
    while True:
        if current.exists() or os.path.islink(current):
            if os.path.islink(current) or isjunction_fn(current):
                return True
        parent = current.parent
        if parent == current:
            return False
        current = parent


def relative_from_stored(stored: str, legacy_prefix: str) -> Optional[Path]:
    """Map a stored path to the root-relative artifact path.

    Absolute legacy paths are mapped by exact prefix first. A deterministic
    ``data/artifacts`` segment fallback handles other checkout roots without
    accepting any absolute path that does not contain that canonical segment.
    """
    normalized = stored.replace("/", "\\")
    prefix = legacy_prefix.rstrip("\\") + "\\"
    if normalized.lower().startswith(prefix.lower()):
        return Path(normalized[len(prefix):])
    marker = "\\data\\artifacts\\"
    lowered = normalized.lower()
    index = lowered.rfind(marker)
    if index == -1:
        return None
    tail = normalized[index + len(marker):]
    if not tail:
        return None
    return Path(tail)


def verified_source(
    relative: Path,
    sources: Sequence[Path],
    expected_sha: str,
    expected_size: int,
) -> Tuple[Optional[Path], List[str]]:
    """Return the first checksum-verified source path and per-source notes."""
    notes: List[str] = []
    for source_root in sources:
        candidate = source_root / relative
        if not candidate.is_file():
            notes.append(f"{source_root}: missing")
            continue
        if is_reparse_or_symlink(candidate):
            notes.append(f"{source_root}: reparse/symlink rejected")
            continue
        actual_size = candidate.stat().st_size
        if actual_size != expected_size:
            notes.append(f"{source_root}: size {actual_size} != {expected_size}")
            continue
        actual_sha = sha256_file(candidate)
        if actual_sha != expected_sha:
            notes.append(f"{source_root}: sha256 {actual_sha} != {expected_sha}")
            continue
        return candidate, notes
    return None, notes


def load_rows(db_path: Path) -> List[sqlite3.Row]:
    uri = db_path.resolve().as_uri() + "?mode=ro&immutable=1"
    with sqlite3.connect(uri, uri=True) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute(
            "SELECT artifact_id, experiment_id, associated_id, artifact_type, file_path, "
            "file_size_bytes, sha256_checksum FROM result_artifacts "
            "ORDER BY experiment_id, artifact_id"
        ).fetchall()


def load_tenants(db_path: Path) -> Dict[str, str]:
    uri = db_path.resolve().as_uri() + "?mode=ro&immutable=1"
    with sqlite3.connect(uri, uri=True) as conn:
        return {row[0]: row[1] for row in conn.execute("SELECT experiment_id, tenant_id FROM experiments")}


def write_manifest(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{uuid.uuid4().hex}.partial")
    temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB)
    parser.add_argument("--artifact-dir", type=Path, default=DEFAULT_ARTIFACT_DIR)
    parser.add_argument(
        "--source-root",
        type=Path,
        action="append",
        default=None,
        help="Recovery source root; repeat to define fallback order (default: original checkout, then Phase 5B backup).",
    )
    parser.add_argument("--legacy-prefix", default=DEFAULT_LEGACY_PREFIX)
    parser.add_argument("--manifest-out", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--apply", action="store_true", help="Perform copies; without this flag the run is a dry run.")
    parser.add_argument("--json", action="store_true", help="Emit the summary as JSON.")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    db_path = args.db_path.resolve()
    artifact_dir = args.artifact_dir.resolve()
    sources = tuple(root.resolve() for root in (args.source_root or DEFAULT_SOURCES))
    if not db_path.is_file():
        print(f"Database not found: {db_path}", file=sys.stderr)
        return 2
    missing_sources = [str(root) for root in sources if not root.is_dir()]
    if missing_sources:
        print(f"Recovery source(s) missing: {', '.join(missing_sources)}", file=sys.stderr)
        return 2

    rows = load_rows(db_path)
    tenants = load_tenants(db_path)
    counts: Counter[str] = Counter()
    outcomes: List[Dict[str, object]] = []
    pending_bytes = 0

    for row in rows:
        stored = row["file_path"]
        expected_sha = (row["sha256_checksum"] or "").strip().lower()
        expected_size = int(row["file_size_bytes"] or 0)
        relative = relative_from_stored(stored, args.legacy_prefix)
        record: Dict[str, object] = {
            "artifact_id": row["artifact_id"],
            "experiment_id": row["experiment_id"],
            "tenant_id": tenants.get(row["experiment_id"]),
            "associated_id": row["associated_id"],
            "artifact_type": row["artifact_type"],
            "stored_path": stored,
            "relative_path": None,
            "expected_size": expected_size,
            "expected_sha256": expected_sha,
            "source": None,
            "outcome": None,
            "notes": [],
        }
        if not expected_sha or relative is None:
            record["outcome"] = "invalid_reference"
            record["notes"].append("missing checksum or unrecognized stored path")
            counts["invalid_reference"] += 1
            outcomes.append(record)
            continue

        tenant = tenants.get(row["experiment_id"])
        parts = relative.parts
        if tenant is None or len(parts) != 3 or parts[0] != tenant or parts[1] != row["experiment_id"]:
            record["outcome"] = "identity_mismatch"
            record["notes"].append(
                f"path parts {parts!r} do not match tenant/experiment {tenant!r}/{row['experiment_id']!r}"
            )
            counts["identity_mismatch"] += 1
            outcomes.append(record)
            continue

        record["relative_path"] = relative.as_posix()
        destination = artifact_dir / relative
        if not destination.resolve().is_relative_to(artifact_dir):
            record["outcome"] = "containment_rejected"
            counts["containment_rejected"] += 1
            outcomes.append(record)
            continue
        if is_reparse_or_symlink(destination.parent):
            record["outcome"] = "containment_rejected"
            record["notes"].append("destination parent contains a reparse point or symlink")
            counts["containment_rejected"] += 1
            outcomes.append(record)
            continue

        if destination.is_file():
            actual_size = destination.stat().st_size
            actual_sha = sha256_file(destination) if actual_size == expected_size else None
            if actual_size == expected_size and actual_sha == expected_sha:
                record["outcome"] = "verified_present"
                counts["verified_present"] += 1
                outcomes.append(record)
                continue
            record["outcome"] = "conflict"
            record["notes"].append(
                f"destination exists with size {actual_size} and sha256 {actual_sha}; refusing to overwrite"
            )
            counts["conflict"] += 1
            outcomes.append(record)
            continue

        source, notes = verified_source(relative, sources, expected_sha, expected_size)
        record["notes"].extend(notes)
        if source is None:
            record["outcome"] = "missing"
            counts["missing"] += 1
            outcomes.append(record)
            continue
        record["source"] = str(source)
        pending_bytes += expected_size
        if not args.apply:
            record["outcome"] = "would_restore"
            counts["would_restore"] += 1
            outcomes.append(record)
            continue

        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + f".{uuid.uuid4().hex}.partial")
        try:
            shutil.copy2(source, temporary)
            if temporary.stat().st_size != expected_size:
                raise OSError("copied size does not match the database record")
            copied_sha = sha256_file(temporary)
            if copied_sha != expected_sha:
                raise OSError("copied SHA-256 does not match the database record")
            if destination.exists():
                if destination.is_file() and sha256_file(destination) == expected_sha:
                    temporary.unlink()
                    record["outcome"] = "verified_present"
                    counts["verified_present"] += 1
                    outcomes.append(record)
                    continue
                raise OSError("destination appeared during copy and does not match")
            os.replace(temporary, destination)
            record["outcome"] = "restored"
            counts["restored"] += 1
        except OSError as exc:
            record["outcome"] = "failed"
            record["notes"].append(str(exc))
            counts["failed"] += 1
            if temporary.exists():
                try:
                    temporary.unlink()
                except OSError:
                    pass
        outcomes.append(record)

    verified_total = counts["restored"] + counts["verified_present"]
    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "apply" if args.apply else "dry_run",
        "db_path": str(db_path),
        "artifact_dir": str(artifact_dir),
        "sources": [str(source) for source in sources],
        "database_rows": len(rows),
        "expected_total_bytes": sum(int(row["file_size_bytes"] or 0) for row in rows),
        "pending_copy_bytes": pending_bytes,
        "outcome_counts": dict(sorted(counts.items())),
        "verified_in_active_root": verified_total,
        "database_rows_verified": verified_total == len(rows),
        "outcomes": outcomes,
    }
    write_manifest(args.manifest_out.resolve(), summary)

    if args.json:
        printable = {key: value for key, value in summary.items() if key != "outcomes"}
        print(json.dumps(printable, indent=2))
    else:
        print(f"Mode:            {summary['mode']}")
        print(f"Database rows:   {len(rows)}")
        print(f"Active root:     {artifact_dir}")
        print(f"Outcomes:        {dict(sorted(counts.items()))}")
        print(f"Verified in root:{verified_total}/{len(rows)}")
        print(f"Manifest:        {args.manifest_out.resolve()}")
    return 0 if verified_total == len(rows) else 3


if __name__ == "__main__":
    raise SystemExit(main())
