"""
Unit Tests for Representation Stability Index (RSI) Engine.

Covers:
1. All representations stable (RSI >= 0.80 -> Robustly Stable).
2. All representations unstable (RSI <= 0.20 -> Unstable/Severe).
3. Mixed representation outcomes.
4. Directional reversal applying the <= 0.30 cap.
5. Incomplete representation coverage (3/4, 2/4) discounting RSI.
6. Complete failure (0/4 valid -> RSI = 0.0, Unavailable).
7. Strict mathematical bounds [0.0, 1.0].
8. Dimensional decomposition (RSI_temporal and RSI_spatial).
9. Determinism across repeated evaluations.
"""

import numpy as np
import pytest

from oceanx.oceanx_engine.analysis.contracts import (
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.rsi import (
    categorize_rsi,
    compute_representation_score,
    compute_rsi,
)


def make_mock_classification(
    alt_id: str,
    status: StabilityStatus,
    delta: float = 0.002,
    ci_90: tuple[float, float] = (-0.001, 0.005),
    is_rev: bool = False,
) -> StabilityClassificationResult:
    ci_95 = (ci_90[0] - 0.002, ci_90[1] + 0.002)
    return StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        delta_trend=delta,
        prot_threshold=0.010,
        status=status,
        paired_ci_90=ci_90,
        paired_ci_95=ci_95,
        tost_p_value=0.01 if status == StabilityStatus.STABLE else 0.15,
        is_directional_reversal=is_rev or (status == StabilityStatus.DIRECTIONAL_REVERSAL),
        justification=f"Mock result for {alt_id} with status {status.value}",
    )


def test_rsi_all_stable():
    """All 4 alternatives STABLE with near-zero delta -> RSI >= 0.90 (Robustly Stable)."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.001),
        "REP_2": make_mock_classification("REP_2", StabilityStatus.STABLE, delta=0.002),
        "REP_3": make_mock_classification("REP_3", StabilityStatus.STABLE, delta=0.0015),
        "REP_4": make_mock_classification("REP_4", StabilityStatus.STABLE, delta=0.002),
    }

    rsi_res = compute_rsi(results)

    assert rsi_res.coverage_ratio == 1.0
    assert rsi_res.valid_representations_count == 4
    assert rsi_res.rsi_final >= 0.90
    assert rsi_res.rsi_temporal >= 0.90
    assert rsi_res.rsi_spatial >= 0.90
    assert rsi_res.has_directional_reversal is False
    assert rsi_res.reversal_penalty_applied is False
    assert rsi_res.qualitative_category == "Robustly Stable"


def test_rsi_all_unstable():
    """All 4 alternatives UNSTABLE with delta = 0.025 (2.5x PROT)."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.UNSTABLE, delta=0.025),
        "REP_2": make_mock_classification("REP_2", StabilityStatus.UNSTABLE, delta=0.025),
        "REP_3": make_mock_classification("REP_3", StabilityStatus.UNSTABLE, delta=0.020),
        "REP_4": make_mock_classification("REP_4", StabilityStatus.UNSTABLE, delta=0.020),
    }

    rsi_res = compute_rsi(results)

    assert rsi_res.coverage_ratio == 1.0
    assert rsi_res.rsi_final <= 0.20
    assert rsi_res.qualitative_category in ("Unstable", "Severe Instability / Reversal")


def test_rsi_directional_reversal_cap():
    """
    3 representations stable, but 1 has a confirmed DIRECTIONAL_REVERSAL.
    Unadjusted raw score would be high (~0.75), but reversal cap forces RSI <= 0.30!
    """
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.001),
        "REP_2": make_mock_classification("REP_2", StabilityStatus.STABLE, delta=0.002),
        "REP_3": make_mock_classification("REP_3", StabilityStatus.STABLE, delta=0.001),
        "REP_4": make_mock_classification("REP_4", StabilityStatus.DIRECTIONAL_REVERSAL, delta=-0.035, is_rev=True),
    }

    rsi_res = compute_rsi(results)

    assert rsi_res.has_directional_reversal is True
    assert rsi_res.reversal_penalty_applied is True
    assert rsi_res.rsi_final == pytest.approx(0.30)
    assert rsi_res.rsi_spatial < rsi_res.rsi_temporal


def test_rsi_coverage_discount():
    """
    2 representations stable, but 2 representations missing/failed.
    Raw score is ~0.95, but coverage is 50%, so adjusted RSI is ~0.475!
    Missing data directly prevents claiming high stability.
    """
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.001),
        "REP_2": make_mock_classification("REP_2", StabilityStatus.STABLE, delta=0.001),
        # REP_3 and REP_4 failed / missing
    }

    rsi_res = compute_rsi(results, total_expected_reps=4)

    assert rsi_res.coverage_ratio == 0.50
    assert rsi_res.valid_representations_count == 2
    assert rsi_res.rsi_raw >= 0.90
    assert rsi_res.rsi_final == pytest.approx(rsi_res.rsi_raw * 0.50, abs=1e-4)
    assert rsi_res.rsi_spatial is None
    assert rsi_res.rsi_temporal is not None


def test_rsi_all_failed():
    """0 representations valid -> RSI = 0.0, category 'Unavailable'."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.INVALID),
    }

    rsi_res = compute_rsi(results, total_expected_reps=4)

    assert rsi_res.coverage_ratio == 0.0
    assert rsi_res.valid_representations_count == 0
    assert rsi_res.rsi_final == 0.0
    assert rsi_res.qualitative_category == "Unavailable"


def test_rsi_bounds_and_determinism():
    """Verify RSI is strictly in [0.0, 1.0] and deterministic across runs."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.005),
        "REP_2": make_mock_classification("REP_2", StabilityStatus.INCONCLUSIVE, delta=0.008, ci_90=(-0.015, 0.020)),
        "REP_3": make_mock_classification("REP_3", StabilityStatus.UNSTABLE, delta=0.018),
        "REP_4": make_mock_classification("REP_4", StabilityStatus.STABLE, delta=0.003),
    }

    run1 = compute_rsi(results)
    run2 = compute_rsi(results)

    assert 0.0 <= run1.rsi_final <= 1.0
    assert run1.rsi_final == run2.rsi_final
    assert run1.scores_by_rep == run2.scores_by_rep
    assert run1.interpretation == run2.interpretation


# ==============================================================================
# Exact Mathematical Boundaries per SDR-008 and DOC-SPEC-RSI
# ==============================================================================

def test_rsi_representation_score_exact_boundaries():
    """Verify exact formula boundaries for all 4 states per SDR-008."""
    prot = 0.010

    # 1. STABLE: S_k in (0.60, 1.00]
    # At delta = 0.0 -> S_k = 1.0
    stable_zero = make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.0)
    assert compute_representation_score(stable_zero, prot_threshold=prot) == 1.0

    # Immediately below boundary (r_k = 0.999): S_k = 1.0 - 0.40 * 0.999 = 0.6004 > 0.60
    stable_just_below = make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.00999)
    score_just_below = compute_representation_score(stable_just_below, prot_threshold=prot)
    assert score_just_below > 0.60
    assert score_just_below == pytest.approx(0.6004, abs=1e-5)

    # 2. UNSTABLE at boundary and above: S_k in (0.00, 0.20]
    # Exactly at boundary (r_k = 1.0, delta = 0.010): S_k = 0.20 / 1.0 = 0.20
    unstable_edge = make_mock_classification("REP_1", StabilityStatus.UNSTABLE, delta=0.010)
    assert compute_representation_score(unstable_edge, prot_threshold=prot) == 0.20

    # Immediately above boundary (r_k = 1.001, delta = 0.01001): S_k = 0.20 / 1.001 < 0.20
    unstable_just_above = make_mock_classification("REP_1", StabilityStatus.UNSTABLE, delta=0.01001)
    score_just_above = compute_representation_score(unstable_just_above, prot_threshold=prot)
    assert score_just_above < 0.20
    assert score_just_above == pytest.approx(0.20 / 1.001, abs=1e-5)

    # Further above boundary (r_k = 2.0, delta = 0.020): S_k = 0.10
    unstable_double = make_mock_classification("REP_1", StabilityStatus.UNSTABLE, delta=0.020)
    assert compute_representation_score(unstable_double, prot_threshold=prot) == 0.10

    # Intentional Discontinuity: Jump from lim_{r_k -> 1-} S_k (0.60) to S_k(1.0) under UNSTABLE (0.20)
    assert score_just_below - score_just_above > 0.39

    # 3. INCONCLUSIVE: S_k in [0.20, 0.50]
    # Case A: tight CI where W_90 <= PROT -> ratio = 1.0 -> score = 0.50 * 1.0 = 0.50
    inconc_tight = make_mock_classification(
        "REP_1", StabilityStatus.INCONCLUSIVE, delta=0.005, ci_90=(-0.008, 0.008)
    )
    assert compute_representation_score(inconc_tight, prot_threshold=prot) == 0.50

    # Case B: wide CI where W_90 = 0.040 -> ratio = 0.010 / 0.040 = 0.25 -> clamped to 0.40 -> score = 0.50 * 0.40 = 0.20
    inconc_wide = make_mock_classification(
        "REP_1", StabilityStatus.INCONCLUSIVE, delta=0.005, ci_90=(-0.040, 0.040)
    )
    assert compute_representation_score(inconc_wide, prot_threshold=prot) == 0.20

    # Case C: non-finite/unbounded CI -> fallback score = 0.35
    inconc_no_ci = make_mock_classification(
        "REP_1", StabilityStatus.INCONCLUSIVE, delta=0.005, ci_90=(float("nan"), float("nan"))
    )
    assert compute_representation_score(inconc_no_ci, prot_threshold=prot) == 0.35

    # 4. DIRECTIONAL_REVERSAL: strictly 0.00
    rev = make_mock_classification("REP_1", StabilityStatus.DIRECTIONAL_REVERSAL, delta=-0.02, is_rev=True)
    assert compute_representation_score(rev, prot_threshold=prot) == 0.00


def test_rsi_boundary_discontinuity_and_ranges():
    """Verify non-overlapping score brackets and range preservation."""
    prot = 0.010

    # Check STABLE strictly in (0.60, 1.00] for various r_k < 1.0
    for r in [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 0.999]:
        res = make_mock_classification("REP_1", StabilityStatus.STABLE, delta=r * prot)
        score = compute_representation_score(res, prot_threshold=prot)
        assert 0.60 < score <= 1.00

    # Check UNSTABLE strictly in (0.00, 0.20] for various r_k >= 1.0
    for r in [1.0, 1.001, 1.5, 2.0, 5.0, 10.0]:
        res = make_mock_classification("REP_1", StabilityStatus.UNSTABLE, delta=r * prot)
        score = compute_representation_score(res, prot_threshold=prot)
        assert 0.00 < score <= 0.20

    # Check INCONCLUSIVE strictly in [0.20, 0.50] for various CI widths
    for w in [0.005, 0.010, 0.015, 0.025, 0.050, 0.100]:
        res = make_mock_classification("REP_1", StabilityStatus.INCONCLUSIVE, delta=0.005, ci_90=(-w, w))
        score = compute_representation_score(res, prot_threshold=prot)
        assert 0.20 <= score <= 0.50

    # REVERSAL strictly 0.00
    rev = make_mock_classification("REP_1", StabilityStatus.DIRECTIONAL_REVERSAL, delta=-0.015, is_rev=True)
    assert compute_representation_score(rev, prot_threshold=prot) == 0.00


def test_categorize_rsi_thresholds():
    """Verify qualitative category cutoffs."""
    assert categorize_rsi(1.0) == "Robustly Stable"
    assert categorize_rsi(0.80) == "Robustly Stable"
    assert categorize_rsi(0.799) == "Moderately Stable"
    assert categorize_rsi(0.60) == "Moderately Stable"
    assert categorize_rsi(0.599) == "Representation-Sensitive"
    assert categorize_rsi(0.40) == "Representation-Sensitive"
    assert categorize_rsi(0.399) == "Unstable"
    assert categorize_rsi(0.20) == "Unstable"
    assert categorize_rsi(0.199) == "Severe Instability / Reversal"
    assert categorize_rsi(0.0) == "Severe Instability / Reversal"
    assert categorize_rsi(float("nan")) == "Unavailable"


# ==============================================================================
# Exhaustive Coverage Scaling (K_valid = 0, 1, 2, 3, 4) & Reversal Cap Interaction
# ==============================================================================

@pytest.mark.parametrize("k_valid, expected_cov, expected_final", [
    (0, 0.00, 0.00),
    (1, 0.25, 0.80 * 0.25),  # 0.200
    (2, 0.50, 0.80 * 0.50),  # 0.400
    (3, 0.75, 0.80 * 0.75),  # 0.600
    (4, 1.00, 0.80 * 1.00),  # 0.800
])
def test_rsi_coverage_scaling_k_valid_exhaustive(k_valid, expected_cov, expected_final):
    """
    RSI_adjusted = RSI_raw * (K_valid / 4).
    Tests K_valid = 0, 1, 2, 3, 4 with identical representations (S_k = 0.80).
    """
    prot = 0.010
    # delta = 0.005 => r_k = 0.5 => S_k = 1.0 - 0.40 * 0.5 = 0.80
    all_reps = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.005),
        "REP_2": make_mock_classification("REP_2", StabilityStatus.STABLE, delta=0.005),
        "REP_3": make_mock_classification("REP_3", StabilityStatus.STABLE, delta=0.005),
        "REP_4": make_mock_classification("REP_4", StabilityStatus.STABLE, delta=0.005),
    }

    if k_valid == 0:
        results = {"REP_1": make_mock_classification("REP_1", StabilityStatus.INVALID)}
    else:
        rep_keys = ["REP_1", "REP_2", "REP_3", "REP_4"][:k_valid]
        results = {k: all_reps[k] for k in rep_keys}

    res = compute_rsi(results, prot_threshold=prot, total_expected_reps=4)

    assert res.valid_representations_count == k_valid
    assert res.coverage_ratio == pytest.approx(expected_cov, abs=1e-5)
    assert res.rsi_final == pytest.approx(expected_final, abs=1e-5)
    if k_valid == 0:
        assert res.qualitative_category == "Unavailable"


def test_rsi_reversal_cap_interaction_with_coverage():
    """
    Verify reversal cap (0.30) interaction with coverage discount:
    RSI_final = min(0.30, RSI_raw * (K_valid / 4)) when reversal is present.
    """
    prot = 0.010
    # S_k = 1.0 for STABLE (delta=0.0); S_k = 0.0 for DIRECTIONAL_REVERSAL

    # Case A: K_valid = 4 (3 STABLE @ 1.0, 1 REVERSAL @ 0.0)
    # RSI_raw = (1.0 + 1.0 + 1.0 + 0.0) / 4 = 0.75
    # RSI_adjusted = 0.75 * (4 / 4) = 0.75
    # Reversal cap binds: min(0.30, 0.75) = 0.30
    res_a = compute_rsi({
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.0),
        "REP_2": make_mock_classification("REP_2", StabilityStatus.STABLE, delta=0.0),
        "REP_3": make_mock_classification("REP_3", StabilityStatus.STABLE, delta=0.0),
        "REP_4": make_mock_classification("REP_4", StabilityStatus.DIRECTIONAL_REVERSAL, delta=-0.02, is_rev=True),
    }, prot_threshold=prot, total_expected_reps=4)
    assert res_a.valid_representations_count == 4
    assert res_a.coverage_ratio == 1.0
    assert res_a.rsi_raw == pytest.approx(0.75, abs=1e-5)
    assert res_a.rsi_final == pytest.approx(0.30, abs=1e-5)
    assert res_a.reversal_penalty_applied is True
    assert res_a.has_directional_reversal is True

    # Case B: K_valid = 2 (1 STABLE @ 0.80, 1 REVERSAL @ 0.0; REP_3, REP_4 missing)
    # RSI_raw = (0.80 + 0.0) / 2 = 0.40
    # RSI_adjusted = 0.40 * (2 / 4) = 0.20
    # Reversal cap DOES NOT inflate score: min(0.30, 0.20) = 0.20
    res_b = compute_rsi({
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.005),
        "REP_2": make_mock_classification("REP_2", StabilityStatus.DIRECTIONAL_REVERSAL, delta=-0.02, is_rev=True),
    }, prot_threshold=prot, total_expected_reps=4)
    assert res_b.valid_representations_count == 2
    assert res_b.coverage_ratio == 0.50
    assert res_b.rsi_raw == pytest.approx(0.40, abs=1e-5)
    assert res_b.rsi_final == pytest.approx(0.20, abs=1e-5)
    assert res_b.reversal_penalty_applied is False  # Already <= 0.30
    assert res_b.has_directional_reversal is True


# ==============================================================================
# DEF-031 Regression Tests: Bounded Coverage Ratio & Historical NOAA Parity
# ==============================================================================


def test_rsi_coverage_ratio_bounded_when_valid_exceeds_expected():
    """
    DEF-031: When direct callers pass more valid representations than
    `total_expected_reps` (default 4), `coverage_ratio` must cap at 1.0
    and never exceed 1.0 or report >100% coverage.
    """
    results = {
        f"REP_CUSTOM_{i}": make_mock_classification(f"REP_CUSTOM_{i}", StabilityStatus.STABLE, delta=0.005)
        for i in range(6)
    }
    res = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert res.valid_representations_count == 6
    assert res.coverage_ratio == 1.0
    assert res.rsi_raw == pytest.approx(0.80, abs=1e-12)
    assert res.rsi_final == pytest.approx(0.80, abs=1e-12)
    assert "100% coverage" in res.interpretation


def test_rsi_coverage_states_full_partial_zero_and_historical_noaa():
    """
    DEF-031: Explicitly verify full coverage, partial coverage, zero valid reps,
    UNSTABLE 0.001 positive numerical guard, and exact historical 5-year NOAA
    OISST (exp_noaa_oisst_20210101_20251231) RSI parity (0.599558).
    """
    # 1. Exact full coverage (4/4)
    full_res = compute_rsi(
        {
            "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.005),
            "REP_2": make_mock_classification("REP_2", StabilityStatus.STABLE, delta=0.005),
            "REP_3": make_mock_classification("REP_3", StabilityStatus.STABLE, delta=0.005),
            "REP_4": make_mock_classification("REP_4", StabilityStatus.STABLE, delta=0.005),
        },
        total_expected_reps=4,
    )
    assert full_res.coverage_ratio == 1.0
    assert full_res.rsi_final == pytest.approx(0.80, abs=1e-12)

    # 2. Partial coverage (3/4)
    partial_res = compute_rsi(
        {
            "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.005),
            "REP_2": make_mock_classification("REP_2", StabilityStatus.STABLE, delta=0.005),
            "REP_3": make_mock_classification("REP_3", StabilityStatus.STABLE, delta=0.005),
        },
        total_expected_reps=4,
    )
    assert partial_res.coverage_ratio == 0.75
    assert partial_res.rsi_final == pytest.approx(0.60, abs=1e-12)

    # 3. Zero valid representations
    zero_res = compute_rsi({}, total_expected_reps=4)
    assert zero_res.coverage_ratio == 0.0
    assert zero_res.rsi_final == 0.0
    assert zero_res.qualitative_category == "Unavailable"

    # 4. Preserved 0.001 UNSTABLE lower positive guard (distinct from 0.0 reversal)
    extreme_unstable = make_mock_classification("REP_1", StabilityStatus.UNSTABLE, delta=5.0)
    assert compute_representation_score(extreme_unstable, prot_threshold=0.010) == pytest.approx(0.001, abs=1e-12)

    # 5. Historical 5-year NOAA OISST (exp_noaa_oisst_20210101_20251231) exact RSI = 0.599558...
    noaa_results = {
        "REP_1": make_mock_classification(
            "REP_1",
            StabilityStatus.INCONCLUSIVE,
            delta=-0.0012960697670530708,
            ci_90=(-0.1316615541785886, 0.12906941464448246),
        ),
        "REP_2": make_mock_classification(
            "REP_2",
            StabilityStatus.INCONCLUSIVE,
            delta=0.0010795213518238617,
            ci_90=(-0.1360929838965052, 0.1382520266001529),
        ),
        "REP_3": make_mock_classification(
            "REP_3",
            StabilityStatus.STABLE,
            delta=-3.424362326645558e-05,
            ci_90=(-0.00011886735023511107, 5.0380103702199906e-05),
        ),
        "REP_4": make_mock_classification(
            "REP_4",
            StabilityStatus.STABLE,
            delta=9.938733830719415e-06,
            ci_90=(-0.00014313979318836438, 0.0001630172608498032),
        ),
    }
    noaa_rsi = compute_rsi(noaa_results, prot_threshold=0.010, total_expected_reps=4)
    assert noaa_rsi.coverage_ratio == 1.0
    assert noaa_rsi.rsi_final == pytest.approx(0.5995581764290283, abs=1e-12)
    assert round(noaa_rsi.rsi_final, 6) == 0.599558
    assert noaa_rsi.qualitative_category == "Representation-Sensitive"


# ==============================================================================
# Input Validation Guards (prot_threshold, total_expected_reps)
# ==============================================================================


def test_compute_rsi_invalid_prot_threshold_zero():
    """compute_rsi must raise ValueError when prot_threshold is exactly zero."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.001),
    }
    with pytest.raises(ValueError, match="prot_threshold must be a strictly positive"):
        compute_rsi(results, prot_threshold=0.0, total_expected_reps=4)


def test_compute_rsi_invalid_prot_threshold_negative():
    """compute_rsi must raise ValueError when prot_threshold is negative."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.001),
    }
    with pytest.raises(ValueError, match="prot_threshold must be a strictly positive"):
        compute_rsi(results, prot_threshold=-0.005, total_expected_reps=4)


def test_compute_rsi_invalid_prot_threshold_nan():
    """compute_rsi must raise ValueError when prot_threshold is NaN."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.001),
    }
    with pytest.raises(ValueError, match="prot_threshold must be a strictly positive"):
        compute_rsi(results, prot_threshold=float("nan"), total_expected_reps=4)


def test_compute_rsi_invalid_prot_threshold_inf():
    """compute_rsi must raise ValueError when prot_threshold is +inf."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.001),
    }
    with pytest.raises(ValueError, match="prot_threshold must be a strictly positive"):
        compute_rsi(results, prot_threshold=float("inf"), total_expected_reps=4)


def test_compute_rsi_invalid_total_expected_reps_zero():
    """compute_rsi must raise ValueError when total_expected_reps is zero."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.001),
    }
    with pytest.raises(ValueError, match="total_expected_reps must be a positive integer"):
        compute_rsi(results, prot_threshold=0.010, total_expected_reps=0)


def test_compute_rsi_invalid_total_expected_reps_negative():
    """compute_rsi must raise ValueError when total_expected_reps is negative."""
    results = {
        "REP_1": make_mock_classification("REP_1", StabilityStatus.STABLE, delta=0.001),
    }
    with pytest.raises(ValueError, match="total_expected_reps must be a positive integer"):
        compute_rsi(results, prot_threshold=0.010, total_expected_reps=-1)


