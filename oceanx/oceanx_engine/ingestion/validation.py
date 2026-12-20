"""
Scientific validation routines for NOAA OISST v2.1 datasets and Bay of Bengal subsets.
Enforces strict physical, dimensional, coordinate, and metadata invariants.
"""

import logging
from typing import Tuple
import numpy as np
import pandas as pd
import xarray as xr

from oceanx.oceanx_engine.config.settings import BoundingBox, StudyPeriod, settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level constants — physical bounds for NOAA OISST v2.1 variables
# ---------------------------------------------------------------------------

# Sea Surface Temperature (°C): seawater freezes at ~-1.8°C at 35 PSU; -3.0°C
# preserves supercooled observations; 45.0°C is an absolute open-ocean ceiling.
_SST_MIN_C: float = -3.0
_SST_MAX_C: float = 45.0

# SST Anomaly (°C): realistic climatological departure envelope;
# even severe ENSO / marine heatwave events rarely exceed ±5°C.
_SST_ANOM_MIN_C: float = -15.0
_SST_ANOM_MAX_C: float = 15.0

# OI Interpolation Error standard deviation (°C): non-negative by definition;
# values beyond 10°C indicate numerical instability or unmasked land cells.
_SST_ERR_MIN_C: float = 0.0
_SST_ERR_MAX_C: float = 10.0

# Sea Ice Concentration (%): 0–100 by definition.
_ICE_MIN_PCT: float = 0.0
_ICE_MAX_PCT: float = 100.0

# Anomaly-confusion detection threshold (°C): mean SST below this value in a tropical
# latitude band (0°–25°N) almost certainly means 'anom' was substituted for 'sst'.
_ANOMALY_CONFUSION_THRESHOLD_C: float = 15.0


class ValidationError(Exception):
    """Raised when an oceanographic dataset violates structural or scientific invariants."""
    pass


class CoordinateError(ValidationError):
    """Raised when coordinates are missing, malformed, or out of scientific bounds."""
    pass


class VariableError(ValidationError):
    """Raised when required data variables are missing, have invalid units, or violate physical limits."""
    pass


class MetadataError(ValidationError):
    """Raised when global attributes, conventions, or variable encodings are invalid."""
    pass


def validate_coordinates(
    ds: xr.Dataset,
    expected_coords: Tuple[str, ...] = ("lat", "lon", "time"),
    expected_res: float = 0.25,
    tolerance_res: float = 0.01,
) -> None:
    """
    Validate that required coordinates exist, have appropriate dtypes, ranges,
    monotonicity, and strict grid resolution.
    """
    for coord in expected_coords:
        if coord not in ds.coords:
            raise CoordinateError(
                f"Required coordinate '{coord}' missing from dataset. Available: {list(ds.coords.keys())}"
            )

    # Latitude checks
    lats = ds["lat"].values
    if len(lats) == 0:
        raise CoordinateError("Latitude coordinate array is empty.")
    if np.any(np.isnan(lats)):
        raise CoordinateError("Latitude coordinate contains NaN values.")
    if np.any((lats < -90.0) | (lats > 90.0)):
        raise CoordinateError(f"Latitude values out of valid bounds [-90, 90]: min={lats.min()}, max={lats.max()}")

    # Check monotonicity
    lat_diffs = np.diff(lats)
    is_ascending = np.all(lat_diffs > 0)
    is_descending = np.all(lat_diffs < 0)
    if not (is_ascending or is_descending):
        raise CoordinateError("Latitude coordinate is neither strictly ascending nor strictly descending.")

    # Check grid resolution spacing
    if len(lats) > 1:
        step_magnitudes = np.abs(lat_diffs)
        if not np.allclose(step_magnitudes, expected_res, atol=tolerance_res):
            raise CoordinateError(
                f"Latitude grid spacing violates {expected_res}° resolution: min_step={step_magnitudes.min():.4f}, "
                f"max_step={step_magnitudes.max():.4f}"
            )

    # Longitude checks
    lons = ds["lon"].values
    if len(lons) == 0:
        raise CoordinateError("Longitude coordinate array is empty.")
    if np.any(np.isnan(lons)):
        raise CoordinateError("Longitude coordinate contains NaN values.")
    if np.any((lons < -180.0) | (lons > 360.0)):
        raise CoordinateError(f"Longitude values out of valid range [-180, 360]: min={lons.min()}, max={lons.max()}")

    # Check longitude resolution spacing
    if len(lons) > 1:
        lon_diffs = np.diff(lons)
        if not np.allclose(lon_diffs, expected_res, atol=tolerance_res):
            raise CoordinateError(
                f"Longitude grid spacing violates {expected_res}° resolution: min_step={lon_diffs.min():.4f}, "
                f"max_step={lon_diffs.max():.4f}"
            )

    # Time checks
    times = ds["time"].values
    if len(times) == 0:
        raise CoordinateError("Time coordinate is empty.")
    if np.any(pd.isna(times)):
        raise CoordinateError("Time coordinate contains NaT/NaN values.")
    if len(times) > 1:
        time_series = pd.Series(times)
        time_diffs = time_series.diff().dropna()
        if (time_diffs <= pd.Timedelta(0)).any():
            raise CoordinateError("Time coordinate has non-monotonic or duplicate timestamps.")


def validate_variables(
    ds: xr.Dataset,
    required_vars: Tuple[str, ...] = ("sst", "anom", "err", "ice"),
    check_anomaly_confusion: bool = True,
) -> None:
    """
    Validate that all required NOAA OISST variables exist with valid dimensions,
    strict units, physical ranges, and expected encodings.

    Scientific Physical Limits & Rationale:
    --------------------------------------
    - 'sst' (Sea Surface Temperature):
        Units: degrees Celsius ('degC', 'Celsius', 'degrees C').
        Bounds: [-3.0°C, 45.0°C]. Seawater freezes at approximately -1.8°C at 35 PSU salinity;
        allowing a -3.0°C margin preserves supercooled and polar observations while rejecting
        unconverted Kelvin temperatures (0 K = -273.15°C). 45.0°C represents an absolute physical
        ceiling for open ocean surface temperatures (highest observed ~36-38°C in Persian Gulf).
    - 'anom' (Sea Surface Temperature Anomaly):
        Units: degrees Celsius ('degC', 'Celsius', 'degrees C').
        Bounds: [-15.0°C, 15.0°C]. Climatological departures rarely exceed ±5.0°C even during severe
        marine heatwaves or ENSO events. A ±15.0°C envelope accommodates extreme localized anomalies
        while immediately flagging unscaled raw temperatures or fill-value leakage.
    - 'err' (Optimum Interpolation Error Standard Deviation):
        Units: degrees Celsius ('degC', 'Celsius', 'degrees C').
        Bounds: [0.0°C, 10.0°C]. Standard error is mathematically non-negative (>= 0.0°C). Values in
        well-observed waters range from 0.15°C to 0.50°C, rising toward 1.5°C-2.0°C in data-sparse
        regions. Values exceeding 10.0°C flag numerical instability or unmasked land cells.
    - 'ice' (Sea Ice Concentration):
        Units: percentage ('%', 'percent', 'percentage', 'fraction', '1').
        Bounds: [0.0%, 100.0%]. Fraction or percentage of sea ice coverage. In tropical domains
        such as the Bay of Bengal (5°N–15°N), ice is unobserved (all NaN) or 0.0%.
    """
    for var_name in required_vars:
        if var_name not in ds.data_vars:
            raise VariableError(
                f"Required variable '{var_name}' not present in dataset. Available: {list(ds.data_vars.keys())}"
            )

        var = ds[var_name]

        # Check required spatial and temporal dimensions
        for dim in ("lat", "lon", "time"):
            if dim not in var.dims:
                raise VariableError(f"Variable '{var_name}' missing expected dimension '{dim}'. Dimensions: {var.dims}")

        # Strict units validation
        units = str(var.attrs.get("units", "")).strip().lower()
        if var_name in ("sst", "anom", "err"):
            valid_temp_units = {"celsius", "c", "degc", "degrees c", "degrees celsius"}
            if units not in valid_temp_units:
                raise VariableError(
                    f"Variable '{var_name}' has invalid units '{var.attrs.get('units')}'. "
                    f"Expected Celsius (one of {valid_temp_units})."
                )
        elif var_name == "ice":
            valid_ice_units = {"%", "percent", "percentage", "fraction", "1"}
            if units not in valid_ice_units:
                raise VariableError(
                    f"Variable 'ice' has invalid units '{var.attrs.get('units')}'. "
                    f"Expected percentage (one of {valid_ice_units})."
                )

        # Physical range validation
        vals = var.values
        valid_vals = vals[np.isfinite(vals)]

        # 'ice' can be completely unobserved/NaN in tropical waters like Bay of Bengal
        if var_name == "ice" and len(valid_vals) == 0:
            continue

        if len(valid_vals) == 0:
            raise VariableError(f"Variable '{var_name}' has no finite values across the grid (all NaN).")

        if var_name == "sst":
            if np.any(valid_vals < _SST_MIN_C):
                raise VariableError(f"SST contains physically impossible sub-freezing values (< {_SST_MIN_C}°C): min={valid_vals.min():.2f}")
            if np.any(valid_vals > _SST_MAX_C):
                raise VariableError(f"SST contains physically impossible extreme heat values (> {_SST_MAX_C}°C): max={valid_vals.max():.2f}")

            # Anomaly confusion check
            if check_anomaly_confusion:
                mean_sst = float(np.mean(valid_vals))
                lats = ds["lat"].values
                if np.all(lats >= 0.0) and np.all(lats <= 25.0):
                    if mean_sst < _ANOMALY_CONFUSION_THRESHOLD_C:
                        raise VariableError(
                            f"Detected mean SST of {mean_sst:.2f}°C in tropical domain. "
                            f"This indicates SST Anomaly ('anom') was substituted for raw SST ('sst')."
                        )

        elif var_name == "anom":
            if np.any(valid_vals < _SST_ANOM_MIN_C) or np.any(valid_vals > _SST_ANOM_MAX_C):
                raise VariableError(
                    f"SST anomaly contains values outside realistic bounds "
                    f"[{_SST_ANOM_MIN_C}°C, {_SST_ANOM_MAX_C}°C]: "
                    f"range=[{valid_vals.min():.2f}, {valid_vals.max():.2f}]"
                )

        elif var_name == "err":
            if np.any(valid_vals < _SST_ERR_MIN_C) or np.any(valid_vals > _SST_ERR_MAX_C):
                raise VariableError(
                    f"SST error standard deviation outside physical bounds "
                    f"[{_SST_ERR_MIN_C}°C, {_SST_ERR_MAX_C}°C]: "
                    f"range=[{valid_vals.min():.2f}, {valid_vals.max():.2f}]"
                )

        elif var_name == "ice":
            if np.any(valid_vals < _ICE_MIN_PCT) or np.any(valid_vals > _ICE_MAX_PCT):
                raise VariableError(
                    f"Sea ice concentration outside valid bounds "
                    f"[{_ICE_MIN_PCT}%, {_ICE_MAX_PCT}%]: "
                    f"range=[{valid_vals.min():.2f}, {valid_vals.max():.2f}]"
                )


def validate_spatial_subset(
    ds: xr.Dataset,
    bbox: BoundingBox,
    expected_res: float = 0.25,
    tolerance_res: float = 0.01,
) -> None:
    """
    Validate that an extracted regional subset conforms to exact bounding coordinates,
    cell centers, and a 40x40 grid.
    """
    lats = ds["lat"].values
    lons = ds["lon"].values

    if len(lats) == 0 or len(lons) == 0:
        raise CoordinateError("Spatial subset has 0 latitude or longitude cells.")

    # Expected grid shape: exactly 40 x 40 for Bay of Bengal (5-15°N, 80-90°E at 0.25°)
    expected_lat_count = int(round((bbox.lat_max - bbox.lat_min) / expected_res))
    expected_lon_count = int(round((bbox.lon_max - bbox.lon_min) / expected_res))

    if len(lats) != expected_lat_count:
        raise CoordinateError(
            f"Extracted latitude count ({len(lats)}) does not match expected {expected_lat_count} cells."
        )
    if len(lons) != expected_lon_count:
        raise CoordinateError(
            f"Extracted longitude count ({len(lons)}) does not match expected {expected_lon_count} cells."
        )

    # Validate exact cell centers:
    # Cell centers are offset by +0.125 from grid boundaries: 5.125, 5.375, ..., 14.875
    half_cell = expected_res / 2.0
    expected_lats_asc = np.arange(bbox.lat_min + half_cell, bbox.lat_max, expected_res, dtype=np.float32)
    expected_lons_asc = np.arange(bbox.lon_min + half_cell, bbox.lon_max, expected_res, dtype=np.float32)

    actual_lats = lats if lats[0] < lats[-1] else lats[::-1]
    if not np.allclose(actual_lats, expected_lats_asc, atol=tolerance_res):
        raise CoordinateError(
            f"Extracted latitude cell centers do not match expected centers: min={actual_lats[0]:.3f} vs {expected_lats_asc[0]:.3f}"
        )

    if not np.allclose(lons, expected_lons_asc, atol=tolerance_res):
        raise CoordinateError(
            f"Extracted longitude cell centers do not match expected centers: min={lons[0]:.3f} vs {expected_lons_asc[0]:.3f}"
        )


def validate_temporal_subset(
    ds: xr.Dataset,
    study_period: StudyPeriod,
    check_cadence: bool = False,
    enforce_full_period: bool = False,
) -> None:
    """
    Validate that timestamps strictly fall within the study period, contain no duplicate
    calendar dates (even if hourly timestamps differ), contain no missing calendar days
    in sequence (when check_cadence=True), and are chronologically ordered.

    Parameters:
    -----------
    ds : xr.Dataset
        Dataset with 'time' coordinate.
    study_period : StudyPeriod
        Study period containing start_date and end_date.
    check_cadence : bool
        If True, enforces that every calendar day between min and max date is present.
    enforce_full_period : bool
        If True, requires the dataset to span the full study period from start_date to end_date.
    """
    times = pd.to_datetime(ds["time"].values)
    if len(times) == 0:
        raise CoordinateError("Time coordinate is empty.")
    if np.any(pd.isna(times)):
        raise CoordinateError("Time coordinate contains NaT/NaN values.")

    start_dt = pd.to_datetime(study_period.start_date)
    end_dt = pd.to_datetime(study_period.end_date) + pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1)

    if times.min() < start_dt or times.max() > end_dt:
        raise CoordinateError(
            f"Dataset temporal coverage [{times.min()}, {times.max()}] extends outside "
            f"prescribed study period [{study_period.start_date}, {study_period.end_date}]"
        )

    if enforce_full_period:
        expected_start = pd.to_datetime(study_period.start_date).normalize()
        expected_end = pd.to_datetime(study_period.end_date).normalize()
        if times.min().normalize() != expected_start or times.max().normalize() != expected_end:
            raise CoordinateError(
                f"Dataset does not span complete study period [{study_period.start_date}, {study_period.end_date}]: "
                f"actual span [{times.min().strftime('%Y-%m-%d')}, {times.max().strftime('%Y-%m-%d')}]."
            )

    if len(times) > 1:
        # Check chronological ordering and strictly positive timestamp increments
        time_diffs = pd.Series(times).diff().dropna()
        if (time_diffs <= pd.Timedelta(0)).any():
            raise CoordinateError("Time coordinate has non-monotonic or identical timestamps.")

        # Detect duplicate calendar dates, including timestamps that differ by hours
        # e.g., 2021-01-01T00:00:00 and 2021-01-01T12:00:00
        dates_series = pd.Series(times).dt.normalize()
        duplicates = dates_series[dates_series.duplicated()]
        if len(duplicates) > 0:
            dup_date_str = duplicates.iloc[0].strftime("%Y-%m-%d")
            raise CoordinateError(
                f"Duplicate observation detected for calendar date '{dup_date_str}'. "
                f"Multiple distinct timestamps belong to the same calendar day."
            )

        # Cadence check: ensure no missing calendar days
        if check_cadence:
            expected_range = pd.date_range(start=times.min().normalize(), end=times.max().normalize(), freq="D")
            actual_dates = pd.DatetimeIndex(dates_series)
            missing_dates = expected_range.difference(actual_dates)
            if len(missing_dates) > 0:
                raise CoordinateError(
                    f"Detected {len(missing_dates)} missing daily observation(s) in time series: "
                    f"First missing: {missing_dates[0].strftime('%Y-%m-%d')}"
                )
