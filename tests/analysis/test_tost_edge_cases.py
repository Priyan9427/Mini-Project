"""
Edge-case unit tests for compute_tost_equivalence (Schuirmann TOST).

Covers:
- delta exactly at ±PROT boundary (should NOT be equivalent: CI endpoint touches bound)
- near-zero SE (very precise measurement -> STABLE whenever |delta| < PROT)
- delta = 0 with various SE values
- very small vs very large PROT values
- asymmetric delta positions near boundary
"""

import math
import numpy as np
import pytest
from scipy import stats

from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    compute_tost_equivalence,
)


# ---------------------------------------------------------------------------
# delta exactly equal to +PROT and -PROT (strict boundary: NOT equivalent)
# ---------------------------------------------------------------------------


def test_tost_delta_exactly_positive_prot_not_equivalent():
    """
    When delta == +PROT exactly, t2 = (PROT - PROT) / SE = 0.
    p2 = P(Z > 0) = 0.5 >> alpha=0.05, so NOT equivalent.
    """
    prot = DEFAULT_PROT_THRESHOLD  # 0.010
    se = 0.001
    tost = compute_tost_equivalence(delta=prot, se=se, prot_threshold=prot, alpha=0.05)

    assert tost.is_equivalent is False
    assert tost.t2 == pytest.approx(0.0, abs=1e-10)
    assert tost.p2 == pytest.approx(0.5, abs=1e-9)
    assert tost.tost_p_value == pytest.approx(0.5, abs=1e-9)
    assert tost.ci_90_upper > prot  # Upper CI exceeds PROT


def test_tost_delta_exactly_negative_prot_not_equivalent():
    """
    When delta == -PROT exactly, t1 = (-PROT + PROT) / SE = 0.
    p1 = P(Z > 0) = 0.5 >> alpha=0.05, so NOT equivalent.
    """
    prot = DEFAULT_PROT_THRESHOLD  # 0.010
    se = 0.001
    tost = compute_tost_equivalence(delta=-prot, se=se, prot_threshold=prot, alpha=0.05)

    assert tost.is_equivalent is False
    assert tost.t1 == pytest.approx(0.0, abs=1e-10)
    assert tost.p1 == pytest.approx(0.5, abs=1e-9)
    assert tost.tost_p_value == pytest.approx(0.5, abs=1e-9)
    assert tost.ci_90_lower < -prot  # Lower CI falls below -PROT


def test_tost_delta_just_below_positive_prot_equivalent():
    """
    Just below +PROT: delta = PROT - 10*z*SE so the 90% CI upper bound is well inside PROT.
    CI_upper = delta + z*SE = (PROT - 10*z*SE) + z*SE = PROT - 9*z*SE < PROT => EQUIVALENT.
    """
    prot = 0.010
    se = 0.0001  # SE = 0.0001; z*SE ~ 0.000165
    # Choose epsilon = 10 * z_alpha * se so CI easily fits
    from scipy import stats as _stats
    z_alpha = float(_stats.norm.ppf(0.95))  # ~1.6449
    epsilon = 10 * z_alpha * se  # ~0.001645
    delta = prot - epsilon  # ~0.008355; CI_upper = delta + z*SE = 0.008355 + 0.000165 = 0.008520 < 0.010
    tost = compute_tost_equivalence(delta=delta, se=se, prot_threshold=prot, alpha=0.05)

    assert tost.is_equivalent is True
    assert tost.ci_90_upper < prot


def test_tost_delta_just_above_negative_prot_equivalent():
    """
    Just above -PROT: delta = -(PROT - 10*z*SE), tiny SE => should be EQUIVALENT.
    CI_lower = delta - z*SE = -(PROT - 10*z*SE) - z*SE = -(PROT - 9*z*SE) > -PROT => EQUIVALENT.
    """
    prot = 0.010
    se = 0.0001
    from scipy import stats as _stats
    z_alpha = float(_stats.norm.ppf(0.95))
    epsilon = 10 * z_alpha * se
    delta = -(prot - epsilon)
    tost = compute_tost_equivalence(delta=delta, se=se, prot_threshold=prot, alpha=0.05)

    assert tost.is_equivalent is True
    assert tost.ci_90_lower > -prot


# ---------------------------------------------------------------------------
# Near-zero SE (very precise measurement)
# ---------------------------------------------------------------------------


def test_tost_near_zero_se_inside_corridor_is_equivalent():
    """
    When SE is very small (1e-8), any delta inside PROT should be STABLE.
    CI is essentially [delta, delta], fully inside [-PROT, +PROT].
    """
    prot = 0.010
    se = 1e-8
    for delta in (0.0, 0.001, 0.005, 0.009, -0.005, -0.009):
        tost = compute_tost_equivalence(delta=delta, se=se, prot_threshold=prot, alpha=0.05)
        assert tost.is_equivalent is True, f"Expected EQUIVALENT for delta={delta}, SE={se}"
        assert tost.tost_p_value < 1e-5


def test_tost_near_zero_se_outside_corridor_not_equivalent():
    """
    When SE is very small and |delta| > PROT, NOT equivalent.
    """
    prot = 0.010
    se = 1e-8
    for delta in (0.011, 0.020, -0.015):
        tost = compute_tost_equivalence(delta=delta, se=se, prot_threshold=prot, alpha=0.05)
        assert tost.is_equivalent is False, f"Expected NOT EQUIVALENT for delta={delta}, SE={se}"
        assert tost.tost_p_value > 0.5


# ---------------------------------------------------------------------------
# delta = 0 with various SE values
# ---------------------------------------------------------------------------


def test_tost_delta_zero_various_se():
    """
    At delta=0, power depends only on PROT/SE ratio.
    - SE << PROT: easily equivalent (p << alpha)
    - SE == PROT/z_alpha: power is essentially 0 (p ~ 0.5)
    - SE >> PROT: cannot declare equivalence
    """
    prot = 0.010
    alpha = 0.05
    z_alpha = float(stats.norm.ppf(1.0 - alpha))  # ~1.6449

    # Tight SE: should be equivalent
    tost_tight = compute_tost_equivalence(delta=0.0, se=prot / 10.0, prot_threshold=prot, alpha=alpha)
    assert tost_tight.is_equivalent is True

    # SE at the TOST boundary: SE = PROT / z_alpha -> t1 = t2 = z_alpha -> p = alpha exactly
    # At this SE, TOST p = alpha (= 0.05) exactly, so is_equivalent is False (not strictly < alpha)
    se_boundary = prot / z_alpha
    tost_boundary = compute_tost_equivalence(delta=0.0, se=se_boundary, prot_threshold=prot, alpha=alpha)
    assert tost_boundary.is_equivalent is False
    # At this boundary SE, the TOST p-value equals alpha (not 0.5)
    assert tost_boundary.tost_p_value == pytest.approx(alpha, abs=1e-9)

    # Very wide SE: clearly not equivalent
    tost_wide = compute_tost_equivalence(delta=0.0, se=prot * 5.0, prot_threshold=prot, alpha=alpha)
    assert tost_wide.is_equivalent is False
    assert tost_wide.tost_p_value > 0.40


def test_tost_delta_zero_symmetric_t_statistics():
    """
    When delta=0, t1 = t2 = PROT/SE (perfectly symmetric by design).
    """
    prot = 0.010
    se = 0.002
    tost = compute_tost_equivalence(delta=0.0, se=se, prot_threshold=prot, alpha=0.05)

    expected_t = prot / se  # 5.0
    assert tost.t1 == pytest.approx(expected_t, abs=1e-10)
    assert tost.t2 == pytest.approx(expected_t, abs=1e-10)
    assert tost.p1 == pytest.approx(tost.p2, abs=1e-12)


# ---------------------------------------------------------------------------
# PROT = very small vs very large
# ---------------------------------------------------------------------------


def test_tost_very_small_prot_requires_tiny_delta_to_pass():
    """
    With PROT = 1e-5, even a delta of 5e-6 may not be equivalent
    unless SE is proportionally tiny.
    """
    prot = 1e-5
    se = 1e-6  # SE << PROT -> should be equivalent at delta=0
    tost_zero = compute_tost_equivalence(delta=0.0, se=se, prot_threshold=prot, alpha=0.05)
    assert tost_zero.is_equivalent is True

    # At delta = PROT/2 with tight SE -> should still be equivalent
    tost_half = compute_tost_equivalence(delta=prot / 2.0, se=se, prot_threshold=prot, alpha=0.05)
    assert tost_half.is_equivalent is True

    # At delta = PROT exactly -> NOT equivalent
    tost_at = compute_tost_equivalence(delta=prot, se=se, prot_threshold=prot, alpha=0.05)
    assert tost_at.is_equivalent is False


def test_tost_very_large_prot_easy_equivalence():
    """
    With PROT = 10.0, typical oceanographic deltas (0.01-0.1) are always equivalent
    for any reasonable SE.
    """
    prot = 10.0
    se = 0.05
    for delta in (0.0, 0.01, 0.1, 0.5, 1.0, -0.1, -0.5):
        tost = compute_tost_equivalence(delta=delta, se=se, prot_threshold=prot, alpha=0.05)
        assert tost.is_equivalent is True, f"Expected EQUIVALENT for large PROT={prot}, delta={delta}"


def test_tost_prot_monotonicity():
    """
    For fixed delta and SE, increasing PROT strictly increases TOST power
    (lower tost_p_value means easier to establish equivalence).
    """
    delta = 0.005
    se = 0.002
    prots = [0.006, 0.008, 0.010, 0.015, 0.020]
    p_values = [
        compute_tost_equivalence(delta=delta, se=se, prot_threshold=p).tost_p_value
        for p in prots
    ]
    # p_values should be strictly decreasing as PROT increases
    for i in range(len(p_values) - 1):
        assert p_values[i] > p_values[i + 1], (
            f"TOST p-value should decrease as PROT grows: p[{prots[i]}]={p_values[i]:.6f}, "
            f"p[{prots[i+1]}]={p_values[i+1]:.6f}"
        )


# ---------------------------------------------------------------------------
# Schuirmann identity: is_equivalent iff CI_90 strictly inside [-PROT, +PROT]
# ---------------------------------------------------------------------------


def test_tost_schuirmann_identity_at_boundary():
    """
    Verify that is_equivalent == (ci_90_lower > -PROT and ci_90_upper < PROT)
    holds exactly at and around the boundary conditions.
    """
    prot = 0.010
    se = 0.002

    # Sweep delta values including exactly at PROT and beyond
    test_deltas = [-0.015, -0.010, -0.0067, 0.0, 0.0067, 0.010, 0.015]
    for d in test_deltas:
        tost = compute_tost_equivalence(delta=d, se=se, prot_threshold=prot, alpha=0.05)
        ci_inside = (tost.ci_90_lower > -prot) and (tost.ci_90_upper < prot)
        assert tost.is_equivalent == ci_inside, (
            f"Schuirmann identity violated at delta={d}: "
            f"is_equivalent={tost.is_equivalent}, ci_inside={ci_inside}"
        )
