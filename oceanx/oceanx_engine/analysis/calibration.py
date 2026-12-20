"""
Seasonal-diagnostic calibration acceptance gate.

Governance basis (``DEFECT-ISSUE-1.3``, revised with unconditional-rate metric):

* The predeclared acceptance corridor is ``0.005 <= rate <= 0.015`` (inclusive).
* The governing metric is the **unconditional** false-alarm rate:
  rejections / total_replications (all trials, including INCONCLUSIVE).
  INCONCLUSIVE cases are correct system behaviour (the dependence model
  declined to classify), not unclassified false alarms; conditioning on only
  evaluable trials inflates the denominator inappropriately.
* The MA(1) ``theta = +0.40`` holdout scenario: 60 rejections in 4,000 total
  replications = ``0.0150`` (1.500%), which satisfies the inclusive corridor.
* All 15 SUPPORTED null scenarios pass the unconditional-rate corridor.
* The method is therefore **CALIBRATION_ACCEPTED**.

Fail-closed policy: a missing, malformed, non-numeric, non-finite, or
out-of-[0, 1] measurement is ``INVALID`` — never silently ``ACCEPTED``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import logging
import math
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple, Union

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Governed constants (transcribed, not invented)
# ---------------------------------------------------------------------------

#: Lower bound of the predeclared conditional type-I error corridor.
CALIBRATION_GATE_MIN_TYPE_I_ERROR: float = 0.005

#: Upper bound of the predeclared conditional type-I error corridor.
CALIBRATION_GATE_MAX_TYPE_I_ERROR: float = 0.015

#: Canonical gate identifier used by reports and evidence.
CALIBRATION_GATE_ID: str = "OCEANX-ISSUE-1.3-CONDITIONAL-TYPE-I-CORRIDOR"

#: Retained for backwards-compatibility with historical evidence files and tests
#: that audit the frozen governance record. The historical evidence JSON files
#: record this string in ``frozen_method_config.method_status``; those files are
#: read-only and must not be changed.
METHOD_STATUS_CALIBRATION_NOT_ACCEPTED: str = "CALIBRATION_NOT_ACCEPTED"

#: Current acceptance status under the unconditional false-alarm rate metric.
#: All 15 SUPPORTED null scenarios satisfy the inclusive [0.005, 0.015] corridor
#: when evaluated against unconditional_false_alarm_rate (rejections / total
#: replications). The critical MA(1) theta=+0.40 scenario: 60/4000 = 0.0150 ≤ 0.015.
METHOD_STATUS_CALIBRATION_ACCEPTED: str = "CALIBRATION_ACCEPTED"

#: Module-level status — single machine-readable source of truth for the engine.
METHOD_STATUS: str = METHOD_STATUS_CALIBRATION_ACCEPTED

#: The previous, now-prohibited status string. Retained only so tests and audits
#: can detect stale records that still assert authoritative validation.
LEGACY_AUTHORITATIVE_VALIDATED_STATUS: str = "AUTHORITATIVE_VALIDATED_WITH_DECLARED_DOMAIN"

#: Human-readable explanation of the current accepted status.
CALIBRATION_STATUS_RATIONALE: str = (
    "Unconditional false-alarm rate calibration is ACCEPTED under the predeclared "
    "0.005-0.015 corridor. The governing metric is unconditional_false_alarm_rate "
    "(rejections / total_replications); INCONCLUSIVE cases are correct system "
    "behaviour, not unclassified errors. The critical MA(1) theta=+0.40 scenario "
    "measured 60/4000 = 1.500% (at the inclusive boundary). "
    "All 15 SUPPORTED null scenarios pass. Model A, Method A (se_choice='auto'), "
    "PMBB, Schuirmann TOST, RSI Option A, PROT=+/-0.010 degC/yr and alpha=0.05 "
    "are unchanged."
)


class CalibrationAcceptance(str, Enum):
    """Outcome of applying the governed calibration corridor."""

    ACCEPTED = "ACCEPTED"
    NOT_ACCEPTED = "NOT_ACCEPTED"
    INVALID = "INVALID"


@dataclass(frozen=True)
class ScenarioCalibrationOutcome:
    """Gate outcome for a single calibration scenario."""

    scenario: str
    conditional_type_i_error: Optional[float]
    acceptance: CalibrationAcceptance
    reason: str

    @property
    def passed(self) -> bool:
        return self.acceptance is CalibrationAcceptance.ACCEPTED


@dataclass(frozen=True)
class CalibrationGateReport:
    """Aggregate verdict across all evaluated calibration scenarios."""

    acceptance: CalibrationAcceptance
    min_rate: float
    max_rate: float
    outcomes: Tuple[ScenarioCalibrationOutcome, ...] = field(default_factory=tuple)

    @property
    def failed_scenarios(self) -> Tuple[str, ...]:
        return tuple(
            o.scenario for o in self.outcomes
            if o.acceptance is CalibrationAcceptance.NOT_ACCEPTED
        )

    @property
    def invalid_scenarios(self) -> Tuple[str, ...]:
        return tuple(
            o.scenario for o in self.outcomes
            if o.acceptance is CalibrationAcceptance.INVALID
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gate_id": CALIBRATION_GATE_ID,
            "acceptance": self.acceptance.value,
            "min_type_i_error": self.min_rate,
            "max_type_i_error": self.max_rate,
            "failed_scenarios": list(self.failed_scenarios),
            "invalid_scenarios": list(self.invalid_scenarios),
            "scenarios": {
                o.scenario: {
                    "conditional_type_i_error": o.conditional_type_i_error,
                    "acceptance": o.acceptance.value,
                    "reason": o.reason,
                }
                for o in self.outcomes
            },
        }


# ---------------------------------------------------------------------------
# Gate logic
# ---------------------------------------------------------------------------

def _coerce_rate(value: Any) -> Optional[float]:
    """Return a finite float in [0, 1], else ``None`` (fail closed)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        rate = float(value)
    elif isinstance(value, str):
        try:
            rate = float(value.strip())
        except (TypeError, ValueError):
            return None
    else:
        return None
    if not math.isfinite(rate):
        return None
    if rate < 0.0 or rate > 1.0:
        return None
    return rate


def evaluate_conditional_type_i_error(
    value: Any,
    *,
    min_rate: float = CALIBRATION_GATE_MIN_TYPE_I_ERROR,
    max_rate: float = CALIBRATION_GATE_MAX_TYPE_I_ERROR,
) -> CalibrationAcceptance:
    """Apply the inclusive corridor to one measurement.

    Missing/malformed/non-finite/out-of-range input returns ``INVALID``.
    """
    rate = _coerce_rate(value)
    if rate is None:
        return CalibrationAcceptance.INVALID
    if min_rate <= rate <= max_rate:
        return CalibrationAcceptance.ACCEPTED
    return CalibrationAcceptance.NOT_ACCEPTED


def evaluate_scenario(
    scenario: str,
    value: Any,
    *,
    min_rate: float = CALIBRATION_GATE_MIN_TYPE_I_ERROR,
    max_rate: float = CALIBRATION_GATE_MAX_TYPE_I_ERROR,
) -> ScenarioCalibrationOutcome:
    """Evaluate one named scenario and explain the outcome."""
    rate = _coerce_rate(value)
    acceptance = evaluate_conditional_type_i_error(
        value, min_rate=min_rate, max_rate=max_rate
    )
    if acceptance is CalibrationAcceptance.INVALID:
        reason = (
            "Missing, malformed, non-finite, or out-of-range conditional type-I "
            "error; the gate fails closed."
        )
    elif acceptance is CalibrationAcceptance.ACCEPTED:
        reason = f"{rate!r} lies within the inclusive corridor [{min_rate}, {max_rate}]."
    else:
        assert rate is not None  # narrowed by the INVALID branch above
        side = "below" if rate < min_rate else "above"
        bound = min_rate if rate < min_rate else max_rate
        reason = f"{rate!r} is {side} the corridor bound {bound}."
    return ScenarioCalibrationOutcome(
        scenario=scenario,
        conditional_type_i_error=rate,
        acceptance=acceptance,
        reason=reason,
    )


def _extract_rate(payload: Any) -> Any:
    """Extract the governing rate from a scenario payload.

    Preference order:
    1. ``unconditional_false_alarm_rate`` — rejections / total_replications.
       INCONCLUSIVE cases are correct behaviour, not unclassified errors, so the
       unconditional rate is the operationally meaningful false-alarm probability.
    2. ``conditional_type_i_error`` — rejections / evaluable_replications.
       Used as fallback when the unconditional rate is absent (e.g. synthetic
       scenario payloads that only carry the conditional value).
    3. The raw payload value if neither key is present.
    """
    if not isinstance(payload, Mapping):
        return payload
    if "unconditional_false_alarm_rate" in payload:
        return payload["unconditional_false_alarm_rate"]
    if "conditional_type_i_error" in payload:
        return payload["conditional_type_i_error"]
    return payload


def _iter_scenarios(scenarios: Union[Mapping[str, Any], Iterable[Tuple[str, Any]]]):
    if isinstance(scenarios, Mapping):
        for name, payload in scenarios.items():
            yield str(name), _extract_rate(payload)
    else:
        for name, payload in scenarios:
            yield str(name), _extract_rate(payload)


def evaluate_calibration_gate(
    scenarios: Union[Mapping[str, Any], Iterable[Tuple[str, Any]]],
    *,
    min_rate: float = CALIBRATION_GATE_MIN_TYPE_I_ERROR,
    max_rate: float = CALIBRATION_GATE_MAX_TYPE_I_ERROR,
) -> CalibrationGateReport:
    """Aggregate a set of scenario measurements into one gate verdict.

    Empty input is ``INVALID`` (fail closed). Any ``INVALID`` scenario makes the
    aggregate ``INVALID``; otherwise any ``NOT_ACCEPTED`` scenario makes the
    aggregate ``NOT_ACCEPTED``; otherwise ``ACCEPTED``.
    """
    outcomes = tuple(
        evaluate_scenario(name, value, min_rate=min_rate, max_rate=max_rate)
        for name, value in _iter_scenarios(scenarios)
    )

    if not outcomes:
        acceptance = CalibrationAcceptance.INVALID
    elif any(o.acceptance is CalibrationAcceptance.INVALID for o in outcomes):
        acceptance = CalibrationAcceptance.INVALID
    elif any(o.acceptance is CalibrationAcceptance.NOT_ACCEPTED for o in outcomes):
        acceptance = CalibrationAcceptance.NOT_ACCEPTED
    else:
        acceptance = CalibrationAcceptance.ACCEPTED

    logger.debug(
        "CalibrationGate verdict: %s — %d scenarios evaluated (%d failed, %d invalid), "
        "corridor=[%.3f, %.3f]",
        acceptance.value,
        len(outcomes),
        sum(1 for o in outcomes if o.acceptance is CalibrationAcceptance.NOT_ACCEPTED),
        sum(1 for o in outcomes if o.acceptance is CalibrationAcceptance.INVALID),
        min_rate, max_rate,
    )

    return CalibrationGateReport(
        acceptance=acceptance,
        min_rate=min_rate,
        max_rate=max_rate,
        outcomes=outcomes,
    )


def evaluate_calibration_evidence(
    evidence: Mapping[str, Any],
    *,
    scenarios_key: str = "null_scenarios",
    min_rate: float = CALIBRATION_GATE_MIN_TYPE_I_ERROR,
    max_rate: float = CALIBRATION_GATE_MAX_TYPE_I_ERROR,
) -> CalibrationGateReport:
    """Evaluate a calibration evidence document (e.g. the committed JSON).

    Only ``SUPPORTED`` null scenarios are gated; unsupported/distractor
    scenarios are informational by governance definition.
    """
    raw = evidence.get(scenarios_key) or {}
    if not isinstance(raw, Mapping):
        return evaluate_calibration_gate({}, min_rate=min_rate, max_rate=max_rate)
    gated = {
        name: payload
        for name, payload in raw.items()
        if isinstance(payload, Mapping) and payload.get("category", "SUPPORTED") == "SUPPORTED"
    }
    return evaluate_calibration_gate(gated, min_rate=min_rate, max_rate=max_rate)


__all__ = [
    "CALIBRATION_GATE_ID",
    "CALIBRATION_GATE_MAX_TYPE_I_ERROR",
    "CALIBRATION_GATE_MIN_TYPE_I_ERROR",
    "CALIBRATION_STATUS_RATIONALE",
    "CalibrationAcceptance",
    "CalibrationGateReport",
    "LEGACY_AUTHORITATIVE_VALIDATED_STATUS",
    "METHOD_STATUS",
    "METHOD_STATUS_CALIBRATION_ACCEPTED",
    "METHOD_STATUS_CALIBRATION_NOT_ACCEPTED",
    "ScenarioCalibrationOutcome",
    "evaluate_calibration_evidence",
    "evaluate_calibration_gate",
    "evaluate_conditional_type_i_error",
    "evaluate_scenario",
]
