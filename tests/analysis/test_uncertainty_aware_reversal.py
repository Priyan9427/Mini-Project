"""O5 regression tests — uncertainty-aware directional reversal.

A confirmed directional reversal requires opposing trend signs AND both
per-estimate trends to be statistically distinguishable from zero under the
declared 1.96 * SE (95% two-sided normal) convention, in addition to the
existing practical-delta and 95% CI exclusion rules.

Missing, non-finite, or non-positive per-estimate uncertainty must never
silently confirm a reversal.
"""

from __future__ import annotations

from typing import Optional

import pytest

from oceanx.oceanx_engine.analysis.contracts import PairedInferenceResult, StabilityStatus
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
)


def _paired(
    *,
    trend_base: float,
    trend_alt: float,
    paired_se: float,
    se_base: Optional[float],
    se_alt: Optional[float],
) -> PairedInferenceResult:
    delta = trend_alt - trend_base
    return PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_O5",
        trend_baseline=trend_base,
        trend_alternative=trend_alt,
        delta_trend=delta,
        paired_se=paired_se,
        covariance=0.0,
        correlation=0.0,
        independent_se_diff=paired_se,
        se_baseline=se_base,
        se_alternative=se_alt,
        paired_ci_90_lower=delta - 1.6448536269514722 * paired_se,
        paired_ci_90_upper=delta + 1.6448536269514722 * paired_se,
        paired_ci_95_lower=delta - 1.959963984540054 * paired_se,
        paired_ci_95_upper=delta + 1.959963984540054 * paired_se,
        method="Paired Moving Block Bootstrap",
    )


def _classify(**kwargs) -> object:
    return classify_finding_stability(_paired(**kwargs), prot_threshold=DEFAULT_PROT_THRESHOLD)


def test_significant_positive_to_significant_negative_is_reversal():
    res = _classify(trend_base=0.030, trend_alt=-0.020, paired_se=0.005, se_base=0.003, se_alt=0.003)
    assert res.status == StabilityStatus.DIRECTIONAL_REVERSAL
    assert res.is_directional_reversal is True


def test_significant_negative_to_significant_positive_is_reversal():
    res = _classify(trend_base=-0.030, trend_alt=0.020, paired_se=0.005, se_base=0.003, se_alt=0.003)
    assert res.status == StabilityStatus.DIRECTIONAL_REVERSAL
    assert res.is_directional_reversal is True


def test_opposite_signs_with_insignificant_baseline_is_not_reversal():
    # |0.004| < 1.96 * 0.004 = 0.00784, so the baseline direction is not established.
    res = _classify(trend_base=0.004, trend_alt=-0.030, paired_se=0.006, se_base=0.004, se_alt=0.003)
    assert res.is_directional_reversal is False
    assert res.status != StabilityStatus.DIRECTIONAL_REVERSAL
    # The significant divergence is still reported, but not as a direction flip.
    assert res.status == StabilityStatus.UNSTABLE


def test_opposite_signs_with_insignificant_alternative_is_not_reversal():
    # |0.003| < 1.96 * 0.005 = 0.0098, so the alternative direction is not established.
    res = _classify(trend_base=0.030, trend_alt=-0.003, paired_se=0.006, se_base=0.003, se_alt=0.005)
    assert res.is_directional_reversal is False
    assert res.status != StabilityStatus.DIRECTIONAL_REVERSAL
    assert res.status == StabilityStatus.UNSTABLE


def test_both_estimates_insignificant_is_not_reversal():
    res = _classify(trend_base=0.004, trend_alt=-0.003, paired_se=0.004, se_base=0.004, se_alt=0.004)
    assert res.is_directional_reversal is False
    assert res.status != StabilityStatus.DIRECTIONAL_REVERSAL


def test_missing_baseline_se_never_confirms_reversal():
    res = _classify(trend_base=0.030, trend_alt=-0.020, paired_se=0.005, se_base=None, se_alt=0.003)
    assert res.is_directional_reversal is False
    assert res.status != StabilityStatus.DIRECTIONAL_REVERSAL
    # The large, statistically significant divergence remains visible as UNSTABLE.
    assert res.status == StabilityStatus.UNSTABLE


def test_missing_alternative_se_never_confirms_reversal():
    res = _classify(trend_base=0.030, trend_alt=-0.020, paired_se=0.005, se_base=0.003, se_alt=None)
    assert res.is_directional_reversal is False
    assert res.status != StabilityStatus.DIRECTIONAL_REVERSAL
    assert res.status == StabilityStatus.UNSTABLE


@pytest.mark.parametrize("bad_se", [0.0, -0.001, float("nan"), float("inf")])
def test_invalid_per_estimate_se_never_confirms_reversal(bad_se: float):
    res = _classify(trend_base=0.030, trend_alt=-0.020, paired_se=0.005, se_base=bad_se, se_alt=0.003)
    assert res.is_directional_reversal is False
    assert res.status != StabilityStatus.DIRECTIONAL_REVERSAL


def test_missing_se_with_non_significant_delta_stays_inconclusive():
    # Opposing signs but a CI that spans zero: not a reversal and not instability.
    res = _classify(trend_base=0.010, trend_alt=-0.002, paired_se=0.020, se_base=None, se_alt=0.004)
    assert res.is_directional_reversal is False
    assert res.status == StabilityStatus.INCONCLUSIVE


def test_valid_non_reversal_cases_unchanged():
    unstable = _classify(
        trend_base=0.030,
        trend_alt=0.055,
        paired_se=0.004,
        se_base=0.003,
        se_alt=0.003,
    )
    assert unstable.status == StabilityStatus.UNSTABLE
    assert unstable.is_directional_reversal is False

    stable = _classify(
        trend_base=0.030,
        trend_alt=0.032,
        paired_se=0.002,
        se_base=0.003,
        se_alt=0.003,
    )
    assert stable.status == StabilityStatus.STABLE
    assert stable.is_directional_reversal is False
