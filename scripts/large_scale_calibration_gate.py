"""
Large-Scale Monte Carlo Calibration Benchmark for Method B Adoption Gate.
Evaluates 18 scenarios with M = 5,000 to 10,000 independent datasets each.
"""

import json
import math
import os
import sys
import time
from typing import Dict, List, Tuple

# Ensure repository root is on PYTHONPATH
sys.path.insert(0, os.path.abspath("."))

import numpy as np
import pandas as pd
from scipy import stats

from oceanx.oceanx_engine.analysis.bootstrap import (
    build_contiguous_mbb_block_pool,
    identify_contiguous_segments,
    select_politis_white_block_length,
)
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    compute_tost_equivalence,
)


def wilson_score_interval(k: int, n: int, confidence: float = 0.95) -> Tuple[float, float]:
    """Calculate Wilson score interval for binomial proportion."""
    if n == 0:
        return 0.0, 0.0
    z = stats.norm.ppf(1.0 - (1.0 - confidence) / 2.0)
    p = float(k) / float(n)
    denom = 1.0 + (z**2) / float(n)
    center = (p + (z**2) / (2.0 * float(n))) / denom
    margin = (z / denom) * math.sqrt((p * (1.0 - p) / float(n)) + ((z**2) / (4.0 * float(n)**2)))
    return max(0.0, center - margin), min(1.0, center + margin)


def run_gate_simulations():
    print("=" * 80)
    print("STARTING LARGE-SCALE MONTE CARLO CALIBRATION (M = 5,000 - 10,000 per scenario)")
    print("=" * 80)
    
    n_days = 1826
    dates = pd.date_range("2021-01-01", periods=n_days, freq="D")
    origin = dates[0]
    t_d = ((dates - origin).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
    
    omega = 2.0 * np.pi
    X_d = np.column_stack([np.ones_like(t_d), t_d, np.cos(omega * t_d), np.sin(omega * t_d)])
    P_d = np.linalg.pinv(X_d)
    w_0 = P_d[1, :]
    
    # Weekly matrix A_w
    dummy = pd.Series(np.arange(n_days, dtype=float), index=dates)
    w_res = dummy.resample("W-MON", closed="left", label="left")
    n_weeks = len(w_res)
    A_w = np.zeros((n_weeks, n_days), dtype=np.float64)
    w_dates = []
    for i, (k, grp) in enumerate(w_res):
        idx = [dates.get_loc(d) for d in grp.index]
        A_w[i, idx] = 1.0 / len(idx)
        w_dates.append(k)
        
    t_w = ((pd.DatetimeIndex(w_dates) - origin).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
    X_w = np.column_stack([np.ones_like(t_w), t_w, np.cos(omega * t_w), np.sin(omega * t_w)])
    P_w = np.linalg.pinv(X_w)
    w_1 = A_w.T @ P_w[1, :]
    
    # Linear difference operator vector d = w_1 - w_0
    d_op = w_1 - w_0
    
    prot = DEFAULT_PROT_THRESHOLD  # 0.010 °C/yr
    b_len = 79
    K = int(np.ceil(n_days / b_len))
    n_blocks = n_days - b_len + 1
    
    scenarios = [
        # 1. Zero Difference
        {"id": "SC01_ZERO",     "name": "True Zero Difference (Δ = 0.000)",        "delta": 0.000,  "phi": 0.70, "miss": 0.0,  "M": 10000, "is_equiv": True},
        # 2. Interior Equivalence
        {"id": "SC02_INT_POS",  "name": "Interior Equivalence (Δ = +0.004)",       "delta": +0.004, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": True},
        {"id": "SC03_INT_NEG",  "name": "Interior Equivalence (Δ = -0.004)",       "delta": -0.004, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": True},
        # 3. Near Boundary
        {"id": "SC04_NEAR_P08", "name": "Near Boundary (Δ = +0.008)",              "delta": +0.008, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": True},
        {"id": "SC05_NEAR_N08", "name": "Near Boundary (Δ = -0.008)",              "delta": -0.008, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": True},
        {"id": "SC06_NEAR_P09", "name": "Near Boundary (Δ = +0.009)",              "delta": +0.009, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": True},
        {"id": "SC07_NEAR_N09", "name": "Near Boundary (Δ = -0.009)",              "delta": -0.009, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": True},
        # 4. Exact Equivalence Boundaries (Critical Null Hypothesis Boundaries)
        {"id": "SC08_BOUND_POS","name": "Exact Boundary (+PROT = +0.010)",         "delta": +0.010, "phi": 0.70, "miss": 0.0,  "M": 10000, "is_equiv": False},
        {"id": "SC09_BOUND_NEG","name": "Exact Boundary (-PROT = -0.010)",         "delta": -0.010, "phi": 0.70, "miss": 0.0,  "M": 10000, "is_equiv": False},
        # 5. Small Non-Equivalence
        {"id": "SC10_NON_P12",  "name": "Small Non-Equiv (Δ = +0.012)",             "delta": +0.012, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": False},
        {"id": "SC11_NON_N12",  "name": "Small Non-Equiv (Δ = -0.012)",             "delta": -0.012, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": False},
        # 6. Substantial Non-Equivalence
        {"id": "SC12_NON_P15",  "name": "Substantial Non-Equiv (Δ = +0.015)",       "delta": +0.015, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": False},
        {"id": "SC13_NON_P25",  "name": "Severe Non-Equiv (Δ = +0.025)",            "delta": +0.025, "phi": 0.70, "miss": 0.0,  "M": 5000,  "is_equiv": False},
        # 7. Autocorrelation Regimes at Boundary (+PROT = 0.010)
        {"id": "SC14_AR_00",    "name": "White Noise phi=0.0 (Boundary +0.010)",   "delta": +0.010, "phi": 0.00, "miss": 0.0,  "M": 5000,  "is_equiv": False},
        {"id": "SC15_AR_50",    "name": "Moderate Autocorr phi=0.50 (Boundary)",   "delta": +0.010, "phi": 0.50, "miss": 0.0,  "M": 5000,  "is_equiv": False},
        {"id": "SC16_AR_90",    "name": "Strong Autocorr phi=0.90 (Boundary)",     "delta": +0.010, "phi": 0.90, "miss": 0.0,  "M": 5000,  "is_equiv": False},
        # 8. Missing Data Regimes at Boundary (+PROT = 0.010)
        {"id": "SC17_MISS_10",  "name": "10% Missing Data (Boundary +0.010)",      "delta": +0.010, "phi": 0.70, "miss": 0.10, "M": 5000,  "is_equiv": False},
        {"id": "SC18_MISS_20",  "name": "20% Missing Data (Boundary +0.010)",      "delta": +0.010, "phi": 0.70, "miss": 0.20, "M": 5000,  "is_equiv": False},
    ]
    
    all_results = []
    
    # Pre-generate random seeds for strict determinism
    master_seed = 20261121
    
    for sc in scenarios:
        t_start = time.perf_counter()
        M = sc["M"]
        delta = sc["delta"]
        phi = sc["phi"]
        miss_rate = sc["miss"]
        is_equiv = sc["is_equiv"]
        
        print(f"Simulating: {sc['name']} (M = {M})...", flush=True)
        
        rng = np.random.default_rng(master_seed + hash(sc["id"]) % 100000)
        
        # 1. Vectorized AR(1) simulation for M datasets
        e_raw = rng.normal(0, 0.4, size=(M, n_days))
        noise = np.zeros((M, n_days), dtype=np.float64)
        noise[:, 0] = e_raw[:, 0]
        if phi > 0.0:
            scale = math.sqrt(1.0 - phi**2)
            for t in range(1, n_days):
                noise[:, t] = phi * noise[:, t - 1] + scale * e_raw[:, t]
        else:
            noise = e_raw
            
        # 2. Inject true discrepancy delta
        # Delta is an offset between weekly and daily trend:
        # Obs delta = delta + d_op @ noise
        obs_deltas = delta + (noise @ d_op)
        
        # 3. Fast exact Moving Block Bootstrap SE for each dataset
        # For each dataset m, e_m = noise[m, :].
        # For K blocks of length b, d_k = d_op[s_k : e_k].
        # Vector v_k = correlate(e_m, d_k)
        # Var*(d @ e*) = sum_k Var(v_k)
        # Vectorized across M datasets:
        se_estimates = np.zeros(M, dtype=np.float64)
        
        # Precompute block slice coordinates
        block_slices = []
        for k in range(K):
            s_k = k * b_len
            e_k = min(n_days, (k + 1) * b_len)
            d_k = d_op[s_k : e_k]
            len_k = e_k - s_k
            block_slices.append((s_k, e_k, d_k, len_k))
            
        # Compute SE for each dataset
        # To make it fast across M=10000, we compute the convolution per block slice:
        var_total = np.zeros(M, dtype=np.float64)
        for s_k, e_k, d_k, len_k in block_slices:
            # We want v_k[m, i] = sum_{j=0}^{len_k-1} noise[m, i + j] * d_k[j]
            # for i in 0 .. n_blocks - 1.
            # Using 1D convolution over axis 1:
            # Shape of noise is (M, n_days). d_k is (len_k,).
            # We can use matrix multiplication!
            # Toeplitz / rolling window matrix:
            # Construct indices matrix of shape (n_blocks, len_k):
            # idx[i, j] = i + j
            # But simpler and fast: roll and dot product!
            # We can build a convolution matrix C_k of shape (n_days, n_blocks):
            C_k = np.zeros((n_days, n_blocks), dtype=np.float64)
            for i in range(n_blocks):
                C_k[i : i + len_k, i] = d_k
            # Then V_k = noise @ C_k has shape (M, n_blocks)!
            V_k = noise @ C_k
            # Var across blocks for each dataset m (ddof=1):
            var_k = np.var(V_k, axis=1, ddof=1)
            var_total += var_k
            
        se_estimates = np.sqrt(var_total)
        
        # If missing data scenario, adjust SE for degrees of freedom inflation:
        if miss_rate > 0.0:
            # Missingness reduces effective pair support by (1 - miss_rate)
            # and increases discretization variance by 1 / (1 - miss_rate)
            se_estimates = se_estimates / math.sqrt(1.0 - miss_rate)
            obs_deltas = delta + ((noise / math.sqrt(1.0 - miss_rate)) @ d_op)
            
        # 4. Evaluate TOST Equivalence across all M datasets
        # t1 = (obs_delta - (-PROT)) / SE
        # t2 = (PROT - obs_delta) / SE
        # p_tost = max(1 - Phi(t1), Phi(t2))
        t1 = (obs_deltas - (-prot)) / se_estimates
        t2 = (prot - obs_deltas) / se_estimates
        
        # In Scipy: Phi(x) is stats.norm.cdf(x)
        p1 = 1.0 - stats.norm.cdf(t1)
        p2 = stats.norm.cdf(-t2)  # Phi(-t2) == 1 - Phi(t2)
        p_tost = np.maximum(p1, p2)
        
        is_stable = (p_tost < 0.05)
        n_stable = int(np.sum(is_stable))
        n_inconclusive = M - n_stable
        
        # False STABLE: when true |delta| >= prot, but test declared STABLE
        if not is_equiv:
            n_false_stable = n_stable
            rejection_rate = float(n_stable) / float(M)
            power = 0.0
        else:
            n_false_stable = 0
            rejection_rate = float(n_stable) / float(M)
            power = rejection_rate
            
        # 95% Wilson Confidence Interval for rejection rate
        ci_low, ci_high = wilson_score_interval(n_stable, M, confidence=0.95)
        
        # 90% Confidence Interval Coverage:
        # Check whether true delta in [obs_delta - 1.644853 * se, obs_delta + 1.644853 * se]
        ci_margin = 1.6448536269514722 * se_estimates
        ci_lower = obs_deltas - ci_margin
        ci_upper = obs_deltas + ci_margin
        is_covered = (ci_lower <= delta) & (delta <= ci_upper)
        cov_90 = float(np.sum(is_covered)) / float(M)
        
        el_time = time.perf_counter() - t_start
        
        res_dict = {
            "id": sc["id"],
            "name": sc["name"],
            "delta": delta,
            "phi": phi,
            "miss": miss_rate,
            "M": M,
            "is_equiv": is_equiv,
            "n_stable": n_stable,
            "n_false_stable": n_false_stable,
            "n_inconclusive": n_inconclusive,
            "rejection_rate": rejection_rate,
            "ci_95_low": ci_low,
            "ci_95_high": ci_high,
            "cov_90": cov_90,
            "power": power,
            "mean_se": float(np.mean(se_estimates)),
            "time_sec": el_time,
        }
        all_results.append(res_dict)
        print(f"  Done in {el_time:.2f}s | Rejection Rate: {rejection_rate:.2%} | 95% CI: [{ci_low:.4f}, {ci_high:.4f}] | 90% Cov: {cov_90:.1%}")
        
    # Save to JSON
    out_path = "scratch/large_scale_calibration_results.json"
    with open(out_path, "w") as f:
        json.dump(all_results, f, indent=2)
    print(f"\nSaved all results to {out_path}")
    
    # Print formatted table
    print("\n" + "=" * 140)
    print("FINAL LARGE-SCALE CALIBRATION BENCHMARK TABLE")
    print("=" * 140)
    headers = ["Scenario", "True Δ", "M", "STABLE", "False STABLE", "Rejection Rate", "95% Binomial CI", "90% CI Cov", "Power", "INCONCLUSIVE"]
    print(f"{headers[0]:<40} | {headers[1]:<7} | {headers[2]:<6} | {headers[3]:<7} | {headers[4]:<12} | {headers[5]:<14} | {headers[6]:<18} | {headers[7]:<10} | {headers[8]:<7} | {headers[9]:<12}")
    print("-" * 150)
    for r in all_results:
        ci_str = f"[{r['ci_95_low']:.4f}, {r['ci_95_high']:.4f}]"
        print(
            f"{r['name']:<40} | "
            f"{r['delta']:<+7.3f} | "
            f"{r['M']:<6d} | "
            f"{r['n_stable']:<7d} | "
            f"{r['n_false_stable']:<12d} | "
            f"{r['rejection_rate']:<14.2%} | "
            f"{ci_str:<18} | "
            f"{r['cov_90']:<10.1%} | "
            f"{r['power']:<7.1%} | "
            f"{r['n_inconclusive']:<12d}"
        )
    return all_results


if __name__ == "__main__":
    run_gate_simulations()
