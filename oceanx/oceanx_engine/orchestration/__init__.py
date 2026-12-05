"""
OceanX Experiment Orchestration, Provenance, and Reproducibility Package.

Provides clean public interfaces for:
- EvidenceConfiguration and AnalysisSpecification contracts
- Frozen experiment manifests with RFC 8785 canonical hashes
- Validated experiment lifecycle state machine
- Cryptographic provenance tracking (source, transformation, analysis, software)
- Parallel compute services and execution benchmarking
- Deterministic experiment runner
- SQLite WAL persistence and artifact storage
"""

from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisProvenance,
    AnalysisSpecification,
    ArtifactMetadata,
    CapabilityStatus,
    ComparisonExecutionResult,
    ComparisonSpecification,
    EvidenceComposition,
    EvidenceConfiguration,
    EvidenceRepresentation,
    ExperimentExecutionSummary,
    ExperimentManifestModel,
    ExperimentProvenanceRecord,
    ExperimentResult,
    LifecycleEvent,
    LifecycleState,
    RepresentationExecutionResult,
    SoftwareProvenance,
    SourceProvenance,
    TransformationProvenance,
)
from oceanx.oceanx_engine.orchestration.lifecycle import (
    InvalidStateTransitionError,
    LifecycleManager,
)
from oceanx.oceanx_engine.orchestration.manifest import (
    build_experiment_manifest,
    create_frozen_comparisons,
    create_frozen_evidence_configurations,
)
from oceanx.oceanx_engine.orchestration.parallel import (
    ParallelComputeService,
    benchmark_sequential_vs_parallel,
)
from oceanx.oceanx_engine.orchestration.persistence import (
    DEFAULT_ARTIFACT_DIR,
    DEFAULT_DB_PATH,
    ExperimentDatabase,
)
from oceanx.oceanx_engine.orchestration.provenance import (
    build_experiment_provenance,
    capture_software_provenance,
    compute_analysis_spec_hash,
    compute_config_hash,
    compute_file_sha256,
)
from oceanx.oceanx_engine.orchestration.runner import (
    ExperimentRunner,
    derive_deterministic_seed,
)
from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    ANALYSIS_ENGINE_VERSION,
    ORCHESTRATION_ENGINE_VERSION,
    AlternativeRunRecord,
    AnalysisProcedureLock,
    BaselineFindingRecord,
    ControlledInvestigationResult,
    InvestigationReplayVerification,
    InvestigationRunOutcome,
    PlatformEvaluationSummary,
    ReproducibilityLineage,
    SchedulePolicy,
    ScheduleProgressSnapshot,
)
from oceanx.oceanx_engine.orchestration.investigation_engine import (
    BaselineInvestigationExecutor,
    ControlledInvestigationEngine,
    InvestigationScheduler,
    RepeatedAnalysisRunner,
    build_analysis_procedure_lock,
    verify_analysis_procedure_locked,
)

__all__ = [
    # Contracts
    "CapabilityStatus",
    "LifecycleState",
    "LifecycleEvent",
    "EvidenceRepresentation",
    "EvidenceComposition",
    "EvidenceConfiguration",
    "AnalysisSpecification",
    "ComparisonSpecification",
    "ExperimentManifestModel",
    "SourceProvenance",
    "TransformationProvenance",
    "AnalysisProvenance",
    "SoftwareProvenance",
    "ExperimentProvenanceRecord",
    "ArtifactMetadata",
    "RepresentationExecutionResult",
    "ComparisonExecutionResult",
    "ExperimentExecutionSummary",
    "ExperimentResult",
    # Lifecycle
    "InvalidStateTransitionError",
    "LifecycleManager",
    # Manifest
    "create_frozen_evidence_configurations",
    "create_frozen_comparisons",
    "build_experiment_manifest",
    # Provenance
    "capture_software_provenance",
    "compute_file_sha256",
    "compute_config_hash",
    "compute_analysis_spec_hash",
    "build_experiment_provenance",
    # Persistence
    "DEFAULT_DB_PATH",
    "DEFAULT_ARTIFACT_DIR",
    "ExperimentDatabase",
    # Parallel
    "ParallelComputeService",
    "benchmark_sequential_vs_parallel",
    # Runner
    "derive_deterministic_seed",
    "ExperimentRunner",
    # Implementation 03: Controlled Investigation Engine
    "ANALYSIS_ENGINE_VERSION",
    "ORCHESTRATION_ENGINE_VERSION",
    "InvestigationRunOutcome",
    "AnalysisProcedureLock",
    "BaselineFindingRecord",
    "ReproducibilityLineage",
    "SchedulePolicy",
    "ScheduleProgressSnapshot",
    "AlternativeRunRecord",
    "ControlledInvestigationResult",
    "InvestigationReplayVerification",
    "PlatformEvaluationSummary",
    "BaselineInvestigationExecutor",
    "RepeatedAnalysisRunner",
    "InvestigationScheduler",
    "ControlledInvestigationEngine",
    "build_analysis_procedure_lock",
    "verify_analysis_procedure_locked",
]
