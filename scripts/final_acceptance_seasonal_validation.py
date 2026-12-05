"""
Final Statistical Acceptance Validation Programme for OceanX V2 (Issue 1.3 Final Acceptance Fix).

Executes:
1. Issue 2 Bootstrap Replication Count Evaluation (B in {999, 4999, 9999}) using the actual
   production function across borderline-pass, borderline-reject, white-noise, and 5-year series.
2. Development Calibration (Seed: 12345, B=4,999):
   - 14 Principal Supported Null Scenarios (M = 4,000 replications each)
   - 9 Boundary / Explicitly Unsupported Null Scenarios (M = 2,000 replications each)
   - Alternative Power, Amplitude Separation (0.05C non-gating check), & 95% CI Coverage (M = 1,000)
3. Fresh Independent Holdout Calibration (Fresh Seed: 20261125, B=4,999) with identical matrix.
   Historical validation files are preserved untouched; outputs written to *_FINAL_* artifacts.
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
from typing import Any, Dict, List, Tuple
import numpy as np
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.analysis.calibration import (
    CALIBRATION_GATE_ID,
    CALIBRATION_GATE_MAX_TYPE_I_ERROR,
    CALIBRATION_GATE_MIN_TYPE_I_ERROR,
    evaluate_calibration_gate,
)
from oceanx.oceanx_engine.analysis.seasonal_bootstrap import (
    METHOD_NAME,
    METHOD_STATUS,
    METHOD_VERSION,
    run_null_imposed_sieve_bootstrap,
)
from oceanx.oceanx_engine.regression.harmonic import SOLAR_YEAR_DAYS


FROZEN_FINAL_CONFIG = {
    "algorithm": METHOD_NAME,
    "method_version": METHOD_VERSION,
    "method_status": METHOD_STATUS,
    "production_function": "oceanx.oceanx_engine.analysis.seasonal_bootstrap.run_null_imposed_sieve_bootstrap",
    "ar_order_selection": "common_mask_normalized_aicc_p_0_to_6_with_q1_projection_bias_correction",
    "test_statistic": "studentized_nested_partial_F",
    "p_value_formula": "(1 + sum(I(T_star >= T_obs))) / (B + 1)",
    "production_bootstrap_count_B": 4999,
    "burn_in_days": 200,
    "significance_level_alpha": 0.01,
    "exploratory_amplitude_reference_degC": 0.05,
    "exploratory_amplitude_gating": False,
    "temporal_support_min_days": 365.25,
    "contiguous_daily_ratio_min": 0.35,
    "max_spectral_radius": 0.80,
    "min_effective_sample_size": 60,
    "near_unit_root_spectral_radius": 0.98,
    "development_seed": 12345,
    "fresh_independent_holdout_seed": 20261125,
    "historical_holdout_seed_preserved": 99942137,
}

PREDECLARED_CRITERIA = {
    "nominal_alpha": 0.01,
    "practical_size_tolerance_abs": 0.005,
    "acceptable_conditional_type_i_range": [
        CALIBRATION_GATE_MIN_TYPE_I_ERROR,
        CALIBRATION_GATE_MAX_TYPE_I_ERROR,
    ],
    "gate_id": CALIBRATION_GATE_ID,
    "wilson_ci_confidence": 0.95,
    "supported_null_replications": 4000,
    "unsupported_null_replications": 2000,
    "alt_replications": 1000,
}


def wilson_ci(k: int, n: int, confidence: float = 0.95) -> Tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    z = stats.norm.ppf(1.0 - (1.0 - confidence) / 2.0)
    p_hat = float(k) / float(n)
    denom = 1.0 + (z**2) / float(n)
    center = (p_hat + (z**2) / (2.0 * float(n))) / denom
    margin = (z / denom) * math.sqrt((p_hat * (1.0 - p_hat) / float(n)) + ((z**2) / (4.0 * (float(n) ** 2))))
    return max(0.0, center - margin), min(1.0, center + margin)


def simulate_disturbance(n_days: int, regime: str, param: Any, rng: np.random.Generator) -> np.ndarray:
    if regime == "white_noise":
        return rng.normal(0.0, 0.5, n_days)
    elif regime == "white_noise_student_t":
        df = 4.0
        scale = 0.5 * math.sqrt((df - 2.0) / df)
        return rng.standard_t(df, size=n_days) * scale
    elif regime == "ar1":
        phi = float(param)
        burn = 200
        sh = rng.normal(0.0, 0.5, n_days + burn)
        out = np.zeros(n_days + burn)
        for i in range(1, n_days + burn):
            out[i] = phi * out[i - 1] + sh[i]
        return out[burn:]
    elif regime == "ar2":
        p1, p2 = param
        burn = 200
        sh = rng.normal(0.0, 0.5, n_days + burn)
        out = np.zeros(n_days + burn)
        for i in range(2, n_days + burn):
            out[i] = p1 * out[i - 1] + p2 * out[i - 2] + sh[i]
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
        for i in range(1, n_days + burn):
            out[i] = p1 * out[i - 1] + innov[i] + theta * innov[i - 1]
        return out[burn:]
    elif regime == "arma11_student_t":
        p1, theta = param
        df = 4.0
        scale = 0.5 * math.sqrt((df - 2.0) / df)
        burn = 200
        innov = rng.standard_t(df, size=n_days + burn) * scale
        out = np.zeros(n_days + burn)
        for i in range(1, n_days + burn):
            out[i] = p1 * out[i - 1] + innov[i] + theta * innov[i - 1]
        return out[burn:]
    elif regime == "heteroskedastic":
        innov = rng.normal(0.0, 0.5, n_days)
        tc = np.linspace(0.0, n_days / SOLAR_YEAR_DAYS, n_days)
        vol = 0.25 + 0.75 * (np.sin(2.0 * np.pi * tc) ** 2)
        out = np.zeros(n_days)
        for i in range(1, n_days):
            out[i] = 0.50 * out[i - 1] + vol[i] * innov[i]
        return out
    elif regime == "seasonal_ar":
        lag_s = int(param["lag"])
        Phi = float(param["phi"])
        burn = lag_s * 2
        tot = n_days + burn
        innov = rng.normal(0.0, 0.5, tot)
        out = np.zeros(tot)
        for i in range(lag_s, tot):
            out[i] = Phi * out[i - lag_s] + innov[i]
        return out[burn:]
    elif regime == "long_memory":
        d = float(param)
        K = 300
        w = np.zeros(K + 1)
        w[0] = 1.0
        for k in range(1, K + 1):
            w[k] = w[k - 1] * (k - 1.0 + d) / k
        innov = rng.normal(0.0, 0.5, n_days + 300 + K)
        return np.convolve(innov, w, mode="valid")[-n_days:]
    elif regime == "near_unit_root":
        phi = float(param)
        burn = 200
        sh = rng.normal(0.0, 0.2, n_days + burn)
        out = np.zeros(n_days + burn)
        for i in range(1, n_days + burn):
            out[i] = phi * out[i - 1] + sh[i]
        return out[burn:]
    raise ValueError(f"Unknown regime: {regime}")


def evaluate_bootstrap_counts_production() -> Dict[str, Any]:
    """Compare B in {999, 4999, 9999} using actual run_null_imposed_sieve_bootstrap."""
    print("\n" + "=" * 88, flush=True)
    print("ISSUE 2: BOOTSTRAP COUNT EVALUATION (PRODUCTION run_null_imposed_sieve_bootstrap)", flush=True)
    print("=" * 88, flush=True)

    def build_series(n_days, amp_semi, seed, phi=0.50):
        rng = np.random.default_rng(seed)
        t = np.linspace(0.0, n_days / SOLAR_YEAR_DAYS, n_days)
        eps = simulate_disturbance(n_days, "ar1" if phi > 0 else "white_noise", phi, rng)
        y = 20.0 + 0.15 * t + 1.5 * np.cos(2 * np.pi * t) + amp_semi * np.cos(4 * np.pi * t) + eps
        return t, y

    cases = [
        ("borderline_reject", 730, 0.140, 12, 0.50),
        ("borderline_pass", 730, 0.125, 34, 0.50),
        ("strict_null_ar1", 730, 0.000, 77, 0.50),
        ("five_year_borderline", 1826, 0.085, 55, 0.50),
    ]
    out: Dict[str, Any] = {}
    for label, n_days, amp, s, phi in cases:
        t, y = build_series(n_days, amp, s, phi)
        ref = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=19999, random_seed=99999)
        p_ref = float(ref["p_value"])
        ref_dec = bool(p_ref < 0.01)
        print(f"\nCase: {label} (N={n_days}, AR_order={ref['estimated_ar_order']}, p_ref_20k={p_ref:.5f}, ref_reject={ref_dec})", flush=True)
        case_res = {"n_days": n_days, "p_ref_19999": p_ref, "ref_reject": ref_dec, "ar_order": ref["estimated_ar_order"], "counts": {}}

        n_rep = 30 if n_days == 730 else 10
        for B in [999, 4999, 9999]:
            pvals, times, peaks = [], [], []
            for r in range(n_rep):
                tracemalloc.start()
                t0 = time.perf_counter()
                res = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=B, random_seed=1000 + r)
                dt = (time.perf_counter() - t0) * 1000.0
                _, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
                pvals.append(float(res["p_value"]))
                times.append(dt)
                peaks.append(peak / (1024 * 1024))
            arr = np.array(pvals)
            agree = float(np.mean((arr < 0.01) == ref_dec)) * 100.0
            mc_se_boundary = math.sqrt(0.01 * 0.99 / float(B))
            mc_se_at_pref = math.sqrt(p_ref * (1.0 - p_ref) / float(B))
            rec = {
                "B": B,
                "resolution": round(1.0 / (B + 1.0), 6),
                "mc_se_at_alpha_01": round(mc_se_boundary, 5),
                "relative_mc_error_at_alpha_01_pct": round((mc_se_boundary / 0.01) * 100.0, 2),
                "mc_se_at_p_ref": round(mc_se_at_pref, 5),
                "mean_p": round(float(np.mean(arr)), 5),
                "empirical_sd_p": round(float(np.std(arr, ddof=1)), 5),
                "min_p": round(float(np.min(arr)), 5),
                "max_p": round(float(np.max(arr)), 5),
                "decision_agreement_with_ref_pct": round(agree, 2),
                "mean_runtime_ms": round(float(np.mean(times)), 2),
                "peak_memory_mb": round(float(np.max(peaks)), 2),
            }
            case_res["counts"][f"B_{B}"] = rec
            print(
                f"  B={B:4d} | res={rec['resolution']:.5f} | SE(0.01)={rec['mc_se_at_alpha_01']:.5f} | "
                f"mean_p={rec['mean_p']:.5f} sd={rec['empirical_sd_p']:.5f} | agree={agree:5.1f}% | "
                f"ms={rec['mean_runtime_ms']:6.1f} | mem={rec['peak_memory_mb']:5.2f} MB",
                flush=True,
            )
        out[label] = case_res
    return out


def run_null_trial(args: Tuple) -> Dict[str, Any]:
    scenario_id, n_days, regime, param, has_missing, is_irregular, rep_idx, total_reps, trial_seed, n_boot = args
    rng = np.random.default_rng(trial_seed)
    eps = simulate_disturbance(n_days, regime, param, rng)

    if is_irregular:
        raw_days = np.sort(rng.choice(n_days * 5, size=n_days, replace=False))
        t = raw_days / SOLAR_YEAR_DAYS
    else:
        t = np.linspace(0.0, n_days / SOLAR_YEAR_DAYS, n_days)

    y = 20.0 + 0.15 * t + 1.5 * np.cos(2.0 * np.pi * t) + 1.0 * np.sin(2.0 * np.pi * t) + eps
    if has_missing:
        y[rng.random(n_days) < 0.20] = np.nan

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
    rt = time.perf_counter() - t0
    st = res["status"]
    return {
        "scenario_id": scenario_id,
        "status": st,
        "p_value": res.get("p_value"),
        "f_stat": res.get("f_stat"),
        "studentized_f_stat": res.get("studentized_f_stat"),
        "selected_ar_order": res.get("estimated_ar_order"),
        "spectral_radius": res.get("spectral_radius"),
        "amplitude": res.get("semiannual_amplitude"),
        "noise_floor_adjusted_amplitude": res.get("noise_floor_adjusted_amplitude"),
        "amplitude_se": res.get("semiannual_amplitude_se"),
        "exceeds_exploratory": res.get("exceeds_exploratory_amplitude_threshold"),
        "is_evaluated": st in ("PASSED", "POTENTIAL_MISSPECIFICATION_DETECTED"),
        "p_rejected": st == "POTENTIAL_MISSPECIFICATION_DETECTED",
        "is_inconclusive": st.startswith("INCONCLUSIVE"),
        "runtime_seconds": round(rt, 5),
        "random_seed": trial_seed,
    }


def run_alt_trial(args: Tuple) -> Dict[str, Any]:
    scenario_id, n_days, amp_true, phase_true, phi, rep_idx, total_reps, trial_seed, n_boot = args
    rng = np.random.default_rng(trial_seed)
    regime = "white_noise" if phi == 0.0 else "ar1"
    eps = simulate_disturbance(n_days, regime, phi, rng)
    t = np.linspace(0.0, n_days / SOLAR_YEAR_DAYS, n_days)
    y = (
        20.0
        + 0.15 * t
        + 1.5 * np.cos(2.0 * np.pi * t)
        + 1.0 * np.sin(2.0 * np.pi * t)
        + amp_true * np.cos(4.0 * np.pi * t - phase_true)
        + eps
    )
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
    rt = time.perf_counter() - t0
    st = res["status"]
    adj_amp = res.get("noise_floor_adjusted_amplitude")
    se_amp = res.get("semiannual_amplitude_se")
    ci_cov = False
    if adj_amp is not None and se_amp is not None and se_amp > 0:
        ci_cov = bool((adj_amp - 1.96 * se_amp) <= amp_true <= (adj_amp + 1.96 * se_amp))
    return {
        "scenario_id": scenario_id,
        "status": st,
        "p_value": res.get("p_value"),
        "is_evaluated": st in ("PASSED", "POTENTIAL_MISSPECIFICATION_DETECTED"),
        "p_rejected": st == "POTENTIAL_MISSPECIFICATION_DETECTED",
        "exceeds_exploratory": bool(res.get("exceeds_exploratory_amplitude_threshold")),
        "is_inconclusive": st.startswith("INCONCLUSIVE"),
        "amplitude": res.get("semiannual_amplitude"),
        "adj_amplitude": adj_amp,
        "ci_covers": ci_cov,
        "runtime_seconds": round(rt, 5),
    }


def run_programme(seed: int, is_holdout: bool, executor: ProcessPoolExecutor, n_boot: int = 4999) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    label = "FRESH_INDEPENDENT_HOLDOUT" if is_holdout else "DEVELOPMENT"
    print(f"\n" + "=" * 88, flush=True)
    print(f"RUNNING {label} CALIBRATION PROGRAMME (SEED={seed}, B={n_boot})", flush=True)
    print("=" * 88, flush=True)
    t_all = time.time()

    # (name, n_days, regime, param, has_missing, is_irreg, n_reps, category)
    null_scenarios = [
        ("White Noise (Gaussian)", 730, "white_noise", 0.0, False, False, 4000, "SUPPORTED"),
        ("White Noise (Student-t(4))", 730, "white_noise_student_t", 0.0, False, False, 4000, "SUPPORTED"),
        ("AR(1) phi=0.20", 730, "ar1", 0.20, False, False, 4000, "SUPPORTED"),
        ("AR(1) phi=0.50", 730, "ar1", 0.50, False, False, 4000, "SUPPORTED"),
        ("AR(1) phi=0.70", 730, "ar1", 0.70, False, False, 4000, "SUPPORTED"),
        ("AR(2) Benchmark (0.40, 0.20)", 730, "ar2", (0.40, 0.20), False, False, 4000, "SUPPORTED"),
        ("AR(2) Resonant (0.30, 0.30)", 730, "ar2", (0.30, 0.30), False, False, 4000, "SUPPORTED"),
        ("AR(2) Oscillatory (0.50, -0.40)", 730, "ar2", (0.50, -0.40), False, False, 4000, "SUPPORTED"),
        ("MA(1) theta=+0.40", 730, "ma1", 0.40, False, False, 4000, "SUPPORTED"),
        ("MA(1) theta=-0.40", 730, "ma1", -0.40, False, False, 4000, "SUPPORTED"),
        ("ARMA(1,1) Stable (0.40, -0.20)", 730, "arma11", (0.40, -0.20), False, False, 4000, "SUPPORTED"),
        ("ARMA(1,1) Student-t(4)", 730, "arma11_student_t", (0.40, 0.30), False, False, 4000, "SUPPORTED"),
        ("Heteroskedasticity (Seasonal Vol)", 730, "heteroskedastic", 0.0, False, False, 4000, "SUPPORTED"),
        ("Missing Observations (20% NaNs)", 730, "ar1", 0.50, True, False, 4000, "SUPPORTED"),
        ("5-Year Duration Null (N=1826)", 1826, "ar1", 0.50, False, False, 4000, "SUPPORTED"),
        ("AR(1) phi=0.80 (Boundary)", 730, "ar1", 0.80, False, False, 2000, "BOUNDARY"),
        ("AR(1) phi=0.85 (High Autocorr)", 730, "ar1", 0.85, False, False, 2000, "UNSUPPORTED"),
        ("ARMA(1,1) Persistent (0.60, +0.30)", 730, "arma11", (0.60, 0.30), False, False, 2000, "UNSUPPORTED"),
        ("Seasonal AR Lag-182 (Phi=0.25)", 730, "seasonal_ar", {"lag": 182, "phi": 0.25}, False, False, 2000, "UNSUPPORTED"),
        ("Seasonal AR Lag-365 (Phi=0.25)", 730, "seasonal_ar", {"lag": 365, "phi": 0.25}, False, False, 2000, "UNSUPPORTED"),
        ("Long-Memory Stress (ARFIMA d=0.35)", 730, "long_memory", 0.35, False, False, 2000, "UNSUPPORTED"),
        ("Near-Unit-Root Stress (phi=0.95)", 730, "near_unit_root", 0.95, False, False, 2000, "UNSUPPORTED"),
        ("Irregular Grid (<35% Consec)", 730, "ar1", 0.50, False, True, 2000, "UNSUPPORTED"),
    ]

    null_results: Dict[str, Any] = {}
    raw_records: List[Dict[str, Any]] = []

    print(f"{'Scenario':<35} | {'Cat':<11} | {'Cond Type I':<16} | {'Wilson 95% CI':<16} | {'Uncond FA':<10} | {'Inconc':<8} | {'Time'}", flush=True)
    print("-" * 116, flush=True)

    for s_idx, (name, n_days, regime, param, has_missing, is_irreg, M_null, cat) in enumerate(null_scenarios):
        ts = time.time()
        base_seed = seed + s_idx * 100000
        args_list = [(name, n_days, regime, param, has_missing, is_irreg, i, M_null, base_seed + i * 23, n_boot) for i in range(M_null)]
        trials = list(executor.map(run_null_trial, args_list, chunksize=100))

        n_eval = sum(1 for r in trials if r["is_evaluated"])
        n_rej = sum(1 for r in trials if r["p_rejected"])
        n_inconc = sum(1 for r in trials if r["is_inconclusive"])
        n_exp_exceed = sum(1 for r in trials if r["p_rejected"] and r["exceeds_exploratory"] is True)
        n_hi_ar = sum(1 for r in trials if r["status"] == "INCONCLUSIVE_HIGH_AUTOCORRELATION")
        n_dep = sum(1 for r in trials if r["status"] == "INCONCLUSIVE_DEPENDENCE_MODEL")
        n_sup = sum(1 for r in trials if r["status"] in ("INCONCLUSIVE_INSUFFICIENT_SUPPORT", "INCONCLUSIVE_INSUFFICIENT_DATA"))
        n_num = sum(1 for r in trials if r["status"] == "INCONCLUSIVE_NUMERICAL_FAILURE")

        cond = (n_rej / n_eval) if n_eval > 0 else 0.0
        uncond = n_rej / M_null
        ci_l, ci_h = wilson_ci(n_rej, n_eval, 0.95)
        uci_l, uci_h = wilson_ci(n_rej, M_null, 0.95)
        cond_se = math.sqrt(cond * (1.0 - cond) / n_eval) if n_eval > 0 else 0.0
        uncond_se = math.sqrt(uncond * (1.0 - uncond) / M_null)

        orders = [r["selected_ar_order"] for r in trials if r["selected_ar_order"] is not None]
        order_counts = {int(p): int(orders.count(p)) for p in sorted(set(orders))}
        amps = [r["amplitude"] for r in trials if r["amplitude"] is not None]
        adjs = [r["noise_floor_adjusted_amplitude"] for r in trials if r["noise_floor_adjusted_amplitude"] is not None]
        mean_rt = float(np.mean([r["runtime_seconds"] for r in trials])) * 1000.0

        null_results[name] = {
            "category": cat,
            "n_replications": M_null,
            "n_evaluated": n_eval,
            "n_p_rejected": n_rej,
            "exceeds_exploratory_0_05_count": n_exp_exceed,
            "conditional_type_i_error": round(cond, 4),
            "conditional_mc_se": round(cond_se, 5),
            "wilson_ci_95": [round(ci_l, 4), round(ci_h, 4)],
            "unconditional_false_alarm_rate": round(uncond, 4),
            "unconditional_mc_se": round(uncond_se, 5),
            "unconditional_wilson_ci_95": [round(uci_l, 4), round(uci_h, 4)],
            "inconclusive_count": n_inconc,
            "inconclusive_rate": round(n_inconc / M_null, 4),
            "inconclusive_breakdown": {
                "stationarity_high_autocorrelation": n_hi_ar,
                "dependence_model": n_dep,
                "insufficient_support": n_sup,
                "numerical_failure": n_num,
            },
            "ar_order_counts": order_counts,
            "mean_amplitude": round(float(np.mean(amps)), 4) if amps else None,
            "mean_adjusted_amplitude": round(float(np.mean(adjs)), 4) if adjs else None,
            "mean_trial_runtime_ms": round(mean_rt, 2),
        }
        el = time.time() - ts
        print(
            f"{name:<35} | {cat:<11} | {cond*100:5.2f}% (N={n_eval:<4}) | [{ci_l*100:4.2f}%, {ci_h*100:4.2f}%] | "
            f"{uncond*100:5.2f}%     | {n_inconc/M_null*100:5.2f}%  | {el:5.1f}s",
            flush=True,
        )
        raw_records.extend(trials)

    # Alternative Power & Threshold Separation Grid (M=1000)
    alt_amplitudes = [0.03, 0.05, 0.20]
    alt_phis = [0.0, 0.60]
    phases = [0.0, math.pi / 4.0, math.pi / 2.0, 3.0 * math.pi / 4.0]
    M_alt = 1000
    alt_results: Dict[str, Any] = {}

    print(f"\n--- Alternative Power & Exploratory-Threshold Separation (M={M_alt}) ---", flush=True)
    c_idx = 0
    for dur_name, n_days in [("2-Year", 730), ("5-Year", 1826)]:
        alt_results[dur_name] = {}
        for phi in alt_phis:
            for amp in alt_amplitudes:
                c_idx += 1
                key = f"Amp_{amp:.2f}_Phi_{phi:.2f}"
                base_seed = seed + 10000000 + c_idx * 100000
                args_list = [(f"{dur_name}_{key}", n_days, amp, phases[i % 4], phi, i, M_alt, base_seed + i * 29, n_boot) for i in range(M_alt)]
                trials = list(executor.map(run_alt_trial, args_list, chunksize=100))

                n_eval = sum(1 for r in trials if r["is_evaluated"])
                n_rej = sum(1 for r in trials if r["p_rejected"])
                n_exp = sum(1 for r in trials if r["p_rejected"] and r["exceeds_exploratory"])
                n_inconc = sum(1 for r in trials if r["is_inconclusive"])
                n_cov = sum(1 for r in trials if r["ci_covers"])

                pwr = (n_rej / n_eval) if n_eval > 0 else 0.0
                exp_rate = (n_exp / n_eval) if n_eval > 0 else 0.0
                cov = (n_cov / n_eval) if n_eval > 0 else 0.0
                raw_a = [r["amplitude"] for r in trials if r["amplitude"] is not None]
                adj_a = [r["adj_amplitude"] for r in trials if r["adj_amplitude"] is not None]
                alt_results[dur_name][key] = {
                    "true_amplitude": amp,
                    "phi": phi,
                    "duration_days": n_days,
                    "n_replications": M_alt,
                    "n_evaluated": n_eval,
                    "inconclusive_count": n_inconc,
                    "statistical_power_p_lt_01": round(pwr, 4),
                    "power_plus_exploratory_0_05_rate": round(exp_rate, 4),
                    "mean_raw_amplitude": round(float(np.mean(raw_a)), 4) if raw_a else None,
                    "mean_adjusted_amplitude": round(float(np.mean(adj_a)), 4) if adj_a else None,
                    "adjusted_amplitude_bias": round(float(np.mean(adj_a)) - amp, 4) if adj_a else None,
                    "coverage_rate_95": round(cov, 4),
                }
                print(
                    f"  {dur_name} | phi={phi:.2f} | A={amp:.2f} | power(p<0.01)={pwr*100:6.2f}% | "
                    f"above_0.05={exp_rate*100:6.2f}% | adj_mean={alt_results[dur_name][key]['mean_adjusted_amplitude']:.4f} | "
                    f"cov95={cov*100:5.1f}%",
                    flush=True,
                )
                raw_records.extend(trials)

    total_sec = time.time() - t_all
    print(f"\nCompleted {label} in {total_sec:.1f}s ({len(raw_records)} trials)", flush=True)
    gate_report = evaluate_calibration_gate(
        {
            name: payload
            for name, payload in null_results.items()
            if payload.get("category", "SUPPORTED") == "SUPPORTED"
        }
    )
    print(
        f"Calibration gate ({CALIBRATION_GATE_ID}): {gate_report.acceptance.value}",
        flush=True,
    )
    summary = {
        "task_id": "OCEANX-ISSUE-1.3-FINAL-ACCEPTANCE-FIX",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "simulation_seed": seed,
        "is_holdout": is_holdout,
        "frozen_method_config": FROZEN_FINAL_CONFIG,
        "predeclared_acceptance_criteria": PREDECLARED_CRITERIA,
        "calibration_gate": gate_report.to_dict(),
        "bootstrap_replications_B": n_boot,
        "total_elapsed_seconds": round(total_sec, 2),
        "total_trials_executed": len(raw_records),
        "null_scenarios": null_results,
        "alternative_scenarios": alt_results,
    }
    return summary, raw_records


def main():
    max_workers = min(8, os.cpu_count() or 4)
    print(f"Final Statistical Acceptance Validation on {max_workers} workers (B=4,999)", flush=True)

    b_eval = evaluate_bootstrap_counts_production()
    b_path = REPO_ROOT / "docs" / "remediation" / "SEASONAL_FINAL_BOOTSTRAP_COUNT_EVALUATION.json"
    with open(b_path, "w", encoding="utf-8") as f:
        json.dump(b_eval, f, indent=2)
    print(f"Saved: {b_path}", flush=True)

    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        dev_sum, dev_raw = run_programme(seed=12345, is_holdout=False, executor=executor, n_boot=4999)
        with open(REPO_ROOT / "docs" / "remediation" / "SEASONAL_FINAL_CALIBRATION_DEV_RESULTS.json", "w", encoding="utf-8") as f:
            json.dump(dev_sum, f, indent=2)
        with open(REPO_ROOT / "docs" / "remediation" / "SEASONAL_FINAL_CALIBRATION_DEV_RAW_RECORDS.json", "w", encoding="utf-8") as f:
            json.dump(dev_raw, f)

        hold_sum, hold_raw = run_programme(seed=20261125, is_holdout=True, executor=executor, n_boot=4999)
        with open(REPO_ROOT / "docs" / "remediation" / "SEASONAL_FINAL_CALIBRATION_HOLDOUT_RESULTS.json", "w", encoding="utf-8") as f:
            json.dump(hold_sum, f, indent=2)
        with open(REPO_ROOT / "docs" / "remediation" / "SEASONAL_FINAL_CALIBRATION_HOLDOUT_RAW_RECORDS.json", "w", encoding="utf-8") as f:
            json.dump(hold_raw, f)


if __name__ == "__main__":
    main()
