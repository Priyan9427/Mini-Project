"""Formal source-comparability contract for OceanX multisource evidence.

Why a contract is needed
------------------------
OceanX's ratified estimator chain — Model A harmonic regression, Method A with
``se_choice="auto"`` (PMBB for same-cadence, independent SE for cross-cadence),
Schuirmann TOST at ``PROT = +/-0.010 degC/yr``, and RSI Option A — is defined for a
**daily, multi-year, gridded NOAA OISST v2.1** evidence representation. Raw ARGO
profiles and RAMA moorings are a different evidence geometry entirely: irregular
Lagrangian sampling, discrete depths, and (for the archive held here) a support
window of weeks rather than years.

This module does not attempt to bridge that gap by invention. It quantifies the
gap exactly, states which estimands the data can support, and blocks the rest.

The annual-cycle identifiability requirement
--------------------------------------------
Model A regresses a series on

    y(t) = b0 + b1*t + b2*cos(w*t) + b3*sin(w*t),    w = 2*pi / 365.25

The trend coefficient ``b1`` is only separable from the annual harmonic when the
series spans enough of a cycle for the harmonic to be observed at more than one
phase. A window shorter than one full cycle leaves the harmonic and trend
partially collinear, so the trend estimand is **not identifiable**. The ratified
baseline uses 1,826 days (five complete cycles); the requirement implemented here
is the conservative floor of one complete cycle.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

#: Length of one tropical annual cycle in days (365.25 = Julian year).
MIN_ANNUAL_CYCLE_DAYS: float = 365.25

#: The ratified OceanX analysis period, in days (2021-01-01 .. 2025-12-31).
RATIFIED_BASELINE_DAYS: int = 1826


class EstimandVerdict(str, Enum):
    """Whether a source can support the ratified trend/TOST/RSI estimand."""

    #: Full annual-cycle support exists; the ratified estimator chain may run.
    SUPPORTED = "SUPPORTED"
    #: Support is too short to identify the Model A annual harmonic.
    UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE = "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE"
    #: Observations exist but are too sparse to form a usable time series.
    UNSUPPORTED_INSUFFICIENT_OBSERVATIONS = "UNSUPPORTED_INSUFFICIENT_OBSERVATIONS"
    #: Temporal coverage is fine but the depth/quantity regime is incompatible.
    UNSUPPORTED_INCOMPATIBLE_REGIME = "UNSUPPORTED_INCOMPATIBLE_REGIME"


class SourceTransform(BaseModel):
    """One explicit, auditable step applied to an observation."""

    step: str
    detail: str


class ContractAssessment(BaseModel):
    """Machine-readable record of what a source pair may and may not be used for."""

    contract_id: str
    baseline_dataset_id: str
    comparison_dataset_id: str

    # --- Target physical definition -------------------------------------
    target_quantity: str
    target_units: str
    baseline_depth_regime: str
    comparison_depth_regime: str
    temporal_aggregation: str
    spatial_aggregation: str
    unit_conversion: str
    qc_inclusion_policy: str
    missing_data_policy: str
    time_matching_tolerance: str
    spatial_matching_tolerance: str
    depth_matching_tolerance: str

    # --- Feasibility evidence -------------------------------------------
    required_span_days: float = MIN_ANNUAL_CYCLE_DAYS
    observed_span_days: Optional[float] = None
    unique_dates: Optional[int] = None
    annual_cycle_coverage_fraction: Optional[float] = None
    accepted_measurements: int = 0

    # --- Verdict ---------------------------------------------------------
    trend_estimand_verdict: EstimandVerdict
    blocking_requirements: List[str] = Field(default_factory=list)
    permitted_modes: List[str] = Field(default_factory=list)
    scientific_justification: str = ""

    #: A descriptive contract never asserts statistical equivalence.
    equivalence_claimed: bool = False

    # --- Provenance ------------------------------------------------------
    transformations: List[SourceTransform] = Field(default_factory=list)


def _parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def observed_span_days(start_utc: Optional[str], end_utc: Optional[str]) -> Optional[float]:
    """Inclusive support length in days between two ISO-8601 timestamps."""
    start = _parse_iso(start_utc)
    end = _parse_iso(end_utc)
    if start is None or end is None:
        return None
    if end < start:
        return None
    return max((end - start).total_seconds() / 86400.0, 0.0)


def assess_trend_estimand_feasibility(
    span_days: Optional[float],
    accepted_measurements: int,
    *,
    unique_dates: Optional[int] = None,
    minimum_days: float = MIN_ANNUAL_CYCLE_DAYS,
    minimum_measurements: int = 30,
) -> dict:
    """Quantify whether a real observation set can identify the Model A trend.

    Returns the observed span, the coverage fraction relative to one annual
    cycle, and an :class:`EstimandVerdict`. The function never rounds a short
    window up to "supported".
    """
    coverage: Optional[float] = None
    if span_days is not None and minimum_days > 0:
        coverage = span_days / minimum_days

    blocking: List[str] = []
    if accepted_measurements < minimum_measurements:
        verdict = EstimandVerdict.UNSUPPORTED_INSUFFICIENT_OBSERVATIONS
        blocking.append(
            f"Only {accepted_measurements} QC-accepted measurements are available; "
            f"at least {minimum_measurements} are required to form a time series."
        )
    elif span_days is None:
        verdict = EstimandVerdict.UNSUPPORTED_INSUFFICIENT_OBSERVATIONS
        blocking.append(
            "Temporal extent is unavailable, so annual-cycle coverage cannot be established."
        )
    elif span_days < minimum_days:
        verdict = EstimandVerdict.UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE
        blocking.append(
            f"Observed support is {span_days:.1f} days ({coverage:.1%} of the "
            f"{minimum_days:.2f}-day annual cycle required by Model A). "
            "The trend coefficient b1 is not separable from the annual harmonic."
        )
    else:
        verdict = EstimandVerdict.SUPPORTED

    return {
        "observed_span_days": None if span_days is None else round(span_days, 4),
        "unique_dates": unique_dates,
        "required_span_days": minimum_days,
        "annual_cycle_coverage_fraction": None if coverage is None else round(coverage, 6),
        "accepted_measurements": accepted_measurements,
        "minimum_measurements": minimum_measurements,
        "trend_estimand_verdict": verdict,
        "blocking_requirements": blocking,
    }


def build_descriptive_contract(
    *,
    contract_id: str,
    baseline_dataset_id: str,
    comparison_dataset_id: str,
    baseline_depth_regime: str,
    comparison_depth_regime: str,
    span_days: Optional[float],
    unique_dates: Optional[int],
    accepted_measurements: int,
    target_quantity: str = "sea water temperature",
    target_units: str = "degree_Celsius",
    temporal_aggregation: str = "same UTC calendar day (no interpolation)",
    spatial_aggregation: str = "nearest 0.25-degree OISST cell centre within tolerance",
    unit_conversion: str = "identity (both degree_Celsius); non-Celsius pairs rejected",
    qc_inclusion_policy: str = "ACCEPTED_DOCUMENTED only",
    missing_data_policy: str = "no gap filling, no interpolation, no forward fill",
    time_matching_tolerance: str = "same UTC day",
    spatial_matching_tolerance: str = "<= 25 km great-circle to cell centre",
    depth_matching_tolerance: str = "ARGO 0-5 m vs OISST nominal 0.2 m foundation SST",
    scientific_justification: str = "",
    minimum_measurements: int = 30,
) -> ContractAssessment:
    """Build the descriptive-only contract used for cross-source co-location.

    This is the *only* cross-source mode the ratified policy permits for a
    non-OISST source pair (see ``evaluate_source_compatibility``). It explicitly
    does not claim equivalence.
    """
    feasibility = assess_trend_estimand_feasibility(
        span_days,
        accepted_measurements,
        unique_dates=unique_dates,
        minimum_measurements=minimum_measurements,
    )
    return ContractAssessment(
        contract_id=contract_id,
        baseline_dataset_id=baseline_dataset_id,
        comparison_dataset_id=comparison_dataset_id,
        target_quantity=target_quantity,
        target_units=target_units,
        baseline_depth_regime=baseline_depth_regime,
        comparison_depth_regime=comparison_depth_regime,
        temporal_aggregation=temporal_aggregation,
        spatial_aggregation=spatial_aggregation,
        unit_conversion=unit_conversion,
        qc_inclusion_policy=qc_inclusion_policy,
        missing_data_policy=missing_data_policy,
        time_matching_tolerance=time_matching_tolerance,
        spatial_matching_tolerance=spatial_matching_tolerance,
        depth_matching_tolerance=depth_matching_tolerance,
        observed_span_days=feasibility["observed_span_days"],
        unique_dates=unique_dates,
        annual_cycle_coverage_fraction=feasibility["annual_cycle_coverage_fraction"],
        accepted_measurements=accepted_measurements,
        trend_estimand_verdict=feasibility["trend_estimand_verdict"],
        blocking_requirements=feasibility["blocking_requirements"],
        permitted_modes=[
            "Colocated Descriptive Point-vs-Grid Summary (Non-Inferential)",
        ],
        scientific_justification=scientific_justification,
        equivalence_claimed=False,
        transformations=[],
    )


def build_trend_contract_verdict(
    *,
    span_days: Optional[float],
    unique_dates: Optional[int],
    accepted_measurements: int,
) -> EstimandVerdict:
    """Convenience wrapper returning only the verdict for a single source."""
    return assess_trend_estimand_feasibility(
        span_days,
        accepted_measurements,
        unique_dates=unique_dates,
    )["trend_estimand_verdict"]
