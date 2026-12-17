"""
Unit Tests for Multidimensional Representation Finding Discrepancy Attribution.

Covers:
1. Temporal-dominant sensitivity (REP_1, REP_2 have large deviations; REP_3, REP_4 near zero).
2. Spatial-dominant sensitivity (REP_3, REP_4 have large deviations; REP_1, REP_2 near zero).
3. Co-equal / balanced sensitivity.
4. Single-representation failure within a dimension (mean preserves valid data without zero drag).
5. Dimension completely missing (e.g. spatial missing -> temporal dominant, spatial None).
6. Zero deviations across all representations.
7. Non-causal caveats and deterministic reproducibility.
"""

import numpy as np
import pytest

from oceanx.oceanx_engine.analysis.attribution import (
    attribute_representation_effect,
    compute_multidimensional_attribution,
)
from oceanx.oceanx_engine.analysis.contracts import (
    StabilityClassificationResult,
    StabilityStatus,
)


def mock_res(alt_id: str, delta: float, status: StabilityStatus = StabilityStatus.STABLE) -> StabilityClassificationResult:
    return StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        delta_trend=delta,
        prot_threshold=0.010,
        status=status,
        paired_ci_90=(delta - 0.002, delta + 0.002),
        paired_ci_95=(delta - 0.003, delta + 0.003),
        tost_p_value=0.01 if status == StabilityStatus.STABLE else 0.15,
        is_directional_reversal=(status == StabilityStatus.DIRECTIONAL_REVERSAL),
        justification="Mock attribution fixture",
    )


def test_attribution_temporal_dominant():
    """Temporal deltas = 0.020, 0.024; Spatial deltas = 0.002, 0.002 -> Temporal dominant."""
    results = {
        "REP_1": mock_res("REP_1", 0.020, StabilityStatus.UNSTABLE),
        "REP_2": mock_res("REP_2", 0.024, StabilityStatus.UNSTABLE),
        "REP_3": mock_res("REP_3", 0.002, StabilityStatus.STABLE),
        "REP_4": mock_res("REP_4", 0.002, StabilityStatus.STABLE),
    }

    attr = compute_multidimensional_attribution(results)

    assert attr.dominant_dimension == "temporal_aggregation"
    assert attr.temporal_impact == pytest.approx(0.022, abs=1e-5)
    assert attr.spatial_impact == pytest.approx(0.002, abs=1e-5)
    assert attr.weight_temporal > 0.90
    assert attr.max_discrepancy_rep == "REP_2"
    assert "TEMPORAL AGGREGATION" in attr.attribution_statement


def test_attribution_spatial_dominant():
    """Temporal deltas = 0.001, 0.002; Spatial deltas = 0.018, 0.022 -> Spatial dominant."""
    results = {
        "REP_1": mock_res("REP_1", 0.001, StabilityStatus.STABLE),
        "REP_2": mock_res("REP_2", 0.002, StabilityStatus.STABLE),
        "REP_3": mock_res("REP_3", 0.018, StabilityStatus.UNSTABLE),
        "REP_4": mock_res("REP_4", 0.022, StabilityStatus.UNSTABLE),
    }

    attr = compute_multidimensional_attribution(results)

    assert attr.dominant_dimension == "spatial_coarsening"
    assert attr.spatial_impact == pytest.approx(0.020, abs=1e-5)
    assert attr.temporal_impact == pytest.approx(0.0015, abs=1e-5)
    assert attr.weight_spatial > 0.90
    assert attr.max_discrepancy_rep == "REP_4"
    assert "SPATIAL COARSENING" in attr.attribution_statement


def test_attribution_co_equal():
    """Temporal deltas = 0.005, 0.005; Spatial deltas = 0.005, 0.005 -> Co-equal."""
    results = {
        "REP_1": mock_res("REP_1", 0.005),
        "REP_2": mock_res("REP_2", 0.005),
        "REP_3": mock_res("REP_3", 0.005),
        "REP_4": mock_res("REP_4", 0.005),
    }

    attr = compute_multidimensional_attribution(results)

    assert attr.dominant_dimension == "co_equal"
    assert attr.weight_temporal == pytest.approx(0.50, abs=1e-3)
    assert attr.weight_spatial == pytest.approx(0.50, abs=1e-3)


def test_attribution_missing_representation_no_zero_drag():
    """
    REP_1 has delta = 0.010; REP_2 failed (INVALID).
    Temporal impact must be 0.010, NOT (0.010 + 0) / 2 = 0.005!
    """
    results = {
        "REP_1": mock_res("REP_1", 0.010),
        "REP_2": mock_res("REP_2", float("nan"), StabilityStatus.INVALID),
        "REP_3": mock_res("REP_3", 0.002),
        "REP_4": mock_res("REP_4", 0.002),
    }

    attr = compute_multidimensional_attribution(results)

    assert attr.temporal_impact == pytest.approx(0.010, abs=1e-5)
    assert attr.temporal_reps_evaluated == ["REP_1"]


def test_attribution_all_spatial_failed():
    """All spatial reps failed -> spatial_impact is None, dominant is temporal_aggregation."""
    results = {
        "REP_1": mock_res("REP_1", 0.005),
        "REP_2": mock_res("REP_2", 0.007),
        "REP_3": mock_res("REP_3", 0.0, StabilityStatus.INVALID),
        "REP_4": mock_res("REP_4", 0.0, StabilityStatus.INVALID),
    }

    attr = compute_multidimensional_attribution(results)

    assert attr.spatial_impact is None
    assert attr.weight_spatial is None
    assert attr.temporal_impact == pytest.approx(0.006, abs=1e-5)
    assert attr.dominant_dimension == "temporal_aggregation"


def test_attribution_all_failed():
    """All reps invalid -> dominant is 'unavailable'."""
    results = {
        "REP_1": mock_res("REP_1", 0.0, StabilityStatus.INVALID),
    }

    attr = compute_multidimensional_attribution(results)

    assert attr.dominant_dimension == "unavailable"
    assert attr.temporal_impact is None
    assert attr.spatial_impact is None


def test_attribution_zero_deviations():
    """All deltas = 0.0 -> weights 0.50, dominant co_equal."""
    results = {
        "REP_1": mock_res("REP_1", 0.0),
        "REP_2": mock_res("REP_2", 0.0),
        "REP_3": mock_res("REP_3", 0.0),
        "REP_4": mock_res("REP_4", 0.0),
    }

    attr = compute_multidimensional_attribution(results)

    assert attr.temporal_impact == 0.0
    assert attr.spatial_impact == 0.0
    assert attr.weight_temporal == 0.50
    assert attr.weight_spatial == 0.50
    assert attr.dominant_dimension == "co_equal"


def test_attribution_determinism():
    """Repeated calls produce identical attribution statements and weights."""
    results = {
        "REP_1": mock_res("REP_1", 0.012),
        "REP_2": mock_res("REP_2", 0.015),
        "REP_3": mock_res("REP_3", 0.003),
        "REP_4": mock_res("REP_4", 0.004),
    }

    a1 = compute_multidimensional_attribution(results)
    a2 = compute_multidimensional_attribution(results)

    assert a1.temporal_impact == a2.temporal_impact
    assert a1.spatial_impact == a2.spatial_impact
    assert a1.weight_temporal == a2.weight_temporal
    assert a1.attribution_statement == a2.attribution_statement


def test_statement_is_associational_and_flags_differences_below_the_margin():
    """Synthetic Case C: a 100% share of a negligible difference must not read as a cause."""
    attr = compute_multidimensional_attribution({"REP_3": mock_res("REP_3", -0.0012)})
    text = attr.attribution_statement
    assert "driven by" not in text
    assert "do not show a cause" in text
    assert "combined changes is not assessed" in text
    assert "below the 0.010 °C/yr margin" in text


def test_statement_omits_the_margin_warning_when_a_difference_exceeds_it():
    attr = compute_multidimensional_attribution(
        {"REP_1": mock_res("REP_1", 0.020, StabilityStatus.UNSTABLE), "REP_3": mock_res("REP_3", 0.002)}
    )
    assert "below the 0.010" not in attr.attribution_statement


def test_statement_names_dimensions_left_out_of_the_shares():
    """A window change above the margin must not be hidden behind small cadence and grid shares."""
    attr = compute_multidimensional_attribution(
        {
            "REP_1": mock_res("REP_1", 0.001, StabilityStatus.INCONCLUSIVE),
            "REP_3": mock_res("REP_3", 0.0001),
            "ALT_WINDOW": mock_res("ALT_WINDOW", 0.150, StabilityStatus.INCONCLUSIVE),
        },
        dimension_by_rep={"ALT_WINDOW": "temporal_window"},
    )
    text = attr.attribution_statement
    assert "Not included in the shares: temporal_window (mean 0.1500" in text
    assert "Every dimension" not in text
    assert "The means behind these shares are all below the 0.010" in text
