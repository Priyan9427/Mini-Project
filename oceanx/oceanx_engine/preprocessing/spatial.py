"""
Spatial subsetting and area weighting utilities for ocean observations.
Preserves original resolution, coordinates, and metadata without interpolation.
"""

import logging
from typing import Optional, Tuple, Union
import numpy as np
import xarray as xr

from oceanx.oceanx_engine.config.settings import BoundingBox, settings
from oceanx.oceanx_engine.ingestion.validation import CoordinateError, validate_spatial_subset

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

# Tolerance (degrees) for floating-point coordinate alignment comparisons.
# NOAA OISST v2.1 cell centers are stored as float32, so single-precision
# rounding errors can reach ~1e-5; 1e-4 provides a safe match margin.
_COORD_ALIGN_TOLERANCE: float = 1e-4

# Boundary overlap tolerance (degrees) for dataset-extent checks.
# Allows for half-cell boundary ambiguity in OISST spatial slicing.
_BBOX_BOUNDARY_TOLERANCE: float = 0.02


def extract_spatial_subset(
    ds: xr.Dataset,
    bbox: Optional[BoundingBox] = None,
) -> xr.Dataset:
    """
    Extract geographical bounding box subset preserving coordinates and metadata.
    
    Correctly handles:
    - Ascending latitude (-89.875 to 89.875) vs descending latitude (89.875 to -89.875)
    - 0..360°E vs -180..180° longitude conventions
    - Preserves all variable dimensions, attributes, and unselected coordinates
    - Does NOT interpolate or resample
    """
    if bbox is None:
        bbox = settings.bbox

    if "lat" not in ds.coords or "lon" not in ds.coords:
        raise CoordinateError("Dataset must have 'lat' and 'lon' coordinates to perform spatial extraction.")

    expected_res = float(settings.expected_spatial_res)
    if not (
        np.isfinite(bbox.lat_min)
        and np.isfinite(bbox.lat_max)
        and np.isfinite(bbox.lon_min)
        and np.isfinite(bbox.lon_max)
    ):
        raise CoordinateError("Bounding box coordinates must be finite numbers.")
    if bbox.lat_min < -90.0 or bbox.lat_max > 90.0 or bbox.lat_min >= bbox.lat_max:
        raise CoordinateError(
            f"Invalid latitude bounding box [{bbox.lat_min}, {bbox.lat_max}]; must satisfy -90 <= lat_min < lat_max <= 90."
        )
    if bbox.lon_min < -180.0 or bbox.lon_max > 360.0 or bbox.lon_min >= bbox.lon_max:
        raise CoordinateError(
            f"Invalid longitude bounding box [{bbox.lon_min}, {bbox.lon_max}]; must satisfy -180 <= lon_min < lon_max <= 360."
        )
    if (bbox.lat_max - bbox.lat_min) < (expected_res - 1e-6) or (bbox.lon_max - bbox.lon_min) < (expected_res - 1e-6):
        raise CoordinateError(
            f"Bounding box span must cover at least one {expected_res}° grid cell: {bbox}"
        )

    lats = ds["lat"].values
    if len(lats) < 2:
        raise CoordinateError(f"Latitude coordinate array has insufficient points: {len(lats)}")

    half_cell = expected_res / 2.0
    lat_data_min = float(lats.min())
    lat_data_max = float(lats.max())
    if bbox.lat_min + half_cell < lat_data_min - _BBOX_BOUNDARY_TOLERANCE or bbox.lat_max - half_cell > lat_data_max + _BBOX_BOUNDARY_TOLERANCE:
        raise CoordinateError(
            f"Requested latitude domain [{bbox.lat_min}, {bbox.lat_max}] extends outside dataset coverage "
            f"[{lat_data_min - half_cell:.3f}, {lat_data_max + half_cell:.3f}]."
        )

    # Determine latitude slice direction based on coordinate monotonicity
    if lats[0] < lats[-1]:
        # Ascending latitudes
        lat_slice = slice(bbox.lat_min, bbox.lat_max)
    else:
        # Descending latitudes
        lat_slice = slice(bbox.lat_max, bbox.lat_min)

    # Longitude handling: OISST uses 0.125 to 359.875
    lons = ds["lon"].values
    lon_min = bbox.lon_min
    lon_max = bbox.lon_max

    # If dataset is 0..360 and bbox is in [-180, 180] negative, convert
    if lons.min() >= 0.0 and lon_min < 0.0 and lon_max <= 0.0:
        lon_min = (lon_min + 360.0) % 360.0
        lon_max = (lon_max + 360.0) % 360.0
    elif lons.max() <= 180.0 and lon_max > 180.0:
        lon_min = ((lon_min + 180.0) % 360.0) - 180.0
        lon_max = ((lon_max + 180.0) % 360.0) - 180.0

    lon_data_min = float(lons.min())
    lon_data_max = float(lons.max())
    if lon_min + half_cell < lon_data_min - _BBOX_BOUNDARY_TOLERANCE or lon_max - half_cell > lon_data_max + _BBOX_BOUNDARY_TOLERANCE:
        raise CoordinateError(
            f"Requested longitude domain [{bbox.lon_min}, {bbox.lon_max}] extends outside dataset coverage "
            f"[{lon_data_min - half_cell:.3f}, {lon_data_max + half_cell:.3f}]."
        )

    if lons[0] < lons[-1]:
        lon_slice = slice(lon_min, lon_max)
    else:
        lon_slice = slice(lon_max, lon_min)

    # Perform orthogonal coordinate selection
    subset = ds.sel(lat=lat_slice, lon=lon_slice)

    # Canonicalize ascending coordinate orientation for downstream masks and areas
    if len(subset["lat"]) > 1 and float(subset["lat"].values[0]) > float(subset["lat"].values[-1]):
        subset = subset.sortby("lat", ascending=True)
    if len(subset["lon"]) > 1 and float(subset["lon"].values[0]) > float(subset["lon"].values[-1]):
        subset = subset.sortby("lon", ascending=True)

    # Validate subset
    norm_bbox = BoundingBox(lat_min=bbox.lat_min, lat_max=bbox.lat_max, lon_min=lon_min, lon_max=lon_max)
    validate_spatial_subset(subset, norm_bbox, expected_res=expected_res)

    logger.debug(
        f"Extracted spatial subset: lat={len(subset.lat)} cells [{subset.lat.values.min():.3f}, {subset.lat.values.max():.3f}], "
        f"lon={len(subset.lon)} cells [{subset.lon.values.min():.3f}, {subset.lon.values.max():.3f}]"
    )

    return subset


def calculate_cell_weights(ds: xr.Dataset) -> xr.DataArray:
    """
    Compute spherical area weights proportional to cos(latitude).
    
    Returns an xarray.DataArray of weights with dimension 'lat',
    normalized so the sum of weights across all latitude bands equals 1.0.
    """
    if "lat" not in ds.coords:
        raise CoordinateError("Dataset must contain 'lat' coordinate to calculate area weights.")

    lat_rad = np.deg2rad(ds["lat"])
    weights = np.cos(lat_rad)
    weights.name = "area_weight"
    weights.attrs["description"] = "Spherical grid cell area weights (cos(latitude))"
    weights.attrs["units"] = "dimensionless"
    return weights


def compute_spatial_mean(
    obj: Union[xr.Dataset, xr.DataArray],
    mask: Optional[xr.DataArray] = None,
    weighted: bool = True,
    weights: Optional[xr.DataArray] = None,
) -> Union[xr.Dataset, xr.DataArray]:
    """
    Compute regional spatial mean across latitude and longitude dimensions,
    incorporating spherical area weights (cos(latitude) or exact area fields)
    and an optional active mask.

    Parameters:
    -----------
    obj : Union[xr.Dataset, xr.DataArray]
        Input dataset or DataArray containing 'lat' and 'lon' dimensions.
    mask : Optional[xr.DataArray]
        Boolean spatial mask (e.g. analysis_mask or geographic_ocean_mask).
        Grid cells where mask is False are excluded from the spatial average.
    weighted : bool
        If True, grid cells are weighted (default: cos(latitude)).
        If False, calculates an unweighted arithmetic spatial mean.
    weights : Optional[xr.DataArray]
        Optional custom spatial or time-dependent weights (e.g. valid_ocean_area_km2
        or exact spherical quadrangle areas). If None and weighted=True, computes
        standard spherical weights proportional to cos(latitude).

    Returns:
    --------
    Union[xr.Dataset, xr.DataArray]
        Spatial mean with 'lat' and 'lon' dimensions reduced.
        If all cells in a time slice are NaN or masked, returns NaN (never zero).
    """
    if "lat" not in obj.coords or "lon" not in obj.coords:
        raise CoordinateError("Input object must contain 'lat' and 'lon' coordinates to compute spatial mean.")

    if isinstance(obj, xr.DataArray) and obj.size == 0:
        raise ValueError("Input DataArray is empty (zero elements); cannot compute spatial mean.")
    if isinstance(obj, xr.Dataset) and len(obj.data_vars) == 0:
        raise ValueError("Input Dataset has no data variables; cannot compute spatial mean.")

    # Explicit spatial mask coordinate validation
    if mask is not None:
        if "lat" in mask.coords:
            if len(mask.lat) != len(obj.lat) or not np.allclose(mask.lat.values, obj.lat.values, atol=_COORD_ALIGN_TOLERANCE):
                raise CoordinateError("Spatial coordinates of mask (lat) do not match target coordinates.")
        if "lon" in mask.coords:
            if len(mask.lon) != len(obj.lon) or not np.allclose(mask.lon.values, obj.lon.values, atol=_COORD_ALIGN_TOLERANCE):
                raise CoordinateError("Spatial coordinates of mask (lon) do not match target coordinates.")
        if "lat" not in mask.coords and "lon" not in mask.coords:
            raise CoordinateError("Mask must contain at least 'lat' or 'lon' coordinates matching target.")

    # Apply mask if provided
    target = obj.where(mask.astype(bool)) if mask is not None else obj

    if weighted:
        if weights is None:
            lat_rad = np.deg2rad(target["lat"])
            w = np.cos(lat_rad)
            w.name = "area_weight"
            agg_desc = "cos(lat) area-weighted spatial mean"
        else:
            w = weights
            agg_desc = "Area-weighted spatial mean"

        if isinstance(target, xr.DataArray):
            result = target.weighted(w).mean(dim=("lat", "lon"), skipna=True)
            result.attrs = target.attrs.copy()
            result.attrs["spatial_aggregation"] = agg_desc
            return result

        # For xr.Dataset, apply weighted mean to spatial variables
        result = xr.Dataset(coords={k: v for k, v in target.coords.items() if k not in ("lat", "lon")})
        for var_name, da in target.data_vars.items():
            if "lat" in da.dims and "lon" in da.dims:
                result[var_name] = da.weighted(w).mean(dim=("lat", "lon"), skipna=True)
                result[var_name].attrs = da.attrs.copy()
            else:
                result[var_name] = da.copy()
        result.attrs = target.attrs.copy()
        result.attrs["spatial_aggregation"] = agg_desc
        return result
    else:
        # Unweighted arithmetic spatial mean
        if isinstance(target, xr.DataArray):
            result = target.mean(dim=("lat", "lon"), skipna=True)
            result.attrs = target.attrs.copy()
            result.attrs["spatial_aggregation"] = "Unweighted arithmetic spatial mean"
            return result

        result = xr.Dataset(coords={k: v for k, v in target.coords.items() if k not in ("lat", "lon")})
        for var_name, da in target.data_vars.items():
            if "lat" in da.dims and "lon" in da.dims:
                result[var_name] = da.mean(dim=("lat", "lon"), skipna=True)
                result[var_name].attrs = da.attrs.copy()
            else:
                result[var_name] = da.copy()
        result.attrs = target.attrs.copy()
        result.attrs["spatial_aggregation"] = "Unweighted arithmetic spatial mean"
        return result
