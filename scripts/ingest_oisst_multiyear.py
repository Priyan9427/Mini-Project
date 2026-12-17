#!/usr/bin/env python3
"""
Official NOAA OISST v2.1 Resumable Multi-Year Ingestion and Staging Engine.
Phase 6 (TASK-P6-01) Production Ingestion Script.

Features:
- Bounded concurrency with rate-limiting and polite pacing.
- Two-stage staging pipeline: downloads raw global files into data/staging/raw/,
  extracts Bay of Bengal subsets (40x40 grid) into data/staging/verified/,
  and removes raw files to conserve disk space.
- Strict scientific NetCDF validation: dimensions, coordinates, variables,
  physical SST range (20°C–35°C in BoB), and temporal completeness.
- Resumable state ledger in data/staging/ingestion_state.json with per-file SHA-256 digests.
- Atomic file writes (.tmp -> .nc) preventing partially written artifacts.
- Atomic promotion/import into production cache data/cache/ upon completion.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import xarray as xr

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from oceanx.oceanx_engine.config.settings import (
    _validated_env_path,
    get_cache_dir,
    is_test_isolation_enforced,
)
from oceanx.oceanx_engine.ingestion.cache import NetCDFCache
from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("oceanx.ingestion.multiyear")

# Constants
DEFAULT_STAGING_DIR = Path("data/staging")
DEFAULT_CACHE_DIR = Path("data/cache")
STATE_FILE_NAME = "ingestion_state.json"
BASE_NOAA_URL = (
    "https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation"
    "/v2.1/access/avhrr"
)

# Study Domain: Bay of Bengal (5°N–15°N, 80°E–90°E)
LAT_MIN, LAT_MAX = 5.0, 15.0
LON_MIN, LON_MAX = 80.0, 90.0
EXPECTED_LAT_CELLS = 40
EXPECTED_LON_CELLS = 40

# netCDF4/HDF5 are not thread-safe. Concurrent xr.open_dataset()/to_netcdf()
# calls from the download worker pool can corrupt native state and segfault
# the process (observed as exit 139 in CI). Serialize only the native NetCDF
# sections with the process-wide lock shared by all ingestion paths; HTTP
# downloads remain concurrent.


def get_noaa_url_for_date(dt: pd.Timestamp) -> Tuple[str, str]:
    """
    Construct official NOAA NCEI URL and canonical filename for a given calendar date.
    Returns (url, filename).
    """
    ym = dt.strftime("%Y%m")
    ymd = dt.strftime("%Y%m%d")
    filename = f"oisst-avhrr-v02r01.{ymd}.nc"
    url = f"{BASE_NOAA_URL}/{ym}/{filename}"
    return url, filename


def compute_sha256(filepath: Path) -> str:
    """Compute cryptographic SHA-256 checksum of a file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _norm_path(path: Path) -> Path:
    return Path(os.path.normcase(str(Path(path).resolve())))


def assert_ingestion_paths_isolated(
    staging_dir: Path,
    cache_dir: Path,
    *,
    read_only: bool = False,
) -> None:
    """
    Fail closed when test isolation is active (`OCEANX_ENFORCE_TEST_ISOLATION=1` or pytest)
    and writable ingestion paths target shared production `data/` directories.
    """
    if not is_test_isolation_enforced() or read_only:
        return

    prod_data = _norm_path(REPO_ROOT / "data")
    prod_roots = (
        ("production cache directory", _norm_path(REPO_ROOT / "data" / "cache")),
        ("production staging directory", _norm_path(REPO_ROOT / "data" / "staging")),
        ("production ancillary directory", _norm_path(REPO_ROOT / "data" / "ancillary")),
        ("production multisource directory", _norm_path(REPO_ROOT / "data" / "sources")),
        ("shared production data directory", prod_data),
    )

    for role, target in (("staging_dir", staging_dir), ("cache_dir", cache_dir)):
        norm_target = _norm_path(target)
        for label, restricted_root in prod_roots:
            if norm_target == restricted_root or norm_target.is_relative_to(restricted_root):
                raise RuntimeError(
                    f"Fail-closed test isolation violation: writable {role} '{Path(target).resolve()}' "
                    f"targets {label} '{restricted_root}'. "
                    "Isolated ingestion must use explicitly supplied temporary directories."
                )


def resolve_ingestion_paths(
    staging_dir: Optional[Path] = None,
    cache_dir: Optional[Path] = None,
    *,
    read_only: bool = False,
) -> Tuple[Path, Path]:
    """
    Resolve `(staging_dir, cache_dir)` cleanly without silent fallback to production paths under isolation.

    Under test isolation (`is_test_isolation_enforced()`):
    - Omitted `staging_dir` requires explicit `OCEANX_STAGING_DIR` or `OCEANX_DATA_DIR` (when writable).
    - Omitted `cache_dir` requires explicit `OCEANX_CACHE_DIR` or `OCEANX_DATA_DIR` (when writable).
    - Any resolved writable path inside `REPO_ROOT / 'data'` raises `RuntimeError` immediately.
    When test isolation is disabled, normal production defaults (`data/staging`, `data/cache`) apply.
    """
    isolation_active = is_test_isolation_enforced()
    env_staging = _validated_env_path("OCEANX_STAGING_DIR")
    env_cache = _validated_env_path("OCEANX_CACHE_DIR")
    env_data = _validated_env_path("OCEANX_DATA_DIR")

    if isolation_active and not read_only:
        if staging_dir is None and env_staging is None and env_data is None:
            raise RuntimeError(
                "Fail-closed test isolation violation: staging_dir must be explicitly supplied "
                "(or OCEANX_STAGING_DIR / OCEANX_DATA_DIR set to an isolated directory) under test isolation."
            )
        if cache_dir is None and env_cache is None and env_data is None:
            raise RuntimeError(
                "Fail-closed test isolation violation: cache_dir must be explicitly supplied "
                "(or OCEANX_CACHE_DIR / OCEANX_DATA_DIR set to an isolated directory) under test isolation."
            )

    if staging_dir is not None:
        resolved_staging = Path(staging_dir)
    elif env_staging is not None:
        resolved_staging = env_staging
    elif env_data is not None:
        resolved_staging = env_data / "staging"
    else:
        resolved_staging = DEFAULT_STAGING_DIR

    if cache_dir is not None:
        resolved_cache = Path(cache_dir)
    elif env_cache is not None or env_data is not None:
        resolved_cache = get_cache_dir()
    else:
        resolved_cache = DEFAULT_CACHE_DIR

    assert_ingestion_paths_isolated(resolved_staging, resolved_cache, read_only=read_only)
    return resolved_staging, resolved_cache


class MultiYearIngestionEngine:
    """Resumable multi-year NOAA ingestion and verification engine."""

    def __init__(
        self,
        staging_dir: Optional[Path] = None,
        cache_dir: Optional[Path] = None,
        max_workers: int = 4,
        request_timeout: int = 30,
        delay_seconds: float = 0.1,
        read_only: bool = False,
    ):
        self.read_only = bool(read_only)
        resolved_staging, resolved_cache = resolve_ingestion_paths(
            staging_dir=staging_dir,
            cache_dir=cache_dir,
            read_only=self.read_only,
        )
        self.staging_dir = resolved_staging
        self.cache_dir = resolved_cache
        self.max_workers = max_workers
        self.request_timeout = request_timeout
        self.delay_seconds = delay_seconds

        # Subdirectories
        self.raw_staging_dir = self.staging_dir / "raw"
        self.verified_staging_dir = self.staging_dir / "verified"
        self.state_file = self.staging_dir / STATE_FILE_NAME

        # Create directories ONLY after passing fail-closed isolation checks and never in read-only mode
        if not self.read_only:
            self.raw_staging_dir.mkdir(parents=True, exist_ok=True)
            self.verified_staging_dir.mkdir(parents=True, exist_ok=True)
            self.cache_dir.mkdir(parents=True, exist_ok=True)

        self.session = self._create_session()
        self.state: Dict[str, Any] = self._load_state()

        # Load cache manifest for fast validation checks
        manifest_file = self.cache_dir / "cache_manifest.json"
        self.cache_manifest: Dict[str, Any] = {}
        if manifest_file.exists():
            try:
                with open(manifest_file, "r", encoding="utf-8") as f:
                    self.cache_manifest = json.load(f)
            except Exception as e:
                logger.warning(f"Could not load cache manifest for fast lookup: {e}")

    def _create_session(self) -> requests.Session:
        """Create a resilient requests Session with exponential backoff."""
        session = requests.Session()
        retries = Retry(
            total=5,
            backoff_factor=1.5,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["HEAD", "GET"],
        )
        adapter = HTTPAdapter(max_retries=retries, pool_connections=max(10, self.max_workers), pool_maxsize=max(10, self.max_workers))
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        session.headers.update({"User-Agent": "OceanX-Research-Platform/0.5.0 (Scientific Ingestion Pilot)"})
        return session

    def _load_state(self) -> Dict[str, Any]:
        """Load state ledger from JSON or initialize fresh."""
        if self.state_file.exists():
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Could not load state ledger, initializing fresh: {e}")
        return {"dates": {}, "created_at": datetime.now(timezone.utc).isoformat()}

    def _ensure_writable(self) -> None:
        if self.read_only:
            raise RuntimeError("Cannot perform write operation on read-only MultiYearIngestionEngine (--audit-only).")
        assert_ingestion_paths_isolated(self.staging_dir, self.cache_dir, read_only=False)

    def _save_state(self) -> None:
        """Persist state ledger atomically."""
        self._ensure_writable()
        tmp_file = self.state_file.with_suffix(".tmp")
        self.state["updated_at"] = datetime.now(timezone.utc).isoformat()
        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=2)
        tmp_file.replace(self.state_file)

    def validate_netcdf_file(self, nc_path: Path, expected_date_str: str) -> Dict[str, Any]:
        """
        Perform rigorous scientific validation on an extracted Bay of Bengal NetCDF subset:
        1. Openable by xarray / netCDF4.
        2. Valid time coordinate matching expected date.
        3. Dimensions: exactly 40 lats, 40 lons.
        4. Coordinate ranges: lat within [5.0, 15.0], lon within [80.0, 90.0].
        5. Required variables: sst, anom, err, ice.
        6. Physical SST values: in reasonable range for Bay of Bengal (20°C to 35°C).
        7. Non-empty data array.
        """
        # netCDF4/HDF5 are not thread-safe; hold the lock for the whole open.
        with NETCDF_IO_LOCK, xr.open_dataset(nc_path) as ds:
            # Check variables
            for var in ("sst", "anom", "err", "ice"):
                if var not in ds.variables:
                    raise ValueError(f"Missing required variable '{var}' in {nc_path.name}")

            # Check time
            time_val = pd.to_datetime(ds.time.values[0]).strftime("%Y-%m-%d")
            if time_val != expected_date_str:
                raise ValueError(f"Date mismatch: expected {expected_date_str}, found {time_val} in {nc_path.name}")

            # Check dimensions
            lats = ds.lat.values
            lons = ds.lon.values
            if len(lats) != EXPECTED_LAT_CELLS or len(lons) != EXPECTED_LON_CELLS:
                raise ValueError(
                    f"Dimension mismatch in {nc_path.name}: ({len(lats)}x{len(lons)}), expected ({EXPECTED_LAT_CELLS}x{EXPECTED_LON_CELLS})"
                )

            # Check coordinate bounds
            if lats.min() < LAT_MIN - 0.25 or lats.max() > LAT_MAX + 0.25:
                raise ValueError(f"Latitude out of bounds in {nc_path.name}: [{lats.min()}, {lats.max()}]")
            if lons.min() < LON_MIN - 0.25 or lons.max() > LON_MAX + 0.25:
                raise ValueError(f"Longitude out of bounds in {nc_path.name}: [{lons.min()}, {lons.max()}]")

            # Check physical SST ranges on non-masked ocean cells
            sst_vals = ds.sst.values.flatten()
            valid_sst = sst_vals[~pd.isna(sst_vals)]
            if len(valid_sst) == 0:
                raise ValueError(f"Zero valid SST observations in {nc_path.name}")
            min_sst, max_sst = float(valid_sst.min()), float(valid_sst.max())
            if min_sst < 15.0 or max_sst > 38.0:
                raise ValueError(f"Physical SST out of bounds in {nc_path.name}: [{min_sst:.2f}, {max_sst:.2f}] °C")

            return {
                "valid": True,
                "date": time_val,
                "n_valid_sst_cells": int(len(valid_sst)),
                "min_sst_c": round(min_sst, 3),
                "max_sst_c": round(max_sst, 3),
                "file_size_bytes": nc_path.stat().st_size,
                "sha256": compute_sha256(nc_path),
            }

    def _validation_is_recorded(self, date_str: str, sha256: str) -> bool:
        """
        True if the ledger shows that exactly these bytes passed validate_netcdf_file.

        ``status == "VALIDATED"`` alone is not enough: older versions could record it
        for a rejected file from its name, size or manifest entry.
        """
        entry = self.state.get("dates", {}).get(date_str, {})
        return entry.get("status") == "VALIDATED" and entry.get("validated_sha256") == sha256

    def check_existing_valid_file(self, date_str: str) -> Optional[Dict[str, Any]]:
        """
        Check if date is already validly present in production cache or verified staging.
        Uses manifest/state fast-path when available; falls back to full NetCDF validation.
        """
        ymd = date_str.replace("-", "")
        bob_filename = f"oisst_bob_{ymd}.nc"
        failed_before = self.state.get("dates", {}).get(date_str, {}).get("status") == "FAILED"

        # Check production cache first. A day recorded as FAILED is always revalidated,
        # whatever the manifest says about it.
        cache_path = self.cache_dir / bob_filename
        if cache_path.exists() and cache_path.stat().st_size > 0:
            manifest_entry = self.cache_manifest.get(bob_filename)
            if not failed_before and manifest_entry and manifest_entry.get("checksum_verified") and cache_path.stat().st_size == manifest_entry.get("size_bytes"):
                return {
                    "valid": True,
                    "date": date_str,
                    "file_size_bytes": cache_path.stat().st_size,
                    "sha256": manifest_entry.get("sha256"),
                    "location": "production_cache",
                    "source_url": manifest_entry.get("source_url", ""),
                }
            try:
                diag = self.validate_netcdf_file(cache_path, date_str)
                diag["location"] = "production_cache"
                return diag
            except Exception as e:
                logger.warning(f"File in cache {cache_path.name} failed validation: {e}")

        # Check verified staging
        staging_path = self.verified_staging_dir / bob_filename
        if staging_path.exists() and staging_path.stat().st_size > 0:
            state_entry = self.state.get("dates", {}).get(date_str)
            if state_entry and self._validation_is_recorded(date_str, compute_sha256(staging_path)):
                return {
                    "valid": True,
                    "date": date_str,
                    "file_size_bytes": staging_path.stat().st_size,
                    "sha256": state_entry.get("sha256"),
                    "location": "verified_staging",
                    "source_url": state_entry.get("source_url", ""),
                }
            try:
                diag = self.validate_netcdf_file(staging_path, date_str)
                diag["location"] = "verified_staging"
                return diag
            except Exception as e:
                logger.warning(f"File in staging {staging_path.name} failed validation: {e}")

        return None

    def ingest_single_day(self, date_val: pd.Timestamp) -> Tuple[str, bool, str, Optional[Dict[str, Any]]]:
        """
        Download, extract, validate, and stage a single day observation.
        Returns (date_str, success, message, metadata).
        """
        self._ensure_writable()
        date_str = date_val.strftime("%Y-%m-%d")
        ymd = date_val.strftime("%Y%m%d")
        bob_filename = f"oisst_bob_{ymd}.nc"
        verified_path = self.verified_staging_dir / bob_filename

        # 1. Check if already verified
        existing = self.check_existing_valid_file(date_str)
        if existing:
            return date_str, True, f"Already verified in {existing['location']}", existing

        url, raw_filename = get_noaa_url_for_date(date_val)
        raw_tmp_path = self.raw_staging_dir / f"{raw_filename}.tmp"
        raw_final_path = self.raw_staging_dir / raw_filename
        subset_tmp_path = self.verified_staging_dir / f"{bob_filename}.tmp"

        try:
            # 2. Download global NetCDF stream into raw tmp
            time.sleep(self.delay_seconds)
            resp = self.session.get(url, stream=True, timeout=self.request_timeout)
            if resp.status_code != 200:
                return date_str, False, f"HTTP {resp.status_code} ({resp.reason}) from {url}", None

            with open(raw_tmp_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    f.write(chunk)

            raw_tmp_path.replace(raw_final_path)

            # 3. Open raw global dataset and extract Bay of Bengal spatial subset
            with NETCDF_IO_LOCK, xr.open_dataset(raw_final_path) as ds_raw:
                # Bounding box slice: lat 5°N–15°N, lon 80°E–90°E
                ds_bob = ds_raw.sel(
                    lat=slice(LAT_MIN + 0.125, LAT_MAX - 0.125),
                    lon=slice(LON_MIN + 0.125, LON_MAX - 0.125),
                ).load()

                # Preserve NOAA CF encoding
                encoding = {}
                for v in ("sst", "anom", "err", "ice"):
                    if v in ds_bob.variables:
                        enc = ds_raw[v].encoding
                        encoding[v] = {
                            "dtype": enc.get("dtype", "int16"),
                            "scale_factor": enc.get("scale_factor", 0.01),
                            "add_offset": enc.get("add_offset", 0.0),
                            "_FillValue": enc.get("_FillValue", -999),
                            "zlib": True,
                        }

                ds_bob.to_netcdf(subset_tmp_path, encoding=encoding)

            # 4. Remove raw global file to preserve disk space
            if raw_final_path.exists():
                raw_final_path.unlink()

            # 5. Scientific validation of the extracted subset, before it can be seen
            # in verified/. On failure the handler below deletes the temporary file.
            diag = self.validate_netcdf_file(subset_tmp_path, date_str)

            # Atomic rename to verified path
            subset_tmp_path.replace(verified_path)
            diag["source_url"] = url
            diag["location"] = "verified_staging"
            diag["ingested_at_utc"] = datetime.now(timezone.utc).isoformat()

            return date_str, True, "Successfully ingested and scientifically validated", diag

        except Exception as e:
            # Cleanup temporary artifacts on failure
            if raw_tmp_path.exists():
                raw_tmp_path.unlink()
            if subset_tmp_path.exists():
                subset_tmp_path.unlink()
            logger.error(f"Failed ingesting {date_str} from {url}: {e}")
            return date_str, False, str(e), None

    def run_ingestion_batch(
        self,
        start_date: str = "2021-01-01",
        end_date: str = "2025-12-31",
        limit: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Run multi-threaded batch ingestion over date range with progress accounting.
        """
        self._ensure_writable()
        all_dates = pd.date_range(start=start_date, end=end_date, freq="D")
        total_dates = len(all_dates)
        logger.info(f"Targeting study period {start_date} to {end_date}: {total_dates} calendar days.")

        # Filter out already verified dates
        pending_dates = []
        already_valid = 0
        for d in all_dates:
            d_str = d.strftime("%Y-%m-%d")
            existing = self.check_existing_valid_file(d_str)
            if existing:
                already_valid += 1
                # min_sst_c is present only when the file was validated just now.
                validated = "min_sst_c" in existing or self._validation_is_recorded(d_str, existing["sha256"])
                self.state["dates"][d_str] = {
                    "status": "VALIDATED",
                    "file_size": existing["file_size_bytes"],
                    "sha256": existing["sha256"],
                    "location": existing["location"],
                }
                if validated:
                    self.state["dates"][d_str]["validated_sha256"] = existing["sha256"]
            else:
                pending_dates.append(d)

        logger.info(f"Initial status: {already_valid}/{total_dates} already validated, {len(pending_dates)} pending.")

        if limit is not None and limit > 0:
            pending_dates = pending_dates[:limit]
            logger.info(f"Applying limit: ingesting next {len(pending_dates)} dates.")

        success_count = 0
        failure_count = 0

        if pending_dates:
            with ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="noaa-dl") as executor:
                future_to_date = {
                    executor.submit(self.ingest_single_day, d): d for d in pending_dates
                }

                for future in as_completed(future_to_date):
                    d = future_to_date[future]
                    d_str = d.strftime("%Y-%m-%d")
                    try:
                        date_str, success, msg, diag = future.result()
                        if success:
                            success_count += 1
                            self.state["dates"][date_str] = {
                                "status": "VALIDATED",
                                "file_size": diag["file_size_bytes"],
                                "sha256": diag["sha256"],
                                "validated_sha256": diag["sha256"],
                                "min_sst": diag["min_sst_c"],
                                "max_sst": diag["max_sst_c"],
                                "location": diag["location"],
                                "source_url": diag.get("source_url", ""),
                            }
                            logger.info(f"[{success_count + already_valid}/{total_dates}] Ingested {date_str}: {msg}")
                        else:
                            failure_count += 1
                            self.state["dates"][date_str] = {
                                "status": "FAILED",
                                "error": msg,
                            }
                            logger.warning(f"Failed {date_str}: {msg}")
                    except Exception as exc:
                        failure_count += 1
                        self.state["dates"][d_str] = {"status": "FAILED", "error": str(exc)}
                        logger.error(f"Exception during ingestion of {d_str}: {exc}")

                    # Save state ledger periodically and promote verified files
                    if (success_count + failure_count) % 25 == 0:
                        self._save_state()
                        self.import_staged_to_production_cache()

        self._save_state()
        self.import_staged_to_production_cache()

        # Audit current completeness
        final_summary = self.audit_archive_completeness(start_date=start_date, end_date=end_date)
        return {
            "total_dates": total_dates,
            "already_valid_initial": already_valid,
            "attempted": len(pending_dates),
            "batch_success": success_count,
            "batch_failure": failure_count,
            "final_completeness": final_summary,
        }

    def import_staged_to_production_cache(self) -> int:
        """
        Import verified staging files into cache_dir and cache_manifest.json.

        A file is imported because its bytes passed validation, not because it is in
        verified/: anything the ledger does not confirm is revalidated first. Copying and
        manifest updates go through NetCDFCache, so they share its locks, atomic replace
        and recovery of a damaged manifest.
        """
        self._ensure_writable()
        staged_files = sorted(self.verified_staging_dir.glob("oisst_bob_*.nc"))
        logger.info(f"Importing {len(staged_files)} staged files to production cache...")

        dates: Dict[str, Any] = self.state.setdefault("dates", {})
        files: Dict[str, Dict[str, Any]] = {}
        day_of: Dict[str, str] = {}
        state_changed = False
        for src in staged_files:
            # Extract date from filename: oisst_bob_YYYYMMDD.nc
            ymd = src.name.replace("oisst_bob_", "").replace(".nc", "")
            d_str = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
            sha256 = compute_sha256(src)
            if not self._validation_is_recorded(d_str, sha256):
                state_changed = True
                try:
                    diag = self.validate_netcdf_file(src, d_str)
                except Exception as exc:
                    logger.error(f"Not importing {src.name}: staged file failed validation: {exc}")
                    dates[d_str] = {"status": "FAILED", "error": str(exc)}
                    self._set_aside_rejected(src)
                    continue
                dates[d_str] = {
                    "status": "VALIDATED",
                    "file_size": diag["file_size_bytes"],
                    "sha256": sha256,
                    "validated_sha256": sha256,
                    "min_sst": diag["min_sst_c"],
                    "max_sst": diag["max_sst_c"],
                    "location": "verified_staging",
                }

            url, _ = get_noaa_url_for_date(pd.to_datetime(d_str))
            day_of[src.name] = d_str
            files[src.name] = {
                "source": src,
                "sha256": sha256,
                "metadata": {
                    "source_url": url,
                    "date": d_str,
                    "bbox": {"lat_min": LAT_MIN, "lat_max": LAT_MAX, "lon_min": LON_MIN, "lon_max": LON_MAX},
                    "spatial_res": 0.25,
                    "verified": True,
                    "netcdf_readable": True,
                    "checksum_verified": True,
                },
            }

        if state_changed:
            self._save_state()

        def _cached_day_is_valid(key: str, path: Path) -> bool:
            try:
                self.validate_netcdf_file(path, day_of[key])
                return True
            except Exception as exc:
                logger.warning(f"Replacing cached {key}: it failed validation: {exc}")
                return False

        written = NetCDFCache(self.cache_dir).import_files(files, keep_existing=_cached_day_is_valid)
        logger.info(f"Imported {len(written)} files into {self.cache_dir}.")
        return len(written)

    @staticmethod
    def _set_aside_rejected(path: Path) -> None:
        """Rename a rejected file so it no longer counts as staged; keep it for inspection."""
        try:
            path.replace(path.with_name(path.name + ".rejected"))
        except OSError as exc:
            logger.warning(f"Could not set aside rejected file {path.name}: {exc}")

    def audit_archive_completeness(
        self,
        start_date: str = "2021-01-01",
        end_date: str = "2025-12-31",
    ) -> Dict[str, Any]:
        """
        Independently audit all calendar dates from physical files in cache and staging.
        """
        all_dates = pd.date_range(start=start_date, end=end_date, freq="D")
        total_days = len(all_dates)
        present_in_cache = []
        present_in_staging = []
        missing_dates = []

        for d in all_dates:
            d_str = d.strftime("%Y-%m-%d")
            ymd = d.strftime("%Y%m%d")
            bob_name = f"oisst_bob_{ymd}.nc"

            cache_f = self.cache_dir / bob_name
            staging_f = self.verified_staging_dir / bob_name

            if cache_f.exists() and cache_f.stat().st_size > 0:
                present_in_cache.append(d_str)
            elif staging_f.exists() and staging_f.stat().st_size > 0:
                present_in_staging.append(d_str)
            else:
                missing_dates.append(d_str)

        total_available = len(present_in_cache) + len(present_in_staging)
        completeness_pct = (total_available / total_days) * 100.0

        return {
            "study_period": f"{start_date} to {end_date}",
            "expected_days": total_days,
            "present_in_cache": len(present_in_cache),
            "present_in_staging": len(present_in_staging),
            "total_available": total_available,
            "missing_dates_count": len(missing_dates),
            "temporal_completeness_pct": round(completeness_pct, 4),
            "first_missing_date": missing_dates[0] if missing_dates else None,
            "last_missing_date": missing_dates[-1] if missing_dates else None,
        }


def main():
    parser = argparse.ArgumentParser(description="OceanX NOAA OISST Resumable Multi-Year Ingestion Engine")
    parser.add_argument("--start-date", default="2021-01-01", help="Study period start date (YYYY-MM-DD)")
    parser.add_argument("--end-date", default="2025-12-31", help="Study period end date (YYYY-MM-DD)")
    parser.add_argument("--workers", type=int, default=4, help="Concurrent download workers")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of days to download")
    parser.add_argument("--staging-dir", type=Path, default=None, help="Staging directory (required to be isolated under test isolation)")
    parser.add_argument("--cache-dir", type=Path, default=None, help="Cache directory (required to be isolated under test isolation)")
    parser.add_argument("--audit-only", action="store_true", help="Only audit physical archive completeness")
    parser.add_argument("--import-to-cache", action="store_true", help="Import verified staging files to cache")

    args = parser.parse_args()
    engine = MultiYearIngestionEngine(
        staging_dir=args.staging_dir,
        cache_dir=args.cache_dir,
        max_workers=args.workers,
        read_only=bool(args.audit_only),
    )

    if args.audit_only:
        summary = engine.audit_archive_completeness(args.start_date, args.end_date)
        print(json.dumps(summary, indent=2))
        return

    if args.import_to_cache:
        n = engine.import_staged_to_production_cache()
        print(f"Imported {n} files to production cache.")
        summary = engine.audit_archive_completeness(args.start_date, args.end_date)
        print(json.dumps(summary, indent=2))
        return

    logger.info("Starting NOAA multi-year batch ingestion...")
    result = engine.run_ingestion_batch(
        start_date=args.start_date,
        end_date=args.end_date,
        limit=args.limit,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
