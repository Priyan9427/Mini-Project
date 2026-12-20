"""Targeted edge-case tests for RSI boundary conditions."""
import pytest

from oceanx.oceanx_engine.analysis.contracts import (
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.rsi import compute_rsi


def _make(alt_id: str, status: StabilityStatus, delta: float = 0.002,
          ci_90: tuple = (-0.001, 0.005), is_rev: bool = False) -> StabilityClassificationResult:
    return StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        delta_trend=delta,
        prot_threshold=0.010,
        status=status,
        paired_ci_90=ci_90,
        paired_ci_95=(ci_90[0] - 0.002, ci_90[1] + 0.002),
        tost_p_value=0.01 if status == StabilityStatus.STABLE else 0.15,
        is_directional_reversal=is_rev or (status == StabilityStatus.DIRECTIONAL_REVERSAL),
        justification=f"Mock {alt_id}:{status.value}",
    )


def test_rsi_all_stable_scores_near_one():
    """All-stable experiments with tiny delta should produce RSI close to 1.0."""
    results = {k: _make(k, StabilityStatus.STABLE, delta=0.0001)
               for k in ("REP_1", "REP_2", "REP_3", "REP_4")}
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.rsi_final > 0.99
    assert rsi.coverage_ratio == 1.0
    assert rsi.has_directional_reversal is False
    assert rsi.qualitative_category == "Robustly Stable"


def test_rsi_reversal_cap():
    """When a DIRECTIONAL_REVERSAL is present, rsi_final must be <= 0.30."""
    results = {
        "REP_1": _make("REP_1", StabilityStatus.STABLE, delta=0.0),
        "REP_2": _make("REP_2", StabilityStatus.STABLE, delta=0.0),
        "REP_3": _make("REP_3", StabilityStatus.STABLE, delta=0.0),
        "REP_4": _make("REP_4", StabilityStatus.DIRECTIONAL_REVERSAL, delta=-0.025, is_rev=True),
    }
    rsi = compute_rsi(results, prot_threshold=0.010, total_expected_reps=4)

    assert rsi.has_directional_reversal is True
    assert rsi.rsi_final <= 0.30
    assert rsi.reversal_penalty_applied is True
    assert rsi.rsi_raw > 0.60  # raw score was high before the cap


def test_rsi_coverage_penalty():
    """k_valid < k_expected should reduce RSI below the uncapped (full-coverage) value."""
    # Full coverage: 4/4 -> rsi_final = 1.0 * 1.0 = 1.0
    full = {k: _make(k, StabilityStatus.STABLE, delta=0.0)
            for k in ("REP_1", "REP_2", "REP_3", "REP_4")}
    rsi_full = compute_rsi(full, prot_threshold=0.010, total_expected_reps=4)

    # Partial coverage: 2/4 -> rsi_final = 1.0 * 0.5 = 0.50
    partial = {"REP_1": _make("REP_1", StabilityStatus.STABLE, delta=0.0),
               "REP_2": _make("REP_2", StabilityStatus.STABLE, delta=0.0)}
    rsi_partial = compute_rsi(partial, prot_threshold=0.010, total_expected_reps=4)

    assert rsi_full.rsi_final > rsi_partial.rsi_final
    assert rsi_partial.coverage_ratio == pytest.approx(0.50, abs=1e-10)
    assert rsi_partial.rsi_final == pytest.approx(0.50, abs=1e-10)


def test_rsi_invalid_prot_raises():
    """compute_rsi with prot_threshold <= 0 should raise ValueError."""
    results = {"REP_1": _make("REP_1", StabilityStatus.STABLE)}

    with pytest.raises(ValueError, match="prot_threshold"):
        compute_rsi(results, prot_threshold=0.0, total_expected_reps=4)

    with pytest.raises(ValueError, match="prot_threshold"):
        compute_rsi(results, prot_threshold=-0.005, total_expected_reps=4)
