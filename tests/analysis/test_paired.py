"""
Unit tests for paired statistical inference and covariance preservation.

Verifies:
1. Paired standard error correctly accounts for Cov(beta_A, beta_B) > 0, yielding
   SE_paired < SE_independent.
2. Multi-scale paired resampling smoothly synchronizes daily and aggregated weekly cadences.
3. Identical representation comparison recovers Delta = 0.0 with near-zero paired SE and Corr ~ 1.0.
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
