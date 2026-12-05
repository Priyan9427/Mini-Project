"""
DEF-043 Regression Suite: Packaging Consistency, Docker Hardening & Repository Hygiene.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import shutil
import subprocess
import tomllib

import pytest

import oceanx
from oceanx._version import __version__ as canonical_version
from oceanx.api.main import create_app
from oceanx.api.routes.health import get_health
from oceanx.api.schemas import HealthResponse
from oceanx.oceanx_engine.config.settings import OceanXSettings, assert_test_paths_isolated
from oceanx.oceanx_engine.orchestration.provenance import (
    build_experiment_provenance,
    capture_software_provenance,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_version_parity_across_package_api_settings_and_frontend() -> None:
    pyproject_data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pyproject_version = pyproject_data["project"]["version"]

    frontend_pkg = json.loads((REPO_ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    nav_tsx = (REPO_ROOT / "frontend" / "src" / "components" / "Navigation.tsx").read_text(encoding="utf-8")

    app = create_app()
    health_resp = get_health()
    health_schema = HealthResponse(timestamp_utc="2026-01-01T00:00:00+00:00")
    settings = OceanXSettings()

    assert canonical_version == "0.5.0"
    assert pyproject_version == canonical_version
    assert oceanx.__version__ == canonical_version
    assert app.version == canonical_version
    assert health_resp.version == canonical_version
    assert health_schema.version == canonical_version
    assert settings.user_agent == f"OceanX-V2/{canonical_version} (Oceanographic Stability Research)"
    assert frontend_pkg["version"] == canonical_version
    assert f"health?.version ?? '{canonical_version}'" in nav_tsx


def test_provenance_records_current_version_while_preserving_explicit_legacy_compat() -> None:
    current_soft = capture_software_provenance(app_version=canonical_version)
    assert current_soft.app_version == canonical_version

    # Backward compatibility for explicit historical version metadata checks
    legacy_soft = capture_software_provenance("0.3.0")
    assert legacy_soft.app_version == "0.3.0"

    # Runner must pass runtime __version__ explicitly when recording new experiment provenance
    runner_src = (REPO_ROOT / "oceanx" / "oceanx_engine" / "orchestration" / "runner.py").read_text(encoding="utf-8")
    tree = ast.parse(runner_src)
    build_calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "build_experiment_provenance"
    ]
    assert len(build_calls) == 1
    app_ver_kw = [kw for kw in build_calls[0].keywords if kw.arg == "app_version"]
    assert len(app_ver_kw) == 1
    assert isinstance(app_ver_kw[0].value, ast.Name) and app_ver_kw[0].value.id == "__version__"

    prov = build_experiment_provenance(
        experiment_id="exp_def043_probe",
        study_period_start="2021-01-01",
        study_period_end="2021-12-31",
        lat_min=5.0,
        lat_max=22.0,
        lon_min=80.0,
        lon_max=98.0,
        analysis_spec=None,
        random_seed=42,
        app_version=canonical_version,
    )
    assert prov.software_provenance.app_version == canonical_version


def test_dockerfile_hardening_and_asset_hygiene() -> None:
    dockerfile = (REPO_ROOT / "Dockerfile").read_text(encoding="utf-8")

    # Stage 1 Node version must satisfy Vite 8 engines (>=20.19.0 || >=22.12.0) and be pinned
    node_match = re.search(r"^FROM\s+node:(\d+)-alpine\S*\s+AS\s+frontend-builder", dockerfile, re.MULTILINE)
    assert node_match is not None, "Expected pinned node:<major>-alpine... frontend-builder stage"
    assert int(node_match.group(1)) >= 22

    # Stage 2 Python runtime must be pinned and run as dedicated non-root user
    assert re.search(r"^FROM\s+python:3\.13-slim-bookworm\s+AS\s+runner", dockerfile, re.MULTILINE)
    assert re.search(r"useradd\b.*\boceanx\b", dockerfile)
    assert re.search(r"^USER\s+oceanx\s*$", dockerfile, re.MULTILINE)

    # Test suite and pytest dev requirements must not be copied or installed into the
    # production runtime. Runtime dependencies come from the pinned requirements.txt
    # set (development tooling lives in requirements-dev.txt / requirements.lock).
    assert "COPY tests/" not in dockerfile
    assert "requirements-dev.txt" not in dockerfile
    assert "requirements.lock" not in dockerfile
    assert "pip install --no-cache-dir --require-hashes -r requirements.txt" in dockerfile
    assert "pytest" not in dockerfile

    # Essential runtime assets, frontend bundle, and explicit cache/sources paths must be configured
    assert "COPY --chown=oceanx:oceanx data/ancillary/ ./data/ancillary/" in dockerfile
    assert "COPY --from=frontend-builder --chown=oceanx:oceanx /app/frontend/dist ./frontend/dist" in dockerfile
    assert "OCEANX_SOURCES_DIR=/app/data/sources" in dockerfile
    assert "OCEANX_CACHE_DIR=/app/data/cache" in dockerfile


def test_docker_compose_and_dockerignore_hygiene() -> None:
    compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    dockerignore_path = REPO_ROOT / ".dockerignore"
    assert dockerignore_path.is_file()
    dockerignore_lines = {
        line.strip()
        for line in dockerignore_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }

    required_ignores = {
        ".git/",
        ".venv/",
        "tests/",
        "scratch/",
        "archive/",
        "docs/",
        "!README.md",
        "frontend/node_modules/",
        "frontend/dist/",
        "*.db",
        "*.db-wal",
        "*.db-shm",
        "*.db-journal",
        "data/artifacts/",
        "data/cache/",
        "data/sources/",
    }
    missing = required_ignores - dockerignore_lines
    assert not missing, f".dockerignore missing required entries: {sorted(missing)}"
    assert "data/ancillary/" not in dockerignore_lines
    assert "data/" not in dockerignore_lines

    assert "OCEANX_SOURCES_DIR=/app/data/sources" in compose
    assert "OCEANX_CACHE_DIR=/app/data/cache" in compose
    assert "no-new-privileges:true" in compose


def test_gitignore_covers_sqlite_dist_and_node_modules(tmp_path: Path) -> None:
    gitignore_lines = {
        line.strip()
        for line in (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for entry in ("*.db", "*.db-wal", "*.db-shm", "*.db-journal", "frontend/dist/", "node_modules/"):
        assert entry in gitignore_lines

    git_exe = shutil.which("git")
    assert git_exe is not None
    sample_paths = [
        "synthetic_probe.db",
        "synthetic_probe.db-wal",
        "synthetic_probe.db-shm",
        "synthetic_probe.db-journal",
        "frontend/dist/index.html",
        "frontend/node_modules/vite/package.json",
        "node_modules/pkg/index.js",
    ]
    res = subprocess.run(
        [git_exe, "check-ignore", "--no-index", *sample_paths],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"git check-ignore failed: stderr={res.stderr!r}"
    ignored = {line.strip().replace("\\", "/") for line in res.stdout.splitlines() if line.strip()}
    assert ignored == set(sample_paths)


def test_root_oceanx_db_absent_and_fail_closed_blocked(tmp_path: Path) -> None:
    assert not (REPO_ROOT / "oceanx.db").exists()
    with pytest.raises(RuntimeError, match="Fail-closed test isolation violation"):
        assert_test_paths_isolated(REPO_ROOT / "oceanx.db", tmp_path / "artifacts")


def test_ci_workflow_enforces_hash_locks_py312_and_out_of_tree_assets() -> None:
    import yaml  # noqa: PLC0415

    workflow = yaml.safe_load((REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    jobs = workflow["jobs"]

    for job_name in ("backend", "migrations", "security", "packaging", "python-312-compat"):
        steps_text = "\n".join(str(step.get("run", "")) for step in jobs[job_name]["steps"])
        assert "--require-hashes -r requirements-dev.txt" in steps_text, job_name

    assert any(
        step.get("with", {}).get("python-version") == "3.12"
        for step in jobs["python-312-compat"]["steps"]
    )

    packaging_text = "\n".join(str(step.get("run", "")) for step in jobs["packaging"]["steps"])
    assert "get_mask_path()" in packaging_text
    assert "get_frontend_dist_dir()" in packaging_text
