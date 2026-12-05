"""Scientific regression matrix executed through the production pipeline.

Tier 1 runs on every test invocation. Tier 2 scenarios are seeded scientific
regressions whose total runtime is a few seconds; they carry the
``benchmark_tier2`` marker so they can be selected or deselected explicitly.
Nothing here writes committed evidence or touches production data.
"""

from __future__ import annotations

import pytest

from oceanx.benchmarks import scenarios as sc
from oceanx.benchmarks.reproducibility import Tier, ValidationStatus, run_benchmark

TIER1_SPECS = sc.specs_for_tier(Tier.TIER_1)
TIER2_SPECS = sc.specs_for_tier(Tier.TIER_2)


@pytest.mark.parametrize("spec", TIER1_SPECS, ids=lambda s: s.benchmark_id)
def test_tier1_benchmarks_pass(spec):
    result = run_benchmark(spec, sc.IMPLEMENTATIONS[spec.benchmark_id])
    assert result.validation_status == ValidationStatus.PASSED, [
        (c.criterion_id, c.detail) for c in result.failed_criteria
    ]
    assert result.execution_metadata.runtime_within_budget, (
        f"{spec.benchmark_id} exceeded {spec.runtime_budget_seconds}s budget"
    )


@pytest.mark.benchmark_tier2
@pytest.mark.parametrize("spec", TIER2_SPECS, ids=lambda s: s.benchmark_id)
def test_tier2_benchmarks_pass(spec):
    result = run_benchmark(spec, sc.IMPLEMENTATIONS[spec.benchmark_id])
    assert result.validation_status == ValidationStatus.PASSED, [
        (c.criterion_id, c.detail) for c in result.failed_criteria
    ]
    assert result.execution_metadata.runtime_within_budget, (
        f"{spec.benchmark_id} exceeded {spec.runtime_budget_seconds}s budget"
    )


@pytest.mark.parametrize(
    "spec", TIER1_SPECS + TIER2_SPECS, ids=lambda s: s.benchmark_id
)
def test_benchmark_fingerprint_is_stable_across_runs(spec):
    first = run_benchmark(spec, sc.IMPLEMENTATIONS[spec.benchmark_id])
    second = run_benchmark(spec, sc.IMPLEMENTATIONS[spec.benchmark_id])
    assert first.reproducibility_fingerprint == second.reproducibility_fingerprint, (
        f"{spec.benchmark_id} is not reproducible: "
        f"{first.reproducibility_fingerprint} != {second.reproducibility_fingerprint}"
    )


def test_calibration_gate_is_reproduced_as_failing():
    """The known Type I failure must never be silently accepted."""
    spec = sc.SPEC_BY_ID["T2-CALIBRATION-GATE-REPRODUCTION"]
    result = run_benchmark(spec, sc.IMPLEMENTATIONS[spec.benchmark_id])
    assert result.validation_status == ValidationStatus.PASSED
    payload = result.payload
    assert payload["gate_status"] == "FAIL"
    assert payload["n_rejected"] == 60
    assert payload["n_evaluated"] == 3982
    assert payload["observed_type_i_error"] > 0.015
    assert payload["wilson_ci_95"][0] < 0.015 < payload["wilson_ci_95"][1]
    assert payload["master_seed_from_holdout_results"] == 20261125


def test_cross_cadence_regeneration_preserves_inconclusive_semantics():
    spec = sc.SPEC_BY_ID["T2-CROSS-CADENCE-INCONCLUSIVE"]
    result = run_benchmark(spec, sc.IMPLEMENTATIONS[spec.benchmark_id])
    assert result.validation_status == ValidationStatus.PASSED
    assert result.payload["selected_uncertainty_method"] == "independent"
    assert result.payload["status"] == "INCONCLUSIVE"


def test_phase7_decision_regeneration_has_no_status_mismatch():
    for benchmark_id in (
        "T2-PHASE7.3-DECISION-REGEN",
        "T2-PHASE7.4-DECISION-REGEN",
    ):
        spec = sc.SPEC_BY_ID[benchmark_id]
        result = run_benchmark(spec, sc.IMPLEMENTATIONS[benchmark_id])
        assert result.validation_status == ValidationStatus.PASSED, [
            (c.criterion_id, c.detail) for c in result.failed_criteria
        ]
        assert result.payload["regenerated"]["status_mismatch_count"] == 0


@pytest.mark.benchmark_tier3
def test_tier3_is_blocked_without_explicit_opt_in():
    spec = sc.SPEC_BY_ID["T3-CALIBRATION-FULL-REGEN"]
    result = run_benchmark(spec, sc.IMPLEMENTATIONS[spec.benchmark_id])
    assert result.validation_status == ValidationStatus.BLOCKED
    assert "opt-in" in result.payload["blocked_reason"]
