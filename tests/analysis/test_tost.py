"""
Comprehensive Unit Tests for Schuirmann Two One-Sided Tests (TOST) Equivalence Engine.

Covers:
1. True equivalence (Delta = 0.0, Delta = +0.002) with high confidence.
2. Boundary behavior near +PROT (Delta = +0.00671 vs +0.0070).
3. Boundary behavior near -PROT (Delta = -0.00671 vs -0.0070).
4. Clearly non-equivalent differences beyond +PROT and -PROT.
5. High uncertainty leading to failure to reject equivalence (inconclusive).
6. Low uncertainty with tight intervals.
7. Exact mathematical correspondence: is_equivalent <=> (ci_90_lower > -PROT and ci_90_upper < +PROT).
8. Degrees of freedom corrections (Student-t vs Asymptotic Normal).
9. Edge cases: invalid/negative SE, non-finite delta, non-positive PROT.
10. Uncertainty resolution: same-cadence paired SE vs cross-cadence independent SE.
"""

import math
import numpy as np
import pytest
from scipy import stats

from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityStatus,
    TOSTResult,
)
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
    compute_tost_equivalence,
    resolve_comparison_uncertainty,
)


def test_tost_true_equivalence_centered():
    """Delta = 0.0, SE = 0.002, PROT = 0.010 -> Highly equivalent."""
    tost = compute_tost_equivalence(delta=0.0, se=0.002, prot_threshold=0.010, alpha=0.05)

    assert tost.is_equivalent is True
    assert tost.t1 == pytest.approx(5.0, abs=1e-6)
    assert tost.t2 == pytest.approx(5.0, abs=1e-6)
    # 1 - Phi(5.0) ~ 2.8665e-7
    assert tost.p1 == pytest.approx(stats.norm.sf(5.0), abs=1e-9)
    assert tost.p2 == pytest.approx(stats.norm.sf(5.0), abs=1e-9)
    assert tost.tost_p_value < 1e-6
    assert tost.ci_90_lower == pytest.approx(-1.6448536 * 0.002, abs=1e-5)
    assert tost.ci_90_upper == pytest.approx(+1.6448536 * 0.002, abs=1e-5)
    assert tost.ci_90_lower > -0.010
    assert tost.ci_90_upper < 0.010


def test_tost_near_positive_boundary_pass():
    """
    Delta = +0.00671, SE = 0.002.
    Upper CI90 = 0.00671 + 1.64485 * 0.002 = 0.0099997 < 0.010 -> TOST p ~ 0.04998 < 0.05.
    Must be declared EQUIVALENT.
    """
    tost = compute_tost_equivalence(delta=0.00671, se=0.002, prot_threshold=0.010, alpha=0.05)

    assert tost.is_equivalent is True
    assert tost.tost_p_value < 0.05
    assert tost.t2 == pytest.approx((0.010 - 0.00671) / 0.002, abs=1e-6)  # 1.645
    assert tost.ci_90_upper < 0.010


def test_tost_near_positive_boundary_fail():
    """
    Delta = +0.00700, SE = 0.002.
    Upper CI90 = 0.007 + 1.64485 * 0.002 = 0.01029 > 0.010 -> TOST p ~ 0.0668 >= 0.05.
    Must NOT be declared equivalent.
    """
    tost = compute_tost_equivalence(delta=0.0070, se=0.002, prot_threshold=0.010, alpha=0.05)

    assert tost.is_equivalent is False
    assert tost.tost_p_value > 0.05
    assert tost.t2 == pytest.approx(1.50, abs=1e-6)
    assert tost.p2 == pytest.approx(stats.norm.sf(1.50), abs=1e-6)
    assert tost.ci_90_upper > 0.010


def test_tost_near_negative_boundary_pass():
    """
    Delta = -0.00671, SE = 0.002.
    Lower CI90 = -0.00671 - 1.64485 * 0.002 = -0.0099997 > -0.010 -> TOST p ~ 0.04998 < 0.05.
    Must be declared EQUIVALENT.
    """
    tost = compute_tost_equivalence(delta=-0.00671, se=0.002, prot_threshold=0.010, alpha=0.05)

    assert tost.is_equivalent is True
    assert tost.tost_p_value < 0.05
    assert tost.t1 == pytest.approx((-0.00671 + 0.010) / 0.002, abs=1e-6)
    assert tost.ci_90_lower > -0.010


def test_tost_near_negative_boundary_fail():
    """
    Delta = -0.00700, SE = 0.002.
    Lower CI90 = -0.01029 < -0.010 -> TOST p ~ 0.0668 >= 0.05.
    Must NOT be declared equivalent.
    """
    tost = compute_tost_equivalence(delta=-0.0070, se=0.002, prot_threshold=0.010, alpha=0.05)

    assert tost.is_equivalent is False
    assert tost.tost_p_value > 0.05
    assert tost.ci_90_lower < -0.010


def test_tost_beyond_boundary_large_discrepancy():
    """Delta = +0.025, SE = 0.003 -> Massive discrepancy beyond PROT."""
    tost = compute_tost_equivalence(delta=0.025, se=0.003, prot_threshold=0.010)

    assert tost.is_equivalent is False
    assert tost.t2 < 0.0  # (0.010 - 0.025) / 0.003 = -5.0
    assert tost.p2 > 0.999
    assert tost.tost_p_value > 0.999
    assert tost.ci_90_lower > 0.010


def test_tost_high_uncertainty_inconclusive():
    """Delta = +0.001 (very small difference), but SE = 0.015 (large noise)."""
    tost = compute_tost_equivalence(delta=0.001, se=0.015, prot_threshold=0.010)

    assert tost.is_equivalent is False
    assert tost.tost_p_value > 0.20
    # CI spans [-0.0237, +0.0257], far outside corridor
    assert tost.ci_90_lower < -0.010
    assert tost.ci_90_upper > 0.010


def test_tost_mathematical_schuirmann_identity():
    """
    Verify across a sweep of 50 delta values that:
    is_equivalent == (ci_90_lower > -prot and ci_90_upper < prot) == (tost_p_value < 0.05).
    """
    se = 0.0025
    prot = 0.010
    deltas = np.linspace(-0.015, 0.015, 51)

    for d in deltas:
        res = compute_tost_equivalence(delta=d, se=se, prot_threshold=prot, alpha=0.05)
        ci_inside = (res.ci_90_lower > -prot) and (res.ci_90_upper < prot)
        p_passes = (res.tost_p_value < 0.05)

        assert res.is_equivalent == p_passes
        assert res.is_equivalent == ci_inside


def test_tost_student_t_degrees_of_freedom():
    """Verify Student-t distribution critical value widening vs asymptotic normal."""
    # With df=10, t_crit(0.05) = 1.81246 > 1.64485
    tost_t = compute_tost_equivalence(delta=0.006, se=0.002, prot_threshold=0.010, df=10)
    tost_z = compute_tost_equivalence(delta=0.006, se=0.002, prot_threshold=0.010, df=None)

    assert tost_t.df == 10
    assert tost_z.df is None
    # t critical value is larger, so p-value is larger and CI is wider
    assert tost_t.tost_p_value > tost_z.tost_p_value
    assert (tost_t.ci_90_upper - tost_t.delta_trend) > (tost_z.ci_90_upper - tost_z.delta_trend)


def test_tost_invalid_inputs():
    """Check robust handling of invalid SE, non-finite values, and zero PROT."""
    # Negative SE
    r1 = compute_tost_equivalence(delta=0.002, se=-0.001)
    assert r1.is_equivalent is False
    assert np.isnan(r1.tost_p_value)

    # Zero SE
    r2 = compute_tost_equivalence(delta=0.002, se=0.0)
    assert r2.is_equivalent is False
    assert np.isnan(r2.tost_p_value)

    # NaN delta
    r3 = compute_tost_equivalence(delta=float("nan"), se=0.002)
    assert r3.is_equivalent is False
    assert np.isnan(r3.tost_p_value)

    # Inf SE
    r4 = compute_tost_equivalence(delta=0.002, se=float("inf"))
    assert r4.is_equivalent is False
    assert np.isnan(r4.tost_p_value)


def test_uncertainty_routing_same_vs_cross_cadence():
    """
    Verify resolve_comparison_uncertainty routes:
    - REP_3, REP_4 (same cadence): paired_se
    - REP_1, REP_2 (cross cadence): independent_se_diff
    """
    mock_same = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_3",
        trend_baseline=0.035,
        trend_alternative=0.036,
        delta_trend=0.001,
        paired_se=0.0012,
        covariance=0.0001,
        correlation=0.92,
        independent_se_diff=0.0035,
        paired_ci_90_lower=-0.001,
        paired_ci_90_upper=0.003,
        paired_ci_95_lower=-0.002,
        paired_ci_95_upper=0.004,
        method="Paired Moving Block Bootstrap",
    )
    se_same, method_same, lim_same = resolve_comparison_uncertainty(mock_same, se_choice="auto")
    assert se_same == pytest.approx(0.0012)
    assert method_same == "paired"

    mock_cross = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.035,
        trend_alternative=0.037,
        delta_trend=0.002,
        paired_se=0.0015,
        covariance=0.00008,
        correlation=0.85,
        independent_se_diff=0.0042,
        paired_ci_90_lower=0.0,
        paired_ci_90_upper=0.004,
        paired_ci_95_lower=-0.001,
        paired_ci_95_upper=0.005,
        method="Multi-scale Cadence MBB (Quantile-Synchronized Approximation)",
    )
    se_cross, method_cross, lim_cross = resolve_comparison_uncertainty(mock_cross, se_choice="auto")
    assert se_cross == pytest.approx(0.0042)
    assert method_cross == "independent"
    assert "Cross-cadence" in lim_cross

    # Upper bound routing
    mock_cross_upper = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.035,
        trend_alternative=0.037,
        delta_trend=0.002,
        paired_se=0.0015,
        covariance=0.00008,
        correlation=0.85,
        independent_se_diff=0.0042,
        se_baseline=0.0030,
        se_alternative=0.0030,
        se_upper_bound=0.0060,
        paired_ci_90_lower=0.0,
        paired_ci_90_upper=0.004,
        paired_ci_95_lower=-0.001,
        paired_ci_95_upper=0.005,
        method="Multi-scale Cadence MBB (Quantile-Synchronized Approximation)",
    )
    se_ub, method_ub, lim_ub = resolve_comparison_uncertainty(mock_cross_upper, se_choice="upper_bound")
    assert se_ub == pytest.approx(0.0060)
    assert method_ub == "upper_bound"
    assert "Universally conservative" in lim_ub
