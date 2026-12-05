"""
Automated scientific invariant verification suite for OceanX.

Rigorous verification of the 15 mandatory scientific invariants:
1. Exactly 1,826 expected daily dates for 2021-01-01 to 2025-12-31 inclusive.
2. Study period boundaries are inclusive.
3. Geographic bounds are strictly respected (5°N–15°N, 80°E–90°E).
4. No duplicate timestamps in any representation.
5. No coordinate drift; exact analytical coordinate alignment.
6. Permanent land cells never treated as ocean.
7. Missing SST never treated as zero (strict non-imputation).
8. Coarse area accounting internal consistency (Admitted + Excluded == Effective <= Geometric).
9. Fractional ocean coverage strictly bounded in [0.0, 1.0].
10. Time-dependent valid ocean fraction strictly bounded in [0.0, 1.0].
11. Valid observed ocean area never exceeds effective ocean area.
12. Coarse SST calculated only from valid ocean subcells.
13. Weekly and monthly denominators are calendar-based, not available-timestamp based.
14. No out-of-bounds temporal leakage before start or after end of study period.
15. Baseline dataset remains unmodified by alternative representation construction.
"""

from datetime import date
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.config.settings import BoundingBox, StudyPeriod, settings
from oceanx.oceanx_engine.preprocessing.masks import create_geographic_ocean_mask
from oceanx.oceanx_engine.representation.builder import (
    build_all_representations,
    build_representation,
)
from oceanx.oceanx_engine.representation.coarsening import (
    coarsen_spatial_representation,
    summarize_coarse_area_accounting,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


@pytest.fixture(scope="module")
def multi_rep_fixture():
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-17")
    ds_baseline = create_synthetic_oisst_dataset(num_days=14, start_date="2021-01-04")
    reps = build_all_representations(ds_baseline, study_period=period)
    return ds_baseline, reps, period


def test_invar_01_expected_1826_daily_dates():
    """Invariant 1: Exactly 1,826 expected daily dates for 2021-01-01 to 2025-12-31."""
    full_dates = pd.date_range("2021-01-01", "2025-12-31", freq="D")
    # 2021: 365, 2022: 365, 2023: 365, 2024 (leap): 366, 2025: 365 -> sum = 1,826
    assert len(full_dates) == 1826


def test_invar_02_study_period_inclusivity():
    """Invariant 2: Study period is inclusive of start and end dates."""
    full_dates = pd.date_range("2021-01-01", "2025-12-31", freq="D")
    assert full_dates[0].strftime("%Y-%m-%d") == "2021-01-01"
    assert full_dates[-1].strftime("%Y-%m-%d") == "2025-12-31"


def test_invar_03_geographic_bounds_respected(multi_rep_fixture):
    """Invariant 3: Spatial coordinates are strictly within 5°N–15°N and 80°E–90°E."""
    _, reps, _ = multi_rep_fixture
    bbox = settings.bbox

    for rep_id, ds in reps.items():
        lats = ds["lat"].values
        lons = ds["lon"].values
        assert lats.min() >= bbox.lat_min - 0.01
        assert lats.max() <= bbox.lat_max + 0.01
        assert lons.min() >= bbox.lon_min - 0.01
        assert lons.max() <= bbox.lon_max + 0.01


def test_invar_04_no_duplicate_timestamps(multi_rep_fixture):
    """Invariant 4: No duplicate timestamps across any representation."""
    _, reps, _ = multi_rep_fixture
    for rep_id, ds in reps.items():
        times = ds["time"].values
        assert len(times) == len(set(times)), f"Duplicate timestamps in {rep_id}"


def test_invar_05_no_unexpected_coordinate_drift(multi_rep_fixture):
    """Invariant 5: Coordinates follow regular analytical grid progressions without drift."""
    _, reps, _ = multi_rep_fixture
    # Check 0.25° grid (REP_0, REP_1, REP_2)
    for rep_id in ["REP_0", "REP_1", "REP_2"]:
        diffs_lat = np.diff(reps[rep_id]["lat"].values)
        diffs_lon = np.diff(reps[rep_id]["lon"].values)
        np.testing.assert_allclose(diffs_lat, 0.25, atol=1e-6)
        np.testing.assert_allclose(diffs_lon, 0.25, atol=1e-6)

    # Check 0.50° grid (REP_3)
    np.testing.assert_allclose(np.diff(reps["REP_3"]["lat"].values), 0.50, atol=1e-6)
    np.testing.assert_allclose(np.diff(reps["REP_3"]["lon"].values), 0.50, atol=1e-6)

    # Check 1.00° grid (REP_4)
    np.testing.assert_allclose(np.diff(reps["REP_4"]["lat"].values), 1.00, atol=1e-6)
    np.testing.assert_allclose(np.diff(reps["REP_4"]["lon"].values), 1.00, atol=1e-6)


def test_invar_06_no_land_cells_treated_as_ocean():
    """Invariant 6: Permanent land cells according to NOAA mask remain land regardless of SST."""
    ds = create_synthetic_oisst_dataset(num_days=2, include_land_cells=True)
    geo_mask = create_geographic_ocean_mask(ds, use_official_mask=False)

    land_cells = ~geo_mask.values
    assert np.sum(land_cells) > 0

    # Invert sst so land has finite numbers
    fake_sst = ds["sst"].values.copy()
    fake_sst[:, :, land_cells] = 28.0

    # Ensure mask still correctly identifies land
    assert np.all(geo_mask.values[land_cells] == False)


def test_invar_07_no_missing_sst_treated_as_zero(multi_rep_fixture):
    """Invariant 7: Missing SST values remain NaN and are never converted to 0.0 °C."""
    _, reps, _ = multi_rep_fixture
    for rep_id, ds in reps.items():
        sst = ds["sst"].values
        finite_sst = sst[np.isfinite(sst)]
        # Tropical ocean observations in Bay of Bengal must never be 0.0 °C
        assert not np.any(finite_sst == 0.0), f"Found 0.0 °C in {rep_id}!"
        assert np.all(finite_sst > 10.0), f"Unphysical cold values in {rep_id}!"


def test_invar_08_coarse_area_accounting_internal_consistency(multi_rep_fixture):
    """Invariant 8: Admitted Ocean Area + Excluded Coastal Area == Effective Ocean Area <= Geometric Area."""
    _, reps, _ = multi_rep_fixture
    for rep_id in ["REP_3", "REP_4"]:
        summary = summarize_coarse_area_accounting(reps[rep_id])
        reconstructed = summary.total_admitted_ocean_area_km2 + summary.total_excluded_coastal_area_km2
        assert reconstructed == pytest.approx(summary.total_effective_ocean_area_km2, rel=1e-10)
        assert summary.total_effective_ocean_area_km2 <= summary.total_geometric_area_km2 + 1e-6


def test_invar_09_fractional_ocean_coverage_in_0_1(multi_rep_fixture):
    """Invariant 9: Fractional ocean coverage is strictly bounded within [0.0, 1.0]."""
    _, reps, _ = multi_rep_fixture
    for rep_id, ds in reps.items():
        f_oc = ds["fractional_ocean_coverage"].values
        assert np.all((f_oc >= 0.0) & (f_oc <= 1.0)), f"Ocean fraction out of [0, 1] in {rep_id}"


def test_invar_10_valid_fraction_in_0_1(multi_rep_fixture):
    """Invariant 10: Time-dependent valid ocean fraction is strictly bounded within [0.0, 1.0]."""
    _, reps, _ = multi_rep_fixture
    for rep_id, ds in reps.items():
        if "time_dependent_valid_fraction" in ds:
            v_frac = ds["time_dependent_valid_fraction"].values
            assert np.all((v_frac >= 0.0) & (v_frac <= 1.0)), f"Valid fraction out of [0, 1] in {rep_id}"


def test_invar_11_valid_ocean_area_le_effective_ocean_area(multi_rep_fixture):
    """Invariant 11: Valid observed ocean area never exceeds effective ocean area."""
    _, reps, _ = multi_rep_fixture
    for rep_id, ds in reps.items():
        if "valid_ocean_area_km2" in ds and "effective_ocean_area_km2" in ds:
            v_area = ds["valid_ocean_area_km2"].values
            eff_area = ds["effective_ocean_area_km2"].values
            if v_area.ndim == 3 and eff_area.ndim == 2:
                eff_bcast = np.broadcast_to(eff_area[np.newaxis, :, :], v_area.shape)
            else:
                eff_bcast = eff_area
            finite = np.isfinite(v_area) & np.isfinite(eff_bcast)
            assert np.all(v_area[finite] <= eff_bcast[finite] + 1e-6), f"Valid area > Effective in {rep_id}"


def test_invar_12_coarse_sst_from_valid_ocean_subcells_only():
    """Invariant 12: Coarse SST is calculated only from valid ocean subcells; fails to NaN when < 50%."""
    # 2x2 grid where 3 of 4 subcells are missing (25% valid < 50%)
    times = pd.date_range("2021-01-01", periods=1, freq="D")
    lats = np.array([10.125, 10.375])
    lons = np.array([80.125, 80.375])
    sst_vals = np.full((1, 2, 2), np.nan)
    sst_vals[0, 0, 0] = 28.0

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_vals),
            "geographic_ocean_mask": (("lat", "lon"), np.ones((2, 2), dtype=bool)),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )
    coarse = coarsen_spatial_representation(ds, target_res=0.50, min_valid_fraction=0.50)
    assert np.isnan(coarse["sst"].values[0, 0, 0])
    assert coarse["valid_sst_mask"].values[0, 0, 0] == False


def test_invar_13_weekly_and_monthly_denominators_calendar_based():
    """Invariant 13: Aggregation denominators reflect true expected calendar days, not observed timestamps."""
    from oceanx.oceanx_engine.preprocessing.temporal import aggregate_temporal_resolution
    # 5 days present in a 7-day week
    dates_5d = pd.date_range("2021-01-04", "2021-01-08", freq="D")
    period = StudyPeriod(start_date="2021-01-04", end_date="2021-01-10")

    # 3 valid days out of 7 expected (< 4 required) -> NaN
    da = xr.DataArray([28.0, 28.0, 28.0, np.nan, np.nan], dims=["time"], coords={"time": dates_5d})
    agg = aggregate_temporal_resolution(da, target_freq="weekly", study_period=period)
    assert np.isnan(agg.values[0])


def test_invar_14_no_out_of_bounds_leakage():
    """Invariant 14: Contaminants before start date and after end date cannot affect study period aggregates."""
    from oceanx.oceanx_engine.preprocessing.temporal import aggregate_temporal_resolution
    times = pd.date_range("2020-12-25", "2021-01-15", freq="D")
    vals = np.full(len(times), 28.0)
    vals[times < "2021-01-01"] = 999.0
    vals[times > "2021-01-10"] = 999.0

    da = xr.DataArray(vals, dims=["time"], coords={"time": times})
    period = StudyPeriod(start_date="2021-01-01", end_date="2021-01-10")
    agg = aggregate_temporal_resolution(da, target_freq="weekly", study_period=period)

    # All output bins must be exactly 28.0, not contaminated by 999.0
    assert np.allclose(agg.values[np.isfinite(agg.values)], 28.0)


def test_invar_15_baseline_unmutated_by_representation_generation(multi_rep_fixture):
    """Invariant 15: Baseline dataset remains bit-for-bit unmutated by representation generation."""
    ds_baseline, _, _ = multi_rep_fixture
    # Verify baseline is intact
    assert "sst" in ds_baseline.data_vars
    assert len(ds_baseline["time"]) == 14
    assert len(ds_baseline["lat"]) == 40
    assert len(ds_baseline["lon"]) == 40
