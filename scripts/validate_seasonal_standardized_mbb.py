#!/usr/bin/env python3
"""
OceanX V2 — Independent Scientific Validation of Seasonally Standardized MBB.

Tests Seasonally Standardized Moving Block Bootstrap (SS-MBB) across 11 diverse profiles:
- Multiple amplitudes (mild, standard, extreme 64x variance ratio).
- Phase shifts (winter peak, spring peak).
- Higher harmonics (semi-annual bimodal cycle).
- Asymmetric non-smooth step functions (abrupt winter/summer regime switch).
- Multiple autocorrelation regimes (phi = 0.0, 0.5, 0.85).
- Multiple block lengths (b = 30, 79, 150 days).
- Missing data (15% random gaps).

For each profile, compares:
1. Standard MBB (unstandardized).
2. Seasonally Standardized MBB (SS-MBB with harmonic variance model).

Outputs empirical SE, estimated bootstrap SE, relative bias (%), 90% CI coverage
(Normal and Student-t), Wilson 95% confidence intervals, and numerical stability diagnostics.
Results are saved to scratch/seasonal_standardized_mbb_validation.json.
"""

import json
import logging
from pathlib import Path
import time
from typing import Any, Dict, List, Tuple
import numpy as np
import scipy.stats as stats

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("oceanx.validation.seasonal_mbb")


def compute_wilson_score_interval(successes: int, trials: int, confidence: float = 0.95) -> Tuple[float, float]:
    """Compute Wilson score confidence interval for binomial proportion."""
    if trials == 0:
        return (0.0, 0.0)
    alpha = 1.0 - confidence
    z = float(stats.norm.ppf(1.0 - alpha / 2.0))
    p = float(successes) / float(trials)
    denom = 1.0 + (z**2) / trials
    center = (p + (z**2) / (2.0 * trials)) / denom
    spread = (z * np.sqrt((p * (1.0 - p) + (z**2) / (4.0 * trials)) / trials)) / denom
    return (float(max(0.0, center - spread)), float(min(1.0, center + spread)))


def run_validation():
    logger.info("Starting Independent Scientific Validation of Seasonally Standardized MBB...")
    
    n_days = 1826  # 5 years
    t_d = np.arange(n_days, dtype=np.float64) / 365.25
    omega = 2.0 * np.pi

    # Baseline sinusoidal signal (A = 3.5 °C, beta = 0.025 °C/yr)
    A_sig = 3.5
    beta_true = 0.025
    signal = 15.0 + beta_true * t_d + A_sig * np.cos(omega * t_d)

    # Daily OLS operators
    X_d = np.column_stack([np.ones_like(t_d), t_d, np.cos(omega * t_d), np.sin(omega * t_d)])
    P_d = np.linalg.solve(X_d.T @ X_d, X_d.T)
    w_0 = P_d[1, :]

    # Weekly W-MON aggregation operator
    bins_w = np.arange(n_days) // 7
    n_weeks = int(bins_w.max() + 1)
    A_w = np.zeros((n_weeks, n_days), dtype=np.float64)
    for b in range(n_weeks):
        mask = (bins_w == b)
        A_w[b, mask] = 1.0 / np.sum(mask)

    t_w = A_w @ t_d
    X_w = np.column_stack([np.ones_like(t_w), t_w, np.cos(omega * t_w), np.sin(omega * t_w)])
    P_w = np.linalg.solve(X_w.T @ X_w, X_w.T)
    w_w = P_w[1, :] @ A_w
    d_op = w_w - w_0

    delta_true = float(d_op @ signal)
    logger.info(f"Known True Estimand delta_true (Weekly): {delta_true:.8f} °C/yr")

    profiles = [
        {
            "id": "P01_baseline_sinusoid",
            "name": "Standard Sinusoid [0.20, 0.60]",
            "var_fn": lambda t: 0.40 + 0.20 * np.cos(omega * t),
            "phi": 0.5,
            "b_len": 79,
            "missing_pct": 0.0,
            "n_harmonics": 1,
        },
        {
            "id": "P02_phase_shift_90",
            "name": "Phase-Shifted Sinusoid (Peak in Spring)",
            "var_fn": lambda t: 0.40 + 0.20 * np.cos(omega * t + np.pi / 2.0),
            "phi": 0.5,
            "b_len": 79,
            "missing_pct": 0.0,
            "n_harmonics": 1,
        },
        {
            "id": "P03_high_amplitude",
            "name": "Extreme Amplitude [0.10, 0.80] (64x Var Ratio)",
            "var_fn": lambda t: 0.45 + 0.35 * np.cos(omega * t),
            "phi": 0.5,
            "b_len": 79,
            "missing_pct": 0.0,
            "n_harmonics": 1,
        },
        {
            "id": "P04_low_amplitude",
            "name": "Mild Heteroscedasticity [0.27, 0.43]",
            "var_fn": lambda t: 0.35 + 0.08 * np.cos(omega * t),
            "phi": 0.5,
            "b_len": 79,
            "missing_pct": 0.0,
            "n_harmonics": 1,
        },
        {
            "id": "P05_bimodal_semi_annual",
            "name": "Semi-Annual Bimodal Peak (4*pi*t)",
            "var_fn": lambda t: 0.40 + 0.15 * np.cos(2.0 * omega * t),
            "phi": 0.5,
            "b_len": 79,
            "missing_pct": 0.0,
            "n_harmonics": 2,  # Uses 2 harmonics in variance model
        },
        {
            "id": "P06_asymmetric_step",
            "name": "Asymmetric Step Function (Sharp Winter Peak)",
            "var_fn": lambda t: np.where((t % 1.0 < 0.25) | (t % 1.0 > 0.85), 0.60, 0.20),
            "phi": 0.5,
            "b_len": 79,
            "missing_pct": 0.0,
            "n_harmonics": 1,  # Misspecified Fourier model against step function
        },
        {
            "id": "P07_white_noise",
            "name": "White Noise Errors (phi = 0.0)",
            "var_fn": lambda t: 0.40 + 0.20 * np.cos(omega * t),
            "phi": 0.0,
            "b_len": 79,
            "missing_pct": 0.0,
            "n_harmonics": 1,
        },
        {
            "id": "P08_strong_autocorrelation",
            "name": "Strong Autocorrelation (phi = 0.85)",
            "var_fn": lambda t: 0.40 + 0.20 * np.cos(omega * t),
            "phi": 0.85,
            "b_len": 79,
            "missing_pct": 0.0,
            "n_harmonics": 1,
        },
        {
            "id": "P09_short_block",
            "name": "Short Block Length (b = 30 days)",
            "var_fn": lambda t: 0.40 + 0.20 * np.cos(omega * t),
            "phi": 0.5,
            "b_len": 30,
            "missing_pct": 0.0,
            "n_harmonics": 1,
        },
        {
            "id": "P10_long_block",
            "name": "Long Block Length (b = 150 days)",
            "var_fn": lambda t: 0.40 + 0.20 * np.cos(omega * t),
            "phi": 0.5,
            "b_len": 150,
            "missing_pct": 0.0,
            "n_harmonics": 1,
        },
        {
            "id": "P11_clustered_missing_15pct",
            "name": "15% Clustered Monsoon Missing Gaps",
            "var_fn": lambda t: 0.40 + 0.20 * np.cos(omega * t),
            "phi": 0.5,
            "b_len": 79,
            "missing_pct": 0.15,
            "n_harmonics": 1,
        },
        {
            "id": "P12_fragmented_missing_15pct",
            "name": "15% Fragmented Bernoulli Gaps (Clause 7 Failure)",
            "var_fn": lambda t: 0.40 + 0.20 * np.cos(omega * t),
            "phi": 0.5,
            "b_len": 79,
            "missing_pct": -0.15,  # negative flag to indicate pure Bernoulli fragmentation
            "n_harmonics": 1,
        },
    ]

    M_sim = 500
    B_boot = 300
    z_90 = float(stats.norm.ppf(0.95))

    results = {}

    for prof in profiles:
        prof_id = prof["id"]
        prof_name = prof["name"]
        var_fn = prof["var_fn"]
        phi = prof["phi"]
        b_len = prof["b_len"]
        missing_pct = prof["missing_pct"]
        n_harmonics = prof["n_harmonics"]

        K_blocks = int(np.ceil(n_days / b_len))
        n_blocks = n_days - b_len + 1
        df_t = max(5, K_blocks - 1)
        t_crit_90 = float(stats.t.ppf(0.95, df=df_t))

        rng = np.random.default_rng(20261121 + hash(prof_id) % 1000000)
        sigma_profile = var_fn(t_d)

        # Preallocate simulation metrics for both methods
        realized_deltas = np.zeros(M_sim)
        
        # Method 1: Standard MBB (unstandardized)
        se_std_mbb = np.zeros(M_sim)
        cover_std_norm = 0
        cover_std_t = 0

        # Method 2: Seasonally Standardized MBB (SS-MBB)
        se_ss_mbb = np.zeros(M_sim)
        cover_ss_norm = 0
        cover_ss_t = 0

        # Diagnostics for SS-MBB
        min_fitted_var = []
        clip_count = 0

        t0 = time.perf_counter()

        for m in range(M_sim):
            # Generate AR(1) seasonal heteroscedastic noise
            eta = rng.normal(0.0, 1.0, size=n_days)
            e_noise = np.zeros(n_days)
            e_curr = rng.normal(0.0, 1.0) / np.sqrt(1.0 - phi**2) if phi > 0 else rng.normal(0.0, 1.0)
            for t_idx in range(n_days):
                e_curr = phi * e_curr + np.sqrt(1.0 - phi**2) * eta[t_idx] if phi > 0 else eta[t_idx]
                e_noise[t_idx] = e_curr * sigma_profile[t_idx]

            y_daily = signal + e_noise

            if missing_pct != 0.0:
                if missing_pct > 0.0:
                    # Clustered multi-day missingness (NOAA-style cloud obscuration)
                    valid_mask = np.ones(n_days, dtype=bool)
                    p_drop = missing_pct / 2.5
                    n_drops = int(n_days * p_drop)
                    drop_starts = rng.integers(0, n_days - 6, size=n_drops)
                    for ds in drop_starts:
                        drop_len = rng.integers(1, 6)
                        valid_mask[ds : min(n_days, ds + drop_len)] = False
                    obs_mask = valid_mask
                else:
                    # Pure Bernoulli fragmented dropouts (Clause 7 failure)
                    obs_mask = rng.uniform(0.0, 1.0, size=n_days) >= abs(missing_pct)

                t_obs = t_d[obs_mask]
                y_obs = y_daily[obs_mask]
                n_obs = len(t_obs)

                X_obs = np.column_stack([np.ones_like(t_obs), t_obs, np.cos(omega * t_obs), np.sin(omega * t_obs)])
                P_obs = np.linalg.solve(X_obs.T @ X_obs, X_obs.T)
                w_0_obs = P_obs[1, :]

                bins_obs = np.searchsorted(np.arange(n_weeks + 1) * 7, np.where(obs_mask)[0], side="right") - 1
                unique_bins, bin_counts = np.unique(bins_obs, return_counts=True)
                valid_bins = unique_bins[bin_counts >= 1]
                n_w_obs = len(valid_bins)

                A_w_obs = np.zeros((n_w_obs, n_obs), dtype=np.float64)
                for idx_b, b_val in enumerate(valid_bins):
                    m_b = (bins_obs == b_val)
                    A_w_obs[idx_b, m_b] = 1.0 / np.sum(m_b)

                t_w_obs = A_w_obs @ t_obs
                X_w_obs = np.column_stack([np.ones_like(t_w_obs), t_w_obs, np.cos(omega * t_w_obs), np.sin(omega * t_w_obs)])
                P_w_obs = np.linalg.solve(X_w_obs.T @ X_w_obs, X_w_obs.T)
                w_w_obs = P_w_obs[1, :] @ A_w_obs
                d_op_obs = w_w_obs - w_0_obs

                beta_0_hat = float(w_0_obs @ y_obs)
                beta_alt_hat = float(P_w_obs[1, :] @ (A_w_obs @ y_obs))
                delta_hat = beta_alt_hat - beta_0_hat
                realized_deltas[m] = delta_hat

                e_hat = y_obs - X_obs @ (P_obs @ y_obs)

                # Segment pool for missing data
                diff_indices = np.diff(np.where(obs_mask)[0])
                break_points = np.where(diff_indices > 1)[0] + 1
                segment_starts = np.insert(break_points, 0, 0)
                segment_ends = np.append(break_points, n_obs)

                max_seg = max((e - s for s, e in zip(segment_starts, segment_ends)), default=0)
                b_adj = min(b_len, max(14, max_seg // 2)) if max_seg >= 28 else max(5, max_seg)

                blocks_std = []
                blocks_stdzd = []

                # Seasonal variance estimation
                if n_harmonics == 1:
                    X_var_obs = np.column_stack([np.ones_like(t_obs), np.cos(omega * t_obs), np.sin(omega * t_obs)])
                else:
                    X_var_obs = np.column_stack([
                        np.ones_like(t_obs),
                        np.cos(omega * t_obs), np.sin(omega * t_obs),
                        np.cos(2.0 * omega * t_obs), np.sin(2.0 * omega * t_obs)
                    ])
                beta_var = np.linalg.lstsq(X_var_obs, e_hat**2, rcond=None)[0]
                var_hat = X_var_obs @ beta_var
                min_v = float(np.min(var_hat))
                min_fitted_var.append(min_v)
                if min_v < 0.01:
                    clip_count += 1
                var_hat_clipped = np.clip(var_hat, 0.01, None)
                sd_hat = np.sqrt(var_hat_clipped)
                e_stdzd = e_hat / sd_hat

                for s_start, s_end in zip(segment_starts, segment_ends):
                    seg_len = s_end - s_start
                    if seg_len >= b_adj:
                        sub_e = e_hat[s_start:s_end]
                        sub_e_stdzd = e_stdzd[s_start:s_end]
                        for idx_sub in range(seg_len - b_adj + 1):
                            blocks_std.append(sub_e[idx_sub:idx_sub + b_adj])
                            blocks_stdzd.append(sub_e_stdzd[idx_sub:idx_sub + b_adj])

                if len(blocks_std) == 0:
                    se_1 = 0.0
                    se_2 = 0.0
                else:
                    pool_std = np.array(blocks_std)
                    pool_stdzd = np.array(blocks_stdzd)
                    K_obs = int(np.ceil(n_obs / b_adj))

                    idx_pool_1 = rng.integers(0, len(pool_std), size=(B_boot, K_obs))
                    e_star_std = pool_std[idx_pool_1].reshape(B_boot, K_obs * b_adj)[:, :n_obs]
                    diffs_std = e_star_std @ d_op_obs
                    se_1 = float(np.std(diffs_std, ddof=1))

                    idx_pool_2 = rng.integers(0, len(pool_stdzd), size=(B_boot, K_obs))
                    e_star_stdzd = pool_stdzd[idx_pool_2].reshape(B_boot, K_obs * b_adj)[:, :n_obs]
                    e_star_ss = e_star_stdzd * sd_hat
                    diffs_ss = e_star_ss @ d_op_obs
                    se_2 = float(np.std(diffs_ss, ddof=1))

            else:
                # Complete data case
                y_alt = A_w @ y_daily
                beta_0_hat = float(w_0 @ y_daily)
                beta_alt_hat = float(P_w[1, :] @ y_alt)
                delta_hat = beta_alt_hat - beta_0_hat
                realized_deltas[m] = delta_hat

                e_hat = y_daily - X_d @ (P_d @ y_daily)

                # Standard MBB
                blocks_e = np.lib.stride_tricks.sliding_window_view(e_hat, b_len)
                rand_idx_1 = rng.integers(0, n_blocks, size=(B_boot, K_blocks))
                e_star_std = blocks_e[rand_idx_1].reshape(B_boot, K_blocks * b_len)[:, :n_days]
                diffs_std = e_star_std @ d_op
                se_1 = float(np.std(diffs_std, ddof=1))

                # SS-MBB
                if n_harmonics == 1:
                    X_var = np.column_stack([np.ones_like(t_d), np.cos(omega * t_d), np.sin(omega * t_d)])
                else:
                    X_var = np.column_stack([
                        np.ones_like(t_d),
                        np.cos(omega * t_d), np.sin(omega * t_d),
                        np.cos(2.0 * omega * t_d), np.sin(2.0 * omega * t_d)
                    ])

                beta_var = np.linalg.lstsq(X_var, e_hat**2, rcond=None)[0]
                var_hat = X_var @ beta_var
                min_v = float(np.min(var_hat))
                min_fitted_var.append(min_v)
                if min_v < 0.01:
                    clip_count += 1
                var_hat_clipped = np.clip(var_hat, 0.01, None)
                sd_hat = np.sqrt(var_hat_clipped)

                e_stdzd = e_hat / sd_hat
                blocks_stdzd = np.lib.stride_tricks.sliding_window_view(e_stdzd, b_len)
                rand_idx_2 = rng.integers(0, n_blocks, size=(B_boot, K_blocks))
                e_star_stdzd = blocks_stdzd[rand_idx_2].reshape(B_boot, K_blocks * b_len)[:, :n_days]
                e_star_ss = e_star_stdzd * sd_hat
                diffs_ss = e_star_ss @ d_op
                se_2 = float(np.std(diffs_ss, ddof=1))

            se_std_mbb[m] = se_1
            se_ss_mbb[m] = se_2

            # Coverage evaluation against delta_true
            if (delta_hat - z_90 * se_1) <= delta_true <= (delta_hat + z_90 * se_1):
                cover_std_norm += 1
            if (delta_hat - t_crit_90 * se_1) <= delta_true <= (delta_hat + t_crit_90 * se_1):
                cover_std_t += 1

            if (delta_hat - z_90 * se_2) <= delta_true <= (delta_hat + z_90 * se_2):
                cover_ss_norm += 1
            if (delta_hat - t_crit_90 * se_2) <= delta_true <= (delta_hat + t_crit_90 * se_2):
                cover_ss_t += 1

        elapsed = time.perf_counter() - t0
        se_emp = float(np.std(realized_deltas, ddof=1))
        
        # Standard MBB metrics
        se_std_mean = float(np.mean(se_std_mbb))
        bias_std_pct = ((se_std_mean - se_emp) / se_emp) * 100.0
        cov_std_norm_pct = (cover_std_norm / M_sim) * 100.0
        cov_std_t_pct = (cover_std_t / M_sim) * 100.0
        ci_std_wilson = compute_wilson_score_interval(cover_std_t, M_sim, 0.95)

        # SS-MBB metrics
        se_ss_mean = float(np.mean(se_ss_mbb))
        bias_ss_pct = ((se_ss_mean - se_emp) / se_emp) * 100.0
        cov_ss_norm_pct = (cover_ss_norm / M_sim) * 100.0
        cov_ss_t_pct = (cover_ss_t / M_sim) * 100.0
        ci_ss_wilson = compute_wilson_score_interval(cover_ss_t, M_sim, 0.95)

        clip_pct = (clip_count / M_sim) * 100.0
        avg_min_var = float(np.mean(min_fitted_var))

        logger.info(
            f"[{prof_id}] {prof_name} (Elapsed: {elapsed:.2f}s)\n"
            f"   Empirical SE: {se_emp:.6f}\n"
            f"   Std MBB: SE={se_std_mean:.6f} (Bias: {bias_std_pct:+.1f}%), 90% Cover(t)={cov_std_t_pct:.1f}% [Wilson: {ci_std_wilson[0]*100:.1f}%, {ci_std_wilson[1]*100:.1f}%]\n"
            f"   SS-MBB:  SE={se_ss_mean:.6f} (Bias: {bias_ss_pct:+.1f}%), 90% Cover(t)={cov_ss_t_pct:.1f}% [Wilson: {ci_ss_wilson[0]*100:.1f}%, {ci_ss_wilson[1]*100:.1f}%]\n"
            f"   Diagnostics: Clip Freq={clip_pct:.1f}%, Mean Min Var={avg_min_var:.4f}"
        )

        results[prof_id] = {
            "profile_id": prof_id,
            "profile_name": prof_name,
            "phi": phi,
            "b_len": b_len,
            "missing_pct": missing_pct,
            "n_harmonics": n_harmonics,
            "df_t": df_t,
            "delta_true": delta_true,
            "se_empirical": se_emp,
            "standard_mbb": {
                "se_mean": se_std_mean,
                "relative_bias_pct": bias_std_pct,
                "coverage_90_normal_pct": cov_std_norm_pct,
                "coverage_90_student_t_pct": cov_std_t_pct,
                "wilson_95_ci_pct": [ci_std_wilson[0] * 100.0, ci_std_wilson[1] * 100.0],
            },
            "seasonally_standardized_mbb": {
                "se_mean": se_ss_mean,
                "relative_bias_pct": bias_ss_pct,
                "coverage_90_normal_pct": cov_ss_norm_pct,
                "coverage_90_student_t_pct": cov_ss_t_pct,
                "wilson_95_ci_pct": [ci_ss_wilson[0] * 100.0, ci_ss_wilson[1] * 100.0],
                "clip_frequency_pct": clip_pct,
                "mean_min_fitted_variance": avg_min_var,
            },
            "runtime_seconds": elapsed,
        }

    out_path = Path("scratch/seasonal_standardized_mbb_validation.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)

    logger.info(f"Validation successfully completed and saved to {out_path}!")


if __name__ == "__main__":
    run_validation()
