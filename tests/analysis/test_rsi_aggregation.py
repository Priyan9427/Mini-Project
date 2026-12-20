"""
Edge-case unit tests for RSI aggregation (compute_rsi).

Covers:
- single experiment (k_valid=1, k_expected=1 and k_expected=4)
- all STABLE -> RSI near 1.0
- all INCONCLUSIVE -> RSI near 0.2
- reversal present -> RSI capped at 0.30
- k_valid < k_expected -> coverage penalty applied
- empty input dict -> RSI = 0.0 (Unavailable)
- score boundary: STABLE score in (0.60, 1.00], UNSTABLE in (0.00, 0.20]
- dimension sub-index routing by explicit dimension_by_rep mapping
"""

import numpy as np
import pytest

from oceanx.oceanx_engine.analysis.contracts import (
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.rsi import compute_rsi, compute_representation_score


# ---------------------------------------------------------------------------
# Helper: minimal StabilityClassificationResult
# ---------------------------------------------------------------------------


def make_scr(
    alt_id: str,
    status: StabilityStatus,
    delta: float = 0.002,
    ci_90: tuple = (-0.001, 0.005),
    is_rev: bool = False,
    prot: float = 0.010,
) -> StabilityClassificationResult:
    ci_95 = (ci_90[0] - 0.002, ci_90[1] + 0.002)
    return StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        delta_trend=delta,
        prot_threshold=prot,
        status=status,
        paired_ci_90=ci_90,
        paired_ci_95=ci_95,
        tost_p_value=0.01 if status == StabilityStatus.STABLE else 0.15,
        is_directional_reversal=is_rev or (status == StabilityStatus.DIRECTIONAL_REVERSAL),
        justification=f"Mock {alt_id}:{status.value}",
    )


# ---------------------------------------------------------------------------
# Single experiment (k_valid=1)
# ---------------------------------------------------------------------------


def test_rsi_single_experiment_k_expected_1():
    """
    k_valid = 1, k_expected = 1 -> coverage_ratio = 1.0.
    With a STABLE result at delta=0.005: S_k = 1 - 0.40*0.5 = 0.80.
    RSI_final = 0.80 * 1.0 = 0.80.
    """
    results = {
        "REP_1": make_scr("REP_1", StabilityStatus.STABLE, delta=0.005),
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=1)

    assert rsi.valid_representations_count == 1
    assert rsi.coverage_ratio == pytest.approx(1.0, abs=1e-10)
    assert rsi.rsi_raw == pytest.approx(0.80, abs=1e-10)
    assert rsi.rsi_final == pytest.approx(0.80, abs=1e-10)


def test_rsi_single_experiment_k_expected_4_coverage_discount():
    """
    k_valid = 1, k_expected = 4 -> coverage_ratio = 0.25.
    With STABLE delta=0.0: S_k = 1.0.
    RSI_final = 1.0 * 0.25 = 0.25.
    """
    results = {
        "REP_1": make_scr("REP_1", StabilityStatus.STABLE, delta=0.0),
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.valid_representations_count == 1
    assert rsi.coverage_ratio == pytest.approx(0.25, abs=1e-10)
    assert rsi.rsi_raw == pytest.approx(1.0, abs=1e-10)
    assert rsi.rsi_final == pytest.approx(0.25, abs=1e-10)


# ---------------------------------------------------------------------------
# All STABLE -> RSI near 1.0
# ---------------------------------------------------------------------------


def test_rsi_all_stable_near_zero_delta():
    """
    4 STABLE results with delta ~ 0 -> each S_k ~ 1.0 -> RSI ~ 1.0.
    """
    results = {
        "REP_1": make_scr("REP_1", StabilityStatus.STABLE, delta=0.0001),
        "REP_2": make_scr("REP_2", StabilityStatus.STABLE, delta=0.0002),
        "REP_3": make_scr("REP_3", StabilityStatus.STABLE, delta=0.0001),
        "REP_4": make_scr("REP_4", StabilityStatus.STABLE, delta=0.0003),
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.rsi_final > 0.99
    assert rsi.coverage_ratio == 1.0
    assert rsi.has_directional_reversal is False
    assert rsi.qualitative_category == "Robustly Stable"


def test_rsi_all_stable_mid_range_delta():
    """
    4 STABLE at delta = 0.005 -> S_k = 1 - 0.40*0.5 = 0.80 each.
    RSI_final = 0.80.
    """
    results = {k: make_scr(k, StabilityStatus.STABLE, delta=0.005)
               for k in ("REP_1", "REP_2", "REP_3", "REP_4")}
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.rsi_raw == pytest.approx(0.80, abs=1e-10)
    assert rsi.rsi_final == pytest.approx(0.80, abs=1e-10)
    assert rsi.coverage_ratio == 1.0


# ---------------------------------------------------------------------------
# All INCONCLUSIVE -> RSI near 0.2
# ---------------------------------------------------------------------------


def test_rsi_all_inconclusive_very_wide_ci():
    """
    All INCONCLUSIVE with very wide CI (W_90 >> PROT) -> each S_k = 0.20.
    RSI_final should be 0.20 (or close) with full coverage.
    """
    # Wide CI: half-width = 0.1 >> PROT=0.01 -> ratio = 0.01/0.1 = 0.10 < 0.40 -> clamped to 0.40
    # S_k = 0.50 * 0.40 = 0.20
    wide_ci = (-0.1, 0.1)
    results = {
        "REP_1": make_scr("REP_1", StabilityStatus.INCONCLUSIVE, delta=0.005, ci_90=wide_ci),
        "REP_2": make_scr("REP_2", StabilityStatus.INCONCLUSIVE, delta=0.003, ci_90=wide_ci),
        "REP_3": make_scr("REP_3", StabilityStatus.INCONCLUSIVE, delta=0.004, ci_90=wide_ci),
        "REP_4": make_scr("REP_4", StabilityStatus.INCONCLUSIVE, delta=0.002, ci_90=wide_ci),
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.rsi_raw == pytest.approx(0.20, abs=1e-6)
    assert rsi.rsi_final == pytest.approx(0.20, abs=1e-6)
    assert rsi.coverage_ratio == 1.0
    assert rsi.has_directional_reversal is False
    assert rsi.qualitative_category in ("Unstable", "Representation-Sensitive")


def test_rsi_all_inconclusive_mid_width_ci():
    """
    INCONCLUSIVE with moderate CI (W_90 = PROT) -> ratio = 1.0 -> S_k = 0.50.
    RSI_final = 0.50.
    """
    mid_ci = (-0.010, 0.010)  # half-width = 0.010 == PROT -> ratio = 1.0
    results = {k: make_scr(k, StabilityStatus.INCONCLUSIVE, delta=0.003, ci_90=mid_ci)
               for k in ("REP_1", "REP_2", "REP_3", "REP_4")}
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.rsi_raw == pytest.approx(0.50, abs=1e-6)
    assert rsi.rsi_final == pytest.approx(0.50, abs=1e-6)


# ---------------------------------------------------------------------------
# Reversal present -> RSI capped at 0.30
# ---------------------------------------------------------------------------


def test_rsi_single_reversal_caps_at_030():
    """
    One DIRECTIONAL_REVERSAL among all-STABLE => raw score ~ 0.80, but cap applies.
    """
    results = {
        "REP_1": make_scr("REP_1", StabilityStatus.STABLE, delta=0.0),
        "REP_2": make_scr("REP_2", StabilityStatus.STABLE, delta=0.0),
        "REP_3": make_scr("REP_3", StabilityStatus.STABLE, delta=0.0),
        "REP_4": make_scr("REP_4", StabilityStatus.DIRECTIONAL_REVERSAL, delta=-0.025, is_rev=True),
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.has_directional_reversal is True
    assert rsi.reversal_penalty_applied is True
    assert rsi.rsi_final == pytest.approx(0.30, abs=1e-10)
    assert rsi.rsi_raw > 0.60


def test_rsi_reversal_cap_not_applied_when_already_low():
    """
    If the coverage-adjusted RSI is already <= 0.30 due to low coverage,
    reversal cap does NOT inflate it (reversal_penalty_applied = False even if reversal exists).
    """
    # Only 1 valid: 1 REVERSAL (S_k=0.0), k_expected=4
    # RSI_raw = 0.0, RSI_adjusted = 0.0 * 0.25 = 0.0 -> already <= 0.30
    results = {
        "REP_1": make_scr("REP_1", StabilityStatus.DIRECTIONAL_REVERSAL, delta=-0.030, is_rev=True),
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.has_directional_reversal is True
    assert rsi.reversal_penalty_applied is False  # No need to cap since already <= 0.30
    assert rsi.rsi_final == pytest.approx(0.0, abs=1e-10)


def test_rsi_all_reversals():
    """
    All 4 alternatives produce DIRECTIONAL_REVERSAL -> S_k = 0.0 for each.
    RSI_final = 0.0 (no inflation from cap needed).
    """
    results = {
        k: make_scr(k, StabilityStatus.DIRECTIONAL_REVERSAL, delta=-0.030, is_rev=True)
        for k in ("REP_1", "REP_2", "REP_3", "REP_4")
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.rsi_raw == pytest.approx(0.0, abs=1e-10)
    assert rsi.rsi_final == pytest.approx(0.0, abs=1e-10)
    assert rsi.has_directional_reversal is True
    assert rsi.reversal_penalty_applied is False
    assert rsi.qualitative_category == "Severe Instability / Reversal"


# ---------------------------------------------------------------------------
# k_valid < k_expected -> coverage penalty applied
# ---------------------------------------------------------------------------


def test_rsi_coverage_penalty_3_of_4():
    """
    3/4 representations valid, all STABLE at delta=0 (S_k=1.0).
    RSI_final = 1.0 * 0.75 = 0.75.
    """
    results = {
        "REP_1": make_scr("REP_1", StabilityStatus.STABLE, delta=0.0),
        "REP_2": make_scr("REP_2", StabilityStatus.STABLE, delta=0.0),
        "REP_3": make_scr("REP_3", StabilityStatus.STABLE, delta=0.0),
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.valid_representations_count == 3
    assert rsi.coverage_ratio == pytest.approx(0.75, abs=1e-10)
    assert rsi.rsi_raw == pytest.approx(1.0, abs=1e-10)
    assert rsi.rsi_final == pytest.approx(0.75, abs=1e-10)


def test_rsi_coverage_penalty_1_of_4():
    """
    1/4 representations valid, STABLE at delta=0 (S_k=1.0).
    RSI_final = 1.0 * 0.25 = 0.25.
    """
    results = {
        "REP_1": make_scr("REP_1", StabilityStatus.STABLE, delta=0.0),
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.valid_representations_count == 1
    assert rsi.coverage_ratio == pytest.approx(0.25, abs=1e-10)
    assert rsi.rsi_final == pytest.approx(0.25, abs=1e-10)


def test_rsi_coverage_penalty_does_not_boost():
    """
    Coverage ratio is capped at 1.0 even when k_valid > k_expected.
    """
    results = {k: make_scr(k, StabilityStatus.STABLE, delta=0.005)
               for k in ("REP_1", "REP_2", "REP_3", "REP_4", "REP_5", "REP_6")}
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.coverage_ratio == pytest.approx(1.0, abs=1e-10)
    assert rsi.rsi_final <= 1.0


# ---------------------------------------------------------------------------
# Empty input -> RSI = 0.0 (Unavailable)
# ---------------------------------------------------------------------------


def test_rsi_empty_dict():
    """Empty results dict -> coverage=0, final=0.0, Unavailable."""
    rsi = compute_rsi({}, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.valid_representations_count == 0
    assert rsi.coverage_ratio == 0.0
    assert rsi.rsi_final == 0.0
    assert rsi.qualitative_category == "Unavailable"


def test_rsi_all_invalid():
    """All INVALID results -> k_valid=0, RSI=0.0, Unavailable."""
    results = {k: make_scr(k, StabilityStatus.INVALID)
               for k in ("REP_1", "REP_2", "REP_3", "REP_4")}
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.valid_representations_count == 0
    assert rsi.rsi_final == 0.0
    assert rsi.qualitative_category == "Unavailable"


# ---------------------------------------------------------------------------
# Dimension sub-index routing via dimension_by_rep
# ---------------------------------------------------------------------------


def test_rsi_dimension_routing_explicit():
    """
    Explicitly map reps to dimensions and check sub-indices are computed correctly.
    """
    prot = 0.010
    results = {
        "REP_A": make_scr("REP_A", StabilityStatus.STABLE, delta=0.0),   # temporal -> S_k=1.0
        "REP_B": make_scr("REP_B", StabilityStatus.STABLE, delta=0.0),   # temporal -> S_k=1.0
        "REP_C": make_scr("REP_C", StabilityStatus.UNSTABLE, delta=0.025),  # spatial -> S_k=0.08
        "REP_D": make_scr("REP_D", StabilityStatus.UNSTABLE, delta=0.025),  # spatial -> S_k=0.08
    }
    dim_map = {
        "REP_A": "temporal_resolution",
        "REP_B": "temporal_resolution",
        "REP_C": "spatial_resolution",
        "REP_D": "spatial_resolution",
    }
    rsi = compute_rsi(results, prot_threshold=prot, total_expected_reps=4, dimension_by_rep=dim_map)

    # Temporal sub-index should be high (all STABLE), spatial sub-index should be low (all UNSTABLE)
    assert rsi.rsi_temporal is not None
    assert rsi.rsi_spatial is not None
    assert rsi.rsi_temporal > 0.9
    assert rsi.rsi_spatial < 0.2


def test_rsi_dimension_sampling_routing():
    """Sampling density sub-index is populated when reps are labelled accordingly."""
    prot = 0.010
    results = {
        "SAMP_1": make_scr("SAMP_1", StabilityStatus.STABLE, delta=0.002),
        "SAMP_2": make_scr("SAMP_2", StabilityStatus.STABLE, delta=0.003),
    }
    dim_map = {
        "SAMP_1": "sampling_density",
        "SAMP_2": "sampling_density",
    }
    rsi = compute_rsi(results, prot_threshold=prot, total_expected_reps=2, dimension_by_rep=dim_map)

    assert rsi.rsi_sampling is not None
    assert rsi.rsi_temporal is None
    assert rsi.rsi_spatial is None
    assert rsi.rsi_sampling > 0.60


# ---------------------------------------------------------------------------
# RSI final is always in [0.0, 1.0]
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("statuses,deltas", [
    (
        [StabilityStatus.STABLE] * 4,
        [0.0, 0.001, 0.005, 0.009],
    ),
    (
        [StabilityStatus.UNSTABLE] * 4,
        [0.012, 0.020, 0.050, 0.100],
    ),
    (
        [StabilityStatus.INCONCLUSIVE] * 4,
        [0.003, 0.005, 0.007, 0.009],
    ),
    (
        [StabilityStatus.DIRECTIONAL_REVERSAL, StabilityStatus.STABLE,
         StabilityStatus.INCONCLUSIVE, StabilityStatus.UNSTABLE],
        [-0.025, 0.002, 0.005, 0.015],
    ),
])
def test_rsi_final_always_in_bounds(statuses, deltas):
    """RSI_final must always be in [0.0, 1.0]."""
    keys = ["REP_1", "REP_2", "REP_3", "REP_4"]
    results = {}
    for k, s, d in zip(keys, statuses, deltas):
        is_rev = (s == StabilityStatus.DIRECTIONAL_REVERSAL)
        results[k] = make_scr(k, s, delta=d, is_rev=is_rev)
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)
    assert 0.0 <= rsi.rsi_final <= 1.0
