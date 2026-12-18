"""
Case C Attribution Verification.

Tests that the interaction detection correctly handles:
1. MASKING_INTERACTION: combined UNSTABLE, individuals STABLE (original Case C)
2. Combined INCONCLUSIVE but individuals STABLE — no interaction flag (threshold)
3. Individual dimension also UNSTABLE — not a masking interaction
4. DIRECTIONAL_REVERSAL combined with STABLE individuals — masking interaction
5. No evidence configs provided — detection skipped gracefully
6. Single-dimension alternative in unresolved — not an interaction
7. Multi-dimension combined STABLE — no interaction (not a problem case)

Run with:
    python scripts/verify_case_c_attribution.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))

from oceanx.oceanx_engine.analysis.attribution import compute_multidimensional_attribution
from oceanx.oceanx_engine.analysis.contracts import StabilityClassificationResult, StabilityStatus


def _mock_result(alt_id: str, delta: float, status: StabilityStatus) -> StabilityClassificationResult:
    return StabilityClassificationResult(
        baseline_id="REP_0",
        alternative_id=alt_id,
        delta_trend=delta,
        prot_threshold=0.010,
        status=status,
        paired_ci_90=(delta - 0.004, delta + 0.004),
        paired_ci_95=(delta - 0.006, delta + 0.006),
        tost_p_value=0.01 if status == StabilityStatus.STABLE else 0.15,
        is_directional_reversal=(status == StabilityStatus.DIRECTIONAL_REVERSAL),
        justification="Verification fixture",
    )


class _MockConfig:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


def test_masking_interaction_detected(label: str = "Case C masking"):
    """Combined UNSTABLE, individuals STABLE → MASKING_INTERACTION."""
    results = {
        "REP_SUBDOMAIN": _mock_result("REP_SUBDOMAIN", 0.002, StabilityStatus.STABLE),
        "REP_COARSE": _mock_result("REP_COARSE", 0.0004, StabilityStatus.STABLE),
        "REP_COMBINED": _mock_result("REP_COMBINED", 0.025, StabilityStatus.UNSTABLE),
    }
    configs = {
        "REP_SUBDOMAIN": _MockConfig(bounding_box={"lat_min": 6, "lat_max": 14}),
        "REP_COARSE": _MockConfig(spatial_resolution=0.50),
        "REP_COMBINED": _MockConfig(
            bounding_box={"lat_min": 6, "lat_max": 14},
            spatial_resolution=0.50,
        ),
    }
    dim_by_rep = {"REP_SUBDOMAIN": "spatial_subdomain", "REP_COARSE": "spatial_resolution"}

    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep, evidence_configs=configs)

    assert len(attr.interaction_effects) == 1, f"{label}: expected 1 interaction, got {len(attr.interaction_effects)}"
    ie = attr.interaction_effects[0]
    assert ie.combined_rep_id == "REP_COMBINED"
    assert ie.interaction_type == "MASKING_INTERACTION"
    assert ie.combined_status == StabilityStatus.UNSTABLE
    assert set(ie.component_dimensions) == {"spatial_subdomain", "spatial_resolution"}
    print(f"  PASS: {label}")


def test_reversal_masking_interaction():
    """Combined DIRECTIONAL_REVERSAL, individuals STABLE → MASKING_INTERACTION."""
    results = {
        "REP_WINDOW": _mock_result("REP_WINDOW", 0.003, StabilityStatus.STABLE),
        "REP_SAMPLE": _mock_result("REP_SAMPLE", 0.001, StabilityStatus.STABLE),
        "REP_COMBINED": _mock_result("REP_COMBINED", -0.090, StabilityStatus.DIRECTIONAL_REVERSAL),
    }
    configs = {
        "REP_WINDOW": _MockConfig(temporal_windows=[{"start": "2022-01-01"}]),
        "REP_SAMPLE": _MockConfig(sampling_density=0.5),
        "REP_COMBINED": _MockConfig(
            temporal_windows=[{"start": "2022-01-01"}],
            sampling_density=0.5,
        ),
    }
    dim_by_rep = {"REP_WINDOW": "temporal_window", "REP_SAMPLE": "sampling_density"}

    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep, evidence_configs=configs)

    assert len(attr.interaction_effects) == 1
    ie = attr.interaction_effects[0]
    assert ie.combined_status == StabilityStatus.DIRECTIONAL_REVERSAL
    assert ie.interaction_type == "MASKING_INTERACTION"
    print(f"  PASS: directional-reversal masking interaction detected")


def test_inconclusive_combined_no_interaction():
    """Combined INCONCLUSIVE — not an interaction (threshold not exceeded)."""
    results = {
        "REP_SUBDOMAIN": _mock_result("REP_SUBDOMAIN", 0.002, StabilityStatus.STABLE),
        "REP_COARSE": _mock_result("REP_COARSE", 0.0004, StabilityStatus.STABLE),
        "REP_COMBINED": _mock_result("REP_COMBINED", 0.008, StabilityStatus.INCONCLUSIVE),
    }
    configs = {
        "REP_SUBDOMAIN": _MockConfig(bounding_box={"lat_min": 6, "lat_max": 14}),
        "REP_COARSE": _MockConfig(spatial_resolution=0.50),
        "REP_COMBINED": _MockConfig(
            bounding_box={"lat_min": 6, "lat_max": 14},
            spatial_resolution=0.50,
        ),
    }

    attr = compute_multidimensional_attribution(results, evidence_configs=configs)

    # INCONCLUSIVE combined should NOT be flagged as an interaction
    assert len(attr.interaction_effects) == 0, f"Expected no interactions for INCONCLUSIVE combined, got {len(attr.interaction_effects)}"
    print(f"  PASS: no interaction for INCONCLUSIVE combined result")


def test_individual_unstable_no_masking_interaction():
    """Combined UNSTABLE but individual also UNSTABLE — not a masking interaction."""
    results = {
        "REP_SUBDOMAIN": _mock_result("REP_SUBDOMAIN", 0.025, StabilityStatus.UNSTABLE),  # Individual also unstable
        "REP_COARSE": _mock_result("REP_COARSE", 0.0004, StabilityStatus.STABLE),
        "REP_COMBINED": _mock_result("REP_COMBINED", 0.030, StabilityStatus.UNSTABLE),
    }
    configs = {
        "REP_SUBDOMAIN": _MockConfig(bounding_box={"lat_min": 6, "lat_max": 14}),
        "REP_COARSE": _MockConfig(spatial_resolution=0.50),
        "REP_COMBINED": _MockConfig(
            bounding_box={"lat_min": 6, "lat_max": 14},
            spatial_resolution=0.50,
        ),
    }
    dim_by_rep = {"REP_SUBDOMAIN": "spatial_subdomain", "REP_COARSE": "spatial_resolution"}

    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep, evidence_configs=configs)

    # Individual dimension is also UNSTABLE — not a masking interaction
    assert len(attr.interaction_effects) == 0, f"Expected no interaction (individual also unstable), got {len(attr.interaction_effects)}"
    print(f"  PASS: no masking interaction when individual is also UNSTABLE")


def test_no_evidence_configs_no_interaction():
    """No evidence configs provided — interaction detection skipped gracefully."""
    results = {
        "REP_COMBINED": _mock_result("REP_COMBINED", 0.025, StabilityStatus.UNSTABLE),
    }
    # No configs → no dimension identification → no interaction detection

    attr = compute_multidimensional_attribution(results)  # No evidence_configs
    assert len(attr.interaction_effects) == 0
    print(f"  PASS: no crash when evidence_configs not provided")


def test_combined_stable_no_interaction():
    """Combined STABLE — no problem, no interaction to report."""
    results = {
        "REP_SUBDOMAIN": _mock_result("REP_SUBDOMAIN", 0.002, StabilityStatus.STABLE),
        "REP_COARSE": _mock_result("REP_COARSE", 0.0004, StabilityStatus.STABLE),
        "REP_COMBINED": _mock_result("REP_COMBINED", 0.0003, StabilityStatus.STABLE),
    }
    configs = {
        "REP_SUBDOMAIN": _MockConfig(bounding_box={"lat_min": 6, "lat_max": 14}),
        "REP_COARSE": _MockConfig(spatial_resolution=0.50),
        "REP_COMBINED": _MockConfig(
            bounding_box={"lat_min": 6, "lat_max": 14},
            spatial_resolution=0.50,
        ),
    }

    attr = compute_multidimensional_attribution(results, evidence_configs=configs)

    # STABLE combined — no interaction needed
    assert len(attr.interaction_effects) == 0
    print(f"  PASS: no interaction for STABLE combined result")


def test_unresolved_in_unresolved_reps():
    """Combined alternative is in unresolved_rep_ids (cannot be attributed)."""
    results = {
        "REP_SUBDOMAIN": _mock_result("REP_SUBDOMAIN", 0.002, StabilityStatus.STABLE),
        "REP_COMBINED": _mock_result("REP_COMBINED", 0.025, StabilityStatus.UNSTABLE),
    }
    configs = {
        "REP_SUBDOMAIN": _MockConfig(bounding_box={"lat_min": 6, "lat_max": 14}),
        "REP_COMBINED": _MockConfig(
            bounding_box={"lat_min": 6, "lat_max": 14},
            spatial_resolution=0.50,
        ),
    }
    dim_by_rep = {"REP_SUBDOMAIN": "spatial_subdomain"}

    attr = compute_multidimensional_attribution(results, dimension_by_rep=dim_by_rep, evidence_configs=configs)

    # REP_COMBINED should be in unresolved (cannot attribute to single dimension)
    assert "REP_COMBINED" in attr.unresolved_rep_ids
    # Interaction should be detected since REP_COMBINED has 2 changed dimensions
    assert len(attr.interaction_effects) == 1
    print(f"  PASS: combined alternative correctly appears in unresolved_rep_ids and interaction detected")


if __name__ == "__main__":
    print("=" * 60)
    print("Case C Attribution Verification")
    print("=" * 60)
    print()

    tests = [
        test_masking_interaction_detected,
        test_reversal_masking_interaction,
        test_inconclusive_combined_no_interaction,
        test_individual_unstable_no_masking_interaction,
        test_no_evidence_configs_no_interaction,
        test_combined_stable_no_interaction,
        test_unresolved_in_unresolved_reps,
    ]

    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            print(f"  FAIL [{t.__name__}]: {e}")
            failed += 1
        except Exception as e:
            print(f"  ERROR [{t.__name__}]: {type(e).__name__}: {e}")
            failed += 1

    print()
    print(f"Results: {passed} passed, {failed} failed")
    if failed == 0:
        print("ALL CASE C INTERACTION PATTERNS VERIFIED")
    else:
        print("FAILURES DETECTED — investigate before shipping")
        sys.exit(1)
