"""
Regional oceanographic aggregation and physical area-weighting engine.

Implements rigorous physical area weighting over valid ocean cells for:
1. Regional SST time series generation:
       T_region(t) = sum_i(A_valid,i(t) * T_i(t)) / sum_i(A_valid,i(t))
   where denominator dynamically reflects true observed spatial support at each time step.

2. Regional trend aggregation from pixel-wise estimates:
       beta_regional = sum_i(A_i * beta_i) / sum_i(A_i)
   where A_i represents the eligible ocean area of pixel i on an authalic sphere.
   Invalid, ineligible, or missing pixels are strictly excluded from the denominator.

Scientific Contracts:
- Earth Model: WGS84 Authalic Sphere (R_E = 6371.0072 km).
- Official NOAA Land-Sea Mask: Binary classification (1 = ocean, 0 = land).
- Inclusive 50% Coverage Policy: At least 50% fractional ocean coverage required (f >= 0.50).
- Non-imputation: Missing values are NEVER treated as zero.
- Complete Diagnostic Accounting: Exposes eligible cell count, total eligible ocean area,
  valid analyzed area, spatial coverage, temporal completeness, excluded cell counts, and
  itemized exclusion reasons.
"""

import logging
from typing import Any, Dict, Optional, Tuple, Union
import numpy as np
import pandas as pd
import xarray as xr

from oceanx.oceanx_engine.analysis.contracts import (
    RegionalTimeSeriesResult,
    RegionalTrendResult,
)
from oceanx.oceanx_engine.ingestion.validation import CoordinateError, VariableError
from oceanx.oceanx_engine.representation.spherical import (
    EARTH_RADIUS_AUTHALIC_KM,
    compute_exact_grid_cell_areas,
)

logger = logging.getLogger(__name__)


def compute_regional_sst_series(
    ds: xr.Dataset,
    var_name: str = "sst",
    min_temporal_availability: Optional[float] = None,
) -> Tuple[xr.DataArray, Dict[str, Any], RegionalTimeSeriesResult]:
    """
    Compute regional SST time series using dynamic valid observed ocean area weighting.

    Parameters:
    -----------
    ds : xr.Dataset
        Input representation dataset (REP_0 through REP_4).
    var_name : str
        Target variable name (default: 'sst').
    min_temporal_availability : Optional[float]
        If set (e.g. 0.95), performs restricted-cell sensitivity analysis by subsetting
        to cells where valid observations exist on at least this fraction of dates.
        The resulting series preserves the actual time-dependent valid observed area.

    Returns:
    --------
    Tuple[xr.DataArray, Dict[str, Any], RegionalTimeSeriesResult]:
        - regional_sst: 1D DataArray of regional SST with dimension ('time',)
        - diagnostics: Dict containing daily valid ocean area, cell counts, coverage %
        - summary: Typed RegionalTimeSeriesResult model
    """
    if min_temporal_availability is not None:
        if not np.isfinite(min_temporal_availability) or not (0.0 < min_temporal_availability <= 1.0):
            raise ValueError(
                f"min_temporal_availability must be a finite float in (0.0, 1.0], got {min_temporal_availability!r}."
            )

    if var_name not in ds.data_vars:
        raise VariableError(f"Variable '{var_name}' not found in dataset.")

    if "time" not in ds.coords:
        raise CoordinateError("Dataset must have 'time' coordinate for regional series.")

    da_var = ds[var_name]
    if "zlev" in da_var.dims:
        da_var = da_var.squeeze("zlev", drop=True)
    if da_var.ndim == 4:
        extra_dims = [d for d in da_var.dims if d not in ("time", "lat", "lon")]
        for d in extra_dims:
            da_var = da_var.isel({d: 0}, drop=True)
    if set(da_var.dims) == {"time", "lat", "lon"}:
        da_var = da_var.transpose("time", "lat", "lon")

    rep_id = str(ds.attrs.get("representation_id", "UNKNOWN"))

    # Resolve static cell areas and geographic mask
    if "cell_area_km2" in ds:
        cell_areas_2d = ds["cell_area_km2"].values.astype(np.float64)
    else:
        # Fallback to spherical calculation if coordinates present, else cosine weights
        if "lat" in ds.coords and "lon" in ds.coords:
            explicit_res = ds.attrs.get("spatial_res_deg")
            if explicit_res is not None or len(ds["lat"]) > 1 or len(ds["lon"]) > 1:
                cell_areas_2d = compute_exact_grid_cell_areas(
                    ds["lat"].values,
                    ds["lon"].values,
                    resolution=float(explicit_res) if explicit_res is not None else None,
                    r_e_km=EARTH_RADIUS_AUTHALIC_KM,
                ).values
            else:
                lat_rad = np.deg2rad(ds["lat"].values)
                weights_1d = np.cos(lat_rad)
                cell_areas_2d = np.tile(weights_1d[:, np.newaxis], (1, len(ds["lon"])))
        else:
            lat_rad = np.deg2rad(ds["lat"].values)
            weights_1d = np.cos(lat_rad)
            cell_areas_2d = np.tile(weights_1d[:, np.newaxis], (1, len(ds["lon"])))

    if "geographic_ocean_mask" in ds:
        geo_mask_2d = ds["geographic_ocean_mask"].values.astype(bool)
        if geo_mask_2d.ndim > 2:
            geo_mask_2d = geo_mask_2d[0]
    else:
        geo_mask_2d = np.ones((len(ds["lat"]), len(ds["lon"])), dtype=bool)

    # Effective ocean area per cell (accounting for fractional ocean coverage if coarsened)
    if "effective_ocean_area_km2" in ds:
        eff_area_2d = ds["effective_ocean_area_km2"].values.astype(np.float64)
        if eff_area_2d.ndim > 2:
            eff_area_2d = eff_area_2d[0]
    else:
        if "fractional_ocean_coverage" in ds:
            frac_2d = ds["fractional_ocean_coverage"].values.astype(np.float64)
            if frac_2d.ndim > 2:
                frac_2d = frac_2d[0]
            eff_area_2d = cell_areas_2d * frac_2d
        else:
            eff_area_2d = cell_areas_2d * geo_mask_2d.astype(np.float64)

    total_effective_ocean_area_km2 = float(np.sum(eff_area_2d))
    n_eligible_ocean_cells = int(np.sum(geo_mask_2d))
    n_total_cells = int(geo_mask_2d.size)

    # Check for restricted-cell sensitivity (>= 95% temporal availability)
    is_restricted = False
    active_cell_mask = geo_mask_2d.copy()

    if min_temporal_availability is not None:
        is_restricted = True
        finite_obs = np.isfinite(da_var.values)
        temporal_frac = np.mean(finite_obs, axis=0)  # (lat, lon)
        qualifying_cells = (temporal_frac >= min_temporal_availability) & geo_mask_2d
        active_cell_mask = qualifying_cells
        n_qualifying = int(np.sum(qualifying_cells))
        retained_pct = (n_qualifying / n_eligible_ocean_cells * 100.0) if n_eligible_ocean_cells > 0 else 0.0
        logger.info(
            f"Restricted-cell sensitivity (>= {min_temporal_availability*100:.0f}% availability): "
            f"{n_qualifying}/{n_eligible_ocean_cells} ocean cells retained ({retained_pct:.1f}%)"
        )
        eff_area_2d = eff_area_2d * active_cell_mask.astype(np.float64)
        total_effective_ocean_area_km2 = float(np.sum(eff_area_2d))

    # Time series arrays
    n_time = len(ds["time"])
    regional_sst_vals = np.full(n_time, np.nan, dtype=np.float64)
    valid_ocean_area_series = np.zeros(n_time, dtype=np.float64)
    valid_cell_count_series = np.zeros(n_time, dtype=np.int32)
    coverage_pct_series = np.zeros(n_time, dtype=np.float64)

    var_3d = da_var.values  # (time, lat, lon)

    # Dynamic calculation at each time step
    for t_idx in range(n_time):
        field_t = var_3d[t_idx]  # (lat, lon)
        valid_t = np.isfinite(field_t) & active_cell_mask

        n_valid_cells = int(np.sum(valid_t))
        valid_cell_count_series[t_idx] = n_valid_cells

        valid_w = eff_area_2d[valid_t]
        valid_area_t = float(np.sum(valid_w)) if n_valid_cells > 0 else 0.0
        if n_valid_cells > 0 and valid_area_t > 0.0:
            # Dynamic weights: exact spherical area of valid ocean cells
            valid_field = field_t[valid_t]
            valid_ocean_area_series[t_idx] = valid_area_t

            # Area-weighted spatial mean: sum_{valid}(A_i * T_i) / sum_{valid}(A_i)
            numerator = float(np.sum(valid_w * valid_field))
            regional_sst_vals[t_idx] = numerator / valid_area_t

            if total_effective_ocean_area_km2 > 0.0:
                coverage_pct_series[t_idx] = (valid_area_t / total_effective_ocean_area_km2) * 100.0
            else:
                coverage_pct_series[t_idx] = 0.0
        else:
            regional_sst_vals[t_idx] = np.nan
            valid_ocean_area_series[t_idx] = 0.0
            coverage_pct_series[t_idx] = 0.0

    # Create 1D DataArray
    regional_da = xr.DataArray(
        regional_sst_vals,
        dims=("time",),
        coords={"time": ds["time"]},
        name=f"regional_{var_name}",
    )
    regional_da.attrs = {
        "long_name": f"Area-weighted regional mean {var_name}",
        "units": "degree_Celsius" if var_name == "sst" else "unknown",
        "representation_id": rep_id,
        "weighting_method": "Dynamic valid observed ocean area A_valid(t)",
        "is_restricted_cell_sensitivity": is_restricted,
    }
    if is_restricted:
        regional_da.attrs["restricted_temporal_threshold"] = min_temporal_availability
        regional_da.attrs["scientific_status"] = (
            "Restricted-cell sensitivity analysis (cells with >= 95% availability). "
            "Does NOT represent fixed spatial support because daily valid area varies."
        )

    # Diagnostic accounting
    mean_valid_area = float(np.mean(valid_ocean_area_series))
    mean_cov_pct = float(np.mean(coverage_pct_series))
    spatial_coverage_fraction = float(mean_cov_pct / 100.0)

    total_possible_obs = n_time * n_eligible_ocean_cells
    actual_obs = int(np.sum(valid_cell_count_series))
    temporal_completeness = float(actual_obs / total_possible_obs) if total_possible_obs > 0 else 0.0

    excluded_cells = n_total_cells - n_eligible_ocean_cells
    exclusion_breakdown = {
        "permanent_land": excluded_cells,
    }

    diagnostics = {
        "valid_ocean_area_km2": valid_ocean_area_series,
        "valid_cell_count": valid_cell_count_series,
        "coverage_percentage": coverage_pct_series,
        "effective_ocean_area_km2": total_effective_ocean_area_km2,
        "total_eligible_ocean_area_km2": total_effective_ocean_area_km2,
        "eligible_ocean_cells": n_eligible_ocean_cells,
        "is_restricted_cell_sensitivity": is_restricted,
        "n_active_cells": int(np.sum(active_cell_mask)),
        "spatial_coverage": spatial_coverage_fraction,
        "temporal_completeness": temporal_completeness,
        "excluded_cell_count": excluded_cells,
        "exclusion_reasons": exclusion_breakdown,
    }

    finite_sst = regional_sst_vals[np.isfinite(regional_sst_vals)]
    summary = RegionalTimeSeriesResult(
        rep_id=rep_id,
        n_timesteps=n_time,
        mean_sst=float(np.mean(finite_sst)) if len(finite_sst) > 0 else np.nan,
        min_sst=float(np.min(finite_sst)) if len(finite_sst) > 0 else np.nan,
        max_sst=float(np.max(finite_sst)) if len(finite_sst) > 0 else np.nan,
        std_sst=float(np.std(finite_sst)) if len(finite_sst) > 0 else np.nan,
        mean_valid_ocean_area_km2=mean_valid_area,
        effective_ocean_area_km2=total_effective_ocean_area_km2,
        mean_coverage_percentage=mean_cov_pct,
        is_restricted_cell_sensitivity=is_restricted,
        eligible_ocean_cells=n_eligible_ocean_cells,
        total_eligible_ocean_area_km2=total_effective_ocean_area_km2,
        valid_analyzed_area_km2=mean_valid_area,
        spatial_coverage=spatial_coverage_fraction,
        temporal_completeness=temporal_completeness,
        excluded_cell_count=excluded_cells,
        exclusion_reasons=exclusion_breakdown,
    )

    return regional_da, diagnostics, summary


def compute_regional_trend_from_pixel_trends(
    trend_field: Union[xr.DataArray, xr.Dataset, np.ndarray],
    ds: Optional[xr.Dataset] = None,
    cell_areas: Optional[Union[xr.DataArray, np.ndarray]] = None,
    geographic_mask: Optional[Union[xr.DataArray, np.ndarray]] = None,
    fractional_ocean_coverage: Optional[Union[xr.DataArray, np.ndarray]] = None,
    valid_observations: Optional[Union[xr.DataArray, np.ndarray]] = None,
    expected_timesteps: Optional[int] = None,
    resolution: Optional[float] = None,
    min_observations: int = 30,
    min_coverage_threshold: float = 0.50,
    require_threshold: bool = True,
    rep_id: Optional[str] = None,
) -> RegionalTrendResult:
    """
    Produce a scientifically defensible regional trend estimate from pixel-wise trend estimates.

    Implements:
        beta_regional = sum_{i in valid}(A_i * beta_i) / sum_{i in valid}(A_i)
    where A_i represents the eligible ocean area of pixel i on an authalic sphere.

    Parameters:
    -----------
    trend_field : Union[xr.DataArray, xr.Dataset, np.ndarray]
        2D field of pixel-wise trend estimates (°C/year). Can be an xarray Dataset
        (e.g. output from HarmonicRegression.fit()), DataArray, or 2D NumPy array.
    ds : Optional[xr.Dataset]
        Source representation dataset containing coordinates, cell_area_km2,
        geographic_ocean_mask, fractional_ocean_coverage, and/or observational data.
    cell_areas : Optional[Union[xr.DataArray, np.ndarray]]
        Optional 2D grid cell area array (km^2). Computed via authalic sphere if omitted.
    geographic_mask : Optional[Union[xr.DataArray, np.ndarray]]
        Optional 2D boolean geographic ocean mask (True = ocean, False = land).
    fractional_ocean_coverage : Optional[Union[xr.DataArray, np.ndarray]]
        Optional 2D fractional ocean coverage [0.0, 1.0]. On coarsened grids, cells with
        fraction >= 0.50 are admitted inclusively.
    valid_observations : Optional[Union[xr.DataArray, np.ndarray]]
        Optional 2D array of valid observation counts per pixel across time.
    expected_timesteps : Optional[int]
        Expected total observations in time period. Used for temporal completeness.
    min_observations : int
        Minimum observation threshold (default: 30).
    min_coverage_threshold : float
        Approved regional spatial coverage threshold (default: 0.50, applied inclusively).
    require_threshold : bool
        If True, returns NaN for regional_trend when spatial_coverage < min_coverage_threshold (default: True).
    rep_id : Optional[str]
        Representation identifier (e.g. 'REP_0').

    Returns:
    --------
    RegionalTrendResult:
        Typed model containing area-weighted regional trend and comprehensive diagnostic accounting.
    """
    # 1. Resolve trend values and initial metadata
    valid_obs_field = valid_observations
    rep_id_resolved = rep_id or "REP_0"

    if isinstance(trend_field, xr.Dataset):
        if "trend" not in trend_field.data_vars:
            raise VariableError("Input Dataset must contain a 'trend' variable.")
        trend_da = trend_field["trend"]
        if valid_obs_field is None and "valid_observations" in trend_field.data_vars:
            valid_obs_field = trend_field["valid_observations"].values
        rep_id_resolved = rep_id or str(trend_field.attrs.get("representation_id", "REP_0"))
    elif isinstance(trend_field, xr.DataArray):
        trend_da = trend_field
        rep_id_resolved = rep_id or str(trend_da.attrs.get("representation_id", "REP_0"))
    else:
        trend_da = None

    if trend_da is not None:
        trend_vals = np.asarray(trend_da.values, dtype=np.float64)
        lats = trend_da["lat"].values.astype(np.float64) if "lat" in trend_da.coords else None
        lons = trend_da["lon"].values.astype(np.float64) if "lon" in trend_da.coords else None
    else:
        trend_vals = np.asarray(trend_field, dtype=np.float64)
        lats = None
        lons = None

    while trend_vals.ndim > 2 and trend_vals.shape[0] == 1:
        trend_vals = trend_vals[0]
    if trend_vals.ndim != 2:
        raise ValueError(f"Trend field must be 2D ('lat', 'lon'), got shape: {trend_vals.shape}")

    n_lat, n_lon = trend_vals.shape
    n_total_cells = n_lat * n_lon

    # Coordinate extraction fallback from ds
    if ds is not None:
        if lats is None and "lat" in ds.coords:
            lats = ds["lat"].values.astype(np.float64)
        if lons is None and "lon" in ds.coords:
            lons = ds["lon"].values.astype(np.float64)
        if rep_id is None and "representation_id" in ds.attrs:
            rep_id_resolved = str(ds.attrs["representation_id"])

    # 2. Resolve grid-cell area field A_geom
    if cell_areas is not None:
        cell_areas_2d = np.asarray(cell_areas, dtype=np.float64)
    elif ds is not None and "cell_area_km2" in ds:
        cell_areas_2d = np.asarray(ds["cell_area_km2"].values, dtype=np.float64)
    elif lats is not None and lons is not None:
        res_deg = resolution
        if res_deg is None:
            if ds is not None and "spatial_res_deg" in ds.attrs:
                res_deg = float(ds.attrs["spatial_res_deg"])
            elif trend_da is not None and "resolution" in trend_da.attrs:
                res_deg = float(trend_da.attrs["resolution"])
        if res_deg is not None or len(lats) > 1 or len(lons) > 1:
            cell_areas_2d = compute_exact_grid_cell_areas(
                lats, lons, resolution=res_deg, r_e_km=EARTH_RADIUS_AUTHALIC_KM
            ).values
        else:
            cell_areas_2d = np.ones((n_lat, n_lon), dtype=np.float64)
    else:
        # Uniform equal-area fallback
        cell_areas_2d = np.ones((n_lat, n_lon), dtype=np.float64)

    if cell_areas_2d.shape != (n_lat, n_lon):
        raise ValueError(
            f"Cell area shape {cell_areas_2d.shape} does not match trend shape {(n_lat, n_lon)}."
        )

    # 3. Resolve Geographic Ocean Mask and Fractional Ocean Coverage
    if geographic_mask is not None:
        geo_mask_2d = np.asarray(geographic_mask, dtype=bool)
    elif ds is not None and "geographic_ocean_mask" in ds:
        geo_mask_2d = np.asarray(ds["geographic_ocean_mask"].values, dtype=bool)
        if geo_mask_2d.ndim > 2:
            geo_mask_2d = geo_mask_2d[0]
    else:
        geo_mask_2d = np.ones((n_lat, n_lon), dtype=bool)

    if geo_mask_2d.shape != (n_lat, n_lon):
        raise ValueError(
            f"Geographic mask shape {geo_mask_2d.shape} does not match trend shape {(n_lat, n_lon)}."
        )

    if fractional_ocean_coverage is not None:
        frac_ocean_2d = np.asarray(fractional_ocean_coverage, dtype=np.float64)
    elif ds is not None and "fractional_ocean_coverage" in ds:
        frac_ocean_2d = np.asarray(ds["fractional_ocean_coverage"].values, dtype=np.float64)
        if frac_ocean_2d.ndim > 2:
            frac_ocean_2d = frac_ocean_2d[0]
    else:
        frac_ocean_2d = geo_mask_2d.astype(np.float64)

    if frac_ocean_2d.shape != (n_lat, n_lon):
        raise ValueError(
            f"Fractional coverage shape {frac_ocean_2d.shape} does not match trend shape {(n_lat, n_lon)}."
        )

    # 4. Resolve Effective Ocean Area per cell A_i
    if ds is not None and "effective_ocean_area_km2" in ds:
        eff_area_2d = np.asarray(ds["effective_ocean_area_km2"].values, dtype=np.float64)
        if eff_area_2d.ndim > 2:
            eff_area_2d = eff_area_2d[0]
    else:
        eff_area_2d = cell_areas_2d * frac_ocean_2d

    # 5. Eligibility Rule: Ocean cells meeting inclusive 50% threshold
    # On coarsened grids, cells with frac_ocean >= 0.50 are admitted; on native grids, binary mask applies.
    eligible_mask = (frac_ocean_2d >= min_coverage_threshold) & geo_mask_2d
    n_eligible_cells = int(np.sum(eligible_mask))
    total_eligible_ocean_area_km2 = float(np.sum(eff_area_2d[eligible_mask]))

    # 6. Observational Validity Rule: Eligible cells with finite trend estimates
    is_finite_trend = np.isfinite(trend_vals)
    valid_mask = eligible_mask & is_finite_trend

    if valid_obs_field is not None:
        valid_obs_arr = np.asarray(valid_obs_field, dtype=np.float64)
        valid_mask = valid_mask & (valid_obs_arr >= min_observations)

    n_valid_cells = int(np.sum(valid_mask))
    valid_analyzed_area_km2 = float(np.sum(eff_area_2d[valid_mask]))

    # 7. Denominator and Regional Trend Estimator
    if total_eligible_ocean_area_km2 > 0.0:
        spatial_coverage = float(valid_analyzed_area_km2 / total_eligible_ocean_area_km2)
    else:
        spatial_coverage = 0.0

    # Inclusive 50% spatial coverage threshold check
    is_coverage_threshold_met = bool(spatial_coverage >= min_coverage_threshold)

    if valid_analyzed_area_km2 > 0.0:
        # sum_{i in valid}(A_i * beta_i) / sum_{i in valid}(A_i)
        numerator = float(np.sum(eff_area_2d[valid_mask] * trend_vals[valid_mask]))
        raw_trend = numerator / valid_analyzed_area_km2

        if require_threshold and not is_coverage_threshold_met:
            logger.warning(
                f"Regional spatial coverage ({spatial_coverage*100:.2f}%) fell below "
                f"the required threshold ({min_coverage_threshold*100:.1f}%). Returning NaN."
            )
            regional_trend = np.nan
        else:
            regional_trend = float(raw_trend)
    else:
        regional_trend = np.nan

    # 8. Temporal Completeness Calculation
    n_t = expected_timesteps
    if n_t is None and ds is not None and "time" in ds.coords:
        n_t = int(len(ds["time"]))

    if ds is not None and "sst" in ds.data_vars and "time" in ds.coords and n_valid_cells > 0:
        sst_da = ds["sst"]
        if "zlev" in sst_da.dims:
            sst_da = sst_da.squeeze("zlev", drop=True)
        for d in [dim for dim in sst_da.dims if dim not in ("time", "lat", "lon")]:
            sst_da = sst_da.isel({d: 0}, drop=True)
        if set(sst_da.dims) == {"time", "lat", "lon"}:
            sst_da = sst_da.transpose("time", "lat", "lon")
        sst_finite = np.isfinite(sst_da.values)
        obs_per_cell = np.sum(sst_finite, axis=0)  # (lat, lon)
        mean_obs_valid = float(np.mean(obs_per_cell[valid_mask]))
        temporal_completeness = float(mean_obs_valid / n_t) if n_t and n_t > 0 else 1.0
    elif valid_obs_field is not None and n_valid_cells > 0 and n_t and n_t > 0:
        obs_arr = np.asarray(valid_obs_field, dtype=np.float64)
        mean_obs_valid = float(np.mean(obs_arr[valid_mask]))
        temporal_completeness = float(mean_obs_valid / n_t)
    elif n_valid_cells > 0:
        temporal_completeness = 1.0
    else:
        temporal_completeness = 0.0

    # 9. Excluded Pixel Diagnostics & Categorization
    n_excluded = n_total_cells - n_valid_cells

    permanent_land = (~geo_mask_2d) | (frac_ocean_2d == 0.0)
    below_cov_threshold = (~permanent_land) & (frac_ocean_2d < min_coverage_threshold)

    # Ineligible cells (land or sub-threshold coastal fringe)
    n_permanent_land = int(np.sum(permanent_land))
    n_below_cov_threshold = int(np.sum(below_cov_threshold))

    # Eligible cells excluded due to missing observations or regression failure
    eligible_excluded = eligible_mask & (~valid_mask)
    if valid_obs_field is not None:
        obs_arr = np.asarray(valid_obs_field, dtype=np.float64)
        insufficient_obs = eligible_excluded & (obs_arr > 0) & (obs_arr < min_observations)
        all_missing = eligible_excluded & (obs_arr == 0)
        singular_num = eligible_excluded & (obs_arr >= min_observations) & (~is_finite_trend)

        n_insufficient = int(np.sum(insufficient_obs))
        n_all_missing = int(np.sum(all_missing))
        n_singular = int(np.sum(singular_num))
    else:
        n_insufficient = 0
        n_all_missing = int(np.sum(eligible_excluded))
        n_singular = 0

    exclusion_reasons = {
        "permanent_land": n_permanent_land,
        "below_coverage_threshold": n_below_cov_threshold,
        "insufficient_observations": n_insufficient,
        "all_missing_or_unobserved": n_all_missing,
        "singular_or_numerical_failure": n_singular,
    }

    # Verify accounting conservation: n_valid + sum(exclusion_reasons) == n_total_cells
    assert n_valid_cells + sum(exclusion_reasons.values()) == n_total_cells, (
        f"Accounting discrepancy: n_valid ({n_valid_cells}) + "
        f"excluded ({sum(exclusion_reasons.values())}) != n_total ({n_total_cells})"
    )

    return RegionalTrendResult(
        rep_id=rep_id_resolved,
        regional_trend=regional_trend,
        eligible_ocean_cells=n_eligible_cells,
        total_eligible_ocean_area_km2=total_eligible_ocean_area_km2,
        valid_analyzed_cells=n_valid_cells,
        valid_analyzed_area_km2=valid_analyzed_area_km2,
        spatial_coverage=spatial_coverage,
        temporal_completeness=temporal_completeness,
        excluded_cell_count=n_excluded,
        exclusion_reasons=exclusion_reasons,
        is_coverage_threshold_met=is_coverage_threshold_met,
        earth_model="WGS84 Authalic Sphere (R_E = 6371.0072 km)",
        weighting_basis="Valid physical ocean area A_i (km^2)",
    )


# Backwards compatibility alias
aggregate_pixel_trends = compute_regional_trend_from_pixel_trends
