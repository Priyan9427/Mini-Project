"""
Remediated Statistical Validation Benchmark for OceanX V2 Moving Block Bootstrap (MBB).
Addresses all Phase 7 Acceptance Criteria and Investigates:
1. Seasonal residual failure mechanisms (Model A vs Model B + Harmonic F-test diagnostic).
2. Missing observation mechanisms (Segment-constrained MBB vs historical linear interpolation).
3. Non-random seasonal missingness (summer monsoon dropout).
4. Full grid of AR(1), AR(2), MA(1), heteroskedasticity, sample sizes, block sizes, and window topologies.
5. True finite-sample coverage behavior of Unrestricted MBB.
6. Exact contrast-weight formulation of Newey-West HAC.

Executes M = 2,000 Monte Carlo realizations with B = 500 bootstrap replicates per realization
using an independent pseudo-random seed (77712345).

Outputs:
docs/remediation/REMEDIATED_STATISTICAL_VALIDATION_RESULTS.json
"""

import json
import math
import os
from pathlib import Path
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pandas as pd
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
    include_semiannual: bool = False,
    valid_obs_mask: np.ndarray = None,
) -> dict:
    """
    Compute OLS projection matrices and difference weight vector w = z2 - z1.
    Supports optional inclusion of semiannual harmonic terms and missing-data masking.
    """
    t_days = np.arange(N)
    t_years = t_days / 365.25
    omega = 2.0 * np.pi

    if valid_obs_mask is None:
        obs_idx = np.arange(N)
    else:
        obs_idx = np.where(valid_obs_mask)[0]

    t_obs = t_years[obs_idx]
    N_obs = len(obs_idx)

    # Design matrix builder
    def build_design(t_vec: np.ndarray) -> np.ndarray:
        cols = [np.ones(len(t_vec)), t_vec, np.sin(omega * t_vec), np.cos(omega * t_vec)]
        if include_semiannual:
            cols.extend([np.sin(2.0 * omega * t_vec), np.cos(2.0 * omega * t_vec)])
        return np.column_stack(cols)

    # Window masks restricted to observed points
    w1_obs_mask = mask_w1[obs_idx]
    w2_obs_mask = mask_w2[obs_idx]

    t1 = t_obs[w1_obs_mask]
    X1 = build_design(t1)
    P1 = np.linalg.inv(X1.T @ X1) @ X1.T
    p1 = P1[1, :]

    t2 = t_obs[w2_obs_mask]
    X2 = build_design(t2)
    P2 = np.linalg.inv(X2.T @ X2) @ X2.T
    p2 = P2[1, :]

    w_obs = np.zeros(N_obs, dtype=np.float64)
    w_obs[w2_obs_mask] += p2
    w_obs[w1_obs_mask] -= p1

    X_full_obs = build_design(t_obs)
    P_full_obs = np.linalg.inv(X_full_obs.T @ X_full_obs) @ X_full_obs.T

    return {
        "w_obs": w_obs,
        "p1": p1,
        "p2": p2,
        "X_full_obs": X_full_obs,
        "P_full_obs": P_full_obs,
        "X1": X1,
        "P1": P1,
        "X2": X2,
        "P2": P2,
        "obs_idx": obs_idx,
        "w1_obs_mask": w1_obs_mask,
        "w2_obs_mask": w2_obs_mask,
        "include_semiannual": include_semiannual,
    }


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
    c_res = correlate(resids, resids, mode="full") / N
    c_w = correlate(w, w, mode="full")
    mid = N - 1

    var_hac = c_res[mid] * c_w[mid]
    for j in range(1, L + 1):
        weight = 1.0 - j / (L + 1.0)
        cov_term = (c_res[mid + j] * c_w[mid + j]) + (c_res[mid - j] * c_w[mid - j])
        var_hac += weight * cov_term

    return float(math.sqrt(max(1e-12, var_hac)))


def evaluate_single_realization(
    y_full: np.ndarray,
    proj: dict,
    block_length: int = 79,
    n_boot: int = 500,
    rng: np.random.Generator = None,
    hac_bw: int = 45,
    true_delta: float = 0.0,
    segments: list[tuple[int, int]] = None,
    use_interpolation_defect: bool = False,
) -> dict:
    """
    Evaluate all inference procedures on a single Monte Carlo realization.
    """
    obs_idx = proj["obs_idx"]
    w1_obs_mask = proj["w1_obs_mask"]
    w2_obs_mask = proj["w2_obs_mask"]
    w_obs = proj["w_obs"]
    p1 = proj["p1"]
    p2 = proj["p2"]
    X_full_obs = proj["X_full_obs"]
    P_full_obs = proj["P_full_obs"]
    X1 = proj["X1"]
    P1 = proj["P1"]
    X2 = proj["X2"]
    P2 = proj["P2"]
    N_obs = len(obs_idx)
    N_full = len(y_full)

    if use_interpolation_defect:
        # Recreate the defective interpolation scenario
        valid_idx = np.where(~np.isnan(y_full))[0]
        y_effective = np.interp(np.arange(N_full), valid_idx, y_full[valid_idx])
        y_eval = y_effective
        segments = None
    else:
        y_eval = y_full[obs_idx]

    beta1_obs = float(p1 @ y_eval[w1_obs_mask])
    beta2_obs = float(p2 @ y_eval[w2_obs_mask])
    delta_obs = beta2_obs - beta1_obs

    # 1. Null model fit
    c_full = P_full_obs @ y_eval
    y_hat_null = X_full_obs @ c_full
    resids_null = y_eval - y_hat_null
    resids_null_c = resids_null - np.mean(resids_null)

    # 2. Unrestricted model fit (separate window OLS)
    c1 = P1 @ y_eval[w1_obs_mask]
    c2 = P2 @ y_eval[w2_obs_mask]
    y_hat_w1 = X1 @ c1
    y_hat_w2 = X2 @ c2
    y_hat_unres = np.copy(y_hat_null)
    y_hat_unres[w1_obs_mask] = y_hat_w1
    y_hat_unres[w2_obs_mask] = y_hat_w2
    mask_overlap = w1_obs_mask & w2_obs_mask
    if np.any(mask_overlap):
        idx_overlap = np.where(mask_overlap)[0]
        idx_w1 = np.where(w1_obs_mask)[0]
        idx_w2 = np.where(w2_obs_mask)[0]
        pos1 = np.isin(idx_w1, idx_overlap)
        pos2 = np.isin(idx_w2, idx_overlap)
        y_hat_unres[mask_overlap] = 0.5 * (y_hat_w1[pos1] + y_hat_w2[pos2])

    resids_unres = y_eval - y_hat_unres
    resids_unres_c = resids_unres - np.mean(resids_unres)

    # 3. Block Pool and Slot Convolution
    if segments is None or len(segments) <= 1:
        # Standard contiguous array
        pool_null = np.lib.stride_tricks.sliding_window_view(resids_null_c, block_length)
        pool_unres = np.lib.stride_tricks.sliding_window_view(resids_unres_c, block_length)
        max_start = len(pool_null)

        n_blocks = int(math.ceil(N_obs / block_length))
        C_null = np.zeros((n_blocks, max_start), dtype=np.float64)
        C_unres = np.zeros((n_blocks, max_start), dtype=np.float64)

        for k in range(n_blocks):
            s_start = k * block_length
            s_end = min(N_obs, (k + 1) * block_length)
            w_slot = w_obs[s_start:s_end]
            L_w = len(w_slot)
            C_null[k, :] = pool_null[:, :L_w] @ w_slot
            C_unres[k, :] = pool_unres[:, :L_w] @ w_slot

        draws = rng.integers(0, max_start, size=(n_boot, n_blocks))
        d_boot_null = np.zeros(n_boot, dtype=np.float64)
        d_boot_unres = np.zeros(n_boot, dtype=np.float64)
        for k in range(n_blocks):
            d_boot_null += C_null[k, draws[:, k]]
            d_boot_unres += C_unres[k, draws[:, k]]
    else:
        # Segment-constrained block pool
        # residuals array for build_contiguous_mbb_block_pool must have NaNs on unobserved days
        resids_full_null = np.full(N_full, np.nan, dtype=np.float64)
        resids_full_null[obs_idx] = resids_null_c
        resids_full_unres = np.full(N_full, np.nan, dtype=np.float64)
        resids_full_unres[obs_idx] = resids_unres_c

        l_max = max(s_end - s_start + 1 for s_start, s_end in segments)
        b_eff = min(block_length, max(2, l_max))

        pool_null = build_contiguous_mbb_block_pool(resids_full_null, segments, b_eff)
        pool_unres = build_contiguous_mbb_block_pool(resids_full_unres, segments, b_eff)
        max_start = len(pool_null)

        # Build slots per segment
        slots = []
        curr_idx = 0
        for s_start, s_end in segments:
            L_seg = s_end - s_start + 1
            n_seg_blocks = int(math.ceil(L_seg / b_eff))
            for b_i in range(n_seg_blocks):
                w_start = curr_idx + b_i * b_eff
                w_end = min(curr_idx + L_seg, curr_idx + (b_i + 1) * b_eff)
                slots.append(w_obs[w_start:w_end])
            curr_idx += L_seg

        K = len(slots)
        C_null = np.zeros((K, max_start), dtype=np.float64)
        C_unres = np.zeros((K, max_start), dtype=np.float64)
        for k in range(K):
            w_slot = slots[k]
            L_w = len(w_slot)
            C_null[k, :] = pool_null[:, :L_w] @ w_slot
            C_unres[k, :] = pool_unres[:, :L_w] @ w_slot

        draws = rng.integers(0, max_start, size=(n_boot, K))
        d_boot_null = np.zeros(n_boot, dtype=np.float64)
        d_boot_unres = np.zeros(n_boot, dtype=np.float64)
        for k in range(K):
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

    # Empirical Monte Carlo p-value for H0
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
    denom = max(1.0, N_obs - eff_dep_len)
    kappa = math.sqrt(N_obs / denom)
    se_cal = se_boot * kappa
    ci_cal = (delta_obs - 1.96 * se_cal, delta_obs + 1.96 * se_cal)
    z_cal = abs(delta_obs) / max(1e-12, se_cal)
    p_cal = 2.0 * (1.0 - stats.norm.cdf(z_cal))

    # 5. Analytical Newey-West HAC
    se_hac = compute_hac_se_for_weight_vector(resids_unres_c, w_obs, bandwidth=hac_bw)
    ci_hac = (delta_obs - 1.96 * se_hac, delta_obs + 1.96 * se_hac)
    z_hac = abs(delta_obs) / max(1e-12, se_hac)
    p_hac = 2.0 * (1.0 - stats.norm.cdf(z_hac))

    # 6. Harmonic F-test diagnostic (tested on Model A vs Model B)
    f_stat = None
    f_pval = None
    if not proj["include_semiannual"]:
        # Fit Model B on the same data to check F-test detection
        t_vec = proj["obs_idx"] / 365.25
        X_B = np.column_stack([
            X_full_obs,
            np.sin(4.0 * np.pi * t_vec),
            np.cos(4.0 * np.pi * t_vec),
        ])
        beta_B = np.linalg.lstsq(X_B, y_eval, rcond=None)[0]
        res_B = y_eval - X_B @ beta_B
        ssr_A = np.sum(resids_null**2)
        ssr_B = np.sum(res_B**2)
        df1 = 2
        df2 = max(1, N_obs - X_B.shape[1])
        f_stat = float(((ssr_A - ssr_B) / df1) / (ssr_B / df2))
        f_pval = float(1.0 - stats.f.cdf(f_stat, df1, df2))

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
        "harmonic_f_stat": f_stat,
        "harmonic_f_pval": f_pval,
    }


def run_remediation_scenario(
    scenario_id: int,
    code: str,
    name: str,
    dgp_fn,
    true_delta: float,
    N: int = 1826,
    mask_w1: np.ndarray = None,
    mask_w2: np.ndarray = None,
    block_length: int = 79,
    n_mc: int = 2000,
    n_boot: int = 500,
    master_seed: int = 77712345,
    is_null: bool = True,
    include_semiannual: bool = False,
    use_interpolation_defect: bool = False,
    estimand_desc: str = "",
    dgp_desc: str = "",
) -> dict:
    """Execute a single remediation scenario with M independent Monte Carlo realizations."""
    print(f"\n[{scenario_id:02d}/19] {name}")
    print(f"      Estimand: {estimand_desc} | DGP: {dgp_desc}")
    t0 = time.perf_counter()
    rng = np.random.default_rng(master_seed + scenario_id * 1000)

    if mask_w1 is None:
        mask_w1 = np.arange(N) < 1095
    if mask_w2 is None:
        mask_w2 = np.arange(N) >= (N - 1096)

    # Pre-generate sample data from DGP to check missingness structure
    sample_y, sample_segs, sample_mask = dgp_fn(N, np.random.default_rng(0))

    if use_interpolation_defect:
        proj = compute_projection_weights(N, mask_w1, mask_w2, include_semiannual, None)
    else:
        proj = compute_projection_weights(N, mask_w1, mask_w2, include_semiannual, sample_mask)

    deltas = np.empty(n_mc, dtype=np.float64)
    se_boot_arr = np.empty(n_mc, dtype=np.float64)
    se_cal_arr = np.empty(n_mc, dtype=np.float64)
    se_unres_arr = np.empty(n_mc, dtype=np.float64)
    se_hac_arr = np.empty(n_mc, dtype=np.float64)
    kappas = np.empty(n_mc, dtype=np.float64)
    f_pvals = []

    cov_basic = 0
    cov_pctile = 0
    cov_cal = 0
    cov_hac = 0

    rejections_raw = 0
    rejections_cal = 0
    rejections_hac = 0
    inconclusive_cnt = 0

    for m in range(n_mc):
        y, segs, mask = dgp_fn(N, rng)
        res = evaluate_single_realization(
            y,
            proj,
            block_length=block_length,
            n_boot=n_boot,
            rng=rng,
            true_delta=true_delta,
            segments=segs,
            use_interpolation_defect=use_interpolation_defect,
        )

        deltas[m] = res["delta_obs"]
        se_boot_arr[m] = res["se_boot"]
        se_cal_arr[m] = res["se_cal"]
        se_unres_arr[m] = res["se_unres"]
        se_hac_arr[m] = res["se_hac"]
        kappas[m] = res["kappa"]

        if res["harmonic_f_pval"] is not None:
            f_pvals.append(res["harmonic_f_pval"])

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

        if not is_null and (res["ci_pctile"][0] <= 0.0 <= res["ci_pctile"][1]):
            inconclusive_cnt += 1

    t_elapsed = time.perf_counter() - t0

    mean_delta = float(np.mean(deltas))
    bias = mean_delta - true_delta
    emp_se = float(np.std(deltas, ddof=1))
    mcse_delta = emp_se / math.sqrt(n_mc)

    mean_se_boot = float(np.mean(se_boot_arr))
    mean_se_cal = float(np.mean(se_cal_arr))
    mean_se_unres = float(np.mean(se_unres_arr))
    mean_se_hac = float(np.mean(se_hac_arr))
    mean_kappa = float(np.mean(kappas))

    res_dict = {
        "scenario_id": scenario_id,
        "code": code,
        "name": name,
        "estimand_description": estimand_desc,
        "dgp_description": dgp_desc,
        "is_null": is_null,
        "true_estimand": true_delta,
        "sample_size_N": N,
        "effective_sample_size": len(proj["obs_idx"]),
        "block_length_b": block_length,
        "m_realizations": n_mc,
        "b_boot": n_boot,
        "mean_estimate": mean_delta,
        "bias": bias,
        "empirical_se": emp_se,
        "monte_carlo_se_estimate": mcse_delta,
        "mean_estimated_se": {
            "uncorrected_mbb": mean_se_boot,
            "unrestricted_mbb": mean_se_unres,
            "bartlett_kappa_mbb": mean_se_cal,
            "newey_west_hac": mean_se_hac,
        },
        "standard_error_bias_pct": {
            "uncorrected_mbb": round(((mean_se_boot - emp_se) / emp_se) * 100.0, 2),
            "unrestricted_mbb": round(((mean_se_unres - emp_se) / emp_se) * 100.0, 2),
            "bartlett_kappa_mbb": round(((mean_se_cal - emp_se) / emp_se) * 100.0, 2),
            "newey_west_hac": round(((mean_se_hac - emp_se) / emp_se) * 100.0, 2),
        },
        "mean_confidence_interval_width": {
            "uncorrected_basic": round(3.92 * mean_se_boot, 5),
            "unrestricted_percentile": round(3.92 * mean_se_unres, 5),
            "bartlett_kappa": round(3.92 * mean_se_cal, 5),
            "newey_west_hac": round(3.92 * mean_se_hac, 5),
        },
        "mean_kappa": mean_kappa,
        "coverage_95": {
            "uncorrected_basic": cov_basic / n_mc,
            "uncorrected_basic_wilson_ci": list(wilson_score_interval(cov_basic, n_mc)),
            "uncorrected_basic_mcse": math.sqrt((cov_basic / n_mc) * (1.0 - cov_basic / n_mc) / n_mc),
            "unrestricted_percentile": cov_pctile / n_mc,
            "unrestricted_percentile_wilson_ci": list(wilson_score_interval(cov_pctile, n_mc)),
            "unrestricted_percentile_mcse": math.sqrt((cov_pctile / n_mc) * (1.0 - cov_pctile / n_mc) / n_mc),
            "bartlett_kappa": cov_cal / n_mc,
            "bartlett_kappa_wilson_ci": list(wilson_score_interval(cov_cal, n_mc)),
            "bartlett_kappa_mcse": math.sqrt((cov_cal / n_mc) * (1.0 - cov_cal / n_mc) / n_mc),
            "newey_west_hac": cov_hac / n_mc,
            "newey_west_hac_wilson_ci": list(wilson_score_interval(cov_hac, n_mc)),
            "newey_west_hac_mcse": math.sqrt((cov_hac / n_mc) * (1.0 - cov_hac / n_mc) / n_mc),
        },
        "runtime_seconds": round(t_elapsed, 2),
    }

    if f_pvals:
        res_dict["harmonic_f_test_rejection_rate"] = float(np.mean(np.array(f_pvals) < 0.05))

    if is_null:
        res_dict["type_i_error"] = {
            "uncorrected_mbb": rejections_raw / n_mc,
            "uncorrected_wilson_ci": list(wilson_score_interval(rejections_raw, n_mc)),
            "uncorrected_mcse": math.sqrt((rejections_raw / n_mc) * (1.0 - rejections_raw / n_mc) / n_mc),
            "bartlett_kappa": rejections_cal / n_mc,
            "bartlett_kappa_wilson_ci": list(wilson_score_interval(rejections_cal, n_mc)),
            "bartlett_kappa_mcse": math.sqrt((rejections_cal / n_mc) * (1.0 - rejections_cal / n_mc) / n_mc),
            "newey_west_hac": rejections_hac / n_mc,
            "newey_west_hac_wilson_ci": list(wilson_score_interval(rejections_hac, n_mc)),
            "newey_west_hac_mcse": math.sqrt((rejections_hac / n_mc) * (1.0 - rejections_hac / n_mc) / n_mc),
        }
        res_dict["inconclusive_rate"] = 0.0
        print(f"      Type I Error (Raw / Cal / HAC): {rejections_raw/n_mc:.4f} / {rejections_cal/n_mc:.4f} / {rejections_hac/n_mc:.4f}")
        print(f"      95% Coverage (Basic / Unres / Cal / HAC): {cov_basic/n_mc:.4f} / {cov_pctile/n_mc:.4f} / {cov_cal/n_mc:.4f} / {cov_hac/n_mc:.4f}")
    else:
        res_dict["power"] = {
            "uncorrected_mbb": rejections_raw / n_mc,
            "uncorrected_wilson_ci": list(wilson_score_interval(rejections_raw, n_mc)),
            "uncorrected_mcse": math.sqrt((rejections_raw / n_mc) * (1.0 - rejections_raw / n_mc) / n_mc),
            "bartlett_kappa": rejections_cal / n_mc,
            "bartlett_kappa_wilson_ci": list(wilson_score_interval(rejections_cal, n_mc)),
            "bartlett_kappa_mcse": math.sqrt((rejections_cal / n_mc) * (1.0 - rejections_cal / n_mc) / n_mc),
            "newey_west_hac": rejections_hac / n_mc,
            "newey_west_hac_wilson_ci": list(wilson_score_interval(rejections_hac, n_mc)),
            "newey_west_hac_mcse": math.sqrt((rejections_hac / n_mc) * (1.0 - rejections_hac / n_mc) / n_mc),
        }
        res_dict["inconclusive_rate"] = inconclusive_cnt / n_mc
        print(f"      Power (Raw / Cal / HAC): {rejections_raw/n_mc:.4f} / {rejections_cal/n_mc:.4f} / {rejections_hac/n_mc:.4f}")
        print(f"      95% Coverage (Basic / Unres / Cal / HAC): {cov_basic/n_mc:.4f} / {cov_pctile/n_mc:.4f} / {cov_cal/n_mc:.4f} / {cov_hac/n_mc:.4f}")

    print(f"      Empirical SE: {emp_se:.5f} | Unres SE: {mean_se_unres:.5f} (Bias: {res_dict['standard_error_bias_pct']['unrestricted_mbb']:+.1f}%) | HAC SE: {mean_se_hac:.5f} | Elapsed: {t_elapsed:.1f}s")
    return res_dict


# ==============================================================================
# DATA GENERATING PROCESSES (DGPs)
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


def dgp_weak_ar(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.20
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None, None


def dgp_mod_ar(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.50
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None, None


def dgp_strong_ar(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.85
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(max(1e-4, 1 - phi**2)), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None, None


def dgp_neg_ar(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = -0.40
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None, None


def dgp_ar2(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    sigma = 0.35
    innov = rng.normal(0, sigma / math.sqrt(1.26), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    eps[1] = 0.5 * eps[0] + innov[1]
    for t in range(2, N):
        eps[t] = 0.5 * eps[t - 1] - 0.2 * eps[t - 2] + innov[t]
    return base + eps, None, None


def dgp_ma1(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    sigma = 0.35
    innov = rng.normal(0, sigma / math.sqrt(1.0 + 0.5**2), N + 1)
    eps = innov[1:] + 0.5 * innov[:-1]
    return base + eps, None, None


def dgp_seasonal_res(N: int, rng: np.random.Generator):
    base, t_years = make_base_signal(N, 0.10, 0.10)
    phi = 0.50
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    # Semiannual harmonic wave
    semiannual = 0.40 * np.sin(4.0 * np.pi * t_years) + 0.20 * np.cos(4.0 * np.pi * t_years)
    return base + semiannual + eps, None, None


def dgp_heteroskedastic(N: int, rng: np.random.Generator):
    base, t_years = make_base_signal(N, 0.10, 0.10)
    phi = 0.50
    sigma_base = 0.35 * (1.0 + 0.5 * np.sin(2.0 * np.pi * t_years / 5.0))
    eps = np.zeros(N)
    eps[0] = rng.normal(0, sigma_base[0] * math.sqrt(1 - phi**2))
    for t in range(1, N):
        innov = rng.normal(0, sigma_base[t] * math.sqrt(1 - phi**2))
        eps[t] = phi * eps[t - 1] + innov
    return base + eps, None, None


def dgp_missing_episodic(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.10, 0.10)
    phi = 0.50
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    y = base + eps

    # 4 realistic episodic sensor dropout gaps (each 23 days = 92 days ~ 5.0% missingness)
    gap_starts = [350, 750, 1150, 1550]
    gap_len = 23
    mask_obs = np.ones(N, dtype=bool)
    for gs in gap_starts:
        mask_obs[gs : gs + gap_len] = False

    y_masked = np.copy(y)
    y_masked[~mask_obs] = np.nan
    segs = identify_contiguous_segments(y_masked)
    return y_masked, segs, mask_obs


def dgp_missing_nonrandom(N: int, rng: np.random.Generator):
    """
    Non-random missingness: sensor dropout concentrated in summer monsoon (June-August).
    In each year, days 150 to 240 experience 3 cloud events of 7-8 days each (~6% total missingness),
    while the dry season (290+ days) remains contiguous.
    """
    base, t_years = make_base_signal(N, 0.10, 0.10)
    phi = 0.50
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    y = base + eps

    mask_obs = np.ones(N, dtype=bool)
    n_years = int(math.ceil(N / 365.25))
    for yr in range(n_years):
        m_start = int(yr * 365.25 + 150)
        if m_start + 80 < N:
            mask_obs[m_start + 10 : m_start + 17] = False  # 7 days
            mask_obs[m_start + 40 : m_start + 48] = False  # 8 days
            mask_obs[m_start + 70 : m_start + 77] = False  # 7 days

    y_masked = np.copy(y)
    y_masked[~mask_obs] = np.nan
    segs = identify_contiguous_segments(y_masked)
    return y_masked, segs, mask_obs


def dgp_pos_effect(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.05, 0.35, knot_t=2.0)
    phi = 0.65
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None, None


def dgp_neg_effect(N: int, rng: np.random.Generator):
    base, _ = make_base_signal(N, 0.35, 0.05, knot_t=2.0)
    phi = 0.65
    sigma = 0.35
    innov = rng.normal(0, sigma * math.sqrt(1 - phi**2), N)
    eps = np.zeros(N)
    eps[0] = innov[0]
    for t in range(1, N):
        eps[t] = phi * eps[t - 1] + innov[t]
    return base + eps, None, None


# ==============================================================================
# MAIN BENCHMARK RUNNER
# ==============================================================================

def main():
    print("=" * 80)
    print("OCEANX V2 — REMEDIATED STATISTICAL VALIDATION BENCHMARK (19 SCENARIOS)")
    print("=" * 80)
    print("Executing comprehensive Monte Carlo validation with M=2,000, B=500...")
    print("Investigating Seasonal Residuals, Missing Data Topology, Unrestricted MBB, and HAC.")

    suite_start = time.perf_counter()
    M = 2000
    B = 500
    N_std = 1826
    seed_master = 77712345

    results = {
        "metadata": {
            "validation_suite": "Remediated Statistical Validation Benchmark",
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "scenarios_evaluated": 19,
            "realizations_per_scenario": M,
            "bootstrap_replicates_per_realization": B,
            "total_realizations": 19 * M,
            "total_bootstrap_draws": 19 * M * B,
            "master_seed": seed_master,
            "governance": "REMEDIATED BENCHMARK (Zero tuning on holdout; Model-Selection and Missingness Fixed)",
            "methods_evaluated": [
                "Uncorrected MBB (Basic and Percentile)",
                "Unrestricted MBB (Percentile)",
                "Bartlett kappa-adjusted MBB (Heuristic baseline)",
                "Analytical Newey-West HAC (Contrast-weight covariance)",
            ],
        },
        "scenarios": {},
    }

    m1_std = np.arange(N_std) < 1095
    m2_std = np.arange(N_std) >= (N_std - 1096)

    # 1. Weak AR(1)
    results["scenarios"]["scen_01_weak_ar"] = run_remediation_scenario(
        1, "SC01_WEAK_AR", "Weak AR(1) Dependence (phi=0.20)",
        dgp_weak_ar, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="AR(1) phi=0.20, sigma=0.35, N=1826, b=79"
    )

    # 2. Moderate AR(1)
    results["scenarios"]["scen_02_mod_ar"] = run_remediation_scenario(
        2, "SC02_MOD_AR", "Moderate AR(1) Dependence (phi=0.50)",
        dgp_mod_ar, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="AR(1) phi=0.50, sigma=0.35, N=1826, b=79"
    )

    # 3. Strong AR(1)
    results["scenarios"]["scen_03_strong_ar"] = run_remediation_scenario(
        3, "SC03_STRONG_AR", "Strong AR(1) Dependence (phi=0.85, Evaluates kappa singularity)",
        dgp_strong_ar, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="AR(1) phi=0.85, sigma=0.35, N=1826, b=79"
    )

    # 4. Negative AR(1)
    results["scenarios"]["scen_04_neg_ar"] = run_remediation_scenario(
        4, "SC04_NEG_AR", "Negative AR(1) Dependence (phi=-0.40)",
        dgp_neg_ar, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="AR(1) phi=-0.40, sigma=0.35, N=1826, b=79"
    )

    # 5. AR(2)
    results["scenarios"]["scen_05_ar2"] = run_remediation_scenario(
        5, "SC05_AR2", "AR(2) Dependence (phi1=0.5, phi2=-0.2)",
        dgp_ar2, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="AR(2) phi1=0.5, phi2=-0.2, sigma=0.35, N=1826, b=79"
    )

    # 6. MA(1)
    results["scenarios"]["scen_06_ma1"] = run_remediation_scenario(
        6, "SC06_MA1", "Moving-Average MA(1) Dependence (theta=0.5)",
        dgp_ma1, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="MA(1) theta=0.5, sigma=0.35, N=1826, b=79"
    )

    # 7. Seasonal Residuals — Model A (Misspecified: annual only)
    results["scenarios"]["scen_07a_seasonal_model_a"] = run_remediation_scenario(
        7, "SC07A_SEASONAL_MODEL_A", "Seasonal Residual Failure: Model A (Annual Only, Misspecified)",
        dgp_seasonal_res, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        include_semiannual=False,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="Semiannual signal 0.4*sin(4pi t) + 0.2*cos(4pi t) omitted from Xbeta"
    )

    # 8. Seasonal Residuals — Model B (Remediated: annual + semiannual)
    results["scenarios"]["scen_07b_seasonal_model_b"] = run_remediation_scenario(
        8, "SC07B_SEASONAL_MODEL_B", "Seasonal Residual Remediated: Model B (Annual + Semiannual via F-Test)",
        dgp_seasonal_res, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        include_semiannual=True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="Semiannual signal properly included in Xbeta conditional mean"
    )

    # 9. Conditional Heteroskedasticity
    results["scenarios"]["scen_08_hetero"] = run_remediation_scenario(
        9, "SC08_HETERO", "Conditional Heteroskedasticity (Time-Varying Volatility)",
        dgp_heteroskedastic, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="sigma_t = sigma_0*(1 + 0.5*sin(2pi t/5)), phi=0.5, N=1826, b=79"
    )

    # 10. Missing Observations — Episodic (Segment-Constrained MBB)
    results["scenarios"]["scen_09a_missing_episodic"] = run_remediation_scenario(
        10, "SC09A_MISS_EPISODIC", "Missing Observations: Episodic Gaps (Segment-Constrained MBB, No Interpolation)",
        dgp_missing_episodic, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        use_interpolation_defect=False,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="4 sensor dropouts of 23 days (5% missing); blocks drawn strictly within segments"
    )

    # 11. Missing Observations — Non-Random Seasonal Cloud Dropout
    results["scenarios"]["scen_09b_missing_nonrandom"] = run_remediation_scenario(
        11, "SC09B_MISS_NONRANDOM", "Missing Observations: Non-Random Summer Monsoon Dropout (Segment-Constrained)",
        dgp_missing_nonrandom, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        use_interpolation_defect=False,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="Monsoon cloud-cover missingness P(cloud) ~ 0.02 - 0.12; multi-day cloud gaps"
    )

    # 12. Missing Observations — Historical Linear Interpolation Defect
    results["scenarios"]["scen_09c_missing_interpolated"] = run_remediation_scenario(
        12, "SC09C_MISS_INTERP_DEFECT", "Missing Observations: Historical Linear Interpolation Defect (Demonstrates Inflation)",
        dgp_missing_episodic, 0.0, N_std, m1_std, m2_std, 79, M, B, seed_master, True,
        use_interpolation_defect=True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="4 sensor dropouts linearly interpolated (wipes out high-frequency noise & inflates Type I)"
    )

    # 13. Sample Length Variation: Short (N=1095, 3 years)
    N_1095 = 1095
    m1_1095 = np.arange(N_1095) < 730
    m2_1095 = np.arange(N_1095) >= (N_1095 - 730)
    results["scenarios"]["scen_10_short_sample"] = run_remediation_scenario(
        13, "SC10_SHORT_SAMPLE", "Sample Length Variation: Short Series (N=1095, ~3.0 yr)",
        dgp_mod_ar, 0.0, N_1095, m1_1095, m2_1095, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="AR(1) phi=0.50, sigma=0.35, N=1095, b=79"
    )

    # 14. Sample Length Variation: Extended (N=2500, ~6.85 years)
    N_2500 = 2500
    m1_2500 = np.arange(N_2500) < 1461
    m2_2500 = np.arange(N_2500) >= (N_2500 - 1461)
    results["scenarios"]["scen_11_extended_sample"] = run_remediation_scenario(
        14, "SC11_EXTENDED_SAMPLE", "Sample Length Variation: Extended Series (N=2500, ~6.85 yr)",
        dgp_mod_ar, 0.0, N_2500, m1_2500, m2_2500, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="AR(1) phi=0.50, sigma=0.35, N=2500, b=79"
    )

    # 15. Block Length Variation: Small (b=30 days)
    results["scenarios"]["scen_12_small_block"] = run_remediation_scenario(
        15, "SC12_SMALL_BLOCK", "Block Length Sensitivity: Small Block (b=30 days)",
        dgp_mod_ar, 0.0, N_std, m1_std, m2_std, 30, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="AR(1) phi=0.50, sigma=0.35, N=1826, b=30"
    )

    # 16. Block Length Variation: Large (b=120 days)
    results["scenarios"]["scen_13_large_block"] = run_remediation_scenario(
        16, "SC13_LARGE_BLOCK", "Block Length Sensitivity: Large Block (b=120 days)",
        dgp_mod_ar, 0.0, N_std, m1_std, m2_std, 120, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="AR(1) phi=0.50, sigma=0.35, N=1826, b=120"
    )

    # 17. Window Topology: Disjoint Windows (365-day gap)
    m1_dis = np.arange(N_std) < 730
    m2_dis = np.arange(N_std) >= 1095
    results["scenarios"]["scen_14_disjoint_windows"] = run_remediation_scenario(
        17, "SC14_DISJOINT_WINDOWS", "Window Topology: Disjoint Windows (365-day Separation Gap)",
        dgp_mod_ar, 0.0, N_std, m1_dis, m2_dis, 79, M, B, seed_master, True,
        estimand_desc="Null Trend Acceleration Delta = 0.000",
        dgp_desc="W1=[0..729], W2=[1095..1825], AR(1) phi=0.50, N=1826, b=79"
    )

    # 18. Positive Effect Alternative (Delta = +0.224226)
    delta_pos = 0.224226
    results["scenarios"]["scen_15_pos_effect"] = run_remediation_scenario(
        18, "SC15_POS_EFFECT", "Positive Trend Acceleration (Delta_pop = +0.22423)",
        dgp_pos_effect, delta_pos, N_std, m1_std, m2_std, 79, M, B, seed_master, False,
        estimand_desc="Positive Acceleration Delta_pop = +0.22423",
        dgp_desc="Regime shift at knot t=2.0 (beta1=0.05, beta2=0.35), AR(1) phi=0.65"
    )

    # 19. Negative Effect Alternative (Delta = -0.224226)
    delta_neg = -0.224226
    results["scenarios"]["scen_16_neg_effect"] = run_remediation_scenario(
        19, "SC16_NEG_EFFECT", "Negative Trend Deceleration (Delta_pop = -0.22423)",
        dgp_neg_effect, delta_neg, N_std, m1_std, m2_std, 79, M, B, seed_master, False,
        estimand_desc="Negative Deceleration Delta_pop = -0.22423",
        dgp_desc="Regime shift at knot t=2.0 (beta1=0.35, beta2=0.05), AR(1) phi=0.65"
    )

    suite_elapsed = time.perf_counter() - suite_start
    results["metadata"]["total_runtime_seconds"] = round(suite_elapsed, 2)
    print("\n" + "=" * 80)
    print(f"REMEDIATED VALIDATION COMPLETE IN {suite_elapsed:.2f}s ({suite_elapsed/60.0:.2f} min)")
    print("=" * 80)

    out_path = REPO_ROOT / "docs" / "remediation" / "REMEDIATED_STATISTICAL_VALIDATION_RESULTS.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"Results successfully saved to: {out_path}")


if __name__ == "__main__":
    main()
