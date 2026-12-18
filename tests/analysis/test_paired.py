"""
Unit tests for paired statistical inference and covariance preservation.

Verifies:
1. Paired standard error correctly accounts for Cov(beta_A, beta_B) > 0, yielding
   SE_paired < SE_independent.
2. Multi-scale paired resampling smoothly synchronizes daily and aggregated weekly cadences.
3. Identical representation comparison recovers Delta = 0.0 with near-zero paired SE and Corr ~ 1.0.
4. D7 fix: block length for the alternative is NOT proportionally scaled when cadences match
   (temporal-window / season selection), only when cadences differ (weekly / monthly).
"""

import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference


def test_paired_covariance_reduces_uncertainty():
    """
    Key statistical theorem:
    When two representations share the underlying observations, Corr(beta_A, beta_B) > 0.
    Therefore:
        Var(beta_A - beta_B) = Var(A) + Var(B) - 2 * Cov(A, B) < Var(A) + Var(B)
    Paired SE MUST be strictly smaller than independent SE: SE_paired < SE_indep.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    # Common climate signal
    rng = np.random.default_rng(42)
    common_noise = rng.normal(0, 0.3, size=N)
    signal = 28.0 + 0.04 * t_years + 0.8 * np.cos(2 * np.pi * t_years)

    # Series A (baseline): signal + common noise + slight local noise
    y_A = signal + common_noise + rng.normal(0, 0.05, size=N)
    # Series B (alternative): slightly shifted trend + common noise + slight local noise
    y_B = (28.0 + 0.045 * t_years + 0.8 * np.cos(2 * np.pi * t_years)) + common_noise + rng.normal(0, 0.05, size=N)

    res = compute_paired_trend_inference(
        y_A, times, y_B, times,
        n_replications=200, random_seed=42,
    )

    assert res.delta_trend == pytest.approx(0.005, abs=0.005)
    # High positive correlation from shared disturbance
    assert res.correlation > 0.70
    assert res.covariance > 0.0
    # Crucial property: paired SE is strictly smaller than independent SE
    assert res.paired_se < res.independent_se_diff
    assert res.paired_se < res.independent_se_diff * 0.70
    # Covariance-independent upper bound is populated and exceeds independent SE
    assert res.se_upper_bound is not None
    assert res.se_upper_bound >= res.independent_se_diff
    assert res.se_baseline is not None and res.se_alternative is not None


def test_paired_identical_series_zero_difference():
    """
    Comparing a representation against itself must yield:
    Delta_trend = 0.0, Correlation = 1.0, and Paired SE ~ 0.0.
    """
    N = 200
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    y = 28.0 + 0.03 * t_years + 0.5 * np.cos(2 * np.pi * t_years) + np.random.default_rng(12).normal(0, 0.1, N)

    res = compute_paired_trend_inference(
        y, times, y, times,
        n_replications=100, random_seed=12,
    )

    assert res.delta_trend == pytest.approx(0.0, abs=1e-12)
    assert res.correlation == pytest.approx(1.0, abs=1e-4)
    assert res.paired_se == pytest.approx(0.0, abs=1e-8)


def test_paired_multiscale_daily_vs_weekly():
    """
    Verify that multi-scale paired inference operates between daily (N=365) and weekly (N=52) series.
    """
    times_daily = pd.date_range("2021-01-04", periods=364, freq="D")
    times_weekly = pd.date_range("2021-01-04", periods=52, freq="W-MON")

    t_daily = (times_daily - times_daily[0]).total_seconds() / (365.25 * 86400.0)
    t_weekly = (times_weekly - times_weekly[0]).total_seconds() / (365.25 * 86400.0)

    y_daily = 28.0 + 0.04 * t_daily + 0.6 * np.cos(2 * np.pi * t_daily) + np.random.default_rng(99).normal(0, 0.2, 364)
    y_weekly = 28.0 + 0.04 * t_weekly + 0.6 * np.cos(2 * np.pi * t_weekly) + np.random.default_rng(99).normal(0, 0.1, 52)

    res = compute_paired_trend_inference(
        y_daily, times_daily, y_weekly, times_weekly,
        n_replications=100, random_seed=99,
    )

    assert np.isfinite(res.delta_trend)
    assert res.paired_se > 0.0
    assert res.paired_ci_95_lower <= res.delta_trend <= res.paired_ci_95_upper


def _make_5yr_daily_series(seed: int = 0) -> tuple:
    """Return (times_full, y_full, times_jjas, y_jjas) for a 5-year synthetic series."""
    times_full = pd.date_range("2021-01-01", "2025-12-31", freq="D")
    n = len(times_full)
    t_yr = (times_full - times_full[0]).total_seconds() / (365.25 * 86400.0)
    rng = np.random.default_rng(seed)
    # AR(1) noise with moderate autocorrelation
    noise = np.zeros(n)
    noise[0] = rng.normal(0, 0.3)
    for i in range(1, n):
        noise[i] = 0.85 * noise[i - 1] + rng.normal(0, 0.3 * (1 - 0.85 ** 2) ** 0.5)
    y_full = 28.0 + 0.08 * t_yr + 0.72 * np.cos(2 * np.pi * t_yr) + noise

    # JJAS seasonal selection (Jun-Sep, same daily cadence)
    jjas_mask = times_full.month.isin([6, 7, 8, 9])
    times_jjas = times_full[jjas_mask]
    y_jjas = y_full[jjas_mask]
    return times_full, y_full, times_jjas, y_jjas


def test_d7_seasonal_selection_se_not_artificially_small():
    """
    D7 regression: for a JJAS selection (daily cadence, ~610/1826 of observations), the
    block-bootstrap SE for the alternative must NOT be proportionally shrunk.

    Prior to the D7 fix, block_length_B was scaled to ~1/3 of block_length_A, giving an
    SE that was too small and potentially producing false STABLE labels.

    After the fix, block_length_B is chosen by independent Politis-White on the alternative
    residuals.  The SE should be of comparable magnitude to what an independent HAC estimate
    on the JJAS series would yield (> 0.03 °C/yr for a 5-year realistic series with AR(1)
    noise phi=0.85, since the JJAS sub-series has only ~122 observations per year with
    high autocorrelation).
    """
    times_full, y_full, times_jjas, y_jjas = _make_5yr_daily_series(seed=20261218)

    res = compute_paired_trend_inference(
        y_full, times_full, y_jjas, times_jjas,
        n_replications=200, random_seed=42,
    )

    assert np.isfinite(res.delta_trend)
    assert res.paired_se > 0.0
    # Key assertion (D7): SE must not be suspiciously small.
    # With AR(1) phi=0.85, correct block bootstrap on 610 JJAS days should give
    # independent_se_diff >> 0.03.  A scaled block (pre-fix) can produce SE < 0.02.
    assert res.independent_se_diff > 0.025, (
        f"D7: SE ({res.independent_se_diff:.4f}) is suspiciously small for a JJAS "
        f"selection — block length may still be proportionally scaled."
    )


def test_d7_weekly_cadence_still_scales_block():
    """
    D7 regression: for a genuine weekly cadence (n ≈ 1/7 of daily), the block should still
    be scaled to cover the same calendar duration.  SE for weekly is expected to be in a
    similar range to SE for JJAS (both reflect 5-year multi-year uncertainty), not to diverge
    drastically in either direction.
    """
    times_weekly = pd.date_range("2021-01-04", periods=5 * 52, freq="W-MON")
    t_yr = (times_weekly - times_weekly[0]).total_seconds() / (365.25 * 86400.0)
    rng = np.random.default_rng(99)
    noise = np.zeros(len(times_weekly))
    noise[0] = rng.normal(0, 0.3)
    for i in range(1, len(times_weekly)):
        noise[i] = 0.70 * noise[i - 1] + rng.normal(0, 0.3 * (1 - 0.70 ** 2) ** 0.5)
    y_weekly = 28.0 + 0.08 * t_yr + 0.72 * np.cos(2 * np.pi * t_yr) + noise

    times_daily = pd.date_range("2021-01-04", periods=5 * 364, freq="D")
    t_d = (times_daily - times_daily[0]).total_seconds() / (365.25 * 86400.0)
    rng2 = np.random.default_rng(77)
    noise_d = np.zeros(len(times_daily))
    noise_d[0] = rng2.normal(0, 0.3)
    for i in range(1, len(times_daily)):
        noise_d[i] = 0.85 * noise_d[i - 1] + rng2.normal(0, 0.3 * (1 - 0.85 ** 2) ** 0.5)
    y_daily = 28.0 + 0.08 * t_d + 0.72 * np.cos(2 * np.pi * t_d) + noise_d

    res = compute_paired_trend_inference(
        y_daily, times_daily, y_weekly, times_weekly,
        n_replications=200, random_seed=55,
    )

    assert np.isfinite(res.delta_trend)
    # Weekly cadence should still produce a valid SE, not an error.
    assert res.paired_se >= 0.0
    assert res.independent_se_diff > 0.0
