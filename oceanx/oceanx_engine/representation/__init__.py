"""
OceanX Representation Engine Package.

Exposes typed contracts, exact spherical quadrangle area calculations,
spatial coarsening routines, representation builders, and RFC 8785 manifest tools.
"""

from oceanx.oceanx_engine.representation.contracts import (
    AreaAccountingSummary,
    RepresentationConfig,
    RepresentationID,
    RepresentationManifest,
    RepresentationProvenance,
)
from oceanx.oceanx_engine.representation.canonicalization import (
    compute_canonical_sha256,
    jcs_canonicalize,
    normalize_to_jcs,
)
from oceanx.oceanx_engine.representation.spherical import (
    EARTH_RADIUS_AUTHALIC_KM,
    EARTH_RADIUS_MEAN_KM,
    compare_exact_vs_cosine_weights,
    compute_exact_grid_cell_areas,
    compute_grid_cell_boundaries,
    compute_spherical_quadrangle_area,
)
from oceanx.oceanx_engine.representation.coarsening import (
    coarsen_spatial_representation,
    summarize_coarse_area_accounting,
)
from oceanx.oceanx_engine.representation.builder import (
    FROZEN_REPRESENTATIONS,
    attach_baseline_area_accounting,
    build_all_representations,
    build_representation,
    generate_representation_manifest,
    prepare_harmonic_regression_input,
    validate_representation,
)

__all__ = [
    # Contracts
    "RepresentationID",
    "RepresentationConfig",
    "AreaAccountingSummary",
    "RepresentationProvenance",
    "RepresentationManifest",
    "FROZEN_REPRESENTATIONS",
    # Spherical
    "EARTH_RADIUS_AUTHALIC_KM",
    "EARTH_RADIUS_MEAN_KM",
    "compute_spherical_quadrangle_area",
    "compute_grid_cell_boundaries",
    "compute_exact_grid_cell_areas",
    "compare_exact_vs_cosine_weights",
    # Coarsening
    "coarsen_spatial_representation",
    "summarize_coarse_area_accounting",
    # Builder
    "attach_baseline_area_accounting",
    "build_representation",
    "build_all_representations",
    "generate_representation_manifest",
    "prepare_harmonic_regression_input",
    "validate_representation",
    # Canonicalization
    "normalize_to_jcs",
    "jcs_canonicalize",
    "compute_canonical_sha256",
]
