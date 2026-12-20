"""
Heteroskedasticity and Autocorrelation Consistent (HAC / Newey-West) Inference.

Implements the Newey & West (1987, 1994) HAC covariance estimator using a Bartlett kernel
to compute robust standard errors and confidence intervals for harmonic regression parameters:
    V_HAC = q * (X'X)^(-1) Omega_hat (X'X)^(-1)
where:
    Omega_hat = Gamma_0 + sum_{j=1}^m (1 - j / (m + 1)) * (Gamma_j + Gamma_j')
    q = N / (N - K) is the finite-sample degrees-of-freedom correction factor.

Scientific Features:
- Positive semi-definiteness guaranteed by the Bartlett kernel (Fourier transform of Fejér kernel).
- Frequency-aware bandwidth selection across daily, weekly, and monthly representations.
- Small-sample degrees-of-freedom correction: q = N / (N - K) (MacKinnon & White 1985; Greene 2018).
- Delta method standard errors for seasonal amplitude and phase.
- Missing-data preservation: non-finite observations are excluded from score moments.
- Numerical safety: detects rank deficiency, ill-conditioned matrices, and degenerate constant residuals.
"""

import logging
import math
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
import pandas as pd
from scipy import stats
import xarray as xr

from oceanx.oceanx_engine.analysis.contracts import HACInferenceResult

logger = logging.getLogger(__name__)


def compute_frequency_aware_bandwidth(
    n_obs: int,
    cadence: str = "daily",
    user_bandwidth: Optional[int] = None,
) -> Tuple[int, str]:
    """
    Select Newey-West Bartlett kernel bandwidth lag truncation parameter (m)
    based on the temporal cadence and sample size.

    Rules:
    - If user_bandwidth is explicitly provided, it is validated and used.
    - Daily observations: m = round(4 * (N / 100)^(2/9)) with ocean decorrelation floor (7 lags).
      For N=1826 days, m = 8 lags (8 days).
    - Weekly observations: m = round(3 * (N / 100)^(2/9)) with floor (3 lags).
      For N=262 weeks, m = 4 lags (28 days).
    - Monthly observations: m = round(2 * (N / 100)^(2/9)) with floor (2 lags).
      For N=60 months, m = 2 lags (~60 days).
    - Maximum allowable bandwidth: m <= max(1, N // 4) to prevent noisy higher-lag estimates.
    """
    if user_bandwidth is not None:
        m = max(1, int(user_bandwidth))
        return m, f"User-specified: {m} lags"

    if n_obs <= 0:
        raise ValueError(f"Sample size n_obs must be positive, got {n_obs}.")

    cadence_lower = cadence.lower().strip()
    base_factor = (n_obs / 100.0) ** (2.0 / 9.0)
    max_allowable = max(1, n_obs // 4)

    if "daily" in cadence_lower or "day" in cadence_lower:
        # Daily: Newey-West rule of thumb with a minimum of 7 lags to capture synoptic timescales
        m_formula = int(round(4.0 * base_factor))
        m = min(max(m_formula, 7), max_allowable)
        rule_desc = f"Newey-West daily frequency-aware: round(4*(N/100)^(2/9)) [floor=7, max={max_allowable}] -> {m} lags"
    elif "week" in cadence_lower:
        m_formula = int(round(3.0 * base_factor))
        m = min(max(m_formula, 3), max_allowable)
        rule_desc = f"Newey-West weekly frequency-aware: round(3*(N/100)^(2/9)) [floor=3, max={max_allowable}] -> {m} lags"
    elif "month" in cadence_lower:
        m_formula = int(round(2.0 * base_factor))
        m = min(max(m_formula, 2), max_allowable)
        rule_desc = f"Newey-West monthly frequency-aware: round(2*(N/100)^(2/9)) [floor=2, max={max_allowable}] -> {m} lags"
    else:
        m_formula = int(round(4.0 * base_factor))
        m = min(max(m_formula, 2), max_allowable)
        rule_desc = f"Standard Newey-West rule: round(4*(N/100)^(2/9)) [floor=2, max={max_allowable}] -> {m} lags"

    return m, rule_desc


def compute_hac_covariance(
    X: np.ndarray,
    residuals: np.ndarray,
    bandwidth: int,
    small_sample_correction: bool = True,
) -> np.ndarray:
    """
    Compute Newey-West HAC covariance matrix of OLS estimator.

    Parameters:
    -----------
    X : np.ndarray
        Design matrix (N, K), assumed full column rank.
    residuals : np.ndarray
        Residual vector (N,).
    bandwidth : int
        Bartlett kernel lag truncation parameter m >= 0.
    small_sample_correction : bool
        Whether to apply finite-sample degrees-of-freedom correction factor q = N / (N - K)
        (default: True; MacKinnon & White 1985).

    Returns:
    --------
    np.ndarray
        (K, K) positive semi-definite HAC covariance matrix.
    """
    N, K = X.shape
    if N != len(residuals):
        raise ValueError(f"Length mismatch: X has {N} rows, residuals has {len(residuals)} elements.")
    if bandwidth < 0:
        raise ValueError(f"Bandwidth must be non-negative, got {bandwidth}.")

    # Scores s_t = X_t * u_t (shape: (N, K))
    scores = X * residuals[:, np.newaxis]

    # Gamma_0 = sum_{t=1}^N s_t s_t'
    Omega = scores.T @ scores

    # Autocovariance terms with Bartlett kernel weights w(j, m) = 1 - j / (m + 1)
    for j in range(1, bandwidth + 1):
        weight = 1.0 - (float(j) / (float(bandwidth) + 1.0))
        # Gamma_j = sum_{t=j+1}^N s_t s_{t-j}'
        Gamma_j = scores[j:].T @ scores[:-j]
        Omega += weight * (Gamma_j + Gamma_j.T)

    # Bread matrix (X'X)^(-1) via QR inversion for numerical stability
    try:
        Q, R = np.linalg.qr(X, mode="reduced")
        # (X'X)^(-1) = (R'R)^(-1) = R^(-1) (R^(-1))'
        R_inv = np.linalg.inv(R)
        XtX_inv = R_inv @ R_inv.T
    except Exception:
        XtX_inv = np.linalg.pinv(X.T @ X)

    # Sandwich: V_HAC = (X'X)^(-1) Omega (X'X)^(-1)
    V_hac = XtX_inv @ Omega @ XtX_inv

    # Finite-sample degrees of freedom correction
    if small_sample_correction and N > K:
        df_corr = float(N) / float(N - K)
        V_hac = V_hac * df_corr

    # Ensure symmetric positive semi-definite
    V_hac = 0.5 * (V_hac + V_hac.T)
    return V_hac


def compute_prewhitened_hac_covariance(
    X: np.ndarray,
    residuals: np.ndarray,
    timestamps: Optional[Union[pd.DatetimeIndex, np.ndarray]] = None,
    bandwidth: Optional[int] = None,
    small_sample_correction: bool = True,
    max_phi: float = 0.95,
    max_ar_order: int = 2,
    period_days: float = 365.25,
) -> Tuple[np.ndarray, List[float], int, float, int]:
    """
    Compute Prewhitened & Autocorrelation-Consistent Covariance matrix using
    conventional vector score prewhitening (Andrews & Monahan 1992).

    Mathematical Formulation:
    -------------------------
    1. For auxiliary regression y_t = x_t' beta + e_t, the score vector is:
           z_t = x_t * e_t  in R^K.
    2. Vector score prewhitening filters the scores directly:
           z_t^* = z_t - sum_{j=1}^p phi_j * z_{t-j}
       where phi_j are AR(p) parameters estimated from residuals, with p in {1, 2}
       selected by Bayesian Information Criterion (BIC).
       CRITICAL: z_t^* = x_t e_t - sum phi_j x_{t-j} e_{t-j} is NOT equivalent
       to x_t (e_t - sum phi_j e_{t-j}) because the design matrix x_t changes over time.
    3. Boundary & Gap Handling:
       - If timestamps are provided (or inferred from spacing), lagged pairs (z_t, z_{t-1})
         are formed ONLY between strictly consecutive observations (|dt - 1 day| < 0.25 days).
       - Gaps in the time sequence are not crossed.
       - The initial observation of each contiguous segment is scaled by the stationary
         innovation factor sqrt(max(1e-4, 1 - phi_1^2)) rather than subtracting a distant lag.
    4. Bartlett Kernel HAC on Innovations:
       - Computes Omega^* on quasi-white scores z_t^* with bandwidth m_pw.
    5. Returns:
       - V_pw: Sandwich covariance of prewhitened scores: (X'X)^(-1) Omega^* (X'X)^(-1) * q
       - phi_estimates: list of estimated AR coefficients [phi_1, ...]
       - selected_order: p (1 or 2)
       - n_eff: effective sample size accounting for serial persistence
       - bw: bandwidth parameter used
    """
    N, K = X.shape
    if N < max(4, max_ar_order + 2):
        raise ValueError(f"Insufficient observations (N={N}) for prewhitened HAC covariance.")

    # 1. Determine consecutive observation adjacency mask
    if timestamps is not None and len(timestamps) == N:
        if isinstance(timestamps, pd.DatetimeIndex):
            dt_days = np.asarray((timestamps[1:] - timestamps[:-1]).total_seconds(), dtype=np.float64) / 86400.0
        else:
            # Numeric time coordinate in solar years
            dt_days = np.diff(timestamps) * period_days
        is_consec_1 = np.abs(dt_days - 1.0) < 0.25
    else:
        # Default assumption: regular daily grid
        is_consec_1 = np.ones(N - 1, dtype=bool)

    # 2. Fit AR(1) on valid consecutive residual pairs
    res_curr_1 = residuals[1:]
    res_lag_1 = residuals[:-1]
    valid_pairs_1 = is_consec_1

    if np.sum(valid_pairs_1) < 5:
        # Degenerate: fall back to unlagged OLS covariance
        XtX_inv = np.linalg.pinv(X.T @ X)
        sigma2 = float(np.mean(residuals**2))
        V_naive = XtX_inv * sigma2
        return V_naive, [0.0], 1, float(N), 1

    c0_1 = float(np.dot(res_lag_1[valid_pairs_1], res_lag_1[valid_pairs_1]))
    c1_1 = float(np.dot(res_curr_1[valid_pairs_1], res_lag_1[valid_pairs_1]))
    hat_phi_1 = float(c1_1 / c0_1) if c0_1 > 1e-12 else 0.0
    hat_phi_1 = max(-max_phi, min(max_phi, hat_phi_1))

    # Compute AR(1) residual sum of squares and BIC
    e_star_1 = res_curr_1[valid_pairs_1] - hat_phi_1 * res_lag_1[valid_pairs_1]
    n_pairs_1 = len(e_star_1)
    var_1 = float(np.var(e_star_1)) if n_pairs_1 > 1 else 1e-4
    bic_1 = n_pairs_1 * math.log(max(1e-12, var_1)) + 1.0 * math.log(max(1, n_pairs_1))

    # 3. Fit AR(2) if requested and sufficient data
    selected_order = 1
    phi_estimates = [hat_phi_1]

    if max_ar_order >= 2 and N > 15:
        # Valid triplets for AR(2): both lag 1 and lag 2 are consecutive
        is_consec_2 = is_consec_1[1:] & is_consec_1[:-1]
        if np.sum(is_consec_2) >= 10:
            res_target_2 = residuals[2:][is_consec_2]
            R_mat_2 = np.column_stack([
                residuals[1:-1][is_consec_2],
                residuals[:-2][is_consec_2],
            ])
            try:
                p_vec, _, _, _ = np.linalg.lstsq(R_mat_2, res_target_2, rcond=None)
                p1_cand, p2_cand = float(p_vec[0]), float(p_vec[1])
                # Check stationarity of AR(2): roots outside unit circle
                # |phi_2| < 1, phi_1 + phi_2 < 1, phi_2 - phi_1 < 1
                is_stationary_ar2 = (
                    abs(p2_cand) < 0.95
                    and (p1_cand + p2_cand) < 0.95
                    and (p2_cand - p1_cand) < 0.95
                )
                if is_stationary_ar2:
                    e_star_2 = res_target_2 - R_mat_2 @ p_vec
                    n_pairs_2 = len(e_star_2)
                    var_2 = float(np.var(e_star_2)) if n_pairs_2 > 1 else 1e-4
                    bic_2 = n_pairs_2 * math.log(max(1e-12, var_2)) + 2.0 * math.log(max(1, n_pairs_2))
                    if bic_2 < bic_1 - 2.0:  # Meaningful BIC improvement (Kass & Raftery 1995)
                        selected_order = 2
                        phi_estimates = [p1_cand, p2_cand]
            except Exception:
                pass

    # 4. Effective sample size
    if selected_order == 1:
        denom = max(1e-4, 1.0 + abs(hat_phi_1))
        n_eff = float(N * (1.0 - abs(hat_phi_1)) / denom)
    else:
        p1, p2 = phi_estimates[0], phi_estimates[1]
        sum_phi = abs(p1) + abs(p2)
        denom = max(1e-4, 1.0 + sum_phi)
        n_eff = float(N * max(0.01, 1.0 - sum_phi) / denom)

    # 5. Conventional Vector Score Prewhitening:
    #    z_t = x_t * e_t
    #    z_t^* = z_t - sum_{j=1}^p phi_j * z_{t-j}
    scores = X * residuals[:, np.newaxis]
    scores_star = np.zeros_like(scores)

    if selected_order == 1:
        phi1 = phi_estimates[0]
        stat_scale = math.sqrt(max(1e-4, 1.0 - phi1**2))
        scores_star[0] = scores[0] * stat_scale
        for i in range(1, N):
            if is_consec_1[i - 1]:
                scores_star[i] = scores[i] - phi1 * scores[i - 1]
            else:
                scores_star[i] = scores[i] * stat_scale
    else:
        p1, p2 = phi_estimates[0], phi_estimates[1]
        # Exact stationary AR(2) Yule-Walker innovation-to-marginal variance ratio:
        # sigma_eps^2 / gamma(0) = (1 + p2) * ((1 - p2)^2 - p1^2) / (1 - p2)
        stat_var_ratio = ((1.0 + p2) * ((1.0 - p2) ** 2 - p1**2)) / max(1e-6, 1.0 - p2)
        stat_scale = math.sqrt(max(1e-4, stat_var_ratio))
        scores_star[0] = scores[0] * stat_scale
        if N > 1:
            if is_consec_1[0]:
                scores_star[1] = scores[1] - p1 * scores[0]
            else:
                scores_star[1] = scores[1] * stat_scale
        for i in range(2, N):
            if is_consec_1[i - 1] and is_consec_1[i - 2]:
                scores_star[i] = scores[i] - p1 * scores[i - 1] - p2 * scores[i - 2]
            elif is_consec_1[i - 1]:
                scores_star[i] = scores[i] - p1 * scores[i - 1]
            else:
                scores_star[i] = scores[i] * stat_scale

    # 6. Bandwidth for quasi-white innovations
    if bandwidth is None:
        bw = max(3, int(round(2.0 * ((N / 100.0) ** (2.0 / 9.0)))))
    else:
        bw = max(1, int(bandwidth))
    bw = min(bw, max(1, N // 4))

    # 7. Compute Bartlett kernel covariance Omega^* strictly within contiguous calendar segments
    #    so missing-data gaps are never crossed and Omega^* remains symmetric PSD.
    seg_bounds: List[Tuple[int, int]] = []
    seg_start = 0
    for idx in range(N - 1):
        if not is_consec_1[idx]:
            seg_bounds.append((seg_start, idx + 1))
            seg_start = idx + 1
    seg_bounds.append((seg_start, N))

    Omega_star = np.zeros((K, K), dtype=np.float64)
    for s_start, s_end in seg_bounds:
        seg = scores_star[s_start:s_end]
        seg_len = s_end - s_start
        Omega_star += seg.T @ seg
        for j in range(1, min(bw, seg_len - 1) + 1):
            weight = 1.0 - (float(j) / (float(bw) + 1.0))
            Gamma_j = seg[j:].T @ seg[:-j]
            Omega_star += weight * (Gamma_j + Gamma_j.T)

    # 8. Bread matrix (X'X)^(-1)
    try:
        Q, R = np.linalg.qr(X, mode="reduced")
        R_inv = np.linalg.inv(R)
        XtX_inv = R_inv @ R_inv.T
    except Exception:
        XtX_inv = np.linalg.pinv(X.T @ X)

    # 9. Prewhitened sandwich covariance V_pw
    V_pw = XtX_inv @ Omega_star @ XtX_inv
    if small_sample_correction and N > K:
        V_pw = V_pw * (float(N) / float(N - K))

    V_pw = 0.5 * (V_pw + V_pw.T)
    return V_pw, phi_estimates, selected_order, n_eff, bw


def fit_harmonic_regression_with_hac(
    time_series: Union[np.ndarray, xr.DataArray],
    timestamps: Optional[pd.DatetimeIndex] = None,
    cadence: str = "daily",
    user_bandwidth: Optional[int] = None,
    rep_id: str = "REP_0",
    min_amplitude: float = 0.05,
    min_observations: int = 30,
    small_sample_correction: bool = True,
    model_specification: str = "model_a",
) -> HACInferenceResult:
    """
    Fit annual harmonic regression and compute frequency-aware HAC inference.

    Parameters:
    -----------
    time_series : Union[np.ndarray, xr.DataArray]
        1D regional SST time series (°C).
    timestamps : Optional[pd.DatetimeIndex]
        Observation timestamps. Inferred if time_series is xr.DataArray with 'time'.
    cadence : str
        Temporal resolution: 'daily', 'weekly', or 'monthly'.
    user_bandwidth : Optional[int]
        Optional custom bandwidth override.
    rep_id : str
        Representation identifier.
    min_amplitude : float
        Operational cutoff for phase identifiability (default: 0.05°C).
    min_observations : int
        Minimum number of valid observations required to fit.
    small_sample_correction : bool
        Whether to apply finite-sample correction q = N / (N - K) (default: True).
    model_specification : str
        'model_a' (annual cycle, default) or 'model_b' (annual and semiannual cycles).

    Returns:
    --------
    HACInferenceResult
        Complete typed result containing trend, HAC standard error, CI, and diagnostics.
    """
    if isinstance(time_series, xr.DataArray):
        y = time_series.values.astype(np.float64)
        if timestamps is None and "time" in time_series.coords:
            timestamps = pd.to_datetime(time_series["time"].values)
        if "representation_id" in time_series.attrs:
            rep_id = str(time_series.attrs["representation_id"])
        if "temporal_resolution" in time_series.attrs:
            cadence = str(time_series.attrs["temporal_resolution"])
    else:
        y = np.asarray(time_series, dtype=np.float64)

    if timestamps is None:
        raise ValueError("timestamps must be provided if time_series is not an xarray.DataArray with 'time'.")

    valid_mask = np.isfinite(y)
    n_valid = int(np.sum(valid_mask))

    if n_valid < min_observations:
        raise ValueError(
            f"Insufficient valid observations ({n_valid}) to compute HAC inference (min required: {min_observations})."
        )

    # Imported lazily to avoid a package-init cycle:
    # regression.harmonic -> analysis.contracts -> analysis.__init__ -> analysis.hac.
    from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression

    fitter = HarmonicRegression(
        min_observations=min_observations,
        min_amplitude=min_amplitude,
        model_specification=model_specification,
        evaluate_seasonal_diagnostic=False,
    )

    # Time coordinate in solar years from origin
    origin = timestamps[0]
    t_years = (timestamps - origin).total_seconds() / (fitter.period_days * 86400.0)
    t_arr = t_years.to_numpy(dtype=np.float64)

    # Fit 1D series
    fit_stats = fitter.fit_single_series(t_arr, y, origin=origin)

    if np.isnan(fit_stats["trend"]) or np.isnan(fit_stats["intercept"]):
        raise ValueError(
            "Harmonic regression fit failed: design matrix is rank-deficient or ill-conditioned. "
            "Cannot compute valid HAC inference."
        )

    beta = fitter.coefficient_vector(fit_stats)
    K = len(beta)

    # Valid subset design matrix
    X_full = fitter.construct_design_matrix(t_arr)
    X_v = X_full[valid_mask]
    y_v = y[valid_mask]

    rank_X = np.linalg.matrix_rank(X_v)
    cond_X = float(np.linalg.cond(X_v))
    if rank_X < K or cond_X > 1e12:
        raise ValueError(
            f"Design matrix is rank-deficient (rank {rank_X} < {K}) or ill-conditioned (cond {cond_X:.2e} > 1e12). "
            "Cannot compute valid HAC inference."
        )

    res_v = y_v - (X_v @ beta)

    N_v = len(y_v)
    df = N_v - K
    df_eff = max(1, df)

    # Bandwidth selection
    m, rule_desc = compute_frequency_aware_bandwidth(N_v, cadence=cadence, user_bandwidth=user_bandwidth)
    logger.debug(
        "HAC bandwidth selected for %s: m=%d lags [%s]; n_valid=%d, cadence=%s, model=%s",
        rep_id,
        m,
        rule_desc,
        N_v,
        cadence,
        model_specification,
    )

    # Check for constant input series (zero variance)
    y_var = float(np.var(y_v))
    if y_var <= 1e-14:
        logger.warning("Input series is constant (zero variance). HAC covariance is degenerate.")
        trend_val = float(beta[1])
        return HACInferenceResult(
            rep_id=rep_id,
            trend=trend_val,
            hac_se=0.0,
            t_stat=np.nan,
            p_value=np.nan,
            ci_90_lower=trend_val,
            ci_90_upper=trend_val,
            ci_95_lower=trend_val,
            ci_95_upper=trend_val,
            bandwidth_lags=m,
            bandwidth_rule=rule_desc,
            degrees_of_freedom=df,
            effective_sample_size=float(N_v),
            amplitude=float(fit_stats["amplitude"]),
            amplitude_se=0.0,
            phase_radians=float(fit_stats["phase_radians"]) if np.isfinite(fit_stats["phase_radians"]) else 0.0,
            phase_se=None,
            rmse=0.0,
            r_squared=0.0,
        )

    # HAC covariance
    V_hac = compute_hac_covariance(
        X_v, res_v, bandwidth=m, small_sample_correction=small_sample_correction
    )

    # Parameter standard errors
    se_params = np.sqrt(np.maximum(np.diag(V_hac), 1e-16))
    trend_se = float(se_params[1])

    # t-statistic and p-value for trend (beta_1)
    trend_val = float(beta[1])
    if trend_se > 1e-12:
        t_stat = trend_val / trend_se
        p_val = float(2.0 * stats.t.sf(abs(t_stat), df=df_eff))
    else:
        t_stat = np.nan
        p_val = np.nan

    # Critical values for 90% (alpha=0.10) and 95% (alpha=0.05)
    t_crit_90 = float(stats.t.ppf(0.95, df=df_eff))
    t_crit_95 = float(stats.t.ppf(0.975, df=df_eff))

    ci_90 = (trend_val - t_crit_90 * trend_se, trend_val + t_crit_90 * trend_se)
    ci_95 = (trend_val - t_crit_95 * trend_se, trend_val + t_crit_95 * trend_se)

    # Delta method for seasonal amplitude: A = sqrt(beta_2^2 + beta_3^2)
    b2, b3 = beta[2], beta[3]
    amp = float(np.sqrt(b2**2 + b3**2))
    if amp > 1e-8:
        # grad A = [0, 0, b2/A, b3/A]
        grad_A = np.zeros(K)
        grad_A[2:4] = b2 / amp, b3 / amp
        var_A = float(grad_A.T @ V_hac @ grad_A)
        amp_se = float(np.sqrt(max(var_A, 1e-16)))
    else:
        amp_se = 0.0

    # Delta method for phase: theta = atan2(b3, b2)
    if amp >= min_amplitude and not np.isnan(fit_stats["phase_radians"]):
        # grad theta = [0, 0, -b3 / A^2, b2 / A^2]
        grad_theta = np.zeros(K)
        grad_theta[2:4] = -b3 / (amp**2), b2 / (amp**2)
        var_theta = float(grad_theta.T @ V_hac @ grad_theta)
        phase_se = float(np.sqrt(max(var_theta, 1e-16)))
    else:
        phase_se = None

    # OLS standard error for comparison and effective sample size
    rss = float(np.sum(res_v**2))
    sigma2_ols = rss / df_eff
    try:
        Q, R = np.linalg.qr(X_v, mode="reduced")
        R_inv = np.linalg.inv(R)
        XtX_inv = R_inv @ R_inv.T
        ols_se_trend = float(np.sqrt(sigma2_ols * XtX_inv[1, 1]))
    except Exception:
        ols_se_trend = trend_se

    n_eff = float(N_v * (ols_se_trend / trend_se)**2) if trend_se > 1e-12 else float(N_v)

    logger.debug(
        "HAC inference complete for %s: trend=%.6f °C/yr, HAC_SE=%.6f, p=%.4f, "
        "t=%.3f, 90%%CI=[%.6f, %.6f], n_eff=%.1f",
        rep_id,
        trend_val,
        trend_se,
        p_val if p_val is not None and np.isfinite(p_val) else float("nan"),
        float(t_stat) if np.isfinite(t_stat) else float("nan"),
        float(ci_90[0]),
        float(ci_90[1]),
        n_eff,
    )

    return HACInferenceResult(
        rep_id=rep_id,
        trend=trend_val,
        hac_se=trend_se,
        t_stat=float(t_stat),
        p_value=p_val,
        ci_90_lower=float(ci_90[0]),
        ci_90_upper=float(ci_90[1]),
        ci_95_lower=float(ci_95[0]),
        ci_95_upper=float(ci_95[1]),
        bandwidth_lags=m,
        bandwidth_rule=rule_desc,
        degrees_of_freedom=df,
        effective_sample_size=n_eff,
        amplitude=amp,
        amplitude_se=amp_se,
        phase_radians=float(fit_stats["phase_radians"]) if np.isfinite(fit_stats["phase_radians"]) else 0.0,
        phase_se=phase_se,
        rmse=float(fit_stats["rmse"]),
        r_squared=float(fit_stats["r_squared"]),
    )
