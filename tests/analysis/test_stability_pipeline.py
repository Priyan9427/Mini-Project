"""
End-to-End Scientific Pipeline Integration Tests.

Verifies the complete analytical chain:
Baseline -> Alternative Representations -> Paired Comparisons ->
TOST Equivalence -> Four-Tier Classification ->
Multidimensional Attribution -> RSI Index -> Master Experiment Result.
"""

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from oceanx.oceanx_engine.analysis.attribution import compute_multidimensional_attribution
from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
)


def generate_synthetic_series(n_days: int = 365, trend: float = 0.035, noise_std: float = 0.05, seed: int = 42):
    times = pd.date_range("2021-01-01", periods=n_days, freq="D")
    t = (times - times[0]).total_seconds() / (365.25 * 86400.0)
    rng = np.random.default_rng(seed)
    noise = rng.normal(0, noise_std, size=n_days)
    y = 28.0 + trend * t + 0.6 * np.cos(2 * np.pi * t) + noise
    return times, y


def test_complete_end_to_end_stability_workflow():
    """
    Executes a complete 4-alternative stability analysis:
    - REP_0: Baseline (+0.035 °C/yr)
    - REP_1: Weekly (+0.036 °C/yr) -> STABLE
    - REP_2: Monthly (+0.036 °C/yr) -> STABLE
    - REP_3: 0.50° (+0.0355 °C/yr) -> STABLE
    - REP_4: 1.00° (+0.0345 °C/yr) -> STABLE
    """
    times_base, y_base = generate_synthetic_series(n_days=730, trend=0.035, seed=1)

    # REP_1 (weekly cadence): resample to 7-day
    df_base = pd.DataFrame({"sst": y_base}, index=times_base)
    df_weekly = df_base.resample("7D").mean()
    times_weekly = df_weekly.index
    y_weekly = df_weekly["sst"].values

    # REP_2 (monthly cadence): resample to monthly
    df_monthly = df_base.resample("ME").mean()
    times_monthly = df_monthly.index
    y_monthly = df_monthly["sst"].values

    # REP_3 and REP_4 (physical spatial coarsening: shares base signal + minor spatial perturbation)
    t_base = (times_base - times_base[0]).total_seconds() / (365.25 * 86400.0)
    rng_spat = np.random.default_rng(42)
    y_rep3 = y_base + 0.0005 * t_base + rng_spat.normal(0, 0.005, size=len(y_base))
    y_rep4 = y_base - 0.0005 * t_base + rng_spat.normal(0, 0.008, size=len(y_base))
    times_rep3 = times_base
    times_rep4 = times_base

    # 1. Run comparisons against REP_0
    comparisons = {}

    # REP_1 (cross-cadence)
    p_rep1 = compute_paired_trend_inference(
        y_base, times_base, y_weekly, times_weekly,
        baseline_id="REP_0", alternative_id="REP_1",
        n_replications=100, random_seed=10, min_observations=20,
    )
    stab_rep1 = classify_finding_stability(p_rep1, prot_threshold=DEFAULT_PROT_THRESHOLD)
    comparisons["REP_1"] = stab_rep1
    assert stab_rep1.tost_result.se_method == "independent"  # Cross-cadence routing verified!

    # REP_2 (cross-cadence)
    p_rep2 = compute_paired_trend_inference(
        y_base, times_base, y_monthly, times_monthly,
        baseline_id="REP_0", alternative_id="REP_2",
        n_replications=100, random_seed=20, min_observations=10,
    )
    stab_rep2 = classify_finding_stability(p_rep2, prot_threshold=DEFAULT_PROT_THRESHOLD)
    comparisons["REP_2"] = stab_rep2
    assert stab_rep2.tost_result.se_method == "independent"

    # REP_3 (same cadence)
    p_rep3 = compute_paired_trend_inference(
        y_base, times_base, y_rep3, times_rep3,
        baseline_id="REP_0", alternative_id="REP_3",
        n_replications=100, random_seed=30,
    )
    stab_rep3 = classify_finding_stability(p_rep3, prot_threshold=DEFAULT_PROT_THRESHOLD)
    comparisons["REP_3"] = stab_rep3
    assert stab_rep3.tost_result.se_method == "paired"  # Same-cadence routing verified!

    # REP_4 (same cadence)
    p_rep4 = compute_paired_trend_inference(
        y_base, times_base, y_rep4, times_rep4,
        baseline_id="REP_0", alternative_id="REP_4",
        n_replications=100, random_seed=40,
    )
    stab_rep4 = classify_finding_stability(p_rep4, prot_threshold=DEFAULT_PROT_THRESHOLD)
    comparisons["REP_4"] = stab_rep4
    assert stab_rep4.tost_result.se_method == "paired"

    # 2. Check individual classifications: all small deltas -> STABLE
    for rep_id, stab in comparisons.items():
        assert stab.status == StabilityStatus.STABLE
        assert stab.tost_result.is_equivalent is True

    # 3. Multidimensional Attribution
    attr = compute_multidimensional_attribution(comparisons)
    assert attr.temporal_impact is not None
    assert attr.spatial_impact is not None
    assert attr.weight_temporal is not None
    assert attr.weight_spatial is not None
    assert pytest.approx(attr.weight_temporal + attr.weight_spatial, abs=1e-4) == 1.0

    # 4. Representation Stability Index
    rsi = compute_rsi(comparisons, total_expected_reps=4)
    assert rsi.coverage_ratio == 1.0
    assert rsi.valid_representations_count == 4
    assert rsi.rsi_final >= 0.80
    assert rsi.qualitative_category == "Robustly Stable"
    assert rsi.has_directional_reversal is False


def test_pipeline_partial_failure_preservation():
    """
    Verify that if 1 representation fails, successful representations are preserved,
    attribution calculates on valid ones, and RSI reflects the coverage penalty.
    """
    valid_comparisons = {
        "REP_1": StabilityClassificationResult(
            baseline_id="REP_0", alternative_id="REP_1", delta_trend=0.002,
            prot_threshold=0.010, status=StabilityStatus.STABLE,
            paired_ci_90=(-0.001, 0.005), paired_ci_95=(-0.002, 0.006),
            tost_p_value=0.01, is_directional_reversal=False, justification="Valid REP_1",
        ),
        "REP_3": StabilityClassificationResult(
            baseline_id="REP_0", alternative_id="REP_3", delta_trend=0.001,
            prot_threshold=0.010, status=StabilityStatus.STABLE,
            paired_ci_90=(-0.001, 0.003), paired_ci_95=(-0.002, 0.004),
            tost_p_value=0.005, is_directional_reversal=False, justification="Valid REP_3",
        ),
        # REP_2 and REP_4 are INVALID / failed
        "REP_2": StabilityClassificationResult(
            baseline_id="REP_0", alternative_id="REP_2", delta_trend=float("nan"),
            prot_threshold=0.010, status=StabilityStatus.INVALID,
            paired_ci_90=(float("nan"), float("nan")), paired_ci_95=(float("nan"), float("nan")),
            tost_p_value=float("nan"), is_directional_reversal=False, justification="Fit failed",
        ),
    }

    # Attribution operates on valid representations without crashing
    attr = compute_multidimensional_attribution(valid_comparisons)
    assert attr.temporal_impact == pytest.approx(0.002)
    assert attr.spatial_impact == pytest.approx(0.001)

    # RSI applies coverage penalty (2 / 4 = 50%)
    rsi = compute_rsi(valid_comparisons, total_expected_reps=4)
    assert rsi.coverage_ratio == 0.50
    assert rsi.valid_representations_count == 2
    assert rsi.rsi_final == pytest.approx(rsi.rsi_raw * 0.50, abs=1e-4)
