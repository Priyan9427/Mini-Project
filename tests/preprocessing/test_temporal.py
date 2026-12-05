"""
Tests for temporal extraction, study period filtering, and cadence preservation.
"""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.config.settings import StudyPeriod
from oceanx.oceanx_engine.ingestion.validation import CoordinateError
from oceanx.oceanx_engine.preprocessing.temporal import (
    aggregate_temporal_resolution,
    extract_temporal_subset,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_temporal_subset_extraction():
    # Dataset spanning 10 days in 2021
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=10)
    period = StudyPeriod(start_date="2021-01-03", end_date="2021-01-07")
    subset = extract_temporal_subset(ds, period, check_cadence=True)

    assert len(subset.time) == 5
    assert pd.to_datetime(subset.time.values[0]).strftime("%Y-%m-%d") == "2021-01-03"
    assert pd.to_datetime(subset.time.values[-1]).strftime("%Y-%m-%d") == "2021-01-07"


def test_empty_temporal_range_raises():
    ds = create_synthetic_oisst_dataset(start_date="2021-01-01", num_days=5)
    # Requesting dates in 2024 from a 2021 dataset
    period = StudyPeriod(start_date="2024-01-01", end_date="2024-12-31")
    with pytest.raises(CoordinateError, match="No observations found within study period"):
        extract_temporal_subset(ds, period)


def test_cadence_check_detects_gap():
    times = [
        np.datetime64("2021-01-01T12:00:00"),
        np.datetime64("2021-01-02T12:00:00"),
        np.datetime64("2021-01-04T12:00:00"),  # Missing Jan 03
    ]
    ds = create_synthetic_oisst_dataset(num_days=3)
    ds = ds.assign_coords(time=times)
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-10")

    with pytest.raises(CoordinateError, match="missing daily observation.*2021-01-03"):
        extract_temporal_subset(ds, period, check_cadence=True)


@pytest.mark.parametrize(
    "end_ts_str",
    [
        "2025-12-31T00:00:00",
        "2025-12-31T12:00:00",
        "2025-12-31T23:59:59",
    ],
)
def test_extract_temporal_subset_inclusive_calendar_boundaries(end_ts_str: str):
    """
    Study period [2021-01-01, 2025-12-31] corresponds to [2021-01-01 00:00:00, 2026-01-01 00:00:00):
    - pre-start observation excluded
    - exact start 2021-01-01 00:00:00 included
    - 2025-12-31 at 00:00:00, 12:00:00, and 23:59:59 included
    - post-end 2026-01-01 00:00:00 excluded
    """
    times = pd.to_datetime([
        "2020-12-31T23:59:59",
        "2021-01-01T00:00:00",
        "2025-12-30T12:00:00",
        end_ts_str,
        "2026-01-01T00:00:00",
    ])
    ds = xr.Dataset(
        data_vars={"sst": (("time", "lat", "lon"), np.array([[[99.0]], [[27.0]], [[28.0]], [[29.0]], [[99.0]]]))},
        coords={"time": times, "lat": [10.125], "lon": [85.125]},
    )
    period = StudyPeriod(start_date="2021-01-01", end_date="2025-12-31")

    subset = extract_temporal_subset(ds, period, check_cadence=False)
    extracted = [pd.Timestamp(t).isoformat() for t in subset.time.values]

    assert extracted == [
        "2021-01-01T00:00:00",
        "2025-12-30T12:00:00",
        end_ts_str,
    ]
    assert np.all(subset["sst"].values < 50.0)


@pytest.mark.parametrize(
    "end_ts_str",
    [
        "2025-12-31T00:00:00",
        "2025-12-31T12:00:00",
        "2025-12-31T23:59:59",
    ],
)
def test_weekly_aggregation_end_date_inclusive_and_leakage_free(end_ts_str: str):
    """
    Weekly W-MON aggregation over [2025-12-22, 2025-12-31] must include Dec 31
    at 00:00:00, 12:00:00, and 23:59:59 while excluding pre-start and 2026-01-01 00:00:00.
    """
    week1 = pd.date_range("2025-12-22T12:00:00", "2025-12-28T12:00:00", freq="D")
    times = pd.DatetimeIndex(
        [pd.Timestamp("2025-12-21T23:59:59")]
        + list(week1)
        + [
            pd.Timestamp("2025-12-29T12:00:00"),
            pd.Timestamp("2025-12-30T12:00:00"),
            pd.Timestamp(end_ts_str),
            pd.Timestamp("2026-01-01T00:00:00"),
        ]
    )
    # Contaminant 999.0 before start (2025-12-21) and at exclusive bound (2026-01-01 00:00:00)
    vals = np.array([999.0] + [28.0] * len(week1) + [28.0, 28.2, 29.0, 999.0], dtype=np.float64)
    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), vals[:, None, None]),
            "geographic_ocean_mask": (("lat", "lon"), np.array([[True]])),
        },
        coords={"time": times, "lat": [10.125], "lon": [85.125]},
    )
    period = StudyPeriod(start_date="2025-12-22", end_date="2025-12-31")

    agg = aggregate_temporal_resolution(ds, target_freq="weekly", study_period=period, min_valid_frac=0.50)

    assert len(agg.time) == 2
    assert pd.Timestamp(agg.time.values[0]).strftime("%Y-%m-%d") == "2025-12-22"
    assert pd.Timestamp(agg.time.values[1]).strftime("%Y-%m-%d") == "2025-12-29"
    # Initial day 2025-12-22..28 exact (no 2025-12-21 contaminant)
    assert float(agg["sst"].values[0, 0, 0]) == pytest.approx(28.0, rel=0.0, abs=1e-12)
    # Final partial week Dec 29-31 must include all 3 days: (28.0 + 28.2 + 29.0) / 3 = 28.4
    assert float(agg["sst"].values[1, 0, 0]) == pytest.approx(28.4, rel=0.0, abs=1e-12)
    assert agg.attrs["contributing_daily_observations_total"] == 10


@pytest.mark.parametrize(
    "end_ts_str",
    [
        "2025-12-31T00:00:00",
        "2025-12-31T12:00:00",
        "2025-12-31T23:59:59",
    ],
)
def test_monthly_aggregation_end_date_inclusive_and_leakage_free(end_ts_str: str):
    """
    Monthly MS aggregation over [2025-12-01, 2025-12-31] must include 2025-12-01 00:00:00
    and Dec 31 (00:00:00, 12:00:00, 23:59:59) while excluding pre-start and 2026-01-01 00:00:00.
    """
    dec_1_to_30 = pd.DatetimeIndex(
        [pd.Timestamp("2025-12-01T00:00:00")]
        + list(pd.date_range("2025-12-02T12:00:00", "2025-12-30T12:00:00", freq="D"))
    )
    times = pd.DatetimeIndex(
        [pd.Timestamp("2025-11-30T23:59:59")]
        + list(dec_1_to_30)
        + [pd.Timestamp(end_ts_str), pd.Timestamp("2026-01-01T00:00:00")]
    )
    # 30 days at 28.0 C + final day Dec 31 at 31.1 C -> exact 31-day mean = 28.1 C
    vals = np.array([999.0] + [28.0] * len(dec_1_to_30) + [31.1, 999.0], dtype=np.float64)
    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), vals[:, None, None]),
            "geographic_ocean_mask": (("lat", "lon"), np.array([[True]])),
        },
        coords={"time": times, "lat": [10.125], "lon": [85.125]},
    )
    period = StudyPeriod(start_date="2025-12-01", end_date="2025-12-31")

    agg = aggregate_temporal_resolution(ds, target_freq="monthly", study_period=period, min_valid_frac=0.50)

    assert len(agg.time) == 1
    assert pd.Timestamp(agg.time.values[0]).strftime("%Y-%m-%d") == "2025-12-01"
    assert float(agg["sst"].values[0, 0, 0]) == pytest.approx(28.1, rel=0.0, abs=1e-12)
    assert agg.attrs["contributing_daily_observations_total"] == 31


def test_weekly_aggregation_boundary_start_date_and_tz_aware():
    """
    Verify exact start_date 00:00:00 inclusion (with pre-start exclusion) and
    timezone-aware UTC coordinate handling across inclusive boundaries.
    """
    times = pd.DatetimeIndex([
        pd.Timestamp("2020-12-31T23:59:59", tz="UTC"),
        pd.Timestamp("2021-01-01T00:00:00", tz="UTC"),
        pd.Timestamp("2021-01-02T12:00:00", tz="UTC"),
        pd.Timestamp("2021-01-03T23:59:59", tz="UTC"),
        pd.Timestamp("2021-01-04T00:00:00", tz="UTC"),
    ])
    da = xr.DataArray(
        np.array([999.0, 26.0, 28.0, 30.0, 999.0], dtype=np.float64),
        dims=["time"],
        coords={"time": times},
    )
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-03")

    agg = aggregate_temporal_resolution(da, target_freq="weekly", study_period=period, min_valid_frac=0.50)
    assert len(agg.time) == 1
    assert float(agg.values[0]) == pytest.approx(28.0, rel=0.0, abs=1e-12)
