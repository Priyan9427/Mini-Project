"""
Preprocessing package for spatial, temporal, and masking operations.
"""

from oceanx.oceanx_engine.preprocessing.spatial import (
    extract_spatial_subset,
    calculate_cell_weights,
    compute_spatial_mean,
)
from oceanx.oceanx_engine.preprocessing.temporal import (
    extract_temporal_subset,
    aggregate_temporal_resolution,
)
from oceanx.oceanx_engine.preprocessing.missing import (
    assess_missingness,
    apply_analysis_mask,
    verify_no_zero_filling,
)
from oceanx.oceanx_engine.preprocessing.masks import (
    load_official_noaa_land_sea_mask,
    create_geographic_ocean_mask,
    create_valid_sst_mask,
    create_analysis_mask,
    calculate_grid_cell_coverage,
    calculate_geographic_ocean_fraction,
    calculate_area_weighted_coverage,
    calculate_coverage_fraction,
    verify_pilot_coverage,
)

__all__ = [
    "extract_spatial_subset",
    "calculate_cell_weights",
    "compute_spatial_mean",
    "extract_temporal_subset",
    "aggregate_temporal_resolution",
    "assess_missingness",
    "apply_analysis_mask",
    "verify_no_zero_filling",
    "load_official_noaa_land_sea_mask",
    "create_geographic_ocean_mask",
    "create_valid_sst_mask",
    "create_analysis_mask",
    "calculate_grid_cell_coverage",
    "calculate_geographic_ocean_fraction",
    "calculate_area_weighted_coverage",
    "calculate_coverage_fraction",
    "verify_pilot_coverage",
]
