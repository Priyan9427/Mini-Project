"""Real multisource ocean-evidence integration for OceanX.

This package connects genuine ARGO profiling-float and RAMA mooring observations
to OceanX's representation-aware stability workflow, and it draws an explicit
line between what the ratified statistical machinery can answer and what it
cannot.

Design rules (non-negotiable)
-----------------------------
1. **No fabricated comparability.** A source pair is only analysed under a mode
   that the ratified evidence-comparability policy permits.
2. **No fabricated statistics.** The ratified trend/TOST/RSI estimator requires
   the Model A annual harmonic to be identifiable, which requires at least one
   full annual cycle of support. When a source cannot supply that support the
   workflow returns ``UNSUPPORTED`` and performs a *descriptive* comparison only.
3. **No fabricated quality.** QC state is resolved explicitly. Missing QC is
   never acceptance.
4. **Provenance is preserved.** Every harmonised record keeps the original
   observation identity, source file, source checksum, and transformation list.

Modules
-------
``contract``
    Formal comparability contract and annual-cycle feasibility quantification.
``harmonization``
    Unit guards, nearest-cell / same-day matching, depth-window enforcement.
``agreement``
    Descriptive (non-inferential) agreement statistics.
``experiment``
    End-to-end orchestration producing reproducible evidence JSON.
"""

from oceanx.oceanx_engine.multisource.agreement import (
    DescriptiveAgreement,
    compute_descriptive_agreement,
)
from oceanx.oceanx_engine.multisource.contract import (
    MIN_ANNUAL_CYCLE_DAYS,
    RATIFIED_BASELINE_DAYS,
    ContractAssessment,
    EstimandVerdict,
    assess_trend_estimand_feasibility,
    build_descriptive_contract,
    observed_span_days,
)
from oceanx.oceanx_engine.multisource.harmonization import (
    BOB_BBOX,
    HarmonizationError,
    HarmonizedPair,
    OisstDay,
    haversine_km,
    match_near_surface_to_oisst,
    nearest_grid_center,
    require_celsius,
)

__all__ = [
    "BOB_BBOX",
    "MIN_ANNUAL_CYCLE_DAYS",
    "RATIFIED_BASELINE_DAYS",
    "ContractAssessment",
    "DescriptiveAgreement",
    "EstimandVerdict",
    "HarmonizationError",
    "HarmonizedPair",
    "OisstDay",
    "assess_trend_estimand_feasibility",
    "build_descriptive_contract",
    "compute_descriptive_agreement",
    "haversine_km",
    "match_near_surface_to_oisst",
    "nearest_grid_center",
    "observed_span_days",
    "require_celsius",
]
