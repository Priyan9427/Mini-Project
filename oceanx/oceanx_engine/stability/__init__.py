"""
OceanX Implementation 04:
Stability Comparison, Conclusion Flip Detection, Instability Attribution,
and Multidimensional Stability Profile Engine.
"""

from oceanx.oceanx_engine.stability.attribution import (
    DIMENSION_DISPLAY_LABELS,
    DimensionInstabilityEvidence,
    InstabilityAttributionEngine,
    InstabilityAttributionReport,
    InteractionAttribution,
    SUPPORTED_ATTRIBUTION_DIMENSIONS,
    resolve_fine_dimensions,
)
from oceanx.oceanx_engine.stability.benchmarks import (
    StabilityBenchmarkEvaluation,
    SyntheticScenarioResult,
    evaluate_stability_detection_benchmarks,
)
from oceanx.oceanx_engine.stability.comparator import (
    ComparisonCategory,
    ConclusionChangeDetector,
    ConclusionFlipType,
    FindingComparisonEngine,
    FindingComparisonRecord,
)
from oceanx.oceanx_engine.stability.normalizer import (
    EligibilityStatus,
    NormalizedFinding,
    evaluate_comparison_eligibility,
    normalize_alternative_run,
    normalize_baseline_finding,
)
from oceanx.oceanx_engine.stability.profile import (
    DimensionProfileEntry,
    DimensionStabilityLevel,
    MultidimensionalStabilityProfile,
    analyze_controlled_investigation_stability,
    build_multidimensional_stability_profile,
)
from oceanx.oceanx_engine.stability.reporting import build_controlled_investigation_report

__all__ = [
    "EligibilityStatus",
    "NormalizedFinding",
    "evaluate_comparison_eligibility",
    "normalize_baseline_finding",
    "normalize_alternative_run",
    "ComparisonCategory",
    "ConclusionFlipType",
    "FindingComparisonRecord",
    "ConclusionChangeDetector",
    "FindingComparisonEngine",
    "SUPPORTED_ATTRIBUTION_DIMENSIONS",
    "DIMENSION_DISPLAY_LABELS",
    "DimensionInstabilityEvidence",
    "InteractionAttribution",
    "InstabilityAttributionReport",
    "InstabilityAttributionEngine",
    "resolve_fine_dimensions",
    "DimensionStabilityLevel",
    "DimensionProfileEntry",
    "MultidimensionalStabilityProfile",
    "build_multidimensional_stability_profile",
    "analyze_controlled_investigation_stability",
    "SyntheticScenarioResult",
    "StabilityBenchmarkEvaluation",
    "evaluate_stability_detection_benchmarks",
    "build_controlled_investigation_report",
]
