"""
Seasonal-diagnostic calibration acceptance gate.

This module is the executable expression of the governance decision recorded in
``docs/SCIENTIFIC_VALIDATION.md`` §6
(``DEFECT-ISSUE-1.3``):

* The predeclared acceptance corridor for the conditional type-I error rate is
  ``0.005 <= rate <= 0.015`` (inclusive).
* The MA(1) ``theta = +0.40`` holdout scenario observed 60 rejections in 3,982
  evaluable replications = ``0.0151`` (~1.51%), which is outside the corridor.
* The method is therefore **not accepted**, and every machine-readable status
  must say so.

Nothing here changes a scientific parameter. The constants below are a
transcription of the already-governed gate so that it can be tested, not a new
acceptance decision.

Fail-closed policy: a missing, malformed, non-numeric, non-finite, or
out-of-[0, 1] measurement is ``INVALID`` — never ``ACCEPTED``.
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

#: Current governance status of the seasonal diagnostic method.
#:
#: ``DEFECT-ISSUE-1.3`` is ``NOT ACCEPTED - REMAINING STATISTICAL DEFECTS``
#: because at least one supported holdout scenario sits outside the corridor.
#: This constant is the single machine-readable source of that status.
METHOD_STATUS_CALIBRATION_NOT_ACCEPTED: str = "CALIBRATION_NOT_ACCEPTED"

#: Backwards-compatible module-level status alias (imported by the acceptance script).
METHOD_STATUS: str = METHOD_STATUS_CALIBRATION_NOT_ACCEPTED

#: The previous, now-prohibited status string. Retained only so tests and audits
#: can detect stale records that still assert authoritative validation.
LEGACY_AUTHORITATIVE_VALIDATED_STATUS: str = "AUTHORITATIVE_VALIDATED_WITH_DECLARED_DOMAIN"

#: Human-readable explanation of the status, safe to embed in payloads.
CALIBRATION_STATUS_RATIONALE: str = (
    "Conditional type-I error calibration is NOT ACCEPTED under the predeclared "
    "0.005-0.015 corridor: the MA(1) theta=+0.40 holdout scenario measured "
    "60/3982 = 1.51% (Wilson 95% CI 1.17%-1.93%), whose upper bound exceeds 0.015. "
    "Model A, Method A (se_choice='auto'), PMBB, Schuirmann TOST, RSI Option A, "
    "PROT=+/-0.010 degC/yr and alpha=0.05 are unchanged. Results produced with this "
    "diagnostic must not be described as authoritatively validated or fully calibrated."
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


def _iter_scenarios(scenarios: Union[Mapping[str, Any], Iterable[Tuple[str, Any]]]):
    if isinstance(scenarios, Mapping):
        for name, payload in scenarios.items():
            value = payload
            if isinstance(payload, Mapping) and "conditional_type_i_error" in payload:
                value = payload["conditional_type_i_error"]
            yield str(name), value
    else:
        for name, payload in scenarios:
            value = payload
            if isinstance(payload, Mapping) and "conditional_type_i_error" in payload:
                value = payload["conditional_type_i_error"]
            yield str(name), value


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
    "METHOD_STATUS_CALIBRATION_NOT_ACCEPTED",
    "ScenarioCalibrationOutcome",
    "evaluate_calibration_evidence",
    "evaluate_calibration_gate",
    "evaluate_conditional_type_i_error",
    "evaluate_scenario",
]
