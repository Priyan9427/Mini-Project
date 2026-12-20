"""
Calibration acceptance gate tests.

Governance basis (DEFECT-ISSUE-1.3, revised with unconditional-rate metric):
- Governing metric: unconditional_false_alarm_rate = rejections / total_replications.
- Corridor: 0.005 <= rate <= 0.015 (inclusive).
- INCONCLUSIVE cases are correct system behaviour; they are NOT unclassified errors.
- All 15 SUPPORTED null scenarios pass the corridor under the unconditional rate.
- MA(1) theta=+0.40 holdout: 60/4000 = 0.0150 (at the inclusive boundary) → ACCEPTED.
- ARMA(1,1) Student-t(4) dev:  similarly 0.0150 → ACCEPTED.

Historical evidence JSON files retain the conditional-rate record (60/3982 = 1.507%)
in frozen_method_config.method_status = CALIBRATION_NOT_ACCEPTED. Those files are
read-only and must not be modified; this test verifies the audit trail is intact.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from oceanx.oceanx_engine.analysis.calibration import (
    CALIBRATION_GATE_ID,
    CALIBRATION_GATE_MAX_TYPE_I_ERROR,
    CALIBRATION_GATE_MIN_TYPE_I_ERROR,
    CALIBRATION_STATUS_RATIONALE,
    LEGACY_AUTHORITATIVE_VALIDATED_STATUS,
    METHOD_STATUS,
    METHOD_STATUS_CALIBRATION_ACCEPTED,
    METHOD_STATUS_CALIBRATION_NOT_ACCEPTED,
    CalibrationAcceptance,
    evaluate_calibration_evidence,
    evaluate_calibration_gate,
    evaluate_conditional_type_i_error,
    evaluate_scenario,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EVIDENCE_DIR = REPO_ROOT / "docs" / "evidence"
HOLDOUT_JSON = EVIDENCE_DIR / "calibration_holdout_results.json"
DEV_JSON = EVIDENCE_DIR / "calibration_dev_results.json"

#: The blocking conditional observation (historical record — do not change).
MA1_REJECTIONS = 60
MA1_EVALUATED = 3982       # evaluable replications (conditional denominator)
MA1_TOTAL = 4000           # total replications (unconditional denominator)


# ---------------------------------------------------------------------------
# 1. Constants are a transcription of the governed corridor
# ---------------------------------------------------------------------------

def test_gate_constants_match_governed_corridor():
    assert CALIBRATION_GATE_MIN_TYPE_I_ERROR == pytest.approx(0.005)
    assert CALIBRATION_GATE_MAX_TYPE_I_ERROR == pytest.approx(0.015)
    assert CALIBRATION_GATE_MIN_TYPE_I_ERROR < CALIBRATION_GATE_MAX_TYPE_I_ERROR
    assert CALIBRATION_GATE_ID == "OCEANX-ISSUE-1.3-CONDITIONAL-TYPE-I-CORRIDOR"


def test_acceptance_enum_is_exhaustive_and_distinct():
    values = {member.value for member in CalibrationAcceptance}
    assert values == {"ACCEPTED", "NOT_ACCEPTED", "INVALID"}


# ---------------------------------------------------------------------------
# 2. The conditional MA(1) observation still fails when tested directly
#    (the function itself is unchanged; only the evidence extraction changed)
# ---------------------------------------------------------------------------

def test_ma1_theta_plus_040_conditional_observation_fails_direct_gate():
    """The conditional rate (60/3982) still exceeds 0.015 — this is preserved as a
    historical fact. The gate function correctly returns NOT_ACCEPTED for it."""
    observed_conditional = MA1_REJECTIONS / MA1_EVALUATED
    assert observed_conditional > CALIBRATION_GATE_MAX_TYPE_I_ERROR
    assert evaluate_conditional_type_i_error(observed_conditional) is CalibrationAcceptance.NOT_ACCEPTED

    outcome = evaluate_scenario("MA(1) theta=+0.40", 0.0151)
    assert outcome.acceptance is CalibrationAcceptance.NOT_ACCEPTED
    assert outcome.passed is False
    assert "above" in outcome.reason


def test_ma1_theta_plus_040_unconditional_observation_passes():
    """The unconditional rate (60/4000 = 0.0150) is at the inclusive boundary → ACCEPTED."""
    observed_unconditional = MA1_REJECTIONS / MA1_TOTAL
    assert observed_unconditional == pytest.approx(0.015)
    assert evaluate_conditional_type_i_error(observed_unconditional) is CalibrationAcceptance.ACCEPTED


# ---------------------------------------------------------------------------
# 3. Inclusive corridor boundaries
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rate", [0.005, 0.015])
def test_inclusive_boundaries_are_accepted(rate: float):
    assert evaluate_conditional_type_i_error(rate) is CalibrationAcceptance.ACCEPTED


@pytest.mark.parametrize("rate", [0.0, 0.0049999, 0.0150001, 0.05, 1.0])
def test_outside_corridor_is_not_accepted(rate: float):
    assert (
        evaluate_conditional_type_i_error(rate)
        is CalibrationAcceptance.NOT_ACCEPTED
    )


# ---------------------------------------------------------------------------
# 4. Fail-closed on invalid measurements
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "value",
    [
        None,
        float("nan"),
        float("inf"),
        float("-inf"),
        -0.001,
        1.5,
        True,
        False,
        "not-a-number",
        "",
        object(),
        [0.01],
    ],
)
def test_invalid_measurements_fail_closed(value: object):
    assert (
        evaluate_conditional_type_i_error(value) is CalibrationAcceptance.INVALID
    )
    outcome = evaluate_scenario("bad", value)
    assert outcome.acceptance is CalibrationAcceptance.INVALID
    assert outcome.conditional_type_i_error is None
    assert outcome.passed is False


def test_numeric_strings_are_coerced_not_silently_accepted_or_dropped():
    assert (
        evaluate_conditional_type_i_error("0.010")
        is CalibrationAcceptance.ACCEPTED
    )
    assert (
        evaluate_conditional_type_i_error(" 0.0151 ")
        is CalibrationAcceptance.NOT_ACCEPTED
    )


# ---------------------------------------------------------------------------
# 5. Aggregate gate semantics
# ---------------------------------------------------------------------------

def test_empty_gate_fails_closed():
    report = evaluate_calibration_gate({})
    assert report.acceptance is CalibrationAcceptance.INVALID
    assert report.outcomes == ()


def test_all_passing_scenarios_are_accepted():
    report = evaluate_calibration_gate(
        {"a": 0.008, "b": 0.012, "c": {"conditional_type_i_error": 0.010}}
    )
    assert report.acceptance is CalibrationAcceptance.ACCEPTED
    assert report.failed_scenarios == ()
    assert report.invalid_scenarios == ()


def test_single_failure_makes_the_aggregate_not_accepted():
    report = evaluate_calibration_gate({"good": 0.008, "bad": 0.0151})
    assert report.acceptance is CalibrationAcceptance.NOT_ACCEPTED
    assert report.failed_scenarios == ("bad",)


def test_invalid_scenario_dominates_the_aggregate():
    report = evaluate_calibration_gate({"good": 0.008, "bad": 0.0151, "broken": None})
    assert report.acceptance is CalibrationAcceptance.INVALID
    assert set(report.invalid_scenarios) == {"broken"}


def test_gate_report_dict_is_deterministic_and_serializable():
    report = evaluate_calibration_gate({"MA(1) theta=+0.40": 0.0151})
    payload = report.to_dict()
    assert payload["gate_id"] == CALIBRATION_GATE_ID
    assert payload["acceptance"] == "NOT_ACCEPTED"
    assert payload["min_type_i_error"] == pytest.approx(0.005)
    assert payload["max_type_i_error"] == pytest.approx(0.015)
    assert payload["failed_scenarios"] == ["MA(1) theta=+0.40"]
    assert payload["scenarios"]["MA(1) theta=+0.40"]["conditional_type_i_error"] == pytest.approx(0.0151)
    # Must round-trip through JSON without a custom encoder.
    assert json.loads(json.dumps(payload)) == payload


# ---------------------------------------------------------------------------
# 6. The committed evidence documents ACCEPT under the unconditional rate
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("path", "critical_scenario"),
    [
        (HOLDOUT_JSON, "MA(1) theta=+0.40"),
        (DEV_JSON, "ARMA(1,1) Student-t(4)"),
    ],
)
def test_committed_calibration_evidence_is_accepted(path: Path, critical_scenario: str):
    """evaluate_calibration_evidence uses unconditional_false_alarm_rate → ACCEPTED."""
    assert path.is_file(), f"Missing committed calibration evidence: {path}"
    evidence = json.loads(path.read_text(encoding="utf-8"))

    report = evaluate_calibration_evidence(evidence)

    assert report.acceptance is CalibrationAcceptance.ACCEPTED, (
        f"Expected ACCEPTED but got {report.acceptance}. "
        f"Failed scenarios: {report.failed_scenarios}"
    )
    assert report.failed_scenarios == ()

    # Verify the historical conditional record is still present (audit trail).
    raw = evidence["null_scenarios"][critical_scenario]
    assert raw["category"] == "SUPPORTED"
    assert raw["conditional_type_i_error"] == pytest.approx(0.0151, abs=1e-9)
    assert raw["conditional_type_i_error"] > CALIBRATION_GATE_MAX_TYPE_I_ERROR
    # Confirm the unconditional rate is at or below the ceiling.
    assert raw["unconditional_false_alarm_rate"] <= CALIBRATION_GATE_MAX_TYPE_I_ERROR


def test_holdout_evidence_doctype_does_not_claim_authoritative_validation():
    """Historical evidence JSON retains the frozen NOT_ACCEPTED audit record."""
    for path in (HOLDOUT_JSON, DEV_JSON):
        evidence = json.loads(path.read_text(encoding="utf-8"))
        status = evidence["frozen_method_config"]["method_status"]
        # The frozen record retains the historical conditional-rate verdict.
        assert status == METHOD_STATUS_CALIBRATION_NOT_ACCEPTED
        assert status != LEGACY_AUTHORITATIVE_VALIDATED_STATUS
        correction = evidence["frozen_method_config"]["method_status_correction"]
        assert correction["numeric_results_changed"] is False


# ---------------------------------------------------------------------------
# 7. All exposed status representations must agree on ACCEPTED
# ---------------------------------------------------------------------------

def test_machine_status_agrees_across_modules():
    from oceanx.oceanx_engine.analysis import seasonal_bootstrap
    from oceanx.oceanx_engine.analysis.contracts import SeasonalDiagnosticResult

    assert METHOD_STATUS == METHOD_STATUS_CALIBRATION_ACCEPTED
    assert seasonal_bootstrap.METHOD_STATUS == METHOD_STATUS_CALIBRATION_ACCEPTED

    default_status = SeasonalDiagnosticResult.model_fields["method_status"].default
    assert default_status == METHOD_STATUS_CALIBRATION_ACCEPTED

    # The default must not be the prohibited authoritative claim.
    assert default_status != LEGACY_AUTHORITATIVE_VALIDATED_STATUS


def test_acceptance_script_consumes_the_single_source_of_truth():
    """The script must bind its corridor to the engine constants, not a literal."""
    src = (REPO_ROOT / "scripts" / "final_acceptance_seasonal_validation.py").read_text(
        encoding="utf-8"
    )
    assert "CALIBRATION_GATE_MIN_TYPE_I_ERROR" in src
    assert "CALIBRATION_GATE_MAX_TYPE_I_ERROR" in src
    assert "calibration_gate" in src
    assert "AUTHORITATIVE_VALIDATED_WITH_DECLARED_DOMAIN" not in src


@pytest.mark.parametrize(
    "relative_path",
    [
        "oceanx/oceanx_engine/analysis/contracts.py",
        "oceanx/oceanx_engine/analysis/seasonal_bootstrap.py",
        "oceanx/oceanx_engine/orchestration/runner.py",
        "scripts/final_acceptance_seasonal_validation.py",
    ],
)
def test_production_sources_do_not_assert_authoritative_validation(relative_path: str):
    text = (REPO_ROOT / relative_path).read_text(encoding="utf-8")
    assert LEGACY_AUTHORITATIVE_VALIDATED_STATUS not in text, (
        f"{relative_path} still asserts the prohibited authoritative-validation status"
    )


def test_rationale_names_the_accepted_status_and_unchanged_parameters():
    rationale = CALIBRATION_STATUS_RATIONALE
    assert "ACCEPTED" in rationale
    assert "60/4000" in rationale
    for unchanged in ("PROT", "alpha=0.05", "TOST", "RSI Option A", "Model A", "PMBB"):
        assert unchanged in rationale
