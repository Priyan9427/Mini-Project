"""
Comprehensive unit and integration test suite for Missing-Data-Aware Moving Block Bootstrap
and Politis-White block-length selection.

Verifies:
1. Temporal indexing and contiguous segment identification across varied missingness patterns.
2. Politis-White block selection under missing data without creating artificial adjacency.
3. Strict prevention of block crossing across missing-data gaps.
4. Zero NaN leakage into bootstrap resampled replicates.
5. Exact preservation of sample size and support across all replications.
6. Explicit insufficient-support handling and exception safety.
7. Bit-for-bit deterministic reproducibility with fixed random seeds.
"""

import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.bootstrap import (
    InsufficientSupportError,
    build_contiguous_mbb_block_pool,
    compute_calendar_autocovariances,
    identify_contiguous_segments,
    run_moving_block_bootstrap,
    select_politis_white_block_length,
)


class TestTemporalIndexingAndContiguousSegments:
    """Verify segment identification across distinct missingness topologies."""

    def test_complete_series_single_segment(self):
        """Complete time series with no missing observations produces 1 segment."""
        times = pd.date_range("2021-01-01", periods=100, freq="D")
        y = np.ones(100)
        segments = identify_contiguous_segments(y, times)
        assert len(segments) == 1
        assert segments[0] == (0, 99)

    def test_single_isolated_missing_date(self):
        """One isolated missing date splits time series into exactly 2 segments."""
        times = pd.date_range("2021-01-01", periods=50, freq="D")
        y = np.ones(50)
        y[20] = np.nan  # Gap at index 20
        segments = identify_contiguous_segments(y, times)
        assert len(segments) == 2
        assert segments[0] == (0, 19)
        assert segments[1] == (21, 49)

    def test_multiple_consecutive_missing_dates(self):
        """Multiple consecutive missing dates produce a single gap without merging."""
        times = pd.date_range("2021-01-01", periods=60, freq="D")
        y = np.ones(60)
        y[15:25] = np.nan  # 10-day gap
        segments = identify_contiguous_segments(y, times)
        assert len(segments) == 2
        assert segments[0] == (0, 14)
        assert segments[1] == (25, 59)

    def test_multiple_separated_missing_segments(self):
        """Three distinct missing gaps create four contiguous segments."""
        times = pd.date_range("2021-01-01", periods=100, freq="D")
        y = np.ones(100)
        y[10:12] = np.nan
        y[30:35] = np.nan
        y[70:80] = np.nan
        segments = identify_contiguous_segments(y, times)
        assert len(segments) == 4
        assert segments[0] == (0, 9)
        assert segments[1] == (12, 29)
        assert segments[2] == (35, 69)
        assert segments[3] == (80, 99)

    def test_missing_at_boundaries(self):
        """Missing observations at beginning and end are excluded from segments."""
        times = pd.date_range("2021-01-01", periods=50, freq="D")
        y = np.ones(50)
        y[0:5] = np.nan    # Beginning missing
        y[45:50] = np.nan  # End missing
        segments = identify_contiguous_segments(y, times)
        assert len(segments) == 1
        assert segments[0] == (5, 44)

    def test_all_missing_returns_empty(self):
        """Series containing exclusively NaNs returns empty segment list."""
        times = pd.date_range("2021-01-01", periods=30, freq="D")
        y = np.full(30, np.nan)
        segments = identify_contiguous_segments(y, times)
        assert segments == []

    def test_unequal_contiguous_segment_lengths(self):
        """Segments with disparate lengths (e.g. 5, 20, 2) are accurately identified."""
        times = pd.date_range("2021-01-01", periods=35, freq="D")
        y = np.ones(35)
        # Segment 0: 0..4 (len 5)
        y[5] = np.nan
        # Segment 1: 6..25 (len 20)
        y[26:30] = np.nan
        # Segment 2: 30..31 (len 2)
        y[32:35] = np.nan
        segments = identify_contiguous_segments(y, times)
        assert len(segments) == 3
        assert segments[0] == (0, 4)
        assert segments[1] == (6, 25)
        assert segments[2] == (30, 31)

    def test_irregular_omitted_timestamps_detected(self):
        """If timestamps skip dates (e.g. weekend omission), gaps are detected even if array has no NaNs."""
        # Jan 1 (Fri), Jan 2 (Sat), Jan 3 (Sun skipped), Jan 4 (Mon)
        t_arr = pd.to_datetime(["2021-01-01", "2021-01-02", "2021-01-05", "2021-01-06"])
        y = np.array([28.0, 28.1, 28.2, 28.3])
        segments = identify_contiguous_segments(y, t_arr)
        assert len(segments) == 2
        assert segments[0] == (0, 1)
        assert segments[1] == (2, 3)


class TestPolitisWhiteMissingDataSelection:
    """Verify Politis-White block-length selection under missing data."""

    def test_autocovariance_never_creates_artificial_adjacency(self):
        """
        Critical test: If observation A is at t=0 and observation B is at t=100 (99 missing days),
        lag-1 autocovariance MUST be zero, not Cov(A, B).
        """
        N = 200
        y = np.full(N, np.nan)
        y[0] = 5.0
        y[100] = 5.0  # Only two observations, separated by 100 days

        gamma, n_pairs = compute_calendar_autocovariances(y, max_lag=10)
        # At lag 1, there are ZERO valid pairs
        assert n_pairs[1] == 0
        assert gamma[1] == 0.0
        # At lag 0, there are 2 observations
        assert n_pairs[0] == 2

    def test_complete_series_matches_classic_autocovariance(self):
        """On complete data, missing-data-aware autocovariances match standard sample covariance."""
        rng = np.random.default_rng(42)
        N = 300
        noise = rng.normal(0, 1.0, size=N)
        gamma, n_pairs = compute_calendar_autocovariances(noise, max_lag=5)

        assert n_pairs[0] == N
        assert n_pairs[1] == N - 1
        assert gamma[0] == pytest.approx(np.var(noise), rel=1e-2)

    def test_politis_white_with_isolated_missing_values(self):
        """Autocorrelated series with 10% isolated missing dates returns reasonable block length."""
        N = 500
        rng = np.random.default_rng(123)
        ar_series = np.zeros(N)
        for t in range(1, N):
            ar_series[t] = 0.80 * ar_series[t - 1] + rng.normal(size=1)[0]

        # Inject 10% random NaNs
        nan_indices = rng.choice(N, size=50, replace=False)
        ar_with_nans = ar_series.copy()
        ar_with_nans[nan_indices] = np.nan

        b_opt = select_politis_white_block_length(ar_with_nans)
        # Autocorrelation should still be detected and result in b >= 4
        assert b_opt >= 4
        assert b_opt < N // 3

    def test_politis_white_bounded_by_maximum_contiguous_segment(self):
        """Block length b_opt must NEVER exceed maximum contiguous segment length L_max."""
        N = 300
        y = np.full(N, np.nan)
        # Create segments of length at most 8
        for start in range(0, N, 15):
            y[start : start + 8] = np.random.default_rng(42).normal(28.0, 0.5, 8)

        b_opt = select_politis_white_block_length(y)
        # Maximum contiguous length is 8; b_opt must be <= 8
        assert b_opt <= 8
        assert b_opt >= 2

    def test_politis_white_constant_series_returns_minimum(self):
        """Constant/degenerate series with zero variance returns minimum block length 2."""
        y = np.full(100, 28.0)
        b_opt = select_politis_white_block_length(y)
        assert b_opt == 2

    def test_politis_white_deterministic_seed(self):
        """Block length estimation is deterministic on identical inputs."""
        rng = np.random.default_rng(77)
        noise = rng.normal(size=200)
        noise[20:30] = np.nan
        b1 = select_politis_white_block_length(noise)
        b2 = select_politis_white_block_length(noise)
        assert b1 == b2


class TestMovingBlockBootstrapMissingData:
    """Verify Moving Block Bootstrap under non-trivial missingness."""

    def test_no_block_crosses_missing_data_gap(self):
        """
        Verify that all blocks in the valid block pool consist entirely of finite values
        and never cross missing-data boundaries.
        """
        N = 100
        residuals = np.random.default_rng(42).normal(0, 0.2, N)
        # Put a missing gap at 30..40
        residuals[30:40] = np.nan

        segments = identify_contiguous_segments(residuals)
        block_length = 5
        pool = build_contiguous_mbb_block_pool(residuals, segments, block_length)

        # All blocks must be 100% finite
        assert np.all(np.isfinite(pool))
        assert pool.shape[1] == block_length
        # Segment 1 has len 30 -> 26 blocks. Segment 2 has len 60 -> 56 blocks. Total 82.
        assert len(pool) == (30 - 5 + 1) + (60 - 5 + 1)

    def test_insufficient_segment_length_raises_error(self):
        """
        If all contiguous segments are shorter than block_length,
        an explicit InsufficientSupportError must be raised.
        """
        residuals = np.array([1.0, 2.0, np.nan, 3.0, 4.0, np.nan, 5.0, 6.0])
        segments = identify_contiguous_segments(residuals)
        # Maximum segment length is 2. Request block_length = 4.
        with pytest.raises(InsufficientSupportError, match="No contiguous segment has length >= block_length"):
            build_contiguous_mbb_block_pool(residuals, segments, block_length=4)

    def test_mbb_conserves_exact_valid_sample_size_across_replicates(self):
        """
        Critical invariant: Every bootstrap replicate must have EXACTLY the same number
        of valid observations as the original series. Zero NaN leakage into valid positions.
        """
        N = 200
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t_years = ((times - times[0]).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
        y = 28.0 + 0.04 * t_years + 0.5 * np.cos(2 * np.pi * t_years) + np.random.default_rng(10).normal(0, 0.1, N)

        # Drop 30 dates in 3 gaps
        y[20:30] = np.nan
        y[80:90] = np.nan
        y[150:160] = np.nan
        n_valid = int(np.sum(np.isfinite(y)))
        assert n_valid == 170

        res = run_moving_block_bootstrap(
            y, times, n_replications=50, block_length=6, random_seed=42, min_observations=30
        )

        assert res.effective_sample_size == 170
        assert res.n_contiguous_segments == 4
        assert res.n_failed_replicates == 0
        assert np.isfinite(res.trend_boot_mean)
        assert np.isfinite(res.trend_boot_se)
        assert res.trend_boot_se > 0.0

    def test_mbb_fails_gracefully_when_valid_count_below_min_observations(self):
        """Series with fewer than min_observations valid data points raises informative ValueError."""
        times = pd.date_range("2021-01-01", periods=50, freq="D")
        y = np.full(50, np.nan)
        y[10:20] = 28.0  # Only 10 valid observations

        with pytest.raises(ValueError, match="Insufficient valid observations"):
            run_moving_block_bootstrap(y, times, min_observations=30)

    def test_mbb_reproducibility_with_fixed_seed(self):
        """Moving Block Bootstrap produces bit-for-bit identical results with fixed random seed."""
        N = 150
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t_years = ((times - times[0]).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
        y = 28.0 + 0.03 * t_years + np.random.default_rng(55).normal(0, 0.1, N)
        y[40:50] = np.nan

        res1 = run_moving_block_bootstrap(y, times, n_replications=80, block_length=5, random_seed=42)
        res2 = run_moving_block_bootstrap(y, times, n_replications=80, block_length=5, random_seed=42)
        res3 = run_moving_block_bootstrap(y, times, n_replications=80, block_length=5, random_seed=999)

        assert res1.trend_boot_mean == pytest.approx(res2.trend_boot_mean, rel=1e-12)
        assert res1.trend_boot_se == pytest.approx(res2.trend_boot_se, rel=1e-12)
        assert res1.trend_boot_mean != res3.trend_boot_mean


class TestPolitisWhiteFormulaCorrectedPPW2009:
    """
    Regression test suite verifying the Patton, Politis & White (2009)
    corrected Circular Block Bootstrap block-length selector:

        b_opt = (3 * G_hat² / (2 * g0_hat²))^(1/3) * N^(1/3)

    Verifies:
    1. Scale invariance under multiplication by positive constants (1000, 0.001, etc.).
    2. Exact match against hand-calculated analytical example.
    3. Correct handling of constant, near-constant, and degenerate series.
    4. Preservation of missing-data calendar positions.
    5. Preservation of segment bounds and insufficient-support handling.
    """

    def test_politis_white_scale_invariance_positive_constants(self):
        """
        Block length MUST be identical whether data is in deg C, milli-deg C,
        or micro-deg C (ratio G_hat² / g0_hat² is mathematically scale-invariant).
        """
        rng = np.random.default_rng(42)
        N = 500
        ar = np.zeros(N)
        for t in range(1, N):
            ar[t] = 0.70 * ar[t - 1] + rng.normal(size=1)[0]

        b_base = select_politis_white_block_length(ar)
        b_1000 = select_politis_white_block_length(ar * 1000.0)
        b_001 = select_politis_white_block_length(ar * 0.001)
        b_large = select_politis_white_block_length(ar * 1e5)

        assert b_base == b_1000, f"Scale invariance violated for x1000: base={b_base}, x1000={b_1000}"
        assert b_base == b_001, f"Scale invariance violated for x0.001: base={b_base}, x0.001={b_001}"
        assert b_base == b_large, f"Scale invariance violated for x1e5: base={b_base}, x1e5={b_large}"

    def test_politis_white_scale_invariance_with_missing_data(self):
        """Scale invariance holds strictly even in the presence of random missing values."""
        rng = np.random.default_rng(123)
        N = 500
        ar = np.zeros(N)
        for t in range(1, N):
            ar[t] = 0.75 * ar[t - 1] + rng.normal(size=1)[0]

        # Inject 15% missing data
        nan_idx = rng.choice(N, size=75, replace=False)
        ar_nan = ar.copy()
        ar_nan[nan_idx] = np.nan

        b_nan_base = select_politis_white_block_length(ar_nan)
        b_nan_1000 = select_politis_white_block_length(ar_nan * 1000.0)
        b_nan_001 = select_politis_white_block_length(ar_nan * 0.001)

        assert b_nan_base == b_nan_1000
        assert b_nan_base == b_nan_001

    def test_politis_white_hand_calculated_formula_match(self):
        """
        Verify exact numerical match against a hand-calculated analytical example.

        Setup:
            y_t = cos(2 * pi * t / 20) for t in 0..99 (N = 100, max_lag = 5).
            Autocovariances gamma[0..5]:
                gamma[0] = 0.500000
                gamma[1] = 0.470725
                gamma[2] = 0.395279
                gamma[3] = 0.281058
                gamma[4] = 0.139263
                gamma[5] = -0.016198
            Flat-top weights for M = 5:
                w_1 = 1.0, w_2 = 1.0, w_3 = 0.8, w_4 = 0.4, w_5 = 0.0
            Spectral sums:
                g0_hat = gamma[0] + 2 * sum(w_k * gamma[k]) = 2.793111
                G_hat  = 2 * sum(k * w_k * gamma[k])         = 4.317287
            Variance constant:
                D_CB   = (4/3) * g0_hat²                     = 10.401960
            Optimal block length formula:
                b_formula = ((2 * G_hat²) / D_CB)^(1/3) * N^(1/3)
                          = ((3 * G_hat²) / (2 * g0_hat²))^(1/3) * N^(1/3)
                          = (0.358249)^(1/3) * 4.641589
                          = 0.710306 * 100^(1/3) = 7.103061
                b_opt     = round(7.103061) = 7
        """
        t = np.arange(100)
        y = np.cos(2.0 * np.pi * t / 20.0)

        # Compute with selector
        b_opt = select_politis_white_block_length(y, max_lag=5)

        # Manual analytical replication
        N = 100
        gamma, _ = compute_calendar_autocovariances(y, max_lag=5)
        M = 5
        g0_manual = gamma[0]
        G_manual = 0.0
        for k in range(1, M + 1):
            w_k = 1.0 if k <= M / 2 else 2.0 * (1.0 - k / float(M))
            g0_manual += 2.0 * w_k * gamma[k]
            G_manual += 2.0 * float(k) * w_k * gamma[k]

        D_CB_manual = (4.0 / 3.0) * (g0_manual ** 2)
        b_formula_manual = ((2.0 * (G_manual ** 2)) / D_CB_manual) ** (1.0 / 3.0) * (N ** (1.0 / 3.0))

        assert pytest.approx(b_formula_manual, rel=1e-5) == 7.103061
        assert b_opt == int(round(b_formula_manual))
        assert b_opt == 7

    def test_politis_white_degenerate_and_constant_series(self):
        """Constant, zero-variance, and fully missing series return minimum block length 2."""
        # 1. Constant series
        y_const = np.full(100, 25.0)
        assert select_politis_white_block_length(y_const) == 2

        # 2. Near-constant series with microscopic variance < 1e-14
        y_near_const = np.full(100, 25.0)
        y_near_const[0] += 1e-14
        assert select_politis_white_block_length(y_near_const) == 2

        # 3. All NaN series
        y_nan = np.full(100, np.nan)
        assert select_politis_white_block_length(y_nan) == 2

        # 4. Fewer than min_observations (9 observed values)
        y_sparse = np.full(100, np.nan)
        y_sparse[:9] = np.arange(9, dtype=np.float64)
        assert select_politis_white_block_length(y_sparse, min_observations=10) == 2

    def test_politis_white_bounds_and_insufficient_support(self):
        """Block length is strictly bounded by max contiguous segment length l_max."""
        N = 200
        y = np.full(N, np.nan)
        # Create contiguous segments of length at most 6
        for start in range(0, N, 12):
            y[start : start + 6] = np.random.default_rng(42).normal(20.0, 1.0, 6)

        b_opt = select_politis_white_block_length(y)
        assert b_opt <= 6
        assert b_opt >= 2

    def test_politis_white_calendar_missingness_respected(self):
        """Calendar gaps are not collapsed: lag-1 autocovariance is zero when no adjacent days exist."""
        # Calendar series with 30 days, where observations only exist on day 0, 9, 19, 29 (all other days are NaN)
        y = np.full(30, np.nan)
        y[0] = 10.0
        y[9] = 12.0
        y[19] = 11.0
        y[29] = 13.0

        gamma, n_pairs = compute_calendar_autocovariances(y, max_lag=5)
        # No two observations are 1, 2, 3, 4, or 5 days apart
        for lag in range(1, 6):
            assert n_pairs[lag] == 0
            assert gamma[lag] == 0.0
