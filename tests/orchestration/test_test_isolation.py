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
    get_cache_dir,
    get_data_dir,
    get_db_path,
    get_mask_path,
    get_production_storage_paths,
    get_sources_dir,
    validate_runtime_environment,
)
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase


def _read_prod_db_state():
    prod_db, _ = get_production_storage_paths()
    if not prod_db.exists():
        # A fresh clone/CI runner legitimately has no production research DB.
        # Treat "absent before and after" as an unchanged state.
        return (None, None, None)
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


def test_default_data_cache_sources_and_mask_avoid_repository_data(isolated_session_root: Path):
    """DEF-041: ordinary tests cannot resolve the developer repository data tree."""
    repo_data = (Path(__file__).resolve().parents[2] / "data").resolve()
    root = isolated_session_root.resolve()

    assert get_data_dir().resolve() == (root / "data").resolve()
    assert get_cache_dir().resolve() == (root / "data" / "cache").resolve()
    assert get_sources_dir().resolve() == (root / "data" / "sources").resolve()
    assert get_mask_path().resolve() == (root / "data" / "ancillary" / "lsmask.oisst.nc").resolve()

    active_paths = (
        get_data_dir().resolve(),
        get_cache_dir().resolve(),
        get_sources_dir().resolve(),
        get_mask_path().resolve(),
    )
    for active in active_paths:
        assert not active.is_relative_to(repo_data), f"test path escaped into repository data/: {active}"

    # The tracked official mask is copied into the isolated root, so application
    # code still loads the real mask without touching developer data/cache.
    assert get_mask_path().is_file()

    runtime_paths = validate_runtime_environment()
    assert runtime_paths["data_dir"].resolve() == (root / "data").resolve()
    assert runtime_paths["cache_dir"].resolve() == (root / "data" / "cache").resolve()


def test_dataset_service_default_paths_do_not_reference_repository_data(isolated_session_root: Path):
    """DEF-041: application services inherit the isolated roots, not developer caches."""
    from oceanx.api.services.dataset_service import DatasetService

    repo_data = (Path(__file__).resolve().parents[2] / "data").resolve()
    service = DatasetService()

    assert service.data_dir.resolve() == get_data_dir().resolve()
    assert not service.data_dir.resolve().is_relative_to(repo_data)

    for cache_dir in service._cache_dirs():
        resolved = cache_dir.resolve()
        assert not resolved.is_relative_to(repo_data), f"service cache escaped into repository data/: {resolved}"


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


def test_presence_gated_real_sample_tests_carry_real_noaa_marker():
    """Raw-sample tests must be deselected by default instead of reading developer data."""
    from tests.ingestion import test_oisst
    from tests.preprocessing import test_masks

    real_sample_tests = (
        test_oisst.test_real_noaa_sample_variables_and_encoding_preservation,
        test_masks.test_invariant_geographic_mask_across_real_noaa_samples,
        test_masks.test_zero_divergence_official_noaa_mask_vs_oisst_missing_cells,
        test_masks.test_exact_alignment_with_valid_sst_mask,
    )
    for test_fn in real_sample_tests:
        marker_names = {marker.name for marker in getattr(test_fn, "pytestmark", [])}
        assert "real_noaa" in marker_names, f"{test_fn.__name__} must be marked real_noaa"


@pytest.mark.parametrize("raw_sample_exists", [True, False])
def test_cwd_raw_sample_presence_cannot_redirect_isolated_data_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    raw_sample_exists: bool,
):
    """A developer ``data/raw_sample`` in the CWD must not influence ordinary test paths."""
    fake_cwd = tmp_path / "fake_repo"
    fake_cwd.mkdir()
    if raw_sample_exists:
        raw_sample = fake_cwd / "data" / "raw_sample"
        raw_sample.mkdir(parents=True)
        (raw_sample / "oisst-avhrr-v02r01.20210101.nc").write_bytes(b"developer-local-sentinel")

    monkeypatch.chdir(fake_cwd)
    resolved = get_data_dir().resolve()
    assert resolved != (fake_cwd / "data").resolve()
    assert not resolved.is_relative_to((fake_cwd / "data").resolve())


def test_ingestion_and_mask_tests_do_not_hardcode_cwd_data_paths():
    """Raw-sample and ancillary access must resolve through settings, never CWD-relative literals."""
    import inspect

    from tests.ingestion import test_oisst
    from tests.preprocessing import test_masks

    for module in (test_oisst, test_masks):
        source = inspect.getsource(module)
        for literal in ('Path("data/raw_sample', 'Path("data/ancillary', 'Path("data/cache'):
            assert literal not in source, f"{module.__name__} still contains {literal}"
        assert "get_data_dir()" in source
