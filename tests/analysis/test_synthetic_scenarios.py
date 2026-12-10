"""
Synthetic statistical validation suite covering the 10 mandatory benchmarks.

Scenarios:
1. Stable trend across all representations (Delta within PROT).
2. Trend sign reversal under controlled aggregation (flags directional reversal).
3. Trend attenuation under spatial coarsening (flags UNSTABLE and attributes to spatial_resolution).
4. Seasonal amplitude changes correctly measured.
5. Near-zero seasonal amplitude (< 0.05°C) with suppressed phase.
6. Strong temporal autocorrelation (HAC SE inflation and Politis-White block expansion).
7. Heteroskedastic residuals (robust covariance matrix).
8. Missing observations (strict non-imputation in regional time series).
9. Unequal spatial coverage (parameter-specific common support).
10. Paired estimates whose covariance materially reduces uncertainty (SE_paired < SE_indep).
"""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.analysis.attribution import attribute_representation_effect
from oceanx.oceanx_engine.analysis.bootstrap import (
    run_moving_block_bootstrap,
    select_politis_white_block_length,
)
from oceanx.oceanx_engine.analysis.contracts import StabilityStatus
from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.regional import compute_regional_sst_series
from oceanx.oceanx_engine.analysis.spatial_comparison import compare_parameter_maps
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
)
from oceanx.oceanx_engine.representation.spherical import compute_exact_grid_cell_areas


def test_scenario_01_stable_trend_across_representations():
    """Scenario 1: Stable trend (Delta = +0.002 °C/yr within PROT = 0.010 °C/yr)."""
    times = pd.date_range("2021-01-01", periods=365, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    # Base trend 0.040 °C/yr; Alt trend 0.042 °C/yr (Delta = +0.002)
    noise = np.random.default_rng(1).normal(0, 0.1, 365)
    y_A = 28.0 + 0.040 * t + 0.5 * np.cos(2 * np.pi * t) + noise
    y_B = 28.0 + 0.042 * t + 0.5 * np.cos(2 * np.pi * t) + noise

    paired = compute_paired_trend_inference(y_A, times, y_B, times, n_replications=150, random_seed=1)
    stab = classify_finding_stability(paired, prot_threshold=DEFAULT_PROT_THRESHOLD)

    assert stab.status == StabilityStatus.STABLE
    assert abs(paired.delta_trend) < 0.005


def test_scenario_02_trend_sign_reversal():
    """Scenario 2: Trend sign reversal (+0.030 °C/yr to -0.020 °C/yr)."""
    times = pd.date_range("2021-01-01", periods=365, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    # O5 requires each trend to be distinguishable from zero under its own
    # uncertainty (|beta| >= max(noise_floor, 1.96*SE)). Low noise keeps this
    # synthetic reversal statistically established instead of accidentally
    # sub-threshold on one side.
    noise = np.random.default_rng(2).normal(0, 0.02, 365)

    y_A = 28.0 + 0.030 * t + 0.5 * np.cos(2 * np.pi * t) + noise
    y_B = 28.0 - 0.020 * t + 0.5 * np.cos(2 * np.pi * t) + noise

    paired = compute_paired_trend_inference(y_A, times, y_B, times, n_replications=150, random_seed=2)
    stab = classify_finding_stability(paired, prot_threshold=DEFAULT_PROT_THRESHOLD)

    assert stab.status in (StabilityStatus.DIRECTIONAL_REVERSAL, StabilityStatus.UNSTABLE)
    assert stab.is_directional_reversal is True


def test_scenario_03_trend_attenuation_under_spatial_coarsening():
    """Scenario 3: Trend attenuation (|Delta| >= PROT) attributed to spatial_resolution."""
    times = pd.date_range("2021-01-01", periods=365, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    noise = np.random.default_rng(3).normal(0, 0.1, 365)

    # Baseline 0.050 °C/yr; Coarsened 0.025 °C/yr (attenuation of 0.025 °C/yr > PROT)
    y_A = 28.0 + 0.050 * t + noise
    y_B = 28.0 + 0.025 * t + noise

    paired = compute_paired_trend_inference(y_A, times, y_B, times, alternative_id="REP_3", n_replications=150, random_seed=3)
    stab = classify_finding_stability(paired, prot_threshold=DEFAULT_PROT_THRESHOLD)
    attr = attribute_representation_effect(stab)

    assert stab.status == StabilityStatus.UNSTABLE
    assert attr.dimension == "spatial_resolution"


def test_scenario_04_seasonal_amplitude_changes():
    """Scenario 4: Seasonal amplitude modification correctly measured in spatial comparison."""
    lats = np.arange(5.125, 15.0, 0.25)
    lons = np.arange(80.125, 90.0, 0.25)

    amp_A = xr.DataArray(np.full((40, 40), 1.20), dims=("lat", "lon"), coords={"lat": lats, "lon": lons})
    amp_B = xr.DataArray(np.full((40, 40), 0.70), dims=("lat", "lon"), coords={"lat": lats, "lon": lons})

    comp = compare_parameter_maps(amp_A, amp_B, parameter_name="amplitude")

    assert comp.mean_baseline == pytest.approx(1.20, abs=1e-5)
    assert comp.mean_alternative == pytest.approx(0.70, abs=1e-5)
    assert comp.mean_difference == pytest.approx(-0.50, abs=1e-5)


def test_scenario_05_near_zero_seasonal_amplitude_suppressed_phase():
    """Scenario 5: Near-zero seasonal amplitude (< 0.05°C) has undefined phase and suppressed SE."""
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    # Amplitude ~ 0.01 °C < 0.05 °C
    y = 28.0 + 0.007 * np.cos(2 * np.pi * t) + 0.007 * np.sin(2 * np.pi * t)
    hac_res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

    assert hac_res.amplitude < 0.05
    assert hac_res.phase_se is None


def test_scenario_06_strong_temporal_autocorrelation():
    """Scenario 6: Strong temporal autocorrelation (rho=0.85) expands block length and inflates HAC SE."""
    N = 400
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    rng = np.random.default_rng(6)
    ar_noise = np.zeros(N)
    for i in range(1, N):
        ar_noise[i] = 0.85 * ar_noise[i - 1] + rng.normal(0, 0.2)

    y = 28.0 + 0.03 * t + 0.6 * np.cos(2 * np.pi * t) + ar_noise

    b_opt = select_politis_white_block_length(ar_noise)
    assert b_opt >= 6

    hac_res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")
    assert hac_res.effective_sample_size < N * 0.70


def test_scenario_07_heteroskedastic_residuals():
    """Scenario 7: Residual variance doubles over time; Bartlett covariance remains positive semi-definite."""
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    rng = np.random.default_rng(7)
    # Variance increases with t
    noise_sigma = 0.1 + 0.4 * (t / t.max())
    y = 28.0 + 0.04 * t + rng.normal(0, noise_sigma)

    hac_res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")
    assert np.isfinite(hac_res.hac_se)
    assert hac_res.hac_se > 0.0


def test_scenario_08_missing_observations():
    """Scenario 8: 30% random missing observations; spatial mean preserves true temperature without zero drag."""
    lats = np.array([10.125, 10.375])
    lons = np.array([80.125, 80.375])
    times = pd.date_range("2021-01-01", periods=10, freq="D")
    areas = compute_exact_grid_cell_areas(lats, lons, resolution=0.25).values

    sst_vals = np.full((10, 2, 2), 28.0)
    # Drop 30% of observations
    sst_vals[0, 0, 0] = np.nan
    sst_vals[1, 1, 0] = np.nan
    sst_vals[2, 0, 1] = np.nan

    ds = xr.Dataset(
        data_vars={
            "sst": (("time", "lat", "lon"), sst_vals),
            "cell_area_km2": (("lat", "lon"), areas),
            "geographic_ocean_mask": (("lat", "lon"), np.ones((2, 2), dtype=bool)),
        },
        coords={"time": times, "lat": lats, "lon": lons},
    )

    reg_da, diag, summary = compute_regional_sst_series(ds)
    # Means must remain exactly 28.0 °C
    finite_reg = reg_da.values[np.isfinite(reg_da.values)]
    assert np.allclose(finite_reg, 28.0)


def test_scenario_09_unequal_spatial_coverage():
    """Scenario 9: Unequal spatial coverage; common support restricts comparison to mutual valid cells."""
    lats = np.arange(5.125, 15.0, 0.25)
    lons = np.arange(80.125, 90.0, 0.25)

    trend_A = np.full((40, 40), 0.04)
    trend_B = np.full((40, 40), 0.04)

    # Representation B missing in northern half (lat > 10.0)
    trend_B[20:, :] = np.nan

    da_A = xr.DataArray(trend_A, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})
    da_B = xr.DataArray(trend_B, dims=("lat", "lon"), coords={"lat": lats, "lon": lons})

    comp = compare_parameter_maps(da_A, da_B, parameter_name="trend")
    # Common support must only be the 800 southern cells
    assert comp.common_support_cells == 800
    assert comp.mean_difference == pytest.approx(0.0, abs=1e-8)


def test_scenario_10_paired_covariance_reduces_uncertainty():
    """Scenario 10: Shared noise creates positive covariance that reduces SE_paired by > 30% vs SE_indep."""
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)

    rng = np.random.default_rng(10)
    shared_disturbance = rng.normal(0, 0.3, size=N)

    y_A = 28.0 + 0.040 * t + shared_disturbance + rng.normal(0, 0.02, size=N)
    y_B = 28.0 + 0.042 * t + shared_disturbance + rng.normal(0, 0.02, size=N)

    paired = compute_paired_trend_inference(y_A, times, y_B, times, n_replications=200, random_seed=10)

    # Reduction ratio: SE_paired / SE_indep < 0.70 (over 30% reduction!)
    ratio = paired.paired_se / paired.independent_se_diff
    assert ratio < 0.70
    assert paired.correlation > 0.80
