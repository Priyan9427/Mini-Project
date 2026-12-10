"""
Unit tests for TOST practical equivalence testing, finding stability classification,
and single-factor discrepancy attribution.

Verifies:
1. Classification into STABLE when 90% paired CI is within [-PROT, +PROT].
2. Classification into UNSTABLE when |Delta| >= PROT and CI excludes zero.
3. Classification into INCONCLUSIVE when confidence bounds exceed PROT.
4. Qualitative directional sign reversal detection.
5. Single-factor attribution isolating temporal vs spatial scale.
"""

import numpy as np
import pytest

from oceanx.oceanx_engine.analysis.attribution import attribute_representation_effect
from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
)


def create_mock_paired_result(
    delta: float,
    ci_90: tuple[float, float],
    ci_95: tuple[float, float],
    se: float = 0.002,
    trend_base: float = 0.04,
    alt_id: str = "REP_1",
) -> PairedInferenceResult:
    return PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        trend_baseline=trend_base,
        trend_alternative=trend_base + delta,
        delta_trend=delta,
        paired_se=se,
        covariance=0.0001,
        correlation=0.90,
        independent_se_diff=se * 1.5,
        se_baseline=se,
        se_alternative=se,
        paired_ci_90_lower=ci_90[0],
        paired_ci_90_upper=ci_90[1],
        paired_ci_95_lower=ci_95[0],
        paired_ci_95_upper=ci_95[1],
        method="Paired Moving Block Bootstrap",
    )


def test_stability_stable_classification():
    """
    Delta = +0.002 °C/yr, 90% CI = [-0.001, +0.005] is strictly within [-0.010, +0.010].
    Must be classified as STABLE.
    """
    paired = create_mock_paired_result(
        delta=0.002,
        ci_90=(-0.001, 0.005),
        ci_95=(-0.002, 0.006),
        se=0.002,
    )
    res = classify_finding_stability(paired, prot_threshold=DEFAULT_PROT_THRESHOLD)

    assert res.status == StabilityStatus.STABLE
    assert res.tost_p_value < 0.05
    assert res.is_directional_reversal is False


def test_stability_unstable_classification():
    """
    Delta = +0.025 °C/yr (> PROT = 0.010), 95% CI = [+0.019, +0.031] excludes zero.
    Must be classified as UNSTABLE.
    """
    paired = create_mock_paired_result(
        delta=0.025,
        ci_90=(0.020, 0.030),
        ci_95=(0.019, 0.031),
        se=0.003,
    )
    res = classify_finding_stability(paired, prot_threshold=DEFAULT_PROT_THRESHOLD)

    assert res.status == StabilityStatus.UNSTABLE
    assert res.is_directional_reversal is False


def test_stability_inconclusive_classification():
    """
    Delta = +0.005 °C/yr (< PROT), but 90% CI = [-0.005, +0.015] extends beyond +0.010.
    Uncertainty is too wide to establish equivalence.
    Must be classified as INCONCLUSIVE.
    """
    paired = create_mock_paired_result(
        delta=0.005,
        ci_90=(-0.005, 0.015),
        ci_95=(-0.008, 0.018),
        se=0.006,
    )
    res = classify_finding_stability(paired, prot_threshold=DEFAULT_PROT_THRESHOLD)

    assert res.status == StabilityStatus.INCONCLUSIVE


def test_directional_reversal_detection():
    """
    Baseline trend is +0.020 °C/yr (warming); alternative is -0.015 °C/yr (cooling).
    Must flag is_directional_reversal = True.
    """
    paired = create_mock_paired_result(
        delta=-0.035,
        ci_90=(-0.040, -0.030),
        ci_95=(-0.042, -0.028),
        se=0.003,
        trend_base=0.020,  # alt will be 0.020 - 0.035 = -0.015
    )
    res = classify_finding_stability(paired, prot_threshold=DEFAULT_PROT_THRESHOLD)

    assert res.status == StabilityStatus.DIRECTIONAL_REVERSAL
    assert res.is_directional_reversal is True


def test_single_factor_attribution():
    """
    Verify attribution:
    - REP_1 / REP_2 attributed to temporal_resolution
    - REP_3 / REP_4 attributed to spatial_resolution
    """
    paired_rep1 = create_mock_paired_result(0.002, (-0.001, 0.005), (-0.002, 0.006), alt_id="REP_1")
    stab_rep1 = classify_finding_stability(paired_rep1)
    attr_rep1 = attribute_representation_effect(stab_rep1)

    assert attr_rep1.dimension == "temporal_resolution"
    assert "temporal_resolution" in attr_rep1.attribution_statement

    paired_rep3 = create_mock_paired_result(0.020, (0.015, 0.025), (0.014, 0.026), alt_id="REP_3")
    stab_rep3 = classify_finding_stability(paired_rep3)
    attr_rep3 = attribute_representation_effect(stab_rep3)

    assert attr_rep3.dimension == "spatial_resolution"
    assert "SPATIAL_RESOLUTION" in attr_rep3.attribution_statement
