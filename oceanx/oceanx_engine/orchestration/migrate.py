"""Explicit database migration entry point for OceanX.

Application startup never upgrades an existing production database implicitly. When
``OCEANX_DB_MIGRATION_POLICY`` is ``manual`` (the production default), startup fails
with :class:`SchemaMigrationRequiredError` until an operator runs this command.

Usage
-----
    python -m oceanx.oceanx_engine.orchestration.migrate --db-path data/oceanx_experiments.db
    python -m oceanx.oceanx_engine.orchestration.migrate --dry-run --json

The command validates the database, creates and verifies a durable backup, applies
pending migrations inside a single transaction, then re-validates integrity and
foreign keys. It never continues silently after a failure.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from oceanx.oceanx_engine.config.settings import get_artifact_dir, get_db_path
from oceanx.oceanx_engine.orchestration.persistence import (
    ExperimentDatabase,
    MIGRATION_POLICY_MANUAL,
    MigrationBackupError,
    MigrationSchemaError,
    MigrationValidationError,
    SchemaMigrationRequiredError,
    SchemaVersionMismatchError,
)

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_MIGRATION_FAILED = 2
EXIT_POST_MIGRATION_ATTENTION = 3
EXIT_USAGE = 64

# Exit-code contract:
#   0  migration succeeded and any post-commit artifact operation was clean
#   1  truly unexpected programmer/runtime error
#   2  migration, database, validation or filesystem failure (schema unchanged
#      or rolled back; a verified backup remains when one was required)
#   3  schema migration committed but post-commit artifact reconciliation
#      reported errors; the report lists them for a safe retry
#  64  command-line usage error (distinct from migration failure)


class _MigrationArgumentParser(argparse.ArgumentParser):
    """Argument parser that reports usage errors with POSIX ``EX_USAGE`` (64)."""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def _build_parser() -> argparse.ArgumentParser:
    parser = _MigrationArgumentParser(
        prog="python -m oceanx.oceanx_engine.orchestration.migrate",
        description="Explicitly migrate the OceanX SQLite database to the supported schema version.",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=None,
        help="Path to the SQLite database (default: OCEANX_DB_PATH or <data>/oceanx_experiments.db).",
    )
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=None,
        help="Artifact directory (default: OCEANX_ARTIFACT_DIR or <data>/artifacts).",
    )
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=None,
        help="Override the durable backup directory (default: OCEANX_MIGRATION_BACKUP_DIR or <data>/backups/<stem>).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report the source/target versions and whether a migration is pending without modifying anything.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit the migration report as JSON instead of human-readable text.",
    )
    return parser


def run_migration(
    db_path: Optional[Path] = None,
    artifact_dir: Optional[Path] = None,
    backup_dir: Optional[Path] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Run the explicit migration and return its report. Raises on any failure."""
    database = ExperimentDatabase(
        db_path=db_path if db_path is not None else get_db_path(),
        artifact_dir=artifact_dir if artifact_dir is not None else get_artifact_dir(),
        backup_dir=backup_dir,
        migration_policy=MIGRATION_POLICY_MANUAL,
        initialize=False,
    )
    return database.migrate_explicit(dry_run=dry_run)


def _print_report(report: Dict[str, Any]) -> None:
    print(f"Database:        {report['db_path']}")
    print(f"Backup dir:      {report['backup_dir']}")
    print(
        f"Schema:          v{report['source_schema_version']} -> "
        f"v{report['target_schema_version']}"
    )
    if report.get("dry_run"):
        if report.get("would_migrate"):
            print("Result:          DRY RUN — migration is pending (no changes made).")
        else:
            print("Result:          DRY RUN — database is already current.")
        return
    if report.get("migrated"):
        backup = report.get("backup") or {}
        if backup:
            print(f"Backup:          {backup.get('path')}")
            print(f"Backup SHA-256:  {backup.get('sha256')}")
        print("Result:          MIGRATED")
    else:
        print("Result:          ALREADY CURRENT (no changes)")
    post = report.get("post_validation") or {}
    if post:
        print(
            f"Post-check:      integrity={post.get('integrity_check')}, "
            f"foreign_key_violations={post.get('foreign_key_violations')}"
        )
    artifact = report.get("artifact_migration")
    if isinstance(artifact, dict):
        print(
            f"Artifacts:       directories={artifact.get('migrated', 0)}, "
            f"files={artifact.get('files_migrated', 0)}, "
            f"rows_updated={artifact.get('rows_updated', 0)}, "
            f"errors={len(artifact.get('errors') or [])}"
        )


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        report = run_migration(
            db_path=args.db_path,
            artifact_dir=args.artifact_dir,
            backup_dir=args.backup_dir,
            dry_run=args.dry_run,
        )
    except (
        MigrationBackupError,
        MigrationSchemaError,
        MigrationValidationError,
        SchemaMigrationRequiredError,
        SchemaVersionMismatchError,
        sqlite3.Error,
        OSError,
        ValueError,
    ) as exc:
        if args.json:
            print(
                json.dumps(
                    {
                        "ok": False,
                        "error_type": type(exc).__name__,
                        "error": str(exc),
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            print(f"MIGRATION FAILED ({type(exc).__name__}): {exc}", file=sys.stderr)
        return EXIT_MIGRATION_FAILED
    except Exception as exc:  # pragma: no cover - defensive
        if args.json:
            print(
                json.dumps(
                    {"ok": False, "error_type": type(exc).__name__, "error": str(exc)},
                    indent=2,
                    sort_keys=True,
                )
            )
        else:
            print(f"MIGRATION FAILED ({type(exc).__name__}): {exc}", file=sys.stderr)
        return EXIT_UNEXPECTED

    artifact = report.get("artifact_migration")
    artifact_errors = list(artifact.get("errors") or []) if isinstance(artifact, dict) else []
    if artifact_errors:
        if args.json:
            payload = {
                "ok": False,
                "migration_ok": True,
                "post_migration_attention": True,
                "error_type": "ArtifactMigrationIncomplete",
                "error": "; ".join(str(item) for item in artifact_errors),
                **report,
            }
            print(json.dumps(payload, indent=2, sort_keys=True))
        else:
            _print_report(report)
            print(
                "POST-MIGRATION ATTENTION: schema migration committed, but artifact "
                "reconciliation reported errors:",
                file=sys.stderr,
            )
            for item in artifact_errors:
                print(f"  - {item}", file=sys.stderr)
        return EXIT_POST_MIGRATION_ATTENTION

    if args.json:
        payload = {"ok": True, **report}
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        _print_report(report)
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
