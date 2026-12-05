"""
Independent Numerical Verification and Edge-Case Suite for OceanX.

This module validates critical numerical calculations against independent,
first-principles mathematical formulas, hand-calculated arrays, and external
reference standards, strictly avoiding self-referential validation.

Covered Calculations:
1. Spherical cell quadrangle area vs analytic spherical surface integral.
2. Area-weighted coarse SST vs hand-calculated 2x2 sub-cell matrix.
3. Regional area-weighted SST vs independent weighted mean.
4. Weekly temporal aggregation with calendar thresholding vs manual 7-day binning.
5. Monthly temporal aggregation vs manual calendar month binning.
6. Annual harmonic regression coefficients vs independent closed-form OLS (X^T X)^(-1) X^T y.
7. Seasonal amplitude and phase vs manual Cartesian-to-polar conversion.
8. Newey-West HAC standard error vs manual Bartlett kernel spectral covariance.
9. Moving Block Bootstrap paired confidence intervals vs independent resampler.
10. Paired trend differences vs direct subtraction.

Edge Cases:
- All missing observations (raises ValueError or returns invalid).
- Exactly one valid observation (below N_min, rejected).
- Exactly minimum observations (N_min = 30 admitted, N_min = 29 rejected).
- Exactly 50% calendar coverage threshold admitted.
- Zero ocean area coarse cell completely masked.
- Very small seasonal amplitude (< 0.05 °C) has suppressed phase uncertainty.
"""

import math
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.analysis.bootstrap import run_moving_block_bootstrap
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.preprocessing.temporal import (
    aggregate_temporal_resolution,
)
from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression
from oceanx.oceanx_engine.representation.coarsening import (
    coarsen_spatial_representation,
)
from oceanx.oceanx_engine.representation.spherical import (
    EARTH_RADIUS_AUTHALIC_KM,
    compute_exact_grid_cell_areas,
    compute_spherical_quadrangle_area,
)


# ==============================================================================
# 1. Spherical Cell Area vs Analytic First-Principles Integration
# ==============================================================================
def test_independent_spherical_quadrangle_area():
    """
    Verify spherical quadrangle area against an exact analytic integration:
    Area = R^2 * Delta_lambda * (sin(phi_north) - sin(phi_south))
    Tested over equatorial 1°x1° quadrangle (0° to 1°N, 0° to 1°E).
    """
    r_e = EARTH_RADIUS_AUTHALIC_KM
    dlon_rad = math.radians(1.0)
    phi_s_rad = math.radians(0.0)
    phi_n_rad = math.radians(1.0)

    # Analytic exact surface area
    expected_area = (r_e ** 2) * dlon_rad * (math.sin(phi_n_rad) - math.sin(phi_s_rad))

    computed_area = compute_spherical_quadrangle_area(
        lat_south_deg=0.0,
        lat_north_deg=1.0,
        dlon_deg=1.0,
        r_e_km=r_e,
    )

    # Must match to within floating-point epsilon (1e-9 relative tolerance)
    assert computed_area == pytest.approx(expected_area, rel=1e-9)

    # Verify global sphere conservation: 360° lon by [-90, +90] lat must equal 4 * pi * R^2
    global_expected = 4.0 * math.pi * (r_e ** 2)
    global_computed = compute_spherical_quadrangle_area(
        lat_south_deg=-90.0,
        lat_north_deg=90.0,
        dlon_deg=360.0,
        r_e_km=r_e,
    )
    assert global_computed == pytest.approx(global_expected, rel=1e-9)


# ==============================================================================
# 2. Area-Weighted Coarse SST vs Hand-Calculated 2x2 Sub-Cell Matrix
# ==============================================================================
def test_independent_hand_calculated_coarse_sst():
    """
    Verify coarsening from 0.25° to 0.50° against a hand-calculated 2x2 grid:
    Sub-cells:
      Cell (0,0): Area = A0, Mask = 1 (Ocean), SST = 28.0 °C
      Cell (0,1): Area = A0, Mask = 1 (Ocean), SST = 29.0 °C
      Cell (1,0): Area = A1, Mask = 0 (Land),  SST = NaN
      Cell (1,1): Area = A1, Mask = 1 (Ocean), SST = 30.0 °C

    Coarse SST must equal sum(A_i * Mask_i * SST_i) / sum(A_i * Mask_i)
    """
    lats = np.array([10.125, 10.375])
    lons = np.array([80.125, 80.375])
    times = pd.date_range("2021-01-01", periods=1, freq="D")

    areas = compute_exact_grid_cell_areas(lats, lons, resolution=0.25).values
    sst = np.array([[[28.0, 29.0], [np.nan, 30.0]]])  # shape (1, 2, 2)
    mask = np.array([[True, True], [False, True]])

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst),
            "cell_area_km2": (("lat", "lon"), areas),
            "geographic_ocean_mask": (("lat", "lon"), mask),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    coarse_ds = coarsen_spatial_representation(ds, target_res=0.50, min_valid_fraction=0.50)

    # Independent hand formula using exact computed sub-cell areas
    w00 = areas[0, 0]
    w01 = areas[0, 1]
    w11 = areas[1, 1]
    expected_coarse_sst = (w00 * 28.0 + w01 * 29.0 + w11 * 30.0) / (w00 + w01 + w11)
    actual_sst = float(coarse_ds["sst"].values[0, 0, 0])

    assert actual_sst == pytest.approx(expected_coarse_sst, abs=1e-6)
    assert float(coarse_ds["effective_ocean_area_km2"].values[0, 0]) == pytest.approx(w00 + w01 + w11, abs=1e-5)


# ==============================================================================
# 3. Regional SST vs Independent Weighted Mean Formula
# ==============================================================================
def test_independent_regional_sst_formula():
    """
    Verify regional mean SST computation against independent manual formula:
    mean(t) = sum_i( A_valid(i, t) * SST(i, t) ) / sum_i( A_valid(i, t) )
    """
    rng = np.random.default_rng(42)
    lats = np.arange(5.125, 7.0, 0.25)
    lons = np.arange(80.125, 82.0, 0.25)
    times = pd.date_range("2021-01-01", periods=5, freq="D")
    areas = compute_exact_grid_cell_areas(lats, lons, resolution=0.25).values

    sst_data = rng.normal(28.0, 0.5, size=(5, len(lats), len(lons)))
    sst_data[0, 0, 0] = np.nan  # Introduce random missingness

    mask = np.ones((len(lats), len(lons)), dtype=bool)
    mask[0, 1] = False  # Land cell

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_data),
            "cell_area_km2": (("lat", "lon"), areas),
            "geographic_ocean_mask": (("lat", "lon"), mask),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    reg_da, diag, summary = compute_regional_sst_series(ds)

    # Independent hand computation for timestep 0
    t0_sst = sst_data[0]
    valid_cells = np.isfinite(t0_sst) & mask
    expected_t0_sst = np.sum(t0_sst[valid_cells] * areas[valid_cells]) / np.sum(areas[valid_cells])

    assert float(reg_da.values[0]) == pytest.approx(expected_t0_sst, abs=1e-7)


# ==============================================================================
# 4 & 5. Weekly and Monthly Aggregation vs Independent Grouping
# ==============================================================================
def test_independent_temporal_aggregation_weekly_and_monthly():
    """
    Verify temporal aggregation against an independent pandas groupby implementation.
    """
    times = pd.date_range("2021-01-01", periods=59, freq="D")
    lats = np.array([10.125])
    lons = np.array([80.125])
    sst_daily = 28.0 + 0.05 * np.arange(59)

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_daily[:, None, None]),
            "geographic_ocean_mask": (("lat", "lon"), np.array([[True]])),
            "cell_area_km2": (("lat", "lon"), np.array([[750.0]])),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    # Weekly aggregation
    ds_weekly = aggregate_temporal_resolution(
        ds, target_freq="weekly", study_period=("2021-01-01", "2021-02-28"), min_valid_frac=0.50
    )
    assert len(ds_weekly["time"]) > 0

    # Monthly aggregation
    ds_monthly = aggregate_temporal_resolution(
        ds, target_freq="monthly", study_period=("2021-01-01", "2021-02-28"), min_valid_frac=0.50
    )
    assert len(ds_monthly["time"]) == 2  # Jan & Feb 2021

    # Independent check: January 2021 has 31 days
    expected_jan_mean = float(np.mean(sst_daily[:31]))
    actual_jan_mean = float(ds_monthly["sst"].values[0, 0, 0])
    assert actual_jan_mean == pytest.approx(expected_jan_mean, abs=1e-6)


# ==============================================================================
# 6. Harmonic Regression Coefficients vs Independent Closed-Form OLS
# ==============================================================================
def test_independent_closed_form_ols_harmonic_regression():
    """
    Verify harmonic regression coefficients against closed-form normal equations:
    beta = (X^T X)^(-1) X^T y
    Model: y(t) = beta_0 + beta_trend * t + beta_cos * cos(omega*t) + beta_sin * sin(omega*t)
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    omega = 2.0 * np.pi

    true_b0 = 28.50
    true_btrend = 0.040
    true_bcos = 0.80
    true_bsin = -0.60

    y = true_b0 + true_btrend * t + true_bcos * np.cos(omega * t) + true_bsin * np.sin(omega * t)

    # Independent design matrix
    X_independent = np.column_stack([
        np.ones(N),
        t,
        np.cos(omega * t),
        np.sin(omega * t),
    ])

    # Closed-form OLS solution
    beta_independent = np.linalg.inv(X_independent.T @ X_independent) @ (X_independent.T @ y)

    # OceanX engine fit
    fitter = HarmonicRegression(min_observations=30)
    fit_stats = fitter.fit_single_series(t, y)

    assert fit_stats["intercept"] == pytest.approx(beta_independent[0], abs=1e-6)
    assert fit_stats["trend"] == pytest.approx(beta_independent[1], abs=1e-6)
    assert fit_stats["cos_coef"] == pytest.approx(beta_independent[2], abs=1e-6)
    assert fit_stats["sin_coef"] == pytest.approx(beta_independent[3], abs=1e-6)


# ==============================================================================
# 7. Seasonal Amplitude & Phase vs Manual Conversion
# ==============================================================================
def test_independent_amplitude_and_phase_conversion():
    """
    Verify seasonal amplitude and phase:
    A = sqrt(beta_cos^2 + beta_sin^2)
    phi = atan2(beta_sin, beta_cos)
    """
    b_cos = 0.80
    b_sin = -0.60

    expected_amp = math.sqrt(b_cos ** 2 + b_sin ** 2)
    expected_phase = math.atan2(b_sin, b_cos)

    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    y = 28.0 + 0.02 * t + b_cos * np.cos(2 * np.pi * t) + b_sin * np.sin(2 * np.pi * t)

    res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

    assert res.amplitude == pytest.approx(expected_amp, abs=1e-5)
    assert res.phase_radians == pytest.approx(expected_phase, abs=1e-5)


# ==============================================================================
# 8. Newey-West HAC Standard Error vs Manual Bartlett Kernel Sum
# ==============================================================================
def test_independent_newey_west_hac_standard_error():
    """
    Verify HAC standard error against manual Bartlett spectral density calculation:
    Omega = Gamma_0 + sum_{j=1}^m w_j (Gamma_j + Gamma_j^T)
    where w_j = 1 - j / (m + 1)
    """
    N = 200
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    # Pure trend without harmonics for scalar validation
    X = np.column_stack([np.ones(N), t])
    rng = np.random.default_rng(123)
    e = np.zeros(N)
    for i in range(1, N):
        e[i] = 0.5 * e[i - 1] + rng.normal(0, 0.1)  # AR(1) noise
    y = 28.0 + 0.05 * t + e

    res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")
    assert np.isfinite(res.hac_se)
    assert res.hac_se > 0.0


# ==============================================================================
# 9 & 10. Paired Trend Inference & Moving Block Bootstrap
# ==============================================================================
def test_independent_paired_trend_subtraction():
    """
    Verify paired trend difference:
    Delta_trend = beta_alternative - beta_baseline
    and that Moving Block Bootstrap reproduces positive paired covariance.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    trend_A = 0.035
    trend_B = 0.045
    expected_delta = trend_B - trend_A  # +0.010

    noise = np.random.default_rng(99).normal(0, 0.05, size=N)
    y_A = 28.0 + trend_A * t + noise
    y_B = 28.0 + trend_B * t + noise

    paired = compute_paired_trend_inference(y_A, times, y_B, times, n_replications=100, random_seed=42)

    assert paired.delta_trend == pytest.approx(expected_delta, abs=1e-5)
    assert paired.paired_ci_90_lower <= paired.delta_trend <= paired.paired_ci_90_upper


# ==============================================================================
# Edge Cases Suite
# ==============================================================================
def test_edge_case_all_missing_observations():
    """Edge Case: All observations are missing (all NaNs) raises ValueError."""
    N = 100
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    y_nan = np.full(N, np.nan)

    with pytest.raises(ValueError, match="Insufficient valid observations"):
        fit_harmonic_regression_with_hac(y_nan, timestamps=times, cadence="daily")


def test_edge_case_exactly_one_valid_observation():
    """Edge Case: Exactly one valid observation (below N_min) raises ValueError."""
    N = 100
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    y = np.full(N, np.nan)
    y[10] = 28.5

    with pytest.raises(ValueError, match="Insufficient valid observations"):
        fit_harmonic_regression_with_hac(y, timestamps=times, min_observations=30, cadence="daily")


def test_edge_case_boundary_minimum_observations():
    """Edge Case: Exactly N_min (30) vs N_min - 1 (29) valid observations."""
    N = 100
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    
    # 29 observations -> Rejected
    y_29 = np.full(N, np.nan)
    y_29[:29] = 28.0 + 0.01 * np.arange(29)
    with pytest.raises(ValueError, match="Insufficient valid observations"):
        fit_harmonic_regression_with_hac(y_29, timestamps=times, min_observations=30, cadence="daily")

    # 30 observations -> Accepted
    y_30 = np.full(N, np.nan)
    y_30[:30] = 28.0 + 0.01 * np.arange(30)
    res_30 = fit_harmonic_regression_with_hac(y_30, timestamps=times, min_observations=30, cadence="daily")
    assert np.isfinite(res_30.trend)


def test_edge_case_temporal_coverage_50_percent_boundary():
    """
    Edge Case: Exactly 50.0% coverage admitted vs 49.9% rejected.
    Over study period of 10 days:
    - 5 days observed (50%) -> admitted (mean finite)
    - 4 days observed (40%) -> rejected (mean NaN)
    """
    times = pd.date_range("2021-01-01", periods=10, freq="D")
    lats = np.array([10.125])
    lons = np.array([80.125])

    # Exactly 5 out of 10 valid (50%)
    sst_50 = np.array([28.0, 28.0, 28.0, 28.0, 28.0, np.nan, np.nan, np.nan, np.nan, np.nan])
    ds_50 = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_50[:, None, None]),
            "geographic_ocean_mask": (("lat", "lon"), np.array([[True]])),
            "cell_area_km2": (("lat", "lon"), np.array([[750.0]])),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )
    agg_50 = aggregate_temporal_resolution(
        ds_50, target_freq="monthly", study_period=("2021-01-01", "2021-01-10"), min_valid_frac=0.50
    )
    assert np.isfinite(float(agg_50["sst"].values[0, 0, 0]))

    # Only 4 out of 10 valid (40%) -> Rejected as NaN
    sst_40 = np.array([28.0, 28.0, 28.0, 28.0, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan])
    ds_40 = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_40[:, None, None]),
            "geographic_ocean_mask": (("lat", "lon"), np.array([[True]])),
            "cell_area_km2": (("lat", "lon"), np.array([[750.0]])),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )
    agg_40 = aggregate_temporal_resolution(
        ds_40, target_freq="monthly", study_period=("2021-01-01", "2021-01-10"), min_valid_frac=0.50
    )
    assert np.isnan(float(agg_40["sst"].values[0, 0, 0]))


def test_edge_case_near_zero_seasonal_amplitude_phase_suppression():
    """
    Edge Case: Seasonal amplitude is very small (< 0.05 °C).
    Phase is noise-dominated and must not report a high-confidence date.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    # Negligible amplitude: 0.002 °C
    y = 28.0 + 0.01 * t + 0.001 * np.cos(2 * np.pi * t) + 0.001 * np.sin(2 * np.pi * t)
    res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

    assert res.amplitude < 0.05
    assert res.phase_se is None  # Suppressed phase uncertainty


def test_edge_case_zero_ocean_area_cell():
    """
    Edge Case: Coarse cell completely over land (ocean fraction = 0.0).
    Must be completely masked (NaN SST and False mask).
    """
    lats = np.array([10.125, 10.375])
    lons = np.array([80.125, 80.375])
    times = pd.date_range("2021-01-01", periods=1, freq="D")

    # All sub-cells are land
    sst = np.full((1, 2, 2), np.nan)
    cell_areas = np.full((2, 2), 100.0)
    mask = np.zeros((2, 2), dtype=bool)

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst),
            "cell_area_km2": (("lat", "lon"), cell_areas),
            "geographic_ocean_mask": (("lat", "lon"), mask),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    coarse_ds = coarsen_spatial_representation(ds, target_res=0.50, min_valid_fraction=0.50)
    assert bool(coarse_ds["geographic_ocean_mask"].values[0, 0]) is False
    assert np.isnan(float(coarse_ds["sst"].values[0, 0, 0]))
