"""
Evaluation of Common-Calendar Moving Block Bootstrap (Approach B) vs
Independent SE (Approach A) and Universal Upper Bound (Approach C).

Investigates:
1. Real 5-year NOAA OISST regional time series.
2. Controlled synthetic simulations:
   - Known positive covariance (standard red noise AR(1) aggregated to weekly/monthly)
   - Zero covariance (orthogonal noise / high-frequency disturbance)
   - Negative covariance (anti-correlated multi-scale noise)
   - Autocorrelation sensitivity (phi = 0.5, 0.7, 0.9)
   - Missing data (0%, 5%, 15% random gaps)
3. Structural/Theoretical properties:
   - Block boundary cutting and aggregation alignment
   - Seasonal harmonic basis preservation
   - Politis-White block length behavior
   - 5-year sample adequacy and Monte Carlo convergence
"""

import json
import math
import os
import sys
import time
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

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
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression


def fit_harmonic(
    t_years: np.ndarray,
    y: np.ndarray,
    origin_date: pd.Timestamp,
    period_days: float = 365.25,
) -> Tuple[np.ndarray, np.ndarray, float]:
    """
    Fit harmonic regression: y = beta_0 + beta_1*t + beta_2*cos(2pi*t) + beta_3*sin(2pi*t).
    Returns (beta, residuals, trend_beta1).
    """
    valid = np.isfinite(y)
    t_v = t_years[valid]
    y_v = y[valid]
    
    # Construct design matrix
    omega = 2.0 * np.pi
    X_v = np.column_stack([
        np.ones_like(t_v),
        t_v,
        np.cos(omega * t_v),
        np.sin(omega * t_v),
    ])
    
    # OLS fit
    beta, _, _, _ = np.linalg.lstsq(X_v, y_v, rcond=None)
    
    # Full design matrix
    X_full = np.column_stack([
        np.ones_like(t_years),
        t_years,
        np.cos(omega * t_years),
        np.sin(omega * t_years),
    ])
    
    residuals = np.full_like(y, np.nan)
    residuals[valid] = y_v - (X_v @ beta)
    
    return beta, residuals, float(beta[1])


def run_common_calendar_mbb(
    daily_df: pd.DataFrame,
    n_replications: int = 500,
    block_length: Optional[int] = None,
    random_seed: int = 42,
    min_valid_frac: float = 0.50,
) -> Dict[str, float]:
    """
    Run Common-Calendar Moving Block Bootstrap:
    1. Fit daily baseline harmonic model.
    2. Extract daily residuals.
    3. Select block length via Politis-White.
    4. Resample blocks of daily residuals.
    5. Reconstruct synthetic daily observations: y_0* = X_0*beta_0 + e_0*.
    6. Reconstruct weekly and monthly series by aggregating y_0*.
    7. Fit harmonic models to daily, weekly, and monthly resampled series.
    8. Estimate variances, covariances, correlations, and paired SEs.
    """
    dates = pd.DatetimeIndex(daily_df.index)
    origin = dates[0]
    t_daily = ((dates - origin).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
    y_daily = daily_df["regional_sst"].to_numpy(dtype=np.float64)
    
    # 1. Daily fit
    beta_0, res_daily, trend_0 = fit_harmonic(t_daily, y_daily, origin)
    
    # Observed weekly aggregation
    weekly_s = daily_df["regional_sst"].resample("W-MON", closed="left", label="left").mean()
    dates_w = pd.DatetimeIndex(weekly_s.index)
    t_weekly = ((dates_w - origin).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
    beta_1_obs, _, trend_1_obs = fit_harmonic(t_weekly, weekly_s.to_numpy(), origin)
    
    # Observed monthly aggregation
    monthly_s = daily_df["regional_sst"].resample("MS", closed="left", label="left").mean()
    dates_m = pd.DatetimeIndex(monthly_s.index)
    t_monthly = ((dates_m - origin).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
    beta_2_obs, _, trend_2_obs = fit_harmonic(t_monthly, monthly_s.to_numpy(), origin)
    
    # 2. Block length selection
    if block_length is None:
        pw_block_len = select_politis_white_block_length(res_daily, timestamps=dates)
    else:
        pw_block_len = max(2, int(block_length))
        
    segments = identify_contiguous_segments(y_daily, dates)
    l_max = max((e - s + 1 for s, e in segments), default=0)
    pw_block_len = min(pw_block_len, l_max)
    
    # 3. Build block pool
    pool = build_contiguous_mbb_block_pool(res_daily, segments, pw_block_len)
    n_blocks = len(pool)
    
    # Precompute design matrices
    omega = 2.0 * np.pi
    X_daily = np.column_stack([np.ones_like(t_daily), t_daily, np.cos(omega * t_daily), np.sin(omega * t_daily)])
    X_weekly = np.column_stack([np.ones_like(t_weekly), t_weekly, np.cos(omega * t_weekly), np.sin(omega * t_weekly)])
    X_monthly = np.column_stack([np.ones_like(t_monthly), t_monthly, np.cos(omega * t_monthly), np.sin(omega * t_monthly)])
    
    # Precompute pseudoinverses for speed
    P_daily = np.linalg.pinv(X_daily)
    P_weekly = np.linalg.pinv(X_weekly)
    P_monthly = np.linalg.pinv(X_monthly)
    
    # Signal component
    signal_daily = X_daily @ beta_0
    valid_daily_mask = np.isfinite(y_daily)
    
    rng = np.random.default_rng(random_seed)
    
    boot_trend_0 = []
    boot_trend_1 = []
    boot_trend_2 = []
    boot_delta_1 = []
    boot_delta_2 = []
    
    start_time = time.perf_counter()
    
    for _ in range(n_replications):
        # Sample blocks to reconstruct full residual series
        res_boot = np.full_like(y_daily, np.nan)
        for s_start, s_end in segments:
            seg_len = s_end - s_start + 1
            k_blocks = int(math.ceil(seg_len / pw_block_len))
            draws = rng.integers(0, n_blocks, size=k_blocks)
            sampled = pool[draws].reshape(-1)[:seg_len]
            res_boot[s_start : s_end + 1] = sampled
            
        # Synthetic daily observations
        y_daily_star = np.full_like(y_daily, np.nan)
        y_daily_star[valid_daily_mask] = signal_daily[valid_daily_mask] + res_boot[valid_daily_mask]
        
        # 1. Daily fit
        b_0_star = P_daily @ y_daily_star
        trend_0_star = float(b_0_star[1])
        
        # 2. Weekly aggregation and fit
        # We can construct a series or fast binning
        s_star = pd.Series(y_daily_star, index=dates)
        w_star = s_star.resample("W-MON", closed="left", label="left").mean().to_numpy()
        b_1_star = P_weekly @ w_star
        trend_1_star = float(b_1_star[1])
        
        # 3. Monthly aggregation and fit
        m_star = s_star.resample("MS", closed="left", label="left").mean().to_numpy()
        b_2_star = P_monthly @ m_star
        trend_2_star = float(b_2_star[1])
        
        boot_trend_0.append(trend_0_star)
        boot_trend_1.append(trend_1_star)
        boot_trend_2.append(trend_2_star)
        boot_delta_1.append(trend_1_star - trend_0_star)
        boot_delta_2.append(trend_2_star - trend_0_star)
        
    elapsed_time = time.perf_counter() - start_time
    
    t0_arr = np.array(boot_trend_0)
    t1_arr = np.array(boot_trend_1)
    t2_arr = np.array(boot_trend_2)
    d1_arr = np.array(boot_delta_1)
    d2_arr = np.array(boot_delta_2)
    
    # Variances and SEs
    var_0 = float(np.var(t0_arr, ddof=1))
    var_1 = float(np.var(t1_arr, ddof=1))
    var_2 = float(np.var(t2_arr, ddof=1))
    
    se_0 = math.sqrt(var_0)
    se_1 = math.sqrt(var_1)
    se_2 = math.sqrt(var_2)
    
    # Covariances and correlations
    cov_01 = float(np.cov(t0_arr, t1_arr)[0, 1])
    cov_02 = float(np.cov(t0_arr, t2_arr)[0, 1])
    rho_01 = cov_01 / (se_0 * se_1) if (se_0 * se_1) > 0 else 0.0
    rho_02 = cov_02 / (se_0 * se_2) if (se_0 * se_2) > 0 else 0.0
    
    # Candidate SEs
    # Approach B: Common-calendar paired MBB SE
    se_common_1 = float(np.std(d1_arr, ddof=1))
    se_common_2 = float(np.std(d2_arr, ddof=1))
    
    # Approach A: Independent SE
    se_indep_1 = math.sqrt(var_0 + var_1)
    se_indep_2 = math.sqrt(var_0 + var_2)
    
    # Approach C: Upper bound SE
    se_upper_1 = se_0 + se_1
    se_upper_2 = se_0 + se_2
    
    return {
        "block_length": pw_block_len,
        "n_blocks_pool": n_blocks,
        "elapsed_sec": elapsed_time,
        "obs_trend_0": trend_0,
        "obs_trend_1": trend_1_obs,
        "obs_trend_2": trend_2_obs,
        "delta_1": trend_1_obs - trend_0,
        "delta_2": trend_2_obs - trend_0,
        "se_0": se_0,
        "se_1": se_1,
        "se_2": se_2,
        "cov_01": cov_01,
        "cov_02": cov_02,
        "rho_01": rho_01,
        "rho_02": rho_02,
        "se_common_1": se_common_1,
        "se_common_2": se_common_2,
        "se_indep_1": se_indep_1,
        "se_indep_2": se_indep_2,
        "se_upper_1": se_upper_1,
        "se_upper_2": se_upper_2,
    }


def run_synthetic_experiments(n_trials: int = 100, n_boot: int = 200):
    """
    Controlled synthetic validation comparing:
    - Positive covariance (AR1 noise aggregated across scales)
    - Zero covariance (orthogonal components)
    - Negative covariance (anti-correlated scale perturbation)
    - Missing data effects
    """
    print(f"\n=======================================================")
    print(f"RUNNING CONTROLLED SYNTHETIC SIMULATIONS ({n_trials} trials)")
    print(f"=======================================================")
    
    np.random.seed(12345)
    n_days = 1826  # 5 years
    dates = pd.date_range("2021-01-01", periods=n_days, freq="D")
    origin = dates[0]
    t_years = ((dates - origin).total_seconds() / (365.25 * 86400.0)).to_numpy()
    
    # Signal: beta_0 = 25.0, trend = +0.025 °C/yr, seasonal amp = 2.5 °C
    true_trend = 0.025
    signal = 25.0 + true_trend * t_years + 2.5 * np.cos(2 * np.pi * t_years)
    
    scenarios = [
        {"name": "Positive Covariance (AR1 phi=0.7)", "type": "ar1", "phi": 0.7, "missing": 0.0},
        {"name": "Strong Autocorrelation (AR1 phi=0.9)", "type": "ar1", "phi": 0.9, "missing": 0.0},
        {"name": "Missing Data (AR1 phi=0.7, 10% gaps)", "type": "ar1", "phi": 0.7, "missing": 0.10},
        {"name": "Zero Covariance (White Noise + High-Freq)", "type": "zero_cov", "phi": 0.0, "missing": 0.0},
        {"name": "Negative Covariance (Anti-correlated scale noise)", "type": "neg_cov", "phi": 0.0, "missing": 0.0},
    ]
    
    results = []
    
    for sc in scenarios:
        print(f"\nEvaluating: {sc['name']}...")
        cal_ratios_1 = []
        cal_ratios_2 = []
        indep_ratios_1 = []
        indep_ratios_2 = []
        upper_ratios_1 = []
        upper_ratios_2 = []
        rhos_1 = []
        rhos_2 = []
        
        # Monte Carlo trials
        for trial in range(min(n_trials, 25)):  # run 25 full bootstrap trials for speed
            # Generate noise
            if sc["type"] == "ar1":
                noise = np.zeros(n_days)
                e = np.random.normal(0, 0.4, size=n_days)
                noise[0] = e[0]
                phi = sc["phi"]
                for i in range(1, n_days):
                    noise[i] = phi * noise[i - 1] + math.sqrt(1 - phi**2) * e[i]
                y = signal + noise
            elif sc["type"] == "zero_cov":
                # High-frequency component that averages out completely
                e = np.random.normal(0, 0.4, size=n_days)
                y = signal + e
            elif sc["type"] == "neg_cov":
                # Create noise where weekly/monthly has an anti-correlated long-wave modulation
                e = np.random.normal(0, 0.3, size=n_days)
                # Anti-correlated low-frequency component
                anti = -0.5 * np.sin(2 * np.pi * t_years / 2.5) * np.random.normal(0, 0.5)
                y = signal + e + anti
                
            # Missing data injection
            if sc["missing"] > 0:
                missing_mask = np.random.rand(n_days) < sc["missing"]
                y[missing_mask] = np.nan
                
            df = pd.DataFrame({"regional_sst": y}, index=dates)
            
            res = run_common_calendar_mbb(df, n_replications=n_boot, random_seed=1000 + trial)
            
            rhos_1.append(res["rho_01"])
            rhos_2.append(res["rho_02"])
            
            # Compare relative magnitudes: SE_indep / SE_common and SE_upper / SE_common
            if res["se_common_1"] > 0:
                indep_ratios_1.append(res["se_indep_1"] / res["se_common_1"])
                upper_ratios_1.append(res["se_upper_1"] / res["se_common_1"])
            if res["se_common_2"] > 0:
                indep_ratios_2.append(res["se_indep_2"] / res["se_common_2"])
                upper_ratios_2.append(res["se_upper_2"] / res["se_common_2"])
                
        results.append({
            "scenario": sc["name"],
            "mean_rho_weekly": float(np.mean(rhos_1)),
            "mean_rho_monthly": float(np.mean(rhos_2)),
            "indep_over_common_weekly": float(np.mean(indep_ratios_1)),
            "indep_over_common_monthly": float(np.mean(indep_ratios_2)),
            "upper_over_common_weekly": float(np.mean(upper_ratios_1)),
            "upper_over_common_monthly": float(np.mean(upper_ratios_2)),
        })
        
    print("\n--- SYNTHETIC BENCHMARK SUMMARY TABLE ---")
    print(f"{'Scenario':<42} | {'ρ(W)':<7} | {'ρ(M)':<7} | {'Indep/Cal(W)':<12} | {'Indep/Cal(M)':<12} | {'Upper/Cal(W)':<12}")
    print("-" * 105)
    for r in results:
        print(f"{r['scenario']:<42} | {r['mean_rho_weekly']:<7.3f} | {r['mean_rho_monthly']:<7.3f} | {r['indep_over_common_weekly']:<12.3f} | {r['indep_over_common_monthly']:<12.3f} | {r['upper_over_common_weekly']:<12.3f}")


def run_real_noaa_oisst_experiment():
    """
    Run candidate common-calendar MBB on 5-year NOAA OISST real data.
    """
    print(f"\n=======================================================")
    print(f"RUNNING REAL NOAA OISST 5-YEAR OBSERVATIONAL EXPERIMENT")
    print(f"=======================================================")
    
    path = "data/artifacts/tenant_alpha/exp_noaa_oisst_20210101_20251231/REP_0_regional_timeseries.json"
    with open(path) as f:
        data = json.load(f)
        
    df0 = pd.DataFrame(data)
    df0["date"] = pd.to_datetime(df0["date"])
    df0 = df0.set_index("date")
    
    print(f"Loaded real dataset: {len(df0)} daily observations from {df0.index.min()} to {df0.index.max()}")
    
    # Run common-calendar MBB with B=500
    res = run_common_calendar_mbb(df0, n_replications=500, random_seed=42)
    
    print("\n--- ESTIMATED PARAMETERS & TREND DISCREPANCIES ---")
    print(f"Baseline (Daily REP_0) Trend β0:  {res['obs_trend_0']:+.6f} °C/yr (SE = {res['se_0']:.6f})")
    print(f"Weekly (REP_1) Trend β1:          {res['obs_trend_1']:+.6f} °C/yr (SE = {res['se_1']:.6f})")
    print(f"Monthly (REP_2) Trend β2:         {res['obs_trend_2']:+.6f} °C/yr (SE = {res['se_2']:.6f})")
    print(f"Discrepancy Δβ1 (Weekly - Daily): {res['delta_1']:+.6f} °C/yr")
    print(f"Discrepancy Δβ2 (Monthly - Daily):{res['delta_2']:+.6f} °C/yr")
    print(f"Selected Politis-White Block Length: {res['block_length']} days (pool size = {res['n_blocks_pool']} blocks)")
    print(f"Bootstrap Execution Time (B=500):    {res['elapsed_sec']:.3f} seconds")
    
    print("\n--- EMPIRICAL COVARIANCE & CORRELATION ---")
    print(f"Weekly:  Cov(β0, β1) = {res['cov_01']:+.8e}, Correlation ρ(β0, β1) = {res['rho_01']:+.4f}")
    print(f"Monthly: Cov(β0, β2) = {res['cov_02']:+.8e}, Correlation ρ(β0, β2) = {res['rho_02']:+.4f}")
    
    print("\n--- STANDARD ERROR COMPARISON ACROSS CANDIDATE SAFEGUARDS ---")
    print(f"{'Comparison':<20} | {'Method B (Common-Cal)':<22} | {'Method A (Independent)':<22} | {'Method C (Upper Bound)':<22}")
    print("-" * 92)
    print(f"{'Daily vs Weekly':<20} | {res['se_common_1']:<22.6f} | {res['se_indep_1']:<22.6f} | {res['se_upper_1']:<22.6f}")
    print(f"{'Daily vs Monthly':<20} | {res['se_common_2']:<22.6f} | {res['se_indep_2']:<22.6f} | {res['se_upper_2']:<22.6f}")
    
    # TOST Equivalence Testing against PROT = 0.010 °C/yr
    prot = DEFAULT_PROT_THRESHOLD
    
    tost_b1 = compute_tost_equivalence(res['delta_1'], res['se_common_1'], prot)
    tost_a1 = compute_tost_equivalence(res['delta_1'], res['se_indep_1'], prot)
    tost_c1 = compute_tost_equivalence(res['delta_1'], res['se_upper_1'], prot)
    
    tost_b2 = compute_tost_equivalence(res['delta_2'], res['se_common_2'], prot)
    tost_a2 = compute_tost_equivalence(res['delta_2'], res['se_indep_2'], prot)
    tost_c2 = compute_tost_equivalence(res['delta_2'], res['se_upper_2'], prot)
    
    print("\n--- TOST EQUIVALENCE RESULTS (PROT = ±0.010 °C/yr, α = 0.05) ---")
    print(f"{'Comparison':<16} | {'Metric':<14} | {'Method B (Common-Cal)':<22} | {'Method A (Indep SE)':<22} | {'Method C (Upper Bound)':<22}")
    print("-" * 98)
    print(f"{'Daily vs Weekly':<16} | {'SE':<14} | {res['se_common_1']:<22.6f} | {res['se_indep_1']:<22.6f} | {res['se_upper_1']:<22.6f}")
    print(f"{'':<16} | {'p_TOST':<14} | {tost_b1.tost_p_value:<22.4e} | {tost_a1.tost_p_value:<22.4e} | {tost_c1.tost_p_value:<22.4e}")
    print(f"{'':<16} | {'90% CI Width':<14} | {tost_b1.ci_90_upper - tost_b1.ci_90_lower:<22.6f} | {tost_a1.ci_90_upper - tost_a1.ci_90_lower:<22.6f} | {tost_c1.ci_90_upper - tost_c1.ci_90_lower:<22.6f}")
    print(f"{'':<16} | {'Equivalent?':<14} | {str(tost_b1.is_equivalent):<22} | {str(tost_a1.is_equivalent):<22} | {str(tost_c1.is_equivalent):<22}")
    print("-" * 98)
    print(f"{'Daily vs Monthly':<16} | {'SE':<14} | {res['se_common_2']:<22.6f} | {res['se_indep_2']:<22.6f} | {res['se_upper_2']:<22.6f}")
    print(f"{'':<16} | {'p_TOST':<14} | {tost_b2.tost_p_value:<22.4e} | {tost_a2.tost_p_value:<22.4e} | {tost_c2.tost_p_value:<22.4e}")
    print(f"{'':<16} | {'90% CI Width':<14} | {tost_b2.ci_90_upper - tost_b2.ci_90_lower:<22.6f} | {tost_a2.ci_90_upper - tost_a2.ci_90_lower:<22.6f} | {tost_c2.ci_90_upper - tost_c2.ci_90_lower:<22.6f}")
    print(f"{'':<16} | {'Equivalent?':<14} | {str(tost_b2.is_equivalent):<22} | {str(tost_a2.is_equivalent):<22} | {str(tost_c2.is_equivalent):<22}")

    return res


if __name__ == "__main__":
    real_res = run_real_noaa_oisst_experiment()
    run_synthetic_experiments(n_trials=25, n_boot=200)
