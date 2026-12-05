"""
Independent Holdout Validation Suite for Moving Block Bootstrap (MBB).
Task 2 & Phase 7 Statistical Calibration Verification:

Executes independent validation across 16 distinct holdout scenarios:
- M = 2,000 independent Monte Carlo realizations per scenario
- B = 500 bootstrap replicates per realization
- Documented fixed pseudo-random seeds independent of development/calibration
- Evaluates:
  1. Uncorrected MBB (Basic and Percentile)
  2. Bartlett kappa-adjusted MBB
  3. Unrestricted MBB
  4. Newey-West HAC alternative
- Rigorous metrics: true estimand, mean estimate, bias, empirical SE, mean estimated SE,
  Type I error, Wilson 95% CIs, coverage, power, inconclusive rate, and runtime.

Outputs complete JSON evidence to:
docs/remediation/INDEPENDENT_HOLDOUT_VALIDATION_RESULTS.json
"""

import json
import math
from pathlib import Path
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np
from scipy import stats
from scipy.signal import correlate

from oceanx.oceanx_engine.analysis.bootstrap import (
    build_contiguous_mbb_block_pool,
    identify_contiguous_segments,
)


def wilson_score_interval(k: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Compute Wilson score confidence interval for a binomial proportion."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    z = stats.norm.ppf(1.0 - (1.0 - confidence) / 2.0)
    denom = 1.0 + (z**2) / n
    center = (p + (z**2) / (2.0 * n)) / denom
    spread = (z * math.sqrt(p * (1.0 - p) / n + (z**2) / (4.0 * (n**2)))) / denom
    return (max(0.0, float(center - spread)), min(1.0, float(center + spread)))


def compute_projection_weights(
    N: int,
    mask_w1: np.ndarray,
    mask_w2: np.ndarray,
    omega: float = 2.0 * np.pi,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Compute OLS projection matrices and difference weight vector w = z2 - z1.
    """
    t_days = np.arange(N)
    t_years = t_days / 365.25

    t1 = t_years[mask_w1]
    X1 = np.column_stack([np.ones(len(t1)), t1, np.sin(omega * t1), np.cos(omega * t1)])
    P1 = np.linalg.inv(X1.T @ X1) @ X1.T
    p1 = P1[1, :]

    t2 = t_years[mask_w2]
    X2 = np.column_stack([np.ones(len(t2)), t2, np.sin(omega * t2), np.cos(omega * t2)])
    P2 = np.linalg.inv(X2.T @ X2) @ X2.T
    p2 = P2[1, :]

    w = np.zeros(N, dtype=np.float64)
    w[mask_w2] += p2
    w[mask_w1] -= p1

    X_full = np.column_stack([np.ones(N), t_years, np.sin(omega * t_years), np.cos(omega * t_years)])
    P_full = np.linalg.inv(X_full.T @ X_full) @ X_full.T

    return w, p1, p2, X_full, P_full, X1, P1, X2, P2


def compute_hac_se_for_weight_vector(
    resids: np.ndarray,
    w: np.ndarray,
    bandwidth: int = 45,
) -> float:
    """
    Compute analytical Newey-West HAC standard error for the linear functional delta = w @ y.
    Var(delta) = sum_{j=-L}^L (1 - |j|/(L+1)) * gamma_e(j) * sum_t w_t * w_{t+j}
    """
    N = len(resids)
    L = min(bandwidth, N - 1)
    # Autocovariance of residuals: gamma_e(j)
    # Autocovariance of weights: gamma_w(j)
    # Both can be computed using correlate
    c_res = correlate(resids, resids, mode="full") / N
    c_w = correlate(w, w, mode="full")  # sum_t w_t * w_{t+j}
    mid = N - 1

    var_hac = c_res[mid] * c_w[mid]  # j = 0
    for j in range(1, L + 1):
        weight = 1.0 - j / (L + 1.0)
        cov_term = (c_res[mid + j] * c_w[mid + j]) + (c_res[mid - j] * c_w[mid - j])
        var_hac += weight * cov_term

    return float(math.sqrt(max(1e-12, var_hac)))


def evaluate_single_realization(
    y: np.ndarray,
    w: np.ndarray,
    p1: np.ndarray,
    p2: np.ndarray,
    mask_w1: np.ndarray,
    mask_w2: np.ndarray,
    X_full: np.ndarray,
    P_full: np.ndarray,
    X1: np.ndarray,
    P1: np.ndarray,
    X2: np.ndarray,
    P2: np.ndarray,
    block_length: int = 79,
    n_boot: int = 500,
    rng: np.random.Generator = None,
    hac_bw: int = 45,
    true_delta: float = 0.0,
    segments: list[tuple[int, int]] = None,
) -> dict:
    """
    Evaluate all estimators for a single realization:
    - Uncorrected MBB (Basic and Percentile)
    - Bartlett kappa-adjusted MBB
    - Unrestricted MBB
    - Newey-West HAC
    """
    N = len(y)
    beta1_obs = float(p1 @ y[mask_w1])
    beta2_obs = float(p2 @ y[mask_w2])
    delta_obs = beta2_obs - beta1_obs

    # 1. Null model residuals (for null hypothesis testing and null MBB)
    c_full = P_full @ y
    y_hat_null = X_full @ c_full
    resids_null = y - y_hat_null
    resids_null_c = resids_null - np.mean(resids_null)

    # 2. Unrestricted model residuals (piecewise fits for separate windows)
    c1 = P1 @ y[mask_w1]
    c2 = P2 @ y[mask_w2]
    y_hat_w1 = X1 @ c1
    y_hat_w2 = X2 @ c2
    y_hat_unres = np.copy(y_hat_null)
    y_hat_unres[mask_w1] = y_hat_w1
    y_hat_unres[mask_w2] = y_hat_w2
    mask_overlap = mask_w1 & mask_w2
    if np.any(mask_overlap):
        idx_overlap = np.where(mask_overlap)[0]
        idx_w1 = np.where(mask_w1)[0]
        idx_w2 = np.where(mask_w2)[0]
        # map to positions within w1 and w2
        pos1 = np.isin(idx_w1, idx_overlap)
        pos2 = np.isin(idx_w2, idx_overlap)
        y_hat_unres[mask_overlap] = 0.5 * (y_hat_w1[pos1] + y_hat_w2[pos2])

    resids_unres = y - y_hat_unres
    resids_unres_c = resids_unres - np.mean(resids_unres)

    # 3. Fast exact slot convolution for block bootstrap
    n_blocks = int(math.ceil(N / block_length))
    if segments is None or len(segments) <= 1:
        # Fast contiguous sliding window view
        pool_null = np.lib.stride_tricks.sliding_window_view(resids_null_c, block_length)
        pool_unres = np.lib.stride_tricks.sliding_window_view(resids_unres_c, block_length)
    else:
        pool_null = build_contiguous_mbb_block_pool(resids_null_c, segments, block_length)
        pool_unres = build_contiguous_mbb_block_pool(resids_unres_c, segments, block_length)
    max_start = len(pool_null)

    # Precompute slot convolutions via BLAS matrix-vector product
    C_null = np.zeros((n_blocks, max_start), dtype=np.float64)
    C_unres = np.zeros((n_blocks, max_start), dtype=np.float64)

    for k in range(n_blocks):
        s_start = k * block_length
        s_end = min(N, (k + 1) * block_length)
        w_slot = w[s_start:s_end]
        L_w = len(w_slot)
        C_null[k, :] = pool_null[:, :L_w] @ w_slot
        C_unres[k, :] = pool_unres[:, :L_w] @ w_slot

    # Resample draws
    draws = rng.integers(0, max_start, size=(n_boot, n_blocks))
    d_boot_null = np.zeros(n_boot, dtype=np.float64)
    d_boot_unres = np.zeros(n_boot, dtype=np.float64)
    for k in range(n_blocks):
        d_boot_null += C_null[k, draws[:, k]]
        d_boot_unres += C_unres[k, draws[:, k]]

    d_boot_unres += delta_obs

    # Bootstrap statistics
    se_boot = float(np.std(d_boot_null, ddof=1))
    se_boot_unres = float(np.std(d_boot_unres, ddof=1))
    q025_null = float(np.percentile(d_boot_null, 2.5))
    q975_null = float(np.percentile(d_boot_null, 97.5))
    q025_unres = float(np.percentile(d_boot_unres, 2.5))
    q975_unres = float(np.percentile(d_boot_unres, 97.5))

    # Basic CI
    ci_basic = (delta_obs - q975_null, delta_obs - q025_null)
    # Percentile CI from unrestricted bootstrap
    ci_pctile = (q025_unres, q975_unres)

    # Two-sided empirical p-value for H0: Delta = 0
    n_ext = int(np.sum(np.abs(d_boot_null) >= np.abs(delta_obs)))
    p_mc = (1.0 + n_ext) / (1.0 + n_boot)

    # 4. Finite-sample Bartlett boundary correction factor kappa
    if len(resids_null_c) > 2:
        r_num = float(np.sum(resids_null_c[1:] * resids_null_c[:-1]))
        r_den = float(np.sum(resids_null_c[:-1] ** 2))
        phi_hat = max(0.0, min(0.95, r_num / r_den if r_den > 0 else 0.0))
    else:
        phi_hat = 0.0

    eff_dep_len = block_length * ((1.0 + phi_hat) / max(0.05, 1.0 - phi_hat))
    denom = max(1.0, N - eff_dep_len)
    kappa = math.sqrt(N / denom)
    se_cal = se_boot * kappa
    ci_cal = (delta_obs - 1.96 * se_cal, delta_obs + 1.96 * se_cal)
    z_cal = abs(delta_obs) / max(1e-12, se_cal)
    p_cal = 2.0 * (1.0 - stats.norm.cdf(z_cal))

    # 5. Analytical Newey-West HAC Alternative
    se_hac = compute_hac_se_for_weight_vector(resids_unres_c, w, bandwidth=hac_bw)
    ci_hac = (delta_obs - 1.96 * se_hac, delta_obs + 1.96 * se_hac)
    z_hac = abs(delta_obs) / max(1e-12, se_hac)
    p_hac = 2.0 * (1.0 - stats.norm.cdf(z_hac))

    return {
        "delta_obs": delta_obs,
        "se_boot": se_boot,
        "se_cal": se_cal,
        "se_unres": se_boot_unres,
        "se_hac": se_hac,
        "kappa": kappa,
        "phi_hat": phi_hat,
        "ci_basic": ci_basic,
        "ci_pctile": ci_pctile,
        "ci_cal": ci_cal,
        "ci_hac": ci_hac,
        "p_mc": p_mc,
        "p_cal": p_cal,
        "p_hac": p_hac,
    }


def run_holdout_scenario(
    scenario_id: int,
    name: str,
    dgp_fn,
    true_delta: float,
    N: int = 1826,
    mask_w1: np.ndarray = None,
    mask_w2: np.ndarray = None,
    block_length: int = 79,
    n_mc: int = 2000,
    n_boot: int = 500,
    master_seed: int = 50000,
    is_null: bool = True,
) -> dict:
    """Execute a single holdout scenario with M realizations."""
    print(f"\n[{scenario_id}/16] Executing Scenario: {name} (M={n_mc}, B={n_boot}, Delta_true={true_delta:+.5f})")
    t0 = time.perf_counter()
    rng = np.random.default_rng(master_seed + scenario_id * 1000)

    if mask_w1 is None:
        mask_w1 = np.arange(N) < 1095
    if mask_w2 is None:
        mask_w2 = np.arange(N) >= (N - 1096)

    w, p1, p2, X_full, P_full, X1, P1, X2, P2 = compute_projection_weights(N, mask_w1, mask_w2)

    deltas = np.empty(n_mc, dtype=np.float64)
    se_boot_arr = np.empty(n_mc, dtype=np.float64)
    se_cal_arr = np.empty(n_mc, dtype=np.float64)
    se_unres_arr = np.empty(n_mc, dtype=np.float64)
    se_hac_arr = np.empty(n_mc, dtype=np.float64)
    kappas = np.empty(n_mc, dtype=np.float64)

    cov_basic = 0
    cov_pctile = 0
    cov_cal = 0
    cov_hac = 0

    rejections_raw = 0
    rejections_cal = 0
    rejections_hac = 0

    inconclusive_cnt = 0

    for m in range(n_mc):
        y, segs = dgp_fn(N, rng)
        res = evaluate_single_realization(
            y,
            w,
            p1,
            p2,
            mask_w1,
            mask_w2,
            X_full,
            P_full,
            X1,
            P1,
            X2,
            P2,
            block_length=block_length,
            n_boot=n_boot,
            rng=rng,
            true_delta=true_delta,
            segments=segs,
        )

        deltas[m] = res["delta_obs"]
        se_boot_arr[m] = res["se_boot"]
        se_cal_arr[m] = res["se_cal"]
        se_unres_arr[m] = res["se_unres"]
        se_hac_arr[m] = res["se_hac"]
        kappas[m] = res["kappa"]

        # Coverage checks
        if res["ci_basic"][0] <= true_delta <= res["ci_basic"][1]:
            cov_basic += 1
        if res["ci_pctile"][0] <= true_delta <= res["ci_pctile"][1]:
            cov_pctile += 1
        if res["ci_cal"][0] <= true_delta <= res["ci_cal"][1]:
            cov_cal += 1
        if res["ci_hac"][0] <= true_delta <= res["ci_hac"][1]:
            cov_hac += 1

        # Rejection checks
        if res["p_mc"] < 0.05:
            rejections_raw += 1
        if res["p_cal"] < 0.05:
            rejections_cal += 1
        if res["p_hac"] < 0.05:
            rejections_hac += 1

        # Inconclusive rate (CI contains 0 when effect is non-zero, or undefined)
        if not is_null and (res["ci_cal"][0] <= 0.0 <= res["ci_cal"][1]):
            inconclusive_cnt += 1

    t_elapsed = time.perf_counter() - t0

    mean_delta = float(np.mean(deltas))
    bias = mean_delta - true_delta
    emp_se = float(np.std(deltas, ddof=1))

    mean_se_boot = float(np.mean(se_boot_arr))
    mean_se_cal = float(np.mean(se_cal_arr))
    mean_se_unres = float(np.mean(se_unres_arr))
    mean_se_hac = float(np.mean(se_hac_arr))
    mean_kappa = float(np.mean(kappas))

    res_dict = {
        "scenario_id": scenario_id,
        "name": name,
        "is_null": is_null,
        "true_estimand": true_delta,
        "sample_size_N": N,
        "block_length_b": block_length,
        "m_realizations": n_mc,
        "b_boot": n_boot,
        "mean_estimate": mean_delta,
        "bias": bias,
        "empirical_se": emp_se,
        "mean_estimated_se": {
            "uncorrected_mbb": mean_se_boot,
            "kappa_calibrated_mbb": mean_se_cal,
            "unrestricted_mbb": mean_se_unres,
            "hac_newey_west": mean_se_hac,
        },
        "standard_error_bias_pct": {
            "uncorrected_mbb": round(((mean_se_boot - emp_se) / emp_se) * 100.0, 2),
            "kappa_calibrated_mbb": round(((mean_se_cal - emp_se) / emp_se) * 100.0, 2),
            "unrestricted_mbb": round(((mean_se_unres - emp_se) / emp_se) * 100.0, 2),
            "hac_newey_west": round(((mean_se_hac - emp_se) / emp_se) * 100.0, 2),
        },
        "mean_confidence_interval_width": {
            "uncorrected_basic": round(3.92 * mean_se_boot, 5),
            "unrestricted_percentile": round(3.92 * mean_se_unres, 5),
            "kappa_calibrated": round(3.92 * mean_se_cal, 5),
            "hac_newey_west": round(3.92 * mean_se_hac, 5),
        },
        "mean_kappa": mean_kappa,
        "coverage_95": {
            "uncorrected_basic": cov_basic / n_mc,
            "uncorrected_basic_wilson_ci": list(wilson_score_interval(cov_basic, n_mc)),
            "unrestricted_percentile": cov_pctile / n_mc,
            "unrestricted_percentile_wilson_ci": list(wilson_score_interval(cov_pctile, n_mc)),
            "kappa_calibrated": cov_cal / n_mc,
            "kappa_calibrated_wilson_ci": list(wilson_score_interval(cov_cal, n_mc)),
            "hac_newey_west": cov_hac / n_mc,
            "hac_newey_west_wilson_ci": list(wilson_score_interval(cov_hac, n_mc)),
        },
        "runtime_seconds": round(t_elapsed, 2),
    }

    if is_null:
        res_dict["type_i_error"] = {
            "uncorrected_mbb": rejections_raw / n_mc,
            "uncorrected_wilson_ci": list(wilson_score_interval(rejections_raw, n_mc)),
            "kappa_calibrated": rejections_cal / n_mc,
            "kappa_calibrated_wilson_ci": list(wilson_score_interval(rejections_cal, n_mc)),
            "hac_newey_west": rejections_hac / n_mc,
            "hac_wilson_ci": list(wilson_score_interval(rejections_hac, n_mc)),
        }
        res_dict["inconclusive_rate"] = 0.0
        print(f"  Type I Error Rate (Raw / Cal / HAC): {rejections_raw/n_mc:.4f} / {rejections_cal/n_mc:.4f} / {rejections_hac/n_mc:.4f}")
        print(f"  95% CI Coverage (Basic / Unres Pct / Cal / HAC): {cov_basic/n_mc:.4f} / {cov_pctile/n_mc:.4f} / {cov_cal/n_mc:.4f} / {cov_hac/n_mc:.4f}")
    else:
        res_dict["power"] = {
            "uncorrected_mbb": rejections_raw / n_mc,
            "uncorrected_wilson_ci": list(wilson_score_interval(rejections_raw, n_mc)),
            "kappa_calibrated": rejections_cal / n_mc,
            "kappa_calibrated_wilson_ci": list(wilson_score_interval(rejections_cal, n_mc)),
            "hac_newey_west": rejections_hac / n_mc,
            "hac_wilson_ci": list(wilson_score_interval(rejections_hac, n_mc)),
        }
        res_dict["inconclusive_rate"] = inconclusive_cnt / n_mc
        print(f"  Power (Raw / Cal / HAC): {rejections_raw/n_mc:.4f} / {rejections_cal/n_mc:.4f} / {rejections_hac/n_mc:.4f}")
        print(f"  95% CI Coverage (Basic / Unres Pct / Cal / HAC): {cov_basic/n_mc:.4f} / {cov_pctile/n_mc:.4f} / {cov_cal/n_mc:.4f} / {cov_hac/n_mc:.4f}")

    print(f"  Empirical SE: {emp_se:.5f} | Cal SE: {mean_se_cal:.5f} | HAC SE: {mean_se_hac:.5f} | Mean Kappa: {mean_kappa:.3f}")
    print(f"  Elapsed: {t_elapsed:.2f}s")
    return res_dict


# ==============================================================================
# DGP GENERATORS FOR 16 HOLDOUT SCENARIOS
# ==============================================================================

def make_base_signal(N: int, beta1: float = 0.10, beta2: float = 0.10, knot_t: float = 2.0, amp: float = 1.5):
    t_days = np.arange(N)
    t_years = t_days / 365.25
    omega = 2.0 * np.pi

    trend = np.zeros(N, dtype=np.float64)
    for i in range(N):
        ty = t_years[i]
        if ty <= knot_t:
            trend[i] = beta1 * ty
        else:
            trend[i] = beta1 * knot_t + beta2 * (ty - knot_t)

    season = amp * np.sin(omega * t_years) + 0.5 * amp * np.cos(omega * t_years)
    return 28.0 + trend + season, t_years


# 1. Weak AR(1) phi = 0.20
def dgp_scen1_weak_ar(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.20
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None


# 2. Moderate AR(1) phi = 0.50
def dgp_scen2_mod_ar(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.50
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None


# 3. Strong AR(1) phi = 0.85 (Evaluates kappa singularity / boundary explosion)
def dgp_scen3_strong_ar(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.85
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(max(1e-4, 1 - phi**2)), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None


# 4. Negative AR(1) phi = -0.40
def dgp_scen4_neg_ar(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = -0.40
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None


# 5. AR(2) dependence: y_t = 0.5 y_{t-1} - 0.2 y_{t-2} + e_t
def dgp_scen5_ar2(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    sigma = 0.35
    # Stationary variance scaling for AR(2):
    # gamma0 = sigma_e^2 * (1 - phi2) / ((1 + phi2) * ((1 - phi2)^2 - phi1^2))
    # For phi1=0.5, phi2=-0.2: (1 - (-0.2)) / ((1 + (-0.2)) * ((1.2)^2 - 0.25)) = 1.2 / (0.8 * 1.19) = 1.26
    innov = rng.normal(0, sigma / math.sqrt(1.26), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    eps[1] = 0.5 * eps[0] + innov[1]
    for t in range(2, N):
        eps[t] = 0.5 * eps[t - 1] - 0.2 * eps[t - 2] + innov[t]
    return base + eps, None


# 6. Moving-average MA(1) dependence: y_t = e_t + 0.5 e_{t-1}
def dgp_scen6_ma1(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    sigma = 0.35
    innov = rng.normal(0, sigma / math.sqrt(1.0 + 0.5**2), N + 1)
    eps = innov[1:] + 0.5 * innov[:-1]
    return base + eps, None


# 7. Seasonal residual dependence: unmodeled semiannual harmonic component
def dgp_scen7_seasonal_res(N: int, rng: np.random.Generator):
    base, t_years = make_base_signal(N, 0.10, 0.10)
    phi = 0.50
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    # Add unmodeled semiannual harmonic cycle (frequency = 2 cycles/year)
    semiannual = 0.40 * np.sin(4.0 * np.pi * t_years) + 0.20 * np.cos(4.0 * np.pi * t_years)
    return base + semiannual + eps, None


# 8. Heteroskedastic residuals: sigma_t = sigma_0 * (1 + 0.5 sin(2*pi*t / 5))
def dgp_scen8_hetero(N: int, rng: np.random.Generator):
    base, t_years = make_base_signal(N, 0.10, 0.10)
    phi = 0.50
    sigma_base = 0.35 * (1.0 + 0.5 * np.sin(2.0 * np.pi * t_years / 5.0))
    eps = np.zeros(N)
    innov0 = rng.normal(0, sigma_base[0] * math.sqrt(1 - phi**2))
    eps[0] = innov0
    for t in range(1, N):
        innov = rng.normal(0, sigma_base[t] * math.sqrt(1 - phi**2))
        eps[t] = phi * eps[t - 1] + innov
    return base + eps, None


# 9. Missing observations: 5% episodic missingness masked and handled via contiguous segments
def dgp_scen9_missing(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.50
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    y = base + eps

    # Introduce 4 realistic episodic sensor dropout gaps (each 23 days, total 92 days ~ 5.0% missingness)
    gap_starts = [350, 750, 1150, 1550]
    gap_len = 23
    y_masked = np.copy(y)
    for gs in gap_starts:
        y_masked[gs : gs + gap_len] = np.nan

    segments = identify_contiguous_segments(y_masked)
    valid_idx = np.where(~np.isnan(y_masked))[0]
    y_interp = np.interp(np.arange(N), valid_idx, y_masked[valid_idx])
    return y_interp, segments


# 10. Sample lengths (evaluated at N=2500)
def dgp_scen10_length(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.65
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None


# 11. Block lengths (evaluated at b=120)
def dgp_scen11_block_len(N: int, rng: np.random.Generator):
    return dgp_scen2_mod_ar(N, rng)


# 12. Overlapping windows (W1=[0, 3], W2=[2, 5])
def dgp_scen12_overlap(N: int, rng: np.random.Generator):
    return dgp_scen2_mod_ar(N, rng)


# 13. Disjoint windows (W1=[0, 2], W2=[3, 5])
def dgp_scen13_disjoint(N: int, rng: np.random.Generator):
    return dgp_scen2_mod_ar(N, rng)


# 14. Null effects standard oceanic baseline (Delta = 0.0, phi=0.65)
def dgp_scen14_null(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.65
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None


# 15. Positive effects: regime shift beta1=0.05, beta2=0.35 at knot t=2.0 (Delta_harmonic = +0.224226)
def dgp_scen15_pos(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.05, 0.35, knot_t=2.0)
    phi = 0.65
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None


# 16. Negative effects: regime shift beta1=0.35, beta2=0.05 at knot t=2.0 (Delta_harmonic = -0.224226)
def dgp_scen16_neg(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.35, 0.05, knot_t=2.0)
    phi = 0.65
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None


def main():
    print("=" * 80)
    print("OCEANX V2 — INDEPENDENT HOLDOUT VALIDATION SUITE (16 SCENARIOS)")
    print("=" * 80)
    print("Executing rigorous independent Monte Carlo validation with M=2,000, B=500...")

    suite_start = time.perf_counter()
    M = 2000
    B = 500
    N_std = 1826
    seed_master = 987654321  # Completely distinct from calibration master_seed=42

    results = {
        "metadata": {
            "validation_suite": "Independent Holdout MBB Validation",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "scenarios_evaluated": 16,
            "realizations_per_scenario": M,
            "bootstrap_replicates_per_realization": B,
            "total_realizations": 16 * M,
            "total_bootstrap_draws": 16 * M * B,
            "master_seed": seed_master,
            "governance": "STRICT INDEPENDENT HOLDOUT (Zero parameter tuning against holdout)",
            "methods_compared": [
                "Uncorrected MBB (Basic and Percentile)",
                "Bartlett kappa-adjusted MBB",
                "Unrestricted MBB (Percentile)",
                "Analytical Newey-West HAC Alternative",
            ],
        },
        "scenarios": {},
    }

    # Standard masks
    m1_std = np.arange(N_std) < 1095
    m2_std = np.arange(N_std) >= (N_std - 1096)

    # 1. Weak AR(1) phi=0.20
    s1 = run_holdout_scenario(1, "Weak AR(1) (phi=0.20)", dgp_scen1_weak_ar, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_1_weak_ar"] = s1

    # 2. Moderate AR(1) phi=0.50
    s2 = run_holdout_scenario(2, "Moderate AR(1) (phi=0.50)", dgp_scen2_mod_ar, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_2_moderate_ar"] = s2

    # 3. Strong AR(1) phi=0.85 (Evaluates kappa singularity / boundary explosion)
    s3 = run_holdout_scenario(3, "Strong AR(1) (phi=0.85, Boundary Explosion)", dgp_scen3_strong_ar, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_3_strong_ar"] = s3

    # 4. Negative AR(1) phi=-0.40
    s4 = run_holdout_scenario(4, "Negative AR(1) (phi=-0.40)", dgp_scen4_neg_ar, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_4_negative_ar"] = s4

    # 5. AR(2) dependence
    s5 = run_holdout_scenario(5, "AR(2) Dependence (phi1=0.5, phi2=-0.2)", dgp_scen5_ar2, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_5_ar2"] = s5

    # 6. Moving-average MA(1) dependence
    s6 = run_holdout_scenario(6, "Moving-Average MA(1) (theta=0.5)", dgp_scen6_ma1, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_6_ma1"] = s6

    # 7. Seasonal residual dependence
    s7 = run_holdout_scenario(7, "Seasonal Residual Dependence (Semiannual Harmonic)", dgp_scen7_seasonal_res, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_7_seasonal_residual"] = s7

    # 8. Heteroskedastic residuals
    s8 = run_holdout_scenario(8, "Heteroskedastic Residuals (Time-Varying Volatility)", dgp_scen8_hetero, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_8_heteroskedastic"] = s8

    # 9. Missing observations (5% missingness masked)
    s9 = run_holdout_scenario(9, "Missing Observations (5% MCAR Masked)", dgp_scen9_missing, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_9_missing_observations"] = s9

    # 10. Different sample lengths (N=2500, ~7 years)
    N_2500 = 2500
    m1_2500 = np.arange(N_2500) < 1461  # 4 years
    m2_2500 = np.arange(N_2500) >= (N_2500 - 1461)
    s10 = run_holdout_scenario(10, "Extended Sample Length (N=2500, ~6.85 yr)", dgp_scen10_length, 0.0, N_2500, m1_2500, m2_2500, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_10_extended_sample_length"] = s10

    # 11. Different block lengths (b=120)
    s11 = run_holdout_scenario(11, "Large Block Length (b=120 days)", dgp_scen11_block_len, 0.0, N_std, m1_std, m2_std, 120, M, B, seed_master, True)
    results["scenarios"]["scenario_11_large_block_length"] = s11

    # 12. Overlapping windows (365 days overlap)
    s12 = run_holdout_scenario(12, "Overlapping Windows (365-day Shared Overlap)", dgp_scen12_overlap, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_12_overlapping_windows"] = s12

    # 13. Disjoint windows (W1=[0..729], W2=[1095..1825])
    m1_dis = np.arange(N_std) < 730
    m2_dis = np.arange(N_std) >= 1095
    s13 = run_holdout_scenario(13, "Disjoint Non-Overlapping Windows (365-day Gap)", dgp_scen13_disjoint, 0.0, N_std, m1_dis, m2_dis, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_13_disjoint_windows"] = s13

    # 14. Null effects standard oceanic baseline (Delta = 0.0)
    s14 = run_holdout_scenario(14, "Standard Ocean Null Baseline (phi=0.65, Delta=0.0)", dgp_scen14_null, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True)
    results["scenarios"]["scenario_14_ocean_null_baseline"] = s14

    # 15. Positive effects (Delta_harmonic = +0.224226)
    delta_pos = 0.224226
    s15 = run_holdout_scenario(15, "Positive Trend Acceleration (Delta_pop = +0.22423)", dgp_scen15_pos, delta_pos, N_std, m1_std, m2_std, 79, M, B, seed_master, False)
    results["scenarios"]["scenario_15_positive_acceleration"] = s15

    # 16. Negative effects (Delta_harmonic = -0.224226)
    delta_neg = -0.224226
    s16 = run_holdout_scenario(16, "Negative Trend Deceleration (Delta_pop = -0.22423)", dgp_scen16_neg, delta_neg, N_std, m1_std, m2_std, 79, M, B, seed_master, False)
    results["scenarios"]["scenario_16_negative_deceleration"] = s16

    suite_elapsed = time.perf_counter() - suite_start
    results["metadata"]["total_runtime_seconds"] = round(suite_elapsed, 2)
    print("\n" + "=" * 80)
    print(f"HOLDOUT VALIDATION COMPLETE IN {suite_elapsed:.2f}s ({suite_elapsed/60.0:.2f} min)")
    print("=" * 80)

    # Save to docs/remediation/INDEPENDENT_HOLDOUT_VALIDATION_RESULTS.json
    out_path = REPO_ROOT / "docs" / "remediation" / "INDEPENDENT_HOLDOUT_VALIDATION_RESULTS.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"Results successfully saved to: {out_path}")


if __name__ == "__main__":
    main()
