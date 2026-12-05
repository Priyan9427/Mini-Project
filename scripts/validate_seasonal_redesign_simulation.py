"""
Large-Scale Independent Monte Carlo Simulation Programme for Seasonal Diagnostic Redesign.

Evaluates Null-Imposed Autoregressive Sieve Bootstrap across:
1. Development Seed: 12345
2. Independent Holdout Seed: 88812345
3. M = 2,000 replications per null scenario
4. M = 1,000 replications per alternative scenario
5. Wilson 95% confidence intervals, empirical power, amplitude bias, order selection distributions.
"""

from concurrent.futures import ProcessPoolExecutor
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Tuple
import numpy as np
from scipy import stats

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.analysis.seasonal_bootstrap import run_null_imposed_sieve_bootstrap
from oceanx.oceanx_engine.regression.harmonic import SOLAR_YEAR_DAYS


def wilson_ci(k: int, n: int, confidence: float = 0.95) -> Tuple[float, float]:
    """Calculate Wilson score interval for binomial proportion."""
    if n == 0:
        return 0.0, 0.0
    z = stats.norm.ppf(1.0 - (1.0 - confidence) / 2.0)
    p_hat = float(k) / float(n)
    denom = 1.0 + (z**2) / float(n)
    center = (p_hat + (z**2) / (2.0 * float(n))) / denom
    margin = (z / denom) * math.sqrt((p_hat * (1.0 - p_hat) / float(n)) + ((z**2) / (4.0 * (float(n) ** 2))))
    lower = max(0.0, center - margin)
    upper = min(1.0, center + margin)
    return lower, upper


def simulate_disturbance_series(n_days: int, regime: str, param: Any, rng: np.random.Generator) -> np.ndarray:
    """Simulate stationary or stress disturbance time series."""
    if regime == "white_noise":
        return rng.normal(0, 0.5, n_days)
    elif regime == "ar1":
        phi = float(param)
        burn = 200
        e_curr = 0.0
        for _ in range(burn):
            e_curr = phi * e_curr + rng.normal(0, 0.5)
        eps = np.zeros(n_days)
        for t in range(n_days):
            e_curr = phi * e_curr + rng.normal(0, 0.5)
            eps[t] = e_curr
        return eps
    elif regime == "ar2":
        p1, p2 = param
        burn = 200
        e_p2, e_p1 = 0.0, 0.0
        for _ in range(burn):
            e_c = p1 * e_p1 + p2 * e_p2 + rng.normal(0, 0.5)
            e_p2, e_p1 = e_p1, e_c
        eps = np.zeros(n_days)
        for t in range(n_days):
            e_c = p1 * e_p1 + p2 * e_p2 + rng.normal(0, 0.5)
            eps[t] = e_c
            e_p2, e_p1 = e_p1, e_c
        return eps
    elif regime == "ma1":
        theta = float(param)
        innov = rng.normal(0, 0.5, n_days + 1)
        return innov[1:] + theta * innov[:-1]
    elif regime == "arma11":
        p1, theta = param
        burn = 200
        e_p = 0.0
        innov_p = 0.0
        for _ in range(burn):
            innov = rng.normal(0, 0.5)
            e_c = p1 * e_p + innov + theta * innov_p
            e_p, innov_p = e_c, innov
        eps = np.zeros(n_days)
        for t in range(n_days):
            innov = rng.normal(0, 0.5)
            e_c = p1 * e_p + innov + theta * innov_p
            eps[t] = e_c
            e_p, innov_p = e_c, innov
        return eps
    elif regime == "heteroskedastic":
        innov = rng.normal(0, 0.5, n_days)
        t_coord = np.linspace(0, n_days / SOLAR_YEAR_DAYS, n_days)
        vol = 0.25 + 0.75 * np.sin(2.0 * np.pi * t_coord)**2
        eps = np.zeros(n_days)
        e_c = 0.0
        for t in range(n_days):
            e_c = 0.50 * e_c + vol[t] * innov[t]
            eps[t] = e_c
        return eps
    elif regime == "seasonal_ar":
        burn = 400
        total_len = n_days + burn
        eps_full = np.zeros(total_len)
        Phi = float(param)
        for t in range(365, total_len):
            eps_full[t] = Phi * eps_full[t - 365] + rng.normal(0, 0.5)
        return eps_full[burn:]
    elif regime == "near_unit_root":
        phi = float(param)
        burn = 200
        e_c = 0.0
        for _ in range(burn):
            e_c = phi * e_c + rng.normal(0, 0.2)
        eps = np.zeros(n_days)
        for t in range(n_days):
            e_c = phi * e_c + rng.normal(0, 0.2)
            eps[t] = e_c
        return eps
    else:
        raise ValueError(f"Unknown regime {regime}")


def run_single_null_trial(args: Tuple) -> Dict[str, Any]:
    """Execute a single null hypothesis trial."""
    n_days, regime, param, has_missing, is_irregular, trial_seed = args
    rng = np.random.default_rng(trial_seed)
    
    eps = simulate_disturbance_series(n_days, regime, param, rng)
    
    if is_irregular:
        raw_days = np.sort(rng.choice(n_days * 2, size=n_days, replace=False))
        t = raw_days / SOLAR_YEAR_DAYS
    else:
        t = np.linspace(0.0, n_days / SOLAR_YEAR_DAYS, n_days)
        
    y = 20.0 + 0.15 * t + 1.5 * np.cos(2.0 * np.pi * t) + 1.0 * np.sin(2.0 * np.pi * t) + eps
    
    if has_missing:
        mask = rng.random(n_days) < 0.20
        y[mask] = np.nan

    res = run_null_imposed_sieve_bootstrap(
        t=t,
        y=y,
        alpha=0.01,
        min_semiannual_amplitude=0.05,
        max_spectral_radius=0.85,
        n_bootstraps=299,
        random_seed=trial_seed + 1,
        period_days=SOLAR_YEAR_DAYS,
    )
    
    status = res["status"]
    is_eval = status in ("PASSED", "POTENTIAL_MISSPECIFICATION_DETECTED")
    is_p_reject = (res["p_value"] < 0.01) if (res["p_value"] is not None) else False
    is_op_flag = (status == "POTENTIAL_MISSPECIFICATION_DETECTED")
    is_inconc = (status.startswith("INCONCLUSIVE"))
    order = res.get("estimated_ar_order", 0)
    spec_rad = res.get("spectral_radius", 0.0)
    amp = res.get("semiannual_amplitude", 0.0)
    debiased_amp = res.get("debiased_amplitude", 0.0)
    
    return {
        "status": status,
        "is_evaluated": is_eval,
        "p_rejected": is_p_reject,
        "op_flagged": is_op_flag,
        "is_inconclusive": is_inconc,
        "order": order,
        "spectral_radius": spec_rad,
        "amplitude": amp,
        "debiased_amplitude": debiased_amp,
    }


def run_single_alternative_trial(args: Tuple) -> Dict[str, Any]:
    """Execute a single alternative hypothesis trial."""
    n_days, amp_true, phase_true, phi, trial_seed = args
    rng = np.random.default_rng(trial_seed)
    
    regime = "white_noise" if phi == 0.0 else "ar1"
    eps = simulate_disturbance_series(n_days, regime, phi, rng)
    t = np.linspace(0.0, n_days / SOLAR_YEAR_DAYS, n_days)
    
    y = 20.0 + 0.15 * t + 1.5 * np.cos(2.0 * np.pi * t) + 1.0 * np.sin(2.0 * np.pi * t) + \
        amp_true * np.cos(4.0 * np.pi * t - phase_true) + eps

    res = run_null_imposed_sieve_bootstrap(
        t=t,
        y=y,
        alpha=0.01,
        min_semiannual_amplitude=0.05,
        max_spectral_radius=0.85,
        n_bootstraps=299,
        random_seed=trial_seed + 1,
        period_days=SOLAR_YEAR_DAYS,
    )
    
    status = res["status"]
    is_eval = status in ("PASSED", "POTENTIAL_MISSPECIFICATION_DETECTED")
    p_val = res.get("p_value")
    is_p_reject = (p_val < 0.01) if p_val is not None else False
    is_op_flag = (status == "POTENTIAL_MISSPECIFICATION_DETECTED")
    amp_est = res.get("semiannual_amplitude", 0.0)
    debiased_amp = res.get("debiased_amplitude", 0.0)
    se_amp = res.get("semiannual_amplitude_se", 0.0)
    
    # 95% Confidence interval coverage for amplitude: debiased_amp +- 1.96 * se_amp
    ci_covers = False
    if se_amp is not None and se_amp > 0:
        ci_low = debiased_amp - 1.96 * se_amp
        ci_high = debiased_amp + 1.96 * se_amp
        ci_covers = bool(ci_low <= amp_true <= ci_high)

    return {
        "status": status,
        "is_evaluated": is_eval,
        "p_rejected": is_p_reject,
        "op_flagged": is_op_flag,
        "amplitude_est": amp_est,
        "debiased_amplitude": debiased_amp,
        "se_amplitude": se_amp,
        "ci_covers": ci_covers,
    }


def execute_simulation(seed: int, is_holdout: bool = False, max_workers: int = 8) -> Dict[str, Any]:
    """Execute complete simulation programme for a given seed."""
    sim_type = "HOLDOUT" if is_holdout else "DEVELOPMENT"
    print(f"\n================================================================================")
    print(f"STARTING {sim_type} MONTE CARLO SIMULATION (SEED: {seed})")
    print(f"================================================================================")
    
    t_start = time.time()
    
    null_scenarios = [
        ("White Noise", 730, "white_noise", 0.0, False, False),
        ("AR(1) phi=0.20", 730, "ar1", 0.20, False, False),
        ("AR(1) phi=0.50", 730, "ar1", 0.50, False, False),
        ("AR(1) phi=0.70", 730, "ar1", 0.70, False, False),
        ("AR(1) phi=0.85 (Severe)", 730, "ar1", 0.85, False, False),
        ("AR(2) Benchmark (0.40, 0.20)", 730, "ar2", (0.40, 0.20), False, False),
        ("AR(2) Resonant (0.30, 0.30)", 730, "ar2", (0.30, 0.30), False, False),
        ("MA(1) theta=+0.50", 730, "ma1", 0.50, False, False),
        ("MA(1) theta=-0.40", 730, "ma1", -0.40, False, False),
        ("ARMA(1,1) Persistent (0.50, +0.30)", 730, "arma11", (0.50, 0.30), False, False),
        ("ARMA(1,1) Stable (0.40, -0.20)", 730, "arma11", (0.40, -0.20), False, False),
        ("Seasonal AR (Phi=0.20)", 730, "seasonal_ar", 0.20, False, False),
        ("Heteroskedasticity (4x Volatility)", 730, "heteroskedastic", 0.0, False, False),
        ("Missing Observations (20% NaNs)", 730, "ar1", 0.50, True, False),
        ("Irregular Observation Grid", 730, "ar1", 0.50, False, True),
        ("Near-Unit-Root Stress (phi=0.95)", 730, "near_unit_root", 0.95, False, False),
        ("5-Year Duration Null (N=1826)", 1826, "ar1", 0.50, False, False),
    ]

    M_null = 2000
    M_alt = 1000
    
    null_results = {}
    print(f"\n--- Running 17 Null Scenarios ({M_null} reps each) ---")
    
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        for name, n_days, regime, param, has_missing, is_irreg in null_scenarios:
            t_s = time.time()
            args_list = [
                (n_days, regime, param, has_missing, is_irreg, seed + i * 17)
                for i in range(M_null)
            ]
            trials = list(executor.map(run_single_null_trial, args_list))
            
            n_eval = sum(1 for t in trials if t["is_evaluated"])
            n_p_rej = sum(1 for t in trials if t["p_rejected"])
            n_op_flag = sum(1 for t in trials if t["op_flagged"])
            n_inconc = sum(1 for t in trials if t["is_inconclusive"])
            
            p_rej_rate = (n_p_rej / max(1, n_eval))
            op_flag_rate = (n_op_flag / M_null)
            inconc_rate = (n_inconc / M_null)
            
            ci_low, ci_high = wilson_ci(n_p_rej, n_eval, 0.95)
            
            # AR order selection histogram
            orders = [t["order"] for t in trials]
            order_counts = {p: orders.count(p) for p in set(orders)}
            
            elapsed = time.time() - t_s
            print(f"{name:<35} | Type I: {p_rej_rate*100:5.2f}% [{ci_low*100:4.2f}%, {ci_high*100:4.2f}%] | "
                  f"Op Flag: {op_flag_rate*100:5.2f}% | Inconc: {inconc_rate*100:5.2f}% ({elapsed:.1f}s)")
            
            null_results[name] = {
                "n_replications": M_null,
                "n_evaluated": n_eval,
                "n_p_rejected": n_p_rej,
                "type_i_error": round(p_rej_rate, 4),
                "wilson_ci_95": [round(ci_low, 4), round(ci_high, 4)],
                "op_flagged_rate": round(op_flag_rate, 4),
                "inconclusive_rate": round(inconc_rate, 4),
                "ar_order_counts": order_counts,
                "mean_amplitude": round(float(np.mean([t['amplitude'] for t in trials if t['amplitude'] is not None])), 4),
                "mean_debiased_amplitude": round(float(np.mean([t['debiased_amplitude'] for t in trials if t['debiased_amplitude'] is not None])), 4),
            }

    # Alternative Scenarios (Power, Bias & Coverage)
    alt_amplitudes = [0.01, 0.03, 0.05, 0.10, 0.20, 0.35]
    alt_phis = [0.0, 0.50, 0.70]
    alt_results = {}
    
    print(f"\n--- Running Alternative Scenarios ({M_alt} reps each) ---")
    print(f"{'Amp':<6} | {'Phi':<5} | {'Duration':<6} | {'Power (p<0.01)':<15} | {'Op Flag':<10} | {'Mean Raw':<10} | {'Mean Debias':<12} | {'CI Cov':<8}")
    print("-" * 85)
    
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        for dur_name, n_days in [("2-Year", 730), ("5-Year", 1826)]:
            alt_results[dur_name] = {}
            for phi in alt_phis:
                for amp in alt_amplitudes:
                    t_s = time.time()
                    phase = 0.50 # Representative phase
                    args_list = [
                        (n_days, amp, phase, phi, seed + 500000 + i * 31)
                        for i in range(M_alt)
                    ]
                    trials = list(executor.map(run_single_alternative_trial, args_list))
                    
                    n_eval = sum(1 for t in trials if t["is_evaluated"])
                    n_p_rej = sum(1 for t in trials if t["p_rejected"])
                    n_op_flag = sum(1 for t in trials if t["op_flagged"])
                    n_cov = sum(1 for t in trials if t["ci_covers"])
                    
                    power_p = n_p_rej / max(1, n_eval)
                    op_flag = n_op_flag / M_alt
                    cov_rate = n_cov / max(1, n_eval)
                    
                    raw_amps = [t["amplitude_est"] for t in trials if t["amplitude_est"] is not None]
                    debiased_amps = [t["debiased_amplitude"] for t in trials if t["debiased_amplitude"] is not None]
                    
                    mean_raw = float(np.mean(raw_amps))
                    mean_debiased = float(np.mean(debiased_amps))
                    bias = mean_debiased - amp
                    
                    key = f"Amp_{amp:.2f}_Phi_{phi:.2f}"
                    alt_results[dur_name][key] = {
                        "true_amplitude": amp,
                        "phi": phi,
                        "duration_days": n_days,
                        "power_p_value": round(power_p, 4),
                        "op_flagged_rate": round(op_flag, 4),
                        "mean_raw_amplitude": round(mean_raw, 4),
                        "mean_debiased_amplitude": round(mean_debiased, 4),
                        "amplitude_bias": round(bias, 4),
                        "coverage_rate_95": round(cov_rate, 4),
                    }
                    
                    print(f"{amp:<6.2f} | {phi:<5.2f} | {dur_name:<6} | {power_p*100:5.2f}% (N={n_eval}) | {op_flag*100:5.2f}%   | {mean_raw:8.4f}C | {mean_debiased:8.4f}C   | {cov_rate*100:5.1f}%")

    total_time = time.time() - t_start
    print(f"\n================================================================================")
    print(f"SIMULATION COMPLETED IN {total_time:.2f} SECONDS")
    print(f"================================================================================")
    
    return {
        "simulation_seed": seed,
        "is_holdout": is_holdout,
        "total_elapsed_seconds": round(total_time, 2),
        "null_scenarios": null_results,
        "alternative_scenarios": alt_results,
    }


def main():
    max_workers = min(10, os.cpu_count() or 4)
    print(f"Executing Monte Carlo simulation using {max_workers} worker processes...")
    
    # 1. Development Simulation (Seed: 12345)
    dev_results = execute_simulation(seed=12345, is_holdout=False, max_workers=max_workers)
    dev_path = REPO_ROOT / "docs" / "remediation" / "SEASONAL_REDESIGN_CALIBRATION_RESULTS.json"
    with open(dev_path, "w", encoding="utf-8") as f:
        json.dump(dev_results, f, indent=2)
    print(f"Saved development simulation results to: {dev_path}")

    # 2. Independent Holdout Simulation (Seed: 88812345)
    holdout_results = execute_simulation(seed=88812345, is_holdout=True, max_workers=max_workers)
    holdout_path = REPO_ROOT / "docs" / "remediation" / "SEASONAL_REDESIGN_HOLDOUT_RESULTS.json"
    with open(holdout_path, "w", encoding="utf-8") as f:
        json.dump(holdout_results, f, indent=2)
    print(f"Saved holdout simulation results to: {holdout_path}")


if __name__ == "__main__":
    main()
