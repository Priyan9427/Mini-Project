"""
Ingestion package for NOAA OISST v2.1 and Multisource Ocean Observations (ARGO / RAMA / BOBOA).
"""

from oceanx.oceanx_engine.ingestion.cache import NetCDFCache, CacheCorruptionError
from oceanx.oceanx_engine.ingestion.validation import (
    ValidationError,
    CoordinateError,
    VariableError,
    validate_coordinates,
    validate_variables,
    validate_spatial_subset,
    validate_temporal_subset,
)
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor, OISSTDownloadError
from oceanx.oceanx_engine.ingestion.dataset_assembly import (
    assemble_multi_year_dataset,
    DatasetAssemblyError,
)
from oceanx.oceanx_engine.ingestion.multisource_cache import (
    MultisourceCache,
    MultisourceDownloadError,
    MultisourceSecurityError,
)
from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor
from oceanx.oceanx_engine.ingestion.rama import RamaIngestor
from oceanx.oceanx_engine.ingestion.compatibility import (
    describe_noaa_oisst_source_record,
    evaluate_source_compatibility,
)
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    CompatibilityReport,
    CompatibilityStatus,
    DepthScope,
    ObservationGeometry,
    PointProfileObservation,
    SourceCatalogEntry,
    SourceDatasetRecord,
    SourceSystem,
)

__all__ = [
    "NetCDFCache",
    "CacheCorruptionError",
    "ValidationError",
    "CoordinateError",
    "VariableError",
    "validate_coordinates",
    "validate_variables",
    "validate_spatial_subset",
    "validate_temporal_subset",
    "OISSTIngestor",
    "OISSTDownloadError",
    "assemble_multi_year_dataset",
    "DatasetAssemblyError",
    "MultisourceCache",
    "MultisourceDownloadError",
    "MultisourceSecurityError",
    "ArgoIngestor",
    "RamaIngestor",
    "describe_noaa_oisst_source_record",
    "evaluate_source_compatibility",
    "CompatibilityReport",
    "CompatibilityStatus",
    "DepthScope",
    "ObservationGeometry",
    "PointProfileObservation",
    "SourceCatalogEntry",
    "SourceDatasetRecord",
    "SourceSystem",
]
