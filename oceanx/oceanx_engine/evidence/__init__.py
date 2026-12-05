"""
OceanX Evidence Configuration & Scientific Validation Engine.
"""

from oceanx.oceanx_engine.evidence.registry import (
    EvidenceComparisonReport,
    EvidenceConfigurationRegistry,
    EvidenceDimensionDiff,
    RegisteredEvidenceConfig,
    RegistryValidationGateError,
    compare_evidence_specs,
)
from oceanx.oceanx_engine.evidence.schemas import (
    DatasetCapabilityContext,
    DepthRepresentationSpec,
    EvidenceConfigSpec,
    FormalRepresentationSpec,
    NOAA_BASELINE_DATASET_ID,
    SamplingRepresentationSpec,
    SourceCompositionSpec,
    SourceSelectionSpec,
    SpatialRepresentationSpec,
    TemporalRepresentationSpec,
    TemporalWindowSpec,
    build_configs_from_legacy_map,
)
from oceanx.oceanx_engine.evidence.validator import (
    EvidenceValidationResult,
    ScientificEvidenceValidator,
    ValidationOutcome,
    ValidationRuleFinding,
)

__all__ = [
    "DatasetCapabilityContext",
    "DepthRepresentationSpec",
    "EvidenceComparisonReport",
    "EvidenceConfigSpec",
    "EvidenceConfigurationRegistry",
    "EvidenceDimensionDiff",
    "EvidenceValidationResult",
    "FormalRepresentationSpec",
    "NOAA_BASELINE_DATASET_ID",
    "RegisteredEvidenceConfig",
    "RegistryValidationGateError",
    "SamplingRepresentationSpec",
    "ScientificEvidenceValidator",
    "SourceCompositionSpec",
    "SourceSelectionSpec",
    "SpatialRepresentationSpec",
    "TemporalRepresentationSpec",
    "TemporalWindowSpec",
    "ValidationOutcome",
    "ValidationRuleFinding",
    "build_configs_from_legacy_map",
    "compare_evidence_specs",
]
