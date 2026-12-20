"""
Spatial coarsening engine for representation-aware oceanographic analysis.

Implements physically meaningful, exact area-weighted spatial aggregation from
the baseline 0.25° grid to coarse resolutions (0.50° and 1.00°).

Scientific Contracts:
- Exact spherical quadrangle subcell weighting (R_E = 6371.0072 km).
- Strict separation of static geographic ocean support from time-dependent observational support:
    - fractional_ocean_coverage: static geographic ocean area fraction.
    - geographic_ocean_mask: static eligibility (fractional_ocean_coverage >= 0.50).
    - effective_ocean_area: static ocean area represented by coarse cell.
    - time_dependent_valid_fraction: time-varying fraction of effective ocean area with valid SST.
    - valid_ocean_area: effective ocean area multiplied by valid fraction.
    - valid_sst_mask: time-dependent SST validity (valid_fraction >= 0.50 & GOM).
    - coarse_sst: area-weighted SST over valid ocean subcells.
- Inclusive 50% threshold: exactly 50% qualifying coverage passes; < 50% fails.
- Complete accounting of excluded coastal/fringe ocean area.
- Non-imputation: missing SST and land are NEVER treated as 0°C.
"""

import logging
import numpy as np
import xarray as xr

from oceanx.oceanx_engine.config.settings import settings
from oceanx.oceanx_engine.ingestion.validation import CoordinateError, VariableError
from oceanx.oceanx_engine.preprocessing.masks import create_geographic_ocean_mask
from oceanx.oceanx_engine.representation.contracts import AreaAccountingSummary
from oceanx.oceanx_engine.representation.spherical import (
    EARTH_RADIUS_AUTHALIC_KM,
    compute_exact_grid_cell_areas,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

# Nominal baseline input resolution and acceptance tolerance (degrees).
# A measured spacing outside [_FINE_RES_MIN, _FINE_RES_MAX] indicates
# the caller passed a pre-coarsened or non-standard grid.
_FINE_RES_NOMINAL: float = 0.25
_FINE_RES_MIN: float = 0.24
_FINE_RES_MAX: float = 0.26


def coarsen_spatial_representation(
    ds: xr.Dataset,
    target_res: float,
    min_valid_fraction: float = 0.50,
    r_e_km: float = EARTH_RADIUS_AUTHALIC_KM,
) -> xr.Dataset:
    """
    Coarsen a 0.25° gridded ocean dataset to a target resolution (0.50° or 1.00°)
    using exact spherical quadrangle area weighting.

    Parameters:
    -----------
    ds : xr.Dataset
        Input dataset at baseline 0.25° resolution with ('lat', 'lon') coordinates.
    target_res : float
        Target spatial resolution in degrees (0.50 or 1.00).
    min_valid_fraction : float
        Minimum required ocean/valid fraction (default: 0.50, inclusive).
    r_e_km : float
        Earth radius in km for exact spherical area calculation (default: authalic 6371.0072 km).

    Returns:
    --------
    xr.Dataset
        Coarsened dataset containing area accounting, static/dynamic masks, and
        area-weighted observational variables.
    """
    if "zlev" in ds.dims:
        ds = ds.squeeze("zlev", drop=True)

    if "lat" not in ds.coords or "lon" not in ds.coords:
        raise CoordinateError("Dataset must have 'lat' and 'lon' coordinates for spatial coarsening.")

    lats_fine = ds["lat"].values.astype(np.float64)
    lons_fine = ds["lon"].values.astype(np.float64)

    if len(lats_fine) == 0 or len(lons_fine) == 0:
        raise ValueError(
            f"Input dataset has empty spatial coordinates "
            f"(lat={len(lats_fine)}, lon={len(lons_fine)}); cannot coarsen."
        )

    fine_res = float(np.abs(np.diff(lats_fine).mean())) if len(lats_fine) > 1 else _FINE_RES_NOMINAL
    if not (_FINE_RES_MIN <= fine_res <= _FINE_RES_MAX):
        raise CoordinateError(
            f"Input dataset spatial resolution ({fine_res:.3f}°) is not the expected "
            f"{_FINE_RES_NOMINAL}° baseline (accepted range: [{_FINE_RES_MIN}, {_FINE_RES_MAX}])."
        )

    block_factor = int(round(target_res / fine_res))
    if block_factor < 1 or abs(target_res - fine_res * block_factor) > 1e-4:
        raise ValueError(
            f"Target resolution {target_res}° is not an exact integer multiple of baseline {fine_res}°."
        )

    n_lat_fine = len(lats_fine)
    n_lon_fine = len(lons_fine)

    if n_lat_fine % block_factor != 0 or n_lon_fine % block_factor != 0:
        raise CoordinateError(
            f"Spatial dimensions ({n_lat_fine}, {n_lon_fine}) must be divisible by block factor {block_factor}."
        )

    n_lat_coarse = n_lat_fine // block_factor
    n_lon_coarse = n_lon_fine // block_factor

    # Compute coarse coordinate centers as mean of subcells
    lats_coarse = lats_fine.reshape(n_lat_coarse, block_factor).mean(axis=1)
    lons_coarse = lons_fine.reshape(n_lon_coarse, block_factor).mean(axis=1)

    # 1. Exact spherical areas of all fine subcells (2D, shape: (n_lat_fine, n_lon_fine))
    fine_areas_da = compute_exact_grid_cell_areas(
        lats_fine, lons_fine, resolution=fine_res, r_e_km=r_e_km
    )
    fine_areas = fine_areas_da.values  # (n_lat_fine, n_lon_fine)

    # 2. Fine geographic ocean mask (2D boolean, shape: (n_lat_fine, n_lon_fine))
    if "geographic_ocean_mask" in ds:
        fine_geo_mask = ds["geographic_ocean_mask"].values.astype(bool)
        if "time" in ds["geographic_ocean_mask"].dims:
            fine_geo_mask = fine_geo_mask[0]
    else:
        geo_mask_da = create_geographic_ocean_mask(ds)
        fine_geo_mask = geo_mask_da.values.astype(bool)

    # Reshape helper: (n_lat_coarse, block_factor, n_lon_coarse, block_factor)
    fine_areas_4d = fine_areas.reshape(n_lat_coarse, block_factor, n_lon_coarse, block_factor)
    fine_geo_4d = fine_geo_mask.reshape(n_lat_coarse, block_factor, n_lon_coarse, block_factor)

    # 3. Geometric coarse cell area: A_geom(C) = sum(A_i)
    geom_area_coarse = fine_areas_4d.sum(axis=(1, 3))  # (n_lat_coarse, n_lon_coarse)

    # 4. Effective ocean area (static): A_eff(C) = sum(A_i * M_i)
    ocean_area_subcells = fine_areas_4d * fine_geo_4d.astype(np.float64)
    effective_ocean_area_coarse = ocean_area_subcells.sum(axis=(1, 3))

    # 5. Fractional ocean coverage (static): f_ocean(C) = A_eff / A_geom
    with np.errstate(divide="ignore", invalid="ignore"):
        fractional_ocean_coverage = np.where(
            geom_area_coarse > 0.0,
            effective_ocean_area_coarse / geom_area_coarse,
            0.0,
        )

    # 6. Static Geographic Ocean Mask: GOM(C) = (f_ocean >= min_valid_fraction)
    # The 50% pilot threshold is inclusive (>= 0.50)
    coarse_geo_mask = (fractional_ocean_coverage >= min_valid_fraction).astype(bool)

    # 7. Excluded coastal area accounting: static ocean area excluded by the 50% threshold
    excluded_coastal_area_coarse = np.where(
        ~coarse_geo_mask,
        effective_ocean_area_coarse,
        0.0,
    )

    # Prepare coarse coordinate dictionary
    coords = {"lat": lats_coarse, "lon": lons_coarse}
    has_time = "time" in ds.coords
    if has_time:
        coords["time"] = ds["time"].values
        n_time = len(ds["time"])

    coarse_ds = xr.Dataset(coords=coords)

    # Attach static area accounting variables
    coarse_ds["cell_area_km2"] = xr.DataArray(
        geom_area_coarse,
        dims=("lat", "lon"),
        attrs={
            "long_name": "Total represented geographic quadrangle area",
            "units": "km^2",
            "formula": "sum_{i in C} A_i",
        },
    )

    coarse_ds["fractional_ocean_coverage"] = xr.DataArray(
        fractional_ocean_coverage,
        dims=("lat", "lon"),
        attrs={
            "long_name": "Static fractional ocean area coverage",
            "units": "dimensionless",
            "formula": "sum_{i in C} (A_i * M_i) / sum_{i in C} A_i",
        },
    )

    coarse_ds["effective_ocean_area_km2"] = xr.DataArray(
        effective_ocean_area_coarse,
        dims=("lat", "lon"),
        attrs={
            "long_name": "Static effective physical ocean area represented",
            "units": "km^2",
            "formula": "sum_{i in C} (A_i * M_i)",
        },
    )

    coarse_ds["geographic_ocean_mask"] = xr.DataArray(
        coarse_geo_mask,
        dims=("lat", "lon"),
        attrs={
            "long_name": "Coarse geographic ocean eligibility mask",
            "units": "dimensionless",
            "criterion": f"fractional_ocean_coverage >= {min_valid_fraction}",
        },
    )

    coarse_ds["excluded_coastal_area_km2"] = xr.DataArray(
        excluded_coastal_area_coarse,
        dims=("lat", "lon"),
        attrs={
            "long_name": "Ocean area excluded by the geographic eligibility threshold",
            "units": "km^2",
            "criterion": f"effective_ocean_area where fractional_ocean_coverage < {min_valid_fraction}",
        },
    )

    # 8. Time-dependent coarsening of observational variables
    if has_time:
        # Pre-broadcast weights for 3D operations:
        # fine_areas_geo is fine_areas * fine_geo_mask (shape: (n_lat_fine, n_lon_fine))
        fine_ocean_weights = fine_areas * fine_geo_mask.astype(np.float64)

        # For observational variables, we process variables that have ('time', 'lat', 'lon')
        # excluding area accounting and mask metadata variables
        meta_vars = {
            "valid_ocean_area_km2",
            "time_dependent_valid_fraction",
            "valid_sst_mask",
            "analysis_mask",
            "geographic_ocean_mask",
            "cell_area_km2",
            "fractional_ocean_coverage",
            "effective_ocean_area_km2",
            "excluded_coastal_area_km2",
        }
        time_spatial_vars = [
            v for v, da in ds.data_vars.items()
            if "time" in da.dims and "lat" in da.dims and "lon" in da.dims and v not in meta_vars
        ]

        # Use primary variable (sst) to establish dynamic valid area and validity masks
        if "sst" in ds.data_vars:
            primary_var = "sst"
        elif time_spatial_vars:
            primary_var = time_spatial_vars[0]
        else:
            raise VariableError("Dataset must contain 'sst' or at least one ('time', 'lat', 'lon') data variable to coarsen.")
        raw_primary = ds[primary_var].values  # shape: (n_time, n_lat_fine, n_lon_fine)

        # Reshape to (n_time, n_lat_coarse, block_factor, n_lon_coarse, block_factor)
        primary_5d = raw_primary.reshape(
            n_time, n_lat_coarse, block_factor, n_lon_coarse, block_factor
        )
        ocean_w_5d = np.broadcast_to(
            fine_ocean_weights.reshape(1, n_lat_coarse, block_factor, n_lon_coarse, block_factor),
            primary_5d.shape,
        )

        # Valid subcells: observation is finite AND geographic ocean
        valid_subcell_mask = np.isfinite(primary_5d) & (ocean_w_5d > 0.0)

        # Valid observed ocean area: A_valid(C, t) = sum_{valid} A_i
        valid_weights_5d = np.where(valid_subcell_mask, ocean_w_5d, 0.0)
        valid_ocean_area_3d = valid_weights_5d.sum(axis=(2, 4))  # (n_time, n_lat_coarse, n_lon_coarse)

        # Time-dependent valid ocean fraction: f_valid(C, t) = A_valid / A_eff
        eff_area_3d = np.broadcast_to(
            effective_ocean_area_coarse[np.newaxis, :, :],
            valid_ocean_area_3d.shape,
        )
        with np.errstate(divide="ignore", invalid="ignore"):
            valid_fraction_3d = np.where(
                eff_area_3d > 0.0,
                valid_ocean_area_3d / eff_area_3d,
                0.0,
            )

        # Time-dependent SST Validity Mask: VM(C, t) = (f_valid >= min_valid_frac) & GOM(C)
        gom_3d = np.broadcast_to(coarse_geo_mask[np.newaxis, :, :], valid_fraction_3d.shape)
        valid_sst_mask_3d = (valid_fraction_3d >= min_valid_fraction) & gom_3d

        # Analysis mask (intersection of GOM and VM)
        analysis_mask_3d = valid_sst_mask_3d & gom_3d

        # Attach dynamic masks and area fields
        coarse_ds["time_dependent_valid_fraction"] = xr.DataArray(
            valid_fraction_3d,
            dims=("time", "lat", "lon"),
            attrs={
                "long_name": "Time-dependent fraction of effective ocean area observed",
                "units": "dimensionless",
                "formula": "A_valid(C, t) / A_eff(C)",
            },
        )

        coarse_ds["valid_ocean_area_km2"] = xr.DataArray(
            valid_ocean_area_3d,
            dims=("time", "lat", "lon"),
            attrs={
                "long_name": "Time-dependent valid observed ocean area",
                "units": "km^2",
                "formula": "sum_{i in C, valid} A_i",
            },
        )

        coarse_ds["valid_sst_mask"] = xr.DataArray(
            valid_sst_mask_3d,
            dims=("time", "lat", "lon"),
            attrs={
                "long_name": "Time-dependent coarse SST validity mask",
                "units": "dimensionless",
                "criterion": f"valid_fraction >= {min_valid_fraction} and geographic_ocean_mask == True",
            },
        )

        coarse_ds["analysis_mask"] = xr.DataArray(
            analysis_mask_3d,
            dims=("time", "lat", "lon"),
            attrs={
                "long_name": "Scientific analysis mask (eligible ocean with valid observations)",
                "units": "dimensionless",
            },
        )

        # Coarsen all observational variables
        for var_name in time_spatial_vars:
            raw_v = ds[var_name].values
            v_5d = raw_v.reshape(n_time, n_lat_coarse, block_factor, n_lon_coarse, block_factor)

            # Valid subcell mask for this variable
            v_valid_mask = np.isfinite(v_5d) & (ocean_w_5d > 0.0)
            v_weights = np.where(v_valid_mask, ocean_w_5d, 0.0)
            v_weight_sum = v_weights.sum(axis=(2, 4))

            # Numerator: sum(A_i * T_i)
            numerator = np.where(v_valid_mask, ocean_w_5d * v_5d, 0.0).sum(axis=(2, 4))

            # Coarse value: weighted mean where VM is True and weight_sum > 0, else NaN
            with np.errstate(divide="ignore", invalid="ignore"):
                coarse_val = np.where(
                    valid_sst_mask_3d & (v_weight_sum > 0.0),
                    numerator / v_weight_sum,
                    np.nan,
                )

            coarse_ds[var_name] = xr.DataArray(
                coarse_val,
                dims=("time", "lat", "lon"),
                attrs=ds[var_name].attrs.copy(),
            )
            coarse_ds[var_name].attrs["spatial_aggregation"] = (
                f"Area-weighted mean over valid ocean subcells at {target_res}° resolution"
            )

    # Area accounting summary calculation
    total_geom = float(np.sum(geom_area_coarse))
    total_eff = float(np.sum(effective_ocean_area_coarse))
    total_excluded = float(np.sum(excluded_coastal_area_coarse))
    total_admitted = float(np.sum(effective_ocean_area_coarse[coarse_geo_mask]))

    coarse_ds.attrs = ds.attrs.copy()
    coarse_ds.attrs["spatial_resolution"] = f"{target_res} degree"
    coarse_ds.attrs["spatial_res_deg"] = target_res
    coarse_ds.attrs["coarsening_block_factor"] = block_factor
    coarse_ds.attrs["total_geometric_area_km2"] = total_geom
    coarse_ds.attrs["total_effective_ocean_area_km2"] = total_eff
    coarse_ds.attrs["total_admitted_ocean_area_km2"] = total_admitted
    coarse_ds.attrs["total_excluded_coastal_area_km2"] = total_excluded
    coarse_ds.attrs["min_valid_fraction"] = min_valid_fraction

    logger.info(
        f"Coarsened spatial representation to {target_res}° ({n_lat_coarse}x{n_lon_coarse} grid): "
        f"Effective Ocean Area = {total_eff:,.1f} km^2, Admitted = {total_admitted:,.1f} km^2, "
        f"Excluded Coastal = {total_excluded:,.1f} km^2"
    )

    return coarse_ds


def summarize_coarse_area_accounting(ds: xr.Dataset) -> AreaAccountingSummary:
    """
    Extract a typed AreaAccountingSummary from a coarsened dataset.
    """
    if "cell_area_km2" not in ds or "fractional_ocean_coverage" not in ds:
        raise VariableError("Dataset lacks required area accounting variables.")

    geom_areas = ds["cell_area_km2"].values
    f_ocean = ds["fractional_ocean_coverage"].values
    eff_areas = ds["effective_ocean_area_km2"].values
    geo_mask = ds["geographic_ocean_mask"].values.astype(bool)
    excluded = ds["excluded_coastal_area_km2"].values

    total_cells = int(geom_areas.size)
    ocean_cells = int(np.sum(geo_mask))
    land_cells = total_cells - ocean_cells

    res = float(ds.attrs.get("spatial_res_deg", 0.25))

    return AreaAccountingSummary(
        spatial_resolution=res,
        total_geometric_area_km2=float(np.sum(geom_areas)),
        total_effective_ocean_area_km2=float(np.sum(eff_areas)),
        total_excluded_coastal_area_km2=float(np.sum(excluded)),
        total_admitted_ocean_area_km2=float(np.sum(eff_areas[geo_mask])),
        total_cells=total_cells,
        ocean_cells_admitted=ocean_cells,
        land_cells_excluded=land_cells,
        mean_ocean_fraction=float(np.mean(f_ocean)),
    )
