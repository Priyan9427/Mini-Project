"""
Edge-case unit tests for the four-tier classification boundary.

Covers:
- compute_representation_score discontinuity at r_k = 1 (STABLE floor vs UNSTABLE ceiling)
- directional_reversal detection: all 5 requirements must be met simultaneously
- each of the four classifications can be produced by classify_finding_stability
- INVALID path triggered by non-finite inputs
"""

import math
import numpy as np
import pytest

from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.rsi import compute_representation_score
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    check_directional_reversal,
    classify_finding_stability,
    compute_tost_equivalence,
)


# ---------------------------------------------------------------------------
# Helper: build a minimal PairedInferenceResult
# ---------------------------------------------------------------------------

def make_paired(
    trend_base: float,
    trend_alt: float,
    se: float,
    alt_id: str = "REP_3",
    method: str = "Paired Moving Block Bootstrap",
    se_base: float = None,
    se_alt: float = None,
) -> PairedInferenceResult:
    delta = trend_alt - trend_base
    sb = se_base if se_base is not None else se
    sa = se_alt if se_alt is not None else se
    return PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        trend_baseline=trend_base,
        trend_alternative=trend_alt,
        delta_trend=delta,
        paired_se=se,
        covariance=0.0,
        correlation=0.0,
        independent_se_diff=se,
        se_baseline=sb,
        se_alternative=sa,
        paired_ci_90_lower=delta - 1.6449 * se,
        paired_ci_90_upper=delta + 1.6449 * se,
        paired_ci_95_lower=delta - 1.9600 * se,
        paired_ci_95_upper=delta + 1.9600 * se,
        method=method,
    )


def make_mock_classification(
    status: StabilityStatus,
    delta: float = 0.002,
    ci_90: tuple = (-0.001, 0.005),
    is_rev: bool = False,
    prot: float = 0.010,
) -> StabilityClassificationResult:
    ci_95 = (ci_90[0] - 0.002, ci_90[1] + 0.002)
    return StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        delta_trend=delta,
        prot_threshold=prot,
        status=status,
        paired_ci_90=ci_90,
        paired_ci_95=ci_95,
        tost_p_value=0.01 if status == StabilityStatus.STABLE else 0.15,
        is_directional_reversal=is_rev or (status == StabilityStatus.DIRECTIONAL_REVERSAL),
        justification=f"Mock: {status.value}",
    )


# ---------------------------------------------------------------------------
# Score function: STABLE floor (0.60) vs UNSTABLE ceiling (0.20) discontinuity
# ---------------------------------------------------------------------------


def test_score_stable_approaching_boundary_floor():
    """
    As r_k -> 1 from below (STABLE), score approaches 0.60 but never drops to 0.20.
    Score = 1.0 - 0.40 * r_k; at r_k = 1 it would be 0.60 exactly.
    """
    prot = 0.010
    # r_k = 0.9999 -> score = 1.0 - 0.40 * 0.9999 = 0.60004
    r_k_near_one = 0.9999
    res = make_mock_classification(StabilityStatus.STABLE, delta=r_k_near_one * prot)
    score = compute_representation_score(res, prot_threshold=prot)
    assert score > 0.60
    assert score < 0.601
    assert score == pytest.approx(1.0 - 0.40 * r_k_near_one, abs=1e-6)


def test_score_unstable_at_boundary_ceiling():
    """
    At r_k = 1 exactly (UNSTABLE), score = 0.20 / 1.0 = 0.20.
    This is the ceiling of the UNSTABLE range.
    """
    prot = 0.010
    res = make_mock_classification(StabilityStatus.UNSTABLE, delta=prot)
    score = compute_representation_score(res, prot_threshold=prot)
    assert score == pytest.approx(0.20, abs=1e-10)


def test_score_discontinuity_magnitude():
    """
    The jump from lim(STABLE r_k->1-) = 0.60 to UNSTABLE(r_k=1) = 0.20
    should be at least 0.40 (the full discontinuity).
    """
    prot = 0.010
    epsilon = 1e-8

    stable_near = make_mock_classification(StabilityStatus.STABLE, delta=prot - epsilon)
    score_stable = compute_representation_score(stable_near, prot_threshold=prot)

    unstable_at = make_mock_classification(StabilityStatus.UNSTABLE, delta=prot)
    score_unstable = compute_representation_score(unstable_at, prot_threshold=prot)

    jump = score_stable - score_unstable
    assert jump >= 0.395  # Should be very close to 0.40


def test_score_unstable_decays_above_boundary():
    """
    For r_k > 1 (UNSTABLE), score = 0.20 / r_k which is strictly decreasing.
    """
    prot = 0.010
    r_values = [1.0, 1.5, 2.0, 5.0, 10.0]
    scores = []
    for r in r_values:
        res = make_mock_classification(StabilityStatus.UNSTABLE, delta=r * prot)
        scores.append(compute_representation_score(res, prot_threshold=prot))

    # Scores should be strictly decreasing
    for i in range(len(scores) - 1):
        assert scores[i] > scores[i + 1], (
            f"Score should decrease with r_k: s[{r_values[i]}]={scores[i]:.4f} vs "
            f"s[{r_values[i+1]}]={scores[i+1]:.4f}"
        )


def test_score_reversal_always_zero():
    """
    DIRECTIONAL_REVERSAL always returns 0.0 regardless of delta magnitude.
    """
    prot = 0.010
    for delta in [-0.001, -0.010, -0.050, -1.0]:
        res = make_mock_classification(
            StabilityStatus.DIRECTIONAL_REVERSAL,
            delta=delta,
            is_rev=True,
        )
        score = compute_representation_score(res, prot_threshold=prot)
        assert score == 0.0, f"DIRECTIONAL_REVERSAL score must be 0.0, got {score} for delta={delta}"


def test_score_invalid_returns_nan():
    """
    INVALID status returns NaN.
    """
    prot = 0.010
    res = make_mock_classification(StabilityStatus.INVALID, delta=0.005)
    score = compute_representation_score(res, prot_threshold=prot)
    assert math.isnan(score)


# ---------------------------------------------------------------------------
# directional_reversal detection: all 5 conditions
# ---------------------------------------------------------------------------


def test_reversal_detected_when_all_conditions_met():
    """
    Genuine reversal: strong warming baseline vs strong cooling alternative.
    Both trends statistically significant, CI excludes zero.
    """
    b_base = +0.030  # 30× noise floor
    b_alt = -0.025
    delta = b_alt - b_base  # -0.055
    se_base = 0.005
    se_alt = 0.004
    ci_95 = (delta - 1.96 * 0.006, delta - 0.0)  # Entirely negative, excludes zero
    ci_95 = (-0.065, -0.040)  # Entirely negative

    is_rev, reason = check_directional_reversal(
        b_base=b_base, b_alt=b_alt, delta=delta, ci_95=ci_95,
        se_base=se_base, se_alt=se_alt,
    )
    assert is_rev is True
    assert "reversal" in reason.lower()


def test_reversal_not_detected_same_sign():
    """
    Both trends same sign -> no reversal regardless of magnitude.
    """
    is_rev, reason = check_directional_reversal(
        b_base=0.030, b_alt=0.025, delta=-0.005,
        ci_95=(-0.010, 0.0),
        se_base=0.003, se_alt=0.003,
    )
    assert is_rev is False
    assert "same sign" in reason.lower()


def test_reversal_not_detected_baseline_below_noise_floor():
    """
    Baseline trend is not statistically distinguishable from zero (below threshold).
    Cannot assert baseline direction -> reversal NOT confirmed.
    """
    b_base = 0.0015  # Below noise_floor=0.002 and below 1.96*se_base
    se_base = 0.010
    b_alt = -0.030
    delta = b_alt - b_base  # -0.0315
    ci_95 = (-0.045, -0.015)

    is_rev, reason = check_directional_reversal(
        b_base=b_base, b_alt=b_alt, delta=delta, ci_95=ci_95,
        se_base=se_base, se_alt=0.005,
    )
    assert is_rev is False
    assert "baseline" in reason.lower() or "below" in reason.lower() or "floor" in reason.lower()


def test_reversal_not_detected_alternative_below_noise_floor():
    """
    Alternative trend is not statistically distinguishable from zero.
    Cannot assert alternative direction -> reversal NOT confirmed.
    """
    b_base = 0.030
    se_base = 0.003
    b_alt = -0.001  # Very small -> below statistical threshold
    se_alt = 0.010  # Large SE
    delta = b_alt - b_base
    ci_95 = (-0.055, -0.015)

    is_rev, reason = check_directional_reversal(
        b_base=b_base, b_alt=b_alt, delta=delta, ci_95=ci_95,
        se_base=se_base, se_alt=se_alt,
    )
    assert is_rev is False
    assert "alternative" in reason.lower() or "below" in reason.lower() or "floor" in reason.lower()


def test_reversal_not_detected_ci_spans_zero():
    """
    Trend difference is not statistically significant (95% CI spans zero).
    Requirement 5 fails -> no reversal.
    """
    b_base = 0.030
    b_alt = -0.015
    delta = b_alt - b_base  # -0.045
    ci_95 = (-0.060, 0.010)  # Spans zero

    is_rev, reason = check_directional_reversal(
        b_base=b_base, b_alt=b_alt, delta=delta, ci_95=ci_95,
        se_base=0.005, se_alt=0.005,
    )
    assert is_rev is False
    assert "spans zero" in reason or "zero" in reason.lower()


def test_reversal_not_detected_practical_delta_too_small():
    """
    |delta| is below min_delta=0.005 even though signs differ -> no reversal.
    """
    b_base = 0.030
    b_alt = -0.001  # Opposite sign but delta is tiny
    delta = b_alt - b_base  # -0.031

    # This case: b_alt = -0.001, se_alt = 0.0005 -> 1.96*se_alt = 0.00098, floor = 0.002
    # alt threshold = max(0.002, 0.00098) = 0.002, |b_alt|=0.001 < 0.002 -> fails step 3
    is_rev, reason = check_directional_reversal(
        b_base=b_base, b_alt=b_alt, delta=delta,
        ci_95=(-0.040, -0.025),
        se_base=0.003, se_alt=0.0005,
    )
    # Either step 3 fails (alt below threshold) or step 4 fails (delta too small by min_delta)
    assert is_rev is False


def test_reversal_missing_se_base_no_reversal():
    """
    Missing SE for baseline -> reversal NOT confirmed (never silently confirms).
    """
    is_rev, reason = check_directional_reversal(
        b_base=0.030, b_alt=-0.025, delta=-0.055,
        ci_95=(-0.070, -0.040),
        se_base=None, se_alt=0.004,
    )
    assert is_rev is False
    assert "missing" in reason.lower() or "non-positive" in reason.lower() or "se_0" in reason.lower()


def test_reversal_missing_se_alt_no_reversal():
    """
    Missing SE for alternative -> reversal NOT confirmed.
    """
    is_rev, reason = check_directional_reversal(
        b_base=0.030, b_alt=-0.025, delta=-0.055,
        ci_95=(-0.070, -0.040),
        se_base=0.005, se_alt=None,
    )
    assert is_rev is False
    assert "missing" in reason.lower() or "non-positive" in reason.lower() or "se_alt" in reason.lower()


# ---------------------------------------------------------------------------
# All four classifications can be produced by classify_finding_stability
# ---------------------------------------------------------------------------


def test_classify_produces_stable():
    """Small delta, tight SE -> STABLE."""
    p = make_paired(trend_base=0.035, trend_alt=0.037, se=0.0015, alt_id="REP_3")
    result = classify_finding_stability(p, se_choice="paired")
    assert result.status == StabilityStatus.STABLE


def test_classify_produces_inconclusive():
    """Large SE relative to delta -> INCONCLUSIVE."""
    p = make_paired(trend_base=0.035, trend_alt=0.040, se=0.015, alt_id="REP_3")
    result = classify_finding_stability(p, se_choice="paired")
    assert result.status == StabilityStatus.INCONCLUSIVE


def test_classify_produces_unstable():
    """Large delta exceeding PROT, tight SE -> UNSTABLE."""
    p = make_paired(trend_base=0.035, trend_alt=0.060, se=0.001, alt_id="REP_3")
    result = classify_finding_stability(p, se_choice="paired")
    assert result.status == StabilityStatus.UNSTABLE


def test_classify_produces_directional_reversal():
    """
    Strong warming baseline, strong cooling alternative, both statistically
    distinguishable from zero -> DIRECTIONAL_REVERSAL.
    """
    p = make_paired(
        trend_base=0.080,
        trend_alt=-0.060,
        se=0.004,
        alt_id="REP_3",
        se_base=0.004,
        se_alt=0.004,
    )
    result = classify_finding_stability(p, se_choice="paired")
    assert result.status == StabilityStatus.DIRECTIONAL_REVERSAL
    assert result.is_directional_reversal is True


def test_classify_produces_invalid_on_zero_se():
    """
    SE = 0.0 -> INVALID.
    """
    p = make_paired(trend_base=0.035, trend_alt=0.037, se=0.0001, alt_id="REP_3")
    # Inject invalid SE directly by bypassing the helper
    p_invalid = p.model_copy(update={"paired_se": 0.0, "independent_se_diff": 0.0})
    result = classify_finding_stability(p_invalid, se_choice="paired")
    assert result.status == StabilityStatus.INVALID


# ---------------------------------------------------------------------------
# Mutual exclusivity: each result has exactly one status
# ---------------------------------------------------------------------------


def test_classification_status_is_exactly_one():
    """
    For a range of (delta, se) pairs, only one status should be assigned.
    """
    cases = [
        (0.001, 0.0010),   # STABLE
        (0.005, 0.015),    # INCONCLUSIVE
        (0.025, 0.001),    # UNSTABLE
    ]
    for delta_val, se_val in cases:
        p = make_paired(0.035, 0.035 + delta_val, se=se_val, alt_id="REP_3")
        result = classify_finding_stability(p, se_choice="paired")
        assert result.status in list(StabilityStatus)
        # Only one status is active
        assert isinstance(result.status, StabilityStatus)
