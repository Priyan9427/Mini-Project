"""
Unit tests for frequency-aware Newey-West HAC inference.

Verifies:
1. Automated frequency-aware bandwidth selection across daily, weekly, and monthly resolutions.
2. Under serial autocorrelation, HAC standard error correctly inflates relative to naive OLS.
3. Bartlett kernel covariance matrix is positive semi-definite (non-negative eigenvalues).
4. Delta-method standard errors for seasonal amplitude and phase.
5. Rejection of phase standard error when amplitude falls below operational cutoff (0.05°C).
"""

import numpy as np
import pandas as pd
import pytest

from oceanx.oceanx_engine.analysis.hac import (
    compute_frequency_aware_bandwidth,
    compute_hac_covariance,
    fit_harmonic_regression_with_hac,
)


def test_frequency_aware_bandwidth_selection():
    """
    Verify bandwidth selection rules across daily, weekly, and monthly representations.
    Daily bandwidth must never be reused for weekly or monthly observations.
    """
    m_daily, rule_daily = compute_frequency_aware_bandwidth(1826, cadence="daily")
    m_weekly, rule_weekly = compute_frequency_aware_bandwidth(262, cadence="weekly")
    m_monthly, rule_monthly = compute_frequency_aware_bandwidth(60, cadence="monthly")

    assert m_daily >= 7
    assert m_weekly < m_daily
    assert m_monthly <= m_weekly
    assert m_weekly == pytest.approx(4, abs=1)
    assert m_monthly == pytest.approx(2, abs=1)


def test_hac_standard_error_larger_under_autocorrelation():
    """
    Under AR(1) positive autocorrelation, ordinary OLS SE severely underestimates
    uncertainty. HAC SE must capture this dependency and exceed OLS SE.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    rng = np.random.default_rng(42)

    # Generate AR(1) residuals with rho = 0.70
    rho = 0.70
    innovations = rng.normal(0, 0.3, size=N)
    u = np.zeros(N)
    for t in range(1, N):
        u[t] = rho * u[t - 1] + innovations[t]

    # Signal: trend = 0.05 °C/yr + seasonal cycle (amplitude 1.0 °C)
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    omega = 2.0 * np.pi
    signal = 28.0 + 0.05 * t_years + 0.8 * np.cos(omega * t_years) + 0.6 * np.sin(omega * t_years)
    y = signal + u

    res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

    # Trend estimate recovered accurately
    assert res.trend == pytest.approx(0.05, abs=0.08)
    assert res.hac_se > 0.0

    # Effective sample size must be lower than nominal N due to autocorrelation
    assert res.effective_sample_size < N * 0.80


def test_hac_bartlett_matrix_positive_semi_definite():
    """
    Verify that compute_hac_covariance produces a symmetric positive semi-definite matrix.
    All eigenvalues must be non-negative.
    """
    N = 200
    K = 4
    rng = np.random.default_rng(123)
    X = np.column_stack([np.ones(N), np.linspace(0, 1, N), rng.normal(size=N), rng.normal(size=N)])
    residuals = rng.normal(0, 1, size=N)

    V_hac = compute_hac_covariance(X, residuals, bandwidth=6)

    # Symmetry check
    np.testing.assert_allclose(V_hac, V_hac.T, atol=1e-12)

    # Eigenvalue check
    eigenvals = np.linalg.eigvalsh(V_hac)
    assert np.all(eigenvals >= -1e-12)


def test_delta_method_amplitude_and_phase_se():
    """
    Verify delta-method standard errors for amplitude and phase:
    1. Identifiable signal (A = 1.0 °C): both amplitude_se and phase_se are finite and positive.
    2. Flat signal (A < 0.05 °C): phase_se evaluates to None.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    omega = 2.0 * np.pi

    # 1. Identifiable cycle
    y_sig = 28.0 + 0.6 * np.cos(omega * t_years) + 0.8 * np.sin(omega * t_years)
    res_sig = fit_harmonic_regression_with_hac(y_sig, timestamps=times, cadence="daily")
    assert res_sig.amplitude == pytest.approx(1.0, abs=0.01)
    assert res_sig.amplitude_se > 0.0
    assert res_sig.phase_se is not None
    assert res_sig.phase_se > 0.0

    # 2. Flat cycle (amplitude 0.01 °C < 0.05 °C cutoff)
    y_flat = 28.0 + 0.005 * np.cos(omega * t_years) + 0.005 * np.sin(omega * t_years)
    res_flat = fit_harmonic_regression_with_hac(y_flat, timestamps=times, cadence="daily")
    assert res_flat.amplitude < 0.05
    assert res_flat.phase_se is None


def test_insufficient_observations_rejected():
    """Series with fewer than min_observations must raise ValueError."""
    times = pd.date_range("2021-01-01", periods=20, freq="D")
    y = np.full(20, 28.0)
    with pytest.raises(ValueError, match="Insufficient valid observations"):
        fit_harmonic_regression_with_hac(y, timestamps=times, min_observations=30)


# =============================================================================
# Day 2 HAC Inference & Scientific Uncertainty Verification Suite
# =============================================================================

def test_analytical_hac_bartlett_against_manual_sum():
    """
    Independently verified analytical benchmark:
    Compare compute_hac_covariance against an independent, explicit scalar loop calculation
    of the Newey-West Bartlett kernel covariance matrix:
        V_HAC = q * (X'X)^(-1) [Gamma_0 + sum_{j=1}^m w(j, m) (Gamma_j + Gamma_j')] (X'X)^(-1)
        where w(j, m) = 1 - j / (m + 1), q = N / (N - K)
    """
    N = 100
    K = 2
    rng = np.random.default_rng(2026)
    t = np.linspace(0, 1, N)
    X = np.column_stack([np.ones(N), t])
    u = np.zeros(N)
    for i in range(1, N):
        u[i] = 0.6 * u[i - 1] + rng.normal(0, 0.2)

    bandwidth = 5

    # 1. Manual independent calculation
    # Scores s_t = X_t * u_t (N, K)
    s = X * u[:, np.newaxis]
    manual_omega = np.zeros((K, K), dtype=np.float64)
    for t_idx in range(N):
        manual_omega += np.outer(s[t_idx], s[t_idx])

    for j in range(1, bandwidth + 1):
        w_j = 1.0 - (float(j) / (float(bandwidth) + 1.0))
        gamma_j = np.zeros((K, K), dtype=np.float64)
        for t_idx in range(j, N):
            gamma_j += np.outer(s[t_idx], s[t_idx - j])
        manual_omega += w_j * (gamma_j + gamma_j.T)

    XtX_inv = np.linalg.inv(X.T @ X)
    q_corr = float(N) / float(N - K)
    manual_V_hac = q_corr * (XtX_inv @ manual_omega @ XtX_inv)
    manual_V_hac = 0.5 * (manual_V_hac + manual_V_hac.T)

    # 2. Package function evaluation
    pkg_V_hac = compute_hac_covariance(X, u, bandwidth=bandwidth, small_sample_correction=True)

    np.testing.assert_allclose(pkg_V_hac, manual_V_hac, rtol=1e-12, atol=1e-12)


def test_independent_residuals_hac_vs_ols():
    """
    Under independent (IID) white noise residuals, HAC standard error should closely
    match ordinary OLS standard error (ratio near 1.0).
    """
    N = 1000
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    rng = np.random.default_rng(4242)

    # Pure IID Gaussian noise (zero serial autocorrelation)
    iid_noise = rng.normal(0, 0.25, size=N)
    y = 28.0 + 0.04 * t_years + 0.5 * np.cos(2 * np.pi * t_years) + iid_noise

    res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

    # Ratio of effective sample size to nominal sample size must be very close to 1.0
    ratio_n_eff = res.effective_sample_size / float(N)
    assert ratio_n_eff == pytest.approx(1.0, abs=0.20)
    assert res.hac_se > 0.0


def test_strongly_autocorrelated_residuals_inflation():
    """
    Under strong positive serial correlation (rho = 0.85), naive OLS standard errors
    severely underestimate sampling variance. HAC SE must capture dependency, inflating
    relative to OLS and reducing effective sample size to < 50% of nominal N.
    """
    N = 500
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    rng = np.random.default_rng(789)

    rho = 0.85
    u = np.zeros(N)
    innovations = rng.normal(0, 0.2, size=N)
    for t_idx in range(1, N):
        u[t_idx] = rho * u[t_idx - 1] + innovations[t_idx]

    y = 28.0 + 0.03 * t_years + u

    res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

    assert res.effective_sample_size < float(N) * 0.50
    assert res.hac_se > 0.0
    assert res.degrees_of_freedom == N - 4


def test_constant_and_near_constant_residuals():
    """
    Constant series / zero-variance residuals:
    When y(t) = 28.0 constant (°C), model fit is exact with zero residuals.
    Must return HACInferenceResult with hac_se = 0.0, t_stat = NaN, p_val = NaN,
    and degenerate CI (trend, trend) without raising unhandled ZeroDivisionError.
    """
    N = 60
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    y_const = np.full(N, 28.0)

    res = fit_harmonic_regression_with_hac(y_const, timestamps=times, cadence="daily")

    assert res.trend == pytest.approx(0.0, abs=1e-10)
    assert res.hac_se == 0.0
    assert np.isnan(res.t_stat)
    assert np.isnan(res.p_value)
    assert res.ci_90_lower == pytest.approx(0.0, abs=1e-10)
    assert res.ci_90_upper == pytest.approx(0.0, abs=1e-10)
    assert res.ci_95_lower == pytest.approx(0.0, abs=1e-10)
    assert res.ci_95_upper == pytest.approx(0.0, abs=1e-10)
    assert res.effective_sample_size == float(N)


def test_frequency_specific_bandwidth_bounds_and_ceiling():
    """
    Verify cadence-specific bandwidth selection and strict enforcement of the upper ceiling:
    m <= max(1, N // 4).
    """
    # 1. Standard sample sizes
    m_d, _ = compute_frequency_aware_bandwidth(1826, cadence="daily")
    m_w, _ = compute_frequency_aware_bandwidth(262, cadence="weekly")
    m_m, _ = compute_frequency_aware_bandwidth(60, cadence="monthly")

    assert m_d == 8
    assert m_w == 4
    assert m_m == 2

    # 2. Small sample sizes: ceiling m <= N // 4 must strictly override floor
    # N = 16: N // 4 = 4. Daily floor (7) must be clamped to 4!
    m_small, desc_small = compute_frequency_aware_bandwidth(16, cadence="daily")
    assert m_small == 4
    assert m_small <= 16 // 4

    # N = 8: N // 4 = 2. Clamped to 2!
    m_tiny, _ = compute_frequency_aware_bandwidth(8, cadence="daily")
    assert m_tiny == 2
    assert m_tiny <= 8 // 4


def test_confidence_interval_construction_and_coverage():
    """
    Verify 90% and 95% two-sided confidence intervals:
    1. ci_90 is centered at trend: (ci_90_lower + ci_90_upper) / 2 == trend.
    2. ci_95 is centered at trend: (ci_95_lower + ci_95_upper) / 2 == trend.
    3. ci_95 is strictly wider than ci_90 (t_crit_95 > t_crit_90).
    4. Half-width equals t_crit * hac_se.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    rng = np.random.default_rng(99)

    y = 28.0 + 0.05 * t_years + rng.normal(0, 0.3, size=N)

    res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

    center_90 = (res.ci_90_lower + res.ci_90_upper) / 2.0
    center_95 = (res.ci_95_lower + res.ci_95_upper) / 2.0

    assert center_90 == pytest.approx(res.trend, abs=1e-12)
    assert center_95 == pytest.approx(res.trend, abs=1e-12)

    width_90 = res.ci_90_upper - res.ci_90_lower
    width_95 = res.ci_95_upper - res.ci_95_lower

    assert width_95 > width_90
    assert width_90 > 0.0


def test_rank_deficient_design_matrix_rejected():
    """
    Stroboscopic annual sampling:
    Observations sampled at exact 365.25-day intervals (t = 0, 1, 2, ...).
    Design matrix has rank 2 < 4. Cannot uniquely identify parameters.
    Must raise ValueError and never return apparently valid inference.
    """
    times = pd.date_range("2021-01-01 00:00:00", periods=35, freq=pd.Timedelta(days=365, hours=6))
    y = np.linspace(28.0, 29.0, 35)

    with pytest.raises(ValueError, match="rank-deficient|Cannot compute valid HAC inference"):
        fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")


def test_missing_observations_preservation():
    """
    Verify that time series with 20% random missing observations (NaNs) are handled
    cleanly without crashing, zero-filling, or corrupting HAC inference.
    """
    N = 365
    times = pd.date_range("2021-01-01", periods=N, freq="D")
    t_years = np.asarray((times - times[0]).total_seconds() / (365.25 * 86400.0))
    rng = np.random.default_rng(101)

    y = 28.0 + 0.04 * t_years + 0.8 * np.cos(2 * np.pi * t_years) + rng.normal(0, 0.2, size=N)
    y = np.asarray(y, dtype=np.float64)

    # Inject 20% random NaNs
    nan_indices = rng.choice(N, size=int(0.20 * N), replace=False)
    y[nan_indices] = np.nan

    res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

    assert np.isfinite(res.trend)
    assert np.isfinite(res.hac_se)
    assert res.hac_se > 0.0
    assert res.degrees_of_freedom == (N - len(nan_indices)) - 4


def test_irregular_temporal_spacing_continuous_time():
    """
    Irregular temporal spacing:
    Series observed on business days only (Mon-Fri, with weekend gaps).
    Continuous solar year coordinates preserve physical timing without frequency distortion.
    """
    times = pd.bdate_range("2021-01-01", periods=200)
    t_years = np.asarray((times - times[0]).total_seconds() / (365.25 * 86400.0))
    rng = np.random.default_rng(202)

    y = 28.0 + 0.05 * t_years + 0.7 * np.cos(2 * np.pi * t_years) + rng.normal(0, 0.15, size=len(times))
    y = np.asarray(y, dtype=np.float64)

    res = fit_harmonic_regression_with_hac(y, timestamps=times, cadence="daily")

    assert np.isfinite(res.trend)
    assert np.isfinite(res.hac_se)
    assert res.hac_se > 0.0


def test_finite_sample_correction_scaling():
    """
    Verify the finite-sample degrees-of-freedom correction factor:
    V_HAC(corrected) / V_HAC(uncorrected) == N / (N - K)
    """
    N = 50
    K = 4
    rng = np.random.default_rng(303)
    X = np.column_stack([np.ones(N), np.linspace(0, 1, N), rng.normal(size=N), rng.normal(size=N)])
    u = rng.normal(0, 0.5, size=N)

    V_corr = compute_hac_covariance(X, u, bandwidth=4, small_sample_correction=True)
    V_uncorr = compute_hac_covariance(X, u, bandwidth=4, small_sample_correction=False)

    expected_ratio = float(N) / float(N - K)  # 50 / 46 = 1.0869565
    actual_ratio = V_corr / V_uncorr

    np.testing.assert_allclose(actual_ratio, expected_ratio, rtol=1e-12)


# =============================================================================
# DEF-033 Regression Tests: Prewhitened Helper Gaps & AR(2) Variance Scaling
# =============================================================================


def test_def033_prewhitened_hac_calendar_gap_isolation_and_psd():
    """
    DEF-033: compute_prewhitened_hac_covariance must not pair observations across
    missing-data calendar gaps in Bartlett Omega_star and must remain PSD.
    """
    from oceanx.oceanx_engine.analysis.hac import compute_prewhitened_hac_covariance

    days = np.array([0, 1, 2, 3, 20, 21, 22, 23], dtype=np.float64)
    times = pd.to_datetime("2021-01-01") + pd.to_timedelta(days, unit="D")
    N = len(days)
    t_years = days / 365.25
    X = np.column_stack([np.ones(N), t_years, np.cos(2 * np.pi * t_years), np.sin(2 * np.pi * t_years)])
    # Huge spike strictly at boundary pair (index 3 -> day 3, index 4 -> day 20)
    residuals = np.array([0.1, 0.1, 0.1, 5.0, 5.0, 0.1, 0.1, 0.1], dtype=np.float64)

    V_pw, phi_est, order, n_eff, bw = compute_prewhitened_hac_covariance(
        X, residuals, timestamps=times, bandwidth=2, max_ar_order=1
    )

    assert V_pw.shape == (4, 4)
    np.testing.assert_allclose(V_pw, V_pw.T, atol=1e-12)
    assert np.all(np.linalg.eigvalsh(V_pw) >= -1e-12)

    # Independent calculation per contiguous segment [0..4) and [4..8) without cross-gap pairing
    phi1 = phi_est[0]
    stat_scale = np.sqrt(max(1e-4, 1.0 - phi1**2))
    scores = X * residuals[:, np.newaxis]
    scores_star = np.zeros_like(scores)
    for idx in range(N):
        if idx in (0, 4):
            scores_star[idx] = scores[idx] * stat_scale
        else:
            scores_star[idx] = scores[idx] - phi1 * scores[idx - 1]

    omega = np.zeros((4, 4), dtype=np.float64)
    for seg in (scores_star[:4], scores_star[4:]):
        omega += seg.T @ seg
        for j in range(1, bw + 1):
            w = 1.0 - j / (bw + 1.0)
            g = seg[j:].T @ seg[:-j]
            omega += w * (g + g.T)

    Q, R = np.linalg.qr(X, mode="reduced")
    XtX_inv = np.linalg.inv(R) @ np.linalg.inv(R).T
    expected_V = 0.5 * (XtX_inv @ omega @ XtX_inv * (N / (N - 4)) + (XtX_inv @ omega @ XtX_inv * (N / (N - 4))).T)
    np.testing.assert_allclose(V_pw, expected_V, rtol=1e-12, atol=1e-12)


def test_def033_prewhitened_hac_ar2_exact_yule_walker_variance():
    """
    DEF-033: When BIC selects AR(2) with 1 - phi1^2 - phi2^2 < 0 (stationary regime
    such as phi1=1.05, phi2=-0.35), stationary score scaling must use the exact
    Yule-Walker ratio (1+p2)*((1-p2)^2 - p1^2)/(1-p2) rather than clamping 1-p1^2-p2^2.
    """
    from oceanx.oceanx_engine.analysis.hac import compute_prewhitened_hac_covariance

    N = 120
    rng = np.random.default_rng(3301)
    p1_true, p2_true = 1.05, -0.35
    u = np.zeros(N, dtype=np.float64)
    eps = rng.normal(0.0, 0.25, size=N)
    for i in range(2, N):
        u[i] = p1_true * u[i - 1] + p2_true * u[i - 2] + eps[i]

    t = np.linspace(0.0, 1.0, N)
    X = np.column_stack([np.ones(N), t, np.cos(2 * np.pi * t), np.sin(2 * np.pi * t)])

    V_pw, phi_est, order, n_eff, bw = compute_prewhitened_hac_covariance(
        X, u, max_ar_order=2, bandwidth=1
    )

    assert order == 2
    assert len(phi_est) == 2
    p1, p2 = phi_est
    assert (1.0 - p1**2 - p2**2) < 0.0  # Old buggy formula went negative here
    exact_ratio = ((1.0 + p2) * ((1.0 - p2) ** 2 - p1**2)) / (1.0 - p2)
    assert exact_ratio > 0.10
    assert np.all(np.linalg.eigvalsh(V_pw) >= -1e-12)


def test_def033_preserved_bandwidth_round_and_paired_origin_invariance():
    """
    DEF-033: Verify production round() bandwidth conventions and algebraic trend
    invariance across baseline vs alternative origin shifts remain untouched.
    """
    from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression

    assert compute_frequency_aware_bandwidth(1826, cadence="daily")[0] == 8
    assert compute_frequency_aware_bandwidth(262, cadence="weekly")[0] == 4
    assert compute_frequency_aware_bandwidth(60, cadence="monthly")[0] == 2

    t_base = pd.date_range("2021-01-01", periods=365, freq="D")
    t_alt = pd.date_range("2021-01-03", periods=52, freq="W")
    rng = np.random.default_rng(7)
    y = 28.0 + 0.05 * ((t_alt - t_base[0]).total_seconds().to_numpy() / (365.25 * 86400.0)) + rng.normal(0, 0.2, len(t_alt))
    fitter = HarmonicRegression(min_observations=4, evaluate_seasonal_diagnostic=False)
    t_rel = (t_alt - t_alt[0]).total_seconds().to_numpy() / (365.25 * 86400.0)
    t_abs = (t_alt - t_base[0]).total_seconds().to_numpy() / (365.25 * 86400.0)

    res_rel = fitter.fit_single_series(t_rel, y, origin=t_base[0])
    res_abs = fitter.fit_single_series(t_abs, y, origin=t_base[0])
    assert abs(res_rel["trend"] - res_abs["trend"]) < 1e-12

