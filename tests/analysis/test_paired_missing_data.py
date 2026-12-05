"""
Comprehensive unit and integration test suite for Synchronized Paired Moving Block Bootstrap
under missing data, unequal missingness, and multi-scale temporal cadences.

Verifies:
1. Identical series comparison under missing data yields Delta = 0, Paired SE ~ 0, Corr = 1.0.
2. Common temporal support intersection correctly identifies mutually valid observations.
3. Unequal missingness tracking and effective paired sample size reporting.
4. Synchronized block resampling preserves mutual covariance and reduces paired SE.
5. Detection and explicit rejection of non-overlapping or mismatched timestamps.
6. Multi-scale pairing between daily and weekly series under missingness.
7. Insufficient paired support raises informative errors without silent fallback.
8. Deterministic reproducibility with fixed random seeds.
"""

import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.bootstrap import InsufficientSupportError
from oceanx.oceanx_engine.analysis.paired import (
    compute_paired_trend_inference,
    find_common_temporal_support,
)


class TestCommonTemporalSupport:
    """Verify common support identification and unequal missingness handling."""

    def test_identical_complete_support(self):
        """When both series have complete data, common support matches full length."""
        times = pd.date_range("2021-01-01", periods=100, freq="D")
        y_A = np.ones(100)
        y_B = np.ones(100) * 2.0

        val_A, val_B, c_times = find_common_temporal_support(y_A, times, y_B, times)
        assert len(val_A) == 100
        assert len(val_B) == 100
        assert len(c_times) == 100

    def test_unequal_missingness_intersection(self):
        """
        Series A missing at 10..20 (11 dates).
        Series B missing at 15..25 (11 dates).
        Mutual missingness is 10..25 (16 dates).
        Common support must have exactly 100 - 16 = 84 dates.
        """
        times = pd.date_range("2021-01-01", periods=100, freq="D")
        y_A = np.ones(100)
        y_B = np.ones(100) * 2.0

        y_A[10:21] = np.nan
        y_B[15:26] = np.nan

        val_A, val_B, c_times = find_common_temporal_support(y_A, times, y_B, times)
        assert len(val_A) == 84
        assert len(val_B) == 84
        assert len(c_times) == 84
        assert not np.any(np.isnan(val_A))
        assert not np.any(np.isnan(val_B))

    def test_non_overlapping_date_ranges_raises_error(self):
        """Timestamps with zero intersection raise ValueError."""
        times_A = pd.date_range("2021-01-01", periods=50, freq="D")
        times_B = pd.date_range("2022-01-01", periods=50, freq="D")
        y_A = np.ones(50)
        y_B = np.ones(50)

        with pytest.raises(ValueError, match="No overlapping timestamps found"):
            find_common_temporal_support(y_A, times_A, y_B, times_B)


class TestSynchronizedPairedBootstrap:
    """Verify Paired Moving Block Bootstrap under varied missingness conditions."""

    def test_paired_identical_series_with_missing_data(self):
        """
        Comparing a series to itself with 20% missing dates MUST yield:
        Delta_trend = 0.0, Paired SE ~ 0.0, and Correlation = 1.0.
        """
        N = 250
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t_years = ((times - times[0]).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
        y = 28.0 + 0.035 * t_years + 0.6 * np.cos(2 * np.pi * t_years) + np.random.default_rng(42).normal(0, 0.1, N)

        # Inject missing data
        y[30:50] = np.nan
        y[120:140] = np.nan

        res = compute_paired_trend_inference(
            series_baseline=y,
            timestamps_baseline=times,
            series_alternative=y,
            timestamps_alternative=times,
            n_replications=80,
            random_seed=42,
            min_observations=30,
        )

        assert res.delta_trend == pytest.approx(0.0, abs=1e-12)
        assert res.paired_se == pytest.approx(0.0, abs=1e-8)
        assert res.correlation == pytest.approx(1.0, abs=1e-4)
        assert res.effective_paired_sample_size == 210

    def test_paired_covariance_reduces_uncertainty_under_missingness(self):
        """
        Shared disturbance creates positive covariance even with 15% missing observations,
        guaranteeing SE_paired < SE_independent.
        """
        N = 730
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t_years = ((times - times[0]).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)

        rng = np.random.default_rng(123)
        shared_noise = rng.normal(0, 0.25, size=N)
        signal = 28.0 + 0.040 * t_years + 0.7 * np.cos(2 * np.pi * t_years)

        y_A = signal + shared_noise + rng.normal(0, 0.02, size=N)
        y_B = (signal + 0.005 * t_years) + shared_noise + rng.normal(0, 0.02, size=N)

        # Drop 15% dates
        n_missing = int(0.15 * N)
        nan_idx = rng.choice(N, size=n_missing, replace=False)
        y_A[nan_idx] = np.nan
        y_B[nan_idx] = np.nan

        res = compute_paired_trend_inference(
            series_baseline=y_A,
            timestamps_baseline=times,
            series_alternative=y_B,
            timestamps_alternative=times,
            n_replications=100,
            random_seed=123,
            min_observations=30,
        )

        assert res.delta_trend == pytest.approx(0.005, abs=0.004)
        assert res.correlation > 0.75
        assert res.covariance > 0.0
        # Paired SE is significantly smaller than independent SE
        assert res.paired_se < res.independent_se_diff * 0.70
        assert res.effective_paired_sample_size == N - n_missing

    def test_unequal_missingness_between_representations(self):
        """
        Series A missing at 20..30 (10 days).
        Series B missing at 80..95 (15 days).
        Common support is 200 - 25 = 175 days.
        Paired inference executes on the 175 mutually valid days.
        """
        N = 200
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t_years = ((times - times[0]).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)

        rng = np.random.default_rng(88)
        common_noise = rng.normal(0, 0.2, size=N)
        signal = 28.0 + 0.04 * t_years + common_noise
        y_A = signal.copy()
        y_B = signal.copy()

        # Unequal missingness
        y_A[20:30] = np.nan
        y_B[80:95] = np.nan

        res = compute_paired_trend_inference(
            y_A, times, y_B, times,
            n_replications=80, random_seed=88, min_observations=30
        )

        assert res.effective_paired_sample_size == 175
        assert res.delta_trend == pytest.approx(0.0, abs=1e-8)
        assert res.correlation == pytest.approx(1.0, abs=1e-4)

    def test_insufficient_paired_support_raises_error(self):
        """
        When common valid observations fall below min_observations,
        raises explicit ValueError without silent fallback.
        """
        N = 100
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        y_A = np.full(N, np.nan)
        y_B = np.full(N, np.nan)

        # Only 5 common valid days
        y_A[10:15] = 28.0
        y_B[10:15] = 28.0

        with pytest.raises(ValueError, match="Insufficient common paired observations"):
            compute_paired_trend_inference(
                y_A, times, y_B, times, min_observations=30
            )

    def test_paired_multiscale_with_missing_dates(self):
        """Multi-scale pairing between daily (N=364) and weekly (N=52) with 20 missing daily dates."""
        times_daily = pd.date_range("2021-01-04", periods=364, freq="D")
        times_weekly = pd.date_range("2021-01-04", periods=52, freq="W-MON")

        t_daily = ((times_daily - times_daily[0]).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)
        t_weekly = ((times_weekly - times_weekly[0]).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)

        rng = np.random.default_rng(999)
        y_daily = 28.0 + 0.04 * t_daily + 0.5 * np.cos(2 * np.pi * t_daily) + rng.normal(0, 0.15, 364)
        y_weekly = 28.0 + 0.04 * t_weekly + 0.5 * np.cos(2 * np.pi * t_weekly) + rng.normal(0, 0.08, 52)

        # Drop 20 daily dates
        y_daily[50:70] = np.nan

        res = compute_paired_trend_inference(
            series_baseline=y_daily,
            timestamps_baseline=times_daily,
            series_alternative=y_weekly,
            timestamps_alternative=times_weekly,
            n_replications=80,
            random_seed=999,
            min_observations=30,
        )

        assert np.isfinite(res.delta_trend)
        assert res.paired_se > 0.0
        assert res.paired_ci_95_lower <= res.delta_trend <= res.paired_ci_95_upper
        assert res.effective_paired_sample_size == 52

    def test_paired_bootstrap_determinism(self):
        """Paired bootstrap produces bit-for-bit identical results with fixed seed."""
        N = 150
        times = pd.date_range("2021-01-01", periods=N, freq="D")
        t_years = ((times - times[0]).total_seconds() / (365.25 * 86400.0)).to_numpy(dtype=np.float64)

        rng = np.random.default_rng(42)
        y_A = 28.0 + 0.04 * t_years + rng.normal(0, 0.1, N)
        y_B = 28.0 + 0.045 * t_years + rng.normal(0, 0.1, N)
        y_A[20:30] = np.nan

        res1 = compute_paired_trend_inference(y_A, times, y_B, times, n_replications=50, random_seed=42)
        res2 = compute_paired_trend_inference(y_A, times, y_B, times, n_replications=50, random_seed=42)
        res3 = compute_paired_trend_inference(y_A, times, y_B, times, n_replications=50, random_seed=1234)

        assert res1.delta_trend == pytest.approx(res2.delta_trend, rel=1e-12)
        assert res1.paired_se == pytest.approx(res2.paired_se, rel=1e-12)
        assert res1.paired_se != res3.paired_se
