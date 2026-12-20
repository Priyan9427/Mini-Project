"""
Official NOAA OISST v2.1 data ingestion, retrieval, and subsetting pipeline.
Connects to official NOAA NCEI endpoints, handles streaming downloads,
maintains deterministic atomic caching, and performs strict validation.
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import xarray as xr

from oceanx.oceanx_engine.config.settings import BoundingBox, OceanXSettings, StudyPeriod, get_cache_dir, settings
from oceanx.oceanx_engine.ingestion.cache import CacheCorruptionError, NetCDFCache
from oceanx.oceanx_engine.ingestion.validation import (
    CoordinateError,
    VariableError,
    ValidationError,
    validate_coordinates,
    validate_variables,
    validate_spatial_subset,
    validate_temporal_subset,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

# Measured file-size estimates for storage planning
_OISST_GLOBAL_FILE_SIZE_MB: float = 1.69   # ~1.69 MB per full global daily NetCDF file
_OISST_BOB_SUBSET_SIZE_KB: float = 60.0    # ~60 KB per Bay of Bengal (40×40) subset
# Default number of days in the 5-year study period (2021-01-01 to 2025-12-31)
_DEFAULT_STUDY_DAYS: int = 1826
# Streaming download chunk size (64 KiB balances memory use and system-call overhead)
_HTTP_STREAM_CHUNK_BYTES: int = 65536


class OISSTDownloadError(Exception):
    """Raised when downloading an OISST NetCDF file from NOAA fails."""
    pass


class OISSTIngestor:
    """
    Ingestor for NOAA OISST v2.1 (AVHRR-only) Daily NetCDF data.
    """

    def __init__(
        self,
        config: Optional[OceanXSettings] = None,
        cache: Optional[NetCDFCache] = None,
    ):
        self.config = config or settings
        if cache is not None:
            self.cache = cache
        else:
            cache_dir = self.config.cache_dir if config is not None else get_cache_dir()
            self.cache = NetCDFCache(cache_dir)
        self._session = self._create_http_session()

    def _create_http_session(self) -> requests.Session:
        """Create a robust requests Session with automatic retries and custom User-Agent."""
        session = requests.Session()
        retries = Retry(
            total=self.config.max_retries,
            backoff_factor=self.config.retry_backoff_factor,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET"],
        )
        adapter = HTTPAdapter(max_retries=retries)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        session.headers.update({"User-Agent": self.config.user_agent})
        return session

    def build_noaa_url(self, date: Union[str, pd.Timestamp, datetime]) -> str:
        """
        Build the official NOAA NCEI HTTPS URL for a given calendar date.
        
        Format:
        https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/YYYYMM/oisst-avhrr-v02r01.YYYYMMDD.nc
        """
        dt = pd.to_datetime(date)
        year_month = dt.strftime("%Y%m")
        date_str = dt.strftime("%Y%m%d")
        filename = f"oisst-avhrr-v02r01.{date_str}.nc"
        return f"{self.config.base_url}/{year_month}/{filename}"

    def get_cache_key(self, date: Union[str, pd.Timestamp, datetime], subset_bob: bool = True) -> str:
        """Generate deterministic cache key for daily NetCDF files."""
        dt = pd.to_datetime(date)
        date_str = dt.strftime("%Y%m%d")
        prefix = "oisst_bob" if subset_bob else "oisst_raw"
        return f"{prefix}_{date_str}.nc"

    def estimate_storage_requirements(self, num_days: int = _DEFAULT_STUDY_DAYS) -> Dict[str, Any]:
        """
        Calculate estimated download and disk footprint for the given number of days.
        Default is 1,826 days (5-year study period 2021-2025).
        """
        raw_mb_per_day = _OISST_GLOBAL_FILE_SIZE_MB
        bob_kb_per_day = _OISST_BOB_SUBSET_SIZE_KB

        total_raw_mb = num_days * raw_mb_per_day
        total_bob_mb = (num_days * bob_kb_per_day) / 1024.0

        return {
            "num_days": num_days,
            "raw_global_per_day_mb": raw_mb_per_day,
            "bob_subset_per_day_kb": bob_kb_per_day,
            "total_raw_global_gb": round(total_raw_mb / 1024.0, 2),
            "total_bob_subset_mb": round(total_bob_mb, 2),
            "recommended_strategy": "Extract and retain Bay of Bengal subsets (~110 MB total for 5 years) to minimize local disk usage.",
        }

    def fetch_day(
        self,
        date: Union[str, pd.Timestamp, datetime],
        extract_bob: bool = True,
        use_cache: bool = True,
        retain_raw: bool = False,
        allow_download: Optional[bool] = None,
    ) -> xr.Dataset:
        """
        Fetch a single daily OISST NetCDF file.
        
        1. Checks cache for existing verified Bay of Bengal subset (if extract_bob).
        2. If miss, checks cache for raw global file or downloads it from NOAA NCEI.
        3. Validates NetCDF coordinates, variables, units, and physical ranges.
        4. Extracts Bay of Bengal bounding box (5°N–15°N, 80°E–90°E).
        5. Atomically caches the extracted subset.
        6. Returns the validated xarray.Dataset.
        """
        dt = pd.to_datetime(date)
        bob_key = self.get_cache_key(dt, subset_bob=True)
        raw_key = self.get_cache_key(dt, subset_bob=False)

        can_download = (
            allow_download
            if allow_download is not None
            else getattr(self.config, "allow_remote_downloads", True)
        )

        # 1. Check subset cache hit with checksum and metadata validation
        if extract_bob and use_cache and self.cache.has_valid(bob_key, verify_checksum=True):
            if self.cache.validate_cached_subset_config(bob_key, self.config.bbox, self.config.expected_spatial_res):
                logger.info(f"Cache hit for verified Bay of Bengal subset: {bob_key}")
                ds_cached = self.cache.open_dataset(bob_key, verify_checksum=True)
                validate_coordinates(ds_cached)
                validate_variables(ds_cached)
                return ds_cached

        # 2. Check or obtain raw global file
        raw_ds = None
        if use_cache and self.cache.has_valid(raw_key, verify_checksum=True):
            logger.info(f"Cache hit for raw global file: {raw_key}")
            raw_ds = self.cache.open_dataset(raw_key, verify_checksum=True)
        else:
            if not can_download:
                raise FileNotFoundError(
                    f"Observation for date {dt.strftime('%Y-%m-%d')} not available in local cache and remote download is disabled."
                )

            url = self.build_noaa_url(dt)
            logger.info(f"Downloading OISST daily file from NOAA: {url}")
            try:
                response = self._session.get(url, stream=True, timeout=self.config.request_timeout)
                if response.status_code != 200:
                    raise OISSTDownloadError(
                        f"Failed to download {url}: HTTP {response.status_code} ({response.reason})"
                    )

                # Stream directly into cache with atomic replacement
                self.cache.atomic_save_stream(
                    key=raw_key,
                    stream_generator=response.iter_content(chunk_size=_HTTP_STREAM_CHUNK_BYTES),
                    source_url=url,
                    extra_metadata={"date": dt.strftime("%Y-%m-%d"), "product": self.config.dataset_name},
                )
                raw_ds = self.cache.open_dataset(raw_key, verify_checksum=True)

            except Exception as e:
                logger.error(f"Download failed for date {dt.strftime('%Y-%m-%d')}: {e}")
                raise OISSTDownloadError(f"Error retrieving OISST data from {url}: {e}") from e

        # 3. Validate raw dataset
        validate_coordinates(raw_ds)
        validate_variables(raw_ds)

        if not extract_bob:
            return raw_ds

        # Extract original encoding from raw dataset to preserve CF conventions
        encoding = {}
        for var_name in ("sst", "anom", "err", "ice"):
            if var_name in raw_ds.data_vars:
                enc = raw_ds[var_name].encoding
                encoding[var_name] = {
                    "dtype": enc.get("dtype", "int16"),
                    "scale_factor": enc.get("scale_factor", 0.01),
                    "add_offset": enc.get("add_offset", 0.0),
                    "_FillValue": enc.get("_FillValue", -999),
                    "zlib": True,
                }

        # 4. Extract Bay of Bengal subset and load into memory before closing raw handle
        from oceanx.oceanx_engine.preprocessing.spatial import extract_spatial_subset
        bob_ds = extract_spatial_subset(raw_ds, bbox=self.config.bbox).load()
        raw_ds.close()

        # 5. Atomically cache subset with preserved NOAA encoding
        if use_cache:
            self.cache.atomic_save_dataset(
                key=bob_key,
                ds=bob_ds,
                source_url=self.build_noaa_url(dt),
                extra_metadata={
                    "date": dt.strftime("%Y-%m-%d"),
                    "bbox": self.config.bbox.model_dump(),
                    "spatial_res": self.config.expected_spatial_res,
                },
                encoding=encoding,
            )

        # Clean up large raw file if requested to conserve storage
        if not retain_raw and self.cache.has_valid(raw_key, verify_checksum=False):
            self.cache.remove(raw_key)

        return bob_ds

    def fetch_date_range(
        self,
        start_date: Union[str, pd.Timestamp, datetime],
        end_date: Union[str, pd.Timestamp, datetime],
        extract_bob: bool = True,
        use_cache: bool = True,
        check_cadence: bool = True,
    ) -> xr.Dataset:
        """
        Fetch a sequence of daily observations and concatenate along time dimension.
        Preserves coordinates, attributes, and missing values.
        Enforces strict daily cadence and study period boundaries.
        """
        dates = pd.date_range(start=start_date, end=end_date, freq="D")
        if len(dates) == 0:
            raise ValidationError(f"Invalid date range: start {start_date} is after end {end_date}")

        logger.info(f"Fetching {len(dates)} daily datasets from {dates[0].strftime('%Y-%m-%d')} to {dates[-1].strftime('%Y-%m-%d')}")
        daily_datasets: List[xr.Dataset] = []

        for dt in dates:
            ds_day = self.fetch_day(dt, extract_bob=extract_bob, use_cache=use_cache)
            daily_datasets.append(ds_day)

        # Concatenate along time dimension
        combined = xr.concat(daily_datasets, dim="time")

        # Validate time continuity, cadence, and variables
        validate_coordinates(combined)
        validate_variables(combined)
        validate_temporal_subset(combined, self.config.study_period, check_cadence=check_cadence)

        return combined

    def fetch_official_land_sea_mask(self, use_cache: bool = True) -> xr.Dataset:
        """
        Fetch and cache the official NOAA OISST v2.1 high-resolution land-sea mask
        from the NOAA Physical Sciences Laboratory (PSL) THREDDS repository.

        Source: https://psl.noaa.gov/thredds/fileServer/Datasets/noaa.oisst.v2.highres/lsmask.oisst.nc
        Grid: 1440 lon x 720 lat at 0.25° resolution.
        Variable: 'lsmask' (1.0 = ocean, 0.0 = land).
        """
        mask_key = "lsmask_oisst.nc"
        if use_cache and self.cache.has_valid(mask_key, verify_checksum=True):
            logger.info(f"Cache hit for official NOAA land-sea mask: {mask_key}")
            return self.cache.open_dataset(mask_key, verify_checksum=True)

        url = "https://psl.noaa.gov/thredds/fileServer/Datasets/noaa.oisst.v2.highres/lsmask.oisst.nc"
        logger.info(f"Downloading official NOAA OISST land-sea mask from {url}")
        try:
            response = self._session.get(url, stream=True, timeout=self.config.request_timeout)
            if response.status_code != 200:
                raise OISSTDownloadError(
                    f"Failed to download NOAA land-sea mask from {url}: HTTP {response.status_code} ({response.reason})"
                )
            self.cache.atomic_save_stream(
                key=mask_key,
                stream_generator=response.iter_content(chunk_size=_HTTP_STREAM_CHUNK_BYTES),
                source_url=url,
                extra_metadata={"product": "NOAA OISST v2.1 Land-Sea Mask"},
            )
            return self.cache.open_dataset(mask_key, verify_checksum=True)
        except Exception as e:
            logger.error(f"Error fetching NOAA land-sea mask: {e}")
            raise OISSTDownloadError(f"Error retrieving NOAA land-sea mask from {url}: {e}") from e

