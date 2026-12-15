"""Rebase verified legacy absolute artifact paths to portable canonical references.

This is a release operation and is intentionally conservative:

* it is a dry run unless ``--apply`` is supplied;
* every destination file must exist inside the configured tenant/experiment
  scope with the recorded size and SHA-256 before any row is changed;
* all rows must verify unless ``--allow-partial`` is explicitly set;
* before writing, it creates and verifies a durable database backup;
* only ``result_artifacts.file_path`` is updated, in one transaction, with a
  row-count and integrity check afterwards.

Run it against a disposable database copy first. Writing the repository release
database additionally requires ``--allow-release-db``.

Rollback procedure: stop the API, restore the verified pre-rebase backup printed
in the report over the database path (move the current file aside first), remove
stale ``-wal``/``-shm`` files, then start the API and run the artifact inventory
check. The backup SHA-256 in the report proves the restored file.

Usage
-----
    python scripts/rebase_artifact_paths.py --dry-run
    python scripts/rebase_artifact_paths.py --apply --db-path <disposable-copy>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase  # noqa: E402

DEFAULT_DB = REPO_ROOT / "data" / "oceanx_experiments.db"
DEFAULT_ARTIFACTS = REPO_ROOT / "data" / "artifacts"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB)
    parser.add_argument("--artifact-dir", type=Path, default=DEFAULT_ARTIFACTS)
    parser.add_argument("--backup-dir", type=Path, default=None)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Perform the transactional rewrite.")
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Verify and report the rewrite plan without writing (default).",
    )
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Rewrite only verified rows even when others fail (default: fail closed with no write).",
    )
    parser.add_argument(
        "--allow-release-db",
        action="store_true",
        help="Permit writing the repository release database; requires separate authorization.",
    )
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    db_path = args.db_path.resolve()
    if args.apply and db_path == DEFAULT_DB.resolve() and not args.allow_release_db:
        print(
            "Refusing to write the repository release database without --allow-release-db. "
            "Run a disposable-database rehearsal first.",
            file=sys.stderr,
        )
        return 2
    if not db_path.is_file():
        print(f"Database not found: {db_path}", file=sys.stderr)
        return 2

    database = ExperimentDatabase(
        db_path=db_path,
        artifact_dir=args.artifact_dir,
        migration_policy="manual",
        initialize=False,
    )
    try:
        report = database.rebase_artifact_paths(
            dry_run=not args.apply,
            backup_dir=args.backup_dir,
            require_all=not args.allow_partial,
        )
    except Exception as exc:  # database/validation failure is an operational failure
        print(f"REBASE FAILED ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(f"Database:         {report['db_path']}")
        print(f"Artifact root:    {report['artifact_dir']}")
        print(f"Rows:             {report['rows']}")
        print(f"Already canonical:{report['already_canonical']}")
        print(f"Planned updates:  {report['planned_updates']}")
        print(f"Status counts:    {report['status_counts']}")
        if report.get("backup"):
            print(f"Backup:           {report['backup']['path']}")
            print(f"Backup SHA-256:   {report['backup']['sha256']}")
        if report.get("error"):
            print(f"Error:            {report['error']}")

    if report.get("error"):
        return 3
    if not args.apply:
        return 0 if report["planned_updates"] + report["already_canonical"] == report["rows"] else 3
    verified_after = report.get("verified_after") or {}
    return 0 if verified_after.get("verified") == report["rows"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
