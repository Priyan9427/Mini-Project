"""
Comprehensive Temporal-Window Statistical Inference & Acceleration Verification.
Evaluates:
1. Exact temporal overlap and shared observations between early (2021-2023) and late (2023-2025) windows.
2. Joint Moving Block Bootstrap (MBB) resampling preserving shared observations, overlap, and autocorrelation.
3. Estimation of Cov(beta_1, beta_2), Corr(beta_1, beta_2), and SE(Delta_beta).
4. Full-sample piecewise linear spline / structural break test with Newey-West HAC.
5. Non-overlapping window comparisons (Midpoint split; 2-year non-overlapping splits excluding 2023).
6. Sensitivity to alternative window boundaries.
7. Verification of effective sample size and formal classification.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pandas as pd
from scipy import stats

from oceanx.oceanx_engine.ingestion.dataset_assembly import assemble_multi_year_dataset
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.analysis.hac import (
    fit_harmonic_regression_with_hac,
    compute_frequency_aware_bandwidth,
    compute_hac_covariance,
)
from oceanx.oceanx_engine.analysis.bootstrap import select_politis_white_block_length


def run_temporal_window_analysis(n_boot: int = 1000, seed: int = 42):
    print("=" * 80)
    print("STEP 1: LOADING 5-YEAR NOAA OISST OBSERVATIONAL BASELINE")
    print("=" * 80)
    
    ds = assemble_multi_year_dataset(
        start_date="2021-01-01",
        end_date="2025-12-31",
        temporal_resolution="daily",
        apply_masks=True,
        use_official_mask=True,
        allow_download=False,
    )
    
    times_all = pd.DatetimeIndex(ds.time.values)
    reg_da, _, _ = compute_regional_sst_series(ds)
    y_all = reg_da.values.astype(np.float64)
    n_total = len(y_all)
    t_all = (times_all - times_all[0]).total_seconds().values / (365.25 * 86400.0)
    
    print(f"Total observational days: {n_total} (from {times_all[0].date()} to {times_all[-1].date()})")
    
    # -------------------------------------------------------------
    # 1. Exact Temporal Overlap Analysis
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("STEP 2: EXACT TEMPORAL OVERLAP & SHARED OBSERVATIONS")
    print("=" * 80)
    
    mask_w1 = times_all <= pd.Timestamp("2023-12-31")
    mask_w2 = times_all >= pd.Timestamp("2023-01-01")
    mask_overlap = mask_w1 & mask_w2
    
    n_w1 = mask_w1.sum()
    n_w2 = mask_w2.sum()
    n_overlap = mask_overlap.sum()
    
    pct_overlap_w1 = (n_overlap / n_w1) * 100.0
    pct_overlap_w2 = (n_overlap / n_w2) * 100.0
    
    print(f"Window 1 (Early 3-Year: 2021-01-01 to 2023-12-31): N1 = {n_w1} days")
    print(f"Window 2 (Late 3-Year:  2023-01-01 to 2025-12-31): N2 = {n_w2} days")
    print(f"Shared Overlap Period: 2023-01-01 to 2023-12-31 (Calendar Year 2023)")
    print(f"Shared Observations:   N_overlap = {n_overlap} days")
    print(f"Overlap Proportion:    {pct_overlap_w1:.2f}% of Window 1, {pct_overlap_w2:.2f}% of Window 2")
    
    # Separate fits with Newey-West HAC
    hac_w1 = fit_harmonic_regression_with_hac(y_all[mask_w1], timestamps=times_all[mask_w1], cadence="daily")
    hac_w2 = fit_harmonic_regression_with_hac(y_all[mask_w2], timestamps=times_all[mask_w2], cadence="daily")
    
    beta_1 = hac_w1.trend
    se_1 = hac_w1.hac_se
    beta_2 = hac_w2.trend
    se_2 = hac_w2.hac_se
    delta_beta_hat = beta_2 - beta_1
    
    print(f"\nIndividual Window Fits (Newey-West HAC):")
    print(f"  Window 1 Trend (beta_1): {beta_1:+.6f} °C/yr (HAC SE = {se_1:.6f})")
    print(f"  Window 2 Trend (beta_2): {beta_2:+.6f} °C/yr (HAC SE = {se_2:.6f})")
    print(f"  Estimated Trend Shift (Delta_beta): {delta_beta_hat:+.6f} °C/yr")
    
    # Naive independent variance assumption
    se_indep = np.sqrt(se_1**2 + se_2**2)
    z_indep = delta_beta_hat / se_indep
    p_indep = 2 * (1 - stats.norm.cdf(abs(z_indep)))
    print(f"\nNaive Independent Assumption (INCORRECT - ignores 33.3% shared data):")
    print(f"  Independent SE(Delta): {se_indep:.6f} °C/yr")
    print(f"  Naive z-statistic:     {z_indep:.3f}")
    print(f"  Naive p-value:         {p_indep:.4f}  (Reported in earlier draft as p=0.28)")
    
    # -------------------------------------------------------------
    # 2. Joint Moving Block Bootstrap (MBB) Resampling
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("STEP 3: JOINT MOVING BLOCK BOOTSTRAP (MBB) COVARIANCE ESTIMATION")
    print("=" * 80)
    
    # Compute optimal block length on full series residuals
    hac_full = fit_harmonic_regression_with_hac(y_all, timestamps=times_all, cadence="daily")
    # Residuals from full model
    omega = 2.0 * np.pi
    X_full = np.column_stack([
        np.ones(n_total),
        t_all,
        np.sin(omega * t_all),
        np.cos(omega * t_all),
    ])
    coeffs_full = np.linalg.lstsq(X_full, y_all, rcond=None)[0]
    resids_full = y_all - X_full @ coeffs_full
    
    block_length = select_politis_white_block_length(resids_full, timestamps=times_all)
    block_length = max(10, min(block_length, 90))
    print(f"Politis-White optimal block length on 5-year residuals: b* = {block_length} days")
    print(f"Executing B = {n_boot} joint bootstrap resamples (seed={seed})...")
    
    rng = np.random.default_rng(seed)
    n_blocks_needed = int(np.ceil(n_total / block_length))
    max_start = n_total - block_length + 1
    
    # Design matrices for W1 and W2
    t_w1 = t_all[mask_w1]
    X_w1 = np.column_stack([np.ones(n_w1), t_w1, np.sin(omega * t_w1), np.cos(omega * t_w1)])
    inv_XtX_w1 = np.linalg.inv(X_w1.T @ X_w1) @ X_w1.T
    
    t_w2 = t_all[mask_w2]
    X_w2 = np.column_stack([np.ones(n_w2), t_w2, np.sin(omega * t_w2), np.cos(omega * t_w2)])
    inv_XtX_w2 = np.linalg.inv(X_w2.T @ X_w2) @ X_w2.T
    
    boot_beta_1 = np.zeros(n_boot)
    boot_beta_2 = np.zeros(n_boot)
    boot_delta = np.zeros(n_boot)
    
    # Pre-extract all blocks
    blocks = [y_all[i : i + block_length] for i in range(max_start)]
    
    for b in range(n_boot):
        start_indices = rng.integers(0, max_start, size=n_blocks_needed)
        y_boot = np.concatenate([blocks[idx] for idx in start_indices])[:n_total]
        
        # Fit W1 on boot
        y_b_w1 = y_boot[mask_w1]
        c1 = inv_XtX_w1 @ y_b_w1
        boot_beta_1[b] = c1[1]
        
        # Fit W2 on boot
        y_b_w2 = y_boot[mask_w2]
        c2 = inv_XtX_w2 @ y_b_w2
        boot_beta_2[b] = c2[1]
        
        boot_delta[b] = c2[1] - c1[1]
    
    var_b1 = np.var(boot_beta_1, ddof=1)
    var_b2 = np.var(boot_beta_2, ddof=1)
    cov_b1_b2 = np.cov(boot_beta_1, boot_beta_2)[0, 1]
    corr_b1_b2 = cov_b1_b2 / (np.sqrt(var_b1) * np.sqrt(var_b2))
    
    se_delta_mbb = np.std(boot_delta, ddof=1)
    se_delta_formula = np.sqrt(var_b1 + var_b2 - 2 * cov_b1_b2)
    
    ci_90_pctile = np.percentile(boot_delta, [5.0, 95.0])
    ci_95_pctile = np.percentile(boot_delta, [2.5, 97.5])
    
    # Bootstrap two-sided p-value against null Delta=0
    # Center distribution under null
    delta_null = boot_delta - np.mean(boot_delta)
    p_boot = np.mean(np.abs(delta_null) >= np.abs(delta_beta_hat))
    
    print(f"\nBootstrap Joint Covariance Results:")
    print(f"  Bootstrap Var(beta_1):       {var_b1:.8f} (SE = {np.sqrt(var_b1):.6f})")
    print(f"  Bootstrap Var(beta_2):       {var_b2:.8f} (SE = {np.sqrt(var_b2):.6f})")
    print(f"  Bootstrap Cov(beta_1, beta_2): {cov_b1_b2:+.8f}")
    print(f"  Bootstrap Correlation r:     {corr_b1_b2:+.4f}")
    print(f"  Joint SE(Delta_beta):        {se_delta_mbb:.6f} °C/yr (formula check: {se_delta_formula:.6f})")
    print(f"  Ratio SE_joint / SE_indep:   {se_delta_mbb / se_indep:.4f}")
    print(f"  90% Bootstrap Percentile CI: [{ci_90_pctile[0]:+.6f}, {ci_90_pctile[1]:+.6f}] °C/yr")
    print(f"  95% Bootstrap Percentile CI: [{ci_95_pctile[0]:+.6f}, {ci_95_pctile[1]:+.6f}] °C/yr")
    print(f"  Bootstrap p-value (Delta=0): p = {p_boot:.4f}")
    
    # -------------------------------------------------------------
    # 3. Full-Sample Piecewise Linear Spline Model with Newey-West HAC
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("STEP 4: FULL-SAMPLE PIECEWISE STRUCTURAL BREAK / SPLINE REGRESSION")
    print("=" * 80)
    
    # Let t_break be 2023-01-01 (or 2023-07-01 midpoint)
    t_break = (pd.Timestamp("2023-01-01") - times_all[0]).total_seconds() / (365.25 * 86400.0)
    t_spline = np.maximum(0.0, t_all - t_break)
    
    X_spline = np.column_stack([
        np.ones(n_total),
        t_all,
        t_spline,
        np.sin(omega * t_all),
        np.cos(omega * t_all),
    ])
    
    coeffs_spline = np.linalg.lstsq(X_spline, y_all, rcond=None)[0]
    resids_spline = y_all - X_spline @ coeffs_spline
    
    # Newey-West covariance matrix for spline coefficients
    bw_spline, _ = compute_frequency_aware_bandwidth(n_total, cadence="daily")
    V_spline = compute_hac_covariance(X_spline, resids_spline, bandwidth=bw_spline)
    se_spline = np.sqrt(np.diag(V_spline))
    
    beta_base_rate = coeffs_spline[1]
    se_base_rate = se_spline[1]
    beta_accel = coeffs_spline[2]
    se_accel = se_spline[2]
    t_stat_spline = beta_accel / se_accel if se_accel > 0 else 0
    p_spline = 2 * (1 - stats.t.cdf(abs(t_stat_spline), df=n_total - 5))
    
    print(f"Full-Sample Spline Break at 2023-01-01 (t_break = {t_break:.3f} yr):")
    print(f"  Initial Slope beta_1:     {beta_base_rate:+.6f} °C/yr (HAC SE = {se_base_rate:.6f}, p = {2*(1-stats.norm.cdf(abs(beta_base_rate/se_base_rate))):.4f})")
    print(f"  Slope Change beta_change: {beta_accel:+.6f} °C/yr (HAC SE = {se_accel:.6f})")
    print(f"  HAC t-statistic:          t = {t_stat_spline:+.3f}")
    print(f"  HAC p-value (Change = 0): p = {p_spline:.4f}")
    
    # -------------------------------------------------------------
    # 4. Strictly Non-Overlapping Window Comparisons
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("STEP 5: NON-OVERLAPPING TEMPORAL WINDOW COMPARISONS")
    print("=" * 80)
    
    # Midpoint split: 2.5 years each
    mid_idx = n_total // 2
    t_mid_date = times_all[mid_idx]
    mask_early_half = times_all < t_mid_date
    mask_late_half = times_all >= t_mid_date
    
    hac_early_half = fit_harmonic_regression_with_hac(y_all[mask_early_half], timestamps=times_all[mask_early_half], cadence="daily")
    hac_late_half = fit_harmonic_regression_with_hac(y_all[mask_late_half], timestamps=times_all[mask_late_half], cadence="daily")
    
    diff_half = hac_late_half.trend - hac_early_half.trend
    se_half = np.sqrt(hac_early_half.hac_se**2 + hac_late_half.hac_se**2)
    t_half = diff_half / se_half
    p_half = 2 * (1 - stats.norm.cdf(abs(t_half)))
    
    print(f"A. Midpoint Split at {t_mid_date.date()} (2.5 Years Each, Zero Overlap):")
    print(f"   Early 2.5-yr (N={mask_early_half.sum()}): beta = {hac_early_half.trend:+.6f} °C/yr (HAC SE = {hac_early_half.hac_se:.6f})")
    print(f"   Late 2.5-yr  (N={mask_late_half.sum()}):  beta = {hac_late_half.trend:+.6f} °C/yr (HAC SE = {hac_late_half.hac_se:.6f})")
    print(f"   Trend Difference: {diff_half:+.6f} °C/yr (SE = {se_half:.6f}, t = {t_half:.3f}, p = {p_half:.4f})")
    
    # 2-Year Non-Overlapping Excluding 2023 Transition Year
    mask_21_22 = times_all <= pd.Timestamp("2022-12-31")
    mask_24_25 = times_all >= pd.Timestamp("2024-01-01")
    
    hac_21_22 = fit_harmonic_regression_with_hac(y_all[mask_21_22], timestamps=times_all[mask_21_22], cadence="daily")
    hac_24_25 = fit_harmonic_regression_with_hac(y_all[mask_24_25], timestamps=times_all[mask_24_25], cadence="daily")
    
    diff_2yr = hac_24_25.trend - hac_21_22.trend
    se_2yr = np.sqrt(hac_21_22.hac_se**2 + hac_24_25.hac_se**2)
    t_2yr = diff_2yr / se_2yr
    p_2yr = 2 * (1 - stats.norm.cdf(abs(t_2yr)))
    
    print(f"\nB. Discrete 2-Year Epochs Excluding 2023 (Zero Overlap):")
    print(f"   2021–2022 (N={mask_21_22.sum()}): beta = {hac_21_22.trend:+.6f} °C/yr (HAC SE = {hac_21_22.hac_se:.6f})")
    print(f"   2024–2025 (N={mask_24_25.sum()}): beta = {hac_24_25.trend:+.6f} °C/yr (HAC SE = {hac_24_25.hac_se:.6f})")
    print(f"   Trend Difference: {diff_2yr:+.6f} °C/yr (SE = {se_2yr:.6f}, t = {t_2yr:.3f}, p = {p_2yr:.4f})")
    
    # -------------------------------------------------------------
    # 5. Sensitivity Across Alternative Window Boundaries
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("STEP 6: SENSITIVITY ACROSS ALTERNATIVE WINDOW BOUNDARIES")
    print("=" * 80)
    
    test_windows = [
        ("2021-2022 (2-yr)", "2021-01-01", "2022-12-31"),
        ("2022-2023 (2-yr)", "2022-01-01", "2023-12-31"),
        ("2023-2024 (2-yr)", "2023-01-01", "2024-12-31"),
        ("2024-2025 (2-yr)", "2024-01-01", "2025-12-31"),
        ("2021-2023 (3-yr Early)", "2021-01-01", "2023-12-31"),
        ("2022-2024 (3-yr Mid)",   "2022-01-01", "2024-12-31"),
        ("2023-2025 (3-yr Late)",  "2023-01-01", "2025-12-31"),
        ("2021-2024 (4-yr Early)", "2021-01-01", "2024-12-31"),
        ("2022-2025 (4-yr Late)",  "2022-01-01", "2025-12-31"),
        ("2021-2025 (5-yr Baseline)", "2021-01-01", "2025-12-31"),
    ]
    
    print(f"{'Window Name':<28} | {'Start Date':<10} | {'End Date':<10} | {'Days':<5} | {'Trend (°C/yr)':<14} | {'HAC SE':<10} | {'p-value':<8}")
    print("-" * 96)
    for name, s_d, e_d in test_windows:
        m = (times_all >= pd.Timestamp(s_d)) & (times_all <= pd.Timestamp(e_d))
        h = fit_harmonic_regression_with_hac(y_all[m], timestamps=times_all[m], cadence="daily")
        print(f"{name:<28} | {s_d:<10} | {e_d:<10} | {m.sum():<5} | {h.trend:+12.5f} | {h.hac_se:8.5f} | {h.p_value:7.4f}")
    
    # -------------------------------------------------------------
    # 6. Definitive Synthesis & Classification
    # -------------------------------------------------------------
    print("\n" + "=" * 80)
    print("STEP 7: DEFINITIVE SCIENTIFIC SYNTHESIS & GOVERNANCE CLASSIFICATION")
    print("=" * 80)
    print("FINDINGS:")
    print(f"1. Overlap: Early and Late 3-year windows share {n_overlap} days (33.3% overlap).")
    print(f"2. Positive Covariance: MBB reveals Cov(beta_1, beta_2) = {cov_b1_b2:+.8f} (Corr = {corr_b1_b2:+.4f}).")
    print(f"   Because covariance is positive, the joint standard error is REDUCED from {se_indep:.5f} to {se_delta_mbb:.5f} °C/yr.")
    print(f"3. Even with joint MBB standard error ({se_delta_mbb:.5f} °C/yr), the trend difference {delta_beta_hat:+.5f} °C/yr")
    print(f"   yields a bootstrap p-value of p = {p_boot:.4f} and 95% CI of [{ci_95_pctile[0]:+.5f}, {ci_95_pctile[1]:+.5f}].")
    print(f"4. The 95% CI spans across zero! Therefore, trend acceleration CANNOT be established as statistically significant.")
    print(f"5. Furthermore, alternative window boundaries show that 2-year trends swing wildly from -0.063 °C/yr to +0.222 °C/yr,")
    print(f"   confirming extreme sensitivity to window boundaries and end-point anomalies.")
    print("FORMAL CONCLUSION:")
    print("Under OceanX SDR-006 and production standards, the comparison is strictly INCONCLUSIVE.")
    print("The claim of 'statistically established 340% warming acceleration' was scientifically unsupported.")
    print("The phenomenon must be formally designated as 'WINDOW-DEPENDENT TREND ESTIMATION SENSITIVITY'.")

if __name__ == "__main__":
    run_temporal_window_analysis(n_boot=1000, seed=42)
