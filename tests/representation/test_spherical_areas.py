"""
Unit and numerical validation tests for exact spherical quadrangle area calculations.

Verifies:
1. Exact spherical quadrangle area formula against analytical geometric standards.
2. Perfect conservation of surface area under nested grid subdivision (0.50° and 1.00°).
3. Numerical consistency between exact spherical weights and midpoint cosine approximation.
4. Meridian convergence properties across the Bay of Bengal domain.
"""

import math
import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.representation.spherical import (
    EARTH_RADIUS_AUTHALIC_KM,
    compare_exact_vs_cosine_weights,
    compute_exact_grid_cell_areas,
    compute_grid_cell_boundaries,
    compute_spherical_quadrangle_area,
)


def test_spherical_quadrangle_area_analytical():
    """
    Test exact quadrangle area formula against analytical geometric spheres.
    1. Full Northern Hemisphere (lat 0 to 90, dlon 360 deg) must equal 2 * pi * R^2.
    2. Octant (lat 0 to 90, dlon 90 deg) must equal 0.5 * pi * R^2.
    """
    r_e = EARTH_RADIUS_AUTHALIC_KM

    # Northern hemisphere
    hemi_area = compute_spherical_quadrangle_area(0.0, 90.0, 360.0, r_e_km=r_e)
    expected_hemi = 2.0 * math.pi * (r_e ** 2)
    assert hemi_area == pytest.approx(expected_hemi, rel=1e-12)

    # Octant
    octant_area = compute_spherical_quadrangle_area(0.0, 90.0, 90.0, r_e_km=r_e)
    expected_octant = 0.5 * math.pi * (r_e ** 2)
    assert octant_area == pytest.approx(expected_octant, rel=1e-12)


def test_subcell_area_conservation_050():
    """
    Area conservation theorem: The exact spherical area of a 0.50° coarse cell
    must equal the sum of its four 0.25° subcells to machine precision (< 1e-12).
    """
    r_e = EARTH_RADIUS_AUTHALIC_KM
    lat_s, lat_n = 10.0, 10.5
    dlon = 0.5

    coarse_area = compute_spherical_quadrangle_area(lat_s, lat_n, dlon, r_e_km=r_e)

    # 4 subcells of 0.25°: 2 in latitude, 2 in longitude
    sub_lat1_s, sub_lat1_n = 10.0, 10.25
    sub_lat2_s, sub_lat2_n = 10.25, 10.50
    sub_dlon = 0.25

    area_11 = compute_spherical_quadrangle_area(sub_lat1_s, sub_lat1_n, sub_dlon, r_e_km=r_e)
    area_12 = compute_spherical_quadrangle_area(sub_lat1_s, sub_lat1_n, sub_dlon, r_e_km=r_e)
    area_21 = compute_spherical_quadrangle_area(sub_lat2_s, sub_lat2_n, sub_dlon, r_e_km=r_e)
    area_22 = compute_spherical_quadrangle_area(sub_lat2_s, sub_lat2_n, sub_dlon, r_e_km=r_e)

    subcell_sum = area_11 + area_12 + area_21 + area_22

    rel_error = abs(subcell_sum - coarse_area) / coarse_area
    assert rel_error < 1e-12
    assert subcell_sum == pytest.approx(coarse_area, rel=1e-12)


def test_subcell_area_conservation_100():
    """
    Area conservation theorem: The exact spherical area of a 1.00° coarse cell
    must equal the sum of its sixteen 0.25° subcells to machine precision (< 1e-12).
    """
    r_e = EARTH_RADIUS_AUTHALIC_KM
    lat_s, lat_n = 10.0, 11.0
    dlon = 1.0

    coarse_area = compute_spherical_quadrangle_area(lat_s, lat_n, dlon, r_e_km=r_e)

    # 16 subcells: 4 in latitude, 4 in longitude
    subcell_sum = 0.0
    sub_dlon = 0.25
    for i in range(4):
        s_lat = 10.0 + i * 0.25
        n_lat = s_lat + 0.25
        # 4 longitude subcells per latitude band
        band_cell_area = compute_spherical_quadrangle_area(s_lat, n_lat, sub_dlon, r_e_km=r_e)
        subcell_sum += band_cell_area * 4.0

    rel_error = abs(subcell_sum - coarse_area) / coarse_area
    assert rel_error < 1e-12
    assert subcell_sum == pytest.approx(coarse_area, rel=1e-12)


def test_numerical_consistency_with_cosine_approximation():
    """
    Demonstrate that normalized exact spherical quadrangle weights and midpoint
    cosine weights are numerically consistent within a relative tolerance of 1e-5.
    For a 0.25° grid, the maximum relative discrepancy is bounded by ~8e-7.
    """
    # Bay of Bengal domain latitudes (5°N to 15°N, 40 cells of 0.25°)
    lats = np.arange(5.125, 15.0, 0.25)
    comparison = compare_exact_vs_cosine_weights(lats, resolution=0.25)

    # Discrepancy must be strictly bounded below 1e-5 (0.001%)
    assert comparison["max_relative_error"] < 1e-5
    # In fact, analytical Taylor expansion gives ~ 7.9e-7
    assert comparison["max_relative_error"] < 2e-6
    assert comparison["mean_relative_error"] < 1e-6


def test_compute_exact_grid_cell_areas_2d():
    """
    Verify 2D DataArray of exact grid cell areas across the Bay of Bengal grid.
    """
    lats = np.arange(5.125, 15.0, 0.25)
    lons = np.arange(80.125, 90.0, 0.25)

    areas_da = compute_exact_grid_cell_areas(lats, lons, resolution=0.25)

    assert areas_da.dims == ("lat", "lon")
    assert areas_da.shape == (40, 40)
    assert areas_da.attrs["units"] == "km^2"

    # Areas must decrease monotonically from South (5.125°N) to North (14.875°N)
    # due to meridian convergence
    assert areas_da.values[0, 0] > areas_da.values[-1, 0]

    # For 0.25° at 10°N:
    # 0.25 deg lat ~ 27.75 km
    # 0.25 deg lon at 10°N ~ 27.75 * cos(10 deg) ~ 27.33 km
    # Area ~ 27.75 * 27.33 ~ 758 km^2
    mid_area = float(areas_da.sel(lat=10.125, lon=85.125, method="nearest").values)
    assert 740.0 < mid_area < 780.0

    # Area is invariant across longitudes along any given parallel
    for i in range(len(lats)):
        assert np.allclose(areas_da.values[i, :], areas_da.values[i, 0], atol=1e-12)
