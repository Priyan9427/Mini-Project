"""
Regression tests for HIGH-03: Test database and artifact storage isolation.
Proves fail-closed protection on production paths, tmp_path isolation across
APIs and spawned worker processes, and zero mutation of data/oceanx_experiments.db.
"""

import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from fastapi.testclient import TestClient
import pytest

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.oceanx_engine.config.settings import (
    assert_test_paths_isolated,
    get_artifact_dir,
    get_db_path,
    get_production_storage_paths,
    validate_runtime_environment,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase


def _read_prod_db_state():
    prod_db, _ = get_production_storage_paths()
    stat = prod_db.stat()
    conn = sqlite3.connect(f"file:{prod_db}?mode=ro", uri=True)
    try:
        row_count = conn.execute("SELECT COUNT(*) FROM experiments").fetchone()[0]
    finally:
        conn.close()
    return row_count, stat.st_mtime_ns, stat.st_size


def test_default_paths_resolve_inside_pytest_tmp_path(tmp_path: Path):
    """Default resolved DB and artifact paths must stay strictly inside pytest tmp_path."""
    prod_db, prod_art = get_production_storage_paths()
    active_db = get_db_path().resolve()
    active_art = get_artifact_dir().resolve()

    assert active_db != prod_db
    assert active_art != prod_art
    assert active_db.is_relative_to(tmp_path.resolve())
    assert active_art.is_relative_to(tmp_path.resolve())


def test_fail_closed_rejects_production_db_and_artifacts(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Fail-closed safeguard must reject production DB/artifact paths immediately."""
    prod_db, prod_art = get_production_storage_paths()

    with pytest.raises(RuntimeError, match="production research database"):
        ExperimentDatabase(db_path=prod_db, artifact_dir=tmp_path / "safe_art")

    with pytest.raises(RuntimeError, match="production artifact directory"):
        ExperimentDatabase(db_path=tmp_path / "safe.db", artifact_dir=prod_art)

    with pytest.raises(RuntimeError, match="production artifact directory"):
        assert_test_paths_isolated(tmp_path / "safe.db", prod_art / "nested")

    monkeypatch.setenv("OCEANX_DB_PATH", str(prod_db))
    with pytest.raises(RuntimeError, match="production research database"):
        validate_runtime_environment()


def test_sequential_isolation_part1_creates_state(tmp_path: Path):
    """First test creates an experiment via TestClient(create_app()) in isolated DB."""
    before_count, before_mtime, before_size = _read_prod_db_state()

    with TestClient(create_app(), headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}) as client:
        resp = client.post(
            "/api/v1/experiments",
            json={
                "name": "Isolation State A",
                "start_date": "2021-01-01",
                "end_date": "2021-01-10",
                "use_fast_synthetic": True,
                "analysis_spec": {"min_observations": 4, "bootstrap_replications": 10, "evaluate_seasonal_diagnostic": False},
            },
        )
        assert resp.status_code == 202
        exp_id = resp.json()["experiment_id"]

        # Wait briefly for spawned worker to run in isolated DB/artifacts
        deadline = time.time() + 25.0
        while time.time() < deadline:
            st = client.get(f"/api/v1/experiments/{exp_id}/status").json()
            if st["is_terminal"]:
                break
            time.sleep(0.25)

        listed = client.get("/api/v1/experiments").json()
        assert any(e["experiment_id"] == exp_id and e["name"] == "Isolation State A" for e in listed)

        svc = exp_routes.get_orchestration_service()
        assert svc.db.db_path.resolve().is_relative_to(tmp_path.resolve())
        assert svc.artifact_dir.resolve().is_relative_to(tmp_path.resolve())

    after_count, after_mtime, after_size = _read_prod_db_state()
    assert (after_count, after_mtime, after_size) == (before_count, before_mtime, before_size)


def test_sequential_isolation_part2_has_fresh_empty_state(tmp_path: Path):
    """Subsequent test must NOT inherit mutable experiment rows from prior test."""
    with TestClient(create_app(), headers={"X-API-Key": "key-tenant-alpha", "X-Tenant-ID": "tenant_alpha"}) as client:
        listed = client.get("/api/v1/experiments").json()
        assert listed == []
        svc = exp_routes.get_orchestration_service()
        assert svc.db.db_path.resolve().is_relative_to(tmp_path.resolve())


def test_subprocess_inherits_isolated_paths_and_enforces_fail_closed(tmp_path: Path):
    """Spawned child subprocess inherits isolated env config and enforces production guard."""
    repo_root = Path(__file__).resolve().parents[2]
    env = dict(os.environ)
    env["PYTHONPATH"] = str(repo_root)
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "from pathlib import Path; "
                "from oceanx.oceanx_engine.config.settings import get_db_path, get_artifact_dir, get_production_storage_paths, is_test_isolation_enforced; "
                "assert is_test_isolation_enforced(); "
                "p_db, _ = get_production_storage_paths(); "
                "assert get_db_path().resolve() != p_db; "
                "print(str(get_db_path().resolve())); "
                "print(str(get_artifact_dir().resolve()))"
            ),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    out_lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
    assert len(out_lines) == 2
    assert Path(out_lines[0]).is_relative_to(tmp_path.resolve())
    assert Path(out_lines[1]).is_relative_to(tmp_path.resolve())
