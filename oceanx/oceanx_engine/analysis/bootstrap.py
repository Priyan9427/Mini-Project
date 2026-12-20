"""
Moving Block Bootstrap (MBB) and Automated Block-Length Selection Engine.

Implements:
1. Patton, Politis & White (2009) automated block-length selection for stationary time series,
   with strict missing-data awareness (no false temporal adjacency).
2. Moving Block Bootstrap (MBB) drawing genuine contiguous blocks without crossing missing-data gaps.
3. Resampling of harmonic regression residuals to compute empirical confidence intervals.
4. Deterministic RNG seeding, failure tracking, and non-imputation missing observation handling.
"""

import logging
import math
import time
from typing import List, Optional, Tuple, Union
import numpy as np
import pandas as pd

from oceanx.oceanx_engine.analysis.contracts import BootstrapResult


logger = logging.getLogger(__name__)


class InsufficientSupportError(ValueError):
    """Raised when temporal coverage or contiguous segment length is insufficient for block bootstrap."""
    pass


class MissingDataBlockError(ValueError):
    """Raised when block construction cannot satisfy missing data constraints."""
    pass


def identify_contiguous_segments(
    time_series: np.ndarray,
    timestamps: Optional[pd.DatetimeIndex] = None,
) -> List[Tuple[int, int]]:
    """
    Identify contiguous segments of finite (non-NaN) observations.

    If timestamps are provided, checks that consecutive valid observations are
    separated by the expected temporal delta (or regular step).

    Parameters:
    -----------
    time_series : np.ndarray
        1D array of observations (may contain NaNs).
    timestamps : Optional[pd.DatetimeIndex]
        Optional datetime index corresponding to time_series.

    Returns:
    --------
    List[Tuple[int, int]]
        List of (start_idx, end_idx) tuples (inclusive) for each contiguous segment.
    """
    arr = np.asarray(time_series)
    valid = np.isfinite(arr)
    n = len(arr)

    if n == 0 or not np.any(valid):
        return []

    segments: List[Tuple[int, int]] = []
    in_segment = False
    seg_start = 0

    # Calculate expected time step if timestamps provided
    expected_step: Optional[pd.Timedelta] = None
    if timestamps is not None and len(timestamps) > 1:
        # Infer median time step from consecutive valid timestamps
        diffs = pd.Series(timestamps).diff().dropna()
        if len(diffs) > 0:
            expected_step = diffs.median()

    for i in range(n):
        if valid[i]:
            if not in_segment:
                seg_start = i
                in_segment = True
            else:
                # Check for timestamp discontinuity even if consecutive array indices are valid
                if expected_step is not None and timestamps is not None:
                    actual_step = timestamps[i] - timestamps[i - 1]
                    # If step exceeds 1.5x expected step, treat as gap
                    if actual_step > (expected_step * 1.5):
                        segments.append((seg_start, i - 1))
                        seg_start = i
        else:
            if in_segment:
                segments.append((seg_start, i - 1))
                in_segment = False

    if in_segment:
        segments.append((seg_start, n - 1))

    return segments


def compute_calendar_autocovariances(
    series: np.ndarray,
    max_lag: int,
    timestamps: Optional[pd.DatetimeIndex] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Compute sample autocovariance gamma(k) and number of valid pairs N_k
    for lags k = 0, ..., max_lag without compressing missing dates.

    Each pair (t, t+k) corresponds to observations separated by exactly k
    calendar steps. Missing observations are NEVER treated as adjacent.

    Parameters:
    -----------
    series : np.ndarray
        1D time series containing NaNs for missing observations.
    max_lag : int
        Maximum calendar lag to compute.
    timestamps : Optional[pd.DatetimeIndex]
        Optional calendar index for validation.

    Returns:
    --------
    gamma : np.ndarray of shape (max_lag + 1,)
        Sample autocovariances at each lag.
    n_pairs : np.ndarray of shape (max_lag + 1,)
        Number of valid pairs contributing to each lag.
    """
    arr = np.asarray(series, dtype=np.float64)
    n = len(arr)
    valid = np.isfinite(arr)
    n_valid = int(np.sum(valid))

    gamma = np.zeros(max_lag + 1, dtype=np.float64)
    n_pairs = np.zeros(max_lag + 1, dtype=np.int64)

    if n_valid < 2 or max_lag <= 0:
        return gamma, n_pairs

    # Mean computed exclusively over valid observations
    mean_val = float(np.mean(arr[valid]))
    x = np.where(valid, arr - mean_val, 0.0)
    m = valid.astype(np.float64)

    # Lag 0
    gamma[0] = float(np.sum(x ** 2) / n_valid)
    n_pairs[0] = n_valid

    # Lags 1 to max_lag
    for k in range(1, max_lag + 1):
        if k >= n:
            break
        # Pair indicator: both t and t+k must be valid
        pair_mask = m[:-k] * m[k:]
        count_k = int(np.sum(pair_mask))
        n_pairs[k] = count_k
        if count_k > 0:
            gamma[k] = float(np.sum(x[:-k] * x[k:]) / count_k)
        else:
            gamma[k] = 0.0

    return gamma, n_pairs


def select_politis_white_block_length(
    series: np.ndarray,
    max_lag: Optional[int] = None,
    timestamps: Optional[pd.DatetimeIndex] = None,
    min_observations: int = 10,
    min_pairs_per_lag: int = 5,
) -> int:
    """
    Automated block-length selection for Moving Block Bootstrap following
    Politis & White (2004) and Patton, Politis & White (2009).

    Missing-Data-Aware Implementation:
    - Never compresses missing dates to create false temporal adjacency.
    - Evaluates autocovariance strictly at true calendar lags.
    - Guarantees selected block length does not exceed maximum contiguous support.

    Parameters:
    -----------
    series : np.ndarray
        1D stationary residual or score time series. May contain NaNs.
    max_lag : Optional[int]
        Maximum lag to evaluate. Defaults to min(120, max(5, L_max // 4)).
    timestamps : Optional[pd.DatetimeIndex]
        Optional DatetimeIndex for the series.
    min_observations : int
        Minimum total valid observations required.
    min_pairs_per_lag : int
        Minimum number of valid observed pairs required to evaluate a lag.

    Returns:
    --------
    int
        Optimal block length b_opt >= 1.
    """
    arr = np.asarray(series, dtype=np.float64)
    segments = identify_contiguous_segments(arr, timestamps)

    if not segments:
        return 2

    n_valid = sum(end - start + 1 for start, end in segments)
    l_max = max(end - start + 1 for start, end in segments)

    if n_valid < min_observations:
        return 2

    if l_max < 2:
        return 1

    # Default max_lag: bounded by maximum contiguous segment length
    if max_lag is None:
        max_lag = min(120, max(5, l_max // 4))
    max_lag = min(max_lag, l_max - 1)

    if max_lag < 1:
        return min(2, l_max)

    # Compute genuine calendar autocovariances and pair counts
    gamma, n_pairs = compute_calendar_autocovariances(arr, max_lag, timestamps)

    if gamma[0] <= 1e-12:
        return 2

    # Find the maximum lag with sufficient pair support
    k_eval = max_lag
    for k in range(1, max_lag + 1):
        if n_pairs[k] < min_pairs_per_lag:
            k_eval = k - 1
            break

    if k_eval < 2:
        return max(2, min(l_max, int(round(n_valid ** (1.0 / 3.0)))))

    rho = gamma[:k_eval + 1] / gamma[0]

    # Find cutoff lag M where autocorrelation drops below significance threshold
    c_thresh = 2.0 * np.sqrt(max(np.log10(n_valid) / n_valid, 1e-6))
    M = k_eval
    for k in range(1, k_eval - 1):
        if abs(rho[k]) < c_thresh and abs(rho[k + 1]) < c_thresh:
            M = k
            break
    M = max(2, M)

    # ---------------------------------------------------------------------------
    # Estimate spectral quantities using flat-top trapezoidal window (Politis-White)
    #
    # Per Patton, Politis & White (2009), Econometric Reviews 28(4):372-375:
    #
    #   g0_hat = γ(0) + 2 * Σ_{k=1}^M λ(k/M) * γ(k)
    #            (spectral density of residuals at frequency zero)
    #
    #   G_hat  = 2 * Σ_{k=1}^M k * λ(k/M) * γ(k)
    #            (derivative of spectral density at zero; controls block-length sensitivity)
    #
    #   λ(k/M) = 1              if k ≤ M/2    (flat-top / Politis-Romano trapezoidal window)
    #           = 2(1 - k/M)    if k > M/2
    #
    #   D_CB   = (4/3) * g0_hat²              (variance constant for Circular Block Bootstrap)
    #
    #   b_opt  = (2 * G_hat² / D_CB)^(1/3) * N^(1/3)
    #          = (3 * G_hat² / (2 * g0_hat²))^(1/3) * N^(1/3)
    # ---------------------------------------------------------------------------
    g0_hat = float(gamma[0])  # spectral density at zero (starts with γ(0))
    G_hat = 0.0               # derivative of spectral density at zero

    for k in range(1, M + 1):
        if k <= M / 2:
            w_k = 1.0
        else:
            w_k = 2.0 * (1.0 - k / float(M))

        term = 2.0 * w_k * float(gamma[k])
        g0_hat += term
        G_hat += float(k) * term

    # Handle degenerate spectral estimates explicitly with scale-invariant guards
    if g0_hat <= 1e-12 or not np.isfinite(g0_hat):
        # Non-positive or non-finite spectral density estimate: return minimum block length
        return 2

    if not np.isfinite(G_hat):
        # Non-finite derivative: fallback to standard N^(1/3) rate heuristic
        b_opt_fallback = max(2, int(round(n_valid ** (1.0 / 3.0))))
        return min(b_opt_fallback, l_max)

    # PPW (2009) corrected formula for Circular Block Bootstrap
    # D_CB = (4/3) * g0_hat²
    # b_opt = (2 * G_hat² / D_CB)^(1/3) * N^(1/3) = (3 * G_hat² / (2 * g0_hat²))^(1/3) * N^(1/3)
    D_CB = (4.0 / 3.0) * (g0_hat ** 2)
    b_formula = ((2.0 * (G_hat ** 2)) / D_CB) ** (1.0 / 3.0) * (n_valid ** (1.0 / 3.0))

    if not np.isfinite(b_formula):
        b_opt = max(2, int(round(n_valid ** (1.0 / 3.0))))
    else:
        b_opt = int(round(b_formula))

    # Bound block length: at least 2, at most l_max (maximum contiguous segment length)
    b_opt = max(2, min(b_opt, l_max))
    return b_opt


def generate_circular_block_indices(
    n_obs: int,
    block_length: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Generate resampled indices of length n_obs using Circular Moving Block Bootstrap.
    Provided for backwards compatibility on complete data arrays.
    """
    if n_obs <= 0:
        return np.empty(0, dtype=np.int64)
    block_length = max(1, min(block_length, n_obs))
    n_blocks = int(math.ceil(n_obs / block_length))
    start_indices = rng.integers(0, n_obs, size=n_blocks)

    resampled_indices = np.empty(n_blocks * block_length, dtype=np.int64)
    for i, s_idx in enumerate(start_indices):
        block_range = (s_idx + np.arange(block_length)) % n_obs
        resampled_indices[i * block_length : (i + 1) * block_length] = block_range

    return resampled_indices[:n_obs]


def build_contiguous_mbb_block_pool(
    residuals: np.ndarray,
    segments: List[Tuple[int, int]],
    block_length: int,
) -> np.ndarray:
    """
    Construct the pool of valid, non-overlapping or overlapping contiguous blocks of length b.
    Blocks are drawn exclusively from contiguous segments of length >= b.
    NO block ever crosses a missing-data gap.

    Parameters:
    -----------
    residuals : np.ndarray
        1D residual array (finite on valid observations, NaN on missing).
    segments : List[Tuple[int, int]]
        List of (start, end) segment tuples.
    block_length : int
        Block length b >= 1.

    Returns:
    --------
    np.ndarray of shape (N_blocks, block_length)
        2D array of valid residual blocks.
    """
    valid_blocks: List[np.ndarray] = []

    for s_start, s_end in segments:
        seg_len = s_end - s_start + 1
        if seg_len >= block_length:
            seg_res = residuals[s_start : s_end + 1]
            n_sub_blocks = seg_len - block_length + 1
            for i in range(n_sub_blocks):
                block = seg_res[i : i + block_length]
                if np.all(np.isfinite(block)):
                    valid_blocks.append(block)

    if not valid_blocks:
        raise InsufficientSupportError(
            f"No contiguous segment has length >= block_length ({block_length}). "
            f"Cannot form valid blocks without crossing missing-data gaps."
        )

    return np.array(valid_blocks, dtype=np.float64)


def resample_mbb_residuals_by_segment(
    residuals: np.ndarray,
    segments: List[Tuple[int, int]],
    block_pool: np.ndarray,
    block_length: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Resample residuals segment-by-segment using the valid block pool.

    For each contiguous segment of length L_j, draws ceil(L_j / b) blocks
    from the valid block pool, concatenates them, and truncates to L_j.
    Missing observation positions remain strictly NaN.

    Parameters:
    -----------
    residuals : np.ndarray
        Original residual array (used for shape and missingness mask).
    segments : List[Tuple[int, int]]
        Contiguous segment tuples.
    block_pool : np.ndarray
        2D array of valid blocks (shape N_blocks x block_length).
    block_length : int
        Block length b.
    rng : np.random.Generator
        Deterministic random number generator.

    Returns:
    --------
    np.ndarray
        Resampled residual array with identical shape and missingness positions.
    """
    res_boot = np.full_like(residuals, np.nan, dtype=np.float64)
    n_blocks = len(block_pool)

    for s_start, s_end in segments:
        seg_len = s_end - s_start + 1
        k_blocks = int(math.ceil(seg_len / block_length))
        draw_indices = rng.integers(0, n_blocks, size=k_blocks)
        sampled_blocks = block_pool[draw_indices]  # shape (k_blocks, block_length)
        concatenated = sampled_blocks.reshape(-1)
        res_boot[s_start : s_end + 1] = concatenated[:seg_len]

    return res_boot


def run_moving_block_bootstrap(
    time_series: Union[np.ndarray, pd.Series],
    timestamps: pd.DatetimeIndex,
    n_replications: int = 500,
    block_length: Optional[int] = None,
    random_seed: int = 42,
    rep_id: str = "REP_0",
    min_observations: int = 30,
    model_specification: str = "model_a",
    evaluate_seasonal_diagnostic: bool = True,
    seasonal_diagnostic_alpha: float = 0.01,
    min_semiannual_amplitude: float = 0.05,
    max_autocorrelation_phi: float = 0.80,
    seasonal_diagnostic_method: str = "sieve_bootstrap",
    seasonal_diagnostic_bootstraps: int = 4999,
    seasonal_diagnostic_seed: int = 42,
) -> BootstrapResult:
    """
    Execute Moving Block Bootstrap for harmonic regression trend and amplitude uncertainty.

    Missing-Data-Aware Protocol:
    1. Identifies contiguous valid segments.
    2. Missing observation gaps are strictly preserved.
    3. Blocks are sampled exclusively from valid contiguous segments of length >= b.
    4. Blocks never cross missing-data gaps.
    5. No NaNs or fabricated values enter the resampled residuals.
    6. Effective sample size is strictly conserved across all replications.
    7. Evaluates seasonal misspecification diagnostic on base series and centers residuals.

    Parameters:
    -----------
    time_series : Union[np.ndarray, pd.Series]
        1D regional SST time series (may contain NaNs for missing dates).
    timestamps : pd.DatetimeIndex
        Observation timestamps.
    n_replications : int
        Number of bootstrap replications (default: 500).
    block_length : Optional[int]
        Block length in timestamps. If None, selected automatically via Politis-White.
    random_seed : int
        RNG seed for deterministic reproducibility.
    rep_id : str
        Representation identifier.
    min_observations : int
        Minimum valid observations required for fit.
    model_specification : str
        Harmonic model specification ('model_a' production default, or 'model_b' experimental).
    evaluate_seasonal_diagnostic : bool
        Whether to evaluate the seasonal model misspecification diagnostic on the base series.

    Returns:
    --------
    BootstrapResult
        Typed result containing bootstrap standard error, percentiles, and diagnostics.
    """
    if n_replications < 1:
        raise ValueError(
            f"n_replications must be >= 1, got {n_replications}. "
            "At least one bootstrap replication is required."
        )
    if min_observations < 4:
        raise ValueError(
            f"min_observations must be >= 4 for meaningful harmonic regression, got {min_observations}."
        )

    y = np.asarray(time_series, dtype=np.float64)
    N = len(y)

    if N != len(timestamps):
        raise ValueError(f"Length mismatch: time_series has {N} items, timestamps has {len(timestamps)}.")

    segments = identify_contiguous_segments(y, timestamps)
    n_valid = sum(end - start + 1 for start, end in segments) if segments else 0
    l_max = max((end - start + 1 for start, end in segments), default=0)

    logger.debug(
        "MBB starting: rep_id=%s, n_total=%d, n_valid=%d, n_replications=%d, "
        "block_length=%s, cadence=%s, model=%s",
        rep_id,
        N,
        n_valid,
        n_replications,
        block_length if block_length is not None else "auto",
        "inferred",
        model_specification,
    )

    if n_valid < min_observations:
        raise ValueError(
            f"Insufficient valid observations ({n_valid} < {min_observations}) for harmonic regression bootstrap."
        )

    # Imported lazily to avoid a package-init cycle:
    # regression.harmonic -> analysis.contracts -> analysis.__init__ -> analysis.bootstrap.
    from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression

    fitter = HarmonicRegression(
        min_observations=min_observations,
        model_specification=model_specification,
        evaluate_seasonal_diagnostic=evaluate_seasonal_diagnostic,
        diagnostic_alpha=seasonal_diagnostic_alpha,
        min_semiannual_amplitude=min_semiannual_amplitude,
        max_autocorrelation_phi=max_autocorrelation_phi,
        diagnostic_method=seasonal_diagnostic_method,
        diagnostic_bootstraps=seasonal_diagnostic_bootstraps,
        diagnostic_random_seed=seasonal_diagnostic_seed,
    )
    t_years = (timestamps - timestamps[0]).total_seconds() / (fitter.period_days * 86400.0)
    t_arr = t_years.to_numpy(dtype=np.float64)

    # Base fit to obtain residuals
    base_fit = fitter.fit_single_series(t_arr, y, origin=timestamps[0])
    if np.isnan(base_fit["trend"]) or np.isnan(base_fit["intercept"]):
        raise ValueError("Baseline harmonic regression fit failed. Cannot bootstrap invalid series.")

    # Extract seasonal diagnostic on base fit (authoritative p_value; never silently substitute)
    diag = base_fit.get("seasonal_diagnostic", {})
    diag_status = diag.get("status")
    diag_pval = diag.get("p_value") if diag.get("p_value") is not None else diag.get("hac_p_value")
    if diag_status and diag_status not in ("PASSED", "NOT_EVALUATED"):
        logger.warning(
            f"Moving Block Bootstrap [{rep_id}]: [{diag_status}] {diag.get('warning', '')}. "
            f"Residual resampling under Model A may exhibit standard error inflation or unsupported dependence."
        )

    X_full = fitter.construct_design_matrix(t_arr)
    if model_specification.lower() == "model_b":
        base_beta = np.array([
            base_fit["intercept"],
            base_fit["trend"],
            base_fit["cos_coef"],
            base_fit["sin_coef"],
            base_fit["semiannual_cos_coef"],
            base_fit["semiannual_sin_coef"],
        ])
    else:
        base_beta = np.array([
            base_fit["intercept"],
            base_fit["trend"],
            base_fit["cos_coef"],
            base_fit["sin_coef"],
        ])

    # Residuals on calendar grid (centered on observed valid support)
    residuals = np.full_like(y, np.nan)
    is_valid = np.isfinite(y)
    raw_resids = y[is_valid] - (X_full[is_valid] @ base_beta)
    residuals[is_valid] = raw_resids - np.mean(raw_resids)

    # 1. Select block length
    if block_length is None:
        block_length = select_politis_white_block_length(
            residuals,
            timestamps=timestamps,
            min_observations=min_observations,
        )
        block_method = f"Politis-White (2004) missing-data-aware: {block_length} timesteps"
    else:
        block_length = max(2, int(block_length))
        block_method = f"User-specified: {block_length} timesteps"

    # Enforce that block length does not exceed maximum contiguous support
    if block_length > l_max:
        raise InsufficientSupportError(
            f"Selected block length ({block_length}) exceeds maximum contiguous segment length ({l_max}). "
            f"Cannot form blocks without crossing missing-data gaps."
        )

    logger.info(
        "MBB parameters: rep_id=%s, B=%d, block_length=%d (%s), n_valid=%d, n_segments=%d",
        rep_id, n_replications, block_length, block_method, n_valid, len(segments),
    )

    n4 = n_valid // 4
    if block_length > n4:
        logger.warning(
            "MBB [%s]: block_length=%d exceeds N/4=%d (n_valid=%d). "
            "Bootstrap variance estimates may be unstable with long blocks relative to series length.",
            rep_id, block_length, n4, n_valid,
        )

    # 2. Build valid block pool
    block_pool = build_contiguous_mbb_block_pool(residuals, segments, block_length)

    # 3. Bootstrap Loop
    rng = np.random.default_rng(random_seed)
    _boot_start = time.monotonic()

    boot_trends: List[float] = []
    boot_amplitudes: List[float] = []
    failed_replicates = 0

    # Dedicated replicate fitter with diagnostic disabled for performance
    replicate_fitter = HarmonicRegression(
        min_observations=min_observations,
        model_specification=model_specification,
        evaluate_seasonal_diagnostic=False,
    )

    for rep_i in range(n_replications):
        # Resample residuals segment-by-segment
        res_boot = resample_mbb_residuals_by_segment(
            residuals=residuals,
            segments=segments,
            block_pool=block_pool,
            block_length=block_length,
            rng=rng,
        )

        # Construct bootstrap series: y*(t) = X(t) * beta + e*(t) on valid support
        y_boot = np.full_like(y, np.nan)
        y_boot[is_valid] = (X_full[is_valid] @ base_beta) + res_boot[is_valid]

        # Fit harmonic regression on bootstrap sample
        fit_b = replicate_fitter.fit_single_series(t_arr, y_boot, origin=timestamps[0])

        if np.isfinite(fit_b["trend"]) and np.isfinite(fit_b["amplitude"]):
            boot_trends.append(float(fit_b["trend"]))
            boot_amplitudes.append(float(fit_b["amplitude"]))
        else:
            failed_replicates += 1

    _boot_elapsed = time.monotonic() - _boot_start
    logger.debug(
        "bootstrap loop completed in %.3fs for B=%d replicates (%d succeeded, %d failed)",
        _boot_elapsed, n_replications, len(boot_trends), failed_replicates,
    )

    if len(boot_trends) < (n_replications * 0.50):
        raise RuntimeError(
            f"Excessive bootstrap failures: {failed_replicates}/{n_replications} replications failed."
        )

    trends_arr = np.array(boot_trends)
    amps_arr = np.array(boot_amplitudes)

    trend_mean = float(np.mean(trends_arr))
    trend_se = float(np.std(trends_arr, ddof=1))

    logger.info(
        "MBB complete: rep_id=%s, B=%d, block_length=%d, trend_mean=%.6f, trend_SE=%.6f, "
        "elapsed=%.3fs, failed=%d/%d",
        rep_id, n_replications, block_length, trend_mean, trend_se,
        _boot_elapsed, failed_replicates, n_replications,
    )

    # Percentile confidence intervals
    ci_90_lower = float(np.percentile(trends_arr, 5.0))
    ci_90_upper = float(np.percentile(trends_arr, 95.0))
    ci_95_lower = float(np.percentile(trends_arr, 2.5))
    ci_95_upper = float(np.percentile(trends_arr, 97.5))

    return BootstrapResult(
        rep_id=rep_id,
        n_replications=n_replications,
        block_length=block_length,
        block_selection_method=block_method,
        trend_boot_mean=trend_mean,
        trend_boot_se=trend_se,
        trend_ci_90_lower=ci_90_lower,
        trend_boot_ci_90_upper=ci_90_upper,
        trend_ci_95_lower=ci_95_lower,
        trend_boot_ci_95_upper=ci_95_upper,
        amplitude_boot_mean=float(np.mean(amps_arr)),
        amplitude_boot_se=float(np.std(amps_arr, ddof=1)),
        n_failed_replicates=failed_replicates,
        random_seed=random_seed,
        effective_sample_size=n_valid,
        n_contiguous_segments=len(segments),
        max_contiguous_segment_length=l_max,
        model_specification=model_specification,
        seasonal_diagnostic_status=diag_status,
        seasonal_diagnostic_p_value=diag_pval,
    )
