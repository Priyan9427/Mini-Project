"""
Unit and numerical validation tests for Harmonic Regression Engine.

Verifies:
- Machine-precision recovery of known ground-truth parameters (noise-free).
- Robust recovery under Gaussian observational noise.
- Vectorized 3D grid vs. 1D single-pixel equivalence (for complete and incomplete series).
- Correct handling of permanent land pixels (strictly NaN).
- Handling of random missing observations and distinct missing-data patterns across pixels.
- Rejection of pixels/series below the minimum observation threshold across all paths (1D, partially observed 3D, fully observed 3D).
- Rank-deficient time samples and ill-conditioned design matrices return NaN.
- Constant SST series behavior (zero trend, zero amplitude, zero R^2, unidentifiable phase).
- Very low seasonal amplitude numerical stability.
- Operational cutoff boundary values (below, at, and above min_amplitude).
- Reference origin semantics with non-January-1 origins.
- Phase angles around 0, +pi/2, -pi/2, and -pi/+pi boundaries.
- Gregorian calendar day-of-year and date of predicted peak SST (leap vs non-leap years).
- Residual algebraic identity (y = y_hat + e on valid cells, NaN on missing/rejected cells).
"""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.regression.harmonic import (
    HarmonicRegression,
    SOLAR_YEAR_DAYS,
    MAX_CONDITION_NUMBER,
)
from oceanx.oceanx_engine.ingestion.validation import CoordinateError
from tests.fixtures.synthetic_datasets import create_synthetic_harmonic_dataset


def test_regression_package_imports_standalone_without_cycle():
    """Importing the regression package first must not trigger an analysis cycle."""
    result = subprocess.run(
        [sys.executable, "-c", "import oceanx.oceanx_engine.regression.harmonic"],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr


def test_noise_free_ground_truth_recovery():
    ds, gt = create_synthetic_harmonic_dataset(
        num_years=3.0,
        beta_0=28.5,
        beta_1=0.35,
        beta_2=1.20,
        beta_3=0.80,
        noise_std=0.0,
        include_land=True,
    )
    sst = ds["sst"]

    model = HarmonicRegression(min_observations=30)
    fit_ds = model.fit(sst)

    ocean_pixel = fit_ds.isel(lat=20, lon=20)
    assert fit_ds["valid_observations"].isel(lat=20, lon=20) == gt["num_days"]

    # Parameter recovery within strict tolerance
    assert ocean_pixel["intercept"].values == pytest.approx(gt["beta_0"], abs=1e-4)
    assert ocean_pixel["trend"].values == pytest.approx(gt["beta_1"], abs=1e-4)
    assert ocean_pixel["cos_coef"].values == pytest.approx(gt["beta_2"], abs=1e-4)
    assert ocean_pixel["sin_coef"].values == pytest.approx(gt["beta_3"], abs=1e-4)
    assert ocean_pixel["amplitude"].values == pytest.approx(gt["amplitude"], abs=1e-4)
    assert ocean_pixel["phase_radians"].values == pytest.approx(gt["phase_radians"], abs=1e-4)
    assert ocean_pixel["cycle_day_of_peak"].values == pytest.approx(gt["day_of_peak"], abs=0.1)
    assert ocean_pixel["day_of_peak"].values == pytest.approx(gt["day_of_peak"], abs=0.1)

    # Goodness-of-fit
    assert ocean_pixel["r_squared"].values == pytest.approx(1.0, abs=1e-4)
    assert ocean_pixel["rmse"].values == pytest.approx(0.0, abs=1e-4)


def test_noisy_parameter_recovery():
    ds, gt = create_synthetic_harmonic_dataset(
        num_years=5.0,
        beta_0=28.5,
        beta_1=0.35,
        beta_2=1.20,
        beta_3=0.80,
        noise_std=0.20,
        include_land=False,
        seed=123,
    )
    sst = ds["sst"]

    model = HarmonicRegression(min_observations=30)
    fit_ds = model.fit(sst)

    mean_intercept = float(fit_ds["intercept"].mean().values)
    mean_trend = float(fit_ds["trend"].mean().values)
    mean_amp = float(fit_ds["amplitude"].mean().values)
    mean_r2 = float(fit_ds["r_squared"].mean().values)

    assert mean_intercept == pytest.approx(gt["beta_0"], abs=0.05)
    assert mean_trend == pytest.approx(gt["beta_1"], abs=0.05)
    assert mean_amp == pytest.approx(gt["amplitude"], abs=0.05)
    assert mean_r2 > 0.90


def test_vectorized_vs_single_series_equivalence_complete_and_incomplete():
    # Dataset with both complete and incomplete pixel series
    ds, gt = create_synthetic_harmonic_dataset(num_years=2.0, noise_std=0.10)
    sst = ds["sst"].copy(deep=True)

    # Pixel (15, 25): complete series
    # Pixel (16, 26): missing 15 random observations
    rng = np.random.default_rng(seed=42)
    missing_idx = rng.choice(len(sst.time), size=15, replace=False)
    sst.values[missing_idx, 16, 26] = np.nan

    model = HarmonicRegression(min_observations=30)
    fit_3d = model.fit(sst)

    for lat_idx, lon_idx in [(15, 25), (16, 26)]:
        series_1d = sst.isel(lat=lat_idx, lon=lon_idx)
        fit_1d = model.fit(series_1d)

        for param in ["intercept", "trend", "cos_coef", "sin_coef", "amplitude", "phase_radians", "r_squared", "rmse", "amplitude_to_rmse_ratio"]:
            val_3d = float(fit_3d[param].isel(lat=lat_idx, lon=lon_idx).values)
            val_1d = float(fit_1d[param].values)
            assert val_3d == pytest.approx(val_1d, rel=1e-7, abs=1e-7)


def test_random_missing_data_patterns_across_pixels():
    """Verify different pixels with different missingness masks are each fitted on valid data."""
    ds, gt = create_synthetic_harmonic_dataset(num_years=3.0, noise_std=0.0)
    sst = ds["sst"].copy(deep=True)

    rng = np.random.default_rng(seed=99)
    # Mask out 20 random dates at pixel A (10, 10)
    idx_a = rng.choice(len(sst.time), size=20, replace=False)
    sst.values[idx_a, 10, 10] = np.nan

    # Mask out 50 different random dates at pixel B (20, 20)
    idx_b = rng.choice(len(sst.time), size=50, replace=False)
    sst.values[idx_b, 20, 20] = np.nan

    model = HarmonicRegression(min_observations=30)
    fit_ds = model.fit(sst)

    # Both pixels must recover ground truth parameters to high precision
    for (i, j), num_miss in [((10, 10), 20), ((20, 20), 50)]:
        px = fit_ds.isel(lat=i, lon=j)
        assert px["valid_observations"].values == gt["num_days"] - num_miss
        assert px["intercept"].values == pytest.approx(gt["beta_0"], abs=1e-3)
        assert px["trend"].values == pytest.approx(gt["beta_1"], abs=1e-3)
        assert px["amplitude"].values == pytest.approx(gt["amplitude"], abs=1e-3)
        assert px["r_squared"].values == pytest.approx(1.0, abs=1e-4)


def test_rank_deficient_and_ill_conditioned_designs():
    """Verify that rank-deficient time samples (< 4 distinct points) return NaN."""
    # Only 3 timesteps -> Cannot fit 4 parameters
    times = pd.date_range("2021-01-01", periods=3, freq="D")
    da = xr.DataArray(np.array([28.0, 28.5, 29.0]), dims=["time"], coords={"time": times})

    model = HarmonicRegression(min_observations=3)
    fit_res = model.fit(da)
    assert np.isnan(fit_res["intercept"].values)
    assert np.isnan(fit_res["trend"].values)
    assert np.isnan(fit_res["amplitude"].values)

    # Identical timestamps (duplicate timestamps) must raise CoordinateError
    times_dup = [pd.Timestamp("2021-01-01")] * 35
    da_dup = xr.DataArray(np.full(35, 28.0), dims=["time"], coords={"time": times_dup})
    model_dup = HarmonicRegression(min_observations=30)
    with pytest.raises(CoordinateError, match="Duplicate timestamps"):
        model_dup.fit(da_dup)

    # Non-monotonic timestamps must raise CoordinateError
    times_non_mono = pd.to_datetime(["2021-01-05", "2021-01-02", "2021-01-03", "2021-01-04"])
    da_non_mono = xr.DataArray(np.array([28.0, 28.1, 28.2, 28.3]), dims=["time"], coords={"time": times_non_mono})
    with pytest.raises(CoordinateError, match="strictly monotonic"):
        model.fit(da_non_mono)


def test_constant_sst_series():
    """Constant SST must yield trend=0, amplitude=0, R^2=0 without numerical errors and NaN for peak timing."""
    times = pd.date_range("2021-01-01", periods=365, freq="D")
    da_const = xr.DataArray(np.full(365, 28.5), dims=["time"], coords={"time": times})

    model = HarmonicRegression(min_observations=30)
    fit_ds = model.fit(da_const)

    assert fit_ds["intercept"].values == pytest.approx(28.5, abs=1e-6)
    assert fit_ds["trend"].values == pytest.approx(0.0, abs=1e-6)
    assert fit_ds["amplitude"].values == pytest.approx(0.0, abs=1e-6)
    assert fit_ds["r_squared"].values == 0.0
    assert fit_ds["rmse"].values == pytest.approx(0.0, abs=1e-6)
    assert fit_ds["amplitude_to_rmse_ratio"].values == 0.0
    # Amplitude < min_amplitude (0.05 degC) must return NaN for phase and peak metrics
    assert np.isnan(fit_ds["phase_radians"].values)
    assert np.isnan(fit_ds["cycle_day_of_peak"].values)
    assert np.isnan(fit_ds["annual_peak_doy"].values)
    assert fit_ds["annual_peak_date"].values == ""


def test_very_low_seasonal_amplitude():
    """Very low seasonal amplitude (A = 1e-6) should be numerically stable with unidentifiable phase."""
    ds, gt = create_synthetic_harmonic_dataset(
        num_years=2.0,
        beta_0=28.0,
        beta_1=0.1,
        beta_2=1e-6,
        beta_3=0.0,
        noise_std=0.0,
        include_land=False,
    )
    model = HarmonicRegression(min_observations=30)
    fit_ds = model.fit(ds["sst"])

    px = fit_ds.isel(lat=5, lon=5)
    # float32 dynamic range around 28.0 allows ~5% precision for 1e-6
    assert px["amplitude"].values == pytest.approx(1e-6, rel=0.05)
    # Below min_amplitude (0.05 degC), phase and peak timing must evaluate to NaN / empty string
    assert np.isnan(px["phase_radians"].values)
    assert np.isnan(px["cycle_day_of_peak"].values)
    assert np.isnan(px["annual_peak_doy"].values)
    assert px["annual_peak_date"].values == ""


def test_identifiable_seasonal_amplitude():
    """Identifiable seasonal amplitude (A >= 0.05 degC) yields exact phase and peak timing."""
    ds, gt = create_synthetic_harmonic_dataset(
        num_years=2.0,
        beta_0=28.0,
        beta_1=0.1,
        beta_2=1.0,
        beta_3=1.0,
        noise_std=0.0,
        include_land=False,
    )
    model = HarmonicRegression(min_observations=30)
    fit_ds = model.fit(ds["sst"])

    px = fit_ds.isel(lat=5, lon=5)
    expected_amp = np.hypot(1.0, 1.0)
    expected_phase = np.arctan2(1.0, 1.0)
    assert px["amplitude"].values == pytest.approx(expected_amp, abs=1e-4)
    assert px["phase_radians"].values == pytest.approx(expected_phase, abs=1e-4)
    assert not np.isnan(px["cycle_day_of_peak"].values)
    assert not np.isnan(px["annual_peak_doy"].values)
    assert px["annual_peak_date"].values != ""


def test_contract_consistency_1d_vs_3d():
    """Ensure 1D and 3D fit outputs have identical variable names, types, and structure."""
    ds, _ = create_synthetic_harmonic_dataset(num_years=1.0, include_land=False)
    model = HarmonicRegression(include_residuals=True)

    fit_3d = model.fit(ds["sst"])
    fit_1d = model.fit(ds["sst"].isel(lat=2, lon=2))

    # All data variables in 3D should be present in 1D
    assert set(fit_3d.data_vars.keys()) == set(fit_1d.data_vars.keys())
    for var in fit_3d.data_vars:
        if var in ["fitted_values", "residuals"]:
            assert "time" in fit_3d[var].dims
            assert "time" in fit_1d[var].dims
        elif var == "annual_peak_date":
            assert fit_3d[var].dtype == object
            assert isinstance(str(fit_1d[var].values), str)
        elif var == "valid_observations":
            assert np.issubdtype(fit_3d[var].dtype, np.integer)
            assert np.issubdtype(fit_1d[var].dtype, np.integer)
        else:
            assert np.issubdtype(fit_3d[var].dtype, np.floating)
            assert np.issubdtype(fit_1d[var].dtype, np.floating)


def test_min_observations_enforced_across_all_paths():
    """
    Verify min_observations is strictly enforced across 1D, partially observed 3D,
    and fully observed 3D paths:
    - Input with fewer than min_observations is rejected in all three paths.
    - Preserves actual valid-observation count even when fit is rejected.
    - Produces NaN for all parameters, diagnostics, fitted values, and residuals.
    - Input with exactly min_observations and more than min_observations succeeds.
    """
    model = HarmonicRegression(min_observations=30, include_residuals=True)

    # 1. Fully observed 3D input with fewer than min_observations (N = 20 < 30)
    times_short = pd.date_range("2021-01-01", periods=20, freq="D")
    lats = np.array([5.0, 5.25])
    lons = np.array([80.0, 80.25])
    data_fully_obs_short = np.full((20, 2, 2), 28.0)
    da_3d_short = xr.DataArray(
        data_fully_obs_short,
        dims=["time", "lat", "lon"],
        coords={"time": times_short, "lat": lats, "lon": lons},
    )

    fit_3d_short = model.fit(da_3d_short)
    # Must reject all pixels
    assert np.all(np.isnan(fit_3d_short["intercept"].values))
    assert np.all(np.isnan(fit_3d_short["trend"].values))
    assert np.all(np.isnan(fit_3d_short["amplitude"].values))
    assert np.all(np.isnan(fit_3d_short["phase_radians"].values))
    assert np.all(np.isnan(fit_3d_short["r_squared"].values))
    assert np.all(np.isnan(fit_3d_short["rmse"].values))
    assert np.all(np.isnan(fit_3d_short["amplitude_to_rmse_ratio"].values))
    assert np.all(fit_3d_short["annual_peak_date"].values == "")
    # Actual valid count must be preserved (20), NOT 0!
    assert np.all(fit_3d_short["valid_observations"].values == 20)
    # Fitted values and residuals must be NaN
    assert np.all(np.isnan(fit_3d_short["fitted_values"].values))
    assert np.all(np.isnan(fit_3d_short["residuals"].values))

    # 2. 1D input with fewer than min_observations (N = 20 < 30)
    da_1d_short = da_3d_short.isel(lat=0, lon=0)
    fit_1d_short = model.fit(da_1d_short)
    assert np.isnan(fit_1d_short["intercept"].values)
    assert np.isnan(fit_1d_short["trend"].values)
    assert np.isnan(fit_1d_short["amplitude"].values)
    assert np.isnan(fit_1d_short["phase_radians"].values)
    assert np.isnan(fit_1d_short["r_squared"].values)
    assert np.isnan(fit_1d_short["rmse"].values)
    assert np.isnan(fit_1d_short["amplitude_to_rmse_ratio"].values)
    assert fit_1d_short["annual_peak_date"].values == ""
    assert fit_1d_short["valid_observations"].values == 20
    assert np.all(np.isnan(fit_1d_short["fitted_values"].values))
    assert np.all(np.isnan(fit_1d_short["residuals"].values))

    # 3. 3D input with N = 40:
    # Pixel (0, 0): partially observed with 15 valid points (< 30) -> rejected
    # Pixel (0, 1): partially observed with exactly 30 valid points -> accepted
    # Pixel (1, 0): partially observed with 35 valid points -> accepted
    # Pixel (1, 1): fully observed with 40 valid points -> accepted
    times_40 = pd.date_range("2021-01-01", periods=40, freq="D")
    t_vals = np.arange(40) / 365.25
    signal = 28.0 + 1.2 * np.cos(2.0 * np.pi * t_vals) + 0.8 * np.sin(2.0 * np.pi * t_vals)
    data_mix = np.zeros((40, 2, 2))
    for i in range(2):
        for j in range(2):
            data_mix[:, i, j] = signal

    data_mix[15:, 0, 0] = np.nan   # 15 valid
    data_mix[30:, 0, 1] = np.nan   # 30 valid
    data_mix[35:, 1, 0] = np.nan   # 35 valid
    # (1, 1) has 40 valid

    da_mix = xr.DataArray(
        data_mix,
        dims=["time", "lat", "lon"],
        coords={"time": times_40, "lat": lats, "lon": lons},
    )
    fit_mix = model.fit(da_mix)

    # Pixel (0, 0): rejected (< 30)
    assert fit_mix["valid_observations"].values[0, 0] == 15
    assert np.isnan(fit_mix["intercept"].values[0, 0])
    assert np.isnan(fit_mix["amplitude"].values[0, 0])
    assert np.all(np.isnan(fit_mix["fitted_values"].values[:, 0, 0]))
    assert np.all(np.isnan(fit_mix["residuals"].values[:, 0, 0]))

    # Pixel (0, 1): accepted (exactly 30)
    assert fit_mix["valid_observations"].values[0, 1] == 30
    assert np.isfinite(fit_mix["intercept"].values[0, 1])
    assert np.isfinite(fit_mix["amplitude"].values[0, 1])
    assert np.all(np.isfinite(fit_mix["fitted_values"].values[:, 0, 1]))
    assert np.all(np.isfinite(fit_mix["residuals"].values[:30, 0, 1]))
    assert np.all(np.isnan(fit_mix["residuals"].values[30:, 0, 1]))

    # Pixel (1, 0): accepted (35 valid)
    assert fit_mix["valid_observations"].values[1, 0] == 35
    assert np.isfinite(fit_mix["intercept"].values[1, 0])

    # Pixel (1, 1): accepted (40 valid)
    assert fit_mix["valid_observations"].values[1, 1] == 40
    assert np.isfinite(fit_mix["intercept"].values[1, 1])

    # 4. Compare identical 1D series for rejected and accepted cases
    fit_1d_rejected = model.fit(da_mix.isel(lat=0, lon=0))
    assert fit_1d_rejected["valid_observations"].values == 15
    assert np.isnan(fit_1d_rejected["intercept"].values)
    assert np.all(np.isnan(fit_1d_rejected["fitted_values"].values))
    assert np.all(np.isnan(fit_1d_rejected["residuals"].values))

    fit_1d_exact = model.fit(da_mix.isel(lat=0, lon=1))
    assert fit_1d_exact["valid_observations"].values == 30
    assert fit_1d_exact["intercept"].values == pytest.approx(fit_mix["intercept"].values[0, 1])
    assert fit_1d_exact["amplitude"].values == pytest.approx(fit_mix["amplitude"].values[0, 1])


def test_amplitude_operational_cutoff_boundary_values():
    """
    Verify operational cutoff boundary behavior (min_amplitude = 0.05 degC):
    - A = 0.0499 (immediately below): amplitude is estimated, phase & peak timing are NaN / empty.
    - A = 0.0500 (exactly at cutoff): phase & peak timing are valid.
    - A = 0.0501 (immediately above): phase & peak timing are valid.
    - Constant series (A = 0.0) and near-constant (A = 1e-6): phase & peak timing are NaN / empty.
    - 1D and 3D paths make identical identifiability decisions.
    """
    cutoff = 0.05
    model = HarmonicRegression(min_observations=30, min_amplitude=cutoff)

    times = pd.date_range("2021-01-01", periods=365, freq="D")
    t = np.arange(365) / 365.25
    omega = 2.0 * np.pi

    lats = np.array([5.0])
    lons = np.array([80.0])

    amplitudes = [0.0499, 0.0500, 0.0501, 0.0, 1e-6]
    expected_identifiable = [False, True, True, False, False]

    for amp, exp_ident in zip(amplitudes, expected_identifiable):
        signal = 28.0 + amp * np.cos(omega * t)
        da_1d = xr.DataArray(signal, dims=["time"], coords={"time": times})
        da_3d = xr.DataArray(
            signal[:, None, None],
            dims=["time", "lat", "lon"],
            coords={"time": times, "lat": lats, "lon": lons},
        )

        fit_1d = model.fit(da_1d)
        fit_3d = model.fit(da_3d)

        # Amplitude and regression coefficients remain available even when phase is suppressed
        assert fit_1d["amplitude"].values == pytest.approx(amp, abs=1e-5)
        assert float(fit_3d["amplitude"].values[0, 0]) == pytest.approx(amp, abs=1e-5)
        assert np.isfinite(fit_1d["intercept"].values)
        assert np.isfinite(fit_1d["trend"].values)
        assert np.isfinite(fit_1d["cos_coef"].values)
        assert np.isfinite(fit_1d["sin_coef"].values)
        assert np.isfinite(fit_3d["intercept"].values[0, 0])
        assert np.isfinite(fit_3d["trend"].values[0, 0])
        assert np.isfinite(fit_3d["cos_coef"].values[0, 0])
        assert np.isfinite(fit_3d["sin_coef"].values[0, 0])
        assert fit_1d["intercept"].values == pytest.approx(float(fit_3d["intercept"].values[0, 0]), abs=1e-10)
        assert fit_1d["trend"].values == pytest.approx(float(fit_3d["trend"].values[0, 0]), abs=1e-10)
        assert fit_1d["cos_coef"].values == pytest.approx(float(fit_3d["cos_coef"].values[0, 0]), abs=1e-10)
        assert fit_1d["sin_coef"].values == pytest.approx(float(fit_3d["sin_coef"].values[0, 0]), abs=1e-10)

        # Phase identifiability decision must be identical in 1D and 3D
        if exp_ident:
            assert np.isfinite(fit_1d["phase_radians"].values)
            assert np.isfinite(fit_3d["phase_radians"].values[0, 0])
            assert fit_1d["annual_peak_date"].values != ""
            assert fit_3d["annual_peak_date"].values[0, 0] != ""
            assert not np.isnan(fit_1d["cycle_day_of_peak"].values)
            assert not np.isnan(fit_3d["cycle_day_of_peak"].values[0, 0])
        else:
            assert np.isnan(fit_1d["phase_radians"].values)
            assert np.isnan(fit_3d["phase_radians"].values[0, 0])
            assert fit_1d["annual_peak_date"].values == ""
            assert fit_3d["annual_peak_date"].values[0, 0] == ""
            assert np.isnan(fit_1d["cycle_day_of_peak"].values)
            assert np.isnan(fit_3d["cycle_day_of_peak"].values[0, 0])


def test_amplitude_cutoff_with_missing_data_and_configurable_threshold():
    """
    Verify operational amplitude cutoff with configurable threshold and missing data:
    1. Configurable threshold:
       - Setting min_amplitude = 0.10 degC shifts the operational boundary to 0.10 degC:
         A = 0.099 is suppressed, A = 0.100 and A = 0.101 are identified.
    2. Missing data behavior around operational cutoff:
       - When time series contains missing data (e.g. 50 NaNs out of 365 days, N_valid = 315 >= 30):
         - Coefficients and amplitude remain accurately recovered.
         - For A = 0.0499 (below 0.05 cutoff), phase & peak timing evaluate to NaN / empty string.
         - For A = 0.0501 (above 0.05 cutoff), phase & peak timing evaluate to finite values.
         - 1D and 3D paths make identical identifiability decisions and parameter estimates.
    3. Missing data below min_observations:
       - When missing data leaves N_valid = 20 < 30, all regression outputs evaluate to NaN.
    """
    # 1. Configurable threshold (0.10 degC)
    custom_cutoff = 0.10
    model_custom = HarmonicRegression(min_observations=30, min_amplitude=custom_cutoff)

    times = pd.date_range("2021-01-01", periods=365, freq="D")
    t = np.arange(365) / 365.25
    omega = 2.0 * np.pi
    lats = np.array([5.0])
    lons = np.array([80.0])

    for amp, exp_ident in [(0.099, False), (0.100, True), (0.101, True)]:
        signal = 28.0 + amp * np.cos(omega * t)
        da_1d = xr.DataArray(signal, dims=["time"], coords={"time": times})
        da_3d = xr.DataArray(
            signal[:, None, None],
            dims=["time", "lat", "lon"],
            coords={"time": times, "lat": lats, "lon": lons},
        )
        fit_1d = model_custom.fit(da_1d)
        fit_3d = model_custom.fit(da_3d)

        # Baseline parameters and amplitude remain available and finite in both paths
        assert fit_1d["amplitude"].values == pytest.approx(amp, abs=1e-5)
        assert float(fit_3d["amplitude"].values[0, 0]) == pytest.approx(amp, abs=1e-5)
        assert np.isfinite(fit_1d["intercept"].values)
        assert np.isfinite(fit_3d["intercept"].values[0, 0])

        if exp_ident:
            assert np.isfinite(fit_1d["phase_radians"].values)
            assert np.isfinite(fit_3d["phase_radians"].values[0, 0])
            assert fit_1d["annual_peak_date"].values != ""
            assert fit_3d["annual_peak_date"].values[0, 0] != ""
        else:
            assert np.isnan(fit_1d["phase_radians"].values)
            assert np.isnan(fit_3d["phase_radians"].values[0, 0])
            assert fit_1d["annual_peak_date"].values == ""
            assert fit_3d["annual_peak_date"].values[0, 0] == ""

    # 2. Missing data behavior around default 0.05 cutoff
    model_default = HarmonicRegression(min_observations=30, min_amplitude=0.05)
    rng = np.random.default_rng(42)
    nan_mask = rng.random(365) < 0.15  # ~15% missing data (~55 days)

    for amp, exp_ident in [(0.0499, False), (0.0501, True)]:
        sig = 28.0 + amp * np.cos(omega * t)
        sig[nan_mask] = np.nan
        n_valid = int(np.sum(np.isfinite(sig)))
        assert n_valid >= 30

        da_1d = xr.DataArray(sig, dims=["time"], coords={"time": times})
        da_3d = xr.DataArray(
            sig[:, None, None],
            dims=["time", "lat", "lon"],
            coords={"time": times, "lat": lats, "lon": lons},
        )

        fit_1d = model_default.fit(da_1d)
        fit_3d = model_default.fit(da_3d)

        assert fit_1d["valid_observations"].values == n_valid
        assert fit_3d["valid_observations"].values[0, 0] == n_valid
        assert fit_1d["amplitude"].values == pytest.approx(amp, abs=1e-4)
        assert float(fit_3d["amplitude"].values[0, 0]) == pytest.approx(amp, abs=1e-4)
        assert np.isfinite(fit_1d["intercept"].values)
        assert np.isfinite(fit_3d["intercept"].values[0, 0])

        if exp_ident:
            assert np.isfinite(fit_1d["phase_radians"].values)
            assert np.isfinite(fit_3d["phase_radians"].values[0, 0])
            assert fit_1d["annual_peak_date"].values != ""
            assert fit_3d["annual_peak_date"].values[0, 0] != ""
        else:
            assert np.isnan(fit_1d["phase_radians"].values)
            assert np.isnan(fit_3d["phase_radians"].values[0, 0])
            assert fit_1d["annual_peak_date"].values == ""
            assert fit_3d["annual_peak_date"].values[0, 0] == ""

        # Numerical identity between 1D and 3D with missing data
        assert fit_1d["intercept"].values == pytest.approx(float(fit_3d["intercept"].values[0, 0]), abs=1e-12)
        assert fit_1d["amplitude"].values == pytest.approx(float(fit_3d["amplitude"].values[0, 0]), abs=1e-12)

    # 3. Missing data below min_observations (N_valid = 20 < 30)
    sig_too_short = np.full(365, np.nan)
    sig_too_short[:20] = 28.0 + 0.1 * np.cos(omega * t[:20])
    da_1d_short = xr.DataArray(sig_too_short, dims=["time"], coords={"time": times})
    da_3d_short = xr.DataArray(
        sig_too_short[:, None, None],
        dims=["time", "lat", "lon"],
        coords={"time": times, "lat": lats, "lon": lons},
    )
    fit_1d_short = model_default.fit(da_1d_short)
    fit_3d_short = model_default.fit(da_3d_short)
    assert fit_1d_short["valid_observations"].values == 20
    assert fit_3d_short["valid_observations"].values[0, 0] == 20
    assert np.isnan(fit_1d_short["amplitude"].values)
    assert np.isnan(fit_3d_short["amplitude"].values[0, 0])
    assert np.isnan(fit_1d_short["phase_radians"].values)
    assert np.isnan(fit_3d_short["phase_radians"].values[0, 0])
    assert fit_1d_short["annual_peak_date"].values == ""
    assert fit_3d_short["annual_peak_date"].values[0, 0] == ""


def test_reference_origin_january_first_vs_non_january_first():
    """
    Verify reference-origin semantics across January 1 and non-January 1 origins:
    - Phase theta and cycle_day_of_peak are cycle-relative and invariant to calendar conventions.
    - annual_peak_doy and annual_peak_date are calendar projections explicitly dependent on time_origin.
    - 1D and 3D paths produce identical results.
    - Mathematical consistency: cycle_day_of_peak == ((theta / 2pi) % 1) * period_days + 1.0.
    """
    omega = 2.0 * np.pi
    lats = np.array([5.0])
    lons = np.array([80.0])

    # Case A: January 1 origin (2021-01-01)
    origin_jan = pd.Timestamp("2021-01-01")
    times_jan = pd.date_range("2021-01-01", periods=365, freq="D")
    t_jan = np.arange(365) / 365.25
    # theta = pi/2 -> sin term positive: y = 28 + 1.5 * sin(omega * t)
    # Peak at quarter cycle (t_cycle = 0.25, approx 91.3125 days)
    sig_jan = 28.0 + 1.5 * np.sin(omega * t_jan)
    da_1d_jan = xr.DataArray(sig_jan, dims=["time"], coords={"time": times_jan})
    da_3d_jan = xr.DataArray(
        sig_jan[:, None, None],
        dims=["time", "lat", "lon"],
        coords={"time": times_jan, "lat": lats, "lon": lons},
    )

    model_jan = HarmonicRegression(time_origin=origin_jan)
    fit_1d_jan = model_jan.fit(da_1d_jan)
    fit_3d_jan = model_jan.fit(da_3d_jan)

    # Case B: July 1 origin (2021-07-01)
    origin_jul = pd.Timestamp("2021-07-01")
    times_jul = pd.date_range("2021-07-01", periods=365, freq="D")
    t_jul = np.arange(365) / 365.25
    sig_jul = 28.0 + 1.5 * np.sin(omega * t_jul)
    da_1d_jul = xr.DataArray(sig_jul, dims=["time"], coords={"time": times_jul})
    da_3d_jul = xr.DataArray(
        sig_jul[:, None, None],
        dims=["time", "lat", "lon"],
        coords={"time": times_jul, "lat": lats, "lon": lons},
    )

    model_jul = HarmonicRegression(time_origin=origin_jul)
    fit_1d_jul = model_jul.fit(da_1d_jul)
    fit_3d_jul = model_jul.fit(da_3d_jul)

    # 1. Cycle-relative peak timing is identical between Jan 1 and Jul 1 models
    expected_cycle_day = (0.25 * 365.25) + 1.0
    assert fit_1d_jan["cycle_day_of_peak"].values == pytest.approx(expected_cycle_day, abs=0.1)
    assert fit_1d_jul["cycle_day_of_peak"].values == pytest.approx(expected_cycle_day, abs=0.1)
    assert float(fit_3d_jan["cycle_day_of_peak"].values[0, 0]) == pytest.approx(expected_cycle_day, abs=0.1)
    assert float(fit_3d_jul["cycle_day_of_peak"].values[0, 0]) == pytest.approx(expected_cycle_day, abs=0.1)

    # 2. Mathematical consistency between phase and cycle_day_of_peak
    theta_jan = fit_1d_jan["phase_radians"].values
    t_cycle_calc = (theta_jan / (2.0 * np.pi)) % 1.0
    assert fit_1d_jan["cycle_day_of_peak"].values == pytest.approx((t_cycle_calc * 365.25) + 1.0, abs=1e-10)

    # 3. Calendar date and DOY depend on time_origin:
    # Jan 1 model: 2021-01-01 + 91.31 days = 2021-04-02 (DOY 92)
    assert fit_1d_jan["annual_peak_date"].values == "04-02"
    assert fit_3d_jan["annual_peak_date"].values[0, 0] == "04-02"
    assert fit_1d_jan["annual_peak_doy"].values == 92.0
    assert fit_3d_jan["annual_peak_doy"].values[0, 0] == 92.0

    # Jul 1 model: 2021-07-01 + 91.31 days = 2021-09-30 (DOY 273)
    assert fit_1d_jul["annual_peak_date"].values == "09-30"
    assert fit_3d_jul["annual_peak_date"].values[0, 0] == "09-30"
    assert fit_1d_jul["annual_peak_doy"].values == 273.0
    assert fit_3d_jul["annual_peak_doy"].values[0, 0] == 273.0

    # 4. 1D vs 3D exact parity
    assert fit_1d_jan["cycle_day_of_peak"].values == pytest.approx(float(fit_3d_jan["cycle_day_of_peak"].values[0, 0]), abs=1e-12)
    assert fit_1d_jul["cycle_day_of_peak"].values == pytest.approx(float(fit_3d_jul["cycle_day_of_peak"].values[0, 0]), abs=1e-12)


def test_gregorian_peak_date_and_leap_year():
    """
    Verify Gregorian calendar date of peak across leap and non-leap years:
    Reference origin: 2021-01-01 (non-leap year) vs 2024-01-01 (leap year).
    For a peak at t_cycle = 0.25 (April):
    In 2021 (non-leap): Jan=31, Feb=28, Mar=31 -> Day 92 is April 2.
    In 2024 (leap): Jan=31, Feb=29, Mar=31 -> Day 92 is April 1.
    Confirms identical 1D and 3D outputs.
    """
    lats = np.array([5.0])
    lons = np.array([80.0])

    # 2021 Non-leap year
    times_2021 = pd.date_range("2021-01-01", periods=365, freq="D")
    t_2021 = np.arange(365) / 365.25
    y_2021 = 28.0 + 1.5 * np.sin(2.0 * np.pi * t_2021)
    da_1d_2021 = xr.DataArray(y_2021, dims=["time"], coords={"time": times_2021})
    da_3d_2021 = xr.DataArray(
        y_2021[:, None, None],
        dims=["time", "lat", "lon"],
        coords={"time": times_2021, "lat": lats, "lon": lons},
    )

    model_2021 = HarmonicRegression(time_origin=pd.Timestamp("2021-01-01"))
    res_1d_2021 = model_2021.fit(da_1d_2021)
    res_3d_2021 = model_2021.fit(da_3d_2021)

    assert res_1d_2021["annual_peak_doy"].values == 92.0
    assert res_3d_2021["annual_peak_doy"].values[0, 0] == 92.0
    assert res_1d_2021["annual_peak_date"].values == "04-02"
    assert res_3d_2021["annual_peak_date"].values[0, 0] == "04-02"
    assert res_1d_2021["cycle_day_of_peak"].values == pytest.approx(92.3125, abs=0.1)

    # 2024 Leap year: Feb has 29 days, so 91.31 days reaches April 01 instead of April 02!
    times_2024 = pd.date_range("2024-01-01", periods=366, freq="D")
    t_2024 = np.arange(366) / 365.25
    y_2024 = 28.0 + 1.5 * np.sin(2.0 * np.pi * t_2024)
    da_1d_2024 = xr.DataArray(y_2024, dims=["time"], coords={"time": times_2024})
    da_3d_2024 = xr.DataArray(
        y_2024[:, None, None],
        dims=["time", "lat", "lon"],
        coords={"time": times_2024, "lat": lats, "lon": lons},
    )

    model_2024 = HarmonicRegression(time_origin=pd.Timestamp("2024-01-01"))
    res_1d_2024 = model_2024.fit(da_1d_2024)
    res_3d_2024 = model_2024.fit(da_3d_2024)

    assert res_1d_2024["annual_peak_date"].values == "04-01"
    assert res_3d_2024["annual_peak_date"].values[0, 0] == "04-01"
    assert res_1d_2024["annual_peak_doy"].values == 92.0
    assert res_3d_2024["annual_peak_doy"].values[0, 0] == 92.0
    assert res_1d_2024["cycle_day_of_peak"].values == pytest.approx(92.3125, abs=0.1)
    assert res_1d_2024["cycle_day_of_peak"].values == pytest.approx(float(res_3d_2024["cycle_day_of_peak"].values[0, 0]), abs=1e-12)


def test_phase_wrapping_near_cycle_boundary():
    """
    Verify phase modulo wrapping near annual cycle boundaries:
    - theta = +0.01 rad (just above 0): t_cycle ~ 0.0016, cycle_day_of_peak ~ 1.58, date = '01-01'.
    - theta = -0.01 rad (just below 0, wrapping): t_cycle ~ 0.9984, cycle_day_of_peak ~ 365.67, date = '12-31'.
    - theta = +pi vs -pi (boundary cut): both wrap smoothly to t_cycle = 0.5, cycle_day_of_peak ~ 183.6.
    - 1D and 3D paths match.
    """
    times = pd.date_range("2021-01-01", periods=365, freq="D")
    t = np.arange(365) / 365.25
    omega = 2.0 * np.pi
    lats = np.array([5.0])
    lons = np.array([80.0])

    model = HarmonicRegression(time_origin=pd.Timestamp("2021-01-01"))

    # Case 1: theta = +0.01 rad
    theta_pos = 0.01
    sig_pos = 28.0 + 1.0 * np.cos(theta_pos) * np.cos(omega * t) + 1.0 * np.sin(theta_pos) * np.sin(omega * t)
    da_1d_pos = xr.DataArray(sig_pos, dims=["time"], coords={"time": times})
    da_3d_pos = xr.DataArray(sig_pos[:, None, None], dims=["time", "lat", "lon"], coords={"time": times, "lat": lats, "lon": lons})
    fit_1d_pos = model.fit(da_1d_pos)
    fit_3d_pos = model.fit(da_3d_pos)

    assert fit_1d_pos["cycle_day_of_peak"].values == pytest.approx(1.58, abs=0.1)
    assert fit_1d_pos["annual_peak_date"].values == "01-01"
    assert fit_1d_pos["annual_peak_doy"].values == 1.0
    assert fit_1d_pos["cycle_day_of_peak"].values == pytest.approx(float(fit_3d_pos["cycle_day_of_peak"].values[0, 0]), abs=1e-12)

    # Case 2: theta = -0.01 rad (wrapping to cycle end)
    theta_neg = -0.01
    sig_neg = 28.0 + 1.0 * np.cos(theta_neg) * np.cos(omega * t) + 1.0 * np.sin(theta_neg) * np.sin(omega * t)
    da_1d_neg = xr.DataArray(sig_neg, dims=["time"], coords={"time": times})
    da_3d_neg = xr.DataArray(sig_neg[:, None, None], dims=["time", "lat", "lon"], coords={"time": times, "lat": lats, "lon": lons})
    fit_1d_neg = model.fit(da_1d_neg)
    fit_3d_neg = model.fit(da_3d_neg)

    assert fit_1d_neg["cycle_day_of_peak"].values == pytest.approx(365.67, abs=0.2)
    assert fit_1d_neg["annual_peak_date"].values == "12-31"
    assert fit_1d_neg["annual_peak_doy"].values == 365.0
    assert fit_1d_neg["cycle_day_of_peak"].values == pytest.approx(float(fit_3d_neg["cycle_day_of_peak"].values[0, 0]), abs=1e-12)

    # Case 3: theta = +pi vs theta = -pi (exact midpoint)
    for theta_pi in [np.pi - 1e-6, -np.pi + 1e-6]:
        sig_pi = 28.0 + 1.0 * np.cos(theta_pi) * np.cos(omega * t) + 1.0 * np.sin(theta_pi) * np.sin(omega * t)
        da_1d_pi = xr.DataArray(sig_pi, dims=["time"], coords={"time": times})
        fit_1d_pi = model.fit(da_1d_pi)
        assert fit_1d_pi["cycle_day_of_peak"].values == pytest.approx(183.625, abs=0.1)


def test_residual_algebraic_identity_with_missing_data():
    """Verify y = y_hat + e where valid, and both residual and y are NaN on missing cells."""
    ds, gt = create_synthetic_harmonic_dataset(num_years=2.0, noise_std=0.20, include_transient_gaps=True)
    sst = ds["sst"]

    model = HarmonicRegression(min_observations=30, include_residuals=True)
    fit_ds = model.fit(sst)

    fitted = fit_ds["fitted_values"]
    residuals = fit_ds["residuals"]

    # At valid ocean pixels and timesteps: sst == fitted + residuals
    valid_obs = np.isfinite(sst.values)
    reconstructed = fitted.values + residuals.values
    diff = np.abs(sst.values[valid_obs] - reconstructed[valid_obs])
    assert np.all(diff < 1e-5)

    # At missing observation timesteps: residual must be NaN
    missing_obs = np.isnan(sst.values)
    assert np.all(np.isnan(residuals.values[missing_obs]))


def test_land_pixels_produce_nan():
    ds, gt = create_synthetic_harmonic_dataset(num_years=2.0, include_land=True)
    sst = ds["sst"]

    model = HarmonicRegression(min_observations=30)
    fit_ds = model.fit(sst)

    land_mask = np.isnan(sst.isel(time=0).values)
    assert np.any(land_mask)

    for param in ["intercept", "trend", "cos_coef", "sin_coef", "amplitude", "phase_radians", "r_squared", "rmse", "amplitude_to_rmse_ratio"]:
        land_values = fit_ds[param].values[land_mask]
        assert np.all(np.isnan(land_values))

    assert np.all(fit_ds["valid_observations"].values[land_mask] == 0)


def test_invalid_input_raises():
    model = HarmonicRegression()

    # Missing time dimension
    da_no_time = xr.DataArray(np.zeros((10, 10)), dims=("lat", "lon"))
    with pytest.raises(ValueError, match="must contain a 'time' dimension"):
        model.fit(da_no_time)

    # Multi-dimensional missing lat or lon
    da_no_lat = xr.DataArray(np.zeros((10, 10)), dims=("time", "x"))
    with pytest.raises(ValueError, match="must contain 'lat' and 'lon'"):
        model.fit(da_no_lat)


def test_scientific_metadata_attached():
    ds, _ = create_synthetic_harmonic_dataset(num_years=1.0)
    model = HarmonicRegression()
    fit_ds = model.fit(ds["sst"])

    assert "model" in fit_ds.attrs
    assert "formula" in fit_ds.attrs
    assert "period_days" in fit_ds.attrs
    assert fit_ds.attrs["period_days"] == SOLAR_YEAR_DAYS
    assert "min_amplitude_description" in fit_ds.attrs
    assert "time_origin_description" in fit_ds.attrs

    # Check variable units
    assert fit_ds["intercept"].attrs.get("units") == "degC"
    assert fit_ds["trend"].attrs.get("units") == "degC/year"
    assert fit_ds["amplitude"].attrs.get("units") == "degC"
    assert fit_ds["phase_radians"].attrs.get("units") == "radians"
    assert fit_ds["cycle_day_of_peak"].attrs.get("units") == "days (1-366.25)"
    assert fit_ds["annual_peak_doy"].attrs.get("units") == "day of year (1-366)"
    assert fit_ds["r_squared"].attrs.get("units") == "dimensionless"
    assert fit_ds["amplitude_to_rmse_ratio"].attrs.get("units") == "dimensionless"


# ===========================================================================
# Day 2 Prompt 2 Scientific Regression Engine Verification Suite
# ===========================================================================

def test_hand_calculated_four_point_exact_recovery():
    """
    Independently verified hand-calculated analytical example.

    Setup:
        Quarter-year sampling: t = [0.0, 0.25, 0.5, 0.75]
        Model: y(t) = beta_0 + beta_1*t + beta_2*cos(2*pi*t) + beta_3*sin(2*pi*t)
        Coefficients:
            beta_0 = 20.0 (°C)
            beta_1 = 4.0 (°C/year)
            beta_2 = 3.0 (°C, cosine coefficient b_1)
            beta_3 = 4.0 (°C, sine coefficient a_1)

        Independent Analytical Evaluations:
            y(0.00) = 20.0 + 4.0*(0.00) + 3.0*cos(0)      + 4.0*sin(0)      = 20 + 0 + 3 + 0 = 23.0
            y(0.25) = 20.0 + 4.0*(0.25) + 3.0*cos(pi/2)   + 4.0*sin(pi/2)   = 20 + 1 + 0 + 4 = 25.0
            y(0.50) = 20.0 + 4.0*(0.50) + 3.0*cos(pi)     + 4.0*sin(pi)     = 20 + 2 - 3 + 0 = 19.0
            y(0.75) = 20.0 + 4.0*(0.75) + 3.0*cos(3pi/2)  + 4.0*sin(3pi/2)  = 20 + 3 + 0 - 4 = 19.0

        Derived Quantities:
            Amplitude A = sqrt(3^2 + 4^2) = sqrt(25) = 5.0 °C
            Phase theta = atan2(4, 3) = 0.9272952180016122 radians
            Cycle peak day = (0.927295218 / (2*pi)) * 365.25 + 1.0 = 54.904916 days
            Residuals = 0.0, RMSE = 0.0, R^2 = 1.0
    """
    t = np.array([0.0, 0.25, 0.5, 0.75], dtype=np.float64)
    y = np.array([23.0, 25.0, 19.0, 19.0], dtype=np.float64)

    # 1D single series fit
    model = HarmonicRegression(min_observations=4)
    res_1d = model.fit_single_series(t, y)

    assert res_1d["intercept"] == pytest.approx(20.0, abs=1e-12)
    assert res_1d["trend"] == pytest.approx(4.0, abs=1e-12)
    assert res_1d["cos_coef"] == pytest.approx(3.0, abs=1e-12)
    assert res_1d["sin_coef"] == pytest.approx(4.0, abs=1e-12)
    assert res_1d["amplitude"] == pytest.approx(5.0, abs=1e-12)
    assert res_1d["phase_radians"] == pytest.approx(0.9272952180016122, abs=1e-12)
    assert res_1d["cycle_day_of_peak"] == pytest.approx(54.90491634682075, abs=1e-10)
    assert res_1d["r_squared"] == pytest.approx(1.0, abs=1e-12)
    assert res_1d["rmse"] == pytest.approx(0.0, abs=1e-12)
    assert res_1d["valid_observations"] == 4

    # 3D gridded fit equivalence
    times = pd.date_range(
        "2021-01-01 00:00:00",
        periods=4,
        freq=pd.Timedelta(days=91, hours=7, minutes=30),
    )
    lats = np.array([10.0, 10.25])
    lons = np.array([85.0, 85.25])
    arr_3d = np.tile(y[:, None, None], (1, len(lats), len(lons)))
    da_3d = xr.DataArray(arr_3d, dims=["time", "lat", "lon"], coords={"time": times, "lat": lats, "lon": lons})

    fit_3d = model.fit(da_3d)
    for i in range(len(lats)):
        for j in range(len(lons)):
            assert fit_3d["intercept"].values[i, j] == pytest.approx(20.0, abs=1e-12)
            assert fit_3d["trend"].values[i, j] == pytest.approx(4.0, abs=1e-12)
            assert fit_3d["amplitude"].values[i, j] == pytest.approx(5.0, abs=1e-12)
            assert fit_3d["rmse"].values[i, j] == pytest.approx(0.0, abs=1e-12)


def test_stroboscopic_annual_sampling_singular_matrix():
    """
    Test stroboscopic sampling at exact 1.0 solar year intervals.

    When observations occur at exactly 365.25 days (365 days, 6 hours) intervals:
        t = [0.0, 1.0, 2.0, 3.0, 4.0]
        cos(2*pi*t) = 1.0 for all t
        sin(2*pi*t) = 0.0 for all t
    The sine column is all zeros, and the cosine column is identical to the intercept.
    Design matrix rank is exactly 2 < 4.
    The solver must cleanly return NaN without raising an unhandled exception.
    """
    times = pd.date_range("2021-01-01 00:00:00", periods=5, freq=pd.Timedelta(days=365, hours=6))
    t_years = np.arange(5, dtype=np.float64)
    y = np.array([28.0, 28.3, 28.6, 28.9, 29.2])

    model = HarmonicRegression(min_observations=4)

    # 1D test
    res = model.fit_single_series(t_years, y)
    assert np.isnan(res["intercept"])
    assert np.isnan(res["trend"])
    assert np.isnan(res["amplitude"])
    assert res["valid_observations"] == 5  # observations count preserved

    # 3D test
    da_3d = xr.DataArray(
        y[:, None, None],
        dims=["time", "lat", "lon"],
        coords={"time": times, "lat": [10.0], "lon": [85.0]},
    )
    fit_3d = model.fit(da_3d)
    assert np.isnan(fit_3d["trend"].values[0, 0])
    assert fit_3d["valid_observations"].values[0, 0] == 5


def test_scalar_reference_vs_vectorized_gridded_pixel_by_pixel():
    """
    Verify vectorized 3D regression against a trusted independent scalar OLS implementation
    across a 10x10 grid with varied noise, missingness, and land pixels.
    """
    from scipy import linalg

    def trusted_scalar_reference(t: np.ndarray, y_series: np.ndarray, min_obs: int = 30) -> dict:
        """Independent reference solver using scipy.linalg.lstsq directly."""
        valid = np.isfinite(y_series)
        n_valid = int(np.sum(valid))
        if n_valid < min_obs:
            return {"intercept": np.nan, "trend": np.nan, "cos": np.nan, "sin": np.nan, "amp": np.nan, "r2": np.nan}

        t_v = t[valid]
        y_v = y_series[valid]
        N_v = len(t_v)
        X = np.column_stack([np.ones(N_v), t_v, np.cos(2 * np.pi * t_v), np.sin(2 * np.pi * t_v)])

        if np.linalg.matrix_rank(X) < 4 or np.linalg.cond(X) > 1e12:
            return {"intercept": np.nan, "trend": np.nan, "cos": np.nan, "sin": np.nan, "amp": np.nan, "r2": np.nan}

        beta, _, _, _ = linalg.lstsq(X, y_v)
        b0, b1, b2, b3 = beta
        amp = np.sqrt(b2**2 + b3**2)

        res = y_v - (X @ beta)
        tss = np.sum((y_v - np.mean(y_v))**2)
        r2 = np.clip(1.0 - (np.sum(res**2) / tss), 0.0, 1.0) if tss > 1e-12 else 0.0

        return {"intercept": float(b0), "trend": float(b1), "cos": float(b2), "sin": float(b3), "amp": float(amp), "r2": float(r2)}

    # Generate synthetic 10x10 grid over 2 years (730 days)
    N = 730
    n_lat, n_lon = 10, 10
    rng = np.random.default_rng(999)
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    t_arr = t_years.to_numpy(dtype=np.float64)

    omega = 2.0 * np.pi
    grid_y = np.zeros((N, n_lat, n_lon), dtype=np.float64)

    for i in range(n_lat):
        for j in range(n_lon):
            b0_ij = 25.0 + 0.5 * i
            b1_ij = 0.20 + 0.02 * j
            b2_ij = 1.0 + 0.1 * (i - j)
            b3_ij = 0.8 - 0.05 * (i + j)
            noise_ij = rng.normal(0, 0.15, size=N)
            sig = b0_ij + b1_ij * t_arr + b2_ij * np.cos(omega * t_arr) + b3_ij * np.sin(omega * t_arr) + noise_ij

            # Inject missing data:
            if (i + j) % 3 == 0:
                # 20% random NaNs
                nan_mask = rng.choice(N, size=int(0.20 * N), replace=False)
                sig[nan_mask] = np.nan
            elif i == 0 and j == 0:
                # Land pixel (100% NaN)
                sig[:] = np.nan
            elif i == n_lat - 1 and j == n_lon - 1:
                # Rejected pixel (only 15 valid observations)
                sig[15:] = np.nan

            grid_y[:, i, j] = sig

    lats = np.linspace(6.0, 14.0, n_lat)
    lons = np.linspace(81.0, 89.0, n_lon)
    da_grid = xr.DataArray(grid_y, dims=["time", "lat", "lon"], coords={"time": times, "lat": lats, "lon": lons})

    # Fit with HarmonicRegression
    model = HarmonicRegression(min_observations=30)
    fit_engine = model.fit(da_grid)

    # Compare pixel-by-pixel against trusted scalar reference
    for i in range(n_lat):
        for j in range(n_lon):
            ref = trusted_scalar_reference(t_arr, grid_y[:, i, j], min_obs=30)
            eng_trend = float(fit_engine["trend"].values[i, j])
            eng_int = float(fit_engine["intercept"].values[i, j])
            eng_amp = float(fit_engine["amplitude"].values[i, j])
            eng_r2 = float(fit_engine["r_squared"].values[i, j])

            if np.isnan(ref["trend"]):
                assert np.isnan(eng_trend), f"Pixel ({i}, {j}) expected NaN trend, got {eng_trend}"
            else:
                assert eng_trend == pytest.approx(ref["trend"], abs=1e-10), f"Trend mismatch at ({i}, {j})"
                assert eng_int == pytest.approx(ref["intercept"], abs=1e-10), f"Intercept mismatch at ({i}, {j})"
                assert eng_amp == pytest.approx(ref["amp"], abs=1e-10), f"Amp mismatch at ({i}, {j})"
                assert eng_r2 == pytest.approx(ref["r2"], abs=1e-10), f"R2 mismatch at ({i}, {j})"


def test_non_contamination_of_valid_pixels_by_invalid_neighbors():
    """
    Verify that invalid, land, or corrupted pixels in a multi-dimensional grid
    do NOT bleed into or alter the regression estimates of neighboring valid pixels.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    t = t_years.to_numpy(dtype=np.float64)

    # Ground truth clean pixel:
    b0, b1, b2, b3 = 28.0, 0.40, 1.20, 0.60
    clean_series = b0 + b1 * t + b2 * np.cos(2 * np.pi * t) + b3 * np.sin(2 * np.pi * t)

    # 1D baseline fit
    model = HarmonicRegression(min_observations=30)
    da_1d = xr.DataArray(clean_series, dims=["time"], coords={"time": times})
    fit_1d = model.fit(da_1d)

    # Create 3x3 grid where (1, 1) is clean, and surrounding cells are pathological:
    grid_3x3 = np.zeros((N, 3, 3), dtype=np.float64)
    grid_3x3[:, 1, 1] = clean_series.copy()
    grid_3x3[:, 0, 0] = np.nan                   # 100% land
    grid_3x3[:, 0, 1] = 28.0                     # constant series
    grid_3x3[:, 0, 2] = np.nan
    grid_3x3[:10, 0, 2] = 25.0                   # 10 observations < min_observations
    grid_3x3[:, 1, 0] = 1e8                      # huge values
    grid_3x3[:, 1, 2] = -1e8
    grid_3x3[:, 2, 0] = clean_series + 10.0
    grid_3x3[:, 2, 1] = np.nan
    grid_3x3[:, 2, 2] = 0.0

    da_3x3 = xr.DataArray(
        grid_3x3,
        dims=["time", "lat", "lon"],
        coords={"time": times, "lat": [10.0, 10.25, 10.5], "lon": [85.0, 85.25, 85.5]},
    )
    fit_3d = model.fit(da_3x3)

    # Pixel (1, 1) in 3D grid must match the 1D fit within the project-wide
    # numerical parity tolerance. The 1D path solves a BLAS gemv system while
    # the batched 3D path solves gemm; the same least-squares problem can differ
    # by a few 1e-13 on some BLAS builds. Any genuine neighbor contamination is
    # orders of magnitude larger than this tolerance.
    assert fit_3d["trend"].values[1, 1] == pytest.approx(float(fit_1d["trend"].values), abs=1e-12)
    assert fit_3d["intercept"].values[1, 1] == pytest.approx(float(fit_1d["intercept"].values), abs=1e-12)
    assert fit_3d["amplitude"].values[1, 1] == pytest.approx(float(fit_1d["amplitude"].values), abs=1e-12)
    assert fit_3d["phase_radians"].values[1, 1] == pytest.approx(float(fit_1d["phase_radians"].values), abs=1e-12)
    assert fit_3d["rmse"].values[1, 1] == pytest.approx(float(fit_1d["rmse"].values), abs=1e-12)
    assert fit_3d["r_squared"].values[1, 1] == pytest.approx(float(fit_1d["r_squared"].values), abs=1e-12)


def test_numerical_reproducibility_identical_inputs():
    """Verify bitwise determinism: identical inputs must produce bit-for-bit identical outputs."""
    ds, _ = create_synthetic_harmonic_dataset(num_years=3.0, noise_std=0.15, seed=42)
    model = HarmonicRegression()

    fit_1 = model.fit(ds["sst"])
    fit_2 = model.fit(ds["sst"])

    for var in ["intercept", "trend", "cos_coef", "sin_coef", "amplitude", "r_squared", "rmse"]:
        assert np.array_equal(fit_1[var].values, fit_2[var].values, equal_nan=True)


def test_leap_year_origin_annual_peak_dates():
    """
    Verify Gregorian leap-year peak date calculations.
    For a peak occurring at quarter-cycle (t_cycle = 0.25, doy ~ 92):
    - In 2021 (common year, Feb has 28 days): Peak falls on April 02 ('04-02').
    - In 2024 (leap year, Feb has 29 days): Peak falls on April 01 ('04-01').
    """
    times_2021 = pd.date_range("2021-01-01", periods=365, freq="D")
    times_2024 = pd.date_range("2024-01-01", periods=366, freq="D")

    t_2021 = (times_2021 - times_2021[0]).total_seconds() / (365.25 * 86400.0)
    t_2024 = (times_2024 - times_2024[0]).total_seconds() / (365.25 * 86400.0)

    # Set phase theta = pi/2 so peak is at quarter-cycle (t_cycle = 0.25)
    theta = np.pi / 2.0
    omega = 2.0 * np.pi
    y_2021 = 28.0 + 1.0 * np.cos(theta) * np.cos(omega * t_2021) + 1.0 * np.sin(theta) * np.sin(omega * t_2021)
    y_2024 = 28.0 + 1.0 * np.cos(theta) * np.cos(omega * t_2024) + 1.0 * np.sin(theta) * np.sin(omega * t_2024)

    da_2021 = xr.DataArray(y_2021, dims=["time"], coords={"time": times_2021})
    da_2024 = xr.DataArray(y_2024, dims=["time"], coords={"time": times_2024})

    model_2021 = HarmonicRegression()
    model_2024 = HarmonicRegression()

    fit_2021 = model_2021.fit(da_2021)
    fit_2024 = model_2024.fit(da_2024)

    assert fit_2021["annual_peak_date"].values == "04-02"
    assert fit_2024["annual_peak_date"].values == "04-01"
    assert fit_2021["annual_peak_doy"].values == 92.0
    assert fit_2024["annual_peak_doy"].values == 92.0
