"""
Deterministic multi-year dataset assembly for NOAA OISST v2.1 observations.

Coordinates daily ingestion, temporal concatenation, coordinate alignment,
scientific masking (geographic, observational, and analysis), and temporal aggregation.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np
import pandas as pd
import xarray as xr

from oceanx.oceanx_engine.config.settings import (
    BoundingBox,
    StudyPeriod,
    settings,
)
from oceanx.oceanx_engine.ingestion.cache import CacheCorruptionError
from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK
from oceanx.oceanx_engine.ingestion.oisst import OISSTIngestor, OISSTDownloadError
from oceanx.oceanx_engine.ingestion.validation import (
    ValidationError,
    CoordinateError,
    validate_coordinates,
)
from oceanx.oceanx_engine.preprocessing.masks import (
    create_geographic_ocean_mask,
    create_valid_sst_mask,
    create_analysis_mask,
)
from oceanx.oceanx_engine.preprocessing.missing import (
    apply_analysis_mask,
    assess_missingness,
    verify_no_zero_filling,
)
from oceanx.oceanx_engine.preprocessing.temporal import aggregate_temporal_resolution

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

# Maximum number of parallel worker threads for concurrent daily file I/O.
# Caps at 12 to avoid saturating HDD-backed cache directories.
_ASSEMBLY_MAX_WORKERS: int = 12

# Default minimum fraction of valid daily observations required per temporal bin.
# Matches the pilot protocol 50% threshold (inclusive).
_DEFAULT_MIN_VALID_FRAC: float = 0.50


def _compute_source_cache_subset_sha256(
    ingestor: Any,
    dates: pd.DatetimeIndex,
) -> Optional[str]:
    """
    Digest the exact cached source files used for an assembled experiment.

    The payload binds each requested calendar date to the SHA-256 recorded in the
    cache manifest, so a scientific-provenance replay detects any source-file
    substitution without hashing every NetCDF byte again.
    """
    cache = getattr(ingestor, "cache", None)
    manifest = getattr(cache, "_manifest", None)
    if not isinstance(manifest, dict) or not manifest:
        return None

    by_date: Dict[str, set[str]] = {}
    for entry in manifest.values():
        if not isinstance(entry, dict):
            continue
        day = entry.get("date")
        digest = entry.get("sha256")
        if isinstance(day, str) and isinstance(digest, str) and digest:
            by_date.setdefault(day, set()).add(digest)

    bound_days: List[Dict[str, str]] = []
    for ts in dates:
        day = pd.Timestamp(ts).strftime("%Y-%m-%d")
        digests = by_date.get(day)
        if not digests or len(digests) != 1:
            return None
        bound_days.append({"date": day, "sha256": next(iter(digests))})

    payload = {
        "schema": "oceanx.source_cache_subset.v1",
        "days": bound_days,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

_CF_TIME_UNITS_RE = re.compile(
    r"^\s*(seconds|second|secs|sec|s|minutes|minute|mins|min|hours|hour|hrs|hr|h|days|day|d)\s+since\s+.+$",
    re.IGNORECASE,
)


class DatasetAssemblyError(Exception):
    """Raised when dataset assembly fails due to missing data or alignment errors."""
    pass


def validate_spatial_domain(
    spatial_domain: BoundingBox,
    expected_res: float = settings.expected_spatial_res,
) -> BoundingBox:
    """Validate geographic bounding box bounds and minimum resolution span."""
    for field_name, val in (
        ("lat_min", spatial_domain.lat_min),
        ("lat_max", spatial_domain.lat_max),
        ("lon_min", spatial_domain.lon_min),
        ("lon_max", spatial_domain.lon_max),
    ):
        if not math.isfinite(val):
            raise DatasetAssemblyError(f"Spatial domain '{field_name}' must be finite, got {val}.")

    if spatial_domain.lat_min < -90.0 or spatial_domain.lat_max > 90.0 or spatial_domain.lat_min >= spatial_domain.lat_max:
        raise DatasetAssemblyError(
            f"Invalid spatial_domain latitudes [{spatial_domain.lat_min}, {spatial_domain.lat_max}]; "
            f"must satisfy -90 <= lat_min < lat_max <= 90."
        )
    if spatial_domain.lon_min < -180.0 or spatial_domain.lon_max > 360.0 or spatial_domain.lon_min >= spatial_domain.lon_max:
        raise DatasetAssemblyError(
            f"Invalid spatial_domain longitudes [{spatial_domain.lon_min}, {spatial_domain.lon_max}]; "
            f"must satisfy -180 <= lon_min < lon_max <= 360."
        )
    if (spatial_domain.lat_max - spatial_domain.lat_min) < (expected_res - 1e-6) or (
        spatial_domain.lon_max - spatial_domain.lon_min
    ) < (expected_res - 1e-6):
        raise DatasetAssemblyError(
            f"Spatial domain must span at least one {expected_res}° grid cell: {spatial_domain}"
        )
    return spatial_domain


def parse_cf_time_variable(time_var: Any, filename: str = "") -> List[pd.Timestamp]:
    """
    Parse NetCDF CF time coordinate values using the file's actual `units` and `calendar` metadata.
    Raises DatasetAssemblyError on missing, malformed, or unsupported CF time units.
    """
    import netCDF4

    src = f" in '{filename}'" if filename else ""
    try:
        raw_vals = time_var[:]
    except Exception as e:
        raise DatasetAssemblyError(f"Failed to read 'time' variable{src}: {e}") from e

    if np.size(raw_vals) == 0:
        raise DatasetAssemblyError(f"Time coordinate is empty{src}.")

    if np.ma.isMaskedArray(raw_vals) and np.any(np.ma.getmaskarray(raw_vals)):
        raise DatasetAssemblyError(f"Time coordinate contains masked/missing values{src}.")

    raw_arr = np.asarray(raw_vals, dtype=np.float64).ravel()
    if not np.all(np.isfinite(raw_arr)):
        raise DatasetAssemblyError(f"Time coordinate contains non-finite values{src}.")

    units = getattr(time_var, "units", None)
    if not isinstance(units, str) or not units.strip():
        raise DatasetAssemblyError(f"Missing or empty CF 'units' attribute on 'time' variable{src}.")
    if not _CF_TIME_UNITS_RE.match(units):
        raise DatasetAssemblyError(f"Unsupported or malformed CF time units '{units}'{src}.")

    calendar = str(getattr(time_var, "calendar", "standard")).strip().lower()
    try:
        decoded = netCDF4.num2date(
            raw_arr,
            units=units,
            calendar=calendar,
            only_use_cftime_datetimes=False,
            only_use_python_datetimes=False,
        )
    except Exception as e:
        raise DatasetAssemblyError(
            f"Failed to parse CF time values with units='{units}', calendar='{calendar}'{src}: {e}"
        ) from e

    timestamps: List[pd.Timestamp] = []
    for dt_obj in np.atleast_1d(decoded):
        try:
            timestamps.append(
                pd.Timestamp(
                    year=int(dt_obj.year),
                    month=int(dt_obj.month),
                    day=int(dt_obj.day),
                    hour=int(getattr(dt_obj, "hour", 0)),
                    minute=int(getattr(dt_obj, "minute", 0)),
                    second=int(getattr(dt_obj, "second", 0)),
                )
            )
        except Exception as e:
            raise DatasetAssemblyError(
                f"Converted CF datetime '{dt_obj}' cannot be represented as valid calendar timestamp{src}: {e}"
            ) from e
    return timestamps


def assemble_multi_year_dataset(
    start_date: Union[date, str],
    end_date: Union[date, str],
    ingestor: Optional[OISSTIngestor] = None,
    temporal_resolution: str = "daily",
    apply_masks: bool = True,
    use_official_mask: bool = True,
    spatial_domain: Optional[BoundingBox] = None,
    allow_download: Optional[bool] = None,
    verify_checksum: bool = True,
) -> xr.Dataset:
    """
    Assemble a multi-year gridded oceanographic dataset across a specified date range.

    Parameters:
    -----------
    start_date : Union[date, str]
        Start date (inclusive), YYYY-MM-DD or date object.
    end_date : Union[date, str]
        End date (inclusive), YYYY-MM-DD or date object.
    ingestor : Optional[OISSTIngestor]
        Ingestor instance to fetch and cache daily NetCDF files.
        If None, a default OISSTIngestor is instantiated.
    temporal_resolution : str
        Target temporal resolution: "daily", "weekly", or "monthly".
    apply_masks : bool
        If True, computes geographic, valid SST, and analysis masks and applies
        the analysis mask to all ocean variables (masked cells set to NaN).
    use_official_mask : bool
        If True, loads the official NOAA land-sea mask for geographic classification.
    spatial_domain : Optional[BoundingBox]
        Spatial domain configuration. Defaults to settings.bbox.

    Returns:
    --------
    xr.Dataset
        Assembled, masked, and temporally aggregated dataset with complete metadata.
    """
    # Parse dates
    if isinstance(start_date, str):
        d_start = datetime.strptime(start_date, "%Y-%m-%d").date()
    else:
        d_start = start_date

    if isinstance(end_date, str):
        d_end = datetime.strptime(end_date, "%Y-%m-%d").date()
    else:
        d_end = end_date

    if d_start > d_end:
        raise DatasetAssemblyError(
            f"start_date ({d_start}) cannot be after end_date ({d_end})."
        )

    target_bbox: Optional[BoundingBox] = (
        validate_spatial_domain(spatial_domain) if spatial_domain is not None else None
    )

    if ingestor is None:
        ingestor = OISSTIngestor()

    # Generate daily dates
    date_range = pd.date_range(d_start, d_end, freq="D")
    expected_days = len(date_range)
    logger.info(
        f"Assembling multi-year dataset: {d_start} to {d_end} "
        f"({expected_days} daily timesteps, target: {temporal_resolution})"
    )

    ingestor_cfg = getattr(ingestor, "config", None)
    can_dl = allow_download if allow_download is not None else (getattr(ingestor_cfg, "allow_remote_downloads", True) if ingestor_cfg else True)
    cache_dir = getattr(getattr(ingestor, "cache", None), "cache_dir", Path("data/cache"))
    cfg_bbox = getattr(ingestor_cfg, "bbox", None) or settings.bbox

    # Check if custom spatial_domain fits inside the regional cached subset
    domain_inside_bob = True
    if target_bbox is not None:
        domain_inside_bob = (
            target_bbox.lat_min >= cfg_bbox.lat_min - 1e-6
            and target_bbox.lat_max <= cfg_bbox.lat_max + 1e-6
            and target_bbox.lon_min >= cfg_bbox.lon_min - 1e-6
            and target_bbox.lon_max <= cfg_bbox.lon_max + 1e-6
        )

    # The cache pre-flight below knows only the standard OISSTIngestor layout.
    # Custom ingestors are authoritative for their own fetch_day sources, so let
    # the per-day path resolve them instead of failing before fetch_day runs.
    if not can_dl and isinstance(ingestor, OISSTIngestor):
        pre_missing = []
        for ts in date_range:
            date_s = ts.strftime("%Y%m%d")
            bob_path = cache_dir / f"oisst_bob_{date_s}.nc"
            raw_path = cache_dir / f"oisst_raw_{date_s}.nc"
            sample_path = Path("data/raw_sample") / f"oisst-avhrr-v02r01.{date_s}.nc"
            sample_bob = Path("data/raw_sample") / f"bob_{date_s}.nc"
            has_domain_file = (
                (domain_inside_bob and bob_path.exists())
                or raw_path.exists()
                or sample_path.exists()
                or (domain_inside_bob and sample_bob.exists())
            )
            if not has_domain_file:
                pre_missing.append(str(ts.date()))
        if pre_missing:
            err_msg = (
                f"Failed to assemble dataset: {len(pre_missing)}/{expected_days} dates missing "
                f"for requested spatial domain. First missing: {pre_missing[0]}"
            )
            logger.error(err_msg)
            raise DatasetAssemblyError(err_msg)

    # Fast direct NetCDF path: if using standard OISSTIngestor and all daily subsets are cached
    all_bob_cached = False
    bob_files: List[Tuple[pd.Timestamp, Path]] = []
    if isinstance(ingestor, OISSTIngestor) and hasattr(ingestor, "cache") and domain_inside_bob:
        all_bob_cached = True
        for ts in date_range:
            date_s = ts.strftime("%Y%m%d")
            p = ingestor.cache.cache_dir / f"oisst_bob_{date_s}.nc"
            if not p.exists():
                all_bob_cached = False
                break
            bob_files.append((ts, p))

    if all_bob_cached and len(bob_files) == expected_days:
        import netCDF4

        def _extract_var_attrs(nc_var: Any) -> Dict[str, Any]:
            skip = {"_FillValue", "missing_value", "scale_factor", "add_offset"}
            return {k: getattr(nc_var, k) for k in nc_var.ncattrs() if k not in skip}

        def _verify_and_open(nc_path: Path) -> Any:
            if nc_path.stat().st_size == 0:
                raise CacheCorruptionError(f"Cached NetCDF file '{nc_path.name}' is empty (0 bytes).")
            if verify_checksum:
                meta = ingestor.cache.get_metadata(nc_path.name)
                if meta is None:
                    raise CacheCorruptionError(
                        f"Cannot verify checksum for '{nc_path.name}': entry is missing from manifest."
                    )
                expected_sha = meta.get("sha256")
                if not expected_sha:
                    raise CacheCorruptionError(
                        f"Cannot verify checksum for '{nc_path.name}': manifest contains no recorded checksum."
                    )
                actual_sha = ingestor.cache._calculate_sha256(nc_path)
                if actual_sha != expected_sha:
                    raise CacheCorruptionError(
                        f"Checksum verification failed for '{nc_path.name}': "
                        f"expected {expected_sha[:12]}..., got {actual_sha[:12]}..."
                    )
            try:
                return netCDF4.Dataset(nc_path, "r")
            except Exception as exc:
                raise CacheCorruptionError(
                    f"Corrupted or unreadable cached NetCDF file '{nc_path.name}': {exc}"
                ) from exc

        with NETCDF_IO_LOCK:
            first_nc = _verify_and_open(bob_files[0][1])
            try:
                if "lat" not in first_nc.variables or "lon" not in first_nc.variables:
                    raise DatasetAssemblyError(
                        f"Cached file '{bob_files[0][1].name}' missing required 'lat'/'lon' coordinates."
                    )
                lats = np.array(first_nc.variables["lat"][:], dtype=np.float32)
                lons = np.array(first_nc.variables["lon"][:], dtype=np.float32)
                var_attrs = {
                    vname: _extract_var_attrs(first_nc.variables[vname])
                    for vname in ("sst", "anom", "err", "ice")
                    if vname in first_nc.variables
                }
                present_optional = {vname for vname in ("anom", "err", "ice") if vname in first_nc.variables}
            finally:
                first_nc.close()

        sst_arr = np.full((expected_days, 1, len(lats), len(lons)), np.nan, dtype=np.float32)
        anom_arr = np.full((expected_days, 1, len(lats), len(lons)), np.nan, dtype=np.float32)
        err_arr = np.full((expected_days, 1, len(lats), len(lons)), np.nan, dtype=np.float32)
        ice_arr = np.full((expected_days, 1, len(lats), len(lons)), np.nan, dtype=np.float32)
        times: List[pd.Timestamp] = []

        def _read_2d_or_4d(nc_var: Any, fname: str) -> np.ndarray:
            arr = nc_var[:]
            if np.ma.isMaskedArray(arr):
                arr = np.ma.filled(arr.astype(np.float32), np.nan)
            else:
                arr = np.asarray(arr, dtype=np.float32)
            arr2d = np.squeeze(arr)
            if arr2d.shape != (len(lats), len(lons)):
                raise DatasetAssemblyError(
                    f"Spatial grid mismatch in '{fname}': got {arr2d.shape}, expected {(len(lats), len(lons))}."
                )
            return arr2d

        for i, (ts, p) in enumerate(bob_files):
            with NETCDF_IO_LOCK:
                # File 0 was already verified above; verify files 1..N-1 cleanly
                if i == 0:
                    try:
                        nc = netCDF4.Dataset(p, "r")
                    except Exception as exc:
                        raise CacheCorruptionError(f"Corrupted cached NetCDF '{p.name}': {exc}") from exc
                else:
                    nc = _verify_and_open(p)

                try:
                    if "sst" not in nc.variables or "time" not in nc.variables:
                        raise DatasetAssemblyError(
                            f"Cached file '{p.name}' missing required 'sst' or 'time' variable."
                        )
                    parsed_ts = parse_cf_time_variable(nc.variables["time"], filename=p.name)
                    if len(parsed_ts) != 1:
                        raise DatasetAssemblyError(
                            f"Expected 1 timestep in daily file '{p.name}', found {len(parsed_ts)}."
                        )
                    expected_day = ts.strftime("%Y-%m-%d")
                    actual_day = parsed_ts[0].strftime("%Y-%m-%d")
                    if actual_day != expected_day:
                        raise DatasetAssemblyError(
                            f"Timestamp mismatch in cached file '{p.name}': internal date '{actual_day}' "
                            f"does not match requested date '{expected_day}'."
                        )
                    times.append(parsed_ts[0])

                    sst_arr[i, 0] = _read_2d_or_4d(nc.variables["sst"], p.name)
                    if "anom" in nc.variables:
                        anom_arr[i, 0] = _read_2d_or_4d(nc.variables["anom"], p.name)
                    if "err" in nc.variables:
                        err_arr[i, 0] = _read_2d_or_4d(nc.variables["err"], p.name)
                    if "ice" in nc.variables:
                        ice_arr[i, 0] = _read_2d_or_4d(nc.variables["ice"], p.name)
                finally:
                    nc.close()

        data_vars: Dict[str, Any] = {
            "sst": (("time", "zlev", "lat", "lon"), sst_arr, var_attrs.get("sst", {})),
        }
        if "anom" in present_optional:
            data_vars["anom"] = (("time", "zlev", "lat", "lon"), anom_arr, var_attrs.get("anom", {}))
        if "err" in present_optional:
            data_vars["err"] = (("time", "zlev", "lat", "lon"), err_arr, var_attrs.get("err", {}))
        if "ice" in present_optional:
            data_vars["ice"] = (("time", "zlev", "lat", "lon"), ice_arr, var_attrs.get("ice", {}))

        assembled = xr.Dataset(
            data_vars=data_vars,
            coords={
                "time": times,
                "zlev": np.array([0.0], dtype=np.float32),
                "lat": lats,
                "lon": lons,
            },
        )
    else:
        daily_datasets: List[xr.Dataset] = []
        missing_dates: List[str] = []
        fatal_errors: List[Exception] = []

        use_bob_subset = domain_inside_bob
        def _fetch_single_day(ts: pd.Timestamp) -> Tuple[pd.Timestamp, Optional[xr.Dataset], Optional[str], Optional[Exception]]:
            current_date = ts.date()
            try:
                try:
                    ds_day = ingestor.fetch_day(
                        current_date,
                        extract_bob=use_bob_subset,
                        allow_download=allow_download,
                    )
                except TypeError:
                    ds_day = ingestor.fetch_day(current_date)
                if "time" not in ds_day.coords and "time" not in ds_day.variables:
                    raise DatasetAssemblyError(
                        f"Fetched daily dataset for '{current_date.strftime('%Y-%m-%d')}' is missing 'time' coordinate."
                    )
                day_times = pd.DatetimeIndex(pd.to_datetime(ds_day["time"].values))
                if len(day_times) != 1:
                    raise DatasetAssemblyError(
                        f"Expected 1 timestep for date '{current_date.strftime('%Y-%m-%d')}', found {len(day_times)}."
                    )
                expected_day = current_date.strftime("%Y-%m-%d")
                actual_day = day_times[0].strftime("%Y-%m-%d")
                if actual_day != expected_day:
                    raise DatasetAssemblyError(
                        f"Timestamp mismatch in fetched day '{expected_day}': internal date '{actual_day}' "
                        f"does not match requested date '{expected_day}'."
                    )
                return (ts, ds_day, None, None)
            except (CacheCorruptionError, DatasetAssemblyError, ValidationError, CoordinateError) as ce:
                return (ts, None, None, ce)
            except Exception as e:
                logger.debug(f"Failed to fetch {current_date}: {e}")
                return (ts, None, str(current_date), None)

        # Parallelize loading across available threads for fast I/O
        workers = min(_ASSEMBLY_MAX_WORKERS, len(date_range))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ds-assemble") as executor:
            results = list(executor.map(_fetch_single_day, date_range))

        # Preserve strict chronological ordering
        results.sort(key=lambda x: x[0])
        for ts, ds_day, err_str, fatal_exc in results:
            if fatal_exc is not None:
                fatal_errors.append(fatal_exc)
            if ds_day is not None:
                daily_datasets.append(ds_day)
            if err_str is not None:
                missing_dates.append(err_str)

        if fatal_errors:
            raise fatal_errors[0]

        if missing_dates:
            err_msg = (
                f"Failed to assemble dataset: {len(missing_dates)}/{expected_days} dates missing. "
                f"First missing: {missing_dates[0]}"
            )
            logger.error(err_msg)
            raise DatasetAssemblyError(err_msg)

        # Concatenate along time dimension deterministically
        try:
            assembled = xr.concat(daily_datasets, dim="time", data_vars="minimal", coords="minimal", compat="override")
        except Exception as e:
            raise DatasetAssemblyError(f"Failed to concatenate daily datasets: {e}") from e

    # Ensure chronological order and monotonically increasing time
    assembled = assembled.sortby("time")

    # Apply spatial domain slicing consistently across cached and per-day paths
    if target_bbox is not None:
        from oceanx.oceanx_engine.preprocessing.spatial import extract_spatial_subset
        assembled = extract_spatial_subset(assembled, bbox=target_bbox)
    else:
        # Ensure canonical ascending spatial coordinate orientation
        if len(assembled["lat"]) > 1 and float(assembled["lat"].values[0]) > float(assembled["lat"].values[-1]):
            assembled = assembled.sortby("lat", ascending=True)
        if len(assembled["lon"]) > 1 and float(assembled["lon"].values[0]) > float(assembled["lon"].values[-1]):
            assembled = assembled.sortby("lon", ascending=True)

    # Detect duplicate calendar dates and verify exact requested daily date sequence
    times_series = pd.DatetimeIndex(pd.to_datetime(assembled.time.values)).normalize()
    if times_series.duplicated().any():
        dup_date = times_series[times_series.duplicated()][0].strftime("%Y-%m-%d")
        raise DatasetAssemblyError(f"Duplicate calendar date '{dup_date}' detected during dataset assembly.")

    # Validate coordinate conventions
    validate_coordinates(assembled)

    # Verify time dimension count and exact normalized date correspondence
    if len(assembled.time) != expected_days:
        raise DatasetAssemblyError(
            f"Concatenated time steps ({len(assembled.time)}) does not match expected ({expected_days})"
        )
    actual_dates = [t.strftime("%Y-%m-%d") for t in times_series]
    expected_dates = [ts.strftime("%Y-%m-%d") for ts in date_range]
    if actual_dates != expected_dates:
        actual_set = set(actual_dates)
        expected_set = set(expected_dates)
        missing = sorted(expected_set - actual_set)
        unexpected = sorted(actual_set - expected_set)
        raise DatasetAssemblyError(
            f"Assembled daily timestamps do not match requested range {start_date}..{end_date}: "
            f"missing={missing[:5]} ({len(missing)}), unexpected={unexpected[:5]} ({len(unexpected)})."
        )

    # Compute and apply scientific masks
    if apply_masks:
        try:
            geo_mask = create_geographic_ocean_mask(
                assembled,
                use_official_mask=use_official_mask,
            )
        except Exception as e:
            logger.warning(f"Could not load official mask ({e}); falling back to proxy mask.")
            geo_mask = create_geographic_ocean_mask(assembled, use_official_mask=False)

        valid_mask = create_valid_sst_mask(assembled)
        analysis_msk = create_analysis_mask(geo_mask, valid_mask)

        # Store masks in dataset
        assembled["geographic_ocean_mask"] = geo_mask
        assembled["valid_sst_mask"] = valid_mask
        assembled["analysis_mask"] = analysis_msk

        # Mask variables so land / missing cells are NaN
        # Notice we only mask observational variables (sst, anom, err, sstrad)
        vars_to_mask = [v for v in ["sst", "anom", "err", "sstrad"] if v in assembled.data_vars]
        for v in vars_to_mask:
            masked_var = apply_analysis_mask(assembled[v], analysis_msk, fill_value=np.nan)
            assembled[v] = masked_var

        # Verify no zero-filling has occurred
        if "sst" in assembled.data_vars:
            verify_no_zero_filling(assembled["sst"], geo_mask)

    # Apply temporal aggregation if requested
    if temporal_resolution.lower() != "daily":
        target_freq = temporal_resolution.lower()
        if target_freq not in ["weekly", "monthly", "1w", "1m", "w", "m", "ms", "w-mon"]:
            raise DatasetAssemblyError(f"Unsupported temporal resolution: {temporal_resolution}")

        # Drop time-dependent daily masks before aggregation to prevent averaging booleans into floats
        if "valid_sst_mask" in assembled:
            assembled = assembled.drop_vars(["valid_sst_mask", "analysis_mask"])

        assembled = aggregate_temporal_resolution(
            assembled,
            target_freq=target_freq,
            study_period=StudyPeriod(start_date=str(d_start), end_date=str(d_end)),
            min_valid_frac=_DEFAULT_MIN_VALID_FRAC,
        )

        # On the aggregated dataset, recompute time-dependent masks cleanly
        if apply_masks and "geographic_ocean_mask" in assembled:
            geo_mask = assembled["geographic_ocean_mask"]
            valid_mask_agg = create_valid_sst_mask(assembled)
            analysis_mask_agg = create_analysis_mask(geo_mask, valid_mask_agg)

            assembled["valid_sst_mask"] = valid_mask_agg
            assembled["analysis_mask"] = analysis_mask_agg

            # Ensure all variables adhere to the aggregated analysis mask
            vars_to_mask = [v for v in ["sst", "anom", "err", "sstrad"] if v in assembled.data_vars]
            for v in vars_to_mask:
                assembled[v] = apply_analysis_mask(assembled[v], analysis_mask_agg, fill_value=np.nan)

    # Attach assembly provenance metadata
    assembled.attrs["title"] = "OceanX V2 Regional Assembled Dataset"
    assembled.attrs["start_date"] = str(d_start)
    assembled.attrs["end_date"] = str(d_end)
    assembled.attrs["temporal_resolution"] = temporal_resolution
    assembled.attrs["assembly_timestamp"] = datetime.now(timezone.utc).isoformat()
    assembled.attrs["study_period_days"] = expected_days
    if temporal_resolution.lower() == "daily":
        assembled.attrs["n_expected_observations"] = expected_days
        assembled.attrs["n_available_observations"] = len(assembled.time)
        assembled.attrs["n_missing_observations"] = max(0, expected_days - len(assembled.time))
    else:
        assembled.attrs["n_expected_observations"] = len(assembled.time)
        assembled.attrs["n_available_observations"] = len(assembled.time)
        assembled.attrs["n_missing_observations"] = 0
    assembled.attrs["is_synthetic"] = 0
    assembled.attrs["data_source"] = "NOAA High-Resolution Daily OISST v2.1 AVHRR-only"
    source_subset_sha256 = _compute_source_cache_subset_sha256(
        ingestor,
        pd.DatetimeIndex(assembled.time.values),
    )
    if source_subset_sha256 is not None:
        assembled.attrs["source_cache_subset_sha256"] = source_subset_sha256

    return assembled
