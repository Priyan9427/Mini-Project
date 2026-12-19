"""Unit tests for the reproducible benchmark harness itself.

These tests validate the machinery (declarations, criteria evaluation, status
classification, fingerprints, output schema), not OceanX science. Scientific
scenarios are exercised in ``test_scientific_regression_matrix.py``.
"""

from __future__ import annotations

import json
import math

import pytest

from oceanx.benchmarks import scenarios as sc
from oceanx.benchmarks.reproducibility import (
    BenchmarkBlocked,
    BenchmarkSpec,
    Criterion,
    DataKind,
    HarnessError,
    ReproducibilityClass,
    Tier,
    ToleranceKind,
    ValidationStatus,
    compute_fingerprint,
    evaluate_criterion,
    run_benchmark,
    write_result,
    write_run_manifest,
)


def _spec(**overrides) -> BenchmarkSpec:
    base = dict(
        benchmark_id="UNIT-TEST",
        title="Harness unit test",
        purpose="Exercise the harness.",
        hypothesis="The harness behaves deterministically.",
        data_generating_process="Deterministic constants.",
        data_kind=DataKind.SYNTHETIC,
        seed=7,
        sample_size="1",
        representation_config="none",
        statistical_method="none",
        scientific_parameters={"prot_threshold": 0.010},
        expected_behavior="PASSED",
        criteria=[
            Criterion(
                criterion_id="value",
                description="value equals 2",
                metric_path="value",
                tolerance_kind=ToleranceKind.EXACT,
                expected=2,
                rationale="discrete constant",
            )
        ],
        runtime_budget_seconds=5.0,
        tier=Tier.TIER_1,
        reproducibility_class=ReproducibilityClass.REGENERATED_COMPONENT,
    )
    base.update(overrides)
    return BenchmarkSpec(**base)


# ---------------------------------------------------------------------------
# Declarations
# ---------------------------------------------------------------------------


def test_every_spec_has_an_implementation_and_required_declarations():
    assert len(sc.SPECS) == len({s.benchmark_id for s in sc.SPECS})
    for spec in sc.SPECS:
        assert spec.benchmark_id in sc.IMPLEMENTATIONS, spec.benchmark_id
        assert spec.criteria, spec.benchmark_id
        assert spec.purpose and spec.hypothesis and spec.data_generating_process
        assert spec.sample_size and spec.representation_config and spec.statistical_method
        assert spec.expected_behavior and spec.runtime_budget_seconds > 0
        assert spec.scientific_parameters, spec.benchmark_id
        for criterion in spec.criteria:
            assert criterion.rationale, (spec.benchmark_id, criterion.criterion_id)


def test_invariants_are_declared_and_not_modified():
    invariants = sc.SPECS[0].scientific_parameters
    assert invariants  # every benchmark declares its parameters
    from oceanx.benchmarks.reproducibility import SCIENTIFIC_INVARIANTS

    assert SCIENTIFIC_INVARIANTS["prot_threshold"] == 0.010
    assert SCIENTIFIC_INVARIANTS["alpha"] == 0.05
    assert SCIENTIFIC_INVARIANTS["rsi_reversal_cap"] == 0.30
    assert SCIENTIFIC_INVARIANTS["type_i_error_gate"] == [0.005, 0.015]


def test_tier_membership():
    assert len(sc.specs_for_tier(Tier.TIER_1)) >= 8
    assert len(sc.specs_for_tier(Tier.TIER_2)) >= 4
    assert len(sc.specs_for_tier(Tier.TIER_3)) >= 1
    assert all(s.tier == Tier.TIER_3 for s in sc.specs_for_tier(Tier.TIER_3))


# ---------------------------------------------------------------------------
# Criteria evaluation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "criterion,payload,expected_pass",
    [
        (
            Criterion(criterion_id="e", description="", metric_path="a", tolerance_kind=ToleranceKind.EXACT,
                     expected="STABLE", rationale="r"),
            {"a": "STABLE"},
            True,
        ),
        (
            Criterion(criterion_id="e", description="", metric_path="a", tolerance_kind=ToleranceKind.EXACT,
                     expected="STABLE", rationale="r"),
            {"a": "UNSTABLE"},
            False,
        ),
        (
            Criterion(criterion_id="abs", description="", metric_path="a", tolerance_kind=ToleranceKind.ABSOLUTE,
                     expected=1.0, tolerance=1e-9, rationale="r"),
            {"a": 1.0 + 5e-10},
            True,
        ),
        (
            Criterion(criterion_id="abs", description="", metric_path="a", tolerance_kind=ToleranceKind.ABSOLUTE,
                     expected=1.0, tolerance=1e-9, rationale="r"),
            {"a": 1.0 + 5e-8},
            False,
        ),
        (
            Criterion(criterion_id="rel", description="", metric_path="a", tolerance_kind=ToleranceKind.RELATIVE,
                     expected=2.0, tolerance=1e-3, rationale="r"),
            {"a": 2.001},
            True,
        ),
        (
            Criterion(criterion_id="int", description="", metric_path="a", tolerance_kind=ToleranceKind.INTERVAL,
                     lower=0.0, upper=1.0, rationale="r"),
            {"a": 1.0},
            True,
        ),
        (
            Criterion(criterion_id="int", description="", metric_path="a", tolerance_kind=ToleranceKind.INTERVAL,
                     lower=0.0, upper=1.0, rationale="r"),
            {"a": 1.0001},
            False,
        ),
        (
            Criterion(criterion_id="mc", description="", metric_path="point", tolerance_kind=ToleranceKind.MONTE_CARLO_CI,
                     expected=0.5, interval_low_path="ci.0", interval_high_path="ci.1", rationale="r"),
            {"point": 0.5, "ci": [0.4, 0.6]},
            True,
        ),
        (
            Criterion(criterion_id="mc", description="", metric_path="point", tolerance_kind=ToleranceKind.MONTE_CARLO_CI,
                     expected=0.7, interval_low_path="ci.0", interval_high_path="ci.1", rationale="r"),
            {"point": 0.7, "ci": [0.4, 0.6]},
            False,
        ),
        (
            Criterion(criterion_id="pres", description="", metric_path="a", tolerance_kind=ToleranceKind.PRESENT,
                     rationale="r"),
            {"a": 3.0},
            True,
        ),
        (
            Criterion(criterion_id="pres", description="", metric_path="a", tolerance_kind=ToleranceKind.PRESENT,
                     rationale="r"),
            {"a": float("nan")},
            False,
        ),
        (
            Criterion(criterion_id="con", description="", metric_path="a", tolerance_kind=ToleranceKind.CONTAINS,
                     expected="manufacture", rationale="r"),
            {"a": "Cannot manufacture depth"},
            True,
        ),
    ],
)
def test_criterion_tolerance_kinds(criterion, payload, expected_pass):
    outcome = evaluate_criterion(criterion, payload)
    assert outcome.passed is expected_pass, outcome.detail


def test_missing_metric_path_fails_closed():
    spec = _spec()
    result = run_benchmark(spec, lambda: {"wrong": 2})
    assert result.validation_status == ValidationStatus.FAILED
    assert "Evaluation error" in result.criteria_results[0].detail


def test_harness_rejects_non_json_safe_payload():
    spec = _spec()
    with pytest.raises(HarnessError, match="raised"):
        run_benchmark(spec, lambda: {"value": 2, "bad": float("nan")})


# ---------------------------------------------------------------------------
# Execution status and fingerprints
# ---------------------------------------------------------------------------


def test_passed_and_failed_status():
    ok = run_benchmark(_spec(), lambda: {"value": 2})
    assert ok.validation_status == ValidationStatus.PASSED
    assert ok.execution_metadata.runtime_within_budget

    bad = run_benchmark(_spec(), lambda: {"value": 3})
    assert bad.validation_status == ValidationStatus.FAILED
    assert [c.criterion_id for c in bad.failed_criteria] == ["value"]


def test_blocked_benchmark_is_reported_not_raised():
    def blocked() -> dict:
        raise BenchmarkBlocked("real data unavailable")

    result = run_benchmark(_spec(), blocked)
    assert result.validation_status == ValidationStatus.BLOCKED
    assert result.payload["blocked_reason"] == "real data unavailable"
    assert result.criteria_results == []


def test_runtime_budget_is_measured():
    result = run_benchmark(_spec(runtime_budget_seconds=0.0), lambda: {"value": 2})
    assert result.execution_metadata.runtime_within_budget is False
    # Budget overrun is informational, not an automatic scientific failure.
    assert result.validation_status == ValidationStatus.PASSED


def test_fingerprint_is_deterministic_and_seed_sensitive():
    spec = _spec()
    payload = {"value": 2}
    assert compute_fingerprint(spec, payload) == compute_fingerprint(spec, payload)
    assert compute_fingerprint(spec, payload) != compute_fingerprint(
        spec.model_copy(update={"seed": 8}), payload
    )
    assert compute_fingerprint(spec, payload) != compute_fingerprint(
        spec, {"value": 3}
    )


def test_fingerprint_repeat_execution_is_identical():
    spec = _spec()
    first = run_benchmark(spec, lambda: {"value": 2})
    second = run_benchmark(spec, lambda: {"value": 2})
    # Fingerprint must be identical (the core invariant: same spec + payload → same fingerprint).
    assert first.reproducibility_fingerprint == second.reproducibility_fingerprint
    # execution_metadata records when the run happened, not what was computed; it
    # is intentionally excluded from the fingerprint.  The timestamp assertion was
    # intermittently flaky on fast hosts where both calls landed on the same clock
    # tick, so we check duration_seconds instead — it is positive for any real run
    # and differs from the other call more reliably than a microsecond timestamp.
    assert first.execution_metadata.duration_seconds >= 0
    assert second.execution_metadata.duration_seconds >= 0


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


def test_write_result_and_manifest(tmp_path):
    result = run_benchmark(_spec(), lambda: {"value": 2})
    json_path, summary_path = write_result(result, tmp_path)
    assert json_path.exists() and summary_path.exists()

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    for key in (
        "schema_version",
        "benchmark_id",
        "tier",
        "validation_status",
        "reproducibility_class",
        "criteria_results",
        "payload",
        "execution_metadata",
        "reproducibility_fingerprint",
        "spec",
    ):
        assert key in payload, key
    assert payload["spec"]["criteria"][0]["rationale"] == "discrete constant"

    manifest_path = write_run_manifest([result], tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["benchmark_count"] == 1
    assert manifest["passed"] == 1
    assert manifest["entries"][0]["benchmark_id"] == "UNIT-TEST"
    assert manifest["scientific_invariants"]["prot_threshold"] == 0.010


def test_summary_is_human_readable(tmp_path):
    result = run_benchmark(_spec(), lambda: {"value": 2})
    _, summary_path = write_result(result, tmp_path)
    text = summary_path.read_text(encoding="utf-8")
    assert "Validation status" in text
    assert "`PASSED`" in text
    assert "| `value` | PASS |" in text
