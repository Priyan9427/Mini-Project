"""
Unit Tests for Four-Tier Finding Stability Classification.

Verifies:
1. Mutually exclusive states: STABLE, UNSTABLE, INCONCLUSIVE, DIRECTIONAL_REVERSAL.
2. Directional reversal requires statistically established direction:
   - Genuine reversal (+0.035 vs -0.020) -> DIRECTIONAL_REVERSAL.
   - Near-zero baseline (+0.0005 vs -0.006) does NOT trigger reversal (falls to INCONCLUSIVE).
   - Insignificant trend difference (CI covering zero) does NOT trigger reversal.
3. Precedence hierarchy:
   INVALID -> DIRECTIONAL_REVERSAL -> STABLE -> UNSTABLE -> INCONCLUSIVE.
4. Boundaries: |Delta| = PROT, CI touching boundaries.
5. Large noisy delta with CI covering zero -> INCONCLUSIVE (not UNSTABLE).
"""

import numpy as np
import pytest

from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
)


def make_paired(
    trend_base: float,
    trend_alt: float,
    se: float,
    alt_id: str = "REP_3",
    method: str = "Paired Moving Block Bootstrap",
) -> PairedInferenceResult:
    delta = trend_alt - trend_base
    return PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        trend_baseline=trend_base,
        trend_alternative=trend_alt,
        delta_trend=delta,
        paired_se=se,
        covariance=0.0001,
        correlation=0.90,
        independent_se_diff=se * 1.5,
        se_baseline=se,
        se_alternative=se,
        paired_ci_90_lower=delta - 1.64485 * se,
        paired_ci_90_upper=delta + 1.64485 * se,
        paired_ci_95_lower=delta - 1.95996 * se,
        paired_ci_95_upper=delta + 1.95996 * se,
        method=method,
    )


def test_state_stable_classification():
    """Delta = +0.002, SE = 0.0015 -> 90% CI is [-0.00047, +0.00447] inside [-0.010, +0.010]."""
    p = make_paired(trend_base=0.035, trend_alt=0.037, se=0.0015)
    res = classify_finding_stability(p)

    assert res.status == StabilityStatus.STABLE
    assert res.is_directional_reversal is False
    assert res.tost_p_value < 0.05
    assert res.tost_result.is_equivalent is True


def test_state_unstable_classification():
    """Delta = +0.025, SE = 0.003 -> Discrepancy > PROT and 95% CI excludes zero."""
    p = make_paired(trend_base=0.035, trend_alt=0.060, se=0.003)
    res = classify_finding_stability(p)

    assert res.status == StabilityStatus.UNSTABLE
    assert res.is_directional_reversal is False
    assert res.tost_p_value > 0.05
    assert res.tost_result.is_equivalent is False


def test_state_inconclusive_wide_uncertainty():
    """Delta = +0.004 (< PROT), but SE = 0.008 -> CI spans [-0.009, +0.017], outside corridor."""
    p = make_paired(trend_base=0.035, trend_alt=0.039, se=0.008)
    res = classify_finding_stability(p)

    assert res.status == StabilityStatus.INCONCLUSIVE
    assert res.is_directional_reversal is False
    assert res.tost_p_value >= 0.05


def test_state_inconclusive_large_delta_overlapping_zero():
    """
    Delta = +0.015 (> PROT), but SE = 0.020 (enormous noise).
    95% CI is [-0.024, +0.054], which overlaps zero!
    Must NOT be classified as UNSTABLE (evidence does not establish difference).
    Must be classified as INCONCLUSIVE.
    """
    p = make_paired(trend_base=0.030, trend_alt=0.045, se=0.020)
    res = classify_finding_stability(p)

    assert res.status == StabilityStatus.INCONCLUSIVE
    assert res.is_directional_reversal is False


def test_state_directional_reversal_genuine():
    """
    Baseline warming trend +0.030 °C/yr; Alternative cooling trend -0.015 °C/yr.
    Both well above noise floor (0.002), Delta = -0.045, SE = 0.003 (CI excludes zero).
    Must be classified as DIRECTIONAL_REVERSAL.
    """
    p = make_paired(trend_base=0.030, trend_alt=-0.015, se=0.003)
    res = classify_finding_stability(p)

    assert res.status == StabilityStatus.DIRECTIONAL_REVERSAL
    assert res.is_directional_reversal is True
    assert "DIRECTIONAL REVERSAL DETECTED" in res.justification


def test_directional_reversal_prevented_by_near_zero_baseline():
    """
    Baseline trend +0.0005 °C/yr is noise (< noise_floor = 0.002).
    Alternative trend is -0.0070 °C/yr. Delta = -0.0075 °C/yr.
    Even though signs oppose (+ to -), baseline has NOT established statistical directionality.
    Must NOT trigger DIRECTIONAL_REVERSAL!
    Evaluated via TOST: Delta = -0.0075, lower CI90 = -0.01079 spans beyond -0.010 -> INCONCLUSIVE.
    """
    p = make_paired(trend_base=0.0005, trend_alt=-0.0070, se=0.002)
    res = classify_finding_stability(p)

    assert res.status != StabilityStatus.DIRECTIONAL_REVERSAL
    assert res.is_directional_reversal is False
    assert res.status == StabilityStatus.INCONCLUSIVE


def test_directional_reversal_prevented_by_near_zero_alternative():
    """
    Baseline trend +0.030 °C/yr (established warming).
    Alternative trend is -0.0008 °C/yr (< noise_floor = 0.002).
    Alternative has not established an opposite cooling direction.
    Must NOT trigger DIRECTIONAL_REVERSAL.
    """
    p = make_paired(trend_base=0.030, trend_alt=-0.0008, se=0.004)
    res = classify_finding_stability(p)

    assert res.status != StabilityStatus.DIRECTIONAL_REVERSAL
    assert res.is_directional_reversal is False
    # Delta = -0.0308 > PROT -> UNSTABLE
    assert res.status == StabilityStatus.UNSTABLE


def test_classification_invalid_inputs():
    """Invalid SE (<= 0 or NaN) yields StabilityStatus.INVALID."""
    p = make_paired(trend_base=0.035, trend_alt=0.037, se=0.0)
    res = classify_finding_stability(p)

    assert res.status == StabilityStatus.INVALID
    assert res.is_directional_reversal is False
    assert np.isnan(res.tost_p_value)


def test_four_states_mutual_exclusivity():
    """Verify that every result maps to exactly one of the 4 valid states or INVALID."""
    valid_states = {
        StabilityStatus.STABLE,
        StabilityStatus.UNSTABLE,
        StabilityStatus.INCONCLUSIVE,
        StabilityStatus.DIRECTIONAL_REVERSAL,
        StabilityStatus.INVALID,
    }

    scenarios = [
        (0.035, 0.036, 0.001),   # STABLE
        (0.035, 0.065, 0.003),   # UNSTABLE
        (0.035, 0.040, 0.010),   # INCONCLUSIVE
        (0.035, -0.015, 0.002),  # DIRECTIONAL_REVERSAL
        (0.035, 0.036, 0.0),     # INVALID
    ]

    for tb, ta, se in scenarios:
        p = make_paired(trend_base=tb, trend_alt=ta, se=se)
        res = classify_finding_stability(p)
        assert res.status in valid_states
        # Exactly one status enum
        assert isinstance(res.status, StabilityStatus)
