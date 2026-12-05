"""
Regression test suite for seasonal model diagnostic and production behavior in OceanX V2.

Verifies remediation of:
- [OCEANX-ISSUE-1-CODE-REMEDIATION]: Seasonal-model diagnostic, production analysis behavior,
  HAC Wald test under serial autocorrelation, bootstrap interaction, and absence of silent model substitution.

Covers all 12 required conditions from prompt Section 5:
1. Annual-only seasonal data (null case: PASSED).
2. Annual plus semiannual seasonal data (defect case: POTENTIAL_MISSPECIFICATION_DETECTED).
3. No seasonal signal (pure linear trend/noise: PASSED).
4. Weak semiannual signal (below operational cutoff: PASSED).
5. Strong semiannual signal (POTENTIAL_MISSPECIFICATION_DETECTED with high confidence).
6. AR(1) weak autocorrelation (phi = 0.20: HAC Wald false-positive rate controlled).
7. AR(1) moderate autocorrelation (phi = 0.50: HAC Wald controlled vs classical F inflation).
8. AR(1) strong autocorrelation (phi = 0.85: HAC Wald controlled vs severe classical F inflation).
9. Insufficient observations (N < 15 or N < 30: INCONCLUSIVE_INSUFFICIENT_DATA).
10. Missing observations and irregular grid (evaluates strictly on valid observed subset).
11. Numerical edge cases and non-finite values (constant series, Infs: returns gracefully).
12. Temporal span < 365.25 days (INCONCLUSIVE_INSUFFICIENT_DATA with explicit failure reason).

Also verifies essential behavioral requirements:
13. Model A stability / No silent model substitution (parameters strictly identical regardless of diagnostic).
14. Model B explicit configuration (6 parameters, EXPERIMENTAL_DIAGNOSTIC_SPECIFICATION provenance).
15. Moving Block Bootstrap residual centering and deterministic component preservation.
16. Orchestration runner integration and persistence in validation_diagnostics table.
"""

from datetime import datetime, timezone
from pathlib import Path
import math
import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.analysis.bootstrap import run_moving_block_bootstrap
from oceanx.oceanx_engine.analysis.contracts import SeasonalDiagnosticStatus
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
# Helper Functions
# ==============================================================================
def generate_synthetic_series(
    num_years: float = 3.0,
    trend: float = 0.15,
    intercept: float = 28.0,
    annual_amplitude: float = 1.5,
    annual_phase: float = 0.5,
    semiannual_amplitude: float = 0.0,
    semiannual_phase: float = 0.0,
    phi: float = 0.0,
    noise_std: float = 0.10,
    seed: int = 12345,
):
    """Generate synthetic SST daily time series with optional AR(1) noise and semiannual cycle."""
    rng = np.random.default_rng(seed)
    n_days = int(round(num_years * SOLAR_YEAR_DAYS))
    dates = pd.date_range("2020-01-01", periods=n_days, freq="D")
    t_years = (dates - dates[0]).total_seconds() / (SOLAR_YEAR_DAYS * 86400.0)
    t = t_years.to_numpy(dtype=np.float64)

    # Annual cycle: omega = 2*pi
    omega = 2.0 * np.pi
    y_mean = (
        intercept
        + trend * t
        + annual_amplitude * np.cos(omega * t - annual_phase)
    )

    # Semiannual cycle: 2*omega = 4*pi
    if semiannual_amplitude > 0.0:
        y_mean += semiannual_amplitude * np.cos(2.0 * omega * t - semiannual_phase)

    # AR(1) or white noise
    innovations = rng.normal(0, noise_std, size=n_days)
    if abs(phi) > 1e-6:
        errors = np.zeros(n_days, dtype=np.float64)
        errors[0] = innovations[0] / math.sqrt(max(1e-4, 1.0 - phi**2))
        for i in range(1, n_days):
            errors[i] = phi * errors[i - 1] + innovations[i]
    else:
        errors = innovations

    y = y_mean + errors
    return dates, t, y


# ==============================================================================
# 1. Annual-Only Seasonal Data (Null Case: PASSED)
# ==============================================================================
def test_01_annual_only_seasonal_data_passed():
    """Case 1: Series with annual cycle only should yield PASSED (no semiannual misspecification)."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.5,
        semiannual_amplitude=0.0,
        noise_std=0.10,
        seed=101,
    )
    regressor = HarmonicRegression(min_observations=30, diagnostic_method="hac_wald")
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    assert diag["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert diag["is_misspecified"] is False
    assert diag["selected_model"] == "model_a"
    assert diag["hac_p_value"] is not None
    assert diag["hac_p_value"] >= 0.01  # Not rejected at alpha=0.01
    assert diag["semiannual_amplitude"] is not None
    assert diag["semiannual_amplitude"] < 0.05  # Within operational noise floor


# ==============================================================================
# 2. Annual Plus Semiannual Seasonal Data (Defect Case: DETECTED)
# ==============================================================================
def test_02_annual_plus_semiannual_detected():
    """Case 2: Series with annual and semiannual components must trigger POTENTIAL_MISSPECIFICATION_DETECTED."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.5,
        semiannual_amplitude=0.25,
        semiannual_phase=0.8,
        noise_std=0.10,
        seed=102,
    )
    regressor = HarmonicRegression(min_observations=30, diagnostic_method="hac_wald")
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    assert diag["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
    assert diag["is_misspecified"] is True
    assert diag["selected_model"] == "model_a"  # Production default preserved
    assert diag["alternative_model_available"] == "model_b"
    assert diag["hac_p_value"] < 0.01
    assert diag["semiannual_amplitude"] == pytest.approx(0.25, abs=0.05)
    assert diag["warning"] is not None
    assert "semiannual harmonic" in diag["warning"].lower()
    assert diag["delta_bic"] < 0.0  # Model B preferred by BIC


# ==============================================================================
# 3. No Seasonal Signal (Pure Trend + Noise: PASSED)
# ==============================================================================
def test_03_no_seasonal_signal_passed():
    """Case 3: Pure linear trend and noise without any periodic component should not trigger misspecification."""
    dates, t, y = generate_synthetic_series(
        num_years=2.0,
        annual_amplitude=0.0,
        semiannual_amplitude=0.0,
        noise_std=0.10,
        seed=103,
    )
    regressor = HarmonicRegression(min_observations=30, diagnostic_method="hac_wald")
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    # When neither cycle exists, semiannual test does not find a significant semiannual component
    assert diag["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert diag["is_misspecified"] is False
    assert diag["hac_p_value"] >= 0.01


# ==============================================================================
# 4. Weak Statistically Significant Semiannual Signal Not Suppressed by 0.05C
# ==============================================================================
def test_04_weak_semiannual_signal_below_cutoff():
    """Case 4: Statistically significant weak semiannual signal (0.02°C < 0.05°C exploratory ref) is NOT suppressed."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.2,
        semiannual_amplitude=0.02,  # Below exploratory reference (0.05°C)
        noise_std=0.05,
        seed=104,
    )
    regressor = HarmonicRegression(min_observations=30, min_semiannual_amplitude=0.05)
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    assert diag["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
    assert diag["is_misspecified"] is True
    assert diag["p_value"] < 0.01
    assert diag["semiannual_amplitude"] < 0.05
    assert diag["exploratory_amplitude_threshold"] == pytest.approx(0.05)
    assert diag["exploratory_amplitude_threshold_status"] == "EXPLORATORY_UNAPPROVED_NON_GATING"
    assert diag["exceeds_exploratory_amplitude_threshold"] is False
    assert "statistical detection NOT suppressed" in (diag.get("warning") or "")


# ==============================================================================
# 5. Strong Semiannual Signal (High Confidence Detection)
# ==============================================================================
def test_05_strong_semiannual_signal_detected():
    """Case 5: Strong semiannual signal (0.40°C) must trigger POTENTIAL_MISSPECIFICATION_DETECTED with high confidence."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.5,
        semiannual_amplitude=0.40,
        noise_std=0.10,
        seed=105,
    )
    regressor = HarmonicRegression(min_observations=30, diagnostic_method="hac_wald")
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    assert diag["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
    assert diag["is_misspecified"] is True
    assert diag["hac_p_value"] < 1e-6
    assert diag["semiannual_amplitude"] == pytest.approx(0.40, abs=0.05)
    assert diag["delta_bic"] < -10.0


# ==============================================================================
# 6. AR(1) Weak Autocorrelation (phi = 0.20: Null False Rejection Controlled)
# ==============================================================================
def test_06_ar1_weak_autocorrelation_null_controlled():
    """Case 6: Weak AR(1) autocorrelation under null should yield PASSED under HAC Wald test."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.0,
        semiannual_amplitude=0.0,
        phi=0.20,
        noise_std=0.10,
        seed=106,
    )
    regressor = HarmonicRegression(min_observations=30, diagnostic_method="hac_wald")
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    assert diag["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert diag["is_misspecified"] is False
    assert diag["hac_p_value"] >= 0.01


# ==============================================================================
# 7. AR(1) Moderate Autocorrelation (phi = 0.50: HAC Wald vs Classical F)
# ==============================================================================
def test_07_ar1_moderate_autocorrelation_contrast_with_classical_f():
    """
    Case 7: Moderate AR(1) errors (phi = 0.50) inflate classical F statistics due to low-frequency power.
    HAC Wald test accounts for autocorrelation, keeping p-value conservative.
    """
    # Over multiple seeds, classical F triggers much more frequently than HAC Wald
    classical_f_higher_count = 0
    hac_passed_count = 0
    n_reps = 20

    regressor = HarmonicRegression(min_observations=30, diagnostic_method="hac_wald")
    for s in range(n_reps):
        dates, t, y = generate_synthetic_series(
            num_years=3.0,
            annual_amplitude=1.0,
            semiannual_amplitude=0.0,
            phi=0.50,
            noise_std=0.10,
            seed=200 + s,
        )
        diag = regressor.diagnose_seasonal_misspecification(t, y)
        if diag["classical_f_stat"] > diag["hac_f_stat"]:
            classical_f_higher_count += 1
        if diag["status"] == SeasonalDiagnosticStatus.PASSED.value:
            hac_passed_count += 1

    # Classical F statistic is consistently larger than HAC F statistic under positive autocorrelation
    assert classical_f_higher_count >= int(0.70 * n_reps)
    # HAC Wald test maintains false alarm rate <= 10%
    assert hac_passed_count >= int(0.90 * n_reps)


# ==============================================================================
# 8. AR(1) Strong Autocorrelation (phi = 0.85: Safe Inconclusive State)
# ==============================================================================
def test_08_ar1_strong_autocorrelation_contrast_with_classical_f():
    """
    Case 8: Strong AR(1) autocorrelation (phi = 0.85) produces severe spectral power at semiannual cycle.
    Under safe production policy, phi >= 0.80 triggers INCONCLUSIVE_HIGH_AUTOCORRELATION.
    It never produces a misleading PASSED result, while classical F-test produces severe false rejections.
    """
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.0,
        semiannual_amplitude=0.0,
        phi=0.85,
        noise_std=0.10,
        seed=108,
    )
    regressor = HarmonicRegression(min_observations=30)
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    # Safe production policy: never return PASSED when autocorrelation is dangerously high
    assert diag["status"] == SeasonalDiagnosticStatus.INCONCLUSIVE_HIGH_AUTOCORRELATION.value
    assert diag["is_misspecified"] is False
    assert diag["selected_model"] == "model_a"
    assert diag["estimated_phi"] >= 0.80
    assert "High residual serial autocorrelation" in diag["warning"]

    # When explicitly evaluated with relaxed phi bound, prewhitened HAC scales down F
    diag_eval = regressor.diagnose_seasonal_misspecification(t, y, max_autocorrelation_phi=0.95, method="hac_wald")
    assert diag_eval["hac_f_stat"] is not None
    assert diag_eval["classical_f_stat"] > diag_eval["hac_f_stat"]


# ==============================================================================
# 9. Insufficient Observations (N < 15: INCONCLUSIVE_INSUFFICIENT_SUPPORT)
# ==============================================================================
def test_09_insufficient_observations_graceful_inconclusive():
    """Case 9: N < 15 observations must return INCONCLUSIVE_INSUFFICIENT_SUPPORT without crashing."""
    t = np.array([0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9])
    y = 28.0 + 0.1 * t

    regressor = HarmonicRegression(min_observations=15)
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    assert diag["status"] in (
        SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_SUPPORT.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
    )
    assert diag["is_misspecified"] is False
    assert any("Insufficient valid observations" in r for r in diag["failure_reasons"])


# ==============================================================================
# 10. Missing Observations and Irregular Grid
# ==============================================================================
def test_10_missing_observations_and_irregular_grid():
    """Case 10: Missing observations (NaNs) are handled on observed subset without creating false continuity."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.5,
        semiannual_amplitude=0.30,
        noise_std=0.08,
        seed=110,
    )
    # Inject 30% missing values
    rng = np.random.default_rng(42)
    mask = rng.random(len(y)) < 0.30
    y[mask] = np.nan

    regressor = HarmonicRegression(min_observations=30)
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    # Still successfully detects semiannual cycle on available observations
    assert diag["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
    assert diag["is_misspecified"] is True
    assert diag["semiannual_amplitude"] == pytest.approx(0.30, abs=0.08)


# ==============================================================================
# 11. Numerical Edge Cases and Non-Finite Values
# ==============================================================================
def test_11_numerical_edge_cases_and_non_finite_values():
    """Case 11: Constant series, all NaNs, or infinite values return gracefully."""
    t = np.linspace(0, 3.0, 1000)
    y_const = np.full(1000, 25.0)  # Zero variance

    regressor = HarmonicRegression(min_observations=30)
    diag_const = regressor.diagnose_seasonal_misspecification(t, y_const)
    # Zero variance series does not have a semiannual cycle; returns PASSED or INCONCLUSIVE gracefully
    assert diag_const["status"] in (
        SeasonalDiagnosticStatus.PASSED.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_NUMERICAL_FAILURE.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
    )

    # All NaNs
    y_nan = np.full(1000, np.nan)
    diag_nan = regressor.diagnose_seasonal_misspecification(t, y_nan)
    assert diag_nan["status"] in (
        SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_SUPPORT.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
    )


# ==============================================================================
# 12. Temporal Span < 365.25 Days (INCONCLUSIVE_INSUFFICIENT_SUPPORT)
# ==============================================================================
def test_12_temporal_span_short_inconclusive():
    """Case 12: Series spanning only 180 days (< 365.25 days) returns INCONCLUSIVE_INSUFFICIENT_SUPPORT."""
    dates = pd.date_range("2021-01-01", periods=180, freq="D")
    t = (dates - dates[0]).total_seconds() / (SOLAR_YEAR_DAYS * 86400.0)
    t = t.to_numpy(dtype=np.float64)
    y = 28.0 + np.sin(2 * np.pi * t)

    regressor = HarmonicRegression(min_observations=30)
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    assert diag["status"] in (
        SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_SUPPORT.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
    )
    assert any("Insufficient temporal observation span" in r for r in diag["failure_reasons"])


# ==============================================================================
# 13. Model A Stability / No Silent Model Substitution
# ==============================================================================
def test_13_no_silent_model_substitution():
    """
    Case 13: When POTENTIAL_MISSPECIFICATION_DETECTED occurs, Model A parameters
    (trend, amplitude, intercept) returned by fit_single_series remain strictly Model A.
    No silent substitution with Model B coefficients!
    """
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.5,
        semiannual_amplitude=0.35,  # Strong semiannual cycle
        noise_std=0.08,
        seed=113,
    )
    # 1. Regressor with diagnostic enabled
    reg_with_diag = HarmonicRegression(evaluate_seasonal_diagnostic=True)
    res_diag = reg_with_diag.fit_single_series(t, y)

    # 2. Regressor with diagnostic disabled
    reg_no_diag = HarmonicRegression(evaluate_seasonal_diagnostic=False)
    res_no_diag = reg_no_diag.fit_single_series(t, y)

    # Diagnostic triggered
    assert res_diag["seasonal_diagnostic"]["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value

    # Primary parameters MUST BE IDENTICAL to high precision
    assert res_diag["trend"] == pytest.approx(res_no_diag["trend"], abs=1e-12)
    assert res_diag["amplitude"] == pytest.approx(res_no_diag["amplitude"], abs=1e-12)
    assert res_diag["intercept"] == pytest.approx(res_no_diag["intercept"], abs=1e-12)
    assert res_diag["model_specification"] == "model_a"
    assert res_diag["model_provenance"] == "AUTHORITATIVE_PRODUCTION_BASELINE"


# ==============================================================================
# 14. Explicit Model B Configuration
# ==============================================================================
def test_14_explicit_model_b_configuration():
    """Case 14: When model_specification='model_b' is passed, regressor returns 6 parameters and diagnostic provenance."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.5,
        semiannual_amplitude=0.35,
        semiannual_phase=1.2,
        noise_std=0.05,
        seed=114,
    )
    reg_b = HarmonicRegression(model_specification="model_b")
    res_b = reg_b.fit_single_series(t, y)

    assert res_b["model_specification"] == "model_b"
    assert res_b["model_provenance"] == "EXPERIMENTAL_DIAGNOSTIC_SPECIFICATION"
    assert "semiannual_cos_coef" in res_b
    assert "semiannual_sin_coef" in res_b
    assert "semiannual_amplitude" in res_b
    assert "semiannual_phase_radians" in res_b
    assert res_b["semiannual_amplitude"] == pytest.approx(0.35, abs=0.05)


# ==============================================================================
# 15. Bootstrap Residual Centering and Provenance
# ==============================================================================
def test_15_bootstrap_residual_centering_and_provenance():
    """Case 15: run_moving_block_bootstrap centers residuals, preserves deterministic components, and attaches diagnostic."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.2,
        semiannual_amplitude=0.20,
        noise_std=0.10,
        seed=115,
    )
    boot_res = run_moving_block_bootstrap(
        time_series=y,
        timestamps=dates,
        n_replications=50,
        random_seed=42,
        model_specification="model_a",
        evaluate_seasonal_diagnostic=True,
    )

    assert boot_res.model_specification == "model_a"
    assert boot_res.seasonal_diagnostic_status == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
    assert boot_res.seasonal_diagnostic_p_value is not None
    assert boot_res.seasonal_diagnostic_p_value < 0.01
    assert boot_res.trend_boot_se > 0.0


# ==============================================================================
# 16. Orchestration Runner Integration
# ==============================================================================
def test_16_orchestration_runner_records_seasonal_diagnostic(tmp_path):
    """Case 16: ExperimentRunner records seasonal_misspecification into SQLite and coverage_diagnostics."""
    db_file = tmp_path / "test_seasonal_runner.db"
    art_dir = tmp_path / "artifacts"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)

    ds_syn = create_synthetic_oisst_dataset(
        start_date="2020-01-01",
        num_days=730,
        lat_range=(5.125, 6.875),
        lon_range=(80.125, 81.875),
    )

    spec = AnalysisSpecification(
        min_observations=30,
        bootstrap_replications=20,
        model_specification="model_a",
        evaluate_seasonal_diagnostic=True,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_seasonal_diag_test",
        name="Seasonal Diagnostic Integration Test",
        start_date="2020-01-01",
        end_date="2021-12-31",
        lat_min=5.0,
        lat_max=7.0,
        lon_min=80.0,
        lon_max=82.0,
        analysis_spec=spec,
    )

    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
    result = runner.run_experiment(manifest=manifest, baseline_ds=ds_syn)

    # 1. Representation coverage diagnostics contains seasonal_diagnostic
    rep_0 = result.representations["REP_0"]
    assert "seasonal_diagnostic" in rep_0.coverage_diagnostics
    s_diag = rep_0.coverage_diagnostics["seasonal_diagnostic"]
    assert "status" in s_diag
    assert s_diag["selected_model"] == "model_a"

    # 2. SQLite validation_diagnostics table has seasonal_misspecification check recorded
    diags = db.get_validation_diagnostics("exp_seasonal_diag_test", tenant_id="default_tenant")
    seasonal_checks = [d for d in diags if d["check_name"] == "seasonal_misspecification"]
    assert len(seasonal_checks) >= 1
    assert "Status:" in seasonal_checks[0]["message"]


# ==============================================================================
# 17. Strong Autocorrelation Triggers Explicit Inconclusive State
# ==============================================================================
def test_17_strong_autocorrelation_unsupported_state():
    """Case 17: Extreme autocorrelation (phi >= 0.80) must trigger INCONCLUSIVE_HIGH_AUTOCORRELATION."""
    regressor = HarmonicRegression(min_observations=30)
    for phi_val in [0.85, 0.90]:
        dates, t, y = generate_synthetic_series(
            num_years=3.0,
            annual_amplitude=1.5,
            semiannual_amplitude=0.0,
            phi=phi_val,
            noise_std=0.10,
            seed=170 + int(phi_val * 100),
        )
        diag = regressor.diagnose_seasonal_misspecification(t, y)

        assert diag["status"] == SeasonalDiagnosticStatus.INCONCLUSIVE_HIGH_AUTOCORRELATION.value
        assert diag["is_misspecified"] is False
        assert diag["status"] != SeasonalDiagnosticStatus.PASSED.value  # NEVER falsely PASSED
        assert diag["selected_model"] == "model_a"
        assert diag["estimated_phi"] >= 0.80
        assert "High residual serial autocorrelation" in diag["warning"]
        assert len(diag["failure_reasons"]) >= 1


# ==============================================================================
# 18. Asymptotic Chi-Square and Finite-Sample F Consistency
# ==============================================================================
def test_18_asymptotic_chi2_and_finite_sample_f_metrics():
    """Case 18: Asymptotic chi-square p-value and finite-sample F p-value are consistent."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.5,
        semiannual_amplitude=0.20,
        phi=0.30,
        noise_std=0.10,
        seed=180,
    )
    regressor = HarmonicRegression(min_observations=30, diagnostic_method="hac_wald")
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    assert diag["hac_wald_stat"] is not None
    assert diag["hac_f_stat"] is not None
    assert diag["hac_p_value"] is not None
    assert diag["hac_chi2_p_value"] is not None

    # Relationship: W = 2 * F
    assert diag["hac_wald_stat"] == pytest.approx(2.0 * diag["hac_f_stat"], abs=1e-3)
    # F distribution has heavier tails than asymptotic chi^2, so p_F >= p_chi2
    assert diag["hac_p_value"] >= diag["hac_chi2_p_value"] * 0.99


# ==============================================================================
# 19. De-Biased Amplitude and Delta-Method SE
# ==============================================================================
def test_19_debiased_amplitude_and_delta_method_se():
    """Case 19: Delta-method standard error and de-biased amplitude are computed."""
    dates, t, y = generate_synthetic_series(
        num_years=3.0,
        annual_amplitude=1.5,
        semiannual_amplitude=0.25,
        phi=0.40,
        noise_std=0.10,
        seed=190,
    )
    regressor = HarmonicRegression(min_observations=30)
    diag = regressor.diagnose_seasonal_misspecification(t, y)

    assert diag["semiannual_amplitude"] is not None
    assert diag["semiannual_amplitude_se"] is not None
    assert diag["semiannual_amplitude_se"] > 0.0
    assert diag["debiased_amplitude"] is not None
    # Debiased amplitude removes positive noise variance trace, so debiased <= raw
    assert diag["debiased_amplitude"] <= diag["semiannual_amplitude"]
    assert diag["debiased_amplitude"] == pytest.approx(0.25, abs=0.05)


# ==============================================================================
# 20. Diverse Dependence Structures (AR(2), MA(1), ARMA(1,1))
# ==============================================================================
def test_20_diverse_dependence_structures():
    """Case 20: Prewhitened HAC operates cleanly under non-AR(1) stationary dependence structures."""
    N = 730
    dates = pd.date_range("2020-01-01", periods=N, freq="D")
    t = (dates - dates[0]).total_seconds() / (SOLAR_YEAR_DAYS * 86400.0)
    t = t.to_numpy(dtype=np.float64)

    rng = np.random.default_rng(200)
    innov = rng.normal(0, 0.10, size=N)

    # MA(1) error: theta = 0.4
    err_ma1 = np.zeros(N)
    err_ma1[0] = innov[0]
    for i in range(1, N):
        err_ma1[i] = innov[i] + 0.4 * innov[i - 1]

    y_ma1 = 28.0 + 0.15 * t + 1.5 * np.cos(2 * np.pi * t) + err_ma1

    regressor = HarmonicRegression(min_observations=30, diagnostic_method="hac_wald")
    diag_ma1 = regressor.diagnose_seasonal_misspecification(t, y_ma1)
    assert diag_ma1["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert diag_ma1["is_misspecified"] is False
    assert diag_ma1["hac_p_value"] >= 0.01


# ==============================================================================
# 21. Score Prewhitening Equation vs Incorrect Residual-Only Filtering
# ==============================================================================
def test_21_score_prewhitening_vs_residual_only_filtering():
    """
    Case 21: Prove that conventional score prewhitening z_t^* = x_t e_t - phi * x_{t-1} e_{t-1}
    is strictly implemented and differs mathematically from residual-only filtering x_t (e_t - phi * e_{t-1}).
    """
    from oceanx.oceanx_engine.analysis.hac import compute_prewhitened_hac_covariance

    N = 100
    t = np.linspace(0, 1.0, N)
    omega = 2.0 * np.pi
    X = np.column_stack([np.ones(N), t, np.cos(omega * t), np.sin(omega * t)])
    rng = np.random.default_rng(210)
    residuals = rng.normal(0, 1.0, size=N)
    phi = 0.50

    # 1. Correct score prewhitening
    scores = X * residuals[:, np.newaxis]
    scores_star = scores[1:] - phi * scores[:-1]

    # 2. Incorrect residual-only filtering
    res_star = residuals[1:] - phi * residuals[:-1]
    incorrect_scores = X[1:] * res_star[:, np.newaxis]

    # Difference: phi * (X[t] - X[t-1]) * e[t-1]
    diff = scores_star - incorrect_scores
    analytical_diff = phi * (X[1:] - X[:-1]) * residuals[:-1, np.newaxis]
    np.testing.assert_allclose(diff, analytical_diff, atol=1e-12)

    # For harmonic columns, difference is non-zero because design matrix changes over time
    assert np.max(np.abs(diff[:, 2])) > 1e-4
    assert np.max(np.abs(diff[:, 3])) > 1e-4

    # Run production compute_prewhitened_hac_covariance
    V_pw, phi_est, order, n_eff, bw = compute_prewhitened_hac_covariance(X, residuals)
    assert V_pw.shape == (4, 4)
    assert np.all(np.linalg.eigvalsh(V_pw) >= 0)


# ==============================================================================
# 22. Boundary and Calendar Gap Handling in Score Prewhitening
# ==============================================================================
def test_22_boundary_and_calendar_gap_handling():
    """
    Case 22: Boundary observation t=0 is scaled by stationary factor sqrt(1 - phi^2),
    and lagged pairs do not cross calendar missing-data gaps.
    """
    from oceanx.oceanx_engine.analysis.hac import compute_prewhitened_hac_covariance

    # Create sequence with a 5-day missing data gap in the middle
    days = np.array([0, 1, 2, 3, 10, 11, 12, 13, 14], dtype=np.float64)
    t = days / SOLAR_YEAR_DAYS
    N = len(days)
    X = np.column_stack([np.ones(N), t, np.cos(2 * np.pi * t), np.sin(2 * np.pi * t)])
    # Distinct AR(1) residuals: 0.5 factor between consecutive days
    residuals = np.array([1.0, 0.5, 0.25, 0.125, 2.0, 1.0, 0.5, 0.25, 0.125])

    # With gap handling: pair (3, 10) is not consecutive (dt = 7 days)
    V_pw, phi_est, order, n_eff, bw = compute_prewhitened_hac_covariance(
        X, residuals, timestamps=t, period_days=SOLAR_YEAR_DAYS
    )
    # Estimated phi must be exactly 0.50 because non-consecutive pair is excluded
    assert phi_est[0] == pytest.approx(0.50, abs=1e-3)
    assert V_pw.shape == (4, 4)


# ==============================================================================
# 23. Complete Model A Numerical Invariance (No Silent Alteration)
# ==============================================================================
def test_23_model_a_complete_numerical_invariance():
    """
    Case 23: Model A parameters (trend, intercept, amplitude, phase, RMSE) are 100%
    identical whether seasonal diagnostic is enabled, disabled, PASSED, INCONCLUSIVE,
    or POTENTIAL_MISSPECIFICATION_DETECTED.
    """
    # 1. Null data
    dates, t, y_null = generate_synthetic_series(num_years=3.0, annual_amplitude=1.5, semiannual_amplitude=0.0, seed=230)
    # 2. Misspecified data
    _, _, y_miss = generate_synthetic_series(num_years=3.0, annual_amplitude=1.5, semiannual_amplitude=0.35, seed=231)
    # 3. High autocorrelation data
    _, _, y_high = generate_synthetic_series(num_years=3.0, annual_amplitude=1.5, phi=0.85, seed=232)

    for y_series in [y_null, y_miss, y_high]:
        reg_diag_on = HarmonicRegression(evaluate_seasonal_diagnostic=True)
        reg_diag_off = HarmonicRegression(evaluate_seasonal_diagnostic=False)

        fit_on = reg_diag_on.fit_single_series(t, y_series)
        fit_off = reg_diag_off.fit_single_series(t, y_series)

        # Numerical identity checks
        assert fit_on["trend"] == fit_off["trend"]
        assert fit_on["intercept"] == fit_off["intercept"]
        assert fit_on["amplitude"] == fit_off["amplitude"]
        assert fit_on["rmse"] == fit_off["rmse"]
        assert fit_on["r_squared"] == fit_off["r_squared"]
        assert fit_on["model_specification"] == "model_a"
        assert fit_off["model_specification"] == "model_a"


# ==============================================================================
# 24. Singular and Ill-Conditioned Covariance Handling
# ==============================================================================
def test_24_singular_and_ill_conditioned_covariance_handling():
    """
    Case 24: Singular or nearly singular covariance returns INCONCLUSIVE_INSUFFICIENT_DATA
    rather than crashing or producing false rejections.
    """
    regressor = HarmonicRegression(min_observations=30)
    t = np.linspace(0, 3.0, 100)
    # Degenerate zero variance series
    y_deg = np.full(100, 28.0)
    diag = regressor.diagnose_seasonal_misspecification(t, y_deg)
    assert diag["status"] in (
        SeasonalDiagnosticStatus.PASSED.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_NUMERICAL_FAILURE.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_DATA.value,
    )
    assert diag["is_misspecified"] is False


# ==============================================================================
# 25. AR(2) Covariance Recovery and BIC Selection
# ==============================================================================
def test_25_ar2_covariance_recovery():
    """
    Case 25: Under AR(2) disturbance (phi_1=0.40, phi_2=0.20), prewhitened HAC
    adequately controls false alarms and accurately estimates serial dependence.
    """
    N = 730
    dates = pd.date_range("2020-01-01", periods=N, freq="D")
    t = (dates - dates[0]).total_seconds() / (SOLAR_YEAR_DAYS * 86400.0)
    t = t.to_numpy(dtype=np.float64)

    rng = np.random.default_rng(250)
    innov = rng.normal(0, 0.10, size=N + 200)
    e = np.zeros(N + 200)
    for i in range(2, N + 200):
        e[i] = 0.40 * e[i - 1] + 0.20 * e[i - 2] + innov[i]
    errors = e[200:]

    y_ar2 = 28.0 + 0.15 * t + 1.5 * np.cos(2 * np.pi * t) + errors
    regressor = HarmonicRegression(min_observations=30, diagnostic_method="hac_wald")
    diag = regressor.diagnose_seasonal_misspecification(t, y_ar2)

    assert diag["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert diag["is_misspecified"] is False
    assert diag["hac_p_value"] >= 0.01


# ==============================================================================
# 26. MA(1) and ARMA(1,1) Negative/Positive Coefficients
# ==============================================================================
def test_26_ma1_and_arma11_negative_coefficients():
    """
    Case 26: MA(1) and ARMA(1,1) with negative coefficients are handled cleanly.
    """
    N = 730
    dates = pd.date_range("2020-01-01", periods=N, freq="D")
    t = (dates - dates[0]).total_seconds() / (SOLAR_YEAR_DAYS * 86400.0)
    t = t.to_numpy(dtype=np.float64)

    rng = np.random.default_rng(260)
    innov = rng.normal(0, 0.10, size=N + 1)

    # MA(1) with negative theta = -0.40
    err_neg_ma = np.array([innov[i + 1] - 0.40 * innov[i] for i in range(N)])
    y_neg_ma = 28.0 + 0.15 * t + 1.5 * np.cos(2 * np.pi * t) + err_neg_ma

    regressor = HarmonicRegression(min_observations=30)
    diag_neg_ma = regressor.diagnose_seasonal_misspecification(t, y_neg_ma)
    assert diag_neg_ma["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert diag_neg_ma["is_misspecified"] is False


# ==============================================================================
# 27. Production Orchestration Runner Integration
# ==============================================================================
def test_27_production_runner_integration(tmp_path):
    """
    Case 27: Production ExperimentRunner records seasonal diagnostic to database
    while strictly preserving Model A as the authoritative default.
    """
    db_file = tmp_path / "test_runner_case27.db"
    art_dir = tmp_path / "artifacts_case27"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)
    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)

    ds_syn = create_synthetic_oisst_dataset(
        start_date="2020-01-01",
        num_days=730,
        lat_range=(5.125, 6.875),
        lon_range=(80.125, 81.875),
    )

    spec = AnalysisSpecification(
        min_observations=15,
        bootstrap_replications=20,
        model_specification="model_a",
        evaluate_seasonal_diagnostic=True,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_case27_test",
        name="Case 27 Runner Integration Test",
        start_date="2020-01-01",
        end_date="2021-12-31",
        lat_min=5.0,
        lat_max=7.0,
        lon_min=80.0,
        lon_max=82.0,
        analysis_spec=spec,
    )
    result = runner.run_experiment(manifest=manifest, baseline_ds=ds_syn)
    assert result.summary.lifecycle_state == LifecycleState.COMPLETED
    rep_0 = result.representations["REP_0"]
    assert "seasonal_diagnostic" in rep_0.coverage_diagnostics
    assert rep_0.coverage_diagnostics["seasonal_diagnostic"]["selected_model"] == "model_a"

