"""
Production Runtime & Memory Benchmark for Authoritative Seasonal Sieve Bootstrap (B=999).
Measures wall-clock latency and peak tracemalloc memory across:
1. Direct engine call (`run_null_imposed_sieve_bootstrap`) on daily 2-year (N=730) and 5-year (N=1826) series.
2. `HarmonicRegression.fit_single_series` with B=999 vs diagnostic disabled.
3. `HarmonicRegression.fit` on a realistic 3D spatial grid (40x40 Bay of Bengal dimensions, 2-year & 5-year) to verify regional-only overhead.
4. Full `ExperimentRunner.run_experiment` 5-representation E2E pipeline on an 8x8 2-year and 5-year dataset with B=999 vs diagnostic disabled.
"""

import json
from pathlib import Path
import sys
import tempfile
import time
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import pandas as pd
import xarray as xr

from oceanx.oceanx_engine.analysis.seasonal_bootstrap import run_null_imposed_sieve_bootstrap
from oceanx.oceanx_engine.orchestration.contracts import AnalysisSpecification
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression, SOLAR_YEAR_DAYS


REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "docs" / "remediation" / "SEASONAL_PRODUCTION_BENCHMARK_RESULTS.json"


def make_daily_series(n_days: int, seed: int = 1001, add_semiannual: bool = True):
    dates = pd.date_range("2021-01-01", periods=n_days, freq="D")
    t_yr = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    rng = np.random.default_rng(seed)
    ar = np.zeros(n_days)
    for i in range(1, n_days):
        ar[i] = 0.50 * ar[i - 1] + rng.normal(0.0, 0.15)
    semi = 0.25 * np.cos(4 * np.pi * t_yr) if add_semiannual else 0.0
    y = 28.0 + 0.06 * t_yr + 1.5 * np.cos(2 * np.pi * t_yr) + semi + ar
    return dates, t_yr, y


def measure_call(fn):
    tracemalloc.start()
    t0 = time.perf_counter()
    res = fn()
    dt = time.perf_counter() - t0
    current_bytes, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return res, {
        "wall_time_ms": round(dt * 1000.0, 2),
        "wall_time_s": round(dt, 4),
        "peak_tracemalloc_mb": round(peak_bytes / (1024 * 1024), 3),
        "current_tracemalloc_mb": round(current_bytes / (1024 * 1024), 3),
    }


def main():
    results = {
        "benchmark_config": {
            "diagnostic_method": "sieve_bootstrap",
            "bootstrap_replications": 4999,
            "seed": 42,
        },
        "engine_direct": {},
        "harmonic_single_series": {},
        "harmonic_spatial_grid": {},
        "experiment_runner_e2e": {},
    }

    # 1. Direct engine call: N=730 (2-year) and N=1826 (5-year)
    for label, n_days in [("2yr_730d", 730), ("5yr_1826d", 1826)]:
        dates, t_yr, y = make_daily_series(n_days)
        # Warm-up small call to avoid lazy import skew on first measurement
        if label == "2yr_730d":
            _ = run_null_imposed_sieve_bootstrap(t_yr, y, timestamps=dates, n_bootstraps=19, random_seed=42)
        diag, perf = measure_call(
            lambda t=t_yr, val=y, ts=dates: run_null_imposed_sieve_bootstrap(
                t, val, timestamps=ts, n_bootstraps=4999, random_seed=42
            )
        )
        perf["status"] = diag["status"]
        perf["p_value"] = diag["p_value"]
        perf["mc_p_value_se"] = diag["mc_p_value_se"]
        perf["p_value_resolution"] = diag["p_value_resolution"]
        perf["estimated_ar_order"] = diag["estimated_ar_order"]
        results["engine_direct"][label] = perf

    # 2. HarmonicRegression.fit_single_series with B=4999 vs disabled
    for label, n_days in [("2yr_730d", 730), ("5yr_1826d", 1826)]:
        dates, t_yr, y = make_daily_series(n_days)
        reg_on = HarmonicRegression(evaluate_seasonal_diagnostic=True, diagnostic_bootstraps=4999, diagnostic_random_seed=42)
        reg_off = HarmonicRegression(evaluate_seasonal_diagnostic=False)
        res_on, perf_on = measure_call(lambda r=reg_on, t=t_yr, val=y, ts=dates: r.fit_single_series(t, val, origin=ts[0]))
        res_off, perf_off = measure_call(lambda r=reg_off, t=t_yr, val=y, ts=dates: r.fit_single_series(t, val, origin=ts[0]))
        results["harmonic_single_series"][label] = {
            "diagnostic_on_b4999": {**perf_on, "status": res_on["seasonal_diagnostic"]["status"]},
            "diagnostic_off": {**perf_off, "status": res_off["seasonal_diagnostic"]["status"]},
            "diagnostic_overhead_ms": round(perf_on["wall_time_ms"] - perf_off["wall_time_ms"], 2),
        }

    # 3. HarmonicRegression.fit on 40x40 spatial grid (2yr_730d)
    dates, t_yr, y_1d = make_daily_series(730)
    lats_40 = np.linspace(5.125, 14.875, 40)
    lons_40 = np.linspace(80.125, 89.875, 40)
    rng_grid = np.random.default_rng(77)
    sst_40 = np.broadcast_to(y_1d[:, None, None], (len(dates), 40, 40)).copy()
    sst_40 += rng_grid.normal(0.0, 0.02, size=sst_40.shape)
    da_40 = xr.DataArray(
        sst_40,
        dims=("time", "lat", "lon"),
        coords={"time": dates, "lat": lats_40, "lon": lons_40},
        name="sst",
    )
    reg_on = HarmonicRegression(evaluate_seasonal_diagnostic=True, diagnostic_bootstraps=4999, diagnostic_random_seed=42)
    reg_off = HarmonicRegression(evaluate_seasonal_diagnostic=False)
    ds_on, perf_grid_on = measure_call(lambda: reg_on.fit(da_40))
    ds_off, perf_grid_off = measure_call(lambda: reg_off.fit(da_40))
    # Regional 1D diagnostic on the 40x40 grid mean (mirrors ExperimentRunner)
    da_reg = da_40.mean(dim=("lat", "lon"))
    ds_reg_on, perf_reg_on = measure_call(lambda: reg_on.fit(da_reg))
    results["harmonic_spatial_grid"]["40x40_2yr_730d"] = {
        "grid_fit_diagnostic_on_b4999": perf_grid_on,
        "grid_fit_diagnostic_off": perf_grid_off,
        "regional_1d_fit_b4999": perf_reg_on,
        "status": ds_reg_on.attrs.get("seasonal_diagnostic_status"),
        "p_value": ds_reg_on.attrs.get("seasonal_diagnostic_p_value"),
    }

    # 4. ExperimentRunner E2E (8x8 grid, 2yr_730d & 5yr_1826d) with B=4999 vs disabled
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_root = Path(tmp)
        for label, n_days, end_str in [
            ("2yr_730d", 730, "2022-12-31"),
            ("5yr_1826d", 1826, "2025-12-31"),
        ]:
            dates, t_yr, y_1d = make_daily_series(n_days)
            lats = np.arange(5.125, 7.0, 0.25)
            lons = np.arange(80.125, 82.0, 0.25)
            sst = np.broadcast_to(y_1d[:, None, None], (n_days, len(lats), len(lons))).copy()
            sst[:, 1, 1] += 0.01
            ds = xr.Dataset(
                {"sst": (("time", "lat", "lon"), sst)},
                coords={"time": dates, "lat": lats, "lon": lons},
                attrs={"is_synthetic": 1},
            )
            e2e_pair = {}
            for flag in [True, False]:
                sub = tmp_root / f"{label}_{flag}"
                db = ExperimentDatabase(db_path=sub / "exp.db", artifact_dir=sub / "art")
                runner = ExperimentRunner(db=db, artifact_dir=sub / "art", global_seed=42)
                spec = AnalysisSpecification(
                    min_observations=15,
                    bootstrap_replications=100,
                    model_specification="model_a",
                    evaluate_seasonal_diagnostic=flag,
                    seasonal_diagnostic_bootstraps=4999,
                    seasonal_diagnostic_seed=42,
                )
                manifest = build_experiment_manifest(
                    experiment_id=f"bench_{label}_{flag}",
                    name=f"Benchmark {label} {flag}",
                    start_date="2021-01-01",
                    end_date=end_str,
                    lat_min=5.0,
                    lat_max=7.0,
                    lon_min=80.0,
                    lon_max=82.0,
                    analysis_spec=spec,
                )
                exp_res, perf = measure_call(lambda r=runner, m=manifest, d=ds: r.run_experiment(manifest=m, baseline_ds=d))
                perf["lifecycle_state"] = exp_res.summary.lifecycle_state.value
                perf["rep0_diag_status"] = exp_res.representations["REP_0"].coverage_diagnostics["seasonal_diagnostic"]["status"]
                e2e_pair["diagnostic_on_b4999" if flag else "diagnostic_off"] = perf
            e2e_pair["diagnostic_overhead_ms"] = round(
                e2e_pair["diagnostic_on_b4999"]["wall_time_ms"] - e2e_pair["diagnostic_off"]["wall_time_ms"], 2
            )
            results["experiment_runner_e2e"][label] = e2e_pair

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as fp:
        json.dump(results, fp, indent=2)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
