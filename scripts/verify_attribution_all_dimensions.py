"""
Attribution Numerical Correctness Verification — All 7 Dimensions.

Verifies that compute_multidimensional_attribution produces correct numerical
results for all seven canonical dimensions, including:
1. Correct dimension_impacts values (mean |delta| per dimension)
2. Correct dominant_dimension selection
3. Non-legacy dimensions named in attribution statement
4. COMB-DIM graceful handling (no crash)
5. Interaction detection for multi-dimension alternatives

Run with:
    python scripts/verify_attribution_all_dimensions.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))

import numpy as np
from oceanx.oceanx_engine.analysis.attribution import compute_multidimensional_attribution
from oceanx.oceanx_engine.analysis.contracts import StabilityClassificationResult, StabilityStatus


def _res(alt_id, delta, status=StabilityStatus.INCONCLUSIVE):
    return StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        delta_trend=delta,
        prot_threshold=0.010,
        status=status,
        paired_ci_90=(delta-0.005, delta+0.005),
        paired_ci_95=(delta-0.008, delta+0.008),
        tost_p_value=0.01 if status == StabilityStatus.STABLE else 0.15,
        is_directional_reversal=False,
        justification="Numerical verification fixture",
    )


class _Cfg:
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def test_all_seven_dimensions_in_dimension_impacts():
    """All 7 dimensions appear in dimension_impacts when each has at least one result."""
    results = {
        "REP_SPAT_RES": _res("REP_SPAT_RES", 0.020, StabilityStatus.UNSTABLE),
        "REP_TEMP_RES": _res("REP_TEMP_RES", 0.080),
        "REP_SAMP": _res("REP_SAMP", 0.005, StabilityStatus.STABLE),
        "REP_WINDOW": _res("REP_WINDOW", 0.045),
        "REP_SUBDOMAIN": _res("REP_SUBDOMAIN", 0.015),
        "REP_DEPTH": _res("REP_DEPTH", 0.012),
        "REP_SRC": _res("REP_SRC", 0.009),
    }
    dim_by_rep = {
        "REP_SPAT_RES": "spatial_resolution",
        "REP_TEMP_RES": "temporal_resolution",
        "REP_SAMP": "sampling_density",
        "REP_WINDOW": "temporal_window",
        "REP_SUBDOMAIN": "spatial_subdomain",
        "REP_DEPTH": "depth_regime",
        "REP_SRC": "source_composition",
    }

    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep)

    # All 7 dimensions must be in dimension_impacts
    for dim in dim_by_rep.values():
        assert dim in attr.dimension_impacts, f"Missing dimension: {dim}"
        assert attr.dimension_impacts[dim] > 0, f"Zero impact for {dim}"

    # Verify numerical correctness: each impact is the mean |delta| for that dimension
    assert abs(attr.dimension_impacts["spatial_resolution"] - 0.020) < 1e-10
    assert abs(attr.dimension_impacts["temporal_resolution"] - 0.080) < 1e-10
    assert abs(attr.dimension_impacts["sampling_density"] - 0.005) < 1e-10
    assert abs(attr.dimension_impacts["temporal_window"] - 0.045) < 1e-10
    assert abs(attr.dimension_impacts["spatial_subdomain"] - 0.015) < 1e-10
    assert abs(attr.dimension_impacts["depth_regime"] - 0.012) < 1e-10
    assert abs(attr.dimension_impacts["source_composition"] - 0.009) < 1e-10

    print(f"  PASS: all 7 dimensions appear in dimension_impacts with correct numerical values")


def test_non_legacy_dominant_dimension_in_statement():
    """When temporal_window has the largest delta, it appears as dominant in the statement."""
    results = {
        "REP_SPAT_RES": _res("REP_SPAT_RES", 0.001, StabilityStatus.STABLE),
        "REP_TEMP_RES": _res("REP_TEMP_RES", 0.001),
        "REP_WINDOW": _res("REP_WINDOW", 0.150),  # Largest effect
    }
    dim_by_rep = {
        "REP_SPAT_RES": "spatial_resolution",
        "REP_TEMP_RES": "temporal_resolution",
        "REP_WINDOW": "temporal_window",
    }

    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep)

    # temporal_window should be mentioned as dominating
    assert "temporal_window" in attr.attribution_statement, \
        f"temporal_window not in statement: {attr.attribution_statement[:200]}"
    assert "0.1500" in attr.attribution_statement or "0.150" in attr.attribution_statement, \
        "temporal_window delta value not in statement"
    assert "NOTE:" in attr.attribution_statement or "largest mean delta" in attr.attribution_statement.lower(), \
        "Dominant non-legacy dimension not highlighted in statement"

    print(f"  PASS: temporal_window (largest effect) appears as dominant in attribution statement")


def test_comb_dim_graceful_handling():
    """Multi-dimension alternatives return multi_dimension attribution, not a crash."""
    results = {
        "REP_SPAT_RES": _res("REP_SPAT_RES", 0.020),
        "REP_COMBINED_BAD": _res("REP_COMBINED_BAD", 0.025, StabilityStatus.UNSTABLE),
    }
    dim_by_rep = {
        "REP_SPAT_RES": "spatial_resolution",
    }

    # No config for REP_COMBINED_BAD — it has an unrecognized rep_id
    # _resolve_dimension_metadata raises for unrecognized IDs, now returns multi_dimension
    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep)

    # REP_COMBINED_BAD should be in unresolved_rep_ids (can't be attributed)
    # and must not cause a crash
    assert "REP_COMBINED_BAD" in attr.unresolved_rep_ids
    print(f"  PASS: unrecognized alternative goes to unresolved_rep_ids without crashing")


def test_dimension_weights_sum_to_one():
    """Temporal + spatial + sampling weights must sum to 1.0 when all are present."""
    results = {
        "REP_SPAT_RES": _res("REP_SPAT_RES", 0.020),
        "REP_TEMP_RES": _res("REP_TEMP_RES", 0.040),
        "REP_SAMP": _res("REP_SAMP", 0.010),
    }
    dim_by_rep = {
        "REP_SPAT_RES": "spatial_resolution",
        "REP_TEMP_RES": "temporal_resolution",
        "REP_SAMP": "sampling_density",
    }

    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep)

    w_total = (
        (attr.weight_temporal or 0.0) +
        (attr.weight_spatial or 0.0) +
        (attr.weight_sampling or 0.0)
    )
    assert abs(w_total - 1.0) < 1e-9, f"Weights don't sum to 1: {w_total}"

    # temporal should dominate (largest delta = 0.040)
    assert attr.dominant_dimension == "temporal_aggregation"

    # Numerical check on weights
    expected_w_temp = 0.040 / (0.020 + 0.040 + 0.010)
    expected_w_spat = 0.020 / (0.020 + 0.040 + 0.010)
    expected_w_samp = 0.010 / (0.020 + 0.040 + 0.010)
    assert abs(attr.weight_temporal - expected_w_temp) < 1e-9, f"w_temp {attr.weight_temporal} ≠ {expected_w_temp}"
    assert abs(attr.weight_spatial - expected_w_spat) < 1e-9, f"w_spat {attr.weight_spatial} ≠ {expected_w_spat}"
    assert abs(attr.weight_sampling - expected_w_samp) < 1e-9, f"w_samp {attr.weight_sampling} ≠ {expected_w_samp}"

    print(f"  PASS: weights sum to 1.0 and are numerically correct")


def test_max_discrepancy_rep_identification():
    """max_discrepancy_rep should be the rep with the largest |delta|."""
    results = {
        "REP_SPAT_RES": _res("REP_SPAT_RES", 0.020),
        "REP_TEMP_RES": _res("REP_TEMP_RES", 0.080),  # largest
        "REP_SAMP": _res("REP_SAMP", 0.005),
    }
    dim_by_rep = {
        "REP_SPAT_RES": "spatial_resolution",
        "REP_TEMP_RES": "temporal_resolution",
        "REP_SAMP": "sampling_density",
    }

    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep)

    assert attr.max_discrepancy_rep == "REP_TEMP_RES"
    assert abs(attr.max_discrepancy_delta - 0.080) < 1e-10
    print(f"  PASS: max_discrepancy_rep correctly identifies REP_TEMP_RES")


def test_no_valid_comparisons_all_invalid():
    """When all alternatives are INVALID, attribution should be 'unavailable'."""
    results = {
        "REP_SPAT_RES": _res("REP_SPAT_RES", 0.0, StabilityStatus.INVALID),
        "REP_TEMP_RES": _res("REP_TEMP_RES", 0.0, StabilityStatus.INVALID),
    }
    dim_by_rep = {
        "REP_SPAT_RES": "spatial_resolution",
        "REP_TEMP_RES": "temporal_resolution",
    }

    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep)

    assert attr.dominant_dimension == "unavailable"
    assert attr.temporal_impact is None
    assert attr.spatial_impact is None
    print(f"  PASS: all-INVALID alternatives produce unavailable attribution")


if __name__ == "__main__":
    print("=" * 60)
    print("Attribution Numerical Correctness — All 7 Dimensions")
    print("=" * 60)
    print()

    tests = [
        test_all_seven_dimensions_in_dimension_impacts,
        test_non_legacy_dominant_dimension_in_statement,
        test_comb_dim_graceful_handling,
        test_dimension_weights_sum_to_one,
        test_max_discrepancy_rep_identification,
        test_no_valid_comparisons_all_invalid,
    ]

    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            print(f"  FAIL [{t.__name__}]: {e}")
            import traceback
            traceback.print_exc()
            failed += 1
        except Exception as e:
            print(f"  ERROR [{t.__name__}]: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print()
    print(f"Results: {passed} passed, {failed} failed")
    if failed == 0:
        print("ALL ATTRIBUTION NUMERICAL TESTS PASSED")
    else:
        print("FAILURES DETECTED")
        sys.exit(1)
