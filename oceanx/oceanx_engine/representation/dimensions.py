"""
Canonical Representation-Dimension Taxonomy.

OceanX varies the representation of one fixed body of evidence across seven
distinct scientific interventions. Historically several of these interventions
were collapsed into a single "spatial"/"temporal" bucket, which corrupted the
RSI sub-index mapping, instability attribution, and Method B routing.

This module is the single source of truth for dimension identity. Every
consumer (investigation engine, RSI, attribution, Method B, evidence schemas)
must resolve dimensions through this module rather than through ad-hoc string
matching.

Design rules
------------
1. Seven canonical dimensions, each with a unique identity.
2. Unambiguous legacy aliases resolve deterministically.
3. Ambiguous legacy buckets (``spatial``/``temporal``) are **never** silently
   mapped to a resolution dimension; they raise unless the caller explicitly
   chooses how to interpret them.
4. Unknown dimensions raise instead of falling back to a default.
5. Execution capability is recorded honestly: a dimension may be a valid
   identity (schema) without being executable by the current pipeline.
"""

from __future__ import annotations

from enum import Enum
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


class RepresentationDimension(str, Enum):
    """The seven canonical representation dimensions."""

    SPATIAL_RESOLUTION = "spatial_resolution"
    TEMPORAL_RESOLUTION = "temporal_resolution"
    SAMPLING_DENSITY = "sampling_density"
    TEMPORAL_WINDOW = "temporal_window"
    SPATIAL_SUBDOMAIN = "spatial_subdomain"
    DEPTH_REGIME = "depth_regime"
    SOURCE_COMPOSITION = "source_composition"

    @property
    def has_rsi_subindex(self) -> bool:
        """Whether RSI Option A defines a dedicated sub-index for this dimension.

        RSI Option A exposes only temporal, spatial, and sampling sub-indices.
        The remaining dimensions contribute to the overall mean only; this is a
        documented limitation, not a hidden mapping.
        """
        return self in RSI_SUBINDEX_DIMENSIONS


class DimensionExecutionCapability(str, Enum):
    """Honest execution status of a representation dimension in the engine."""

    #: Fully wired through validation, materialization, inference, and reporting.
    IMPLEMENTED_AND_EXECUTABLE = "IMPLEMENTED_AND_EXECUTABLE"
    #: Works but is not exercised end-to-end / has a documented restriction.
    PARTIALLY_IMPLEMENTED = "PARTIALLY_IMPLEMENTED"
    #: Identity and schema exist, but no execution path materializes it.
    SCHEMA_ONLY = "SCHEMA_ONLY"
    #: Physically or contractually not supported by the current data product.
    UNSUPPORTED = "UNSUPPORTED"


class DimensionResolutionError(ValueError):
    """Base error for dimension identity resolution failures."""


class UnknownRepresentationDimension(DimensionResolutionError):
    """Raised when a dimension name belongs to no canonical identity or alias."""


class AmbiguousLegacyDimension(DimensionResolutionError):
    """Raised when a legacy bucket name cannot be resolved without a choice.

    ``spatial`` may mean spatial *resolution* or spatial *subdomain*;
    ``temporal`` may mean temporal *cadence* or temporal *window*. Silently
    choosing resolution is exactly the defect this module exists to prevent.
    """


# ---------------------------------------------------------------------------
# Alias tables
# ---------------------------------------------------------------------------

#: Deterministic, unambiguous aliases -> canonical identity.
LEGACY_ALIASES: Dict[str, RepresentationDimension] = {
    # Spatial resolution
    "spatial_resolution": RepresentationDimension.SPATIAL_RESOLUTION,
    "spatial_scale": RepresentationDimension.SPATIAL_RESOLUTION,
    "spatial_coarsening": RepresentationDimension.SPATIAL_RESOLUTION,
    "grid_resolution": RepresentationDimension.SPATIAL_RESOLUTION,
    # Temporal resolution
    "temporal_resolution": RepresentationDimension.TEMPORAL_RESOLUTION,
    "temporal_scale": RepresentationDimension.TEMPORAL_RESOLUTION,
    "temporal_aggregation": RepresentationDimension.TEMPORAL_RESOLUTION,
    "cadence": RepresentationDimension.TEMPORAL_RESOLUTION,
    # Sampling density
    "sampling_density": RepresentationDimension.SAMPLING_DENSITY,
    "sampling": RepresentationDimension.SAMPLING_DENSITY,
    "subsampling": RepresentationDimension.SAMPLING_DENSITY,
    # Temporal window
    "temporal_window": RepresentationDimension.TEMPORAL_WINDOW,
    "window": RepresentationDimension.TEMPORAL_WINDOW,
    "seasonal_selection": RepresentationDimension.TEMPORAL_WINDOW,
    "study_period": RepresentationDimension.TEMPORAL_WINDOW,
    # Spatial subdomain
    "spatial_subdomain": RepresentationDimension.SPATIAL_SUBDOMAIN,
    "subdomain": RepresentationDimension.SPATIAL_SUBDOMAIN,
    "bounding_box": RepresentationDimension.SPATIAL_SUBDOMAIN,
    "spatial_subset": RepresentationDimension.SPATIAL_SUBDOMAIN,
    # Depth regime
    "depth_regime": RepresentationDimension.DEPTH_REGIME,
    "depth": RepresentationDimension.DEPTH_REGIME,
    "depth_layer": RepresentationDimension.DEPTH_REGIME,
    "vertical_regime": RepresentationDimension.DEPTH_REGIME,
    # Source composition
    "source_composition": RepresentationDimension.SOURCE_COMPOSITION,
    "composition": RepresentationDimension.SOURCE_COMPOSITION,
    "source": RepresentationDimension.SOURCE_COMPOSITION,
    "source_dependency": RepresentationDimension.SOURCE_COMPOSITION,
    "observation_subset": RepresentationDimension.SOURCE_COMPOSITION,
}

#: Legacy buckets that are genuinely ambiguous. Each maps to the set of
#: canonical identities it could denote; resolution requires an explicit choice.
AMBIGUOUS_LEGACY_DIMENSIONS: Dict[str, Tuple[RepresentationDimension, ...]] = {
    "spatial": (
        RepresentationDimension.SPATIAL_RESOLUTION,
        RepresentationDimension.SPATIAL_SUBDOMAIN,
    ),
    "temporal": (
        RepresentationDimension.TEMPORAL_RESOLUTION,
        RepresentationDimension.TEMPORAL_WINDOW,
    ),
}

#: Sentinel used by callers that must record "we could not resolve this".
UNRESOLVED_DIMENSION = "unresolved_representation_dimension"

#: RSI Option A supports exactly these three sub-indices.
RSI_SUBINDEX_DIMENSIONS: Tuple[RepresentationDimension, ...] = (
    RepresentationDimension.TEMPORAL_RESOLUTION,
    RepresentationDimension.SPATIAL_RESOLUTION,
    RepresentationDimension.SAMPLING_DENSITY,
)

#: Human-readable labels (report/UI presentation only).
DIMENSION_LABELS: Dict[RepresentationDimension, str] = {
    RepresentationDimension.SPATIAL_RESOLUTION: "Spatial Resolution",
    RepresentationDimension.TEMPORAL_RESOLUTION: "Temporal Resolution",
    RepresentationDimension.SAMPLING_DENSITY: "Sampling Density",
    RepresentationDimension.TEMPORAL_WINDOW: "Temporal Window / Season",
    RepresentationDimension.SPATIAL_SUBDOMAIN: "Spatial Subdomain",
    RepresentationDimension.DEPTH_REGIME: "Depth Regime",
    RepresentationDimension.SOURCE_COMPOSITION: "Source Composition",
}

#: Verified execution capability per dimension.
#:
#: This reflects the current engine state: 5 of 7 dimensions are fully wired
#: end to end for genuine NOAA OISST representation experiments (spatial
#: resolution, temporal resolution, sampling density, temporal window/season,
#: spatial subdomain). Depth regime is partial: genuine in-situ ingestion, QC
#: and descriptive depth slicing execute, but cross-depth statistical
#: trend/stability/TOST inference against surface-only OISST is unsupported.
#: Source composition is schema only: compositions are validated and reported as
#: NOT_COMPARABLE, and no path materializes a composition change. Do not upgrade
#: a value without a passing end-to-end execution test and genuine observational
#: evidence.
DIMENSION_CAPABILITIES: Dict[RepresentationDimension, DimensionExecutionCapability] = {
    RepresentationDimension.SPATIAL_RESOLUTION: (
        DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    ),
    RepresentationDimension.TEMPORAL_RESOLUTION: (
        DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    ),
    RepresentationDimension.SAMPLING_DENSITY: (
        DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    ),
    RepresentationDimension.TEMPORAL_WINDOW: (
        DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    ),
    RepresentationDimension.SPATIAL_SUBDOMAIN: (
        DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE
    ),
    RepresentationDimension.DEPTH_REGIME: (
        DimensionExecutionCapability.PARTIALLY_IMPLEMENTED
    ),
    RepresentationDimension.SOURCE_COMPOSITION: (
        DimensionExecutionCapability.PARTIALLY_IMPLEMENTED
    ),
}

#: Canonical dimension -> legacy attribution bucket (backward compatibility).
CANONICAL_TO_ATTRIBUTION_BUCKET: Dict[RepresentationDimension, str] = {
    RepresentationDimension.SPATIAL_RESOLUTION: "spatial_scale",
    RepresentationDimension.TEMPORAL_RESOLUTION: "temporal_scale",
    RepresentationDimension.SAMPLING_DENSITY: "sampling_density",
    RepresentationDimension.TEMPORAL_WINDOW: "temporal_window",
    RepresentationDimension.SPATIAL_SUBDOMAIN: "spatial_subdomain",
    RepresentationDimension.DEPTH_REGIME: "depth",
    RepresentationDimension.SOURCE_COMPOSITION: "source_dependency",
}

#: Legacy attribution bucket -> canonical dimension.
ATTRIBUTION_BUCKET_TO_CANONICAL: Dict[str, RepresentationDimension] = {
    bucket: dim for dim, bucket in CANONICAL_TO_ATTRIBUTION_BUCKET.items()
}


# ---------------------------------------------------------------------------
# Resolution API
# ---------------------------------------------------------------------------

def resolve_dimension(name: str) -> RepresentationDimension:
    """Resolve a name to a canonical dimension, strictly.

    Raises ``AmbiguousLegacyDimension`` for ambiguous legacy buckets and
    ``UnknownRepresentationDimension`` for anything else. There is deliberately
    no default fallback.
    """
    if isinstance(name, RepresentationDimension):
        return name
    if not isinstance(name, str):
        raise UnknownRepresentationDimension(
            f"Representation dimension must be a string or RepresentationDimension, "
            f"got {type(name).__name__}."
        )
    key = name.strip().lower()
    if key in LEGACY_ALIASES:
        return LEGACY_ALIASES[key]
    if key in AMBIGUOUS_LEGACY_DIMENSIONS:
        options = ", ".join(d.value for d in AMBIGUOUS_LEGACY_DIMENSIONS[key])
        raise AmbiguousLegacyDimension(
            f"Legacy dimension '{name}' is ambiguous between: {options}. "
            f"Resolve it explicitly; it is never silently mapped to a resolution axis."
        )
    raise UnknownRepresentationDimension(
        f"Unknown representation dimension '{name}'. "
        f"Valid canonical dimensions: {', '.join(d.value for d in RepresentationDimension)}."
    )


def try_resolve_dimension(name: object) -> Optional[RepresentationDimension]:
    """Non-raising resolution returning ``None`` for unknown/ambiguous input."""
    try:
        return resolve_dimension(name)  # type: ignore[arg-type]
    except DimensionResolutionError:
        return None


def resolve_ambiguous_legacy(
    name: str,
    *,
    as_dimension: RepresentationDimension,
) -> RepresentationDimension:
    """Explicitly interpret an ambiguous legacy bucket as a chosen dimension.

    This is the only sanctioned way to read ``spatial``/``temporal`` legacy
    values. ``as_dimension`` must be one of the options for that bucket.
    """
    key = name.strip().lower()
    options = AMBIGUOUS_LEGACY_DIMENSIONS.get(key)
    if options is None:
        # Not an ambiguous bucket: defer to strict resolution.
        return resolve_dimension(name)
    if isinstance(as_dimension, str):
        as_dimension = resolve_dimension(as_dimension)
    if as_dimension not in options:
        raise AmbiguousLegacyDimension(
            f"'{name}' cannot be interpreted as '{as_dimension.value}'; "
            f"allowed: {', '.join(d.value for d in options)}."
        )
    return as_dimension


def resolve_dimensions(
    names: Iterable[str],
    *,
    strict: bool = True,
) -> List[RepresentationDimension]:
    """Resolve a sequence of dimension names, preserving order and de-duplicating.

    With ``strict=False`` unknown/ambiguous entries are dropped rather than
    raising. Callers must not use that mode to justify a silent collapse; it is
    only for defensive read paths that surface their own warning.
    """
    resolved: List[RepresentationDimension] = []
    for name in names:
        try:
            dim = resolve_dimension(name)
        except DimensionResolutionError:
            if strict:
                raise
            continue
        if dim not in resolved:
            resolved.append(dim)
    return resolved


def single_dimension_or_none(names: Iterable[str]) -> Optional[RepresentationDimension]:
    """Return the sole canonical dimension if exactly one resolves, else ``None``."""
    resolved = resolve_dimensions(names, strict=False)
    if len(resolved) == 1:
        return resolved[0]
    return None


def capability_of(dimension: RepresentationDimension) -> DimensionExecutionCapability:
    """Return the verified execution capability of a canonical dimension."""
    return DIMENSION_CAPABILITIES[dimension]


def capability_report() -> Dict[str, str]:
    """Machine-readable capability map keyed by canonical dimension value."""
    return {dim.value: cap.value for dim, cap in DIMENSION_CAPABILITIES.items()}


__all__ = [
    "AMBIGUOUS_LEGACY_DIMENSIONS",
    "ATTRIBUTION_BUCKET_TO_CANONICAL",
    "AmbiguousLegacyDimension",
    "CANONICAL_TO_ATTRIBUTION_BUCKET",
    "DIMENSION_CAPABILITIES",
    "DIMENSION_LABELS",
    "DimensionExecutionCapability",
    "DimensionResolutionError",
    "LEGACY_ALIASES",
    "RSI_SUBINDEX_DIMENSIONS",
    "RepresentationDimension",
    "UNRESOLVED_DIMENSION",
    "UnknownRepresentationDimension",
    "capability_of",
    "capability_report",
    "resolve_ambiguous_legacy",
    "resolve_dimension",
    "resolve_dimensions",
    "single_dimension_or_none",
    "try_resolve_dimension",
]
