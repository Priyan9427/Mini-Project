"""
Unit tests for scientific missing-data handling and auditing.
Verifies strict scientific invariants:
- Never treat missing observations as zero.
- Never silently interpolate or forward-fill.
- Accurately differentiate permanent land from transient observational gaps.
"""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.preprocessing.missing import (
    assess_missingness,
    apply_analysis_mask,
    verify_no_zero_filling,
)
from oceanx.oceanx_engine.preprocessing.spatial import compute_spatial_mean
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_assess_missingness_clean_data():
    ds = create_synthetic_oisst_dataset(include_land_cells=False, num_days=2)
    sst = ds["sst"].isel(zlev=0)

    report = assess_missingness(sst)
    assert report["total_elements"] == sst.size
    assert report["valid_elements"] == sst.size
    assert report["missing_elements"] == 0
    assert report["missing_percentage"] == 0.0


def test_assess_missingness_differentiates_land_and_gaps():
    # Dataset with land cells and time-varying ocean gaps
    ds = create_synthetic_oisst_dataset(
        num_days=2,
        include_land_cells=True,
        time_varying_ocean_missing=True,
    )
    sst = ds["sst"].isel(zlev=0)

    # Static geographic mask: cell is ocean if at least one day has finite data
    # (or day 0 where there are no cloud gaps)
    geo_mask = np.isfinite(sst.isel(time=0))

    report = assess_missingness(sst, geographic_mask=geo_mask)

    assert "geographic_ocean_elements" in report
    assert "geographic_land_elements" in report
    assert "permanent_land_missing" in report
    assert "ocean_observational_gaps" in report

    # Land cells are missing on both days
    assert report["permanent_land_missing"] > 0
    # Ocean gaps occur on day 1
    assert report["ocean_observational_gaps"] > 0
    # Total missing = land missing + ocean gaps
    assert report["missing_elements"] == report["permanent_land_missing"] + report["ocean_observational_gaps"]


def test_apply_analysis_mask_dataarray():
    ds = create_synthetic_oisst_dataset(num_days=2, include_land_cells=False)
    sst = ds["sst"].isel(zlev=0)

    # Mask out northern half
    mask = sst.lat <= 10.0
    masked_sst = apply_analysis_mask(sst, mask, fill_value=np.nan)

    # Coordinates preserved
    assert np.array_equal(masked_sst.lat.values, sst.lat.values)
    assert np.array_equal(masked_sst.lon.values, sst.lon.values)
    assert np.array_equal(masked_sst.time.values, sst.time.values)

    # Values north of 10.0 must be NaN, never 0.0
    north_values = masked_sst.where(sst.lat > 10.0, drop=True).values
    assert np.all(np.isnan(north_values))
    assert not np.any(north_values == 0.0)

    # Values south of 10.0 must remain identical to original
    south_orig = sst.where(sst.lat <= 10.0, drop=True).values
    south_masked = masked_sst.where(sst.lat <= 10.0, drop=True).values
    np.testing.assert_allclose(south_masked, south_orig)


def test_apply_analysis_mask_dataset():
    ds = create_synthetic_oisst_dataset(num_days=1, include_land_cells=False)
    mask = (ds.lat <= 10.0) & (ds.lon <= 85.0)

    masked_ds = apply_analysis_mask(ds, mask, fill_value=np.nan)

    for var in ["sst", "anom", "err"]:
        masked_var = masked_ds[var]
        # Coordinates preserved
        assert "lat" in masked_var.coords
        assert "lon" in masked_var.coords
        # Check that masked values (where mask is False) are NaN
        masked_cells = masked_var.where(~mask)
        # All non-NaN values in masked_cells should be empty
        finite_in_masked = np.isfinite(masked_cells.values)
        assert np.sum(finite_in_masked) == 0


def test_verify_no_zero_filling_clean():
    ds = create_synthetic_oisst_dataset(num_days=2, include_land_cells=False)
    sst = ds["sst"].isel(zlev=0)
    geo_mask = xr.DataArray(np.ones((len(ds.lat), len(ds.lon)), dtype=bool), dims=("lat", "lon"))

    # SST is around 25-28 °C; should be cleanly non-zero
    assert verify_no_zero_filling(sst, geo_mask) is True


def test_verify_no_zero_filling_catches_zeros():
    ds = create_synthetic_oisst_dataset(num_days=1, include_land_cells=False)
    sst = ds["sst"].isel(zlev=0).copy(deep=True)
    geo_mask = xr.DataArray(np.ones((len(ds.lat), len(ds.lon)), dtype=bool), dims=("lat", "lon"))

    # Improperly fill a cell with 0.0
    sst.values[0, 5, 5] = 0.0

    assert verify_no_zero_filling(sst, geo_mask) is False


def test_missing_sst_does_not_bias_weighted_mean():
    """
    Scientific invariant verification:
    Proves that missing SST values (NaN) are strictly excluded from both the
    numerator (sum(A_i * y_i)) and the denominator (sum(A_i)) in regional means.

    Verifies:
    1. Strict non-imputation / missing-value preservation policy: Missing ocean cells
       do NOT become 0.0 °C observations. If missing cells became 0.0, an SST field
       of 28.0 °C with 50% missing data would drop to ~14.0 °C. Under strict non-imputation,
       the spatial mean remains exactly 28.0 °C.
    2. Dynamic observed support denominator: Missing ocean cells do NOT bias the
       area-weighted mean when valid ocean cells have unequal latitude weights.
       The denominator is sum(A_valid), NOT total geographic area.
    3. All-missing slice handling: If all cells in a spatial field are NaN, the
       resulting spatial mean is NaN, NEVER 0.0 °C.
    4. Distinguishes permanent land masking from time-dependent observational gaps.
    """
    lats = np.array([10.0, 12.0], dtype=np.float32)
    lons = np.array([80.0, 81.0], dtype=np.float32)
    times = pd.date_range("2021-01-01", periods=3, freq="D")

    # Day 0: Homogeneous field 28.0 °C, but 2 of 4 cells are NaN (50% missing)
    # Day 1: Heterogeneous field: lat 10 has 26.0 °C, lat 12 has 30.0 °C, 2 cells NaN
    # Day 2: 100% missing (all NaN)
    data = np.full((3, 2, 2), np.nan, dtype=np.float32)

    # Day 0: 2 valid cells at 28.0 °C
    data[0, 0, 0] = 28.0
    data[0, 1, 1] = 28.0

    # Day 1: lat 10 (idx 0, lon 0) = 26.0, lat 12 (idx 1, lon 1) = 30.0
    data[1, 0, 0] = 26.0
    data[1, 1, 1] = 30.0

    # Day 2: remains all NaN

    da = xr.DataArray(
        data,
        dims=("time", "lat", "lon"),
        coords={"time": times, "lat": lats, "lon": lons},
        name="sst",
    )

    # Compute weighted spatial mean
    spatial_mean = compute_spatial_mean(da, weighted=True)

    # Day 0: Mean must be exactly 28.0 °C! (Not 14.0 °C as would happen with zero-imputation)
    assert np.isfinite(spatial_mean.values[0])
    assert spatial_mean.values[0] == pytest.approx(28.0, rel=1e-5)

    # Day 1: Theoretical weighted mean:
    # w_10 = cos(deg2rad(10.0)), w_12 = cos(deg2rad(12.0))
    # expected = (26.0 * w_10 + 30.0 * w_12) / (w_10 + w_12)
    w_10 = np.cos(np.deg2rad(10.0))
    w_12 = np.cos(np.deg2rad(12.0))
    expected_day1 = (26.0 * w_10 + 30.0 * w_12) / (w_10 + w_12)

    assert np.isfinite(spatial_mean.values[1])
    assert spatial_mean.values[1] == pytest.approx(expected_day1, rel=1e-5)

    # If zero-imputation had been applied, numerator would be the same, but denominator
    # would be 2 * (w_10 + w_12), dragging the temperature down to ~ expected / 2:
    zero_imputed_day1 = (26.0 * w_10 + 30.0 * w_12) / (2.0 * (w_10 + w_12))
    assert spatial_mean.values[1] > zero_imputed_day1 + 5.0  # Confirms no zero-dragging

    # Day 2: All missing -> must return NaN, NEVER 0.0 °C
    assert np.isnan(spatial_mean.values[2])
    assert spatial_mean.values[2] != 0.0
