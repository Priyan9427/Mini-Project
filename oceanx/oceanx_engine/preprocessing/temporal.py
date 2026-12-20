"""
Temporal subsetting and aggregation utilities for ocean observation time series.
Preserves original daily observations without silent interpolation or aggregation.
Enforces calendar-based denominator discipline and boundary-leakage protection.
"""

from datetime import date, datetime
import logging
from typing import Any, Literal, Optional, Tuple, Union
import numpy as np
import pandas as pd
import xarray as xr

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

#: Days in a standard ISO week (Monday–Sunday).
_DAYS_PER_WEEK: int = 7

#: Mean days in a Julian year (365.25 = 365 + 1/4 to account for leap years).
_DAYS_PER_YEAR: float = 365.25

from oceanx.oceanx_engine.config.settings import StudyPeriod, settings
from oceanx.oceanx_engine.ingestion.validation import CoordinateError, validate_temporal_subset

logger = logging.getLogger(__name__)


def _validate_time_coordinate(time_coord: xr.DataArray) -> pd.DatetimeIndex:
    """
    Validate that time coordinate is non-empty, strictly monotonic, and free of duplicates.
    """
    if "time" not in time_coord.dims and time_coord.name != "time":
        raise CoordinateError("Dataset must have a 'time' coordinate.")

    try:
        raw_times = pd.to_datetime(time_coord.values)
    except Exception as e:
        raise CoordinateError(f"Unsupported or unparseable time coordinate: {e}") from e

    if len(raw_times) == 0:
        raise CoordinateError("Time coordinate is empty.")

    if len(raw_times) != len(set(raw_times)):
        raise CoordinateError("Duplicate timestamps detected in time coordinate.")

    time_diffs = np.diff(raw_times.astype(np.int64))
    if np.any(time_diffs <= 0):
        raise CoordinateError("Time coordinate must be strictly monotonically increasing.")

    return raw_times


def _extract_time_index(ds: Union[xr.Dataset, xr.DataArray]) -> pd.DatetimeIndex:
    """Return validated time index, preserving coordinate index timezone if present."""
    raw_times = _validate_time_coordinate(ds["time"])
    if hasattr(ds, "indexes") and "time" in ds.indexes:
        idx = ds.indexes["time"]
        if getattr(idx, "tz", None) is not None and raw_times.tz is None:
            raw_times = pd.DatetimeIndex(idx)
    return raw_times


def _slice_inclusive_calendar_period(
    ds: Union[xr.Dataset, xr.DataArray],
    raw_times: pd.DatetimeIndex,
    study_period: StudyPeriod,
) -> Tuple[Union[xr.Dataset, xr.DataArray], pd.Timestamp, pd.Timestamp]:
    """
    Slice observations to the half-open calendar interval
    [start_date 00:00:00, end_date + 1 day) matching the coordinate timezone.
    """
    start_day = pd.Timestamp(study_period.start_date)
    end_day = pd.Timestamp(study_period.end_date)
    if start_day.tzinfo is not None:
        start_day = start_day.tz_localize(None)
    if end_day.tzinfo is not None:
        end_day = end_day.tz_localize(None)
    start_day = start_day.normalize()
    end_day = end_day.normalize()

    if start_day > end_day:
        raise ValueError(f"study_period start_date ({start_day}) cannot be after end_date ({end_day}).")

    start_bound = start_day
    end_exclusive = end_day + pd.Timedelta(days=1)
    if raw_times.tz is not None:
        start_bound = start_bound.tz_localize(raw_times.tz)
        end_exclusive = end_exclusive.tz_localize(raw_times.tz)

    mask = np.asarray((raw_times >= start_bound) & (raw_times < end_exclusive), dtype=bool)
    return ds.isel(time=mask), start_day, end_day


def extract_temporal_subset(
    ds: xr.Dataset,
    study_period: Optional[Union[StudyPeriod, Tuple[Any, Any]]] = None,
    check_cadence: bool = False,
) -> xr.Dataset:
    """
    Extract observations within the specified study period.
    
    Preserves:
    - Original daily observations and timestamps
    - Coordinate attributes and encoding
    - Missing values without arbitrary filling
    """
    if study_period is None:
        study_period = settings.study_period
    elif isinstance(study_period, tuple):
        study_period = StudyPeriod(start_date=str(study_period[0]), end_date=str(study_period[1]))

    if "time" not in ds.coords:
        raise CoordinateError("Dataset must have 'time' coordinate to perform temporal extraction.")

    raw_times = _extract_time_index(ds)

    start_str = study_period.start_date
    end_str = study_period.end_date

    subset, _, _ = _slice_inclusive_calendar_period(ds, raw_times, study_period)

    if len(subset["time"]) == 0:
        raise CoordinateError(
            f"No observations found within study period {start_str} to {end_str}."
        )

    if check_cadence:
        validate_temporal_subset(subset, study_period=study_period, check_cadence=True)

    n_kept = int(len(subset.time))
    subset_start = pd.Timestamp(subset.time.values.min())
    subset_end = pd.Timestamp(subset.time.values.max())
    duration_days = (subset_end - subset_start).days + 1

    # Compute overlap fraction with the requested study period.
    sp_start = pd.Timestamp(study_period.start_date).normalize()
    sp_end = pd.Timestamp(study_period.end_date).normalize()
    sp_days = (sp_end - sp_start).days + 1
    overlap_frac = duration_days / sp_days if sp_days > 0 else 0.0

    logger.info(
        "Extracted temporal subset: %d observations, %s to %s "
        "(duration=%d days, overlap_fraction_with_study_period=%.3f)",
        n_kept, subset_start.date(), subset_end.date(), duration_days, overlap_frac,
    )

    return subset


def aggregate_temporal_resolution(
    ds: Union[xr.Dataset, xr.DataArray],
    target_freq: str = "weekly",
    study_period: Optional[Union[StudyPeriod, Tuple[Any, Any]]] = None,
    min_valid_frac: float = 0.5,
    min_coverage_fraction: float = 0.0,
    method: Literal["mean", "median"] = "mean",
) -> Union[xr.Dataset, xr.DataArray]:
    """
    Aggregate daily ocean observations to weekly or monthly resolution using
    rigorous calendar-day denominator discipline and boundary-leakage prevention.

    Scientific Conventions & Boundary Rules:
    ----------------------------------------
    - Boundary Leakage Protection:
        The input dataset is strictly sliced to the inclusive study period [T_start, T_end]
        BEFORE any temporal binning occurs. Observations occurring before T_start or after
        T_end are completely excluded and cannot contaminate partial boundary bins.
    - Weekly Aggregation ('weekly', 'w', '1w', 'w-mon'):
        Standard ISO week: Monday–Sunday.
        Resampling rule: 'W-MON' with closed='left' and label='left'.
        Each bin interval is [Monday 00:00:00, next Monday 00:00:00).
        The bin is labeled by the Monday calendar date.
    - Monthly Aggregation ('monthly', 'm', '1m', 'ms'):
        Calendar month bins: 1st of month to end of month.
        Resampling rule: 'MS' with closed='left' and label='left'.
        The bin is labeled by the 1st of that month.
    - Calendar-Day Denominator Discipline:
        The minimum valid-observation threshold is strictly:
            threshold = ceil(min_valid_frac * expected_calendar_days_in_bin)
        where expected_calendar_days_in_bin is the true count of Gregorian calendar days
        falling within the intersection of the bin interval and the prescribed study period:
            [max(bin_start, study_period_start), min(bin_end, study_period_end)].
        Missing calendar dates in the input dataset DO NOT reduce the denominator.
        If valid observations < threshold, the cell is assigned NaN (never zero, never interpolated).
    - Partial Period Coverage Filter (min_coverage_fraction):
        When ``min_coverage_fraction > 0``, bins at the start/end of the series
        with fewer calendar days than ``min_coverage_fraction * full_period_days``
        are dropped entirely before the validity threshold is applied.  For weekly
        bins the full period is ``_DAYS_PER_WEEK`` (7) days; for monthly bins it
        is the total days in that calendar month.  This prevents edge bins with
        only a handful of days from contributing biased aggregates.  When bins are
        dropped a WARNING is emitted: "Dropped N partial periods (< X% coverage)".
        The default is 0.0 (no filtering, opt-in behavior).
    - Reindexing / No Silent Skipping:
        The output is aligned to the complete sequence of expected bins in the study period.
        Any completely unobserved bin appears as NaN rather than being silently omitted.
    - Static Non-Temporal Variables:
        Non-temporal variables (e.g. static geographic_ocean_mask) are preserved untouched.
    - Aggregation Method:
        ``method='mean'`` (default) computes the per-bin arithmetic mean of valid
        daily observations.  ``method='median'`` computes the per-bin median
        instead, which is more robust to skewed SST distributions caused by
        transient heatwave outliers or sparse coastal coverage.

    Parameters:
    -----------
    ds : Union[xr.Dataset, xr.DataArray]
        Input gridded dataset or DataArray with daily 'time' coordinate.
    target_freq : str
        Target frequency: 'weekly', 'W', '1W', 'monthly', 'M', or 'MS'.
    study_period : Optional[Union[StudyPeriod, Tuple[Any, Any]]]
        Study period used for boundary validation and calendar day counting.
        Defaults to settings.study_period if None.
    min_valid_frac : float
        Minimum fraction of valid daily observations required per bin (default: 0.50).
        Must be strictly between 0.0 and 1.0.
    min_coverage_fraction : float
        Minimum fraction of a full period's calendar days that must fall within
        the study period for a bin to be retained (default: 0.0, no filtering).
        Set to e.g. 0.5 to drop bins with fewer than half the expected calendar days.
        Bins below this threshold are dropped and a WARNING is logged.
        Must be in [0.0, 1.0]; 0.0 disables the filter entirely.
    method : Literal['mean', 'median']
        Aggregation method applied to valid daily observations within each bin.
        'mean' (default) is the arithmetic mean; 'median' is more robust for
        skewed distributions but is significantly slower on large gridded arrays.

    Returns:
    --------
    Union[xr.Dataset, xr.DataArray]
        Temporally aggregated dataset or DataArray with preserved units, coordinates, and metadata.
    """
    # 1. Validate parameters
    if not isinstance(min_valid_frac, (int, float)) or not (0.0 < float(min_valid_frac) <= 1.0):
        raise ValueError(
            f"min_valid_frac must be a float strictly between 0.0 and 1.0 (got {min_valid_frac})."
        )
    min_valid_frac = float(min_valid_frac)

    if not isinstance(min_coverage_fraction, (int, float)) or not (0.0 <= float(min_coverage_fraction) <= 1.0):
        raise ValueError(
            f"min_coverage_fraction must be a float in [0.0, 1.0] (got {min_coverage_fraction}). "
            f"Use 0.0 to disable the filter."
        )
    min_coverage_fraction = float(min_coverage_fraction)

    if method not in ("mean", "median"):
        raise ValueError(f"method must be 'mean' or 'median' (got {method!r}).")

    # 2. Resolve study period
    if study_period is None:
        study_period = settings.study_period
    elif isinstance(study_period, tuple):
        study_period = StudyPeriod(start_date=str(study_period[0]), end_date=str(study_period[1]))

    if "time" not in ds.coords:
        raise CoordinateError("Dataset must contain 'time' coordinate to perform temporal aggregation.")

    raw_times = _extract_time_index(ds)

    freq_normalized = target_freq.strip().lower()
    if freq_normalized in ("weekly", "w", "1w", "w-mon"):
        resample_rule = "W-MON"
        res_label = "weekly"
        convention_desc = "ISO Monday-Sunday week (W-MON, label=left, closed=left)"
    elif freq_normalized in ("monthly", "m", "1m", "ms"):
        resample_rule = "MS"
        res_label = "monthly"
        convention_desc = "Calendar month (MS, label=left, closed=left)"
    else:
        raise ValueError(
            f"Unsupported temporal aggregation frequency: '{target_freq}'. Use 'weekly' or 'monthly'."
        )

    input_len = len(ds["time"]) if hasattr(ds, "__len__") else ds.sizes.get("time", "?")
    logger.info(
        f"Starting temporal aggregation: input length={input_len} timesteps, "
        f"target cadence={res_label!r}, method={method!r}, "
        f"min_valid_frac={min_valid_frac}, min_coverage_fraction={min_coverage_fraction}"
    )

    # 3. BOUNDARY LEAKAGE PROTECTION:
    # Strictly slice the input dataset to the inclusive calendar study period
    # [start_date 00:00:00, end_date + 1 day) BEFORE resampling so partial
    # first/last bins include all end-day timestamps (e.g., 12:00:00) and reject post-end leakage.
    ds_restricted, start_day, end_day = _slice_inclusive_calendar_period(ds, raw_times, study_period)
    if len(ds_restricted.time) == 0:
        raise CoordinateError(
            f"No observations found within study period {start_day.date()} to {end_day.date()}."
        )

    # 4. Calculate true expected calendar days for each bin across the full inclusive calendar period
    calendar_dates = pd.date_range(start_day, end_day, freq="D", tz=raw_times.tz)
    calendar_series = pd.Series(1, index=calendar_dates)
    expected_calendar_days = calendar_series.resample(resample_rule, label="left", closed="left").sum()

    # Retain bins that contain at least 1 calendar day inside the study period
    active_bins = expected_calendar_days[expected_calendar_days > 0]
    if len(active_bins) == 0:
        raise ValueError("No active temporal bins found within the study period.")

    # --- Partial period coverage filter ---
    # Drop bins whose calendar days within the study period fall below
    # min_coverage_fraction * full_period_days.  This prevents edge bins with
    # only a handful of days (e.g., 3 of 7 for a boundary week) from
    # contributing biased or noise-amplified aggregates.
    if res_label == "weekly":
        full_period_days = np.full(len(active_bins), float(_DAYS_PER_WEEK))
    else:
        # Monthly: full period is total calendar days in that month
        full_period_days = np.array(
            [active_bins.index[i].days_in_month for i in range(len(active_bins))],
            dtype=np.float64,
        )

    coverage_ratio = active_bins.values.astype(np.float64) / full_period_days
    coverage_keep = coverage_ratio >= min_coverage_fraction

    n_dropped = int(np.sum(~coverage_keep))
    if n_dropped > 0:
        pct_threshold = int(round(min_coverage_fraction * 100))
        logger.warning(
            f"Dropped {n_dropped} partial periods (< {pct_threshold}% coverage) "
            f"from {res_label} aggregation."
        )
        active_bins = active_bins[coverage_keep]
        full_period_days = full_period_days[coverage_keep]
        if len(active_bins) == 0:
            raise ValueError(
                "All temporal bins were dropped by the min_coverage_fraction filter. "
                "Consider using a smaller min_coverage_fraction value."
            )

    expected_days_da = xr.DataArray(
        active_bins.values.astype(np.float64),
        dims=["time"],
        coords={"time": active_bins.index},
    )
    min_required_da = np.ceil(expected_days_da * min_valid_frac)

    # 5. Resample and aggregate observations on the pre-restricted dataset
    resampler_da_kwargs: dict = dict(time=resample_rule, label="left", closed="left")

    if isinstance(ds_restricted, xr.DataArray):
        resampler = ds_restricted.resample(**resampler_da_kwargs)
        agg_result = (
            resampler.mean(dim="time", skipna=True)
            if method == "mean"
            else resampler.median(dim="time", skipna=True)
        )
        agg_result = agg_result.reindex(time=active_bins.index)

        finite_daily = np.isfinite(ds_restricted).astype(np.int32)
        finite_count = finite_daily.resample(**resampler_da_kwargs).sum(dim="time")
        finite_count = finite_count.reindex(time=active_bins.index, fill_value=0)

        result = agg_result.where(finite_count >= min_required_da, np.nan)
        result.name = ds_restricted.name
        result.attrs = ds_restricted.attrs.copy()
        result.attrs["temporal_resolution"] = res_label
        result.attrs["week_convention"] = convention_desc
        result.attrs["min_valid_fraction"] = min_valid_frac
        result.attrs["aggregation_method"] = method
        result.attrs["calendar_denominator_rule"] = "ceil(min_valid_frac * expected_calendar_days_in_bin)"

    else:
        static_vars = {k: v.copy() for k, v in ds_restricted.data_vars.items() if "time" not in v.dims}
        time_vars = ds_restricted.drop_vars(list(static_vars.keys()))

        resampler_ds = time_vars.resample(**resampler_da_kwargs)
        agg_result = (
            resampler_ds.mean(dim="time", skipna=True)
            if method == "mean"
            else resampler_ds.median(dim="time", skipna=True)
        )
        agg_result = agg_result.reindex(time=active_bins.index)

        result = xr.Dataset(coords=agg_result.coords, attrs=ds_restricted.attrs.copy())

        sst_obs_total: Optional[int] = None
        valid_bins_count: Optional[int] = None
        for var_name, da in time_vars.data_vars.items():
            finite_daily = np.isfinite(da).astype(np.int32)
            finite_count = finite_daily.resample(**resampler_da_kwargs).sum(dim="time")
            finite_count = finite_count.reindex(time=active_bins.index, fill_value=0)

            valid_bin_mask = finite_count >= min_required_da
            result[var_name] = agg_result[var_name].where(valid_bin_mask, np.nan)
            result[var_name].attrs = da.attrs.copy()
            result[var_name].attrs["temporal_resolution"] = res_label
            if var_name == "sst":
                contrib = finite_count.where(valid_bin_mask, 0)
                sst_obs_total = int(np.sum(contrib.values))
                per_bin_has_obs = np.any(valid_bin_mask.values, axis=tuple(range(1, valid_bin_mask.ndim))) if valid_bin_mask.ndim > 1 else valid_bin_mask.values
                valid_bins_count = int(np.sum(per_bin_has_obs))

        for k, v in static_vars.items():
            result[k] = v

        result.attrs["temporal_resolution"] = res_label
        result.attrs["temporal_binning_rule"] = resample_rule
        result.attrs["week_convention"] = convention_desc
        result.attrs["min_valid_fraction"] = min_valid_frac
        result.attrs["aggregation_method"] = method
        result.attrs["calendar_denominator_rule"] = "ceil(min_valid_frac * expected_calendar_days_in_bin)"
        result.attrs["n_temporal_bins"] = int(len(active_bins))
        result.attrs["bin_expected_days_min"] = int(active_bins.min())
        result.attrs["bin_expected_days_max"] = int(active_bins.max())
        if sst_obs_total is not None:
            result.attrs["contributing_daily_observations_total"] = sst_obs_total
        if valid_bins_count is not None:
            result.attrs["valid_temporal_bins"] = valid_bins_count

    logger.info(
        f"Aggregated observations to {res_label} resolution: {len(active_bins)} bins "
        f"(output length), spanning "
        f"{active_bins.index[0].date()} to {active_bins.index[-1].date()}, "
        f"method={method!r}, partial periods dropped={n_dropped}"
    )

    return result
