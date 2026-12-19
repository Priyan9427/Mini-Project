"""
OceanX Statistical Inference, Uncertainty Quantification, and Finding Stability Engine.

Exposes typed contracts and methods for:
- Regional SST series calculation with dynamic valid area weighting.
- Frequency-aware Newey-West HAC inference.
- Politis-White Moving Block Bootstrap (MBB).
- Paired uncertainty estimation and covariance preservation.
- Circular phase and spatial parameter map comparison.
- TOST practical equivalence testing and stability classification.
- Single-factor finding discrepancy attribution.
"""

from oceanx.oceanx_engine.analysis.contracts import (
    AttributionResult,
    BootstrapResult,
    HACInferenceResult,
    InteractionEffect,
    PairedInferenceResult,
    RegionalTimeSeriesResult,
    RegionalTrendResult,
    SpatialComparisonResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.regional import (
    aggregate_pixel_trends,
    compute_regional_sst_series,
    compute_regional_trend_from_pixel_trends,
)
from oceanx.oceanx_engine.analysis.hac import (
    compute_frequency_aware_bandwidth,
    compute_hac_covariance,
    fit_harmonic_regression_with_hac,
)
from oceanx.oceanx_engine.analysis.bootstrap import (
    generate_circular_block_indices,
    run_moving_block_bootstrap,
    select_politis_white_block_length,
)
from oceanx.oceanx_engine.analysis.paired import (
    compute_paired_trend_inference,
)
from oceanx.oceanx_engine.analysis.spatial_comparison import (
    compare_parameter_maps,
    compute_circular_correlation,
    compute_circular_difference,
    compute_circular_mean,
)
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
)
from oceanx.oceanx_engine.analysis.attribution import (
    attribute_representation_effect,
)

__all__ = [
    # Contracts
    "StabilityStatus",
    "RegionalTimeSeriesResult",
    "RegionalTrendResult",
    "HACInferenceResult",
    "BootstrapResult",
    "PairedInferenceResult",
    "SpatialComparisonResult",
    "StabilityClassificationResult",
    "AttributionResult",
    "InteractionEffect",
    "DEFAULT_PROT_THRESHOLD",
    # Regional
    "compute_regional_sst_series",
    "compute_regional_trend_from_pixel_trends",
    "aggregate_pixel_trends",
    # HAC
    "compute_frequency_aware_bandwidth",
    "compute_hac_covariance",
    "fit_harmonic_regression_with_hac",
    # Bootstrap
    "select_politis_white_block_length",
    "generate_circular_block_indices",
    "run_moving_block_bootstrap",
    # Paired
    "compute_paired_trend_inference",
    # Spatial Comparison
    "compute_circular_difference",
    "compute_circular_mean",
    "compute_circular_correlation",
    "compare_parameter_maps",
    # Stability
    "classify_finding_stability",
    # Attribution
    "attribute_representation_effect",
]
