"""
Unit tests for spatial parameter map comparison and circular phase statistics.

Verifies:
1. Circular difference calculation across the 0/2pi wrap boundary.
2. Fisher / Jammalamadaka circular correlation coefficient.
3. Multi-resolution map alignment (0.25° vs 0.50° / 1.00°) via area-weighted block reduction.
4. Parameter-specific common support masking.
5. Suppression of phase comparison when amplitude falls below the 0.05°C cutoff.
"""

import math
import numpy as np
import pytest
import xarray as xr

from oceanx.oceanx_engine.analysis.spatial_comparison import (
    compare_parameter_maps,
    compute_circular_correlation,
    compute_circular_difference,
    compute_circular_mean,
)


def test_circular_difference_wrap_boundary():
    """
    Demonstrate that circular difference correctly resolves angles across the +/-pi wrap boundary.
    Example: phi_a = 3.10 rad (~177.6°), phi_b = -3.10 rad (~ -177.6°).
    Linear difference: |-3.10 - 3.10| = 6.20 rad (~355.2°).
    Circular difference: minimal arc is 2*pi - 6.20 ≈ 0.0832 rad (~4.8°).
    """
    phi_a = np.array([3.10])
    phi_b = np.array([-3.10])

    diff_circ = compute_circular_difference(phi_a, phi_b)
    # The minimal signed turn from +3.10 to -3.10 is +0.08318 rad
    assert abs(diff_circ[0]) < 0.10
    assert abs(diff_circ[0]) == pytest.approx(2.0 * math.pi - 6.20, abs=1e-5)


def test_circular_correlation_synthetic():
    """
    Verify circular correlation:
    - Identical phases -> r_c = 1.0
    - Independent uniform phases -> r_c ~ 0.0
    """
    rng = np.random.default_rng(42)
    phi_true = rng.uniform(-np.pi, np.pi, size=200)

    # Identical
    r_perf = compute_circular_correlation(phi_true, phi_true)
    assert r_perf == pytest.approx(1.0, abs=1e-6)

    # Perturbed by small noise (std = 0.1 rad)
    phi_noisy = np.arctan2(np.sin(phi_true + rng.normal(0, 0.1, 200)), np.cos(phi_true + rng.normal(0, 0.1, 200)))
    r_high = compute_circular_correlation(phi_true, phi_noisy)
    assert r_high > 0.95

    # Independent random
    phi_indep = rng.uniform(-np.pi, np.pi, size=200)
    r_null = compute_circular_correlation(phi_true, phi_indep)
    assert abs(r_null) < 0.20


def test_parameter_map_comparison_aligned():
    """
    Verify area-weighted linear comparison for 0.25° vs 0.25° parameter fields.
    """
    lats = np.arange(5.125, 15.0, 0.25)
    lons = np.arange(80.125, 90.0, 0.25)

    # Synthetic baseline trend map: 0.04 °C/yr
    trend_base = np.full((40, 40), 0.04)
    # Synthetic alternative trend map: 0.045 °C/yr (uniform +0.005 shift)
    trend_alt = np.full((40, 40), 0.045)

    da_base = xr.DataArray(trend_base, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})
    da_alt = xr.DataArray(trend_alt, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})

    comp = compare_parameter_maps(da_base, da_alt, parameter_name="trend")

    assert comp.common_support_cells == 1600
    assert comp.mean_difference == pytest.approx(0.005, abs=1e-6)
    assert comp.mean_absolute_difference == pytest.approx(0.005, abs=1e-6)
    assert comp.rmsd == pytest.approx(0.005, abs=1e-6)


def test_parameter_map_comparison_multiresolution():
    """
    Verify that 0.25° baseline map (40x40) is coarsened to 0.50° grid (20x20)
    using area-weighted subcell averaging when compared to a 0.50° alternative map.
    """
    lats_fine = np.arange(5.125, 15.0, 0.25)
    lons_fine = np.arange(80.125, 90.0, 0.25)

    lats_coarse = np.arange(5.25, 15.0, 0.50)
    lons_coarse = np.arange(80.25, 90.0, 0.50)

    # Fine field with latitude gradient
    fine_trend = np.tile(np.linspace(0.02, 0.06, 40)[:, np.newaxis], (1, 40))
    # Coarse field with same gradient
    coarse_trend = np.tile(np.linspace(0.02, 0.06, 20)[:, np.newaxis], (1, 20))

    da_fine = xr.DataArray(fine_trend, dims=("lat", "lon"), coords={"lat": lats_fine, "lon": lons_fine})
    da_coarse = xr.DataArray(coarse_trend, dims=("lat", "lon"), coords={"lat": lats_coarse, "lon": lons_coarse})

    comp = compare_parameter_maps(da_fine, da_coarse, parameter_name="trend")

    assert comp.common_support_cells == 400
    assert comp.pattern_correlation > 0.99
    assert comp.mean_difference == pytest.approx(0.0, abs=1e-3)


def test_phase_comparison_suppression_low_amplitude():
    """
    Verify that phase comparison evaluates only on common-support cells where
    BOTH seasonal amplitudes exceed the 0.05°C operational cutoff.
    """
    lats = np.arange(5.125, 15.0, 0.25)
    lons = np.arange(80.125, 90.0, 0.25)

    phase_base = np.full((40, 40), 1.0)
    phase_alt = np.full((40, 40), 1.2)

    # Half the domain has amplitude 0.8 °C (> 0.05); half has 0.01 °C (< 0.05)
    amp_base = np.full((40, 40), 0.8)
    amp_base[:20, :] = 0.01  # Suppressed

    amp_alt = np.full((40, 40), 0.8)

    da_phase_base = xr.DataArray(phase_base, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})
    da_phase_alt = xr.DataArray(phase_alt, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})
    da_amp_base = xr.DataArray(amp_base, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})
    da_amp_alt = xr.DataArray(amp_alt, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})

    comp = compare_parameter_maps(
        da_phase_base, da_phase_alt,
        parameter_name="phase_radians",
        is_circular=True,
        amp_baseline=da_amp_base,
        amp_alternative=da_amp_alt,
        min_amplitude=0.05,
    )

    # Exactly 800 cells (southern half with amp >= 0.05) admitted; northern 800 excluded!
    assert comp.common_support_cells == 800
    assert comp.mean_difference == pytest.approx(0.2, abs=1e-4)
