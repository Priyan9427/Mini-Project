"""
OceanX Scientific Performance, Resource & Memory Benchmark Suite.

Measures:
- Ingestion & Caching: Synthetic baseline grid creation duration.
- Representation Construction: Construction durations for REP_0..REP_4.
- Statistical Regressions: Harmonic fit, HAC inference, Moving Block Bootstrap (B=100).
- End-to-End Experiment Execution: Sequential vs Parallel execution speedup.
- Memory Consumption: Peak RAM allocation (tracemalloc).
- API Response Times: Latencies for health, dataset, representations, and authenticated experiments endpoints.
"""

import argparse
import gc
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import time
import tracemalloc
from typing import Any, Dict, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient
import numpy as np
import pandas as pd

from oceanx.api.main import create_app
from oceanx.api.routes import experiments as exp_routes
from oceanx.oceanx_engine.analysis.bootstrap import run_moving_block_bootstrap
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.config.settings import (
    assert_test_paths_isolated,
    get_production_storage_paths,
    is_test_isolation_enforced,
)
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.parallel import ParallelComputeService
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.preprocessing.temporal import aggregate_temporal_resolution
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression
from oceanx.oceanx_engine.representation.coarsening import coarsen_spatial_representation
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


_PROTECTED_BENCHMARK_JSON = (REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json").resolve()
_LEGACY_RESULTS_JSON = (REPO_ROOT / "docs" / "BENCHMARK_RESULTS.json").resolve()
DEFAULT_OUTPUT_PATH = Path("docs/BENCHMARK_PERFORMANCE_RESULTS.json")


def _norm(path: Path) -> Path:
    return Path(os.path.normcase(str(Path(path).resolve())))


def _validate_benchmark_paths(db_path: Path, artifact_dir: Path, output_path: Optional[Path] = None) -> None:
    """Fail closed if benchmark paths target production storage or protected benchmark outputs."""
    if is_test_isolation_enforced():
        assert_test_paths_isolated(db_path, artifact_dir)

    prod_db, prod_art = get_production_storage_paths()
    legacy_db = REPO_ROOT / "oceanx.db"
    prod_sources_dir = REPO_ROOT / "data" / "sources"

    norm_db = _norm(db_path)
    norm_art = _norm(artifact_dir)
    if norm_db in (_norm(prod_db), _norm(legacy_db)):
        raise RuntimeError(
            f"Refusing benchmark run against production/legacy research database '{Path(db_path).resolve()}'. "
            "Supply an isolated temporary path or omit --db-path."
        )
    if norm_art == _norm(prod_art) or norm_art.is_relative_to(_norm(prod_art)):
        raise RuntimeError(
            f"Refusing benchmark run against production artifact directory '{Path(artifact_dir).resolve()}'. "
            "Supply an isolated temporary path or omit --artifact-dir."
        )
    if norm_art == _norm(prod_sources_dir) or norm_art.is_relative_to(_norm(prod_sources_dir)):
        raise RuntimeError(
            f"Refusing benchmark run against production multisource directory '{Path(artifact_dir).resolve()}'."
        )

    if output_path is not None:
        norm_out = _norm(output_path)
        if norm_out == _norm(_PROTECTED_BENCHMARK_JSON) or norm_out == _norm(_LEGACY_RESULTS_JSON):
            raise RuntimeError(
                f"Refusing to overwrite preserved benchmark artifact '{Path(output_path).resolve()}'. "
                "Specify a dedicated output path via --output."
            )


def resolve_benchmark_storage_paths(
    db_path: Optional[Path] = None,
    artifact_dir: Optional[Path] = None,
    output_path: Optional[Path] = None,
) -> Tuple[Path, Path, Path, Optional[tempfile.TemporaryDirectory[str]]]:
    """Resolve isolated temp DB/artifact storage and persistent JSON output path."""
    tmp_dir_obj: Optional[tempfile.TemporaryDirectory[str]] = None
    if db_path is None or artifact_dir is None:
        tmp_dir_obj = tempfile.TemporaryDirectory(prefix="oceanx_perf_bench_", ignore_cleanup_errors=True)
        tmp_root = Path(tmp_dir_obj.name)

    resolved_db = Path(db_path) if db_path is not None else (tmp_root / "bench_test.db")
    resolved_art = Path(artifact_dir) if artifact_dir is not None else (tmp_root / "bench_artifacts")
    resolved_out = Path(output_path) if output_path is not None else (REPO_ROOT / DEFAULT_OUTPUT_PATH)

    try:
        _validate_benchmark_paths(resolved_db, resolved_art, output_path=resolved_out)
        return resolved_db, resolved_art, resolved_out, tmp_dir_obj
    except Exception:
        if tmp_dir_obj is not None:
            tmp_dir_obj.cleanup()
        raise


def _cleanup_sqlite_sidecars(db_path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{db_path}{suffix}")
        if candidate.exists():
            try:
                candidate.unlink()
            except OSError:
                pass


def benchmark_all(
    db_path: Optional[Path] = None,
    artifact_dir: Optional[Path] = None,
    output_path: Optional[Path] = None,
    *,
    num_days: int = 1826,
    bootstrap_replications: int = 30,
) -> Dict[str, Any]:
    print("=" * 70)
    print("STARTING OCEANX PERFORMANCE & RESOURCE BENCHMARK")
    print("=" * 70)

    resolved_db, resolved_art, resolved_out, tmp_dir_obj = resolve_benchmark_storage_paths(
        db_path=db_path,
        artifact_dir=artifact_dir,
        output_path=output_path,
    )
    managed_db = db_path is None
    managed_art = artifact_dir is None
    prev_env = {k: os.environ.get(k) for k in ("OCEANX_DB_PATH", "OCEANX_ARTIFACT_DIR", "OCEANX_API_KEYS")}

    tracemalloc.start()
    results: Dict[str, Any] = {}

    try:
        start_date = "2021-01-01"
        end_ts = pd.Timestamp(start_date) + pd.Timedelta(days=num_days - 1)
        end_date = end_ts.strftime("%Y-%m-%d")

        # 1. Dataset Creation & Ingestion Baseline
        t0 = time.perf_counter()
        ds_base = create_synthetic_oisst_dataset(
            start_date=start_date,
            num_days=num_days,
            lat_range=(5.125, 14.875),
            lon_range=(80.125, 89.875),
        )
        t_ingest = time.perf_counter() - t0
        results["dataset_ingest_time_seconds"] = round(t_ingest, 4)
        results["dataset_grid_shape"] = [int(s) for s in ds_base["sst"].shape]
        print(f"[1/7] Ingestion & assembly ({num_days} days, 40x40 cells): {t_ingest:.4f}s")

        # 2. Representation Construction Timings
        print("[2/7] Benchmarking Representation Construction...")
        t0 = time.perf_counter()
        reg_0, _, _ = compute_regional_sst_series(ds_base)
        t_rep0 = time.perf_counter() - t0

        t0 = time.perf_counter()
        aggregate_temporal_resolution(ds_base, target_freq="weekly", min_valid_frac=0.50)
        t_rep1 = time.perf_counter() - t0

        t0 = time.perf_counter()
        aggregate_temporal_resolution(ds_base, target_freq="monthly", min_valid_frac=0.50)
        t_rep2 = time.perf_counter() - t0

        t0 = time.perf_counter()
        coarsen_spatial_representation(ds_base, target_res=0.50, min_valid_fraction=0.50)
        t_rep3 = time.perf_counter() - t0

        t0 = time.perf_counter()
        coarsen_spatial_representation(ds_base, target_res=1.00, min_valid_fraction=0.50)
        t_rep4 = time.perf_counter() - t0

        results["representation_timings_seconds"] = {
            "REP_0_regional_daily": round(t_rep0, 4),
            "REP_1_weekly_aggregation": round(t_rep1, 4),
            "REP_2_monthly_aggregation": round(t_rep2, 4),
            "REP_3_spatial_0_50_coarsening": round(t_rep3, 4),
            "REP_4_spatial_1_00_coarsening": round(t_rep4, 4),
            "total_construction_time": round(t_rep0 + t_rep1 + t_rep2 + t_rep3 + t_rep4, 4),
        }
        print(f"      Total representation construction: {results['representation_timings_seconds']['total_construction_time']:.4f}s")

        # 3. Statistical Analysis Timings
        print("[3/7] Benchmarking Statistical Estimators...")
        min_obs = min(30, max(4, num_days // 12))
        fitter = HarmonicRegression(min_observations=min_obs)
        t_series = (
            (pd.to_datetime(ds_base["time"].values) - pd.to_datetime(ds_base["time"].values[0])).total_seconds()
            / (365.25 * 86400.0)
        )
        y_reg = reg_0.values

        t0 = time.perf_counter()
        fitter.fit_single_series(t_series, y_reg)
        t_fit = time.perf_counter() - t0

        t0 = time.perf_counter()
        fit_harmonic_regression_with_hac(y_reg, timestamps=pd.to_datetime(ds_base["time"].values), cadence="daily")
        t_hac = time.perf_counter() - t0

        t0 = time.perf_counter()
        run_moving_block_bootstrap(
            y_reg,
            timestamps=pd.to_datetime(ds_base["time"].values),
            n_replications=100,
            random_seed=42,
            min_observations=min_obs,
        )
        t_boot = time.perf_counter() - t0

        results["statistical_timings_seconds"] = {
            "harmonic_regression_1d": round(t_fit, 6),
            "hac_inference_daily": round(t_hac, 4),
            "moving_block_bootstrap_b100": round(t_boot, 4),
        }
        print(f"      HAC inference: {t_hac:.4f}s | Bootstrap (B=100): {t_boot:.4f}s")

        # 4. End-to-End Execution: Sequential vs Parallel
        print("[4/7] Benchmarking End-to-End Experiment Pipeline (Sequential vs Parallel)...")
        spec = AnalysisSpecification(bootstrap_replications=bootstrap_replications, min_observations=min_obs)
        manifest_seq = build_experiment_manifest(
            name="Benchmark Sequential",
            start_date=start_date,
            end_date=end_date,
            lat_min=5.125,
            lat_max=14.875,
            lon_min=80.125,
            lon_max=89.875,
            analysis_spec=spec,
        )
        if managed_db:
            _cleanup_sqlite_sidecars(resolved_db)

        bench_db_conn = ExperimentDatabase(db_path=resolved_db, artifact_dir=resolved_art)
        runner_seq = ExperimentRunner(db=bench_db_conn, artifact_dir=resolved_art, parallel_service=None)
        t0 = time.perf_counter()
        runner_seq.run_experiment(manifest_seq, ds_base)
        t_seq = time.perf_counter() - t0

        manifest_par = build_experiment_manifest(
            name="Benchmark Parallel",
            start_date=start_date,
            end_date=end_date,
            lat_min=5.125,
            lat_max=14.875,
            lon_min=80.125,
            lon_max=89.875,
            analysis_spec=spec,
        )
        with ParallelComputeService(max_workers=4) as parallel_svc:
            runner_par = ExperimentRunner(
                db=ExperimentDatabase(db_path=resolved_db, artifact_dir=resolved_art),
                artifact_dir=resolved_art,
                parallel_service=parallel_svc,
            )
            t0 = time.perf_counter()
            runner_par.run_experiment(manifest_par, ds_base)
            t_par = time.perf_counter() - t0

        speedup = t_seq / t_par if t_par > 0 else 1.0
        results["end_to_end_pipeline"] = {
            "sequential_duration_seconds": round(t_seq, 2),
            "parallel_duration_seconds": round(t_par, 2),
            "speedup_factor": round(speedup, 2),
            "bootstrap_replications": int(bootstrap_replications),
        }
        print(f"      Sequential: {t_seq:.2f}s | Parallel (4 workers): {t_par:.2f}s | Speedup: {speedup:.2f}x")

        # 5. Memory Profiling
        current_mem, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        results["memory_profiling_mb"] = {
            "current_memory_mb": round(current_mem / (1024 * 1024), 2),
            "peak_memory_mb": round(peak_mem / (1024 * 1024), 2),
        }
        print(f"[5/7] Peak memory allocation during pipeline: {results['memory_profiling_mb']['peak_memory_mb']:.2f} MB")

        # 6. Authenticated REST API Latency Benchmarks
        print("[6/7] Benchmarking FastAPI Endpoint Response Times...")
        ephem_key = f"bench-{secrets.token_hex(12)}"
        os.environ["OCEANX_DB_PATH"] = str(resolved_db)
        os.environ["OCEANX_ARTIFACT_DIR"] = str(resolved_art)
        os.environ["OCEANX_API_KEYS"] = f"{ephem_key}:tenant_alpha:researcher"
        exp_routes.reset_orchestration_service()

        latencies = {}
        endpoints = [
            ("GET /api/v1/health", "/api/v1/health", "GET", None),
            ("GET /api/v1/dataset/info", "/api/v1/dataset/info", "GET", None),
            ("GET /api/v1/dataset/coverage", "/api/v1/dataset/coverage", "GET", None),
            ("GET /api/v1/dataset/grid-sample", "/api/v1/dataset/grid-sample", "GET", None),
            ("GET /api/v1/representations", "/api/v1/representations", "GET", None),
            ("GET /api/v1/experiments", "/api/v1/experiments", "GET", None),
        ]

        auth_headers = {"X-API-Key": ephem_key, "X-Tenant-ID": "tenant_alpha"}
        with TestClient(create_app(), headers=auth_headers) as client:
            for label, path, _method, _body in endpoints:
                times = []
                r = None
                for _ in range(5):  # 5 warm-up and measurement iterations
                    t0 = time.perf_counter()
                    r = client.get(path)
                    times.append(time.perf_counter() - t0)
                latencies[label] = {
                    "mean_ms": round(float(np.mean(times) * 1000.0), 2),
                    "p95_ms": round(float(np.percentile(times, 95) * 1000.0), 2),
                    "status_code": r.status_code if r is not None else 0,
                }

        results["api_latencies"] = latencies
        for label, metrics in latencies.items():
            print(f"      {label}: {metrics['mean_ms']} ms (status {metrics['status_code']})")

        print("=" * 70)
        print("BENCHMARK COMPLETED SUCCESSFULLY")
        print("=" * 70)

        resolved_out.parent.mkdir(parents=True, exist_ok=True)
        with open(resolved_out, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        print(f"Benchmark results archived to: {resolved_out}")

        return results
    finally:
        if tracemalloc.is_tracing():
            tracemalloc.stop()
        try:
            exp_routes.reset_orchestration_service()
        except Exception:
            pass
        for k, v in prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        gc.collect()
        if managed_db:
            _cleanup_sqlite_sidecars(resolved_db)
        if managed_art and resolved_art.exists():
            shutil.rmtree(resolved_art, ignore_errors=True)
        if tmp_dir_obj is not None:
            tmp_dir_obj.cleanup()


def main() -> None:
    parser = argparse.ArgumentParser(description="OceanX Scientific Performance Benchmark Suite")
    parser.add_argument("--db-path", type=Path, default=None, help="Isolated SQLite DB path (defaults to temp dir)")
    parser.add_argument("--artifact-dir", type=Path, default=None, help="Isolated artifact dir (defaults to temp dir)")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=f"Optional JSON output path (defaults to {DEFAULT_OUTPUT_PATH.as_posix()})",
    )
    parser.add_argument("--num-days", type=int, default=1826, help="Synthetic grid time span in days (default: 1826)")
    parser.add_argument("--bootstrap-reps", type=int, default=30, help="Bootstrap replications for pipeline benchmark (default: 30)")
    args = parser.parse_args()
    benchmark_all(
        db_path=args.db_path,
        artifact_dir=args.artifact_dir,
        output_path=args.output,
        num_days=args.num_days,
        bootstrap_replications=args.bootstrap_reps,
    )


if __name__ == "__main__":
    main()
