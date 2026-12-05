"""
Unit and integration tests for spatial coarsening engine (0.50° and 1.00°).

Verifies:
1. Target grid dimensions, shapes, and coordinate alignment.
2. Area conservation across coarse grids (total geometric and effective ocean area).
3. Inclusive 50% threshold for static geographic ocean mask and time-dependent SST validity.
4. Correct area-weighted SST calculations excluding land and missing observations (no zero-imputation).
5. Comprehensive excluded coastal area accounting.
"""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.preprocessing.masks import create_geographic_ocean_mask
from oceanx.oceanx_engine.representation.coarsening import (
    coarsen_spatial_representation,
    summarize_coarse_area_accounting,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_coarsening_dimensions_and_coordinates():
    """
    Verify that 0.25° grid (40x40) correctly coarsens to 0.50° (20x20) and 1.00° (10x10)
    with accurate cell center coordinates.
    """
    ds_fine = create_synthetic_oisst_dataset(num_days=3, include_land_cells=False)

    # 1. Coarsen to 0.50°
    ds_050 = coarsen_spatial_representation(ds_fine, target_res=0.50)
    assert ds_050.lat.shape == (20,)
    assert ds_050.lon.shape == (20,)
    assert ds_050["sst"].shape == (3, 20, 20)

    # Check 0.50° coordinate centers: (5.125 + 5.375)/2 = 5.25
    expected_lats_050 = np.arange(5.25, 15.0, 0.50)
    expected_lons_050 = np.arange(80.25, 90.0, 0.50)
    np.testing.assert_allclose(ds_050.lat.values, expected_lats_050, atol=1e-5)
    np.testing.assert_allclose(ds_050.lon.values, expected_lons_050, atol=1e-5)

    # 2. Coarsen to 1.00°
    ds_100 = coarsen_spatial_representation(ds_fine, target_res=1.00)
    assert ds_100.lat.shape == (10,)
    assert ds_100.lon.shape == (10,)
    assert ds_100["sst"].shape == (3, 10, 10)

    # Check 1.00° coordinate centers: (5.125 + 5.375 + 5.625 + 5.875)/4 = 5.50
    expected_lats_100 = np.arange(5.50, 15.0, 1.00)
    expected_lons_100 = np.arange(80.50, 90.0, 1.00)
    np.testing.assert_allclose(ds_100.lat.values, expected_lats_100, atol=1e-5)
    np.testing.assert_allclose(ds_100.lon.values, expected_lons_100, atol=1e-5)


def test_coarsening_area_conservation():
    """
    Area conservation theorem: The total geometric area of the domain must be
    identical across 0.25°, 0.50°, and 1.00° grids.
    """
    ds_fine = create_synthetic_oisst_dataset(num_days=2, include_land_cells=True)

    ds_050 = coarsen_spatial_representation(ds_fine, target_res=0.50)
    ds_100 = coarsen_spatial_representation(ds_fine, target_res=1.00)

    sum_050 = float(ds_050["cell_area_km2"].sum().values)
    sum_100 = float(ds_100["cell_area_km2"].sum().values)

    assert sum_050 == pytest.approx(sum_100, rel=1e-12)

    # Effective ocean area before thresholding must also be conserved
    eff_050 = float(ds_050["effective_ocean_area_km2"].sum().values)
    eff_100 = float(ds_100["effective_ocean_area_km2"].sum().values)
    assert eff_050 == pytest.approx(eff_100, rel=1e-12)


def test_50_percent_inclusive_threshold():
    """
    Test that the 50% geographic ocean mask threshold is inclusive (>= 0.50):
    - Exactly 50% qualifying ocean subcells passes.
    - Less than 50% qualifying ocean subcells fails.
    """
    # Create 4x4 fine grid (coarsens to 2x2 at 0.50°)
    lats = np.array([10.125, 10.375, 10.625, 10.875], dtype=np.float64)
    lons = np.array([80.125, 80.375, 80.625, 80.875], dtype=np.float64)
    times = pd.date_range("2021-01-01", periods=1, freq="D")

    # Define fine mask with 4 blocks of 2x2:
    # Block (0, 0): exactly 2 ocean cells out of 4 (50%) -> MUST PASS!
    # Block (0, 1): 1 ocean cell out of 4 (25%) -> MUST FAIL (< 50%)
    # Block (1, 0): 3 ocean cells out of 4 (75%) -> MUST PASS
    # Block (1, 1): 0 ocean cells out of 4 (0%) -> MUST FAIL
    geo_mask_vals = np.zeros((4, 4), dtype=bool)
    # Block (0, 0):
    geo_mask_vals[0, 0] = True
    geo_mask_vals[0, 1] = True
    # Block (0, 1):
    geo_mask_vals[0, 2] = True
    # Block (1, 0):
    geo_mask_vals[2, 0] = True
    geo_mask_vals[2, 1] = True
    geo_mask_vals[3, 0] = True

    sst_vals = np.full((1, 4, 4), 28.0)

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_vals),
            "geographic_ocean_mask": (("lat", "lon"), geo_mask_vals),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    coarse_ds = coarsen_spatial_representation(ds, target_res=0.50, min_valid_fraction=0.50)
    coarse_gom = coarse_ds["geographic_ocean_mask"].values

    # Block (0, 0) has 2 subcells along same parallel: fraction is exactly 0.50 -> True
    assert coarse_gom[0, 0] is np.True_ or coarse_gom[0, 0] == True
    # Block (0, 1) has 1 subcell: fraction ~0.25 -> False
    assert coarse_gom[0, 1] is np.False_ or coarse_gom[0, 1] == False
    # Block (1, 0) has 3 subcells: fraction ~0.75 -> True
    assert coarse_gom[1, 0] is np.True_ or coarse_gom[1, 0] == True
    # Block (1, 1) has 0 subcells: fraction 0.0 -> False
    assert coarse_gom[1, 1] is np.False_ or coarse_gom[1, 1] == False


def test_time_dependent_valid_fraction_and_masking():
    """
    Test dynamic observation validity on an admitted ocean coarse cell:
    - Day 0: 4 subcells valid (100%) -> valid, SST = weighted mean
    - Day 1: 2 subcells valid (50%) -> valid (inclusive!), SST = weighted mean of 2 cells
    - Day 2: 1 subcell valid (25%) -> invalid (< 50%), SST = NaN
    - Day 3: 0 subcells valid (0%) -> invalid, SST = NaN
    """
    lats = np.array([10.125, 10.375], dtype=np.float64)
    lons = np.array([80.125, 80.375], dtype=np.float64)
    times = pd.date_range("2021-01-01", periods=4, freq="D")

    # 1 block of 2x2, all 4 cells are geographic ocean
    geo_mask_vals = np.ones((2, 2), dtype=bool)

    sst_vals = np.full((4, 2, 2), np.nan)
    # Day 0: 4 valid at 28.0 °C
    sst_vals[0, :, :] = 28.0

    # Day 1: 2 valid (idx (0,0) at 26.0 °C, idx (0,1) at 30.0 °C)
    sst_vals[1, 0, 0] = 26.0
    sst_vals[1, 0, 1] = 30.0

    # Day 2: 1 valid (idx (0,0) at 28.0 °C)
    sst_vals[2, 0, 0] = 28.0

    # Day 3: all NaN

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_vals),
            "geographic_ocean_mask": (("lat", "lon"), geo_mask_vals),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    coarse_ds = coarsen_spatial_representation(ds, target_res=0.50, min_valid_fraction=0.50)

    # Day 0: 100% valid
    assert coarse_ds["valid_sst_mask"].values[0, 0, 0] == True
    assert coarse_ds["sst"].values[0, 0, 0] == pytest.approx(28.0, abs=1e-5)

    # Day 1: Exactly 50% valid (2 of 4 cells along same lat) -> passes!
    assert coarse_ds["valid_sst_mask"].values[1, 0, 0] == True
    # Mean of 26.0 and 30.0 along same lat is exactly 28.0
    assert coarse_ds["sst"].values[1, 0, 0] == pytest.approx(28.0, abs=1e-5)

    # Day 2: 25% valid (< 50%) -> fails! SST must be NaN
    assert coarse_ds["valid_sst_mask"].values[2, 0, 0] == False
    assert np.isnan(coarse_ds["sst"].values[2, 0, 0])

    # Day 3: 0% valid -> fails! SST must be NaN
    assert coarse_ds["valid_sst_mask"].values[3, 0, 0] == False
    assert np.isnan(coarse_ds["sst"].values[3, 0, 0])


def test_coarse_sst_weighted_mean_not_zero_imputed():
    """
    Verify that coarse SST uses exact area weights over valid subcells only,
    never treating missing subcells or land as 0.0 °C.
    """
    lats = np.array([10.125, 10.375], dtype=np.float64)
    lons = np.array([80.125, 80.375], dtype=np.float64)
    times = pd.date_range("2021-01-01", periods=1, freq="D")

    geo_mask_vals = np.ones((2, 2), dtype=bool)

    # 3 of 4 subcells valid:
    # (0, 0) at lat 10.125: 25.0 °C
    # (1, 0) at lat 10.375: 29.0 °C
    # (1, 1) at lat 10.375: 31.0 °C
    # (0, 1) at lat 10.125: missing (NaN)
    sst_vals = np.full((1, 2, 2), np.nan)
    sst_vals[0, 0, 0] = 25.0
    sst_vals[0, 1, 0] = 29.0
    sst_vals[0, 1, 1] = 31.0

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_vals),
            "geographic_ocean_mask": (("lat", "lon"), geo_mask_vals),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    coarse_ds = coarsen_spatial_representation(ds, target_res=0.50, min_valid_fraction=0.50)

    # Cell is 75% valid >= 50%
    assert coarse_ds["valid_sst_mask"].values[0, 0, 0] == True
    coarse_sst = float(coarse_ds["sst"].values[0, 0, 0])

    # Valid weights:
    # 1 subcell at lat 10.125 (weight w_0), 2 subcells at lat 10.375 (weight w_1 each)
    # Expected: (25.0 * w_0 + (29.0 + 31.0) * w_1) / (w_0 + 2 * w_1)
    # If missing cell were 0.0 °C, value would be divided by (2 * w_0 + 2 * w_1) ~ 21.3 °C
    assert coarse_sst > 27.5
    assert coarse_sst < 29.5
    assert not np.isnan(coarse_sst)


def test_coastal_excluded_area_accounting():
    """
    Verify that excluded coastal area is accurately accounted for:
    Total Admitted Ocean Area + Total Excluded Coastal Area == Total Effective Ocean Area.
    """
    ds_fine = create_synthetic_oisst_dataset(num_days=2, include_land_cells=True)
    coarse_ds = coarsen_spatial_representation(ds_fine, target_res=0.50, min_valid_fraction=0.50)

    summary = summarize_coarse_area_accounting(coarse_ds)

    # Conservation equation: Admitted + Excluded == Effective Ocean Area
    assert (summary.total_admitted_ocean_area_km2 + summary.total_excluded_coastal_area_km2) == pytest.approx(
        summary.total_effective_ocean_area_km2, rel=1e-10
    )
    assert summary.total_effective_ocean_area_km2 <= summary.total_geometric_area_km2
    assert 0.0 <= summary.mean_ocean_fraction <= 1.0


def test_invalid_target_resolution_rejected():
    """
    Non-integer multiple target resolutions must raise ValueError.
    """
    ds_fine = create_synthetic_oisst_dataset(num_days=1, include_land_cells=False)
    with pytest.raises(ValueError, match="not an exact integer multiple"):
        coarsen_spatial_representation(ds_fine, target_res=0.35)
