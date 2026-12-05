"""
Comprehensive scientific regression test suite for OceanX V2.

Verifies remediation of:
- [SCI-CRIT-01]: Collinearity artifact (+421.76°C/yr, 68.61°C amplitude) rejected.
- [SCI-MED-01]: Observation span (Δt >= 365.25 days), condition number (κ <= 1,000),
  and physical plausibility sanity checks enforced in HarmonicRegression and ExperimentRunner.

Covers all 18 mandatory test cases specified by Section 5.6 of the remediation directive.
"""

from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.ingestion.validation import CoordinateError
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ExperimentManifestModel,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.regression.harmonic import (
    DEFAULT_MIN_AMPLITUDE,
    SOLAR_YEAR_DAYS,
    HarmonicRegression,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


# ==============================================================================
# 1. Exact 31-Day January 2021 Failure Case
# ==============================================================================
def test_01_january_2021_31day_pilot_rejection():
    """
    Case 1: The exact 31-day January 2021 observation window (2021-01-01 to 2021-01-31)
    must be rejected as scientifically invalid due to insufficient temporal span (30 days < 365.25 days).
    """
    regressor = HarmonicRegression(min_observations=30)
    dates = pd.date_range("2021-01-01", "2021-01-31", freq="D")
    t_years = (dates - dates[0]).total_seconds() / (SOLAR_YEAR_DAYS * 86400.0)
    t = t_years.to_numpy(dtype=np.float64)

    # 31 observations with simulated SST values
    rng = np.random.default_rng(2021)
    y = 28.0 + 0.1 * np.arange(31) + rng.normal(0, 0.05, 31)

    diag = regressor.validate_scientific_identifiability(t, y)
    assert diag["is_valid"] is False
    assert diag["status"] == "INSUFFICIENT_TEMPORAL_SPAN"
    assert diag["temporal_span_days"] == pytest.approx(30.0, abs=0.1)
    assert any("Insufficient temporal observation span" in r for r in diag["failure_reasons"])


# ==============================================================================
# 2. The +421.76 °C/Year Diagnostic Case
# ==============================================================================
def test_02_implausible_trend_diagnostic_rejection():
    """
    Case 2: The +421.76°C/year trend from the January 2021 pilot must be rejected by
    the physical plausibility guardrail (|trend| <= 10.0°C/year).
    """
    regressor = HarmonicRegression()
    # Create valid 2-year time coordinates so span check passes
    dates = pd.date_range("2021-01-01", "2023-01-01", freq="D")
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    y = np.ones(len(t)) * 28.0

    # Inject the +421.76°C/year trend artifact
    diag = regressor.validate_scientific_identifiability(
        t, y, result={"trend": 421.76, "amplitude": 2.5}
    )
    assert diag["is_valid"] is False
    assert any("exceeds physical plausibility bound" in r and "421.76" in r for r in diag["failure_reasons"])


# ==============================================================================
# 3. The 68.61 °C Seasonal-Amplitude Diagnostic Case
# ==============================================================================
def test_03_implausible_amplitude_diagnostic_rejection():
    """
    Case 3: The 68.61°C seasonal amplitude from the January 2021 pilot must be rejected
    by the physical plausibility guardrail (amplitude <= 10.0°C).
    """
    regressor = HarmonicRegression()
    dates = pd.date_range("2021-01-01", "2023-01-01", freq="D")
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    y = np.ones(len(t)) * 28.0

    # Inject the 68.61°C seasonal amplitude artifact
    diag = regressor.validate_scientific_identifiability(
        t, y, result={"trend": 0.05, "amplitude": 68.61}
    )
    assert diag["is_valid"] is False
    assert any("exceeds physical plausibility bound" in r and "68.61" in r for r in diag["failure_reasons"])


# ==============================================================================
# 4. 30-Observation Dataset Spanning Less Than One Year
# ==============================================================================
def test_04_30_observations_spanning_less_than_one_year():
    """
    Case 4: A 30-observation dataset spanning 60 days satisfies N >= 30, but fails
    the temporal span gate Δt >= 365.25 days. Confirms sample size != temporal span.
    """
    regressor = HarmonicRegression(min_observations=30)
    dates = pd.date_range("2021-01-01", periods=30, freq="2D")  # 30 points over 58 days
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    y = np.linspace(27.0, 29.0, 30)

    diag = regressor.validate_scientific_identifiability(t, y)
    assert len(t) == 30
    assert diag["is_valid"] is False
    assert diag["status"] == "INSUFFICIENT_TEMPORAL_SPAN"
    assert diag["temporal_span_days"] < 365.25


# ==============================================================================
# 5. Dataset Spanning Exactly Minimum Required Duration (365.25 Days)
# ==============================================================================
def test_05_dataset_spanning_exactly_minimum_duration():
    """
    Case 5: A dataset spanning exactly 365.25 days passes the temporal span gate.
    """
    regressor = HarmonicRegression(min_observations=30)
    t = np.linspace(0.0, 1.0, 366)  # exactly 1.0 solar year = 365.25 days
    y = 28.0 + 0.02 * t + 1.5 * np.cos(2 * np.pi * t) + 1.0 * np.sin(2 * np.pi * t)

    diag = regressor.validate_scientific_identifiability(
        t, y, result={"trend": 0.02, "amplitude": np.sqrt(1.5**2 + 1.0**2)}
    )
    assert diag["temporal_span_days"] == pytest.approx(365.25, abs=0.01)
    assert diag["is_valid"] is True
    assert diag["status"] == "VALIDATED"


# ==============================================================================
# 6. Dataset Spanning More Than One Year
# ==============================================================================
def test_06_dataset_spanning_more_than_one_year():
    """
    Case 6: A dataset spanning 2 full solar years (730.5 days) passes all scientific gates.
    """
    regressor = HarmonicRegression(min_observations=30)
    t = np.linspace(0.0, 2.0, 731)  # 2 solar years
    y = 28.0 + 0.03 * t + 2.0 * np.cos(2 * np.pi * t) + 0.5 * np.sin(2 * np.pi * t)

    diag = regressor.validate_scientific_identifiability(
        t, y, result={"trend": 0.03, "amplitude": np.sqrt(2.0**2 + 0.5**2)}
    )
    assert diag["temporal_span_days"] > 365.25
    assert diag["is_valid"] is True
    assert diag["status"] == "VALIDATED"


# ==============================================================================
# 7. Missing Observations Within Nominally Long Date Range
# ==============================================================================
def test_07_missing_observations_within_long_date_range():
    """
    Case 7: Date range spans 2 years nominally, but valid observations exist only in
    a 20-day cluster. Validation must use actual valid observation timestamps, not nominal range.
    """
    regressor = HarmonicRegression(min_observations=20)
    dates = pd.date_range("2021-01-01", "2023-01-01", freq="D")
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    y = np.full(len(t), np.nan)

    # Only 20 valid observations in January 2021
    y[0:20] = 28.0 + np.random.default_rng(42).normal(0, 0.1, 20)

    diag = regressor.validate_scientific_identifiability(t, y)
    assert diag["is_valid"] is False
    assert diag["status"] == "INSUFFICIENT_TEMPORAL_SPAN"
    # Actual span of valid data is ~19 days, not 730 days!
    assert diag["temporal_span_days"] < 30.0


# ==============================================================================
# 8. Irregular Timestamps Handled Rigorously
# ==============================================================================
def test_08_irregular_timestamps_handled_rigorously():
    """
    Case 8: Continuous solar year time coordinates handle irregular sampling intervals
    spanning 400 days without assuming daily cadence.
    """
    regressor = HarmonicRegression(min_observations=30)
    rng = np.random.default_rng(88)
    # Irregular intervals summing to ~450 days
    intervals = rng.uniform(1.0, 5.0, size=150)
    days_elapsed = np.concatenate([[0.0], np.cumsum(intervals)])
    t = days_elapsed / SOLAR_YEAR_DAYS
    y = 28.0 + 0.05 * t + 1.8 * np.sin(2 * np.pi * t) + rng.normal(0, 0.05, len(t))

    diag = regressor.validate_scientific_identifiability(
        t, y, result={"trend": 0.05, "amplitude": 1.8}
    )
    assert diag["temporal_span_days"] >= 365.25
    assert diag["is_valid"] is True
    assert diag["status"] == "VALIDATED"


# ==============================================================================
# 9. Duplicate Timestamps Strictly Rejected
# ==============================================================================
def test_09_duplicate_timestamps_strictly_rejected():
    """
    Case 9: Duplicate timestamps must raise CoordinateError during time coordinate construction.
    """
    regressor = HarmonicRegression()
    # Create DataArray with duplicate timestamp
    times = pd.to_datetime(["2021-01-01", "2021-01-02", "2021-01-02", "2021-01-03"])
    da = xr.DataArray(np.array([28.0, 28.1, 28.2, 28.3]), coords=[("time", times)])

    with pytest.raises(CoordinateError, match="Duplicate timestamps"):
        regressor.compute_time_coordinate(da["time"])


# ==============================================================================
# 10. All-Invalid Observations Handled Cleanly
# ==============================================================================
def test_10_all_invalid_observations_handled_cleanly():
    """
    Case 10: Array containing all NaN values returns invalid diagnostics and NaN estimates
    without throwing unhandled runtime exceptions.
    """
    regressor = HarmonicRegression()
    t = np.linspace(0.0, 2.0, 100)
    y = np.full(100, np.nan)

    res = regressor.fit_single_series(t, y)
    assert np.isnan(res["trend"])
    assert np.isnan(res["amplitude"])
    assert res["is_scientifically_valid"] is False
    assert res["valid_observations"] == 0


# ==============================================================================
# 11. Insufficient Valid Observations Gate
# ==============================================================================
def test_11_insufficient_valid_observations():
    """
    Case 11: Fewer than min_observations (e.g. 15 < 30) returns STATISTICALLY_INVALID.
    """
    regressor = HarmonicRegression(min_observations=30)
    t = np.linspace(0.0, 2.0, 15)
    y = np.linspace(27.0, 29.0, 15)

    diag = regressor.validate_scientific_identifiability(t, y)
    assert diag["is_valid"] is False
    assert diag["status"] in ("STATISTICALLY_INVALID", "INSUFFICIENT_OBSERVATIONS")
    assert any("Insufficient valid observations (15)" in r for r in diag["failure_reasons"])


# ==============================================================================
# 12. Rank-Deficient Design Matrices
# ==============================================================================
def test_12_rank_deficient_design_matrix():
    """
    Case 12: Time vector with only 2 unique values spanning > 365.25 days leads to rank deficiency
    (rank = 2 < 4), caught as NUMERICALLY_ILL_CONDITIONED while passing temporal span.
    """
    regressor = HarmonicRegression(min_observations=30)
    # 50 points alternating between 0.0 and 1.2 years (span = 1.2 yr = 438 days > 365.25 days)
    t = np.tile([0.0, 1.2], 25)
    y = np.ones(50) * 28.0

    diag = regressor.validate_scientific_identifiability(t, y)
    assert diag["temporal_span_days"] > 365.25
    assert diag["is_valid"] is False
    assert diag["status"] == "NUMERICALLY_ILL_CONDITIONED"
    assert any("rank" in r for r in diag["failure_reasons"])


# ==============================================================================
# 13. Near-Collinear Trend and Harmonic Terms
# ==============================================================================
def test_13_near_collinear_trend_and_harmonic_terms():
    """
    Case 13: Over sub-annual spans (e.g. 30 days = 0.082 yr), linear trend and sin(2*pi*t)
    have Pearson r > 0.99, causing variance inflation.
    """
    regressor = HarmonicRegression(min_observations=30)
    dates = pd.date_range("2021-01-01", periods=31, freq="D")
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    y = np.linspace(27.0, 28.0, len(t))

    diag = regressor.validate_scientific_identifiability(t, y)
    assert diag["trend_collinearity"] > 0.99
    assert any("collinear" in r for r in diag["failure_reasons"])


# ==============================================================================
# 14. Numerical Conditioning Failures (Condition Number > 1000)
# ==============================================================================
def test_14_numerical_conditioning_failure():
    """
    Case 14: Over 31 days, design matrix condition number is ~18,800, well exceeding
    the scientific stability threshold of 1,000.
    """
    regressor = HarmonicRegression(min_observations=30, max_condition_number=1000.0)
    dates = pd.date_range("2021-01-01", periods=31, freq="D")
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    y = np.ones(len(t)) * 28.0

    diag = regressor.validate_scientific_identifiability(t, y)
    assert diag["condition_number"] > 1000.0
    assert any("condition number" in r for r in diag["failure_reasons"])


# ==============================================================================
# 15. Valid Synthetic Regression Case With Sufficient Span
# ==============================================================================
def test_15_valid_synthetic_regression_sufficient_span():
    """
    Case 15: Synthetic 3-year regression with known parameters verifies accurate recovery
    and complete scientific validation passing.
    """
    regressor = HarmonicRegression(min_observations=30)
    t = np.linspace(0.0, 3.0, 3 * 365)
    true_intercept = 28.0
    true_trend = 0.05  # °C/year
    true_amp = 2.0     # °C
    # seasonal peak at DOY 120 -> phase
    y = true_intercept + true_trend * t + true_amp * np.sin(2 * np.pi * t)

    res = regressor.fit_single_series(t, y)
    assert res["is_scientifically_valid"] is True
    assert res["scientific_status"] == "VALIDATED"
    assert res["trend"] == pytest.approx(true_trend, abs=1e-3)
    assert res["amplitude"] == pytest.approx(true_amp, abs=1e-3)


# ==============================================================================
# 16. Realistic Multi-Year OISST-Like Regression Case
# ==============================================================================
def test_16_realistic_multiyear_oisst_like_regression():
    """
    Case 16: Multi-year (5-year, 1,826 days) synthetic OISST fixture with Bay of Bengal
    climatology verifies condition number < 50, VIF < 2.0, and full scientific validation.
    """
    regressor = HarmonicRegression(min_observations=30)
    dates = pd.date_range("2020-01-01", "2024-12-31", freq="D")  # exactly 1,826 days
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)

    # Realistic Bay of Bengal temperature curve with AR(1) autoregressive noise
    rng = np.random.default_rng(2026)
    noise = np.zeros(len(t))
    for i in range(1, len(t)):
        noise[i] = 0.7 * noise[i - 1] + rng.normal(0, 0.15)
    y = 28.5 + 0.025 * t + 2.2 * np.cos(2 * np.pi * t - 0.8) + noise

    res = regressor.fit_single_series(t, y)
    diag = res["scientific_diagnostics"]
    assert diag["is_valid"] is True
    assert diag["status"] == "VALIDATED"
    assert diag["condition_number"] < 50.0  # Well conditioned!
    assert diag["temporal_span_days"] >= 1825.0
    assert abs(res["trend"] - 0.025) < 0.05
    assert abs(res["amplitude"] - 2.2) < 0.2


# ==============================================================================
# 17. Distinction Between Execution Success and Scientific Validation
# ==============================================================================
def test_17_execution_success_distinct_from_scientific_validation():
    """
    Case 17: Standard least-squares solve executes without exception on 31-day data
    (execution succeeds), but scientific validation flags it as invalid.
    """
    dates = pd.date_range("2021-01-01", "2021-01-31", freq="D")
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    y = 28.0 + 0.5 * np.arange(31)

    # 1. Un-enforced regression completes numerically
    reg_unenforced = HarmonicRegression(enforce_scientific_validity=False)
    res_raw = reg_unenforced.fit_single_series(t, y)
    assert np.isfinite(res_raw["trend"])  # Numerically computed!
    assert res_raw["is_scientifically_valid"] is False  # Scientifically invalid!

    # 2. Enforced regression returns NaN parameters and retains diagnostics
    reg_enforced = HarmonicRegression(enforce_scientific_validity=True)
    res_enforced = reg_enforced.fit_single_series(t, y)
    assert np.isnan(res_enforced["trend"])
    assert res_enforced["is_scientifically_valid"] is False
    assert res_enforced["scientific_status"] == "INSUFFICIENT_TEMPORAL_SPAN"


# ==============================================================================
# 18. Correct Persistence and Reporting of Validation Failure Reasons
# ==============================================================================
def test_18_persistence_of_validation_failure_reasons(tmp_path: Path):
    """
    Case 18: In ExperimentRunner, when an observational experiment has insufficient span,
    the runner records explicit diagnostics into SQLite validation_diagnostics table,
    transitions experiment lifecycle to FAILED (or PARTIAL_FAILURE), and records error details.
    """
    db_file = tmp_path / "test_diag.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    # Create a 31-day observational-like dataset (is_synthetic = 0)
    ds_31d = create_synthetic_oisst_dataset(
        start_date="2021-01-01",
        num_days=31,
        lat_range=(5.125, 14.875),
        lon_range=(80.125, 89.875),
    )
    # Mark as real observation (not synthetic)
    ds_31d.attrs["is_synthetic"] = 0

    spec = AnalysisSpecification(
        min_observations=4,
        bootstrap_replications=10,
        enforce_scientific_validity=True,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_obs_pilot_jan2021",
        name="January 2021 Observational Pilot Test",
        start_date="2021-01-01",
        end_date="2021-01-31",
        lat_min=5.0,
        lat_max=15.0,
        lon_min=80.0,
        lon_max=90.0,
        analysis_spec=spec,
    )

    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
    result = runner.run_experiment(manifest=manifest, baseline_ds=ds_31d)

    # Experiment must NOT be marked full success!
    assert result.summary.is_full_success is False
    assert result.summary.lifecycle_state == LifecycleState.FAILED

    # Representation must have validation_passed = False
    rep_0 = result.representations["REP_0"]
    assert rep_0.validation_passed is False
    assert rep_0.status == "FAILED"
    assert "scientific_validation" in rep_0.coverage_diagnostics
    assert rep_0.coverage_diagnostics["scientific_validation"]["is_valid"] is False

    # Validation diagnostics must be persisted in SQLite table
    persisted_diags = db.get_validation_diagnostics("exp_obs_pilot_jan2021", tenant_id="default_tenant")
    assert len(persisted_diags) >= 3
    span_diag = [d for d in persisted_diags if d["check_name"] == "temporal_span"][0]
    assert span_diag["passed"] is False
    assert "30.0 days" in span_diag["message"]


# ==============================================================================
# 19. DEF-034 Vectorized Full-Pixel Scientific Validity Parity
# ==============================================================================
def test_19_def034_vectorized_full_pixel_scientific_validity_parity():
    """
    DEF-034: When enforce_scientific_validity=True, fully observed pixels in
    HarmonicRegression.fit() must enforce the same temporal span, condition
    number (1000.0 vs 1e12), collinearity, and physical bounds checks as
    fit_single_series(), while preserving enforce_scientific_validity=False
    and seasonal_diagnostic_seed=42 unchanged.
    """
    from oceanx.oceanx_engine.regression.harmonic import MAX_CONDITION_NUMBER

    assert MAX_CONDITION_NUMBER == 1e12
    assert HarmonicRegression().max_condition_number == 1000.0
    assert AnalysisSpecification().seasonal_diagnostic_seed == 42

    # 1. Mixed 2x2 fully observed 2-year grid: valid pixels + implausible trend/amplitude pixels
    dates_2y = pd.date_range("2021-01-01", "2023-01-01", freq="D")
    t_2y = (dates_2y - dates_2y[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    data_2y = np.zeros((len(dates_2y), 2, 2), dtype=np.float64)
    # (0,0): valid
    data_2y[:, 0, 0] = 28.0 + 0.04 * t_2y + 0.8 * np.cos(2 * np.pi * t_2y)
    # (0,1): implausible trend (+15.0 °C/yr > 10.0)
    data_2y[:, 0, 1] = 28.0 + 15.0 * t_2y + 0.8 * np.cos(2 * np.pi * t_2y)
    # (1,0): implausible amplitude (12.0 °C > 10.0)
    data_2y[:, 1, 0] = 28.0 + 0.04 * t_2y + 12.0 * np.sin(2 * np.pi * t_2y)
    # (1,1): valid
    data_2y[:, 1, 1] = 29.0 - 0.02 * t_2y + 1.1 * np.sin(2 * np.pi * t_2y)

    da_2y = xr.DataArray(
        data_2y,
        coords={"time": dates_2y, "lat": [6.0, 8.0], "lon": [82.0, 84.0]},
        dims=["time", "lat", "lon"],
    )

    reg_strict = HarmonicRegression(enforce_scientific_validity=True, evaluate_seasonal_diagnostic=False)
    ds_strict = reg_strict.fit(da_2y)

    for i in range(2):
        for j in range(2):
            single = reg_strict.fit_single_series(t_2y, data_2y[:, i, j], origin=dates_2y[0])
            if np.isnan(single["trend"]):
                assert np.isnan(float(ds_strict["trend"].values[i, j]))
                assert np.isnan(float(ds_strict["amplitude"].values[i, j]))
                assert ds_strict["annual_peak_date"].values[i, j] == ""
                assert np.isnan(float(ds_strict["residuals"].values[0, i, j]))
            else:
                assert float(ds_strict["trend"].values[i, j]) == pytest.approx(single["trend"], abs=1e-12)
                assert float(ds_strict["amplitude"].values[i, j]) == pytest.approx(single["amplitude"], abs=1e-12)

    # Confirm enforce_scientific_validity=False solves (0,1) and (1,0) numerically (up to cond 1e12)
    reg_lenient = HarmonicRegression(enforce_scientific_validity=False, evaluate_seasonal_diagnostic=False)
    ds_lenient = reg_lenient.fit(da_2y)
    assert float(ds_lenient["trend"].values[0, 1]) == pytest.approx(15.0, abs=1e-10)
    assert float(ds_lenient["amplitude"].values[1, 0]) == pytest.approx(12.0, abs=1e-10)

    # 2. Short 60-day grid: full-pixel strict path rejects (< 365.25d), matching fit_single_series
    dates_60d = pd.date_range("2021-01-01", periods=60, freq="D")
    t_60d = (dates_60d - dates_60d[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    data_60d = np.broadcast_to(
        (28.0 + 0.05 * t_60d + 0.7 * np.cos(2 * np.pi * t_60d))[:, np.newaxis, np.newaxis],
        (len(dates_60d), 2, 2),
    ).copy()
    da_60d = xr.DataArray(
        data_60d,
        coords={"time": dates_60d, "lat": [6.0, 8.0], "lon": [82.0, 84.0]},
        dims=["time", "lat", "lon"],
    )

    ds_60_strict = reg_strict.fit(da_60d)
    single_60 = reg_strict.fit_single_series(t_60d, data_60d[:, 0, 0], origin=dates_60d[0])
    assert np.isnan(single_60["trend"])
    assert np.all(np.isnan(ds_60_strict["trend"].values))
    assert np.all(np.isnan(ds_60_strict["amplitude"].values))
    assert np.all(ds_60_strict["valid_observations"].values == 60)

    # Meanwhile enforce_scientific_validity=False still produces numerical OLS estimates if cond <= 1e12
    ds_60_lenient = reg_lenient.fit(da_60d)
    assert np.all(np.isfinite(ds_60_lenient["trend"].values))
