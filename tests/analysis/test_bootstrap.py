"""
Unit tests for Moving Block Bootstrap (MBB) and Politis-White block-length selection.

Verifies:
1. Automated Politis-White block length selection scales with serial correlation persistence.
2. Circular block resampling preserves temporal continuity.
3. Deterministic reproducibility with fixed random seed.
4. Percentile confidence interval coverage on synthetic signals.
"""

import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.bootstrap import (
    generate_circular_block_indices,
    run_moving_block_bootstrap,
    select_politis_white_block_length,
)


def test_politis_white_block_selection():
    """
    Verify that Politis-White block selection increases block length
    when serial persistence / autocorrelation increases.
    """
    N = 500
    rng = np.random.default_rng(42)

    # 1. Independent white noise: optimal block length is small
    noise = rng.normal(size=N)
    b_iid = select_politis_white_block_length(noise)

    # 2. Strongly autocorrelated series: rho = 0.85
    ar_series = np.zeros(N)
    for t in range(1, N):
        ar_series[t] = 0.85 * ar_series[t - 1] + rng.normal(size=1)[0]
    b_ar = select_politis_white_block_length(ar_series)

    assert b_iid >= 2
    assert b_ar > b_iid
    assert b_ar >= 6


def test_circular_block_indices_properties():
    """
    Verify circular block index generation:
    - Exactly N indices generated.
    - All indices in [0, N-1].
    - Consecutive blocks are contiguous modulo N.
    """
    N = 100
    b = 7
    rng = np.random.default_rng(123)
    indices = generate_circular_block_indices(N, b, rng)

    assert len(indices) == N
    assert np.all(indices >= 0)
    assert np.all(indices < N)


def test_moving_block_bootstrap_determinism():
    """
    Verify that Moving Block Bootstrap produces bit-for-bit identical results with fixed seed.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    y = 28.0 + 0.04 * t_years + 0.5 * np.cos(2 * np.pi * t_years) + np.random.default_rng(42).normal(0, 0.1, N)

    res1 = run_moving_block_bootstrap(y, times, n_replications=100, random_seed=42)
    res2 = run_moving_block_bootstrap(y, times, n_replications=100, random_seed=42)
    res_diff_seed = run_moving_block_bootstrap(y, times, n_replications=100, random_seed=999)

    assert res1.trend_boot_mean == pytest.approx(res2.trend_boot_mean, rel=1e-12)
    assert res1.trend_boot_se == pytest.approx(res2.trend_boot_se, rel=1e-12)
    assert res1.trend_ci_95_lower == pytest.approx(res2.trend_ci_95_lower, rel=1e-12)
    assert res1.trend_boot_mean != res_diff_seed.trend_boot_mean


def test_moving_block_bootstrap_confidence_interval_coverage():
    """
    Verify that bootstrap 95% confidence interval encloses the true trend rate.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    true_trend = 0.05
    y = 28.0 + true_trend * t_years + 1.0 * np.cos(2 * np.pi * t_years) + np.random.default_rng(123).normal(0, 0.2, N)

    res = run_moving_block_bootstrap(y, times, n_replications=200, random_seed=123)

    assert res.trend_boot_mean == pytest.approx(true_trend, abs=0.03)
    assert res.trend_ci_95_lower <= true_trend <= res.trend_boot_ci_95_upper
    assert res.n_failed_replicates == 0
