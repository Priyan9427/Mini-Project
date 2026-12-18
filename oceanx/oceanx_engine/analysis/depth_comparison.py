"""
Depth-Regime Comparison Engine for OceanX.

Compares two depth layers from the SAME in-situ source (e.g., ARGO float) at the
SAME location and overlapping time period.  Returns the standard
StabilityClassificationResult infrastructure, with a DataInsufficiencyGuard that
returns UNSUPPORTED_INSUFFICIENT_DATA when the available data is too short.

Scientific guard
----------------
The ratified estimand — harmonic regression + HAC + TOST — requires at least one
full annual cycle (365.25 days) of daily means to separate the linear trend from the
seasonal harmonic.  In-situ archives on disk (ARGO: 30 days, RAMA: 3 days as of
2026-12-18) cannot support this estimand.  The function documents the gap and returns
UNSUPPORTED_INSUFFICIENT_DATA rather than producing a meaningless result.

Comparison semantics
--------------------
Comparing two depth layers from the same instrument tests whether the temperature
trend at depth D1 differs from the trend at depth D2.  This is a DEPTH-SENSITIVITY
question, NOT a same-estimand stability question.  Depths are different physical
quantities.  Results must never be reported as same-estimand stability.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from oceanx.oceanx_engine.analysis.stability import DEFAULT_PROT_THRESHOLD
from oceanx.oceanx_engine.multisource.contract import MIN_ANNUAL_CYCLE_DAYS


MIN_DAILY_MEANS_REQUIRED: int = 30
"""Absolute floor for daily means per depth layer before attempting trend estimation."""

TREND_ESTIMAND_MIN_DAYS: float = MIN_ANNUAL_CYCLE_DAYS
"""Full annual-cycle requirement for HAC+TOST trend comparison."""


@dataclass
class DepthLayerSummary:
    """Daily-mean SST time series for a single depth layer."""
    source_id: str
    depth_bin_id: str
    depth_bin_label: str
    min_depth_m: float
    max_depth_m: float
    dates: List[date]
    daily_means: List[float]
    n_observations_per_day: List[int]
    span_days: float = field(init=False)

    def __post_init__(self) -> None:
        if len(self.dates) >= 2:
            self.span_days = (
                max(self.dates) - min(self.dates)
            ).days + 1.0
        else:
            self.span_days = float(len(self.dates))


@dataclass
class DepthComparisonResult:
    """
    Result of comparing two depth layers from the same in-situ source.

    Mirrors the information in StabilityClassificationResult but is typed
    specifically for depth-sensitivity comparisons.  The fields
    ``is_estimand_supported`` and ``unsupported_reason`` carry the data-
    sufficiency verdict before any statistics are computed.
    """
    source_id: str
    baseline_depth_bin: str
    alternative_depth_bin: str
    baseline_label: str
    alternative_label: str

    is_estimand_supported: bool
    unsupported_reason: Optional[str]

    baseline_n_days: int
    alternative_n_days: int
    baseline_span_days: float
    alternative_span_days: float
    overlap_days: int

    # Populated only when is_estimand_supported is True
    delta_trend: Optional[float] = None
    baseline_trend: Optional[float] = None
    alternative_trend: Optional[float] = None
    baseline_hac_se: Optional[float] = None
    alternative_hac_se: Optional[float] = None
    independent_se_diff: Optional[float] = None
    tost_p_value: Optional[float] = None
    ci_95_lower: Optional[float] = None
    ci_95_upper: Optional[float] = None
    stability_status: Optional[str] = None
    prot_threshold: float = DEFAULT_PROT_THRESHOLD

    # Always populated
    scientific_note: str = (
        "Depth-sensitivity comparison: different depths are different estimands. "
        "A result here does not establish same-estimand representation stability."
    )


def _compute_daily_means(
    timestamps: List[date],
    temperatures: List[float],
) -> Tuple[List[date], List[float], List[int]]:
    """Aggregate point observations to daily means."""
    from collections import defaultdict
    day_obs: Dict[date, List[float]] = defaultdict(list)
    for d, t in zip(timestamps, temperatures):
        if np.isfinite(t):
            day_obs[d].append(t)
    dates_sorted = sorted(day_obs.keys())
    means = [float(np.mean(day_obs[d])) for d in dates_sorted]
    counts = [len(day_obs[d]) for d in dates_sorted]
    return dates_sorted, means, counts


def assess_depth_comparison_feasibility(
    layer_a: DepthLayerSummary,
    layer_b: DepthLayerSummary,
) -> Tuple[bool, Optional[str]]:
    """
    Return (is_supported, reason) for the depth-comparison estimand.

    Parameters
    ----------
    layer_a, layer_b : DepthLayerSummary
        The two depth layer summaries to compare.

    Returns
    -------
    is_supported : bool
        True only if both layers have >= TREND_ESTIMAND_MIN_DAYS span.
    reason : Optional[str]
        Human-readable explanation if not supported.
    """
    if layer_a.source_id != layer_b.source_id:
        return False, (
            f"Cross-source depth comparison is not supported. "
            f"Layers must be from the same instrument/source "
            f"(got '{layer_a.source_id}' and '{layer_b.source_id}')."
        )

    if len(layer_a.daily_means) < MIN_DAILY_MEANS_REQUIRED:
        return False, (
            f"Depth layer '{layer_a.depth_bin_id}' has only {len(layer_a.daily_means)} "
            f"daily mean observations (minimum {MIN_DAILY_MEANS_REQUIRED} required for any analysis). "
            f"UNSUPPORTED_INSUFFICIENT_DATA."
        )

    if len(layer_b.daily_means) < MIN_DAILY_MEANS_REQUIRED:
        return False, (
            f"Depth layer '{layer_b.depth_bin_id}' has only {len(layer_b.daily_means)} "
            f"daily mean observations (minimum {MIN_DAILY_MEANS_REQUIRED} required for any analysis). "
            f"UNSUPPORTED_INSUFFICIENT_DATA."
        )

    if layer_a.span_days < TREND_ESTIMAND_MIN_DAYS:
        return False, (
            f"Depth layer '{layer_a.depth_bin_id}' spans only {layer_a.span_days:.1f} days "
            f"(minimum {TREND_ESTIMAND_MIN_DAYS:.1f} days required for annual-cycle-separable "
            f"trend estimation). UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE."
        )

    if layer_b.span_days < TREND_ESTIMAND_MIN_DAYS:
        return False, (
            f"Depth layer '{layer_b.depth_bin_id}' spans only {layer_b.span_days:.1f} days "
            f"(minimum {TREND_ESTIMAND_MIN_DAYS:.1f} days required for annual-cycle-separable "
            f"trend estimation). UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE."
        )

    return True, None


def compute_depth_comparison(
    layer_a: DepthLayerSummary,
    layer_b: DepthLayerSummary,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    model_specification: str = "model_a",
    n_bootstrap_replications: int = 500,
    random_seed: int = 42,
) -> DepthComparisonResult:
    """
    Compare temperature trends at two depth layers from the same in-situ source.

    When either layer has insufficient data, returns a result with
    ``is_estimand_supported=False`` and an informative ``unsupported_reason``.
    When sufficient data is available (>= 365.25 days), runs HAC trend estimation
    and TOST equivalence testing.

    Parameters
    ----------
    layer_a : DepthLayerSummary
        Baseline depth layer.
    layer_b : DepthLayerSummary
        Alternative depth layer.
    prot_threshold : float
        Practical-equivalence threshold (°C/yr).
    model_specification : str
        'model_a' (annual cycle) or 'model_b' (annual + semiannual).
    n_bootstrap_replications : int
        Bootstrap replications for paired uncertainty (used only when supported).
    random_seed : int
        RNG seed for reproducibility.

    Returns
    -------
    DepthComparisonResult
        Full result including feasibility verdict and, when supported, statistics.
    """
    dates_a = layer_a.dates
    dates_b = layer_b.dates

    overlap_set = set(dates_a) & set(dates_b)
    overlap_days = len(overlap_set)

    base_result = DepthComparisonResult(
        source_id=layer_a.source_id,
        baseline_depth_bin=layer_a.depth_bin_id,
        alternative_depth_bin=layer_b.depth_bin_id,
        baseline_label=layer_a.depth_bin_label,
        alternative_label=layer_b.depth_bin_label,
        baseline_n_days=len(layer_a.daily_means),
        alternative_n_days=len(layer_b.daily_means),
        baseline_span_days=layer_a.span_days,
        alternative_span_days=layer_b.span_days,
        overlap_days=overlap_days,
        prot_threshold=prot_threshold,
        is_estimand_supported=False,
        unsupported_reason=None,
    )

    is_supported, reason = assess_depth_comparison_feasibility(layer_a, layer_b)
    if not is_supported:
        base_result.is_estimand_supported = False
        base_result.unsupported_reason = reason
        return base_result

    # Both layers have sufficient data — run HAC trend estimation
    # Build timestamp series
    ts_a = pd.DatetimeIndex([pd.Timestamp(d) for d in layer_a.dates])
    ts_b = pd.DatetimeIndex([pd.Timestamp(d) for d in layer_b.dates])
    y_a = np.array(layer_a.daily_means, dtype=np.float64)
    y_b = np.array(layer_b.daily_means, dtype=np.float64)

    try:
        from oceanx.oceanx_engine.analysis.hac import fit_harmonic_regression_with_hac
        from oceanx.oceanx_engine.analysis.stability import classify_finding_stability
        from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference

        hac_a = fit_harmonic_regression_with_hac(
            y_a, timestamps=ts_a, model_specification=model_specification
        )
        hac_b = fit_harmonic_regression_with_hac(
            y_b, timestamps=ts_b, model_specification=model_specification
        )

        # Use paired inference to get a PairedInferenceResult for classify_finding_stability.
        # The two layers share identical timestamps (same daily series from same instrument),
        # so the same-cadence paired path applies.
        paired = compute_paired_trend_inference(
            y_a, ts_a, y_b, ts_b,
            baseline_id=layer_a.depth_bin_id,
            alternative_id=layer_b.depth_bin_id,
            n_replications=n_bootstrap_replications,
            random_seed=random_seed,
            model_specification=model_specification,
        )

        stab = classify_finding_stability(
            paired,
            prot_threshold=prot_threshold,
            changed_dimension="depth_regime",
        )

        se_diff = float(paired.independent_se_diff)
        delta = float(paired.delta_trend)

        base_result.is_estimand_supported = True
        base_result.unsupported_reason = None
        base_result.delta_trend = delta
        base_result.baseline_trend = float(hac_a.trend)
        base_result.alternative_trend = float(hac_b.trend)
        base_result.baseline_hac_se = float(hac_a.hac_se)
        base_result.alternative_hac_se = float(hac_b.hac_se)
        base_result.independent_se_diff = se_diff
        base_result.tost_p_value = float(stab.tost_p_value) if stab.tost_p_value is not None else None
        base_result.ci_95_lower = float(stab.paired_ci_95[0]) if stab.paired_ci_95 else None
        base_result.ci_95_upper = float(stab.paired_ci_95[1]) if stab.paired_ci_95 else None
        base_result.stability_status = stab.status.value

    except Exception as exc:
        base_result.is_estimand_supported = False
        base_result.unsupported_reason = f"Computation failed: {exc!r}"

    return base_result
