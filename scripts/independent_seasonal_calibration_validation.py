"""
Independent Statistical Calibration and Robustness Validation Programme for OceanX V2.
Authoritative Execution for Issue 1.3 (Prompt 2/3).

Role: Independent Statistical Validation Engineer
Repository: C:\\Users\\admin\\Desktop\\Mini-Project

Executes:
1. Frozen method configuration and predeclared calibration acceptance criteria.
2. Bootstrap replication count evaluation (B in {499, 999, 4999, 9999}) including memory & runtime.
3. Development null calibration (Seed: 12345, 2,000 replications across 22 scenarios).
4. Development alternative power, bias, and 95% CI coverage (1,000 replications across 36 conditions).
5. Independent holdout null calibration (Seed: 88812345, 2,000 replications across 22 scenarios).
6. Independent holdout alternative power, bias, and 95% CI coverage (1,000 replications across 36 conditions).
7. Complete persistence of machine-readable summary and raw trial JSON artifacts.
"""

import os
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["NUMEXPR_NUM_THREADS"] = "1"

from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time
import tracemalloc
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.analysis.seasonal_bootstrap import run_null_imposed_sieve_bootstrap
from oceanx.oceanx_engine.regression.harmonic import SOLAR_YEAR_DAYS


FROZEN_METHOD_CONFIG = {
    "algorithm": "null_imposed_sieve_bootstrap",
    "production_function": "oceanx.oceanx_engine.analysis.seasonal_bootstrap.run_null_imposed_sieve_bootstrap",
    "ar_order_selection": "normalized_aicc_per_observation_with_dof_variance_and_marriott_pope_bias_correction_p_0_to_6",
    "innovation_distribution": "centered_empirical_augmented_sieve_residuals",
    "burn_in_days": 200,
    "production_bootstrap_count_B": 999,
    "test_statistic": "nested_partial_F_obs_monotonic_discrepancy",
    "p_value_formula": "(1 + sum(I(F_star >= F_obs))) / (B + 1)",
    "significance_level_alpha": 0.01,
    "operational_min_semiannual_amplitude_degC": 0.05,
    "temporal_support_min_days": 365.25,
    "temporal_support_min_semiannual_cycles": 2.0,
    "contiguous_daily_ratio_min": 0.35,
    "max_spectral_radius": 0.80,
    "min_effective_sample_size": 60,
    "near_unit_root_spectral_radius": 0.98,
    "unmodeled_seasonal_lag_z_threshold": 3.9,
    "unmodeled_long_range_z_threshold": 1.65,
    "development_seed": 12345,
    "independent_holdout_seed": 99942137,
}

PREDECLARED_ACCEPTANCE_CRITERIA = {
    "nominal_alpha": 0.01,
    "practical_size_tolerance_abs": 0.005,
    "acceptable_conditional_type_i_range": [0.005, 0.015],
    "wilson_ci_confidence": 0.95,
    "min_null_replications_per_scenario": 2000,
    "min_alt_replications_per_condition": 1000,
    "require_separate_conditional_and_unconditional_reporting": True,
    "require_explicit_unsupported_domain_classification": True,
}


def wilson_ci(k: int, n: int, confidence: float = 0.95) -> Tuple[float, float]:
    """Calculate Wilson score interval for binomial proportion."""
    if n == 0:
        return 0.0, 0.0
    z = stats.norm.ppf(1.0 - (1.0 - confidence) / 2.0)
    p_hat = float(k) / float(n)
    denom = 1.0 + (z**2) / float(n)
    center = (p_hat + (z**2) / (2.0 * float(n))) / denom
    margin = (z / denom) * math.sqrt((p_hat * (1.0 - p_hat) / float(n)) + ((z**2) / (4.0 * (float(n) ** 2))))
    return max(0.0, center - margin), min(1.0, center + margin)


def simulate_disturbance_series(
    n_days: int,
    regime: str,
    param: Any,
    rng: np.random.Generator,
) -> np.ndarray:
    """Generate disturbance series according to specified data generating process (DGP)."""
    if regime == "white_noise":
        return rng.normal(0.0, 0.5, n_days)
    elif regime == "white_noise_student_t":
        df = 4.0
        scale = 0.5 * math.sqrt((df - 2.0) / df)
        return rng.standard_t(df, size=n_days) * scale
    elif regime == "ar1":
        phi = float(param)
        burn = 200
        shocks = rng.normal(0.0, 0.5, n_days + burn)
        out = np.zeros(n_days + burn)
        for t in range(1, n_days + burn):
            out[t] = phi * out[t - 1] + shocks[t]
        return out[burn:]
    elif regime == "ar2":
        p1, p2 = param
        burn = 200
        shocks = rng.normal(0.0, 0.5, n_days + burn)
        out = np.zeros(n_days + burn)
        for t in range(2, n_days + burn):
            out[t] = p1 * out[t - 1] + p2 * out[t - 2] + shocks[t]
        return out[burn:]
    elif regime == "ma1":
        theta = float(param)
        innov = rng.normal(0.0, 0.5, n_days + 1)
        return innov[1:] + theta * innov[:-1]
    elif regime == "arma11":
        p1, theta = param
        burn = 200
        innov = rng.normal(0.0, 0.5, n_days + burn)
        out = np.zeros(n_days + burn)
        for t in range(1, n_days + burn):
            out[t] = p1 * out[t - 1] + innov[t] + theta * innov[t - 1]
        return out[burn:]
    elif regime == "arma11_student_t":
        p1, theta = param
        df = 4.0
        scale = 0.5 * math.sqrt((df - 2.0) / df)
        burn = 200
        innov = rng.standard_t(df, size=n_days + burn) * scale
        out = np.zeros(n_days + burn)
        for t in range(1, n_days + burn):
            out[t] = p1 * out[t - 1] + innov[t] + theta * innov[t - 1]
        return out[burn:]
    elif regime == "heteroskedastic":
        innov = rng.normal(0.0, 0.5, n_days)
        t_coord = np.linspace(0.0, n_days / SOLAR_YEAR_DAYS, n_days)
        vol = 0.25 + 0.75 * (np.sin(2.0 * np.pi * t_coord) ** 2)
        out = np.zeros(n_days)
        for t in range(1, n_days):
            out[t] = 0.50 * out[t - 1] + vol[t] * innov[t]
        return out
    elif regime == "seasonal_ar":
        lag_s = int(param["lag"])
        Phi = float(param["phi"])
        burn = lag_s * 2
        total_len = n_days + burn
        innov = rng.normal(0.0, 0.5, total_len)
        out = np.zeros(total_len)
        for t in range(lag_s, total_len):
            out[t] = Phi * out[t - lag_s] + innov[t]
        return out[burn:]
    elif regime == "long_memory":
        d = float(param)
        K = 300
        weights = np.zeros(K + 1)
        weights[0] = 1.0
        for k in range(1, K + 1):
            weights[k] = weights[k - 1] * (k - 1.0 + d) / k
        burn = 300
        innov = rng.normal(0.0, 0.5, n_days + burn + K)
        full = np.convolve(innov, weights, mode="valid")
        return full[-n_days:]
    elif regime == "near_unit_root":
        phi = float(param)
        burn = 200
        shocks = rng.normal(0.0, 0.2, n_days + burn)
        out = np.zeros(n_days + burn)
        for t in range(1, n_days + burn):
            out[t] = phi * out[t - 1] + shocks[t]
        return out[burn:]
    raise ValueError(f"Unknown disturbance regime: {regime}")


def run_single_null_trial(args: Tuple) -> Dict[str, Any]:
    """Execute a single null hypothesis trial and emit complete raw audit record."""
    scenario_id, n_days, regime, param, has_missing, is_irregular, rep_idx, total_reps, trial_seed, n_boot = args
    rng = np.random.default_rng(trial_seed)

    eps = simulate_disturbance_series(n_days, regime, param, rng)

    if is_irregular:
        # Irregular observation grid with <35% consecutive daily steps (~20%)
        raw_days = np.sort(rng.choice(n_days * 5, size=n_days, replace=False))
        t = raw_days / SOLAR_YEAR_DAYS
    else:
        t = np.linspace(0.0, n_days / SOLAR_YEAR_DAYS, n_days)

    y = 20.0 + 0.15 * t + 1.5 * np.cos(2.0 * np.pi * t) + 1.0 * np.sin(2.0 * np.pi * t) + eps

    if has_missing:
        mask = rng.random(n_days) < 0.20
        y[mask] = np.nan

    n_valid = int(np.sum(np.isfinite(y)))
    t_span_days = float((np.max(t) - np.min(t)) * SOLAR_YEAR_DAYS) if len(t) > 1 else 0.0

    t0 = time.perf_counter()
    res = run_null_imposed_sieve_bootstrap(
        t=t,
        y=y,
        alpha=0.01,
        min_semiannual_amplitude=0.05,
        max_spectral_radius=0.80,
        n_bootstraps=n_boot,
        random_seed=trial_seed + 1,
        period_days=SOLAR_YEAR_DAYS,
    )
    runtime_sec = time.perf_counter() - t0

    status = res["status"]
    is_eval = status in ("PASSED", "POTENTIAL_MISSPECIFICATION_DETECTED")
    p_val = res.get("p_value")
    is_p_reject = (p_val < 0.01) if p_val is not None else False
    is_op_flag = (status == "POTENTIAL_MISSPECIFICATION_DETECTED")
    is_inconc = status.startswith("INCONCLUSIVE")

    return {
        "scenario_id": scenario_id,
        "dgp_parameters": {"regime": regime, "param": param, "has_missing": has_missing, "is_irregular": is_irregular, "true_semiannual_amp": 0.0},
        "sample_size": n_valid,
        "temporal_duration_days": round(t_span_days, 2),
        "random_seed": trial_seed,
        "replication_index": rep_idx,
        "replication_count": total_reps,
        "bootstrap_count": n_boot,
        "test_statistic": res.get("f_stat"),
        "p_value": p_val,
        "diagnostic_status": status,
        "selected_ar_order": res.get("estimated_ar_order"),
        "ar_coefficients": res.get("ar_coefficients", []),
        "stationarity_diagnostics": {
            "spectral_radius": res.get("spectral_radius"),
            "effective_sample_size": res.get("effective_sample_size"),
            "estimated_phi": res.get("estimated_phi"),
            "innovation_autocorr_lag1": res.get("innovation_autocorr_lag1"),
        },
        "runtime_seconds": round(runtime_sec, 6),
        "failure_reasons": res.get("failure_reasons", []),
        # Compact flags for aggregation
        "is_evaluated": is_eval,
        "p_rejected": is_p_reject,
        "op_flagged": is_op_flag,
        "is_inconclusive": is_inconc,
        "amplitude": res.get("semiannual_amplitude"),
        "noise_floor_adjusted_amplitude": res.get("noise_floor_adjusted_amplitude"),
    }


def run_single_alternative_trial(args: Tuple) -> Dict[str, Any]:
    """Execute a single alternative hypothesis trial and emit complete raw audit record."""
    scenario_id, n_days, amp_true, phase_true, phi, rep_idx, total_reps, trial_seed, n_boot = args
    rng = np.random.default_rng(trial_seed)

    regime = "white_noise" if phi == 0.0 else "ar1"
    eps = simulate_disturbance_series(n_days, regime, phi, rng)
    t = np.linspace(0.0, n_days / SOLAR_YEAR_DAYS, n_days)

    y = (
        20.0
        + 0.15 * t
        + 1.5 * np.cos(2.0 * np.pi * t)
        + 1.0 * np.sin(2.0 * np.pi * t)
        + amp_true * np.cos(4.0 * np.pi * t - phase_true)
        + eps
    )
    t_span_days = float((np.max(t) - np.min(t)) * SOLAR_YEAR_DAYS)

    t0 = time.perf_counter()
    res = run_null_imposed_sieve_bootstrap(
        t=t,
        y=y,
        alpha=0.01,
        min_semiannual_amplitude=0.05,
        max_spectral_radius=0.80,
        n_bootstraps=n_boot,
        random_seed=trial_seed + 1,
        period_days=SOLAR_YEAR_DAYS,
    )
    runtime_sec = time.perf_counter() - t0

    status = res["status"]
    is_eval = status in ("PASSED", "POTENTIAL_MISSPECIFICATION_DETECTED")
    p_val = res.get("p_value")
    is_p_reject = (p_val < 0.01) if p_val is not None else False
    is_op_flag = (status == "POTENTIAL_MISSPECIFICATION_DETECTED")
    is_inconc = status.startswith("INCONCLUSIVE")
    amp_est = res.get("semiannual_amplitude")
    adj_amp = res.get("noise_floor_adjusted_amplitude")
    se_amp = res.get("semiannual_amplitude_se")

    ci_covers = False
    if se_amp is not None and adj_amp is not None and se_amp > 0:
        ci_low = adj_amp - 1.96 * se_amp
        ci_high = adj_amp + 1.96 * se_amp
        ci_covers = bool(ci_low <= amp_true <= ci_high)

    return {
        "scenario_id": scenario_id,
        "dgp_parameters": {"regime": regime, "phi": phi, "true_semiannual_amp": amp_true, "phase_rad": round(phase_true, 4)},
        "sample_size": n_days,
        "temporal_duration_days": round(t_span_days, 2),
        "random_seed": trial_seed,
        "replication_index": rep_idx,
        "replication_count": total_reps,
        "bootstrap_count": n_boot,
        "test_statistic": res.get("f_stat"),
        "p_value": p_val,
        "diagnostic_status": status,
        "selected_ar_order": res.get("estimated_ar_order"),
        "ar_coefficients": res.get("ar_coefficients", []),
        "stationarity_diagnostics": {
            "spectral_radius": res.get("spectral_radius"),
            "effective_sample_size": res.get("effective_sample_size"),
            "estimated_phi": res.get("estimated_phi"),
            "innovation_autocorr_lag1": res.get("innovation_autocorr_lag1"),
        },
        "runtime_seconds": round(runtime_sec, 6),
        "failure_reasons": res.get("failure_reasons", []),
        # Compact flags for aggregation
        "is_evaluated": is_eval,
        "p_rejected": is_p_reject,
        "op_flagged": is_op_flag,
        "is_inconclusive": is_inconc,
        "amplitude_est": amp_est,
        "noise_floor_adjusted_amplitude": adj_amp,
        "se_amplitude": se_amp,
        "ci_covers": ci_covers,
    }


def evaluate_bootstrap_counts() -> Dict[str, Any]:
    """Evaluate resolution, Monte Carlo SE, stability, runtime, and peak memory for B in {499, 999, 4999, 9999}."""
    print("\n================================================================================", flush=True)
    print("SECTION 4: BOOTSTRAP REPLICATION COUNT AND MONTE CARLO PRECISION BENCHMARK", flush=True)
    print("================================================================================", flush=True)

    t = np.linspace(0, 2.0, 730)
    rng_fixed = np.random.default_rng(42)
    # Series with weak signal near alpha=0.01 rejection threshold
    y_bnd = 20.0 + 0.15 * t + 1.5 * np.cos(2 * np.pi * t) + 0.065 * np.cos(4 * np.pi * t) + rng_fixed.normal(0, 0.5, 730)

    b_candidates = [499, 999, 4999, 9999]
    eval_results = {}

    for B in b_candidates:
        resolution = 1.0 / (B + 1.0)
        se_mc_alpha01 = math.sqrt((0.01 * 0.99) / B)
        rel_mc_error = (se_mc_alpha01 / 0.01) * 100.0

        p_values = []
        runtimes = []
        n_repeats = 30
        tracemalloc.start()
        for rep in range(n_repeats):
            t0 = time.perf_counter()
            res = run_null_imposed_sieve_bootstrap(t, y_bnd, n_bootstraps=B, random_seed=1000 + rep)
            dt = time.perf_counter() - t0
            p_values.append(res["p_value"])
            runtimes.append(dt)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        mean_p = float(np.mean(p_values))
        std_p = float(np.std(p_values))
        min_p = float(np.min(p_values))
        max_p = float(np.max(p_values))
        rejections = sum(1 for p in p_values if p < 0.01)
        decision_stability = max(rejections, n_repeats - rejections) / n_repeats * 100.0
        mean_runtime_ms = float(np.mean(runtimes)) * 1000.0
        peak_mem_mb = peak_bytes / 1e6

        print(
            f"B={B:<5} | Res={resolution:.5f} | SE(0.01)={se_mc_alpha01:.4f} ({rel_mc_error:4.1f}%) | "
            f"p={mean_p:.4f}+-{std_p:.4f} | Agree={decision_stability:5.1f}% | Time={mean_runtime_ms:6.1f}ms | Mem={peak_mem_mb:6.2f}MB",
            flush=True,
        )

        eval_results[f"B_{B}"] = {
            "B": B,
            "resolution": resolution,
            "monte_carlo_se_at_alpha_01": round(se_mc_alpha01, 5),
            "relative_mc_error_percent": round(rel_mc_error, 2),
            "mean_p_value": round(mean_p, 5),
            "std_p_value": round(std_p, 5),
            "min_p_value": round(min_p, 5),
            "max_p_value": round(max_p, 5),
            "decision_stability_percent": round(decision_stability, 2),
            "mean_runtime_ms": round(mean_runtime_ms, 2),
            "peak_memory_mb": round(peak_mem_mb, 2),
        }

    return eval_results


def strip_agg_helpers(record: Dict[str, Any]) -> Dict[str, Any]:
    """Keep strictly the Section 7 required audit fields for raw JSON persistence."""
    return {
        "scenario_id": record["scenario_id"],
        "dgp_parameters": record["dgp_parameters"],
        "sample_size": record["sample_size"],
        "temporal_duration_days": record["temporal_duration_days"],
        "random_seed": record["random_seed"],
        "replication_index": record["replication_index"],
        "replication_count": record["replication_count"],
        "bootstrap_count": record["bootstrap_count"],
        "test_statistic": record["test_statistic"],
        "p_value": record["p_value"],
        "diagnostic_status": record["diagnostic_status"],
        "selected_ar_order": record["selected_ar_order"],
        "ar_coefficients": record["ar_coefficients"],
        "stationarity_diagnostics": record["stationarity_diagnostics"],
        "runtime_seconds": record["runtime_seconds"],
        "failure_reasons": record["failure_reasons"],
    }


def run_calibration_programme(
    seed: int,
    is_holdout: bool,
    executor: ProcessPoolExecutor,
    n_boot: int = 999,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Execute complete null calibration and alternative power programme using persistent executor."""
    sim_label = "INDEPENDENT_HOLDOUT" if is_holdout else "DEVELOPMENT"
    print(f"\n================================================================================", flush=True)
    print(f"RUNNING {sim_label} PROGRAMME (SEED: {seed}, B={n_boot})", flush=True)
    print(f"================================================================================", flush=True)

    t_start = time.time()

    null_scenarios = [
        ("White Noise (Gaussian)", 730, "white_noise", 0.0, False, False),
        ("White Noise (Student-t(4))", 730, "white_noise_student_t", 0.0, False, False),
        ("AR(1) phi=0.20", 730, "ar1", 0.20, False, False),
        ("AR(1) phi=0.50", 730, "ar1", 0.50, False, False),
        ("AR(1) phi=0.70", 730, "ar1", 0.70, False, False),
        ("AR(1) phi=0.80 (Boundary)", 730, "ar1", 0.80, False, False),
        ("AR(1) phi=0.85 (High Autocorr)", 730, "ar1", 0.85, False, False),
        ("AR(2) Benchmark (0.40, 0.20)", 730, "ar2", (0.40, 0.20), False, False),
        ("AR(2) Resonant (0.30, 0.30)", 730, "ar2", (0.30, 0.30), False, False),
        ("AR(2) Oscillatory (0.50, -0.40)", 730, "ar2", (0.50, -0.40), False, False),
        ("MA(1) theta=+0.40", 730, "ma1", 0.40, False, False),
        ("MA(1) theta=-0.40", 730, "ma1", -0.40, False, False),
        ("ARMA(1,1) Persistent (0.60, +0.30)", 730, "arma11", (0.60, 0.30), False, False),
        ("ARMA(1,1) Stable (0.40, -0.20)", 730, "arma11", (0.40, -0.20), False, False),
        ("ARMA(1,1) Student-t(4)", 730, "arma11_student_t", (0.40, 0.30), False, False),
        ("Heteroskedasticity (Seasonal Vol)", 730, "heteroskedastic", 0.0, False, False),
        ("Seasonal AR Lag-182 (Phi=0.25)", 730, "seasonal_ar", {"lag": 182, "phi": 0.25}, False, False),
        ("Seasonal AR Lag-365 (Phi=0.25)", 730, "seasonal_ar", {"lag": 365, "phi": 0.25}, False, False),
        ("Long-Memory Stress (ARFIMA d=0.35)", 730, "long_memory", 0.35, False, False),
        ("Near-Unit-Root Stress (phi=0.95)", 730, "near_unit_root", 0.95, False, False),
        ("Missing Observations (20% NaNs)", 730, "ar1", 0.50, True, False),
        ("Irregular Grid (<35% Consec)", 730, "ar1", 0.50, False, True),
        ("5-Year Duration Null (N=1826)", 1826, "ar1", 0.50, False, False),
    ]

    M_null = 2000
    M_alt = 1000
    raw_records: List[Dict[str, Any]] = []

    null_results = {}
    print(f"\n--- Running {len(null_scenarios)} Null Calibration Scenarios ({M_null} reps each) ---", flush=True)
    print(f"{'Scenario':<36} | {'Type I (Cond)':<15} | {'Wilson 95% CI':<16} | {'Uncond FA':<12} | {'Inconc Rate':<12} | {'Time':<6}", flush=True)
    print("-" * 112, flush=True)

    for s_idx, (name, n_days, regime, param, has_missing, is_irreg) in enumerate(null_scenarios):
        t_s = time.time()
        # Unique non-overlapping seed stride per scenario and trial
        base_seed = seed + s_idx * 100000
        args_list = [
            (name, n_days, regime, param, has_missing, is_irreg, i, M_null, base_seed + i * 23, n_boot)
            for i in range(M_null)
        ]
        trials = list(executor.map(run_single_null_trial, args_list, chunksize=100))

        n_eval = sum(1 for t in trials if t["is_evaluated"])
        n_p_rej = sum(1 for t in trials if t["p_rejected"])
        n_op_flag = sum(1 for t in trials if t["op_flagged"])
        n_inconc = sum(1 for t in trials if t["is_inconclusive"])

        cond_type_i = (n_p_rej / n_eval) if n_eval > 0 else 0.0
        uncond_p_fa = n_p_rej / M_null
        op_false_alarm = n_op_flag / M_null
        inconc_rate = n_inconc / M_null

        ci_low, ci_high = wilson_ci(n_p_rej, n_eval, 0.95)
        uncond_ci_low, uncond_ci_high = wilson_ci(n_p_rej, M_null, 0.95)

        orders = [t["selected_ar_order"] for t in trials if t["selected_ar_order"] is not None]
        order_counts = {int(p): int(orders.count(p)) for p in sorted(set(orders))}

        amp_list = [t["amplitude"] for t in trials if t.get("amplitude") is not None]
        adj_amp_list = [t["noise_floor_adjusted_amplitude"] for t in trials if t.get("noise_floor_adjusted_amplitude") is not None]
        mean_amp = round(float(np.mean(amp_list)), 4) if len(amp_list) > 0 else None
        mean_adj = round(float(np.mean(adj_amp_list)), 4) if len(adj_amp_list) > 0 else None
        mean_rt = round(float(np.mean([t["runtime_seconds"] for t in trials])) * 1000.0, 2)

        elapsed = time.time() - t_s
        print(
            f"{name:<36} | {cond_type_i*100:5.2f}% (N={n_eval:<4}) | [{ci_low*100:4.2f}%, {ci_high*100:4.2f}%] | "
            f"{uncond_p_fa*100:5.2f}% ({n_p_rej:<3}) | {inconc_rate*100:5.2f}% ({n_inconc:<4}) | {elapsed:5.1f}s",
            flush=True,
        )

        null_results[name] = {
            "n_replications": M_null,
            "n_evaluated": n_eval,
            "n_p_rejected": n_p_rej,
            "n_op_flagged": n_op_flag,
            "conditional_type_i_error": round(cond_type_i, 4),
            "wilson_ci_95": [round(ci_low, 4), round(ci_high, 4)],
            "unconditional_p_false_alarm_rate": round(uncond_p_fa, 4),
            "unconditional_wilson_ci_95": [round(uncond_ci_low, 4), round(uncond_ci_high, 4)],
            "unconditional_operational_false_alarm_rate": round(op_false_alarm, 4),
            "inconclusive_count": n_inconc,
            "inconclusive_rate": round(inconc_rate, 4),
            "ar_order_counts": order_counts,
            "mean_amplitude": mean_amp,
            "mean_adjusted_amplitude": mean_adj,
            "mean_trial_runtime_ms": mean_rt,
        }

        for t in trials:
            raw_records.append(strip_agg_helpers(t))

    # Alternative Scenarios (Power, Bias & Coverage)
    alt_amplitudes = [0.01, 0.03, 0.05, 0.10, 0.20, 0.35]
    alt_phis = [0.0, 0.30, 0.60]
    phases = [0.0, math.pi / 4.0, math.pi / 2.0, 3.0 * math.pi / 4.0]
    alt_results = {}

    print(f"\n--- Running Alternative Power, Bias & Coverage Programme ({M_alt} reps each) ---", flush=True)
    print(f"{'Amp':<6} | {'Phi':<5} | {'Dur':<6} | {'Power (p<0.01)':<15} | {'Op Flag':<9} | {'Mean Raw':<9} | {'Mean Adj':<9} | {'Adj Bias':<9} | {'CI Cov':<7}", flush=True)
    print("-" * 102, flush=True)

    c_idx = 0
    for dur_name, n_days in [("2-Year", 730), ("5-Year", 1826)]:
        alt_results[dur_name] = {}
        for phi in alt_phis:
            for amp in alt_amplitudes:
                c_idx += 1
                t_s = time.time()
                key = f"Amp_{amp:.2f}_Phi_{phi:.2f}"
                scenario_id = f"{dur_name}_{key}"
                base_seed = seed + 10000000 + c_idx * 100000
                args_list = [
                    (scenario_id, n_days, amp, phases[i % len(phases)], phi, i, M_alt, base_seed + i * 29, n_boot)
                    for i in range(M_alt)
                ]
                trials = list(executor.map(run_single_alternative_trial, args_list, chunksize=100))

                n_eval = sum(1 for t in trials if t["is_evaluated"])
                n_p_rej = sum(1 for t in trials if t["p_rejected"])
                n_op_flag = sum(1 for t in trials if t["op_flagged"])
                n_inconc = sum(1 for t in trials if t["is_inconclusive"])
                n_cov = sum(1 for t in trials if t["ci_covers"])

                power_p = (n_p_rej / n_eval) if n_eval > 0 else 0.0
                op_flag = n_op_flag / M_alt
                inconc_rate = n_inconc / M_alt
                cov_rate = (n_cov / n_eval) if n_eval > 0 else 0.0
                cov_ci_low, cov_ci_high = wilson_ci(n_cov, n_eval, 0.95)

                raw_amps = [t["amplitude_est"] for t in trials if t.get("amplitude_est") is not None]
                adj_amps = [t["noise_floor_adjusted_amplitude"] for t in trials if t.get("noise_floor_adjusted_amplitude") is not None]

                mean_raw = float(np.mean(raw_amps)) if len(raw_amps) > 0 else 0.0
                mean_adj = float(np.mean(adj_amps)) if len(adj_amps) > 0 else 0.0
                bias_raw = mean_raw - amp
                bias_adj = mean_adj - amp
                mean_rt = round(float(np.mean([t["runtime_seconds"] for t in trials])) * 1000.0, 2)

                alt_results[dur_name][key] = {
                    "true_amplitude": amp,
                    "phi": phi,
                    "duration_days": n_days,
                    "n_replications": M_alt,
                    "n_evaluated": n_eval,
                    "inconclusive_count": n_inconc,
                    "inconclusive_rate": round(inconc_rate, 4),
                    "power_p_value": round(power_p, 4),
                    "false_negative_rate": round(1.0 - power_p, 4),
                    "op_flagged_rate": round(op_flag, 4),
                    "mean_raw_amplitude": round(mean_raw, 4),
                    "raw_amplitude_bias": round(bias_raw, 4),
                    "mean_adjusted_amplitude": round(mean_adj, 4),
                    "adjusted_amplitude_bias": round(bias_adj, 4),
                    "coverage_rate_95": round(cov_rate, 4),
                    "coverage_wilson_ci_95": [round(cov_ci_low, 4), round(cov_ci_high, 4)],
                    "mean_trial_runtime_ms": mean_rt,
                }

                print(
                    f"{amp:<6.2f} | {phi:<5.2f} | {dur_name:<6} | {power_p*100:5.2f}% (N={n_eval:<4}) | "
                    f"{op_flag*100:5.2f}%  | {mean_raw:8.4f} | {mean_adj:8.4f} | {bias_adj:+8.4f} | {cov_rate*100:5.1f}%",
                    flush=True,
                )

                for t in trials:
                    raw_records.append(strip_agg_helpers(t))

    total_time = time.time() - t_start
    print(f"\n================================================================================", flush=True)
    print(f"{sim_label} PROGRAMME COMPLETED IN {total_time:.2f} SECONDS", flush=True)
    print(f"================================================================================", flush=True)

    summary = {
        "task_id": "OCEANX-ISSUE-1.3-P2-INDEPENDENT-VALIDATION",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "simulation_seed": seed,
        "is_holdout": is_holdout,
        "frozen_method_config": FROZEN_METHOD_CONFIG,
        "predeclared_acceptance_criteria": PREDECLARED_ACCEPTANCE_CRITERIA,
        "bootstrap_replications_B": n_boot,
        "total_elapsed_seconds": round(total_time, 2),
        "total_trials_executed": len(raw_records),
        "null_scenarios": null_results,
        "alternative_scenarios": alt_results,
    }
    return summary, raw_records


def main():
    max_workers = min(8, os.cpu_count() or 4)
    print(f"Executing Independent Validation with {max_workers} persistent worker processes...", flush=True)

    # 1. Bootstrap replication count evaluation (including peak memory via tracemalloc)
    b_eval = evaluate_bootstrap_counts()
    b_eval_path = REPO_ROOT / "docs" / "remediation" / "SEASONAL_BOOTSTRAP_COUNT_EVALUATION.json"
    with open(b_eval_path, "w", encoding="utf-8") as f:
        json.dump(b_eval, f, indent=2)
    print(f"Saved bootstrap count evaluation to: {b_eval_path}", flush=True)

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        # 2. Development calibration (Seed: 12345, B=999)
        dev_summary, dev_raw = run_calibration_programme(seed=12345, is_holdout=False, executor=executor, n_boot=999)
        dev_path = REPO_ROOT / "docs" / "remediation" / "SEASONAL_CALIBRATION_DEV_RESULTS.json"
        dev_raw_path = REPO_ROOT / "docs" / "remediation" / "SEASONAL_CALIBRATION_DEV_RAW_RECORDS.json"
        with open(dev_path, "w", encoding="utf-8") as f:
            json.dump(dev_summary, f, indent=2)
        with open(dev_raw_path, "w", encoding="utf-8") as f:
            json.dump(dev_raw, f)
        print(f"Saved development results ({len(dev_raw)} raw records) to {dev_path}", flush=True)

        # 3. Independent holdout calibration (Seed: 99942137, B=999)
        hold_summary, hold_raw = run_calibration_programme(seed=99942137, is_holdout=True, executor=executor, n_boot=999)
        hold_path = REPO_ROOT / "docs" / "remediation" / "SEASONAL_CALIBRATION_HOLDOUT_RESULTS.json"
        hold_raw_path = REPO_ROOT / "docs" / "remediation" / "SEASONAL_CALIBRATION_HOLDOUT_RAW_RECORDS.json"
        with open(hold_path, "w", encoding="utf-8") as f:
            json.dump(hold_summary, f, indent=2)
        with open(hold_raw_path, "w", encoding="utf-8") as f:
            json.dump(hold_raw, f)
        print(f"Saved independent holdout results ({len(hold_raw)} raw records) to {hold_path}", flush=True)


if __name__ == "__main__":
    main()
