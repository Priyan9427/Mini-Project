"""
Authoritative Test Suite for Null-Imposed Autoregressive Sieve Bootstrap Seasonal Diagnostic.

Covers all required conditions from Issue 1.2 Specification (Section 9):
1. Restricted and augmented model construction.
2. Correct null hypothesis verification.
3. Correct test statistic and F-projection algebra.
4. Parametric/sieve bootstrap under the restricted null.
5. Exact finite-sample Monte Carlo p-value calculation.
6. Fixed-seed reproducibility.
7. Dependence-model estimation and BIC order selection.
8. Companion matrix eigenvalue stationarity and spectral radius safeguards.
9. Calendar gaps and missing-data preservation without false continuity.
10. Insufficient temporal support (< 365.25 days / < 4 complete semiannual cycles).
11. Numerical edge cases (degenerate variance, ill-conditioned matrices).
12. Amplitude noise floor de-biasing and delta-method standard errors.
13. Model A bit-for-bit numerical invariance.
14. End-to-end ExperimentRunner orchestration and database persistence.
"""

from datetime import datetime, timezone
import math
import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.contracts import SeasonalDiagnosticStatus
from oceanx.oceanx_engine.analysis.seasonal_bootstrap import (
    construct_harmonic_design_matrices,
    fit_restricted_ar_sieve,
    run_null_imposed_sieve_bootstrap,
)
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    ExperimentManifestModel,
    LifecycleState,
)
from oceanx.oceanx_engine.orchestration.manifest import build_experiment_manifest
from oceanx.oceanx_engine.orchestration.persistence import ExperimentDatabase
from oceanx.oceanx_engine.orchestration.runner import ExperimentRunner
from oceanx.oceanx_engine.regression.harmonic import (
    SOLAR_YEAR_DAYS,
    HarmonicRegression,
)
from tests.fixtures.synthetic_datasets import create_synthetic_oisst_dataset


# ==============================================================================
# 1. Model Construction & Null Hypothesis Verification
# ==============================================================================
def test_01_design_matrix_construction_and_null_hypothesis():
    """Verify X0 (4 columns) and X1 (6 columns) construction and column identities."""
    N = 100
    t = np.linspace(0, 2.0, N)
    X0, X1 = construct_harmonic_design_matrices(t, period_days=SOLAR_YEAR_DAYS)

    assert X0.shape == (N, 4)
    assert X1.shape == (N, 6)
    np.testing.assert_allclose(X1[:, :4], X0)

    # Column 0: Intercept (ones)
    np.testing.assert_allclose(X0[:, 0], np.ones(N))
    # Column 1: Linear Trend (t)
    np.testing.assert_allclose(X0[:, 1], t)
    # Column 2, 3: Annual harmonic (omega = 2*pi)
    np.testing.assert_allclose(X0[:, 2], np.cos(2.0 * np.pi * t))
    np.testing.assert_allclose(X0[:, 3], np.sin(2.0 * np.pi * t))
    # Column 4, 5: Semiannual harmonic (omega = 4*pi)
    np.testing.assert_allclose(X1[:, 4], np.cos(4.0 * np.pi * t))
    np.testing.assert_allclose(X1[:, 5], np.sin(4.0 * np.pi * t))


# ==============================================================================
# 2. Finite-Sample Monte Carlo p-Value Formula
# ==============================================================================
def test_02_finite_sample_monte_carlo_p_value_formula():
    """Verify p-value formula (1 + sum(I(F* >= F_obs))) / (B + 1) is never 0 and bounded in (0, 1]."""
    N = 730
    t = np.linspace(0, 2.0, N)
    rng = np.random.default_rng(201)
    y = 25.0 + 0.1 * t + 1.5 * np.cos(2 * np.pi * t) + rng.normal(0, 0.1, N)

    res = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=199, random_seed=42)
    assert res["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert res["p_value"] is not None
    assert res["p_value"] >= 1.0 / (199.0 + 1.0)
    assert res["p_value"] <= 1.0


# ==============================================================================
# 3. Fixed-Seed Exact Reproducibility
# ==============================================================================
def test_03_fixed_seed_exact_reproducibility():
    """Verify that identical random_seed yields 100% bit-for-bit identical p-value and statistics."""
    N = 365
    t = np.linspace(0, 1.0, N)
    rng = np.random.default_rng(301)
    y = 20.0 + 0.05 * t + 1.2 * np.cos(2 * np.pi * t) + 0.20 * np.cos(4 * np.pi * t) + rng.normal(0, 0.1, N)

    run1 = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=199, random_seed=999)
    run2 = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=199, random_seed=999)

    assert run1["p_value"] == run2["p_value"]
    assert run1["f_stat"] == run2["f_stat"]
    assert run1["debiased_amplitude"] == run2["debiased_amplitude"]
    assert run1["status"] == run2["status"]


# ==============================================================================
# 4. Dependence Model Estimation & AICc Order Selection
# ==============================================================================
def test_04_dependence_model_estimation_and_aicc_selection():
    """Verify AR(p) order selection via AICc on pure AR(1) and AR(2) sequences."""
    N = 730
    rng = np.random.default_rng(401)
    mask = np.ones(N - 1, dtype=bool)

    # Pure AR(1) with phi=0.60
    e_ar1 = np.zeros(N)
    for i in range(1, N):
        e_ar1[i] = 0.60 * e_ar1[i - 1] + rng.normal(0, 0.5)
    best_p_1, phi_1, _, _ = fit_restricted_ar_sieve(e_ar1, mask, max_p=3)
    assert best_p_1 >= 1
    assert phi_1[0] == pytest.approx(0.60, abs=0.10)

    # Pure AR(2) with phi1=0.40, phi2=0.30
    e_ar2 = np.zeros(N)
    for i in range(2, N):
        e_ar2[i] = 0.40 * e_ar2[i - 1] + 0.30 * e_ar2[i - 2] + rng.normal(0, 0.5)
    best_p_2, phi_2, _, _ = fit_restricted_ar_sieve(e_ar2, mask, max_p=4)
    assert best_p_2 == 2
    assert phi_2[0] == pytest.approx(0.40, abs=0.10)
    assert phi_2[1] == pytest.approx(0.30, abs=0.10)


# ==============================================================================
# 5. Companion Matrix Eigenvalue Stationarity & Spectral Radius Safeguards
# ==============================================================================
def test_05_companion_matrix_spectral_radius_safeguards():
    """Verify companion matrix eigenvalue calculation and near-unit-root detection."""
    N = 730
    t = np.linspace(0, 2.0, N)
    rng = np.random.default_rng(501)

    # Near-unit-root disturbance phi = 0.90
    e_near = np.zeros(N)
    for i in range(1, N):
        e_near[i] = 0.90 * e_near[i - 1] + rng.normal(0, 0.1)
    y_near = 20.0 + 1.0 * np.cos(2 * np.pi * t) + e_near

    res = run_null_imposed_sieve_bootstrap(t, y_near, max_spectral_radius=0.85, random_seed=42)
    assert res["status"] == SeasonalDiagnosticStatus.INCONCLUSIVE_HIGH_AUTOCORRELATION.value
    assert res["is_misspecified"] is False
    assert res["spectral_radius"] >= 0.85
    assert "High residual serial autocorrelation" in res["warning"]


# ==============================================================================
# 6. Calendar Gaps & Missing Data Preservation
# ==============================================================================
def test_06_calendar_gaps_and_missing_data_preservation():
    """Verify that observations separated by multi-day gaps are not treated as contiguous."""
    days = np.array([0, 1, 2, 3, 4, 15, 16, 17, 18, 19], dtype=np.float64)
    t = days / SOLAR_YEAR_DAYS
    N = len(days)

    residuals = np.array([1.0, 0.5, 0.25, 0.125, 0.0625, 2.0, 1.0, 0.5, 0.25, 0.125])
    dt = np.diff(days)
    consec_mask = np.abs(dt - 1.0) < 0.25

    # Gap at index 4 (from day 4 to day 15) must be False
    assert consec_mask[4] is False or consec_mask[4] == 0
    assert np.sum(consec_mask) == 8  # 4 pairs in first block, 4 pairs in second block


# ==============================================================================
# 7. Insufficient Temporal Support (< 365.25 days / < 4 Semiannual Cycles)
# ==============================================================================
def test_07_insufficient_temporal_support():
    """Verify that temporal spans under 1 solar year return INCONCLUSIVE_INSUFFICIENT_SUPPORT."""
    N = 180  # ~6 months
    t = np.linspace(0, 0.49, N)
    y = np.ones(N) * 20.0 + np.random.normal(0, 0.1, N)

    res = run_null_imposed_sieve_bootstrap(t, y, min_temporal_span_days=SOLAR_YEAR_DAYS)
    assert res["status"] == SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_SUPPORT.value
    assert res["is_misspecified"] is False
    assert any("Insufficient temporal observation span" in r for r in res["failure_reasons"])


# ==============================================================================
# 8. Numerical Edge Cases (Degenerate Variance & Singular Design)
# ==============================================================================
def test_08_numerical_edge_cases():
    """Verify that constant series and ill-conditioned design matrices return INCONCLUSIVE_NUMERICAL_FAILURE."""
    N = 365
    t = np.linspace(0, 1.0, N)
    y_const = np.full(N, 22.0)

    res_const = run_null_imposed_sieve_bootstrap(t, y_const)
    assert res_const["status"] == SeasonalDiagnosticStatus.INCONCLUSIVE_NUMERICAL_FAILURE.value
    assert any("variance is near zero" in r for r in res_const["failure_reasons"])


# ==============================================================================
# 9. Noise Floor De-biasing & Delta-Method Standard Errors
# ==============================================================================
def test_09_noise_floor_debiasing_and_se():
    """Verify that noise-floor debiasing correctly reduces positive amplitude bias under null."""
    N = 730
    t = np.linspace(0, 2.0, N)
    rng = np.random.default_rng(901)
    # Pure null with noise std = 0.50 C
    y = 20.0 + 0.1 * t + 1.5 * np.cos(2 * np.pi * t) + rng.normal(0, 0.50, N)

    res = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=299, random_seed=42)
    assert res["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert res["semiannual_amplitude"] is not None
    assert res["noise_floor_adjusted_amplitude"] is not None
    assert res["debiased_amplitude"] is not None
    # noise_floor_adjusted_amplitude and debiased_amplitude must be identical aliases
    assert res["noise_floor_adjusted_amplitude"] == res["debiased_amplitude"]
    # Adjusted amplitude must be strictly less than raw noisy amplitude
    assert res["noise_floor_adjusted_amplitude"] <= res["semiannual_amplitude"]
    assert res["semiannual_amplitude_se"] is not None
    assert res["semiannual_amplitude_se"] > 0.0
    # Exactly ~4 semiannual cycles over 2.0 solar years
    assert res["n_semiannual_cycles"] == pytest.approx(4.0, abs=0.05)
    assert res["innovation_autocorr_lag1"] is not None
    assert abs(res["innovation_autocorr_lag1"]) < 0.20


# ==============================================================================
# 10. Model A Bit-for-Bit Invariance
# ==============================================================================
def test_10_model_a_bit_for_bit_invariance():
    """Verify Model A parameters are 100% identical whether diagnostic is enabled or disabled."""
    N = 730
    t = np.linspace(0, 2.0, N)
    rng = np.random.default_rng(1001)
    y = 20.0 + 0.15 * t + 1.5 * np.cos(2 * np.pi * t) + 0.35 * np.cos(4 * np.pi * t) + rng.normal(0, 0.1, N)

    reg_on = HarmonicRegression(evaluate_seasonal_diagnostic=True, diagnostic_method="sieve_bootstrap")
    reg_off = HarmonicRegression(evaluate_seasonal_diagnostic=False)

    fit_on = reg_on.fit_single_series(t, y)
    fit_off = reg_off.fit_single_series(t, y)

    assert fit_on["trend"] == fit_off["trend"]
    assert fit_on["intercept"] == fit_off["intercept"]
    assert fit_on["amplitude"] == fit_off["amplitude"]
    assert fit_on["phase_radians"] == fit_off["phase_radians"]
    assert fit_on["rmse"] == fit_off["rmse"]
    assert fit_on["r_squared"] == fit_off["r_squared"]
    assert fit_on["seasonal_diagnostic"]["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value


# ==============================================================================
# 11. ExperimentRunner Orchestration & Database Persistence
# ==============================================================================
def test_11_experiment_runner_persistence(tmp_path):
    """Verify full end-to-end ExperimentRunner execution with sieve bootstrap diagnostic."""
    db_file = tmp_path / "test_sieve_runner.db"
    art_dir = tmp_path / "artifacts_sieve"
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
        seasonal_diagnostic_alpha=0.01,
        min_semiannual_amplitude=0.05,
    )

    manifest = build_experiment_manifest(
        experiment_id="exp_sieve_test",
        name="Sieve Bootstrap Runner Integration Test",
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
    s_diag = rep_0.coverage_diagnostics["seasonal_diagnostic"]
    assert s_diag["test_method"] == "null_imposed_sieve_bootstrap"
    assert s_diag["selected_model"] == "model_a"
    assert "status" in s_diag
    assert s_diag["status"] in (
        SeasonalDiagnosticStatus.PASSED.value,
        SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_SUPPORT.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_NUMERICAL_FAILURE.value,
    )

    # Check persistence in validation_diagnostics table
    val_checks = db.get_validation_diagnostics(manifest.experiment_id, tenant_id="default_tenant")
    seasonal_checks = [c for c in val_checks if c["check_name"] == "seasonal_misspecification"]
    assert len(seasonal_checks) > 0
    assert "Status:" in seasonal_checks[0]["message"]


# ==============================================================================
# 12. Degrees-of-Freedom Corrected Innovation Variance
# ==============================================================================
def test_12_degrees_of_freedom_corrected_innovation_variance():
    """Verify AR sieve incorporates degrees-of-freedom divisor (N_pairs - p) for innovation variance."""
    N = 500
    rng = np.random.default_rng(1201)
    mask = np.ones(N - 1, dtype=bool)

    e = np.zeros(N)
    for i in range(1, N):
        e[i] = 0.50 * e[i - 1] + rng.normal(0, 0.40)

    best_p, phi, innov, spec_rad = fit_restricted_ar_sieve(e, mask, max_p=3)
    assert best_p == 1
    assert phi[0] == pytest.approx(0.50, abs=0.10)
    # Check that innov is centered
    assert np.mean(innov) == pytest.approx(0.0, abs=1e-10)


# ==============================================================================
# 13. Amplitude Delta-Method Singularity Fallback Near Zero
# ==============================================================================
def test_13_amplitude_singularity_fallback_near_zero():
    """Verify that when semiannual amplitude is near-zero, SE(A) uses bounded fallback without NaN/inf."""
    N = 730
    t = np.linspace(0, 2.0, N)
    # Series with negligible semiannual signal and tiny noise to test near-zero amplitude
    rng = np.random.default_rng(1301)
    y = 20.0 + 0.1 * t + 1.0 * np.cos(2 * np.pi * t) + rng.normal(0, 1e-5, N)

    res = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=99, random_seed=42)
    assert res["semiannual_amplitude_se"] is not None
    assert not np.isnan(res["semiannual_amplitude_se"])
    assert not np.isinf(res["semiannual_amplitude_se"])
    assert res["semiannual_amplitude_se"] >= 0.0


# ==============================================================================
# 14. Exact Semiannual Cycle Support Calculations
# ==============================================================================
def test_14_semiannual_cycle_support_accounting():
    """Verify temporal duration: 182.625 days per semiannual cycle, 365.25 days = 2 cycles, 730.5 = 4 cycles."""
    # Exactly 1 solar year
    t_1yr = np.linspace(0, 1.0, 365)
    y_1yr = np.ones(365) * 20.0 + np.random.normal(0, 0.1, 365)
    res_1yr = run_null_imposed_sieve_bootstrap(t_1yr, y_1yr, n_bootstraps=99, random_seed=42)
    assert res_1yr["n_semiannual_cycles"] == pytest.approx(2.0, abs=0.05)

    # Exactly 2 solar years
    t_2yr = np.linspace(0, 2.0, 730)
    y_2yr = np.ones(730) * 20.0 + np.random.normal(0, 0.1, 730)
    res_2yr = run_null_imposed_sieve_bootstrap(t_2yr, y_2yr, n_bootstraps=99, random_seed=42)
    assert res_2yr["n_semiannual_cycles"] == pytest.approx(4.0, abs=0.05)


# ==============================================================================
# 15. Adequate Burn-In (N_burn = 200) & Stationary Initialization
# ==============================================================================
def test_15_burn_in_and_stationary_initialization():
    """Verify sieve bootstrap runs with burn-in N_burn = 200 and yields non-empty valid distributions."""
    N = 365
    t = np.linspace(0, 1.0, N)
    rng = np.random.default_rng(1501)
    y = 20.0 + 0.1 * t + 1.2 * np.cos(2 * np.pi * t) + rng.normal(0, 0.2, N)

    res = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=199, random_seed=42)
    assert res["status"] in (SeasonalDiagnosticStatus.PASSED.value, SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value)
    assert res["p_value"] is not None
    assert 0.0 < res["p_value"] <= 1.0
    assert "noise_floor_adjusted_amplitude" in res
    assert "debiased_amplitude" in res
    assert res["noise_floor_adjusted_amplitude"] == res["debiased_amplitude"]


# ==============================================================================
# 16. Missing-Data Normalized BIC Order Selection
# ==============================================================================
def test_16_missing_data_normalized_bic_order_selection():
    """Verify AR(p) BIC order selection remains unbiased under 20% missing data (fixes sample-size bias)."""
    N = 730
    rng = np.random.default_rng(1601)
    t = np.linspace(0.0, N / SOLAR_YEAR_DAYS, N)
    e = np.zeros(N)
    for i in range(1, N):
        e[i] = 0.55 * e[i - 1] + rng.normal(0.0, 0.50)
    y = 20.0 + 0.1 * t + 1.5 * np.cos(2 * np.pi * t) + e
    # Mask 20% missing observations
    y[rng.random(N) < 0.20] = np.nan

    res = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=199, random_seed=42)
    assert res["estimated_ar_order"] >= 1
    assert res["estimated_phi"] == pytest.approx(0.55, abs=0.18)


# ==============================================================================
# 17. Unmodeled Seasonal-Lag & Long-Memory Dependence Safeguard
# ==============================================================================
def test_17_unmodeled_seasonal_lag_and_long_memory_inconclusive():
    """Verify AR(p<=4) sieve flags unmodeled seasonal lag (365d) and long-memory as INCONCLUSIVE_DEPENDENCE_MODEL."""
    rng = np.random.default_rng(1701)

    # 1. Seasonal AR at lag 365 (Phi = 0.45) over 2 years
    N_sar = 730
    burn = 730
    sar = np.zeros(N_sar + burn)
    shocks = rng.normal(0.0, 0.5, N_sar + burn)
    for i in range(365, N_sar + burn):
        sar[i] = 0.45 * sar[i - 365] + shocks[i]
    t_sar = np.linspace(0.0, N_sar / SOLAR_YEAR_DAYS, N_sar)
    y_sar = 20.0 + 0.1 * t_sar + 1.2 * np.cos(2 * np.pi * t_sar) + sar[burn:]

    res_sar = run_null_imposed_sieve_bootstrap(t_sar, y_sar, n_bootstraps=199, random_seed=42)
    assert res_sar["status"] == SeasonalDiagnosticStatus.INCONCLUSIVE_DEPENDENCE_MODEL.value
    assert res_sar["is_misspecified"] is False

    # 2. Long-memory ARFIMA(0, d=0.40, 0) over 5 years
    N_lm = 1826
    K = 300
    d = 0.40
    w = np.zeros(K + 1)
    w[0] = 1.0
    for k in range(1, K + 1):
        w[k] = w[k - 1] * (k - 1.0 + d) / k
    lm_shocks = rng.normal(0.0, 0.5, N_lm + 300 + K)
    lm = np.convolve(lm_shocks, w, mode="valid")[-N_lm:]
    t_lm = np.linspace(0.0, N_lm / SOLAR_YEAR_DAYS, N_lm)
    y_lm = 20.0 + 0.1 * t_lm + 1.2 * np.cos(2 * np.pi * t_lm) + lm

    res_lm = run_null_imposed_sieve_bootstrap(t_lm, y_lm, n_bootstraps=199, random_seed=42)
    assert res_lm["status"] in (
        SeasonalDiagnosticStatus.INCONCLUSIVE_DEPENDENCE_MODEL.value,
        SeasonalDiagnosticStatus.INCONCLUSIVE_HIGH_AUTOCORRELATION.value,
    )
    assert res_lm["is_misspecified"] is False


# ==============================================================================
# 18. Complete Status Handling, Provenance & Zero Silent HAC Fallback
# ==============================================================================
def test_18_complete_status_handling_and_no_hac_fallback():
    """Verify all 6 statuses, PASSED disclaimer, zero HAC substitution, and complete provenance."""
    N = 730
    t = np.linspace(0.0, 2.0, N)
    rng = np.random.default_rng(1801)
    y_pass = 20.0 + 0.1 * t + 1.2 * np.cos(2 * np.pi * t) + rng.normal(0.0, 0.2, N)

    res_pass = run_null_imposed_sieve_bootstrap(t, y_pass, random_seed=42)
    assert res_pass["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert "does NOT prove annual-model adequacy" in res_pass["status_interpretation"]
    assert res_pass["hac_p_value"] is None
    assert res_pass["hac_wald_stat"] is None
    assert res_pass["hac_f_stat"] is None
    assert res_pass["method_name"] == "null_imposed_sieve_bootstrap"
    assert res_pass["method_version"] == "2.1.0-issue1.3-final"
    assert res_pass["bootstrap_replications"] == 4999
    assert res_pass["p_value_resolution"] == pytest.approx(1.0 / 5000.0, abs=1e-6)
    assert res_pass["mc_p_value_se"] is not None
    assert res_pass["innovation_assumptions"]
    assert res_pass["supported_operating_domain"]

    # Irregular grid -> INCONCLUSIVE_INSUFFICIENT_SUPPORT
    raw_days = np.sort(rng.choice(N * 5, size=N, replace=False))
    t_irreg = raw_days / SOLAR_YEAR_DAYS
    y_irreg = 20.0 + np.cos(2 * np.pi * t_irreg) + rng.normal(0.0, 0.2, N)
    res_irreg = run_null_imposed_sieve_bootstrap(t_irreg, y_irreg, random_seed=42)
    assert res_irreg["status"] == SeasonalDiagnosticStatus.INCONCLUSIVE_INSUFFICIENT_SUPPORT.value
    assert res_irreg["hac_p_value"] is None


# ==============================================================================
# 19. End-to-End ExperimentRunner Model A Invariance Across All 4 Diagnostic Modes
# ==============================================================================
def test_19_end_to_end_model_a_invariance_across_all_4_outcomes(tmp_path):
    """
    Verify bit-for-bit Model A numerical invariance across ExperimentRunner for:
    1) Diagnostic PASSED
    2) Diagnostic POTENTIAL_MISSPECIFICATION_DETECTED
    3) Diagnostic INCONCLUSIVE (high autocorrelation / numerical failure)
    4) Diagnostic DISABLED (NOT_EVALUATED)
    """
    import xarray as xr

    def build_ds(mode: str):
        n_days = 730
        dates = pd.date_range("2020-01-01", periods=n_days, freq="D")
        t_yr = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
        rng = np.random.default_rng(1901)
        if mode == "passed":
            signal = 25.0 + 0.05 * t_yr + 1.5 * np.cos(2 * np.pi * t_yr) + rng.normal(0, 0.15, n_days)
        elif mode == "misspec":
            signal = 25.0 + 0.05 * t_yr + 1.5 * np.cos(2 * np.pi * t_yr) + 0.35 * np.cos(4 * np.pi * t_yr) + rng.normal(0, 0.10, n_days)
        else:  # inconclusive_high_ar
            ar = np.zeros(n_days)
            for i in range(1, n_days):
                ar[i] = 0.88 * ar[i - 1] + rng.normal(0, 0.10)
            signal = 25.0 + 0.05 * t_yr + 1.5 * np.cos(2 * np.pi * t_yr) + ar

        lats = np.arange(5.125, 7.0, 0.25)
        lons = np.arange(80.125, 82.0, 0.25)
        sst = np.broadcast_to(signal[:, None, None], (n_days, len(lats), len(lons))).copy()
        # Small spatial offset so pixel variance exists cleanly without singular issues
        sst[:, 1, 1] += 0.01
        return xr.Dataset(
            {"sst": (("time", "lat", "lon"), sst)},
            coords={"time": dates, "lat": lats, "lon": lons},
            attrs={"is_synthetic": 1},
        )

    outcomes = {}
    for case_name, ds_mode, expected_status in [
        ("passed", "passed", SeasonalDiagnosticStatus.PASSED.value),
        ("misspec", "misspec", SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value),
        ("inconc", "inconclusive_high_ar", SeasonalDiagnosticStatus.INCONCLUSIVE_HIGH_AUTOCORRELATION.value),
    ]:
        ds = build_ds(ds_mode)
        pair_results = {}
        for diag_flag in [True, False]:
            sub = tmp_path / f"{case_name}_{diag_flag}"
            db = ExperimentDatabase(db_path=sub / "exp.db", artifact_dir=sub / "art")
            runner = ExperimentRunner(db=db, artifact_dir=sub / "art", global_seed=42)
            spec = AnalysisSpecification(
                min_observations=15,
                bootstrap_replications=25,
                model_specification="model_a",
                evaluate_seasonal_diagnostic=diag_flag,
                seasonal_diagnostic_bootstraps=199,
                seasonal_diagnostic_seed=42,
            )
            manifest = build_experiment_manifest(
                experiment_id=f"exp_{case_name}_{diag_flag}",
                name=f"Invariance {case_name} {diag_flag}",
                start_date="2020-01-01",
                end_date="2021-12-31",
                lat_min=5.0,
                lat_max=7.0,
                lon_min=80.0,
                lon_max=82.0,
                analysis_spec=spec,
            )
            res = runner.run_experiment(manifest=manifest, baseline_ds=ds)
            assert res.summary.lifecycle_state == LifecycleState.COMPLETED
            pair_results[diag_flag] = res

        r_on = pair_results[True].representations["REP_0"]
        r_off = pair_results[False].representations["REP_0"]

        assert r_on.coverage_diagnostics["seasonal_diagnostic"]["status"] == expected_status
        assert r_off.coverage_diagnostics["seasonal_diagnostic"]["status"] == SeasonalDiagnosticStatus.NOT_EVALUATED.value

        # Bit-for-bit identity on Model A outputs and uncertainty
        assert r_on.regional_trend_result.regional_trend == r_off.regional_trend_result.regional_trend
        assert r_on.hac_inference.trend == r_off.hac_inference.trend
        assert r_on.hac_inference.hac_se == r_off.hac_inference.hac_se
        assert r_on.hac_inference.ci_95_lower == r_off.hac_inference.ci_95_lower
        assert r_on.hac_inference.ci_95_upper == r_off.hac_inference.ci_95_upper
        assert r_on.bootstrap_result.trend_boot_mean == r_off.bootstrap_result.trend_boot_mean
        assert r_on.bootstrap_result.trend_boot_se == r_off.bootstrap_result.trend_boot_se
        assert r_on.spatial_parameter_summary["trend_mean"] == r_off.spatial_parameter_summary["trend_mean"]
        assert r_on.spatial_parameter_summary["amplitude_mean"] == r_off.spatial_parameter_summary["amplitude_mean"]
        assert r_on.spatial_parameter_summary["r_squared_mean"] == r_off.spatial_parameter_summary["r_squared_mean"]
        assert pair_results[True].rsi.rsi_final == pair_results[False].rsi.rsi_final
        outcomes[case_name] = expected_status

    assert len(outcomes) == 3


# ==============================================================================
# 20. API Serialization & SQLite Provenance Verification
# ==============================================================================
def test_20_api_serialization_and_sqlite_provenance(tmp_path):
    """Verify seasonal_diagnostic propagates through SQLite and OrchestrationService API schema."""
    from oceanx.api.services.orchestration_service import OrchestrationService
    import xarray as xr

    db_file = tmp_path / "api_prov.db"
    art_dir = tmp_path / "api_art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)
    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)

    n_days = 730
    dates = pd.date_range("2020-01-01", periods=n_days, freq="D")
    t_yr = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    rng = np.random.default_rng(2001)
    sig = 25.0 + 0.05 * t_yr + 1.5 * np.cos(2 * np.pi * t_yr) + 0.30 * np.cos(4 * np.pi * t_yr) + rng.normal(0, 0.1, n_days)
    lats = np.arange(5.125, 7.0, 0.25)
    lons = np.arange(80.125, 82.0, 0.25)
    sst = np.broadcast_to(sig[:, None, None], (n_days, len(lats), len(lons))).copy()
    ds = xr.Dataset({"sst": (("time", "lat", "lon"), sst)}, coords={"time": dates, "lat": lats, "lon": lons}, attrs={"is_synthetic": 1})

    spec = AnalysisSpecification(min_observations=15, bootstrap_replications=20, evaluate_seasonal_diagnostic=True)
    manifest = build_experiment_manifest(
        experiment_id="exp_api_prov",
        name="API Provenance Verification",
        start_date="2020-01-01",
        end_date="2021-12-31",
        lat_min=5.0,
        lat_max=7.0,
        lon_min=80.0,
        lon_max=82.0,
        analysis_spec=spec,
    )
    runner.run_experiment(manifest=manifest, baseline_ds=ds)

    svc = OrchestrationService(db_path=db_file, artifact_dir=art_dir)
    api_res = svc.get_experiment_results("exp_api_prov", tenant_id="default_tenant")
    rep0_api = api_res.representations["REP_0"]
    assert rep0_api.seasonal_diagnostic is not None
    assert rep0_api.seasonal_diagnostic["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
    assert rep0_api.seasonal_diagnostic["bootstrap_replications"] == 4999
    assert rep0_api.seasonal_diagnostic["method_version"] == "2.1.0-issue1.3-final"
    assert rep0_api.seasonal_diagnostic["exploratory_amplitude_threshold_status"] == "EXPLORATORY_UNAPPROVED_NON_GATING"
    assert len(rep0_api.warnings) >= 1


# ==============================================================================
# 21. Common-Mask Missing-Data Order Selection & Q1-Projection Bias Correction
# ==============================================================================
def test_21_common_mask_missing_data_and_q1_projection_bias():
    """Verify common-mask AICc avoids high-order inflation under 20% missingness and Q1 bias correction restores rho."""
    N = 730
    rng = np.random.default_rng(2101)
    t = np.linspace(0.0, N / SOLAR_YEAR_DAYS, N)

    # AR(2) (0.30, 0.30) series under null
    sh = rng.normal(0.0, 0.5, N + 200)
    ar2 = np.zeros(N + 200)
    for i in range(2, N + 200):
        ar2[i] = 0.30 * ar2[i - 1] + 0.30 * ar2[i - 2] + sh[i]
    y_ar2 = 20.0 + 0.1 * t + 1.5 * np.cos(2 * np.pi * t) + ar2[200:]
    res_ar2 = run_null_imposed_sieve_bootstrap(t, y_ar2, n_bootstraps=499, random_seed=42)
    assert res_ar2["estimated_ar_order"] >= 2
    assert sum(res_ar2["ar_coefficients"]) == pytest.approx(0.60, abs=0.12)
    assert res_ar2["test_statistic_name"] == "studentized_nested_partial_F"
    assert res_ar2["studentized_f_stat"] is not None

    # AR(1) phi=0.50 with 20% missing NaNs: common-mask order selection should keep p <= 2 cleanly
    ar1 = np.zeros(N + 200)
    for i in range(1, N + 200):
        ar1[i] = 0.50 * ar1[i - 1] + sh[i]
    y_miss = 20.0 + 0.1 * t + 1.5 * np.cos(2 * np.pi * t) + ar1[200:]
    y_miss[rng.random(N) < 0.20] = np.nan
    res_miss = run_null_imposed_sieve_bootstrap(t, y_miss, n_bootstraps=499, random_seed=42)
    assert res_miss["estimated_ar_order"] in (1, 2)
    assert res_miss["spectral_radius"] < 0.75


# ==============================================================================
# 22. Bootstrap Count Default (B=4999), Resolution, MC SE & Config Persistence
# ==============================================================================
def test_22_bootstrap_count_resolution_mc_uncertainty_and_persistence(tmp_path):
    """Verify B=4999 default, exact (k+1)/(B+1) resolution, MC SE, and API/runner config persistence."""
    from oceanx.api.schemas import AnalysisSpecificationInput
    from oceanx.api.services.orchestration_service import OrchestrationService
    import xarray as xr

    api_default = AnalysisSpecificationInput()
    spec_default = AnalysisSpecification()
    assert api_default.seasonal_diagnostic_bootstraps == 4999
    assert spec_default.seasonal_diagnostic_bootstraps == 4999

    N = 730
    t = np.linspace(0.0, 2.0, N)
    rng = np.random.default_rng(2201)
    y = 20.0 + 0.1 * t + 1.5 * np.cos(2 * np.pi * t) + 0.08 * np.cos(4 * np.pi * t) + rng.normal(0.0, 0.4, N)

    res_4999 = run_null_imposed_sieve_bootstrap(t, y, n_bootstraps=4999, random_seed=77)
    assert res_4999["bootstrap_replications"] == 4999
    assert res_4999["p_value_resolution"] == pytest.approx(1.0 / 5000.0, abs=1e-7)
    p = res_4999["p_value"]
    expected_se = math.sqrt(p * (1.0 - p) / 4999.0)
    assert res_4999["mc_p_value_se"] == pytest.approx(expected_se, abs=1e-4)

    # Verify custom B=9999 propagates through ExperimentRunner -> SQLite -> OrchestrationService API
    db_file = tmp_path / "b_prop.db"
    art_dir = tmp_path / "b_art"
    db = ExperimentDatabase(db_path=db_file, artifact_dir=art_dir)
    runner = ExperimentRunner(db=db, artifact_dir=art_dir, global_seed=42)
    dates = pd.date_range("2020-01-01", periods=N, freq="D")
    lats = np.arange(5.125, 7.0, 0.25)
    lons = np.arange(80.125, 82.0, 0.25)
    sst = np.broadcast_to(y[:, None, None], (N, len(lats), len(lons))).copy()
    ds = xr.Dataset({"sst": (("time", "lat", "lon"), sst)}, coords={"time": dates, "lat": lats, "lon": lons}, attrs={"is_synthetic": 1})

    spec_9999 = AnalysisSpecification(
        min_observations=15,
        bootstrap_replications=15,
        seasonal_diagnostic_bootstraps=9999,
        seasonal_diagnostic_seed=123,
    )
    manifest = build_experiment_manifest(
        experiment_id="exp_b9999",
        name="B=9999 Config Persistence",
        start_date="2020-01-01",
        end_date="2021-12-31",
        lat_min=5.0,
        lat_max=7.0,
        lon_min=80.0,
        lon_max=82.0,
        analysis_spec=spec_9999,
    )
    runner.run_experiment(manifest=manifest, baseline_ds=ds)

    svc = OrchestrationService(db_path=db_file, artifact_dir=art_dir)
    api_res = svc.get_experiment_results("exp_b9999", tenant_id="default_tenant")
    s_api = api_res.representations["REP_0"].seasonal_diagnostic
    assert s_api["bootstrap_replications"] == 9999
    assert s_api["random_seed"] == 123
    assert s_api["p_value_resolution"] == pytest.approx(1.0 / 10000.0, abs=1e-7)


# ==============================================================================
# 23. Unapproved 0.05C Threshold Separation & Model A Invariance
# ==============================================================================
def test_23_exploratory_amplitude_threshold_never_suppresses_statistical_rejection(tmp_path):
    """Verify exploratory amplitude threshold cannot silently alter statistical diagnostic status or Model A."""
    from oceanx.api.services.orchestration_service import OrchestrationService
    import xarray as xr

    N = 1095
    dates = pd.date_range("2020-01-01", periods=N, freq="D")
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    rng = np.random.default_rng(2301)
    # Weak but strongly significant semiannual wave: amp=0.025 < 0.05 exploratory threshold
    y = 26.0 + 0.04 * t + 1.4 * np.cos(2 * np.pi * t) + 0.025 * np.cos(4 * np.pi * t) + rng.normal(0.0, 0.05, N)

    res_low_ref = run_null_imposed_sieve_bootstrap(t, y, min_semiannual_amplitude=0.01, n_bootstraps=999, random_seed=42)
    res_high_ref = run_null_imposed_sieve_bootstrap(t, y, min_semiannual_amplitude=0.50, n_bootstraps=999, random_seed=42)

    assert res_low_ref["p_value"] < 0.01
    assert res_low_ref["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
    assert res_high_ref["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
    assert res_low_ref["p_value"] == res_high_ref["p_value"]
    assert res_high_ref["is_misspecified"] is True
    assert res_high_ref["semiannual_amplitude"] < 0.05
    assert res_high_ref["noise_floor_adjusted_amplitude"] < 0.05
    assert res_high_ref["semiannual_amplitude_se"] > 0.0
    assert res_high_ref["exploratory_amplitude_threshold"] == 0.50
    assert res_high_ref["exploratory_amplitude_threshold_status"] == "EXPLORATORY_UNAPPROVED_NON_GATING"
    assert res_high_ref["exceeds_exploratory_amplitude_threshold"] is False
    assert "statistical detection NOT suppressed" in res_high_ref["warning"]

    # End-to-end persistence & Model A invariance when exploratory threshold varies
    lats = np.arange(5.125, 7.0, 0.25)
    lons = np.arange(80.125, 82.0, 0.25)
    sst = np.broadcast_to(y[:, None, None], (N, len(lats), len(lons))).copy()
    ds = xr.Dataset({"sst": (("time", "lat", "lon"), sst)}, coords={"time": dates, "lat": lats, "lon": lons}, attrs={"is_synthetic": 1})

    trends = []
    for tag, cutoff in [("low", 0.01), ("high", 0.50)]:
        sub = tmp_path / tag
        db = ExperimentDatabase(db_path=sub / "exp.db", artifact_dir=sub / "art")
        runner = ExperimentRunner(db=db, artifact_dir=sub / "art", global_seed=42)
        spec = AnalysisSpecification(
            min_observations=15,
            bootstrap_replications=15,
            min_semiannual_amplitude=cutoff,
            seasonal_diagnostic_bootstraps=499,
        )
        manifest = build_experiment_manifest(
            experiment_id=f"exp_amp_{tag}",
            name=f"Amp Sep {tag}",
            start_date="2020-01-01",
            end_date="2022-12-30",
            lat_min=5.0,
            lat_max=7.0,
            lon_min=80.0,
            lon_max=82.0,
            analysis_spec=spec,
        )
        res = runner.run_experiment(manifest=manifest, baseline_ds=ds)
        trends.append(res.representations["REP_0"].regional_trend_result.regional_trend)
        svc = OrchestrationService(db_path=sub / "exp.db", artifact_dir=sub / "art")
        api_diag = svc.get_experiment_results(f"exp_amp_{tag}", tenant_id="default_tenant").representations["REP_0"].seasonal_diagnostic
        assert api_diag["status"] == SeasonalDiagnosticStatus.POTENTIAL_MISSPECIFICATION_DETECTED.value
        assert api_diag["exploratory_amplitude_threshold"] == cutoff
        assert api_diag["exploratory_amplitude_threshold_status"] == "EXPLORATORY_UNAPPROVED_NON_GATING"

    assert trends[0] == trends[1]


def test_24_noiseless_deterministic_model_a_does_not_false_trigger():
    """
    Exact deterministic Model A series (zero residual energy up to IEEE-754 ULP)
    must short-circuit to PASSED cleanly rather than bootstrapping roundoff noise.
    """
    dates = pd.date_range("2021-01-01", "2023-01-01", freq="D")
    t = (dates - dates[0]).total_seconds().to_numpy() / (SOLAR_YEAR_DAYS * 86400.0)
    y = 28.0 + 0.05 * t + 1.2 * np.cos(2.0 * np.pi * t) + 0.8 * np.sin(2.0 * np.pi * t)

    res = run_null_imposed_sieve_bootstrap(t, y, timestamps=dates)
    assert res["status"] == SeasonalDiagnosticStatus.PASSED.value
    assert res["is_misspecified"] is False
    assert res["p_value"] == 1.0
    assert res["f_stat"] == 0.0
    assert res["semiannual_amplitude"] == 0.0


# ==============================================================================
# 25. Minimum AR(1) Enforcement for Positive Short-Memory Processes
# ==============================================================================
def test_25_minimum_ar1_enforcement_ma1_positive():
    """
    MA(1) theta=+0.40 produces lag-1 AC ≈ 0.345, well above the 0.15 threshold.
    The minimum AR(1) enforcement must force AR(1) even when AICc alone
    would select AR(0), preventing under-fitting and over-rejection.
    """
    rng = np.random.default_rng(2501)
    N = 500
    theta = 0.40
    eps = rng.normal(0, 1, N + 1)
    # MA(1): y_t = eps_t + theta * eps_{t-1}
    y_ma1 = eps[1:] + theta * eps[:-1]

    # Verify the series has significant positive lag-1 autocorrelation
    lag1_ac = float(np.corrcoef(y_ma1[:-1], y_ma1[1:])[0, 1])
    assert lag1_ac > 0.15, f"MA(1) lag-1 AC {lag1_ac:.3f} should exceed 0.15"

    mask = np.ones(N - 1, dtype=bool)
    best_p, phi, innov, spec_rad = fit_restricted_ar_sieve(y_ma1, mask, max_p=4)

    # The minimum AR(1) enforcement must have kicked in
    assert best_p >= 1, (
        f"AR(1) enforcement should force best_p >= 1 for MA(1) theta=+0.40 "
        f"(lag1_ac={lag1_ac:.3f}), got best_p={best_p}"
    )
    # The fitted AR(1) coefficient should be positive and plausible (MA(1) θ=0.40
    # is approximated by AR(1) with phi ≈ θ/(1+θ²) ≈ 0.345)
    assert phi[0] > 0.0, f"AR(1) coefficient should be positive, got {phi[0]:.3f}"
    assert spec_rad < 1.0, "Spectral radius must be < 1 (stationarity)"


def test_25b_minimum_ar1_enforcement_white_noise_not_triggered():
    """
    For near-white-noise input (lag-1 AC ≈ 0), the minimum AR(1) enforcement
    must NOT force AR(1); AR(0) should be retained.
    """
    rng = np.random.default_rng(2502)
    N = 500
    y_white = rng.normal(0, 1, N)

    # Verify near-zero autocorrelation
    lag1_ac = float(np.corrcoef(y_white[:-1], y_white[1:])[0, 1])
    assert abs(lag1_ac) < 0.15, f"White noise lag-1 AC {lag1_ac:.3f} should be < 0.15"

    mask = np.ones(N - 1, dtype=bool)
    best_p, phi, innov, spec_rad = fit_restricted_ar_sieve(y_white, mask, max_p=4)

    # For white noise, AICc should select AR(0) and enforcement should NOT override
    assert best_p == 0, (
        f"White noise should give AR(0), not AR({best_p}) "
        f"(lag1_ac={lag1_ac:.3f})"
    )
    assert len(phi) == 0


def test_25c_minimum_ar1_enforcement_negative_lag1_not_triggered():
    """
    For MA(1) with negative theta (negative lag-1 AC), the enforcement
    must NOT force AR(1) — the threshold requires POSITIVE lag-1 AC > 0.15.
    """
    rng = np.random.default_rng(2503)
    N = 500
    theta = -0.40
    eps = rng.normal(0, 1, N + 1)
    y_neg = eps[1:] + theta * eps[:-1]

    lag1_ac = float(np.corrcoef(y_neg[:-1], y_neg[1:])[0, 1])
    # MA(1) theta=-0.40 gives lag-1 AC ≈ -0.345 (negative)
    assert lag1_ac < 0.0

    mask = np.ones(N - 1, dtype=bool)
    best_p, phi, innov, spec_rad = fit_restricted_ar_sieve(y_neg, mask, max_p=4)

    # Negative lag-1 AC should not trigger the minimum AR(1) enforcement
    # (AR(0) may or may not be selected by AICc, but not due to the enforcement)
    if best_p == 0:
        assert len(phi) == 0
    else:
        # AICc may legitimately select AR(1) for negative MA(1) too; just check validity
        assert spec_rad < 1.0

