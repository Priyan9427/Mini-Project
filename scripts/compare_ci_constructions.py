#!/usr/bin/env python3
"""
OceanX V2 — Rigorous Comparison of Confidence Interval Constructions for MBB.

Compares 5 confidence interval constructions across M = 1,000 independent datasets (B = 500):
1. Normal: Delta_hat +- 1.64485 * SE_boot
2. Student-t (OLS df): Delta_hat +- t(0.95, df_OLS) * SE_boot (df_OLS = N_obs - 4)
3. Student-t (Block df): Delta_hat +- t(0.95, K - 1) * SE_boot (df_block = K - 1 = 23)
4. Empirical Bootstrap Percentile: [q*_0.05, q*_0.95] of resampled Delta*
5. Empirical Bootstrap Basic (Pivotal): [2*Delta_hat - q*_0.95, 2*Delta_hat - q*_0.05]

Evaluates:
- Empirical SE
- Mean Estimated SE
- Bias (%)
- 90% CI Coverage and 95% Wilson Score Intervals for each construction
- Average CI width

Saves raw metrics to scratch/ci_construction_comparison_results.json.
"""

import json
import logging
from pathlib import Path
import time
from typing import Dict, Tuple
import numpy as np
import scipy.stats as stats

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("oceanx.ci_comparison")


def wilson_interval(k: int, n: int, conf: float = 0.95) -> Tuple[float, float]:
    z = stats.norm.ppf(1.0 - (1.0 - conf) / 2.0)
    p = float(k) / float(n)
    d = 1.0 + (z**2) / n
    center = (p + (z**2) / (2.0 * n)) / d
    margin = (z / d) * np.sqrt((p * (1.0 - p) / n) + ((z**2) / (4.0 * n**2)))
    return (float(max(0.0, center - margin)), float(min(1.0, center + margin)))


def run_ci_comparison():
    logger.info("Starting Monte Carlo evaluation of 5 CI constructions (M=1,000, B=500)...")
    
    n_days = 1826
    t_d = np.arange(n_days, dtype=np.float64) / 365.25
    omega = 2.0 * np.pi

    A_sig = 3.5
    beta_true = 0.025
    signal = 15.0 + beta_true * t_d + A_sig * np.cos(omega * t_d)

    X_d = np.column_stack([np.ones_like(t_d), t_d, np.cos(omega * t_d), np.sin(omega * t_d)])
    P_d = np.linalg.solve(X_d.T @ X_d, X_d.T)
    w_0 = P_d[1, :]

    # Weekly W-MON operator
    bins_w = np.arange(n_days) // 7
    n_weeks = int(bins_w.max() + 1)
    A_w = np.zeros((n_weeks, n_days), dtype=np.float64)
    for b in range(n_weeks):
        m = (bins_w == b)
        A_w[b, m] = 1.0 / np.sum(m)
    t_w = A_w @ t_d
    X_w = np.column_stack([np.ones_like(t_w), t_w, np.cos(omega * t_w), np.sin(omega * t_w)])
    P_w = np.linalg.solve(X_w.T @ X_w, X_w.T)
    w_w = P_w[1, :] @ A_w
    d_w = w_w - w_0
    delta_true_w = float(d_w @ signal)

    # Monthly MS operator (calendar month)
    import pandas as pd
    dates = pd.date_range("2021-01-01", periods=n_days, freq="D")
    month_period = dates.to_period("M")
    unique_months = month_period.unique()
    n_months = len(unique_months)
    A_m = np.zeros((n_months, n_days), dtype=np.float64)
    for idx_m, m_val in enumerate(unique_months):
        m_mask = np.asarray(month_period == m_val)
        A_m[idx_m, m_mask] = 1.0 / np.sum(m_mask)
    t_m = A_m @ t_d
    X_m = np.column_stack([np.ones_like(t_m), t_m, np.cos(omega * t_m), np.sin(omega * t_m)])
    P_m = np.linalg.solve(X_m.T @ X_m, X_m.T)
    w_m = P_m[1, :] @ A_m
    d_m = w_m - w_0
    delta_true_m = float(d_m @ signal)

    b_len = 79
    K_blocks = int(np.ceil(n_days / b_len))
    n_blocks = n_days - b_len + 1
    df_block = K_blocks - 1  # 23

    M_sim = 1000
    B_boot = 500

    z_crit = float(stats.norm.ppf(0.95))
    t_block_crit = float(stats.t.ppf(0.95, df=df_block))

    test_scenarios = [
        {"id": "CI_S01_Weekly", "cadence": "weekly", "phi": 0.5, "sigma": 0.3, "df_ols": n_weeks - 4, "d_op": d_w, "A_op": A_w, "P_alt": P_w, "delta_true": delta_true_w},
        {"id": "CI_S02_Monthly", "cadence": "monthly", "phi": 0.5, "sigma": 0.3, "df_ols": n_months - 4, "d_op": d_m, "A_op": A_m, "P_alt": P_m, "delta_true": delta_true_m},
        {"id": "CI_S04_ModAR", "cadence": "weekly", "phi": 0.5, "sigma": 0.3, "df_ols": n_weeks - 4, "d_op": d_w, "A_op": A_w, "P_alt": P_w, "delta_true": delta_true_w},
        {"id": "CI_S05_StrongAR", "cadence": "weekly", "phi": 0.9, "sigma": 0.3, "df_ols": n_weeks - 4, "d_op": d_w, "A_op": A_w, "P_alt": P_w, "delta_true": delta_true_w},
    ]

    all_results = {}

    for sc in test_scenarios:
        sc_id = sc["id"]
        phi = sc["phi"]
        sigma = sc["sigma"]
        df_ols = sc["df_ols"]
        d_op = sc["d_op"]
        A_op = sc["A_op"]
        P_alt = sc["P_alt"]
        delta_true = sc["delta_true"]

        t_ols_crit = float(stats.t.ppf(0.95, df=df_ols))

        rng = np.random.default_rng(20261121 + hash(sc_id) % 1000000)

        realized_deltas = np.zeros(M_sim)
        boot_ses = np.zeros(M_sim)

        cov_normal = 0
        cov_t_ols = 0
        cov_t_block = 0
        cov_percentile = 0
        cov_basic = 0

        width_normal = np.zeros(M_sim)
        width_t_ols = np.zeros(M_sim)
        width_t_block = np.zeros(M_sim)
        width_percentile = np.zeros(M_sim)
        width_basic = np.zeros(M_sim)

        t0 = time.perf_counter()

        for m in range(M_sim):
            # Generate AR(1) noise
            eta = rng.normal(0.0, sigma, size=n_days)
            e_noise = np.zeros(n_days)
            e_curr = rng.normal(0.0, sigma) / np.sqrt(1.0 - phi**2) if phi > 0 else rng.normal(0.0, sigma)
            for t_idx in range(n_days):
                e_curr = phi * e_curr + np.sqrt(1.0 - phi**2) * eta[t_idx] if phi > 0 else eta[t_idx]
                e_noise[t_idx] = e_curr

            y_daily = signal + e_noise
            y_alt = A_op @ y_daily

            beta_0_hat = float(w_0 @ y_daily)
            beta_alt_hat = float(P_alt[1, :] @ y_alt)
            delta_hat = beta_alt_hat - beta_0_hat
            realized_deltas[m] = delta_hat

            e_hat = y_daily - X_d @ (P_d @ y_daily)
            blocks_e = np.lib.stride_tricks.sliding_window_view(e_hat, b_len)
            rand_idx = rng.integers(0, n_blocks, size=(B_boot, K_blocks))
            e_star = blocks_e[rand_idx].reshape(B_boot, K_blocks * b_len)[:, :n_days]
            
            # Resampled trend differences
            diffs = e_star @ d_op
            # Center resampled differences on delta_hat for bootstrap distribution of Delta*
            boot_diff_estimates = delta_hat + diffs
            
            se_boot = float(np.std(diffs, ddof=1))
            boot_ses[m] = se_boot

            # 1. Normal CI
            low_norm = delta_hat - z_crit * se_boot
            high_norm = delta_hat + z_crit * se_boot
            width_normal[m] = high_norm - low_norm
            if low_norm <= delta_true <= high_norm:
                cov_normal += 1

            # 2. Student-t (OLS df) CI
            low_t_ols = delta_hat - t_ols_crit * se_boot
            high_t_ols = delta_hat + t_ols_crit * se_boot
            width_t_ols[m] = high_t_ols - low_t_ols
            if low_t_ols <= delta_true <= high_t_ols:
                cov_t_ols += 1

            # 3. Student-t (Block df = K-1 = 23) CI
            low_t_block = delta_hat - t_block_crit * se_boot
            high_t_block = delta_hat + t_block_crit * se_boot
            width_t_block[m] = high_t_block - low_t_block
            if low_t_block <= delta_true <= high_t_block:
                cov_t_block += 1

            # 4. Empirical Bootstrap Percentile CI: [q*_0.05, q*_0.95]
            q_05 = float(np.percentile(boot_diff_estimates, 5.0))
            q_95 = float(np.percentile(boot_diff_estimates, 95.0))
            width_percentile[m] = q_95 - q_05
            if q_05 <= delta_true <= q_95:
                cov_percentile += 1

            # 5. Empirical Bootstrap Basic (Pivotal) CI: [2*Delta_hat - q*_95, 2*Delta_hat - q*_05]
            low_basic = 2.0 * delta_hat - q_95
            high_basic = 2.0 * delta_hat - q_05
            width_basic[m] = high_basic - low_basic
            if low_basic <= delta_true <= high_basic:
                cov_basic += 1

        elapsed = time.perf_counter() - t0
        se_emp = float(np.std(realized_deltas, ddof=1))
        se_boot_mean = float(np.mean(boot_ses))
        bias_pct = ((se_boot_mean - se_emp) / se_emp) * 100.0

        p_norm = cov_normal / M_sim
        p_t_ols = cov_t_ols / M_sim
        p_t_block = cov_t_block / M_sim
        p_perc = cov_percentile / M_sim
        p_basic = cov_basic / M_sim

        w_norm_ci = wilson_interval(cov_normal, M_sim)
        w_t_ols_ci = wilson_interval(cov_t_ols, M_sim)
        w_t_block_ci = wilson_interval(cov_t_block, M_sim)
        w_perc_ci = wilson_interval(cov_percentile, M_sim)
        w_basic_ci = wilson_interval(cov_basic, M_sim)

        logger.info(
            f"[{sc_id}] (Elapsed: {elapsed:.2f}s)\n"
            f"   Empirical SE: {se_emp:.6f}, Boot SE: {se_boot_mean:.6f} (Bias: {bias_pct:+.2f}%)\n"
            f"   1. Normal:       {p_norm*100:.1f}% [Wilson: {w_norm_ci[0]*100:.1f}%, {w_norm_ci[1]*100:.1f}%], Mean Width: {np.mean(width_normal):.6f}\n"
            f"   2. Student-t(OLS df={df_ols}): {p_t_ols*100:.1f}% [Wilson: {w_t_ols_ci[0]*100:.1f}%, {w_t_ols_ci[1]*100:.1f}%], Mean Width: {np.mean(width_t_ols):.6f}\n"
            f"   3. Student-t(Block df=23): {p_t_block*100:.1f}% [Wilson: {w_t_block_ci[0]*100:.1f}%, {w_t_block_ci[1]*100:.1f}%], Mean Width: {np.mean(width_t_block):.6f}\n"
            f"   4. Percentile:   {p_perc*100:.1f}% [Wilson: {w_perc_ci[0]*100:.1f}%, {w_perc_ci[1]*100:.1f}%], Mean Width: {np.mean(width_percentile):.6f}\n"
            f"   5. Basic Pivotal:{p_basic*100:.1f}% [Wilson: {w_basic_ci[0]*100:.1f}%, {w_basic_ci[1]*100:.1f}%], Mean Width: {np.mean(width_basic):.6f}"
        )

        all_results[sc_id] = {
            "scenario_id": sc_id,
            "se_empirical": se_emp,
            "se_boot_mean": se_boot_mean,
            "bias_pct": bias_pct,
            "constructions": {
                "normal": {"coverage_pct": p_norm * 100.0, "wilson_95_ci": [w_norm_ci[0] * 100.0, w_norm_ci[1] * 100.0], "mean_width": float(np.mean(width_normal))},
                "student_t_ols": {"df": df_ols, "coverage_pct": p_t_ols * 100.0, "wilson_95_ci": [w_t_ols_ci[0] * 100.0, w_t_ols_ci[1] * 100.0], "mean_width": float(np.mean(width_t_ols))},
                "student_t_block": {"df": df_block, "coverage_pct": p_t_block * 100.0, "wilson_95_ci": [w_t_block_ci[0] * 100.0, w_t_block_ci[1] * 100.0], "mean_width": float(np.mean(width_t_block))},
                "bootstrap_percentile": {"coverage_pct": p_perc * 100.0, "wilson_95_ci": [w_perc_ci[0] * 100.0, w_perc_ci[1] * 100.0], "mean_width": float(np.mean(width_percentile))},
                "bootstrap_basic_pivotal": {"coverage_pct": p_basic * 100.0, "wilson_95_ci": [w_basic_ci[0] * 100.0, w_basic_ci[1] * 100.0], "mean_width": float(np.mean(width_basic))},
            },
            "runtime_seconds": elapsed,
        }

    out_file = Path("scratch/ci_construction_comparison_results.json")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w") as f:
        json.dump(all_results, f, indent=2)

    logger.info(f"Results saved to {out_file}")


if __name__ == "__main__":
    run_ci_comparison()
