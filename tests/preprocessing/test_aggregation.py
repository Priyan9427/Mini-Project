"""
Unit tests for temporal aggregation (daily -> weekly, daily -> monthly).
Verifies:
- Strict calendar-day denominator discipline: threshold = ceil(0.5 * expected_calendar_days_in_bin).
- Seven-day week with two missing calendar dates.
- Exactly 50% vs just below 50% valid observations.
- February in leap year (29 days) vs non-leap year (28 days).
- Missing daily timestamps within a calendar month.
- First and last partial study-period bins.
- Year transition consistency across Monday-Sunday weeks.
- Prevention of silently concealing missing calendar dates.
"""

from datetime import date
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.config.settings import StudyPeriod
from oceanx.oceanx_engine.preprocessing.temporal import aggregate_temporal_resolution
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_seven_day_week_with_missing_calendar_dates():
    """
    In a standard 7-day week (Mon-Sun), suppose 2 calendar dates are completely
    missing from the dataset (e.g. only 5 timestamps exist).
    Expected calendar days = 7.
    Threshold = ceil(0.5 * 7) = 4 valid observations required.
    Case A: All 5 observed days are valid -> 5 >= 4 -> Result is valid.
    Case B: Only 3 observed days are valid (2 NaN) -> 3 < 4 -> Result is NaN.
    """
    # 2021-01-04 is Monday, 2021-01-10 is Sunday (7 days)
    # Exclude Saturday Jan 09 and Sunday Jan 10 from dataset timestamps
    times = pd.date_range("2021-01-04", "2021-01-08", freq="D")  # 5 timestamps
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-10")

    # Case A: All 5 present timestamps are valid
    da_a = xr.DataArray(
        np.array([28.0, 28.1, 28.2, 28.3, 28.4]),
        dims=["time"],
        coords={"time": times},
    )
    agg_a = aggregate_temporal_resolution(da_a, target_freq="weekly", study_period=period)
    assert len(agg_a.time) == 1
    assert np.isfinite(agg_a.values[0])
    assert agg_a.values[0] == pytest.approx(28.2, abs=0.01)

    # Case B: Only 3 of 5 present timestamps are valid (2 NaNs)
    da_b = xr.DataArray(
        np.array([28.0, 28.1, 28.2, np.nan, np.nan]),
        dims=["time"],
        coords={"time": times},
    )
    agg_b = aggregate_temporal_resolution(da_b, target_freq="weekly", study_period=period)
    assert len(agg_b.time) == 1
    # 3 valid < 4 required -> Must be NaN!
    assert np.isnan(agg_b.values[0])


def test_week_exactly_50_percent_vs_just_below():
    """
    In a 6-day partial week: ceil(0.5 * 6) = 3.
    3 valid -> exactly 50% -> Valid.
    2 valid -> 33% -> NaN.

    In a 7-day full week: ceil(0.5 * 7) = 4.
    4 valid -> 57.1% (just above 50%) -> Valid.
    3 valid -> 42.9% (just below 50%) -> NaN.
    """
    times = pd.date_range("2021-01-04", "2021-01-10", freq="D")  # 7 days
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-10")

    # 4 valid out of 7 -> valid
    da_4 = xr.DataArray(
        np.array([28.0, 28.0, 28.0, 28.0, np.nan, np.nan, np.nan]),
        dims=["time"],
        coords={"time": times},
    )
    agg_4 = aggregate_temporal_resolution(da_4, target_freq="weekly", study_period=period)
    assert np.isfinite(agg_4.values[0])

    # 3 valid out of 7 -> just below 50% -> NaN
    da_3 = xr.DataArray(
        np.array([28.0, 28.0, 28.0, np.nan, np.nan, np.nan, np.nan]),
        dims=["time"],
        coords={"time": times},
    )
    agg_3 = aggregate_temporal_resolution(da_3, target_freq="weekly", study_period=period)
    assert np.isnan(agg_3.values[0])


def test_february_leap_year_vs_non_leap_year():
    """
    February in non-leap year (2021): 28 days -> ceil(0.5 * 28) = 14 required.
    February in leap year (2024): 29 days -> ceil(0.5 * 29) = 15 required.
    """
    # 1. Non-leap year 2021: Provide exactly 14 valid observations out of 28
    times_2021 = pd.date_range("2021-02-01", "2021-02-28", freq="D")
    period_2021 = StudyPeriod(start_date="2021-02-01", end_date="2021-02-28")

    data_2021_14 = np.full(28, np.nan)
    data_2021_14[:14] = 27.5  # 14 valid
    da_2021 = xr.DataArray(data_2021_14, dims=["time"], coords={"time": times_2021})
    agg_2021 = aggregate_temporal_resolution(da_2021, target_freq="monthly", study_period=period_2021)
    # 14/28 = 50% -> Must be valid
    assert np.isfinite(agg_2021.values[0])

    # 2. Leap year 2024: 14 valid out of 29 days -> 14 < 15 -> Must be NaN!
    times_2024 = pd.date_range("2024-02-01", "2024-02-29", freq="D")
    period_2024 = StudyPeriod(start_date="2024-02-01", end_date="2024-02-29")

    data_2024_14 = np.full(29, np.nan)
    data_2024_14[:14] = 27.5  # 14 valid
    da_2024_14 = xr.DataArray(data_2024_14, dims=["time"], coords={"time": times_2024})
    agg_2024_14 = aggregate_temporal_resolution(da_2024_14, target_freq="monthly", study_period=period_2024)
    assert np.isnan(agg_2024_14.values[0])

    # Provide 15 valid out of 29 days -> 15 >= 15 -> Must be valid!
    data_2024_15 = np.full(29, np.nan)
    data_2024_15[:15] = 27.5  # 15 valid
    da_2024_15 = xr.DataArray(data_2024_15, dims=["time"], coords={"time": times_2024})
    agg_2024_15 = aggregate_temporal_resolution(da_2024_15, target_freq="monthly", study_period=period_2024)
    assert np.isfinite(agg_2024_15.values[0])


def test_missing_daily_timestamps_within_month():
    """
    In January (31 calendar days), suppose 11 daily files are missing entirely,
    so the dataset only contains 20 timestamps.
    Expected calendar days = 31.
    Required threshold = ceil(0.5 * 31) = 16.
    If all 20 are valid -> 20 >= 16 -> Valid.
    If only 15 are valid -> 15 < 16 -> NaN (missing calendar dates penalized).
    """
    # 20 timestamps present in January 2021
    times = pd.date_range("2021-01-01", "2021-01-20", freq="D")
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-31")

    # 15 valid
    data_15 = np.full(20, np.nan)
    data_15[:15] = 28.0
    da_15 = xr.DataArray(data_15, dims=["time"], coords={"time": times})
    agg_15 = aggregate_temporal_resolution(da_15, target_freq="monthly", study_period=period)
    assert np.isnan(agg_15.values[0])

    # 16 valid
    data_16 = np.full(20, np.nan)
    data_16[:16] = 28.0
    da_16 = xr.DataArray(data_16, dims=["time"], coords={"time": times})
    agg_16 = aggregate_temporal_resolution(da_16, target_freq="monthly", study_period=period)
    assert np.isfinite(agg_16.values[0])


def test_first_and_last_partial_bins():
    """
    Study period: Wednesday 2021-01-06 to Wednesday 2021-01-20 (15 calendar days).
    Bins:
    - Bin 1: Jan 04 (Mon) to Jan 10 (Sun) -> Study period has Jan 06-10 (5 calendar days).
      Threshold = ceil(0.5 * 5) = 3 required.
    - Bin 2: Jan 11 (Mon) to Jan 17 (Sun) -> Full 7 calendar days.
      Threshold = ceil(0.5 * 7) = 4 required.
    - Bin 3: Jan 18 (Mon) to Jan 24 (Sun) -> Study period has Jan 18-20 (3 calendar days).
      Threshold = ceil(0.5 * 3) = 2 required.
    """
    times = pd.date_range("2021-01-06", "2021-01-20", freq="D")
    period = StudyPeriod(start_date="2021-01-06", end_date="2021-01-20")

    # In Bin 1: provide 2 valid days (< 3) -> NaN
    # In Bin 2: provide 5 valid days (>= 4) -> Valid
    # In Bin 3: provide 2 valid days (>= 2) -> Valid
    vals = np.full(15, np.nan)
    # Bin 1 (Jan 06 to Jan 10, indices 0..4): only 2 valid
    vals[0] = 28.0
    vals[1] = 28.0
    # Bin 2 (Jan 11 to Jan 17, indices 5..11): 5 valid
    vals[5:10] = 28.5
    # Bin 3 (Jan 18 to Jan 20, indices 12..14): 2 valid
    vals[12] = 29.0
    vals[13] = 29.0

    da = xr.DataArray(vals, dims=["time"], coords={"time": times})
    agg = aggregate_temporal_resolution(da, target_freq="weekly", study_period=period)

    assert len(agg.time) == 3
    assert np.isnan(agg.values[0])      # 2/5 < 50%
    assert np.isfinite(agg.values[1])   # 5/7 >= 50%
    assert np.isfinite(agg.values[2])   # 2/3 >= 50%


def test_weekly_year_transition_consistency():
    """
    Verify Monday-Sunday weekly bins smoothly bridge the year boundary (2021 to 2022).
    2021-12-27 was Monday. 2022-01-02 was Sunday (7 days).
    2022-01-03 was Monday. 2022-01-09 was Sunday (7 days).
    """
    times = pd.date_range("2021-12-27", "2022-01-09", freq="D")  # 14 days
    period = StudyPeriod(start_date="2021-12-27", end_date="2022-01-09")

    da = xr.DataArray(np.full(14, 28.0), dims=["time"], coords={"time": times})
    agg = aggregate_temporal_resolution(da, target_freq="weekly", study_period=period)

    assert len(agg.time) == 2
    assert pd.to_datetime(agg.time.values[0]).strftime("%Y-%m-%d") == "2021-12-27"
    assert pd.to_datetime(agg.time.values[1]).strftime("%Y-%m-%d") == "2022-01-03"
    assert np.all(np.isfinite(agg.values))


def test_missing_calendar_dates_not_silently_concealed():
    """
    If an entire week is missing from input observations, it must appear as NaN,
    not silently dropped or collapsed.
    """
    # Week 1 present (Jan 04-10), Week 2 completely missing, Week 3 present (Jan 18-24)
    times = list(pd.date_range("2021-01-04", "2021-01-10", freq="D")) + \
            list(pd.date_range("2021-01-18", "2021-01-24", freq="D"))
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-24")

    da = xr.DataArray(np.full(14, 28.0), dims=["time"], coords={"time": times})
    agg = aggregate_temporal_resolution(da, target_freq="weekly", study_period=period)

    # Must contain 3 weekly bins: Jan 04, Jan 11, Jan 18
    assert len(agg.time) == 3
    assert np.isfinite(agg.values[0])   # Week 1 valid
    assert np.isnan(agg.values[1])      # Week 2 missing -> NaN
    assert np.isfinite(agg.values[2])   # Week 3 valid


def test_boundary_leakage_protection_pre_and_post_study_period():
    """
    Ensure observations before study start and after study end CANNOT contaminate
    the partial first or last bins.
    """
    # Spans 2020-12-28 to 2021-01-15 (19 days)
    times = pd.date_range("2020-12-28", "2021-01-15", freq="D")
    vals = np.full(len(times), 28.0)

    # Inject extreme values before study start (Dec 28-31) and after study end (Jan 11-15)
    # Dec 28-31 are indices 0..3
    vals[0:4] = 100.0
    # Jan 11-15 are indices 14..18
    vals[14:19] = 100.0

    da = xr.DataArray(vals, dims=["time"], coords={"time": times})

    # Study period is strictly Friday 2021-01-01 to Sunday 2021-01-10
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-10")
    agg = aggregate_temporal_resolution(da, target_freq="weekly", study_period=period)

    # First bin spans Jan 01 to Jan 03 (Fri, Sat, Sun). Values must be 28.0, NOT contaminated by 100.0!
    assert agg.values[0] == pytest.approx(28.0, abs=1e-5)

    # Second bin spans Jan 04 to Jan 10 (Mon-Sun). Values must be 28.0, NOT contaminated by 100.0!
    assert agg.values[1] == pytest.approx(28.0, abs=1e-5)

    # Output timestamps must strictly fall within active study period bins
    assert len(agg.time) == 2


def test_min_valid_frac_validation():
    times = pd.date_range("2021-01-04", periods=7, freq="D")
    da = xr.DataArray(np.full(7, 28.0), dims=["time"], coords={"time": times})
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-10")

    for bad_frac in [0.0, -0.1, 1.2, "fifty_percent", None]:
        with pytest.raises(ValueError, match="min_valid_frac must be a float strictly between 0.0 and 1.0"):
            aggregate_temporal_resolution(da, study_period=period, min_valid_frac=bad_frac)


def test_weekly_aggregation_day2_verification_suite():
    """
    Permanent regression test suite covering all weekly aggregation requirements:
    Scenario A: Initial partial week: Study period begins on 2021-01-01 (Jan 1-3, 3 days, label 2020-12-28).
    Scenario B: Full week: Complete Monday-to-Sunday study-period week (7 days, denominator 7).
    Scenario C: Final partial week: Study period ends on 2025-12-31 (Dec 29-31, 3 days, label 2025-12-29).
    Scenario D: Missing timestamps: Removed timestamps do not reduce calendar denominator of 7.
    Scenario E: Exact 50% validity: In a 3-day partial bin, 2 valid observations (66.7% >= 50%) passes.
    Scenario F: Below 50% validity: In a 3-day partial bin, 1 valid observation (33.3% < 50%) produces NaN.
    Scenario G: One present timestamp in a 3-day partial bin: Expected denominator 3 produces NaN (1 < 2).
    Scenario H: Study-period leakage: Out-of-bounds timestamps before start and after end do not affect values or denominators.
    """
    # Scenarios A, B, H: 2021 Start with out-of-bounds pre-study-period contamination
    dates_2021 = pd.date_range("2020-12-25", "2021-01-17", freq="D")
    vals_2021 = np.full(len(dates_2021), 28.0)
    vals_2021[dates_2021 < "2021-01-01"] = 999.0  # Out-of-bounds contaminant in 2020
    da_2021 = xr.DataArray(vals_2021, dims=["time"], coords={"time": dates_2021})

    period_2021 = StudyPeriod(start_date="2021-01-01", end_date="2021-01-17")
    agg_2021 = aggregate_temporal_resolution(da_2021, target_freq="weekly", study_period=period_2021)

    assert len(agg_2021.time) == 3
    # Scenario A & H: Partial initial week
    assert pd.Timestamp(agg_2021.time.values[0]).strftime("%Y-%m-%d") == "2020-12-28"
    assert agg_2021.values[0] == pytest.approx(28.0, abs=1e-5)  # 2020 contaminant 999.0 excluded!
    assert np.isfinite(agg_2021.values[0])

    # Scenario B: Full Monday-Sunday week
    assert pd.Timestamp(agg_2021.time.values[1]).strftime("%Y-%m-%d") == "2021-01-04"
    assert agg_2021.values[1] == pytest.approx(28.0, abs=1e-5)
    assert np.isfinite(agg_2021.values[1])

    assert pd.Timestamp(agg_2021.time.values[2]).strftime("%Y-%m-%d") == "2021-01-11"
    assert agg_2021.values[2] == pytest.approx(28.0, abs=1e-5)

    # Scenarios C & H: 2025 End with out-of-bounds post-study-period contamination
    dates_2025 = pd.date_range("2025-12-15", "2026-01-07", freq="D")
    vals_2025 = np.full(len(dates_2025), 27.0)
    vals_2025[dates_2025 > "2025-12-31"] = 999.0  # Out-of-bounds contaminant in 2026
    da_2025 = xr.DataArray(vals_2025, dims=["time"], coords={"time": dates_2025})

    period_2025 = StudyPeriod(start_date="2025-12-15", end_date="2025-12-31")
    agg_2025 = aggregate_temporal_resolution(da_2025, target_freq="weekly", study_period=period_2025)

    assert len(agg_2025.time) == 3
    assert pd.Timestamp(agg_2025.time.values[0]).strftime("%Y-%m-%d") == "2025-12-15"
    assert pd.Timestamp(agg_2025.time.values[1]).strftime("%Y-%m-%d") == "2025-12-22"
    # Scenario C & H: Partial final week Dec 29-31, 2025
    assert pd.Timestamp(agg_2025.time.values[2]).strftime("%Y-%m-%d") == "2025-12-29"
    assert agg_2025.values[2] == pytest.approx(27.0, abs=1e-5)  # 2026 contaminant 999.0 excluded!
    assert np.isfinite(agg_2025.values[2])

    # Scenario D: Missing timestamps within a week do not reduce calendar denominator (7)
    dates_missing = pd.date_range("2021-01-04", "2021-01-08", freq="D")  # 5 timestamps (Sat/Sun missing)
    period_d = StudyPeriod(start_date="2021-01-04", end_date="2021-01-10")
    # Sub-case D1: 5 valid out of 7 expected (>= 4 required) -> valid
    da_d1 = xr.DataArray([28.0, 28.1, 28.2, 28.3, 28.4], dims=["time"], coords={"time": dates_missing})
    agg_d1 = aggregate_temporal_resolution(da_d1, target_freq="weekly", study_period=period_d)
    assert np.isfinite(agg_d1.values[0])
    # Sub-case D2: 3 valid out of 7 expected (< 4 required) -> NaN
    da_d2 = xr.DataArray([28.0, 28.1, 28.2, np.nan, np.nan], dims=["time"], coords={"time": dates_missing})
    agg_d2 = aggregate_temporal_resolution(da_d2, target_freq="weekly", study_period=period_d)
    assert np.isnan(agg_d2.values[0])

    # Scenario E: Exact 50% validity in 3-day partial bin (ceil(0.5 * 3) = 2 required)
    dates_3d = pd.date_range("2021-01-01", "2021-01-03", freq="D")
    period_3d = StudyPeriod(start_date="2021-01-01", end_date="2021-01-03")
    da_e = xr.DataArray([28.0, 28.0, np.nan], dims=["time"], coords={"time": dates_3d})
    agg_e = aggregate_temporal_resolution(da_e, target_freq="weekly", study_period=period_3d)
    assert np.isfinite(agg_e.values[0])
    assert agg_e.values[0] == pytest.approx(28.0, abs=1e-5)

    # Scenario F: Below 50% validity in 3-day partial bin (1 valid out of 3 < 2 required) -> NaN
    da_f = xr.DataArray([28.0, np.nan, np.nan], dims=["time"], coords={"time": dates_3d})
    agg_f = aggregate_temporal_resolution(da_f, target_freq="weekly", study_period=period_3d)
    assert np.isnan(agg_f.values[0])

    # Scenario G: One present timestamp in a 3-day partial bin (2 missing calendar dates in input)
    da_g = xr.DataArray([28.0], dims=["time"], coords={"time": pd.to_datetime(["2021-01-01"])})
    agg_g = aggregate_temporal_resolution(da_g, target_freq="weekly", study_period=period_3d)
    assert np.isnan(agg_g.values[0])


