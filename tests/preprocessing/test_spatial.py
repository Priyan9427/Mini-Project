"""
Tests for spatial extraction, coordinate direction handling, and area weighting.
"""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.config.settings import BoundingBox
from oceanx.oceanx_engine.ingestion.validation import CoordinateError
from oceanx.oceanx_engine.preprocessing.spatial import (
    extract_spatial_subset,
    calculate_cell_weights,
    compute_spatial_mean,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_spatial_extraction_ascending_lat():
    ds = create_synthetic_oisst_dataset(ascending_lat=True)
    bbox = BoundingBox(lat_min=5.0, lat_max=15.0, lon_min=80.0, lon_max=90.0)
    subset = extract_spatial_subset(ds, bbox)

    assert len(subset.lat) == 40
    assert len(subset.lon) == 40
    assert subset.lat.values[0] == pytest.approx(5.125, abs=0.01)
    assert subset.lat.values[-1] == pytest.approx(14.875, abs=0.01)
    assert subset.lon.values[0] == pytest.approx(80.125, abs=0.01)
    assert subset.lon.values[-1] == pytest.approx(89.875, abs=0.01)


def test_spatial_extraction_descending_lat():
    # Test dataset where latitude goes from 89.875 down to -89.875
    ds = create_synthetic_oisst_dataset(ascending_lat=False)
    assert ds.lat.values[0] > ds.lat.values[-1]  # Confirmed descending

    bbox = BoundingBox(lat_min=5.0, lat_max=15.0, lon_min=80.0, lon_max=90.0)
    subset = extract_spatial_subset(ds, bbox)

    assert len(subset.lat) == 40
    assert len(subset.lon) == 40
    # Values should still fall strictly inside 5.0 to 15.0
    assert subset.lat.values.min() >= 5.0
    assert subset.lat.values.max() <= 15.0


def test_area_weights_calculation():
    ds = create_synthetic_oisst_dataset(lat_range=(5.0, 15.0), lon_range=(80.0, 90.0))
    weights = calculate_cell_weights(ds)

    assert "lat" in weights.dims
    assert weights.dtype in (np.float32, np.float64)
    # Cosine of 5° is > Cosine of 15°
    lat_5_idx = np.argmin(np.abs(ds.lat.values - 5.125))
    lat_15_idx = np.argmin(np.abs(ds.lat.values - 14.875))
    assert weights.values[lat_5_idx] > weights.values[lat_15_idx]
    # All weights must be strictly positive
    assert np.all(weights.values > 0.0)


def test_compute_spatial_mean_weighted_vs_unweighted():
    ds = create_synthetic_oisst_dataset(lat_range=(5.0, 15.0), lon_range=(80.0, 90.0))
    sst = ds["sst"].isel(zlev=0)

    # Area-weighted spatial mean
    mean_weighted = compute_spatial_mean(sst, weighted=True)
    # Unweighted arithmetic spatial mean
    mean_unweighted = compute_spatial_mean(sst, weighted=False)

    assert "lat" not in mean_weighted.dims
    assert "lon" not in mean_weighted.dims
    assert "time" in mean_weighted.dims

    # Because SST decreases with latitude and lower latitudes have higher weight (cos(phi) is higher near equator),
    # the weighted mean should be slightly higher than the unweighted mean
    for t_idx in range(len(ds.time)):
        assert mean_weighted.values[t_idx] >= mean_unweighted.values[t_idx]


def test_compute_spatial_mean_with_mask():
    ds = create_synthetic_oisst_dataset(lat_range=(5.0, 15.0), lon_range=(80.0, 90.0))
    sst = ds["sst"].isel(zlev=0)

    # Create mask excluding south of 10°N
    mask = ds.lat >= 10.0
    mean_masked = compute_spatial_mean(sst, mask=mask, weighted=True)
    mean_all = compute_spatial_mean(sst, weighted=True)

    # South is warmer, so excluding south of 10°N should lower the mean SST
    for t_idx in range(len(ds.time)):
        assert mean_masked.values[t_idx] < mean_all.values[t_idx]


def test_spatial_mean_incompatible_mask_raises():
    ds = create_synthetic_oisst_dataset(lat_range=(5.0, 15.0), lon_range=(80.0, 90.0))
    sst = ds["sst"].isel(zlev=0)

    # Incompatible lat
    bad_mask = xr.DataArray(np.ones((5, 41), dtype=bool), dims=["lat", "lon"], coords={"lat": np.linspace(0, 4, 5), "lon": ds.lon})
    with pytest.raises(CoordinateError, match="Spatial coordinates of mask"):
        compute_spatial_mean(sst, mask=bad_mask)

    # Mask without lat or lon
    no_coord_mask = xr.DataArray(np.ones(10, dtype=bool), dims=["x"])
    with pytest.raises(CoordinateError, match="at least 'lat' or 'lon'"):
        compute_spatial_mean(sst, mask=no_coord_mask)


def test_spatial_mean_dynamic_denominator_missing_cells_and_manual_reference():
    """
    Verify the spatial mean denominator is dynamically recomputed at each time step
    using only the valid cells at that time, and compared against an independent manual reference.
    """
    # 2 latitudes (5°N, 15°N), 1 longitude (80°E), 4 time steps
    lats = np.array([5.0, 15.0])
    lons = np.array([80.0])
    times = pd.date_range("2021-01-01", periods=4, freq="D")

    # t0: both valid (28.0 at 5°N, 24.0 at 15°N)
    # t1: 5°N is NaN, only 15°N is valid (24.0)
    # t2: 15°N is NaN, only 5°N is valid (28.0)
    # t3: both are NaN (completely missing time step)
    data = np.array([
        [[28.0], [24.0]],
        [[np.nan], [24.0]],
        [[28.0], [np.nan]],
        [[np.nan], [np.nan]],
    ])

    da = xr.DataArray(
        data,
        dims=["time", "lat", "lon"],
        coords={"time": times, "lat": lats, "lon": lons},
    )

    result = compute_spatial_mean(da, weighted=True)

    # Independent manual calculation:
    w0 = np.cos(np.deg2rad(5.0))
    w1 = np.cos(np.deg2rad(15.0))

    manual_t0 = (28.0 * w0 + 24.0 * w1) / (w0 + w1)
    manual_t1 = (24.0 * w1) / w1  # exactly 24.0
    manual_t2 = (28.0 * w0) / w0  # exactly 28.0

    assert result.values[0] == pytest.approx(manual_t0, rel=1e-6)
    assert result.values[1] == pytest.approx(manual_t1, rel=1e-6)
    assert result.values[2] == pytest.approx(manual_t2, rel=1e-6)

    # t3: all cells missing must evaluate strictly to NaN, never zero!
    assert np.isnan(result.values[3])
    assert result.values[3] != 0.0


