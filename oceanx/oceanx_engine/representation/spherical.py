"""
Exact spherical quadrangle area calculations for gridded ocean observations.

Implements exact spherical surface area calculations based on latitude boundaries
and longitude widths on an authalic sphere:
    A_i = R_E^2 * Delta_lambda * [sin(phi_n) - sin(phi_s)]

Scientific Specifications:
- Earth Radius: Authalic sphere radius R_E = 6,371.0072 km (sphere with equal surface area
  to the WGS84 reference ellipsoid).
- Angle Units: Radians for all trigonometric evaluations.
- Area Units: Square kilometers (km^2).
- Coordinate Boundary Convention: For regular cell centered at (lat_0, lon_0) with resolution Delta:
    phi_s = lat_0 - Delta / 2
    phi_n = lat_0 + Delta / 2
    Delta_lambda = Delta
"""

import logging
from typing import Dict, Optional, Tuple, Union
import numpy as np
import xarray as xr

logger = logging.getLogger(__name__)

# WGS84 Authalic Sphere Radius (equal surface area to WGS84 ellipsoid)
EARTH_RADIUS_AUTHALIC_KM: float = 6371.0072

# Standard Mean Volumetric Earth Radius
EARTH_RADIUS_MEAN_KM: float = 6371.0000


def compute_spherical_quadrangle_area(
    lat_south_deg: Union[float, np.ndarray],
    lat_north_deg: Union[float, np.ndarray],
    dlon_deg: Union[float, np.ndarray],
    r_e_km: float = EARTH_RADIUS_AUTHALIC_KM,
) -> Union[float, np.ndarray]:
    """
    Calculate the exact surface area of a spherical quadrangle bounded by two parallels
    and two meridians on a sphere of radius R_E.

    Mathematical Formulation:
    -------------------------
    Area = R_E^2 * Delta_lambda_rad * [sin(phi_n_rad) - sin(phi_s_rad)]

    Parameters:
    -----------
    lat_south_deg : Union[float, np.ndarray]
        Southern boundary latitude in decimal degrees North [-90.0, 90.0].
    lat_north_deg : Union[float, np.ndarray]
        Northern boundary latitude in decimal degrees North [-90.0, 90.0].
    dlon_deg : Union[float, np.ndarray]
        Longitude width in decimal degrees [> 0.0].
    r_e_km : float
        Earth radius in kilometers. Defaults to authalic radius 6371.0072 km.

    Returns:
    --------
    Union[float, np.ndarray]
        Exact spherical quadrangle area in square kilometers (km^2).
    """
    lat_s_rad = np.deg2rad(lat_south_deg)
    lat_n_rad = np.deg2rad(lat_north_deg)
    dlon_rad = np.deg2rad(dlon_deg)

    sin_diff = np.sin(lat_n_rad) - np.sin(lat_s_rad)
    area_km2 = (r_e_km ** 2) * dlon_rad * sin_diff
    return area_km2


def compute_grid_cell_boundaries(
    centers: np.ndarray,
    resolution: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Construct bounding intervals [coord_min, coord_max] for regular cell centers.

    Parameters:
    -----------
    centers : np.ndarray
        1D array of coordinate centers (latitude or longitude).
    resolution : float
        Grid spacing in degrees (e.g. 0.25, 0.50, 1.00).

    Returns:
    --------
    Tuple[np.ndarray, np.ndarray]
        (bounds_lower, bounds_upper) in degrees.
    """
    half_res = resolution / 2.0
    bounds_lower = centers - half_res
    bounds_upper = centers + half_res
    return bounds_lower, bounds_upper


def compute_exact_grid_cell_areas(
    lat_centers: Union[np.ndarray, xr.DataArray],
    lon_centers: Union[np.ndarray, xr.DataArray],
    resolution: Optional[float] = None,
    r_e_km: float = EARTH_RADIUS_AUTHALIC_KM,
) -> xr.DataArray:
    """
    Compute a 2D field of exact spherical quadrangle areas for each grid cell.

    Parameters:
    -----------
    lat_centers : Union[np.ndarray, xr.DataArray]
        1D array or DataArray of latitude cell centers in degrees North.
    lon_centers : Union[np.ndarray, xr.DataArray]
        1D array or DataArray of longitude cell centers in degrees East.
    resolution : Optional[float]
        Grid cell spacing in degrees. Inferred from coordinate diff if None.
    r_e_km : float
        Earth radius in km. Defaults to authalic sphere radius 6371.0072 km.

    Returns:
    --------
    xr.DataArray
        2D DataArray of cell areas with dimensions ('lat', 'lon') and units 'km^2'.
    """
    lats = np.asarray(lat_centers, dtype=np.float64)
    lons = np.asarray(lon_centers, dtype=np.float64)

    if resolution is None:
        if len(lats) > 1:
            resolution = float(np.abs(np.diff(lats).mean()))
        elif len(lons) > 1:
            resolution = float(np.abs(np.diff(lons).mean()))
        else:
            raise ValueError("Cannot infer grid resolution from singleton coordinates.")

    lat_s, lat_n = compute_grid_cell_boundaries(lats, resolution)
    # Longitude width is uniform across regular grid cells
    dlon = resolution

    # Exact area per latitude band (constant along a parallel)
    lat_areas_km2 = compute_spherical_quadrangle_area(lat_s, lat_n, dlon, r_e_km=r_e_km)

    # Broadcast to 2D ('lat', 'lon')
    area_2d = np.tile(lat_areas_km2[:, np.newaxis], (1, len(lons)))

    da = xr.DataArray(
        area_2d,
        dims=("lat", "lon"),
        coords={"lat": lat_centers, "lon": lon_centers},
        name="cell_area_km2",
    )
    da.attrs = {
        "long_name": "Exact spherical quadrangle grid cell area",
        "units": "km^2",
        "earth_radius_km": r_e_km,
        "earth_model": "WGS84 Authalic Sphere",
        "formula": "R_E^2 * dlon_rad * (sin(lat_n_rad) - sin(lat_s_rad))",
        "resolution_deg": resolution,
    }
    return da


def compare_exact_vs_cosine_weights(
    lat_centers: Union[np.ndarray, xr.DataArray],
    resolution: float = 0.25,
    r_e_km: float = EARTH_RADIUS_AUTHALIC_KM,
) -> Dict[str, float]:
    """
    Numerically compare exact spherical quadrangle weights with midpoint cosine weights.

    Demonstrates that normalized weights:
        w_exact = Area_i / sum(Area_k)
        w_cosine = cos(lat_i) / sum(cos(lat_k))
    are mathematically and numerically consistent within a relative tolerance < 1e-5.

    Returns:
    --------
    Dict[str, float]
        max_absolute_error, max_relative_error, mean_absolute_error.
    """
    lats = np.asarray(lat_centers, dtype=np.float64)
    lat_s, lat_n = compute_grid_cell_boundaries(lats, resolution)
    exact_areas = compute_spherical_quadrangle_area(lat_s, lat_n, resolution, r_e_km=r_e_km)

    cosine_weights = np.cos(np.deg2rad(lats))

    # Normalize both weight vectors so their sums equal 1.0
    w_exact_norm = exact_areas / np.sum(exact_areas)
    w_cos_norm = cosine_weights / np.sum(cosine_weights)

    abs_diff = np.abs(w_exact_norm - w_cos_norm)
    rel_diff = abs_diff / w_exact_norm

    return {
        "max_absolute_error": float(np.max(abs_diff)),
        "max_relative_error": float(np.max(rel_diff)),
        "mean_absolute_error": float(np.mean(abs_diff)),
        "mean_relative_error": float(np.mean(rel_diff)),
    }
