"""
Representation Stability Index (RSI) Engine.

Calculates the standardized Representation Stability Index (RSI) in [0.0, 1.0],
quantifying whether an oceanographic trend finding remains invariant across
alternative spatial and temporal representations.

Implements SDR-008 and DOC-SPEC-RSI:
- Non-overlapping, monotonic representation scores S_k.
- Dimensional sub-indices: RSI_temporal and RSI_spatial.
- Coverage adjustment: penalizes missing or failed representations.
- Reversal dominance: caps overall score at 0.30 if any directional reversal occurs.
"""

import logging
from typing import Dict, List, Optional
import numpy as np

from oceanx.oceanx_engine.analysis.contracts import (
    RSIResult,
    StabilityClassificationResult,
    StabilityStatus,
)

logger = logging.getLogger(__name__)

DEFAULT_PROT_THRESHOLD: float = 0.010  # °C/year
REVERSAL_MAX_CAP: float = 0.30


def compute_representation_score(
    stability_result: StabilityClassificationResult,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
) -> float:
    """
    Compute individual representation stability score S_k in [0.0, 1.0].

    Parameters:
    -----------
    stability_result : StabilityClassificationResult
        Classification result for a single representation comparison.
    prot_threshold : float
        Practical Regional Ocean Tolerance in °C/year.

    Returns:
    --------
    float
        Score S_k in [0.0, 1.0], or NaN if invalid.
    """
    status = stability_result.status
    if status == StabilityStatus.INVALID:
        return float("nan")

    delta = abs(float(stability_result.delta_trend))
    prot = abs(float(prot_threshold))
    r_k = delta / prot if prot > 0 else float("inf")

    # 1. DIRECTIONAL_REVERSAL: S_k = 0.0
    if status == StabilityStatus.DIRECTIONAL_REVERSAL or stability_result.is_directional_reversal:
        return 0.0

    # 2. STABLE: S_k in (0.60, 1.00] (r_k < 1.0 under TOST equivalence; approaches 0.60 as r_k -> 1-)
    if status == StabilityStatus.STABLE:
        score = 1.0 - 0.40 * min(r_k, 1.0)
        return float(np.clip(score, 0.60, 1.00))

    # 3. UNSTABLE: S_k in (0.00, 0.20] (r_k >= 1.0; S_k = 0.20 at r_k = 1.0, decaying toward 0)
    # Note on intentional discontinuity: The jump from lim_{r_k -> 1-} S_k = 0.60 to S_k(1.0) = 0.20
    # reflects the discrete hypothesis testing transition from confirmed equivalence to confirmed breach.
    if status == StabilityStatus.UNSTABLE:
        if r_k <= 0:
            return 0.20
        score = 0.20 / max(r_k, 1.0)
        return float(np.clip(score, 0.001, 0.20))

    # 4. INCONCLUSIVE: S_k in [0.20, 0.50]
    if status == StabilityStatus.INCONCLUSIVE:
        ci_90 = stability_result.paired_ci_90
        if ci_90 is not None and np.isfinite(ci_90[0]) and np.isfinite(ci_90[1]):
            w_90 = abs(float(ci_90[1]) - float(ci_90[0])) / 2.0
            ratio = prot / w_90 if w_90 > 0 else 0.40
            score = 0.50 * max(0.40, min(1.0, ratio))
        else:
            score = 0.35  # Midpoint default for missing/non-finite CI bounds
        return float(np.clip(score, 0.20, 0.50))

    return float("nan")


def categorize_rsi(rsi_score: float) -> str:
    """Map numeric RSI score in [0.0, 1.0] to qualitative category."""
    if not np.isfinite(rsi_score):
        return "Unavailable"
    if rsi_score >= 0.80:
        return "Robustly Stable"
    if rsi_score >= 0.60:
        return "Moderately Stable"
    if rsi_score >= 0.40:
        return "Representation-Sensitive"
    if rsi_score >= 0.20:
        return "Unstable"
    return "Severe Instability / Reversal"


def compute_rsi(
    stability_results: Dict[str, StabilityClassificationResult],
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    total_expected_reps: int = 4,
    dimension_by_rep: Optional[Dict[str, str]] = None,
) -> RSIResult:
    """
    Compute the Representation Stability Index (RSI) across representation comparisons.

    Parameters
    ----------
    stability_results:
        Mapping from representation ID to its stability classification.
    prot_threshold:
        Practical Regional Ocean Tolerance in °C/year.  Must be strictly positive.
    total_expected_reps:
        Expected number of alternative representations (denominator for coverage ratio).
    dimension_by_rep:
        Optional mapping from representation ID to dimension label for sub-index routing.

    Returns
    -------
    RSIResult
        Typed RSI result with scalar score, sub-indices, and interpretive annotation.

    Raises
    ------
    ValueError
        If ``prot_threshold`` is not strictly positive or is non-finite.
    ValueError
        If ``total_expected_reps`` is not a positive integer.
    """
    if not np.isfinite(prot_threshold) or prot_threshold <= 0.0:
        raise ValueError(
            f"prot_threshold must be a strictly positive finite float, got {prot_threshold!r}. "
            "The PROT margin defines the tolerance band used to score each representation."
        )
    if not isinstance(total_expected_reps, int) or total_expected_reps < 1:
        raise ValueError(
            f"total_expected_reps must be a positive integer, got {total_expected_reps!r}."
        )

    scores_by_rep: Dict[str, float] = {}
    valid_scores: List[float] = []
    temporal_scores: List[float] = []
    spatial_scores: List[float] = []
    sampling_scores: List[float] = []
    has_reversal = False

    for rep_id, res in stability_results.items():
        if res is None:
            continue
        s_k = compute_representation_score(res, prot_threshold=prot_threshold)
        if np.isfinite(s_k):
            scores_by_rep[rep_id] = float(s_k)
            valid_scores.append(float(s_k))

            dim = (dimension_by_rep or {}).get(rep_id)
            if dim == "temporal_resolution" or (dim is None and (rep_id in ("REP_1", "REP_2") or "temporal" in rep_id.lower())):
                temporal_scores.append(float(s_k))
            elif dim == "spatial_resolution" or (dim is None and (rep_id in ("REP_3", "REP_4") or "spatial" in rep_id.lower())):
                spatial_scores.append(float(s_k))
            elif dim == "sampling_density" or (dim is None and "samp" in rep_id.lower()):
                sampling_scores.append(float(s_k))

            if res.status == StabilityStatus.DIRECTIONAL_REVERSAL or res.is_directional_reversal:
                has_reversal = True

    k_valid = len(valid_scores)
    coverage_ratio = min(1.0, float(k_valid / total_expected_reps)) if total_expected_reps > 0 else 0.0

    if k_valid == 0:
        return RSIResult(
            rsi_final=0.0,
            rsi_raw=0.0,
            rsi_temporal=None,
            rsi_spatial=None,
            rsi_sampling=None,
            coverage_ratio=0.0,
            valid_representations_count=0,
            has_directional_reversal=False,
            reversal_penalty_applied=False,
            scores_by_rep={},
            qualitative_category="Unavailable",
            interpretation="No valid alternative representation comparisons available for RSI evaluation.",
        )

    rsi_raw = float(np.mean(valid_scores))
    rsi_temporal = float(np.mean(temporal_scores)) if len(temporal_scores) > 0 else None
    rsi_spatial = float(np.mean(spatial_scores)) if len(spatial_scores) > 0 else None
    rsi_sampling = float(np.mean(sampling_scores)) if len(sampling_scores) > 0 else None

    # Diagnostic dimension-balanced RSI (equal weight per evaluated axis) for unequal-level designs
    dim_subindices = [x for x in (rsi_temporal, rsi_spatial, rsi_sampling) if x is not None]
    if dim_subindices:
        rsi_dim_eq_adj = float(np.mean(dim_subindices)) * coverage_ratio
        if has_reversal and rsi_dim_eq_adj > REVERSAL_MAX_CAP:
            rsi_dim_eq_adj = REVERSAL_MAX_CAP
        rsi_dimension_equal: Optional[float] = float(np.clip(rsi_dim_eq_adj, 0.0, 1.0))
    else:
        rsi_dimension_equal = None

    dimension_weights_in_rsi: Dict[str, float] = {}
    if len(temporal_scores) > 0:
        dimension_weights_in_rsi["temporal_resolution"] = float(len(temporal_scores) / k_valid)
    if len(spatial_scores) > 0:
        dimension_weights_in_rsi["spatial_resolution"] = float(len(spatial_scores) / k_valid)
    if len(sampling_scores) > 0:
        dimension_weights_in_rsi["sampling_density"] = float(len(sampling_scores) / k_valid)

    # Apply coverage discount
    rsi_adjusted = rsi_raw * coverage_ratio

    # Apply directional reversal cap
    reversal_penalty_applied = False
    if has_reversal and rsi_adjusted > REVERSAL_MAX_CAP:
        rsi_final = REVERSAL_MAX_CAP
        reversal_penalty_applied = True
    else:
        rsi_final = rsi_adjusted

    rsi_final = float(np.clip(rsi_final, 0.0, 1.0))
    qual_cat = categorize_rsi(rsi_final)

    # Build interpretation
    cov_str = f"Evaluated across {k_valid}/{total_expected_reps} representations ({coverage_ratio * 100:.0f}% coverage)."
    if has_reversal:
        rev_str = " CRITICAL: A directional sign reversal was detected, capping stability score at 0.30."
    elif coverage_ratio < 1.0:
        rev_str = f" Note: {total_expected_reps - k_valid} representation(s) failed or were missing, discounting stability."
    else:
        rev_str = ""

    samp_str = f" Sampling sub-index: {rsi_sampling:.3f}." if rsi_sampling is not None else ""
    interpretation = (
        f"RSI = {rsi_final:.3f} ({qual_cat}). {cov_str}{rev_str} "
        f"Temporal sub-index: {f'{rsi_temporal:.3f}' if rsi_temporal is not None else 'N/A'}; "
        f"Spatial sub-index: {f'{rsi_spatial:.3f}' if rsi_spatial is not None else 'N/A'}."
        f"{samp_str}"
    )

    logger.info(f"RSI Evaluated: final={rsi_final:.3f} (raw={rsi_raw:.3f}, cov={coverage_ratio:.2f}) -> {qual_cat}")

    return RSIResult(
        rsi_final=rsi_final,
        rsi_raw=rsi_raw,
        rsi_temporal=rsi_temporal,
        rsi_spatial=rsi_spatial,
        rsi_sampling=rsi_sampling,
        rsi_dimension_equal=rsi_dimension_equal,
        dimension_weights_in_rsi=dimension_weights_in_rsi,
        coverage_ratio=coverage_ratio,
        valid_representations_count=k_valid,
        has_directional_reversal=has_reversal,
        reversal_penalty_applied=reversal_penalty_applied,
        scores_by_rep=scores_by_rep,
        qualitative_category=qual_cat,
        interpretation=interpretation,
    )
