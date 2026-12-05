"""
Modular Multidimensional Representation Generation Engine (Implementation 02).
"""

from oceanx.oceanx_engine.representation.generators.base import (
    CoverageSnapshot,
    TRANSFORMATION_ENGINE_VERSION,
    TransformationExecutionResult,
    TransformationProvenanceRecord,
    compute_gridded_coverage_snapshot,
    compute_gridded_data_sha256,
    compute_point_coverage_snapshot,
    estimate_configuration_workload,
    make_transformation_id,
)
from oceanx.oceanx_engine.representation.generators.composition import SourceCompositionGenerator
from oceanx.oceanx_engine.representation.generators.depth import DepthRepresentationGenerator
from oceanx.oceanx_engine.representation.generators.protocol import (
    ControlledRepresentationGenerator,
    GeneratedConfigEntry,
    GenerationProtocolRequest,
    GenerationProtocolSummary,
    materialize_gridded_configuration,
)
from oceanx.oceanx_engine.representation.generators.registry import (
    TransformationRegistry,
    TransformationReplayReport,
)
from oceanx.oceanx_engine.representation.generators.sampling import SamplingRepresentationGenerator
from oceanx.oceanx_engine.representation.generators.spatial import SpatialRepresentationGenerator
from oceanx.oceanx_engine.representation.generators.temporal import TemporalRepresentationGenerator

__all__ = [
    "ControlledRepresentationGenerator",
    "CoverageSnapshot",
    "DepthRepresentationGenerator",
    "GeneratedConfigEntry",
    "GenerationProtocolRequest",
    "GenerationProtocolSummary",
    "SamplingRepresentationGenerator",
    "SourceCompositionGenerator",
    "SpatialRepresentationGenerator",
    "TRANSFORMATION_ENGINE_VERSION",
    "TemporalRepresentationGenerator",
    "TransformationExecutionResult",
    "TransformationProvenanceRecord",
    "TransformationRegistry",
    "TransformationReplayReport",
    "compute_gridded_coverage_snapshot",
    "compute_gridded_data_sha256",
    "compute_point_coverage_snapshot",
    "estimate_configuration_workload",
    "make_transformation_id",
    "materialize_gridded_configuration",
]
