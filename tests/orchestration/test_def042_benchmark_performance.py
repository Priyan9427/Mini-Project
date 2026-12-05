"""Regression tests for DEF-042 hardening of scripts/benchmark_performance.py."""

from __future__ import annotations

import hashlib
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts import benchmark_performance as bench_perf


REPO_ROOT = Path(__file__).resolve().parents[2]
PROTECTED_FILES = [
    REPO_ROOT / "data" / "oceanx_experiments.db",
    REPO_ROOT / "data" / "oceanx_experiments.db-wal",
    REPO_ROOT / "data" / "oceanx_experiments.db-shm",
    REPO_ROOT / "data" / "sources" / "multisource_catalog.db",
    REPO_ROOT / "data" / "ancillary" / "lsmask.oisst.nc",
    REPO_ROOT / "data" / "cache" / "cache_manifest.json",
    REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json",
    REPO_ROOT / "docs" / "BENCHMARK_RESULTS.json",
]


def _snapshot_hashes() -> dict[Path, str]:
    return {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in PROTECTED_FILES if p.exists()}


def _restore_optional_file(path: Path, previous_bytes: bytes | None) -> None:
    if previous_bytes is None:
        if path.exists():
            path.unlink()
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(previous_bytes)


def test_def042_benchmark_rejects_production_paths_and_protected_outputs(tmp_path: Path, monkeypatch):
    """Production DB/artifacts and preserved benchmark JSON artifacts must be rejected fail-closed."""
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")

    with pytest.raises(RuntimeError, match="production research database"):
        bench_perf.resolve_benchmark_storage_paths(
            db_path=REPO_ROOT / "data" / "oceanx_experiments.db",
            artifact_dir=tmp_path / "safe_art",
        )

    with pytest.raises(RuntimeError, match="production artifact directory"):
        bench_perf.resolve_benchmark_storage_paths(
            db_path=tmp_path / "safe.db",
            artifact_dir=REPO_ROOT / "data" / "artifacts",
        )

    with pytest.raises(RuntimeError, match="preserved benchmark artifact"):
        bench_perf.resolve_benchmark_storage_paths(
            db_path=tmp_path / "safe.db",
            artifact_dir=tmp_path / "safe_art",
            output_path=REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json",
        )

    with pytest.raises(RuntimeError, match="preserved benchmark artifact"):
        bench_perf.resolve_benchmark_storage_paths(
            db_path=tmp_path / "safe.db",
            artifact_dir=tmp_path / "safe_art",
            output_path=REPO_ROOT / "docs" / "BENCHMARK_RESULTS.json",
        )

    # CLI rejection check under OCEANX_ENFORCE_TEST_ISOLATION=1
    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    env["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/benchmark_performance.py",
            "--db-path",
            "data/oceanx_experiments.db",
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode != 0
    assert "isolation violation" in (proc.stderr + proc.stdout).lower()


def test_def042_benchmark_default_isolation_auth_cleanup_and_bootstrap_parity(tmp_path: Path, monkeypatch):
    """Default execution uses isolated temp storage, cleans up temp files/env, authenticates TestClient, and matches bootstrap metadata."""
    monkeypatch.setenv("OCEANX_ENFORCE_TEST_ISOLATION", "1")
    sentinel_db = str(tmp_path / "outer_prev.db")
    sentinel_art = str(tmp_path / "outer_prev_art")
    sentinel_keys = "outer-key:tenant_alpha:researcher"
    monkeypatch.setenv("OCEANX_DB_PATH", sentinel_db)
    monkeypatch.setenv("OCEANX_ARTIFACT_DIR", sentinel_art)
    monkeypatch.setenv("OCEANX_API_KEYS", sentinel_keys)

    before_hashes = _snapshot_hashes()

    # Check default signature preserves 1826 days & 30 bootstrap replications consistently
    sig = inspect.signature(bench_perf.benchmark_all)
    assert sig.parameters["num_days"].default == 1826
    assert sig.parameters["bootstrap_replications"].default == 30

    # Verify default resolver keeps DB/artifacts in Temp while directing JSON output to dedicated persistent file
    res_db, res_art, res_out, tmp_obj = bench_perf.resolve_benchmark_storage_paths()
    try:
        assert tmp_obj is not None
        tmp_root = Path(tmp_obj.name).resolve()
        assert res_db.resolve().is_relative_to(tmp_root)
        assert res_art.resolve().is_relative_to(tmp_root)
        assert not res_db.resolve().is_relative_to((REPO_ROOT / "data").resolve())
        assert not res_art.resolve().is_relative_to((REPO_ROOT / "data").resolve())
        expected_default_out = (REPO_ROOT / "docs" / "BENCHMARK_PERFORMANCE_RESULTS.json").resolve()
        assert res_out.resolve() == expected_default_out
        assert not res_out.resolve().is_relative_to(tmp_root)
        assert res_out.resolve() != (REPO_ROOT / "docs" / "BENCHMARK_RESULTS.json").resolve()
        assert res_out.resolve() != (REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json").resolve()
    finally:
        if tmp_obj is not None:
            tmp_obj.cleanup()

    executed_bootstraps = []
    orig_run = bench_perf.ExperimentRunner.run_experiment
    captured_paths = {}
    orig_resolve = bench_perf.resolve_benchmark_storage_paths

    def _spy_resolve(db_path=None, artifact_dir=None, output_path=None):
        rdb, rart, rout, tobj = orig_resolve(db_path=db_path, artifact_dir=artifact_dir, output_path=output_path)
        captured_paths["db"] = rdb
        captured_paths["art"] = rart
        captured_paths["out"] = rout
        return rdb, rart, rout, tobj

    def _spy_run(self, manifest, baseline_ds, tenant_id="default_tenant"):
        executed_bootstraps.append(manifest.analysis_specification.bootstrap_replications)
        return orig_run(self, manifest, baseline_ds, tenant_id=tenant_id)

    monkeypatch.setattr(bench_perf, "resolve_benchmark_storage_paths", _spy_resolve)
    monkeypatch.setattr(bench_perf.ExperimentRunner, "run_experiment", _spy_run)

    default_out = REPO_ROOT / "docs" / "BENCHMARK_PERFORMANCE_RESULTS.json"
    orig_out_bytes = default_out.read_bytes() if default_out.exists() else None
    try:
        res = bench_perf.benchmark_all(num_days=400, bootstrap_replications=12)

        # Default temp DB & artifact dir are cleaned up, while dedicated output persists
        assert not captured_paths["db"].exists()
        assert not captured_paths["art"].exists()
        assert captured_paths["out"].exists()
        persisted = json.loads(captured_paths["out"].read_text(encoding="utf-8"))
        assert persisted == res
    finally:
        _restore_optional_file(default_out, orig_out_bytes)

    # 1. Storage inside data/ was never created or used
    assert not (REPO_ROOT / "data" / "bench_test.db").exists()
    assert not (REPO_ROOT / "data" / "bench_artifacts").exists()

    # 2. Environment variables cleanly restored
    assert os.environ.get("OCEANX_DB_PATH") == sentinel_db
    assert os.environ.get("OCEANX_ARTIFACT_DIR") == sentinel_art
    assert os.environ.get("OCEANX_API_KEYS") == sentinel_keys

    # 3. Authenticated API latencies returned HTTP 200 across all 6 endpoints
    api_lat = res["api_latencies"]
    assert len(api_lat) == 6
    assert api_lat["GET /api/v1/experiments"]["status_code"] == 200
    for ep_metrics in api_lat.values():
        assert ep_metrics["status_code"] == 200
        assert ep_metrics["mean_ms"] >= 0.0
        assert ep_metrics["p95_ms"] >= 0.0

    # 4. Bootstrap replication count matches exact executed count
    assert executed_bootstraps == [12, 12]
    assert res["end_to_end_pipeline"]["bootstrap_replications"] == 12

    # 5. Calculation schema preserved
    assert res["dataset_grid_shape"] == [400, 1, 40, 40]
    assert set(res.keys()) == {
        "dataset_ingest_time_seconds",
        "dataset_grid_shape",
        "representation_timings_seconds",
        "statistical_timings_seconds",
        "end_to_end_pipeline",
        "memory_profiling_mb",
        "api_latencies",
    }
    assert _snapshot_hashes() == before_hashes


def test_def042_benchmark_cli_custom_paths_work_with_cleanup(tmp_path: Path):
    """CLI --db-path, --artifact-dir, --output, and --bootstrap-reps produce valid isolated JSON output."""
    before_hashes = _snapshot_hashes()
    custom_db = tmp_path / "cli_bench.db"
    custom_art = tmp_path / "cli_bench_art"
    custom_out = tmp_path / "cli_bench_results.json"

    env = dict(os.environ)
    env["PYTHONPATH"] = str(REPO_ROOT)
    env["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"
    proc = subprocess.run(
        [
            sys.executable,
            "scripts/benchmark_performance.py",
            "--num-days",
            "400",
            "--bootstrap-reps",
            "30",
            "--db-path",
            str(custom_db),
            "--artifact-dir",
            str(custom_art),
            "--output",
            str(custom_out),
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc.returncode == 0
    assert custom_out.exists()
    payload = json.loads(custom_out.read_text(encoding="utf-8"))
    assert payload["end_to_end_pipeline"]["bootstrap_replications"] == 30
    assert payload["api_latencies"]["GET /api/v1/experiments"]["status_code"] == 200
    assert _snapshot_hashes() == before_hashes


def test_def042_benchmark_cli_default_output_persists_after_temp_cleanup():
    """Default CLI invocation (without --db-path, --artifact-dir, or --output) persists docs/BENCHMARK_PERFORMANCE_RESULTS.json after temp cleanup."""
    before_hashes = _snapshot_hashes()
    default_out = REPO_ROOT / "docs" / "BENCHMARK_PERFORMANCE_RESULTS.json"
    orig_out_bytes = default_out.read_bytes() if default_out.exists() else None
    try:
        if default_out.exists():
            default_out.unlink()

        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT)
        env["OCEANX_ENFORCE_TEST_ISOLATION"] = "1"
        proc = subprocess.run(
            [
                sys.executable,
                "scripts/benchmark_performance.py",
                "--num-days",
                "400",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert proc.returncode == 0
        assert default_out.exists()
        persisted = json.loads(default_out.read_text(encoding="utf-8"))
        assert persisted["end_to_end_pipeline"]["bootstrap_replications"] == 30
        assert persisted["api_latencies"]["GET /api/v1/experiments"]["status_code"] == 200
        assert not (REPO_ROOT / "data" / "bench_test.db").exists()
        assert not (REPO_ROOT / "data" / "bench_artifacts").exists()
        assert _snapshot_hashes() == before_hashes
    finally:
        _restore_optional_file(default_out, orig_out_bytes)
