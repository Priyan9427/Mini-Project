"""Assemble a deployable OceanX release bundle without publishing it.

The Python wheel intentionally ships the application package plus the NOAA land-sea
mask (declared as ``data-files`` in ``pyproject.toml``). The compiled SPA is a
deployment asset built by ``npm run build`` and copied by the Dockerfile. This script
assembles both into a single, checksum-manifested directory so operators have one
reproducible artifact to deploy.

Usage:
    python scripts/build_release_bundle.py --output build/release-0.5.0
    python scripts/build_release_bundle.py --output <dir> --dry-run
    python scripts/build_release_bundle.py --output <dir> --python <python.exe>

It never publishes, uploads, deploys, or modifies the source tree.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]

_DEPLOYMENT_FILES = (
    "Dockerfile",
    "docker-compose.yml",
    ".dockerignore",
    "pyproject.toml",
    "README.md",
    "requirements.txt",
    "requirements-dev.txt",
    "requirements.lock",
)

_DEPLOYMENT_DIRS = (
    ("data/ancillary", "data/ancillary"),
    ("frontend/dist", "frontend/dist"),
    ("docs/operations", "docs/operations"),
)


def _read_version() -> str:
    sys.path.insert(0, str(REPO_ROOT))
    from oceanx._version import __version__  # noqa: PLC0415

    return __version__


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _build_wheel(python: str, wheel_dir: Path, allow_isolated_build: bool) -> Path:
    command = [
        python,
        "-m",
        "pip",
        "wheel",
        ".",
        "--no-deps",
        "-w",
        str(wheel_dir),
    ]
    if not allow_isolated_build:
        command.insert(4, "--no-build-isolation")
    print("Building wheel:", " ".join(command))
    result = subprocess.run(command, cwd=REPO_ROOT, check=False)
    if result.returncode != 0:
        raise SystemExit(
            "Wheel build failed. If the interpreter lacks setuptools/wheel, install the "
            "packaging toolchain (requires approval) or re-run with --allow-isolated-build."
        )
    wheels = sorted(wheel_dir.glob("oceanx-*.whl"))
    if not wheels:
        raise SystemExit("Wheel build reported success but produced no artifact.")
    if len(wheels) > 1:
        raise SystemExit(f"Multiple wheels produced: {[w.name for w in wheels]}")
    return wheels[0]


def _copy_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def _copy_tree(source: Path, destination: Path) -> None:
    shutil.copytree(source, destination, dirs_exist_ok=True)


def _collect_manifest(bundle: Path) -> List[dict]:
    entries = []
    for path in sorted(bundle.rglob("*")):
        if path.is_file() and path.name != "release-manifest.json":
            entries.append(
                {
                    "path": path.relative_to(bundle).as_posix(),
                    "size_bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                }
            )
    return entries


def build_bundle(
    output: Path,
    *,
    wheel: Optional[Path] = None,
    python: str = sys.executable,
    allow_isolated_build: bool = False,
    force: bool = False,
    dry_run: bool = False,
) -> dict:
    version = _read_version()
    if output.exists() and any(output.iterdir()) and not (force or dry_run):
        raise SystemExit(
            f"Output directory '{output}' is not empty. Pass --force to replace its contents."
        )

    plan = {
        "version": version,
        "output": str(output.resolve()),
        "wheel_source": str(wheel) if wheel else "<built>",
        "files": list(_DEPLOYMENT_FILES),
        "directories": [source for source, _ in _DEPLOYMENT_DIRS],
        "dry_run": dry_run,
    }
    if dry_run:
        return plan

    output.mkdir(parents=True, exist_ok=True)
    if force:
        for child in output.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
            else:
                child.unlink()

    with tempfile.TemporaryDirectory(prefix="oceanx_bundle_wheel_") as temp_dir:
        wheel_path = Path(wheel) if wheel else _build_wheel(
            python, Path(temp_dir), allow_isolated_build
        )
        if not wheel_path.is_file():
            raise SystemExit(f"Wheel not found: {wheel_path}")
        _copy_file(wheel_path, output / "wheels" / wheel_path.name)

    for relative in _DEPLOYMENT_FILES:
        source = REPO_ROOT / relative
        if not source.is_file():
            raise SystemExit(f"Required deployment file missing: {source}")
        _copy_file(source, output / relative)

    for source_relative, destination_relative in _DEPLOYMENT_DIRS:
        source = REPO_ROOT / source_relative
        if source.is_dir() and any(source.iterdir()):
            _copy_tree(source, output / destination_relative)

    manifest = {
        "schema": "oceanx.release_bundle.v1",
        "version": version,
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "entries": _collect_manifest(output),
    }
    (output / "release-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {"ok": True, **plan, "file_count": len(manifest["entries"])}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="Bundle output directory.")
    parser.add_argument("--wheel", type=Path, default=None, help="Use an existing wheel instead of building one.")
    parser.add_argument("--python", default=sys.executable, help="Interpreter used for `pip wheel`.")
    parser.add_argument(
        "--allow-isolated-build",
        action="store_true",
        help="Allow pip build isolation (may download build requirements).",
    )
    parser.add_argument("--force", action="store_true", help="Replace a non-empty output directory.")
    parser.add_argument("--dry-run", action="store_true", help="Print the plan without writing anything.")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    result = build_bundle(
        args.output,
        wheel=args.wheel,
        python=args.python,
        allow_isolated_build=args.allow_isolated_build,
        force=args.force,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
