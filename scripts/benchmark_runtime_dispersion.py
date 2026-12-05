"""
OceanX V2 — Definitive Runtime Dispersion Benchmark for Method B (Common-Calendar MBB).

Executes:
1. 10 warm-up iterations (strictly excluded from timing metrics).
2. 200 measured iterations for B = 500 bootstrap replications.
3. 100 measured iterations for B = 200 bootstrap replications.
4. Comprehensive end-to-end Method B pipeline:
   - Data ingestion & array preparation
   - Initial daily harmonic OLS fit & residual extraction
   - Politis-White automated optimal block length selection
   - Segment parsing & circular block pool construction
   - Multi-scale resampling loop (B resamples)
   - Bivariate trend estimation, discrepancy calculation & SE standard deviation
5. Preserves all raw timing observations for independent distribution auditing.
"""

import json
import os
import sys
import time
from typing import Any, Dict, List

# Ensure repository root is on PYTHONPATH
sys.path.insert(0, os.path.abspath("."))

import numpy as np
import pandas as pd

from oceanx.oceanx_engine.analysis.bootstrap import (
    build_contiguous_mbb_block_pool,
    identify_contiguous_segments,
    select_politis_white_block_length,
)


def load_canonical_data():
    """Load canonical 5-year NOAA OISST daily time series (2021-01-01 to 2025-12-31)."""
    ts_path = "data/artifacts/tenant_alpha/exp_noaa_oisst_20210101_20251231/REP_0_regional_timeseries.json"
    with open(ts_path, "r") as f:
        df0 = pd.DataFrame(json.load(f))
    df0["date"] = pd.to_datetime(df0["date"])
    df0 = df0.set_index("date")
    return df0


def run_benchmark_suite(n_runs_b500: int = 200, n_runs_b200: int = 100, n_warmup: int = 10) -> Dict[str, Any]:
    print("=" * 80)
    print("STARTING DEFINITIVE METHOD B RUNTIME DISPERSION BENCHMARK")
    print(f"Configurations: B=500 ({n_runs_b500} runs), B=200 ({n_runs_b200} runs), Warm-ups: {n_warmup}")
    print("=" * 80)

    # 1. Base time coordinate & operator setup
    df0 = load_canonical_data()
    y_raw = df0["regional_sst"].to_numpy(dtype=np.float64)
    dates = pd.DatetimeIndex(df0.index)
    origin = dates[0]
    n_days = len(y_raw)
    t_d = ((dates - origin).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)

    omega = 2.0 * np.pi
    X_d = np.column_stack([np.ones_like(t_d), t_d, np.cos(omega * t_d), np.sin(omega * t_d)])

    # Weekly design & operator
    dummy = pd.Series(np.arange(n_days, dtype=float), index=dates)
    w_res = dummy.resample("W-MON", closed="left", label="left")
    A_w = np.zeros((len(w_res), n_days), dtype=np.float64)
    w_dates = []
    for i, (k, grp) in enumerate(w_res):
        idx = [dates.get_loc(d) for d in grp.index]
        A_w[i, idx] = 1.0 / len(idx)
        w_dates.append(k)
    t_w = ((pd.DatetimeIndex(w_dates) - origin).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
    X_w = np.column_stack([np.ones_like(t_w), t_w, np.cos(omega * t_w), np.sin(omega * t_w)])

    # Monthly design & operator
    m_res = dummy.resample("MS", closed="left", label="left")
    A_m = np.zeros((len(m_res), n_days), dtype=np.float64)
    m_dates = []
    for i, (k, grp) in enumerate(m_res):
        idx = [dates.get_loc(d) for d in grp.index]
        A_m[i, idx] = 1.0 / len(idx)
        m_dates.append(k)
    t_m = ((pd.DatetimeIndex(m_dates) - origin).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
    X_m = np.column_stack([np.ones_like(t_m), t_m, np.cos(omega * t_m), np.sin(omega * t_m)])

    def execute_single_pipeline(B: int, iteration_id: int) -> Dict[str, float]:
        """Execute complete un-cached pipeline for Method B."""
        t_start = time.perf_counter()

        # Step 1: Harmonic OLS fit on daily observations
        t_fit_start = time.perf_counter()
        P_d = np.linalg.pinv(X_d)
        beta_0 = P_d @ y_raw
        res_d = y_raw - (X_d @ beta_0)
        t_fit_end = time.perf_counter()

        # Step 2: Politis-White automated optimal block length
        t_pw_start = time.perf_counter()
        b_len = select_politis_white_block_length(res_d, timestamps=dates)
        t_pw_end = time.perf_counter()

        # Step 3: Contiguous segment identification & pool construction
        t_pool_start = time.perf_counter()
        segments = identify_contiguous_segments(y_raw, dates)
        l_max = max((e - s + 1 for s, e in segments), default=0)
        b_len = max(2, min(b_len, l_max))
        pool = build_contiguous_mbb_block_pool(res_d, segments, b_len)
        n_blocks = len(pool)
        t_pool_end = time.perf_counter()

        # Step 4: Bootstrap resampling & multi-scale bivariate estimation
        t_resample_start = time.perf_counter()
        P_w = np.linalg.pinv(X_w)
        P_m = np.linalg.pinv(X_m)
        w_0 = P_d[1, :]
        w_1 = A_w.T @ P_w[1, :]
        w_2 = A_m.T @ P_m[1, :]

        # Deterministic seed per iteration for exact reproducibility
        rng = np.random.default_rng(20261121 + iteration_id)
        K = int(np.ceil(n_days / b_len))
        b_del_w = []
        b_del_m = []

        for _ in range(B):
            draws = rng.integers(0, n_blocks, size=K)
            res_star = pool[draws].reshape(-1)[:n_days]
            y_star = (X_d @ beta_0) + res_star
            t0_star = w_0 @ y_star
            t1_star = w_1 @ y_star
            t2_star = w_2 @ y_star
            b_del_w.append(t1_star - t0_star)
            b_del_m.append(t2_star - t0_star)

        se_weekly = float(np.std(b_del_w, ddof=1))
        se_monthly = float(np.std(b_del_m, ddof=1))
        t_resample_end = time.perf_counter()

        t_total_end = time.perf_counter()

        return {
            "total_ms": (t_total_end - t_start) * 1000.0,
            "fit_ms": (t_fit_end - t_fit_start) * 1000.0,
            "pw_ms": (t_pw_end - t_pw_start) * 1000.0,
            "pool_ms": (t_pool_end - t_pool_start) * 1000.0,
            "resample_ms": (t_resample_end - t_resample_start) * 1000.0,
            "se_weekly": se_weekly,
            "se_monthly": se_monthly,
            "b_len": int(b_len),
        }

    # -------------------------------------------------------------------------
    # Warm-up phase (strictly unmeasured)
    # -------------------------------------------------------------------------
    print(f"Executing {n_warmup} warm-up iterations (discarded from metrics)...")
    for w in range(n_warmup):
        execute_single_pipeline(B=500, iteration_id=-w)

    # -------------------------------------------------------------------------
    # Benchmark B = 500
    # -------------------------------------------------------------------------
    print(f"\nBenchmarking B = 500 across {n_runs_b500} measured iterations...")
    runs_b500 = [execute_single_pipeline(B=500, iteration_id=i) for i in range(n_runs_b500)]
    totals_500 = np.array([r["total_ms"] for r in runs_b500])
    fits_500 = np.array([r["fit_ms"] for r in runs_b500])
    pws_500 = np.array([r["pw_ms"] for r in runs_b500])
    pools_500 = np.array([r["pool_ms"] for r in runs_b500])
    resamples_500 = np.array([r["resample_ms"] for r in runs_b500])

    stats_500 = {
        "B": 500,
        "n_runs": n_runs_b500,
        "median_ms": float(np.median(totals_500)),
        "mean_ms": float(np.mean(totals_500)),
        "std_ms": float(np.std(totals_500, ddof=1)),
        "iqr_ms": float(np.percentile(totals_500, 75) - np.percentile(totals_500, 25)),
        "q25_ms": float(np.percentile(totals_500, 25)),
        "q75_ms": float(np.percentile(totals_500, 75)),
        "min_ms": float(np.min(totals_500)),
        "max_ms": float(np.max(totals_500)),
        "p95_ms": float(np.percentile(totals_500, 95)),
        "mean_fit_ms": float(np.mean(fits_500)),
        "mean_pw_ms": float(np.mean(pws_500)),
        "mean_pool_ms": float(np.mean(pools_500)),
        "mean_resample_ms": float(np.mean(resamples_500)),
        "raw_totals_ms": [float(x) for x in totals_500],
    }

    # -------------------------------------------------------------------------
    # Benchmark B = 200
    # -------------------------------------------------------------------------
    print(f"Benchmarking B = 200 across {n_runs_b200} measured iterations...")
    runs_b200 = [execute_single_pipeline(B=200, iteration_id=1000 + i) for i in range(n_runs_b200)]
    totals_200 = np.array([r["total_ms"] for r in runs_b200])
    fits_200 = np.array([r["fit_ms"] for r in runs_b200])
    pws_200 = np.array([r["pw_ms"] for r in runs_b200])
    pools_200 = np.array([r["pool_ms"] for r in runs_b200])
    resamples_200 = np.array([r["resample_ms"] for r in runs_b200])

    stats_200 = {
        "B": 200,
        "n_runs": n_runs_b200,
        "median_ms": float(np.median(totals_200)),
        "mean_ms": float(np.mean(totals_200)),
        "std_ms": float(np.std(totals_200, ddof=1)),
        "iqr_ms": float(np.percentile(totals_200, 75) - np.percentile(totals_200, 25)),
        "q25_ms": float(np.percentile(totals_200, 25)),
        "q75_ms": float(np.percentile(totals_200, 75)),
        "min_ms": float(np.min(totals_200)),
        "max_ms": float(np.max(totals_200)),
        "p95_ms": float(np.percentile(totals_200, 95)),
        "mean_fit_ms": float(np.mean(fits_200)),
        "mean_pw_ms": float(np.mean(pws_200)),
        "mean_pool_ms": float(np.mean(pools_200)),
        "mean_resample_ms": float(np.mean(resamples_200)),
        "raw_totals_ms": [float(x) for x in totals_200],
    }

    results = {
        "environment": {
            "platform": sys.platform,
            "python_version": sys.version,
            "n_days": n_days,
            "study_period": "2021-01-01 to 2025-12-31",
            "n_warmup": n_warmup,
        },
        "B500": stats_500,
        "B200": stats_200,
    }

    # Save to scratch and scripts
    os.makedirs("scratch", exist_ok=True)
    with open("scratch/runtime_benchmark_results.json", "w") as f:
        json.dump(results, f, indent=2)

    print("\n" + "=" * 80)
    print("RUNTIME BENCHMARK REPORT (Definitive 200 Runs)")
    print("=" * 80)
    print(f"B=500: Median = {stats_500['median_ms']:.2f} ms | Mean = {stats_500['mean_ms']:.2f} ms ± {stats_500['std_ms']:.2f} ms")
    print(f"       IQR = {stats_500['iqr_ms']:.2f} ms [{stats_500['q25_ms']:.2f} ms - {stats_500['q75_ms']:.2f} ms]")
    print(f"       Min = {stats_500['min_ms']:.2f} ms | Max = {stats_500['max_ms']:.2f} ms | 95th %ile = {stats_500['p95_ms']:.2f} ms")
    print("-" * 80)
    print(f"B=200: Median = {stats_200['median_ms']:.2f} ms | Mean = {stats_200['mean_ms']:.2f} ms ± {stats_200['std_ms']:.2f} ms")
    print(f"       IQR = {stats_200['iqr_ms']:.2f} ms [{stats_200['q25_ms']:.2f} ms - {stats_200['q75_ms']:.2f} ms]")
    print(f"       Min = {stats_200['min_ms']:.2f} ms | Max = {stats_200['max_ms']:.2f} ms | 95th %ile = {stats_200['p95_ms']:.2f} ms")
    print("=" * 80)

    return results


if __name__ == "__main__":
    run_benchmark_suite(n_runs_b500=200, n_runs_b200=100, n_warmup=10)
