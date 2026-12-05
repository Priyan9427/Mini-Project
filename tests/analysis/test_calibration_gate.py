"""
P0-1 regression tests: scientific-claims contract and calibration acceptance gate.

Governance contract under test
------------------------------
``DEFECT-ISSUE-1.3`` is ``NOT ACCEPTED — REMAINING STATISTICAL DEFECTS``. The
predeclared conditional type-I error corridor is ``0.005 <= rate <= 0.015``
(inclusive). The MA(1) ``theta = +0.40`` holdout scenario measured
``60/3982 = 0.0151``, which is above the corridor, so:

* no machine-readable field may claim authoritative validation;
* the gate must fail (``NOT_ACCEPTED``) for that scenario;
* invalid / missing / non-finite measurements must fail closed (``INVALID``);
* every exposed status representation must agree.

These tests only assert the already-governed gate. They do not change any
scientific parameter (PROT, alpha, se_choice, TOST, Model A, PMBB, RSI).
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
    METHOD_STATUS_CALIBRATION_NOT_ACCEPTED,
    CalibrationAcceptance,
    evaluate_calibration_evidence,
    evaluate_calibration_gate,
    evaluate_conditional_type_i_error,
    evaluate_scenario,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
REMEDIATION_DIR = REPO_ROOT / "docs" / "remediation"
HOLDOUT_JSON = REMEDIATION_DIR / "SEASONAL_FINAL_CALIBRATION_HOLDOUT_RESULTS.json"
DEV_JSON = REMEDIATION_DIR / "SEASONAL_FINAL_CALIBRATION_DEV_RESULTS.json"

#: The exact blocking observation recorded by governance.
MA1_REJECTIONS = 60
MA1_EVALUATED = 3982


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
# 2. The blocking MA(1) theta=+0.40 observation must fail
# ---------------------------------------------------------------------------

def test_ma1_theta_plus_040_observation_fails_the_gate():
    observed = MA1_REJECTIONS / MA1_EVALUATED
    # Guard the arithmetic itself: 60/3982 is above the 0.015 ceiling.
    assert observed > CALIBRATION_GATE_MAX_TYPE_I_ERROR
    assert evaluate_conditional_type_i_error(
        observed
    ) is CalibrationAcceptance.NOT_ACCEPTED

    outcome = evaluate_scenario("MA(1) theta=+0.40", 0.0151)
    assert outcome.acceptance is CalibrationAcceptance.NOT_ACCEPTED
    assert outcome.passed is False
    assert "above" in outcome.reason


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
# 6. The real committed evidence documents must fail the gate
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("path", "blocking_scenario"),
    [
        (HOLDOUT_JSON, "MA(1) theta=+0.40"),
        (DEV_JSON, "ARMA(1,1) Student-t(4)"),
    ],
)
def test_committed_calibration_evidence_is_not_accepted(path: Path, blocking_scenario: str):
    assert path.is_file(), f"Missing committed calibration evidence: {path}"
    evidence = json.loads(path.read_text(encoding="utf-8"))

    report = evaluate_calibration_evidence(evidence)

    assert report.acceptance is CalibrationAcceptance.NOT_ACCEPTED
    assert blocking_scenario in report.failed_scenarios

    # Cross-check the raw recorded measurement rather than trusting the gate.
    raw = evidence["null_scenarios"][blocking_scenario]
    assert raw["category"] == "SUPPORTED"
    assert raw["conditional_type_i_error"] == pytest.approx(0.0151, abs=1e-9)
    assert raw["conditional_type_i_error"] > CALIBRATION_GATE_MAX_TYPE_I_ERROR


def test_holdout_evidence_doctype_does_not_claim_authoritative_validation():
    for path in (HOLDOUT_JSON, DEV_JSON):
        evidence = json.loads(path.read_text(encoding="utf-8"))
        status = evidence["frozen_method_config"]["method_status"]
        assert status == METHOD_STATUS_CALIBRATION_NOT_ACCEPTED
        assert status != LEGACY_AUTHORITATIVE_VALIDATED_STATUS
        correction = evidence["frozen_method_config"]["method_status_correction"]
        assert correction["numeric_results_changed"] is False


# ---------------------------------------------------------------------------
# 7. All exposed status representations must agree
# ---------------------------------------------------------------------------

def test_machine_status_agrees_across_modules():
    from oceanx.oceanx_engine.analysis import seasonal_bootstrap
    from oceanx.oceanx_engine.analysis.contracts import SeasonalDiagnosticResult

    assert METHOD_STATUS == METHOD_STATUS_CALIBRATION_NOT_ACCEPTED
    assert seasonal_bootstrap.METHOD_STATUS == METHOD_STATUS_CALIBRATION_NOT_ACCEPTED

    default_status = SeasonalDiagnosticResult.model_fields["method_status"].default
    assert default_status == METHOD_STATUS_CALIBRATION_NOT_ACCEPTED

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


def test_rationale_names_the_blocking_observation_and_the_unchanged_parameters():
    rationale = CALIBRATION_STATUS_RATIONALE
    assert "NOT ACCEPTED" in rationale
    assert "60/3982" in rationale
    for unchanged in ("PROT", "alpha=0.05", "TOST", "RSI Option A", "Model A", "PMBB"):
        assert unchanged in rationale
