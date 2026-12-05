"""
Unit tests for dynamic regional SST time series calculation and sensitivity analysis.

Verifies:
1. Dynamic valid ocean area weighting where denominator recalculates at every time step.
2. Strict non-imputation: missing cells do not drag regional mean toward zero.
3. All-missing time slices return NaN, never 0.0 °C.
4. Restricted-cell sensitivity analysis (>=95% temporal availability).
"""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.analysis.regional import (
    aggregate_pixel_trends,
    compute_regional_sst_series,
    compute_regional_trend_from_pixel_trends,
)
from oceanx.oceanx_engine.analysis.contracts import RegionalTrendResult, RegionalTimeSeriesResult
from oceanx.oceanx_engine.representation.spherical import (
    EARTH_RADIUS_AUTHALIC_KM,
    compute_exact_grid_cell_areas,
    compute_spherical_quadrangle_area,
)
from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


def test_regional_sst_dynamic_area_weighting():
    """
    Verify exact spherical area weighting: regional mean is sum(A_i * T_i) / sum(A_i).
    """
    lats = np.array([5.125, 14.875], dtype=np.float64)
    lons = np.array([80.125, 80.375], dtype=np.float64)
    times = pd.date_range("2021-01-01", periods=1, freq="D")

    # Cell areas
    areas = compute_exact_grid_cell_areas(lats, lons, resolution=0.25).values
    # Lat 5.125 area > Lat 14.875 area
    a_south = float(areas[0, 0])
    a_north = float(areas[1, 0])

    sst_vals = np.zeros((1, 2, 2), dtype=np.float64)
    sst_vals[0, 0, :] = 26.0  # South cells
    sst_vals[0, 1, :] = 30.0  # North cells

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_vals),
            "cell_area_km2": (("lat", "lon"), areas),
            "geographic_ocean_mask": (("lat", "lon"), np.ones((2, 2), dtype=bool)),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    reg_da, diag, summary = compute_regional_sst_series(ds)

    expected_mean = (2.0 * a_south * 26.0 + 2.0 * a_north * 30.0) / (2.0 * a_south + 2.0 * a_north)
    assert reg_da.values[0] == pytest.approx(expected_mean, rel=1e-6)
    assert diag["valid_cell_count"][0] == 4
    assert diag["coverage_percentage"][0] == pytest.approx(100.0)


def test_regional_sst_missing_observation_preservation():
    """
    Verify that missing cells (NaN) are excluded from both numerator and denominator.
    Missing cells must never become 0.0 °C observations.
    All-missing slices must return NaN.
    """
    lats = np.array([10.125, 10.375], dtype=np.float64)
    lons = np.array([80.125, 80.375], dtype=np.float64)
    times = pd.date_range("2021-01-01", periods=3, freq="D")
    areas = compute_exact_grid_cell_areas(lats, lons, resolution=0.25).values

    sst_vals = np.full((3, 2, 2), np.nan, dtype=np.float64)
    # Day 0: 4 valid cells at 28.0 °C
    sst_vals[0, :, :] = 28.0
    # Day 1: 2 valid cells at 28.0 °C, 2 missing
    sst_vals[1, 0, 0] = 28.0
    sst_vals[1, 1, 1] = 28.0
    # Day 2: 100% missing (all NaN)

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_vals),
            "cell_area_km2": (("lat", "lon"), areas),
            "geographic_ocean_mask": (("lat", "lon"), np.ones((2, 2), dtype=bool)),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    reg_da, diag, summary = compute_regional_sst_series(ds)

    # Day 0: 28.0 °C
    assert reg_da.values[0] == pytest.approx(28.0, abs=1e-5)
    # Day 1: exactly 28.0 °C (not 14.0 °C as would happen with zero-imputation!)
    assert reg_da.values[1] == pytest.approx(28.0, abs=1e-5)
    # Day 2: NaN, never 0.0 °C!
    assert np.isnan(reg_da.values[2])
    assert reg_da.values[2] != 0.0


def test_restricted_cell_sensitivity_95_percent():
    """
    Verify restricted-cell sensitivity analysis correctly identifies and retains
    cells with >= 95% temporal availability, preserving actual time-dependent valid area.
    """
    # 20 timesteps
    times = pd.date_range("2021-01-01", periods=20, freq="D")
    lats = np.array([10.125, 10.375], dtype=np.float64)
    lons = np.array([80.125, 80.375], dtype=np.float64)
    areas = compute_exact_grid_cell_areas(lats, lons, resolution=0.25).values

    sst_vals = np.full((20, 2, 2), 28.0, dtype=np.float64)

    # Cell (0, 0): 100% availability (20/20 >= 95%) -> Admitted
    # Cell (0, 1): 95% availability (19/20 >= 95%) -> Admitted
    sst_vals[0, 0, 1] = np.nan
    # Cell (1, 0): 90% availability (18/20 < 95%) -> Rejected (< 95%)
    sst_vals[0:2, 1, 0] = np.nan
    # Cell (1, 1): 80% availability (16/20 < 95%) -> Rejected (< 95%)
    sst_vals[0:4, 1, 1] = np.nan

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_vals),
            "cell_area_km2": (("lat", "lon"), areas),
            "geographic_ocean_mask": (("lat", "lon"), np.ones((2, 2), dtype=bool)),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    reg_da, diag, summary = compute_regional_sst_series(ds, min_temporal_availability=0.95)

    assert summary.is_restricted_cell_sensitivity is True
    # Only 2 cells qualified: (0,0) and (0,1)
    assert diag["n_active_cells"] == 2
    assert "Restricted-cell sensitivity" in reg_da.attrs["scientific_status"]


# =============================================================================
# Day 2 Regional Aggregation & Ocean-Area Weighting Comprehensive Test Suite
# =============================================================================

def test_regional_trend_equal_area_example():
    """
    Equal-area example:
    Two cells along the same parallel (same latitude, hence identical spherical area).
    The regional trend must equal the unweighted arithmetic mean.
    """
    lats = np.array([10.0])
    lons = np.array([80.0, 80.25])
    trend_vals = np.array([[0.20, 0.40]])  # shape (1, 2)
    areas = np.array([[760.0, 760.0]])

    trend_da = xr.DataArray(trend_vals, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})

    res = compute_regional_trend_from_pixel_trends(
        trend_da,
        cell_areas=areas,
        geographic_mask=np.ones((1, 2), dtype=bool),
    )

    assert isinstance(res, RegionalTrendResult)
    assert res.regional_trend == pytest.approx(0.30, abs=1e-12)
    assert res.valid_analyzed_cells == 2
    assert res.eligible_ocean_cells == 2
    assert res.excluded_cell_count == 0
    assert res.spatial_coverage == pytest.approx(1.0)
    assert res.is_coverage_threshold_met is True


def test_regional_trend_unequal_area_spherical_weighting():
    """
    Unequal-area example:
    Two cells at different latitudes: 5.125°N (South, larger) and 14.875°N (North, smaller).
    Tests that exact authalic spherical quadrangle weighting is applied.
    """
    lats = np.array([5.125, 14.875], dtype=np.float64)
    lons = np.array([85.0], dtype=np.float64)

    # Calculate exact spherical areas independently:
    # A_i = R_E^2 * dlon_rad * (sin(lat_n) - sin(lat_s))
    a_south = compute_spherical_quadrangle_area(5.0, 5.25, 0.25, r_e_km=EARTH_RADIUS_AUTHALIC_KM)
    a_north = compute_spherical_quadrangle_area(14.75, 15.0, 0.25, r_e_km=EARTH_RADIUS_AUTHALIC_KM)

    assert a_south > a_north, "Equatorward cell must have strictly greater area than poleward cell."

    # Trends: South = 0.10 °C/yr, North = 0.50 °C/yr
    trend_vals = np.array([[0.10], [0.50]], dtype=np.float64)
    trend_da = xr.DataArray(trend_vals, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})

    res = compute_regional_trend_from_pixel_trends(trend_da, resolution=0.25)

    # Independent analytical expected value:
    expected_trend = (a_south * 0.10 + a_north * 0.50) / (a_south + a_north)

    assert res.regional_trend == pytest.approx(expected_trend, abs=1e-10)
    # Must NOT equal unweighted mean 0.30
    assert res.regional_trend < 0.30
    assert res.valid_analyzed_cells == 2
    assert res.valid_analyzed_area_km2 == pytest.approx(a_south + a_north, abs=1e-6)


def test_regional_trend_known_weighted_average_arbitrary_weights():
    """
    Known weighted averages:
    4 cells with independently known weights [100, 200, 300, 400] and trends [0.1, 0.2, 0.3, 0.4].
    Sum(A_i * beta_i) = 10 + 40 + 90 + 160 = 300.
    Sum(A_i) = 1000.
    Expected: 300 / 1000 = 0.3000.
    """
    trends = np.array([[0.1, 0.2], [0.3, 0.4]])
    areas = np.array([[100.0, 200.0], [300.0, 400.0]])

    res = compute_regional_trend_from_pixel_trends(
        trends,
        cell_areas=areas,
        geographic_mask=np.ones((2, 2), dtype=bool),
    )

    assert res.regional_trend == pytest.approx(0.30, abs=1e-12)
    assert res.total_eligible_ocean_area_km2 == pytest.approx(1000.0, abs=1e-12)
    assert res.valid_analyzed_area_km2 == pytest.approx(1000.0, abs=1e-12)
    assert res.valid_analyzed_cells == 4


def test_regional_trend_partial_ocean_coverage_coarsened_grid():
    """
    Partial ocean coverage & inclusive 50% threshold:
    Simulates coarsened grid cells with fractional ocean coverage f in [0.0, 1.0]:
    - Cell 1: f = 1.0 (100% ocean, trend = 0.20) -> Admitted (eff_area = 1000)
    - Cell 2: f = 0.50 (exact 50% boundary, trend = 0.40) -> Admitted (eff_area = 500)
    - Cell 3: f = 0.499 (< 50% boundary, trend = 99.0) -> Ineligible / Excluded (eff_area = 0 in denominator)
    - Cell 4: f = 0.0 (pure land, trend = 99.0) -> Ineligible / Excluded (eff_area = 0 in denominator)

    Denominator: 1000 + 500 = 1500 km^2.
    Numerator: 1000*0.20 + 500*0.40 = 200 + 200 = 400.
    Expected regional trend: 400 / 1500 = 0.2666667 °C/yr.
    """
    trends = np.array([[0.20, 0.40], [99.0, 99.0]])
    geom_areas = np.full((2, 2), 1000.0)
    fractional_cov = np.array([[1.0, 0.50], [0.499, 0.0]])
    geo_mask = np.array([[True, True], [True, False]])

    res = compute_regional_trend_from_pixel_trends(
        trends,
        cell_areas=geom_areas,
        geographic_mask=geo_mask,
        fractional_ocean_coverage=fractional_cov,
    )

    expected_trend = (1000.0 * 0.20 + 500.0 * 0.40) / (1000.0 + 500.0)
    assert res.regional_trend == pytest.approx(expected_trend, abs=1e-10)
    assert res.eligible_ocean_cells == 2
    assert res.valid_analyzed_cells == 2
    assert res.excluded_cell_count == 2
    assert res.total_eligible_ocean_area_km2 == pytest.approx(1500.0, abs=1e-6)
    assert res.valid_analyzed_area_km2 == pytest.approx(1500.0, abs=1e-6)
    assert res.exclusion_reasons["below_coverage_threshold"] == 1
    assert res.exclusion_reasons["permanent_land"] == 1


def test_regional_trend_official_noaa_land_exclusion():
    """
    Land exclusion with official NOAA land-sea mask:
    Loads lsmask.oisst.nc in the Bay of Bengal domain (1,517 ocean cells, 83 land cells).
    Ensures that land cells with extreme unphysical dummy trends NEVER enter the regional estimate.
    """
    mask = load_official_noaa_land_sea_mask()
    assert mask.shape == (40, 40)
    n_ocean = int(np.sum(mask.values))
    n_land = int(np.sum(~mask.values))
    assert n_ocean == 1517
    assert n_land == 83

    # Generate synthetic uniform ocean trend 0.35 °C/yr and extreme land trend 9999.0 °C/yr
    trend_vals = np.where(mask.values, 0.35, 9999.0)
    trend_da = xr.DataArray(trend_vals, dims=("lat", "lon"), coords={"lat": mask.lat, "lon": mask.lon})

    res = compute_regional_trend_from_pixel_trends(trend_da, geographic_mask=mask)

    assert res.regional_trend == pytest.approx(0.35, abs=1e-12)
    assert res.eligible_ocean_cells == 1517
    assert res.valid_analyzed_cells == 1517
    assert res.excluded_cell_count == 83
    assert res.exclusion_reasons["permanent_land"] == 83
    # Total eligible area matches authalic Bay of Bengal ocean area
    assert res.total_eligible_ocean_area_km2 == pytest.approx(1152651.66, rel=1e-4)


def test_regional_trend_missing_pixels_and_denominator_correctness():
    """
    Missing data & denominator correctness:
    - 4 ocean cells of 500 km^2 each.
    - 2 valid cells: trends 0.20 and 0.40 °C/yr.
    - 2 missing cells: trend NaN.
    Denominator must be exactly 1000 km^2, NOT 2000 km^2.
    Missing cells must NEVER drag regional mean toward zero (which would yield 0.15 °C/yr).
    """
    trends = np.array([[0.20, 0.40], [np.nan, np.nan]])
    areas = np.full((2, 2), 500.0)

    res = compute_regional_trend_from_pixel_trends(
        trends,
        cell_areas=areas,
        geographic_mask=np.ones((2, 2), dtype=bool),
    )

    assert res.regional_trend == pytest.approx(0.30, abs=1e-12)
    assert res.regional_trend != 0.15
    assert res.eligible_ocean_cells == 4
    assert res.valid_analyzed_cells == 2
    assert res.total_eligible_ocean_area_km2 == 2000.0
    assert res.valid_analyzed_area_km2 == 1000.0
    assert res.spatial_coverage == pytest.approx(0.50)
    assert res.is_coverage_threshold_met is True
    assert res.excluded_cell_count == 2
    assert res.exclusion_reasons["all_missing_or_unobserved"] == 2


def test_regional_trend_entirely_invalid_region():
    """
    Entirely invalid region:
    All cells are NaN or land. Denominator is 0.0 km^2.
    Must return NaN without raising unhandled ZeroDivisionError.
    """
    trends = np.full((3, 3), np.nan)
    areas = np.full((3, 3), 500.0)

    res = compute_regional_trend_from_pixel_trends(
        trends,
        cell_areas=areas,
        geographic_mask=np.ones((3, 3), dtype=bool),
    )

    assert np.isnan(res.regional_trend)
    assert res.valid_analyzed_cells == 0
    assert res.valid_analyzed_area_km2 == 0.0
    assert res.spatial_coverage == 0.0
    assert res.is_coverage_threshold_met is False
    assert res.excluded_cell_count == 9


def test_regional_trend_boundary_threshold_behavior():
    """
    Inclusive 50% spatial coverage threshold:
    - 10 ocean cells: 5 valid (50.0% coverage) -> passes (is_coverage_threshold_met=True, valid trend).
    - 10 ocean cells: 4 valid (40.0% coverage) -> fails (is_coverage_threshold_met=False, trend NaN).
    """
    areas = np.full((1, 10), 100.0)
    geo_mask = np.ones((1, 10), dtype=bool)

    # 1. Exactly 50.0% coverage (5 of 10 cells valid)
    trends_50 = np.array([[0.30, 0.30, 0.30, 0.30, 0.30, np.nan, np.nan, np.nan, np.nan, np.nan]])
    res_50 = compute_regional_trend_from_pixel_trends(
        trends_50, cell_areas=areas, geographic_mask=geo_mask, min_coverage_threshold=0.50
    )
    assert res_50.spatial_coverage == pytest.approx(0.50)
    assert res_50.is_coverage_threshold_met is True
    assert res_50.regional_trend == pytest.approx(0.30)

    # 2. 40.0% coverage (< 50.0% coverage, 4 of 10 cells valid)
    trends_40 = np.array([[0.30, 0.30, 0.30, 0.30, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan]])
    res_40 = compute_regional_trend_from_pixel_trends(
        trends_40, cell_areas=areas, geographic_mask=geo_mask, min_coverage_threshold=0.50, require_threshold=True
    )
    assert res_40.spatial_coverage == pytest.approx(0.40)
    assert res_40.is_coverage_threshold_met is False
    assert np.isnan(res_40.regional_trend)


def test_regional_trend_conservation_and_accounting():
    """
    Conservation and accounting correctness:
    Valid cells + all categorized exclusion reasons must equal total domain grid cells.
    """
    # 4x4 grid (16 cells)
    # - 2 permanent land cells
    # - 2 cells below fractional threshold (f = 0.30 < 0.50)
    # - 2 cells with insufficient observations (15 obs < 30)
    # - 2 cells with all missing observations (0 obs)
    # - 1 cell with numerical singular failure (valid obs >= 30 but trend = NaN)
    # - 7 valid ocean cells with finite trends
    # Total = 2 + 2 + 2 + 2 + 1 + 7 = 16 cells.
    trends = np.full((4, 4), 0.30)
    geom_areas = np.full((4, 4), 500.0)
    frac_cov = np.ones((4, 4))
    geo_mask = np.ones((4, 4), dtype=bool)
    obs_counts = np.full((4, 4), 100.0)

    # Permanent land (0, 0) and (0, 1)
    geo_mask[0, 0] = False
    geo_mask[0, 1] = False

    # Below threshold (0, 2) and (0, 3)
    frac_cov[0, 2] = 0.30
    frac_cov[0, 3] = 0.30

    # Insufficient obs (1, 0) and (1, 1)
    obs_counts[1, 0] = 15.0
    obs_counts[1, 1] = 15.0

    # All missing (1, 2) and (1, 3)
    obs_counts[1, 2] = 0.0
    obs_counts[1, 3] = 0.0

    # Numerical singular failure (2, 0)
    trends[2, 0] = np.nan
    obs_counts[2, 0] = 100.0

    res = compute_regional_trend_from_pixel_trends(
        trends,
        cell_areas=geom_areas,
        geographic_mask=geo_mask,
        fractional_ocean_coverage=frac_cov,
        valid_observations=obs_counts,
        min_observations=30,
        expected_timesteps=100,
    )

    assert res.valid_analyzed_cells == 7
    assert res.excluded_cell_count == 9
    assert res.exclusion_reasons["permanent_land"] == 2
    assert res.exclusion_reasons["below_coverage_threshold"] == 2
    assert res.exclusion_reasons["insufficient_observations"] == 2
    assert res.exclusion_reasons["all_missing_or_unobserved"] == 2
    assert res.exclusion_reasons["singular_or_numerical_failure"] == 1

    # Exact conservation check:
    assert res.valid_analyzed_cells + sum(res.exclusion_reasons.values()) == 16


def test_integration_harmonic_regression_to_regional_trend():
    """
    End-to-end integration:
    Fit 3D HarmonicRegression, pass output dataset directly to compute_regional_trend_from_pixel_trends.
    Verify seamless integration, area-weighting, and diagnostics.
    """
    # 2 years of daily data on 4x4 grid
    N = 730
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    lats = np.array([10.0, 10.25, 10.5, 10.75])
    lons = np.array([85.0, 85.25, 85.5, 85.75])
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    sst_grid = np.zeros((N, 4, 4), dtype=np.float64)
    for i in range(4):
        for j in range(4):
            # Ground truth trend = 0.20 + 0.05 * i
            sst_grid[:, i, j] = 28.0 + (0.20 + 0.05 * i) * t_years

    # Set land cell at (0, 0)
    sst_grid[:, 0, 0] = np.nan
    geo_mask = np.ones((4, 4), dtype=bool)
    geo_mask[0, 0] = False

    da_sst = xr.DataArray(sst_grid, dims=("time", "lat", "lon"), coords={"time": times, "lat": lats, "lon": lons})
    ds_source = xr.Dataset(
        data_vars={"sst": da_sst, "geographic_ocean_mask": (("lat", "lon"), geo_mask)},
        coords={"time": times, "lat": lats, "lon": lons},
    )

    # 1. Harmonic regression pixel-wise fit
    fitter = HarmonicRegression(min_observations=30)
    fit_ds = fitter.fit(da_sst)

    # 2. Regional trend aggregation
    reg_trend = compute_regional_trend_from_pixel_trends(fit_ds, ds=ds_source)

    assert isinstance(reg_trend, RegionalTrendResult)
    assert np.isfinite(reg_trend.regional_trend)
    assert reg_trend.eligible_ocean_cells == 15
    assert reg_trend.valid_analyzed_cells == 15
    assert reg_trend.excluded_cell_count == 1
    assert reg_trend.exclusion_reasons["permanent_land"] == 1
    assert reg_trend.spatial_coverage == pytest.approx(1.0)
    assert reg_trend.temporal_completeness == pytest.approx(1.0)

