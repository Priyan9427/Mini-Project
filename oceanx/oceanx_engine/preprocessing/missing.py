"""
Scientific missing-data handling and auditing for gridded ocean observations.
Enforces strict scientific invariants:
- Never treat missing observations as zero.
- Never silently interpolate or forward-fill missing values.
- Differentiates permanent geographic land missingness from transient observational gaps.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
import xarray as xr

from oceanx.oceanx_engine.ingestion.validation import VariableError

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

# Tolerance for zero-value detection in `verify_no_zero_filling`.
# In the Bay of Bengal domain, SSTs range 25°C–32°C, so |value| < 1e-4 almost
# certainly indicates improper default zero-filling of missing data.
_ZERO_FILL_TOLERANCE: float = 1e-4


def assess_missingness(
    da: xr.DataArray,
    geographic_mask: Optional[xr.DataArray] = None,
) -> Dict[str, Any]:
    """
    Perform a comprehensive scientific audit of missing data in an oceanographic variable.

    Differentiates between:
    1. Geographic Missingness: Unanalyzed cells over permanent land (expected).
    2. Observational Missingness: Missing or corrupted observations over geographic ocean cells (gaps).

    Parameters:
    -----------
    da : xr.DataArray
        DataArray containing ocean observations (e.g., 'sst').
    geographic_mask : Optional[xr.DataArray]
        Static geographic ocean mask (True = ocean, False = land).

    Returns:
    --------
    Dict[str, Any] containing cell counts, percentages, and gap characteristics.
    """
    if da.size == 0:
        raise ValueError(
            f"Input DataArray '{da.name or 'unnamed'}' is empty (zero elements); "
            "cannot assess missingness."
        )

    total_cells = da.size
    finite_mask = np.isfinite(da)
    missing_cells = int((~finite_mask).sum().values)
    valid_cells = int(finite_mask.sum().values)

    report: Dict[str, Any] = {
        "variable_name": da.name or "unnamed",
        "total_elements": total_cells,
        "valid_elements": valid_cells,
        "missing_elements": missing_cells,
        "missing_percentage": round((missing_cells / total_cells) * 100.0, 4) if total_cells > 0 else 0.0,
    }

    if geographic_mask is not None:
        # Align geographic mask coordinates
        geo = geographic_mask.astype(bool)
        if "time" in da.dims and "time" not in geo.dims:
            # Broadcast across time
            geo_broadcast, _ = xr.broadcast(geo, da)
        else:
            geo_broadcast = geo

        # Permanent land missingness (geo == False)
        land_elements = int((~geo_broadcast).sum().values)
        land_missing = int(((~geo_broadcast) & (~finite_mask)).sum().values)

        # Observational missingness over ocean (geo == True, but NaN)
        ocean_elements = int(geo_broadcast.sum().values)
        ocean_missing = int((geo_broadcast & (~finite_mask)).sum().values)

        report.update({
            "geographic_ocean_elements": ocean_elements,
            "geographic_land_elements": land_elements,
            "permanent_land_missing": land_missing,
            "ocean_observational_gaps": ocean_missing,
            "ocean_gap_percentage": round((ocean_missing / ocean_elements) * 100.0, 4) if ocean_elements > 0 else 0.0,
        })

    # Temporal missingness distribution if time dimension exists
    if "time" in da.dims and len(da.time) > 1:
        missing_per_time = (~finite_mask).sum(dim=[d for d in da.dims if d != "time"])
        report["max_missing_in_single_timestep"] = int(missing_per_time.max().values)
        report["min_missing_in_single_timestep"] = int(missing_per_time.min().values)
        report["timesteps_with_gaps"] = int((missing_per_time > (report.get("geographic_land_elements", 0) / len(da.time) if geographic_mask is not None else 0)).sum().values)

    return report


def apply_analysis_mask(
    ds: Union[xr.Dataset, xr.DataArray],
    analysis_mask: xr.DataArray,
    fill_value: float = np.nan,
) -> Union[xr.Dataset, xr.DataArray]:
    """
    Apply the scientific analysis mask to a Dataset or DataArray.

    Any grid cell where `analysis_mask == False` (permanent land or invalid observations)
    is set strictly to `fill_value` (default: np.nan).

    Crucial Invariants:
    - Never replaces masked values with 0.0 (which would corrupt temperature statistics).
    - Preserves all coordinates, variable attributes, and dimension order.
    """
    # Ensure boolean mask
    mask_bool = analysis_mask.astype(bool)

    if isinstance(ds, xr.DataArray):
        # Apply where mask is True, otherwise fill_value
        result = ds.where(mask_bool, fill_value)
        result.name = ds.name
        result.attrs = ds.attrs.copy()
        result.attrs["analysis_mask_applied"] = 1
        return result

    # Dataset: apply to all data variables that share spatial dimensions
    masked_ds = ds.copy()
    for var_name, da in ds.data_vars.items():
        if "lat" in da.dims and "lon" in da.dims:
            masked_var = da.where(mask_bool, fill_value)
            masked_var.attrs = da.attrs.copy()
            masked_var.attrs["analysis_mask_applied"] = 1
            masked_ds[var_name] = masked_var

    masked_ds.attrs = ds.attrs.copy()
    masked_ds.attrs["analysis_mask_applied"] = 1
    return masked_ds


def verify_no_zero_filling(
    da: xr.DataArray,
    geographic_mask: xr.DataArray,
    tolerance: float = _ZERO_FILL_TOLERANCE,
) -> bool:
    """
    Verify that land cells or missing ocean cells have NOT been improperly filled with zeros.
    
    In tropical oceanography (e.g. Bay of Bengal, SST 25°C - 32°C), a value of exactly 0.0°C
    almost certainly indicates improper default zero-filling of missing data.
    """
    vals = da.values
    # Check if there are any exact zeros
    zeros = np.abs(vals) < tolerance
    zero_count = int(np.sum(zeros))
    if zero_count > 0:
        logger.error(
            f"Detected {zero_count} zero values in '{da.name}'. "
            f"Missing observations must be represented as NaN, never zero."
        )
        return False
    return True
