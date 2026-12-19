"""
Paired statistical inference and covariance preservation engine.

Accounts for the statistical dependence of multiple representations derived
from the identical underlying oceanographic observations:
    Var(beta_A - beta_B) = Var(beta_A) + Var(beta_B) - 2 * Cov(beta_A, beta_B)

Implements Synchronized Paired Moving Block Bootstrap (PMBB) to synchronously
resample temporal disturbances across baseline and alternative representations,
strictly preserving:
1. True calendar timestamps and common temporal support.
2. Contiguous valid segments without crossing missing-data gaps.
3. Contemporaneous cross-correlation between baseline and alternative.
4. Unequal missingness tracking and effective paired sample size reporting.
"""

import logging
import math
from typing import List, Optional, Tuple
import numpy as np
import pandas as pd
from scipy import stats

from oceanx.oceanx_engine.analysis.bootstrap import (
    InsufficientSupportError,
    build_contiguous_mbb_block_pool,
    identify_contiguous_segments,
    select_politis_white_block_length,
)
from oceanx.oceanx_engine.analysis.contracts import PairedInferenceResult


logger = logging.getLogger(__name__)


def find_common_temporal_support(
    series_A: np.ndarray,
    timestamps_A: pd.DatetimeIndex,
    series_B: np.ndarray,
    timestamps_B: pd.DatetimeIndex,
) -> Tuple[np.ndarray, np.ndarray, pd.DatetimeIndex]:
    """
    Identify common timestamps and mutual valid observations between two series.

    Parameters:
    -----------
    series_A : np.ndarray
        Baseline observation array.
    timestamps_A : pd.DatetimeIndex
        Baseline timestamps.
    series_B : np.ndarray
        Alternative observation array.
    timestamps_B : pd.DatetimeIndex
        Alternative timestamps.

    Returns:
    --------
    y_A_common : np.ndarray
        Baseline values on common timestamps.
    y_B_common : np.ndarray
        Alternative values on common timestamps.
    common_timestamps : pd.DatetimeIndex
        Intersection of timestamps where both series have valid observations.
    """
    df_A = pd.DataFrame({"y_A": np.asarray(series_A, dtype=np.float64)}, index=timestamps_A)
    df_B = pd.DataFrame({"y_B": np.asarray(series_B, dtype=np.float64)}, index=timestamps_B)

    # Inner join on timestamps
    df_merged = df_A.join(df_B, how="inner")
    if len(df_merged) == 0:
        raise ValueError("No overlapping timestamps found between baseline and alternative series.")

    # Mutual valid support: both y_A and y_B must be finite
    valid_mask = np.isfinite(df_merged["y_A"].values) & np.isfinite(df_merged["y_B"].values)
    df_valid = df_merged[valid_mask]

    return (
        df_valid["y_A"].to_numpy(dtype=np.float64),
        df_valid["y_B"].to_numpy(dtype=np.float64),
        df_valid.index,
    )


def compute_paired_trend_inference(
    series_baseline: np.ndarray,
    timestamps_baseline: pd.DatetimeIndex,
    series_alternative: np.ndarray,
    timestamps_alternative: pd.DatetimeIndex,
    baseline_id: str = "REP_0",
    alternative_id: str = "REP_X",
    n_replications: int = 500,
    block_length: Optional[int] = None,
    random_seed: int = 42,
    min_observations: int = 30,
    model_specification: str = "model_a",
) -> PairedInferenceResult:
    """
    Perform Synchronized Paired Moving Block Bootstrap inference between baseline
    and alternative representations.

    Parameters:
    -----------
    series_baseline : np.ndarray
        1D regional SST series for baseline representation.
    timestamps_baseline : pd.DatetimeIndex
        Timestamps for baseline.
    series_alternative : np.ndarray
        1D regional SST series for alternative representation.
    timestamps_alternative : pd.DatetimeIndex
        Timestamps for alternative.
    baseline_id : str
        Baseline representation ID (default: 'REP_0').
    alternative_id : str
        Alternative representation ID.
    n_replications : int
        Number of bootstrap replications (default: 500).
    block_length : Optional[int]
        Block length in timestamps. If None, selected via Politis-White on baseline residuals.
    random_seed : int
        RNG seed for deterministic reproducibility.
    min_observations : int
        Minimum observations required for valid fit.
    model_specification : str
        'model_a' (annual cycle, default) or 'model_b' (annual and semiannual cycles). Both series
        are always fitted with the same model.

    Returns:
    --------
    PairedInferenceResult
        Typed result containing paired SE, covariance, correlation, and confidence intervals.
    """
    y_A_raw = np.asarray(series_baseline, dtype=np.float64)
    y_B_raw = np.asarray(series_alternative, dtype=np.float64)

    if len(y_A_raw) == 0 or len(y_B_raw) == 0:
        raise ValueError("Baseline and alternative series must be non-empty for paired inference.")
    if len(timestamps_baseline) != len(y_A_raw) or len(timestamps_alternative) != len(y_B_raw):
        raise ValueError("Series values and timestamps must have matching lengths.")
    if (
        not timestamps_baseline.is_monotonic_increasing
        or not timestamps_baseline.is_unique
        or not timestamps_alternative.is_monotonic_increasing
        or not timestamps_alternative.is_unique
    ):
        raise ValueError("Baseline and alternative timestamps must be strictly increasing and unique.")

    # Check for same vs multi-scale temporal resolution
    is_same_cadence = (
        len(timestamps_baseline) == len(timestamps_alternative)
        and timestamps_baseline.equals(timestamps_alternative)
    )

    # Imported lazily to avoid a package-init cycle:
    # regression.harmonic -> analysis.contracts -> analysis.__init__ -> analysis.paired.
    from oceanx.oceanx_engine.regression.harmonic import HarmonicRegression

    fitter_A = HarmonicRegression(
        min_observations=min_observations,
        model_specification=model_specification,
        evaluate_seasonal_diagnostic=False,
    )
    fitter_B = HarmonicRegression(
        min_observations=min_observations,
        model_specification=model_specification,
        evaluate_seasonal_diagnostic=False,
    )

    if is_same_cadence:
        # Same temporal cadence (e.g. Daily Baseline vs Daily Coarsened REP_3 / REP_4)
        valid_A = np.isfinite(y_A_raw)
        valid_B = np.isfinite(y_B_raw)
        common_mask = valid_A & valid_B
        n_common = int(np.sum(common_mask))

        if n_common < min_observations:
            raise ValueError(
                f"Insufficient common paired observations ({n_common} < {min_observations}) "
                f"between {baseline_id} and {alternative_id}."
            )

        # Base fits on common support
        origin = timestamps_baseline[0]
        common_times = timestamps_baseline[common_mask]
        t_common = ((common_times - origin).total_seconds() /
                    (fitter_A.period_days * 86400.0)).to_numpy(dtype=np.float64)

        fit_A = fitter_A.fit_single_series(t_common, y_A_raw[common_mask], origin=origin)
        fit_B = fitter_B.fit_single_series(t_common, y_B_raw[common_mask], origin=origin)

        if np.isnan(fit_A["trend"]) or np.isnan(fit_B["trend"]):
            raise ValueError("Cannot perform paired inference: baseline or alternative fit failed on common support.")

        trend_A = float(fit_A["trend"])
        trend_B = float(fit_B["trend"])
        delta_trend = trend_B - trend_A

        X_common = fitter_A.construct_design_matrix(t_common)
        beta_A = fitter_A.coefficient_vector(fit_A)
        beta_B = fitter_B.coefficient_vector(fit_B)

        # Full calendar residuals
        res_A_cal = np.full_like(y_A_raw, np.nan)
        res_B_cal = np.full_like(y_B_raw, np.nan)
        res_A_cal[common_mask] = y_A_raw[common_mask] - (X_common @ beta_A)
        res_B_cal[common_mask] = y_B_raw[common_mask] - (X_common @ beta_B)

        # Contiguous segments on common support
        segments = identify_contiguous_segments(common_mask.astype(float), timestamps_baseline)
        l_max = max((e - s + 1 for s, e in segments), default=0)

        # Block length selection on baseline residuals
        if block_length is None:
            block_length_val = select_politis_white_block_length(
                res_A_cal,
                timestamps=timestamps_baseline,
                min_observations=min_observations,
            )
        else:
            block_length_val = max(2, int(block_length))

        block_length_val = min(block_length_val, l_max)
        if block_length_val < 2 and l_max >= 2:
            block_length_val = 2
        elif l_max < 2:
            raise InsufficientSupportError(
                f"Maximum contiguous paired segment length ({l_max}) is insufficient for block bootstrap."
            )

        # Build joint paired block pool
        joint_blocks_A: List[np.ndarray] = []
        joint_blocks_B: List[np.ndarray] = []

        for s_start, s_end in segments:
            seg_len = s_end - s_start + 1
            if seg_len >= block_length_val:
                for i in range(seg_len - block_length_val + 1):
                    b_a = res_A_cal[s_start + i : s_start + i + block_length_val]
                    b_b = res_B_cal[s_start + i : s_start + i + block_length_val]
                    if np.all(np.isfinite(b_a)) and np.all(np.isfinite(b_b)):
                        joint_blocks_A.append(b_a)
                        joint_blocks_B.append(b_b)

        if not joint_blocks_A:
            raise InsufficientSupportError(
                f"No contiguous paired segment of length >= {block_length_val} found."
            )

        pool_A = np.array(joint_blocks_A, dtype=np.float64)
        pool_B = np.array(joint_blocks_B, dtype=np.float64)
        n_blocks = len(pool_A)

        rng = np.random.default_rng(random_seed)
        boot_deltas: List[float] = []
        boot_trends_A: List[float] = []
        boot_trends_B: List[float] = []
        failed_reps = 0

        for _ in range(n_replications):
            # Synchronously sample blocks using IDENTICAL draw indices
            res_boot_A = np.full_like(y_A_raw, np.nan)
            res_boot_B = np.full_like(y_B_raw, np.nan)

            for s_start, s_end in segments:
                seg_len = s_end - s_start + 1
                k_blocks = int(math.ceil(seg_len / block_length_val))
                draw_indices = rng.integers(0, n_blocks, size=k_blocks)

                sampled_A = pool_A[draw_indices].reshape(-1)[:seg_len]
                sampled_B = pool_B[draw_indices].reshape(-1)[:seg_len]

                res_boot_A[s_start : s_end + 1] = sampled_A
                res_boot_B[s_start : s_end + 1] = sampled_B

            y_A_star = (X_common @ beta_A) + res_boot_A[common_mask]
            y_B_star = (X_common @ beta_B) + res_boot_B[common_mask]

            fit_A_star = fitter_A.fit_single_series(t_common, y_A_star, origin=origin)
            fit_B_star = fitter_B.fit_single_series(t_common, y_B_star, origin=origin)

            if np.isfinite(fit_A_star["trend"]) and np.isfinite(fit_B_star["trend"]):
                bt_A = float(fit_A_star["trend"])
                bt_B = float(fit_B_star["trend"])
                boot_trends_A.append(bt_A)
                boot_trends_B.append(bt_B)
                boot_deltas.append(bt_B - bt_A)
            else:
                failed_reps += 1

        n_effective_paired = n_common
        method_name = "Paired Moving Block Bootstrap (PMBB)"

    else:
        # Multi-scale temporal cadence (e.g. Daily Baseline vs Weekly REP_1 or Monthly REP_2)
        # Check valid observation counts in each representation
        valid_A = np.isfinite(y_A_raw)
        valid_B = np.isfinite(y_B_raw)
        n_valid_A = int(np.sum(valid_A))
        n_valid_B = int(np.sum(valid_B))

        if n_valid_A < min_observations or n_valid_B < min(10, min_observations):
            raise ValueError(
                f"Insufficient observations for paired inference: Baseline has {n_valid_A}, "
                f"Alternative has {n_valid_B} (requires >= {min_observations})."
            )

        # Baseline time coordinates and fits
        t_A_all = ((timestamps_baseline - timestamps_baseline[0]).total_seconds() /
                   (fitter_A.period_days * 86400.0)).to_numpy(dtype=np.float64)
        t_B_all = ((timestamps_alternative - timestamps_alternative[0]).total_seconds() /
                   (fitter_B.period_days * 86400.0)).to_numpy(dtype=np.float64)

        fit_A = fitter_A.fit_single_series(t_A_all[valid_A], y_A_raw[valid_A], origin=timestamps_baseline[0])
        # Use timestamps_baseline[0] as the common phase-reference epoch for both representations.
        # Using timestamps_alternative[0] would shift the harmonic intercept phase, making trend
        # estimates from baseline and alternative non-comparable on the same temporal axis.
        fit_B = fitter_B.fit_single_series(t_B_all[valid_B], y_B_raw[valid_B], origin=timestamps_baseline[0])

        if np.isnan(fit_A["trend"]) or np.isnan(fit_B["trend"]):
            raise ValueError("Baseline or alternative harmonic regression fit failed.")

        trend_A = float(fit_A["trend"])
        trend_B = float(fit_B["trend"])
        delta_trend = trend_B - trend_A

        X_A_full = fitter_A.construct_design_matrix(t_A_all)
        X_B_full = fitter_B.construct_design_matrix(t_B_all)

        beta_A = fitter_A.coefficient_vector(fit_A)
        beta_B = fitter_B.coefficient_vector(fit_B)

        res_A = np.full_like(y_A_raw, np.nan)
        res_B = np.full_like(y_B_raw, np.nan)
        res_A[valid_A] = y_A_raw[valid_A] - (X_A_full[valid_A] @ beta_A)
        res_B[valid_B] = y_B_raw[valid_B] - (X_B_full[valid_B] @ beta_B)

        # Block length selection on baseline
        if block_length is None:
            block_length_A = select_politis_white_block_length(
                res_A, timestamps=timestamps_baseline, min_observations=min_observations
            )
        else:
            block_length_A = max(2, int(block_length))

        # Build contiguous segment structures
        seg_A = identify_contiguous_segments(y_A_raw, timestamps_baseline)
        seg_B = identify_contiguous_segments(y_B_raw, timestamps_alternative)

        l_max_A = max((e - s + 1 for s, e in seg_A), default=0)
        l_max_B = max((e - s + 1 for s, e in seg_B), default=0)
        if l_max_A < 2 or l_max_B < 2:
            raise InsufficientSupportError(
                f"Contiguous segment lengths too short for multi-scale block bootstrap (A={l_max_A}, B={l_max_B})."
            )

        block_length_A = max(2, min(block_length_A, l_max_A))

        # D7 FIX: Block length for the alternative series depends on whether the cadence changed.
        #
        # When cadences DIFFER (daily→weekly/monthly), observation density drops so each block
        # must cover fewer observations to span the same calendar duration as the baseline block.
        # Scaling by n_B/n_A preserves calendar-duration equivalence.
        #
        # When cadences are THE SAME (temporal-window/season selection, same daily step), the
        # alternative has fewer observations only because it covers a shorter or restricted calendar
        # period.  Scaling would shrink the block length proportionally to observation count, cutting
        # it to roughly 1/3 for a JJAS selection (610/1826 ≈ 0.33).  That is too short to capture
        # the residual autocorrelation present in the alternative's daily series.  Instead, run
        # Politis-White independently on the alternative residuals, which respects the actual
        # within-season autocorrelation and the gaps between season blocks.
        #
        # Cadence detection: compare median inter-observation intervals.  A ratio outside [0.5, 2]
        # indicates a genuine cadence change (e.g. weekly ≈ 7×, monthly ≈ 30×).
        if len(timestamps_alternative) > 1 and len(timestamps_baseline) > 1:
            dt_A = float(np.median(
                np.diff(timestamps_baseline).astype("timedelta64[D]").astype(np.float64)
            ))
            dt_B = float(np.median(
                np.diff(timestamps_alternative).astype("timedelta64[D]").astype(np.float64)
            ))
            cadence_ratio = dt_B / dt_A if dt_A > 0.0 else 1.0
        else:
            cadence_ratio = 1.0

        if 0.5 <= cadence_ratio <= 2.0:
            # Same cadence: temporal-window or season selection.
            if block_length is None:
                block_length_B = max(2, min(l_max_B, select_politis_white_block_length(
                    res_B, timestamps=timestamps_alternative, min_observations=min_observations
                )))
            else:
                # Caller-specified block length: use it for the alternative too.
                block_length_B = max(2, min(l_max_B, block_length_A))
        else:
            # Different cadence (weekly/monthly aggregation): scale proportional to
            # observation count so each block spans the same calendar duration.
            block_length_B = max(2, min(l_max_B, int(round(block_length_A * (len(y_B_raw) / float(len(y_A_raw)))))))

        # Build pools
        pool_A = build_contiguous_mbb_block_pool(res_A, seg_A, block_length_A)
        pool_B = build_contiguous_mbb_block_pool(res_B, seg_B, block_length_B)

        n_blocks_A = len(pool_A)
        n_blocks_B = len(pool_B)

        rng = np.random.default_rng(random_seed)
        boot_deltas = []
        boot_trends_A = []
        boot_trends_B = []
        failed_reps = 0

        # Synchronize multi-scale blocks using common pseudo-time quantile fractions.
        #
        # STATISTICAL NOTE — APPROXIMATION & COVARIANCE ASSUMPTION:
        # This is a heuristic, not a rigorous paired bootstrap. When baseline and
        # alternative series have different temporal cadences (e.g. daily vs weekly),
        # there is no principled way to draw perfectly synchronized blocks because:
        #   (a) blocks at different cadences span different calendar durations;
        #   (b) missing data creates unequal seasonal coverage per block;
        #   (c) block pools of different sizes prevent exact pairing.
        #
        # The quantile-fraction mapping (q_draws) attempts relative temporal alignment
        # across independent block pools, but does NOT establish contemporaneous calendar
        # pairing, nor does it guarantee non-negative estimator covariance Cov(beta_A, beta_B) >= 0.
        # Consequently, `paired_se` from this multi-scale path is a heuristic approximation.
        # `independent_se_diff = sqrt(Var_A + Var_B)` is the authoritative uncertainty passed to
        # TOST, and is CONDITIONALLY CONSERVATIVE under the explicit assumption that
        # Cov(beta_A, beta_B) >= 0. In scenarios with negative covariance, independent standard error
        # would underestimate uncertainty and be anti-conservative. For a universally conservative bound
        # across all possible covariances, the worst-case upper bound is SE_upper = SE_A + SE_B (rho = -1).
        for _ in range(n_replications):
            # Draw common quantile seeds for block starts
            k_A = int(math.ceil(n_valid_A / block_length_A))
            q_draws = rng.uniform(0.0, 1.0, size=k_A)

            idx_A = np.floor(q_draws * n_blocks_A).astype(int) % n_blocks_A
            idx_B = np.floor(q_draws * n_blocks_B).astype(int) % n_blocks_B

            # Resample A
            sampled_A = pool_A[idx_A].reshape(-1)[:n_valid_A]
            res_boot_A = np.full_like(y_A_raw, np.nan)
            res_boot_A[valid_A] = sampled_A

            # Resample B
            k_B = int(math.ceil(n_valid_B / block_length_B))
            idx_B_expanded = np.resize(idx_B, k_B)
            sampled_B = pool_B[idx_B_expanded].reshape(-1)[:n_valid_B]
            res_boot_B = np.full_like(y_B_raw, np.nan)
            res_boot_B[valid_B] = sampled_B

            y_A_star = np.full_like(y_A_raw, np.nan)
            y_A_star[valid_A] = (X_A_full[valid_A] @ beta_A) + res_boot_A[valid_A]

            y_B_star = np.full_like(y_B_raw, np.nan)
            y_B_star[valid_B] = (X_B_full[valid_B] @ beta_B) + res_boot_B[valid_B]

            fit_A_star = fitter_A.fit_single_series(t_A_all, y_A_star, origin=timestamps_baseline[0])
            # Use same common epoch as the initial fit to keep phase reference consistent
            fit_B_star = fitter_B.fit_single_series(t_B_all, y_B_star, origin=timestamps_baseline[0])

            if np.isfinite(fit_A_star["trend"]) and np.isfinite(fit_B_star["trend"]):
                bt_A = float(fit_A_star["trend"])
                bt_B = float(fit_B_star["trend"])
                boot_trends_A.append(bt_A)
                boot_trends_B.append(bt_B)
                boot_deltas.append(bt_B - bt_A)
            else:
                failed_reps += 1

        n_effective_paired = min(n_valid_A, n_valid_B)
        method_name = "Multi-scale Cadence MBB (Quantile-Synchronized Approximation)"

    # Process bootstrap distribution
    if len(boot_deltas) < (n_replications * 0.50):
        raise RuntimeError(
            f"Excessive failures during paired bootstrap resampling: {failed_reps}/{n_replications} failed."
        )

    arr_A = np.array(boot_trends_A)
    arr_B = np.array(boot_trends_B)
    arr_delta = np.array(boot_deltas)

    var_A = float(np.var(arr_A, ddof=1)) if len(arr_A) > 1 else 0.0
    var_B = float(np.var(arr_B, ddof=1)) if len(arr_B) > 1 else 0.0

    if len(arr_A) > 1:
        cov_matrix = np.cov(arr_A, arr_B)
        cov_AB = float(cov_matrix[0, 1])
    else:
        cov_AB = 0.0

    std_A = float(np.std(arr_A, ddof=1)) if len(arr_A) > 1 else 0.0
    std_B = float(np.std(arr_B, ddof=1)) if len(arr_B) > 1 else 0.0

    corr_AB = float(cov_AB / (std_A * std_B)) if (std_A * std_B) > 1e-15 else (1.0 if np.allclose(arr_A, arr_B) else 0.0)
    paired_se = float(np.std(arr_delta, ddof=1)) if len(arr_delta) > 1 else 0.0
    independent_se = float(np.sqrt(var_A + var_B))
    se_upper = float(std_A + std_B)

    # Empirical percentile confidence intervals for difference Delta_beta
    paired_ci_90 = (float(np.percentile(arr_delta, 5.0)), float(np.percentile(arr_delta, 95.0)))
    paired_ci_95 = (float(np.percentile(arr_delta, 2.5)), float(np.percentile(arr_delta, 97.5)))

    logger.info(
        f"Paired inference ({baseline_id} vs {alternative_id}): Delta={delta_trend:+.4f} °C/yr, "
        f"Paired SE={paired_se:.5f} vs Indep SE={independent_se:.5f} (Corr={corr_AB:.3f}, N_paired={n_effective_paired})"
    )

    return PairedInferenceResult(
        baseline_id=baseline_id,
        alternative_id=alternative_id,
        trend_baseline=trend_A,
        trend_alternative=trend_B,
        delta_trend=delta_trend,
        paired_se=paired_se,
        covariance=cov_AB,
        correlation=corr_AB,
        independent_se_diff=independent_se,
        se_baseline=std_A,
        se_alternative=std_B,
        se_upper_bound=se_upper,
        paired_ci_90_lower=paired_ci_90[0],
        paired_ci_90_upper=paired_ci_90[1],
        paired_ci_95_lower=paired_ci_95[0],
        paired_ci_95_upper=paired_ci_95[1],
        method=method_name,
        effective_paired_sample_size=n_effective_paired,
        n_replications=n_replications,
        n_failed_replicates=failed_reps,
        random_seed=random_seed,
    )
