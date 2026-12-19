"""
Source Composition Materialization Pipeline for OceanX.

What this module does
---------------------
1. Accepts a source composition specification (which sources to include or exclude).
2. Validates that the requested composition is scientifically admissible:
   - Sources must be independent of each other (OISST and ARGO are NOT independent
     because OISST v2.1 bias correction incorporates in-situ data including ARGO).
   - Sources must have sufficient overlapping time and geographic coverage.
   - Each source must pass its own data-sufficiency check.
3. Materializes the evidence dataset for each source composition variant.
4. Returns explicit UNSUPPORTED results with diagnostic reasons when any guard fails.

What this module does NOT do
-----------------------------
- It never presents descriptive cross-source comparisons as completed source-
  composition stability experiments.
- It never infers OISST vs ARGO comparison as independent-source validation.
- It never manufactures or interpolates data to satisfy coverage requirements.

Data status as of 2026-12-18
-----------------------------
- OISST: 1,826 daily mean grids (2021-01-01 to 2025-12-31). SUPPORTED for trend.
- ARGO Jan 2024: 30 days, 8,152 observations. UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE.
- RAMA 2024 (8°S 65°E, outside Bay of Bengal domain): 1,141 observations.
  UNSUPPORTED — outside domain.
- RAMA 2021: 0 QC-accepted observations. UNSUPPORTED_INSUFFICIENT_OBSERVATIONS.

A genuine source-composition experiment requires at least TWO sources with
multi-year (≥ 365.25-day) overlapping coverage over the same domain. No such pair
currently exists in the archive.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

import numpy as np

from oceanx.oceanx_engine.multisource.contract import (
    EstimandVerdict,
    MIN_ANNUAL_CYCLE_DAYS,
    assess_trend_estimand_feasibility,
)


# ---------------------------------------------------------------------------
# Source independence registry
# ---------------------------------------------------------------------------

#: Known non-independence relationships between source pairs.
#  Key = frozenset({source_system_a, source_system_b}).
#  Value = human-readable explanation.
_NON_INDEPENDENCE_REGISTRY: Dict[frozenset, str] = {
    frozenset({"noaa_oisst", "argo"}): (
        "NOAA OISST v2.1 bias correction incorporates in-situ observations "
        "including ARGO float data via the daily Optimum Interpolation procedure. "
        "OISST and ARGO are therefore NOT independent sources; "
        "agreement between them does not constitute independent confirmation."
    ),
    frozenset({"noaa_oisst", "rama"}): (
        "NOAA OISST v2.1 bias correction may incorporate fixed-buoy data. "
        "Independence between OISST and RAMA mooring records is not established."
    ),
}


class CompositionFeasibility(str, Enum):
    """Verdict from the composition feasibility assessment."""
    SUPPORTED = "SUPPORTED"
    UNSUPPORTED_NOT_INDEPENDENT = "UNSUPPORTED_NOT_INDEPENDENT"
    UNSUPPORTED_INSUFFICIENT_DATA = "UNSUPPORTED_INSUFFICIENT_DATA"
    UNSUPPORTED_DOMAIN_MISMATCH = "UNSUPPORTED_DOMAIN_MISMATCH"
    UNSUPPORTED_SINGLE_SOURCE = "UNSUPPORTED_SINGLE_SOURCE"
    INVALID_CONFIGURATION = "INVALID_CONFIGURATION"


@dataclass
class SourceRecord:
    """Minimal description of a source available for composition experiments."""
    source_system: str          # e.g. "noaa_oisst", "argo", "rama"
    source_dataset_id: str
    span_days: float            # number of days with observations
    n_observations: int
    domain_name: str            # e.g. "bay_of_bengal" or geographic description
    is_in_domain: bool          # whether the source covers the study domain


@dataclass
class CompositionFeasibilityReport:
    """Full diagnostic report for a source composition request."""
    feasibility: CompositionFeasibility
    sources_requested: List[str]
    source_verdicts: Dict[str, EstimandVerdict]
    independence_violations: List[str]
    domain_violations: List[str]
    reason: str
    recommendation: str


def check_source_independence(
    source_systems: List[str],
) -> List[str]:
    """
    Return a list of non-independence violation strings for the given sources.

    Parameters
    ----------
    source_systems : List[str]
        Source system names (e.g. ["noaa_oisst", "argo"]).

    Returns
    -------
    List[str]
        Non-empty when sources are known to be non-independent.
    """
    violations: List[str] = []
    systems = [s.lower() for s in source_systems]
    for i, sys_a in enumerate(systems):
        for sys_b in systems[i + 1:]:
            key = frozenset({sys_a, sys_b})
            if key in _NON_INDEPENDENCE_REGISTRY:
                violations.append(_NON_INDEPENDENCE_REGISTRY[key])
    return violations


def assess_composition_feasibility(
    source_records: List[SourceRecord],
    require_independence: bool = True,
) -> CompositionFeasibilityReport:
    """
    Assess whether a source composition experiment is scientifically feasible.

    Parameters
    ----------
    source_records : List[SourceRecord]
        Records for all sources to include in the composition.
    require_independence : bool
        If True (default), reject non-independent source pairs.

    Returns
    -------
    CompositionFeasibilityReport
        Full diagnostic including feasibility verdict and reasons.
    """
    if len(source_records) < 2:
        return CompositionFeasibilityReport(
            feasibility=CompositionFeasibility.UNSUPPORTED_SINGLE_SOURCE,
            sources_requested=[r.source_dataset_id for r in source_records],
            source_verdicts={},
            independence_violations=[],
            domain_violations=[],
            reason=(
                "Source composition requires at least two sources. "
                "A single source has no composition to vary."
            ),
            recommendation=(
                "Register at least two independently sourced, geographically co-located, "
                "temporally overlapping observation records."
            ),
        )

    systems = [r.source_system for r in source_records]
    independence_violations = check_source_independence(systems) if require_independence else []

    domain_violations: List[str] = []
    source_verdicts: Dict[str, EstimandVerdict] = {}

    for rec in source_records:
        if not rec.is_in_domain:
            domain_violations.append(
                f"Source '{rec.source_dataset_id}' ({rec.source_system}) is outside "
                f"the study domain ({rec.domain_name}). "
                f"Cross-domain comparisons are not admissible."
            )
        # Assess estimand feasibility based on span
        if rec.span_days < MIN_ANNUAL_CYCLE_DAYS:
            if rec.n_observations < 10:
                verdict = EstimandVerdict.UNSUPPORTED_INSUFFICIENT_OBSERVATIONS
            else:
                verdict = EstimandVerdict.UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE
        else:
            verdict = EstimandVerdict.SUPPORTED
        source_verdicts[rec.source_dataset_id] = verdict

    unsupported_sources = [
        sid for sid, v in source_verdicts.items()
        if v != EstimandVerdict.SUPPORTED
    ]

    if independence_violations:
        return CompositionFeasibilityReport(
            feasibility=CompositionFeasibility.UNSUPPORTED_NOT_INDEPENDENT,
            sources_requested=[r.source_dataset_id for r in source_records],
            source_verdicts=source_verdicts,
            independence_violations=independence_violations,
            domain_violations=domain_violations,
            reason=" | ".join(independence_violations),
            recommendation=(
                "To run a source composition experiment, provide at least two "
                "genuinely independent sources that do not share observational inputs. "
                "OISST and ARGO cannot be used as independent sources for this purpose."
            ),
        )

    if domain_violations:
        return CompositionFeasibilityReport(
            feasibility=CompositionFeasibility.UNSUPPORTED_DOMAIN_MISMATCH,
            sources_requested=[r.source_dataset_id for r in source_records],
            source_verdicts=source_verdicts,
            independence_violations=independence_violations,
            domain_violations=domain_violations,
            reason=" | ".join(domain_violations),
            recommendation=(
                "Ensure all sources cover the study domain "
                "(Bay of Bengal: 5–15°N, 80–90°E) for the study period."
            ),
        )

    if unsupported_sources:
        source_details = "; ".join(
            f"{sid}: {source_verdicts[sid].value} (span={next(r.span_days for r in source_records if r.source_dataset_id == sid):.1f} days)"
            for sid in unsupported_sources
        )
        return CompositionFeasibilityReport(
            feasibility=CompositionFeasibility.UNSUPPORTED_INSUFFICIENT_DATA,
            sources_requested=[r.source_dataset_id for r in source_records],
            source_verdicts=source_verdicts,
            independence_violations=[],
            domain_violations=domain_violations,
            reason=(
                f"One or more sources have insufficient data for trend-estimand feasibility: "
                f"{source_details}. "
                f"Minimum span required: {MIN_ANNUAL_CYCLE_DAYS:.1f} days per source."
            ),
            recommendation=(
                f"Collect at least {MIN_ANNUAL_CYCLE_DAYS:.0f} days of observations per source "
                "over the study domain before running a source composition experiment. "
                "ARGO cache currently covers January 2024 (30 days); "
                "multi-year ARGO ingestion is required."
            ),
        )

    return CompositionFeasibilityReport(
        feasibility=CompositionFeasibility.SUPPORTED,
        sources_requested=[r.source_dataset_id for r in source_records],
        source_verdicts=source_verdicts,
        independence_violations=[],
        domain_violations=[],
        reason="All composition requirements are satisfied.",
        recommendation="Proceed with source composition experiment.",
    )


def describe_current_archive_composition_status() -> Dict[str, object]:
    """
    Return a summary of why source composition experiments cannot currently execute,
    with specific data gaps for each registered source.

    This is not a live database query — it reflects the documented archive state
    as of 2026-12-18.  Run data ingestion scripts to update the archive.
    """
    return {
        "assessment_date": "2026-12-18",
        "status": "UNSUPPORTED_INSUFFICIENT_DATA",
        "summary": (
            "No source composition experiment can execute with the current archive. "
            "A genuine composition test requires at least two independently sourced, "
            "geographically co-located, multi-year (≥365.25-day) observation records."
        ),
        "source_status": {
            "noaa_oisst_v21": {
                "span_days": 1826,
                "verdict": "SUPPORTED",
                "note": "Only source with sufficient span. No composition to vary with a single source.",
            },
            "argo_jan_2024": {
                "span_days": 30.4,
                "verdict": "UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE",
                "note": (
                    "30 days (8.3% of annual cycle). "
                    "Multi-year ingestion required."
                ),
            },
            "rama_2024": {
                "span_days": "unknown",
                "verdict": "UNSUPPORTED_DOMAIN_MISMATCH",
                "note": "8°S 65°E — outside Bay of Bengal study domain (5–15°N, 80–90°E).",
            },
            "rama_2021": {
                "span_days": 0,
                "verdict": "UNSUPPORTED_INSUFFICIENT_OBSERVATIONS",
                "note": "0 QC-accepted observations.",
            },
        },
        "independence_constraint": (
            "OISST and ARGO are NOT independent: OISST v2.1 bias correction incorporates "
            "in-situ ARGO data. Cross-source comparison between them is descriptive only."
        ),
        "path_to_support": (
            "1. Ingest multi-year ARGO data (2021–2025) for the Bay of Bengal domain.\n"
            "2. Identify a second source that is genuinely independent of OISST.\n"
            "3. Verify ≥365.25-day overlap in time and geography.\n"
            "4. Run the composition experiment through the application."
        ),
    }
