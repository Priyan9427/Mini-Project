"""
Dataset Service for OceanX platform.

Provides authoritative metadata, coordinates, and observational coverage
accounting for the frozen NOAA OISST v2.1 Bay of Bengal study area derived
directly from the official NOAA land-sea mask and genuine satellite observations.
"""

from datetime import datetime
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import uuid
import netCDF4
import numpy as np
import pandas as pd
import xarray as xr
from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK

from oceanx.api.schemas import (
    CoverageTimePoint,
    DatasetCoverageResponse,
    DatasetInfoResponse,
    RepresentationInfo,
    RepresentationsListResponse,
)
from oceanx.oceanx_engine.config.settings import (
    BoundingBox,
    _REPO_ROOT,
    get_cache_dir,
    get_data_dir,
    get_mask_path,
    is_test_isolation_enforced,
    settings,
)
from oceanx.oceanx_engine.preprocessing.masks import load_official_noaa_land_sea_mask
from oceanx.oceanx_engine.representation.builder import FROZEN_REPRESENTATIONS
from oceanx.oceanx_engine.representation.dimensions import (
    DIMENSION_CAPABILITIES,
    DimensionExecutionCapability,
    RepresentationDimension,
    capability_report,
)
from oceanx.oceanx_engine.representation.spherical import compute_exact_grid_cell_areas

logger = logging.getLogger(__name__)

#: API presentation labels for the canonical execution-capability vocabulary.
#: Derived from ``DIMENSION_CAPABILITIES``; never hardcode a capability here.
_CAPABILITY_TO_API_STATUS: Dict[DimensionExecutionCapability, str] = {
    DimensionExecutionCapability.IMPLEMENTED_AND_EXECUTABLE: "SUPPORTED",
    DimensionExecutionCapability.PARTIALLY_IMPLEMENTED: "PARTIAL",
    DimensionExecutionCapability.SCHEMA_ONLY: "SCHEMA_ONLY",
    DimensionExecutionCapability.UNSUPPORTED: "UNSUPPORTED",
}

#: Honest per-dimension detail for canonical dimensions the legacy map omitted.
_ADDITIONAL_DIMENSION_DESCRIPTIONS: Dict[RepresentationDimension, Dict[str, str]] = {
    RepresentationDimension.SPATIAL_SUBDOMAIN: {
        "path_scope": "experiment_and_controlled_investigation",
        "notes": (
            "Explicit one-factor nested subdomain with a distinct representation ID; the "
            "evidence validator emits a restricted-support warning rather than a resolution change."
        ),
        "limitations": (
            "A nested subdomain estimates an area-weighted regional mean over restricted support. "
            "It is eligible for controlled-investigation comparison only with an explicit "
            "dimension_role='spatial_subdomain'; results are qualified as a different geographic "
            "estimand (geographic sensitivity), never same-estimand stability, and incompatible "
            "support is rejected."
        ),
    },
    RepresentationDimension.TEMPORAL_WINDOW: {
        "path_scope": "experiment_and_controlled_investigation",
        "notes": (
            "Seasonal and temporal-window subsets materialize through the registered "
            "ExperimentRunner and controlled investigations, with paired trend inference "
            "and stability classification."
        ),
        "limitations": (
            "Restricting the analysis window or season changes the calendar support and "
            "therefore the scientific estimand; comparisons are qualified as a restricted-"
            "period/season sensitivity, not an identical-support replicate. Windows and seasons "
            "run at daily cadence only and must keep more than one calendar month and at least "
            "365.25 days between the first and last kept day."
        ),
    },
    RepresentationDimension.DEPTH_REGIME: {
        "path_scope": "source_inspection_and_descriptive_slices",
        "notes": (
            "Genuine ARGO/RAMA ingestion, pressure-to-depth conversion, QC accounting, "
            "vertical binning, and descriptive depth slices execute via /api/v1/sources "
            "and the representation generators."
        ),
        "limitations": (
            "PARTIALLY_IMPLEMENTED: cross-depth statistical trend/stability/TOST inference "
            "is unsupported against the ~0.2 m surface-only NOAA OISST product, and OISST "
            "depth observations are never fabricated."
        ),
    },
    RepresentationDimension.SOURCE_COMPOSITION: {
        "path_scope": "validation_and_feasibility_assessment",
        "notes": (
            "Source compositions can be described, validated, and checked for compatibility "
            "via /api/v1/sources/composition/status and /composition/assess. Independence "
            "checks and data-sufficiency assessments are operational. No end-to-end comparison "
            "executes with the current archive: ARGO spans 30 days (need 365.25); "
            "OISST+ARGO are non-independent (OISST v2.1 bias correction uses ARGO data)."
        ),
        "limitations": (
            "PARTIALLY_IMPLEMENTED: independence checks and feasibility assessments run via "
            "multisource/composition_pipeline.py. No comparison executes end-to-end: current "
            "archive sources are all data-insufficient or non-independent. Cross-sensor "
            "statistical trend/stability/TOST inference remains unsupported until multi-year "
            "in-situ data is ingested."
        ),
    },
}

_COVERAGE_CACHE_SCHEMA_VERSION = "cov-cache-v1"
_COVERAGE_LOCKS_GUARD = threading.Lock()
_COVERAGE_LOCKS: Dict[str, threading.Lock] = {}


def _get_coverage_lock(lock_key: str) -> threading.Lock:
    with _COVERAGE_LOCKS_GUARD:
        lock = _COVERAGE_LOCKS.get(lock_key)
        if lock is None:
            lock = threading.Lock()
            _COVERAGE_LOCKS[lock_key] = lock
        return lock


def _canonical_json_sha256(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


class DatasetService:
    """Service providing dataset metadata, coordinates, and coverage accounting."""

    def __init__(self, data_dir: Optional[Path] = None):
        self._explicit_data_dir = data_dir is not None
        self.data_dir = Path(data_dir) if data_dir else get_data_dir()
        # Resolve the mask via the packaging-aware helper so installed wheels can
        # locate the bundled mask (share/oceanx/data/ancillary/...) and OCEANX_MASK_PATH
        # is honored, while an explicitly configured data_dir still takes precedence.
        self._mask_path = get_mask_path(data_dir=self.data_dir)
        self._mask: Optional[xr.DataArray] = None
        self._cell_areas: Optional[np.ndarray] = None
        self._eff_ocean_area: Optional[float] = None

    def _resolve_bbox(
        self,
        lat_min: Optional[float] = None,
        lat_max: Optional[float] = None,
        lon_min: Optional[float] = None,
        lon_max: Optional[float] = None,
    ) -> BoundingBox:
        """Resolve and validate requested spatial bounds (defaults to frozen Bay of Bengal domain)."""
        if lat_min is None and lat_max is None and lon_min is None and lon_max is None:
            return settings.bbox
        b_lat_min = float(settings.bbox.lat_min if lat_min is None else lat_min)
        b_lat_max = float(settings.bbox.lat_max if lat_max is None else lat_max)
        b_lon_min = float(settings.bbox.lon_min if lon_min is None else lon_min)
        b_lon_max = float(settings.bbox.lon_max if lon_max is None else lon_max)
        if b_lat_min >= b_lat_max or (b_lat_max - b_lat_min) < 0.25 - 1e-6:
            raise ValueError(f"Invalid latitude bounds [{b_lat_min}, {b_lat_max}]; must span at least 0.25°.")
        if b_lon_min >= b_lon_max or (b_lon_max - b_lon_min) < 0.25 - 1e-6:
            raise ValueError(f"Invalid longitude bounds [{b_lon_min}, {b_lon_max}]; must span at least 0.25°.")
        return BoundingBox(lat_min=b_lat_min, lat_max=b_lat_max, lon_min=b_lon_min, lon_max=b_lon_max)

    def _ensure_mask_and_areas(
        self,
        bbox: Optional[BoundingBox] = None,
    ) -> Tuple[xr.DataArray, np.ndarray, float]:
        """Load official NOAA land-sea mask and spherical cell areas for the requested domain."""
        target_bbox = bbox or settings.bbox
        is_default = (
            target_bbox.lat_min == settings.bbox.lat_min
            and target_bbox.lat_max == settings.bbox.lat_max
            and target_bbox.lon_min == settings.bbox.lon_min
            and target_bbox.lon_max == settings.bbox.lon_max
        )
        if is_default and self._mask is not None and self._cell_areas is not None and self._eff_ocean_area is not None:
            return self._mask, self._cell_areas, self._eff_ocean_area

        if not self._mask_path.exists():
            raise FileNotFoundError(f"Official NOAA land-sea mask not found at {self._mask_path}")
        mask = load_official_noaa_land_sea_mask(mask_path=self._mask_path, bbox=target_bbox)
        areas = compute_exact_grid_cell_areas(mask.lat.values, mask.lon.values)
        eff_area = float((areas * mask.values).sum())
        if is_default:
            self._mask = mask
            self._cell_areas = areas
            self._eff_ocean_area = eff_area
        return mask, areas, eff_area

    def _cache_dirs(self) -> List[Path]:
        if self._explicit_data_dir:
            return [self.data_dir / "cache", self.data_dir / "raw_sample"]
        return list(dict.fromkeys([get_cache_dir(), self.data_dir / "cache", self.data_dir / "raw_sample"]))

    def _load_manifest_checksums(self, cache_dirs: List[Path]) -> Tuple[bool, Dict[str, str]]:
        """Read SHA-256 digests from cache_manifest.json files when present."""
        manifest_found = False
        checksum_map: Dict[str, str] = {}
        for cdir in cache_dirs:
            mpath = cdir / "cache_manifest.json"
            if not mpath.exists():
                continue
            try:
                with open(mpath, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    manifest_found = True
                    for key, meta in raw.items():
                        if isinstance(meta, dict) and isinstance(meta.get("sha256"), str):
                            checksum_map[key] = meta["sha256"]
            except Exception as exc:
                logger.warning(f"Failed reading cache manifest {mpath}: {exc}")
        return manifest_found, checksum_map

    def get_dataset_info(
        self,
        lat_min: Optional[float] = None,
        lat_max: Optional[float] = None,
        lon_min: Optional[float] = None,
        lon_max: Optional[float] = None,
    ) -> DatasetInfoResponse:
        """Return authoritative metadata describing the NOAA OISST v2.1 study domain."""
        bbox = self._resolve_bbox(lat_min=lat_min, lat_max=lat_max, lon_min=lon_min, lon_max=lon_max)
        mask, _areas, eff_area = self._ensure_mask_and_areas(bbox=bbox)
        total_cells = int(mask.size)
        admitted_ocean = int(mask.sum().values)
        excluded_land = total_cells - admitted_ocean

        return DatasetInfoResponse(
            study_domain=f"Region ({bbox.lat_min}°N–{bbox.lat_max}°N, {bbox.lon_min}°E–{bbox.lon_max}°E)"
            if bbox != settings.bbox
            else "Bay of Bengal (5°N–15°N, 80°E–90°E)",
            bounding_box={
                "lat_min": float(bbox.lat_min),
                "lat_max": float(bbox.lat_max),
                "lon_min": float(bbox.lon_min),
                "lon_max": float(bbox.lon_max),
            },
            effective_ocean_area_km2=round(eff_area, 2),
            total_grid_cells=total_cells,
            admitted_ocean_cells=admitted_ocean,
            excluded_land_cells=excluded_land,
        )

    def _collect_coverage_fingerprint(
        self,
        cache_dirs: List[Path],
        manifest_checksums: Dict[str, str],
        bbox: BoundingBox,
        sp_start: str,
        sp_end: str,
    ) -> Tuple[List[Path], str, str, str, str]:
        """
        Build deterministic inventory and identity digests without opening NetCDF files.

        Guarantee distinction: cache hits verify manifest SHA-256 entries, land-sea mask
        SHA-256, file existence, byte sizes, nanosecond mtimes, and cache payload SHA-256;
        physical NetCDF files are NOT re-hashed on a warm cache hit.
        """
        found_files: List[Path] = []
        inventory_records: List[Dict[str, Any]] = []
        for dir_idx, cdir in enumerate(cache_dirs):
            if not cdir.exists():
                continue
            for f in sorted(cdir.glob("*.nc"), key=lambda x: x.name):
                if "lsmask" in f.name or ".tmp." in f.name or not f.is_file():
                    continue
                found_files.append(f)
                st = f.stat()
                inventory_records.append({
                    "dir_idx": dir_idx,
                    "filename": f.name,
                    "size_bytes": int(st.st_size),
                    "mtime_ns": int(st.st_mtime_ns),
                    "manifest_sha256": manifest_checksums.get(f.name),
                })

        mask_sha256 = _file_sha256(self._mask_path) if self._mask_path.exists() else ""
        manifest_digest = _canonical_json_sha256(
            {k: manifest_checksums[k] for k in sorted(manifest_checksums.keys())}
        )
        inventory_digest = _canonical_json_sha256(inventory_records)
        query_key = _canonical_json_sha256({
            "schema": _COVERAGE_CACHE_SCHEMA_VERSION,
            "dataset_name": settings.dataset_name,
            "dataset_version": settings.dataset_version,
            "product_type": settings.product_type,
            "start_date": sp_start,
            "end_date": sp_end,
            "bbox": {
                "lat_min": float(bbox.lat_min),
                "lat_max": float(bbox.lat_max),
                "lon_min": float(bbox.lon_min),
                "lon_max": float(bbox.lon_max),
            },
            "cache_dirs": [os.path.normcase(str(d.resolve())) for d in cache_dirs],
            "mask_path": os.path.normcase(str(self._mask_path.resolve())),
        })
        return found_files, query_key, inventory_digest, manifest_digest, mask_sha256

    def _coverage_cache_path(self, cache_dirs: List[Path], query_key: str) -> Path:
        base = cache_dirs[0] if cache_dirs else self.data_dir
        if is_test_isolation_enforced():
            try:
                norm_base = Path(os.path.normcase(str(base.resolve())))
                norm_prod_data = Path(os.path.normcase(str((_REPO_ROOT / "data").resolve())))
                if norm_base == norm_prod_data or norm_base.is_relative_to(norm_prod_data):
                    iso_dir = Path(tempfile.gettempdir()) / f"oceanx_pytest_cov_cache_{os.getpid()}"
                    return iso_dir / f"coverage_{query_key}.json"
            except Exception:
                pass
        cache_dir = base / ".coverage_cache"
        return cache_dir / f"coverage_{query_key}.json"

    @staticmethod
    def _slice_coverage_response(resp: DatasetCoverageResponse, n_points: Optional[int]) -> DatasetCoverageResponse:
        pts = resp.coverage_timeseries
        if n_points is not None and n_points > 0 and len(pts) > n_points:
            indices = np.linspace(0, len(pts) - 1, n_points, dtype=int)
            sliced = [pts[i] for i in indices]
            return resp.model_copy(update={"coverage_timeseries": sliced})
        return resp

    def _try_load_coverage_cache(
        self,
        cache_path: Path,
        query_key: str,
        inventory_digest: str,
        manifest_digest: str,
        mask_sha256: str,
        expected_file_count: int,
    ) -> Optional[DatasetCoverageResponse]:
        if not cache_path.exists() or not cache_path.is_file():
            return None
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                envelope = json.load(f)
            if not isinstance(envelope, dict):
                return None
            if envelope.get("schema_version") != _COVERAGE_CACHE_SCHEMA_VERSION:
                return None
            if envelope.get("dataset_name") != settings.dataset_name or envelope.get("dataset_version") != settings.dataset_version:
                return None
            if envelope.get("query_key") != query_key:
                return None
            if envelope.get("inventory_digest") != inventory_digest:
                return None
            if envelope.get("manifest_digest") != manifest_digest:
                return None
            if envelope.get("mask_sha256") != mask_sha256:
                return None
            if envelope.get("expected_file_count") != expected_file_count:
                return None
            summary = envelope.get("summary")
            if not isinstance(summary, dict):
                return None
            expected_payload_sha = envelope.get("payload_sha256")
            if not isinstance(expected_payload_sha, str) or expected_payload_sha != _canonical_json_sha256(summary):
                return None
            return DatasetCoverageResponse.model_validate(summary)
        except Exception as exc:
            logger.warning(f"Rejecting invalid/corrupt coverage cache '{cache_path}': {exc}")
            return None

    def _write_coverage_cache_atomic(
        self,
        cache_path: Path,
        query_key: str,
        inventory_digest: str,
        manifest_digest: str,
        mask_sha256: str,
        expected_file_count: int,
        full_response: DatasetCoverageResponse,
    ) -> None:
        summary_dict = full_response.model_dump()
        envelope = {
            "schema_version": _COVERAGE_CACHE_SCHEMA_VERSION,
            "dataset_name": settings.dataset_name,
            "dataset_version": settings.dataset_version,
            "product_type": settings.product_type,
            "query_key": query_key,
            "inventory_digest": inventory_digest,
            "manifest_digest": manifest_digest,
            "mask_sha256": mask_sha256,
            "expected_file_count": expected_file_count,
            "checksum_guarantee": "manifest_digest_and_file_stat_metadata (no_live_nc_rehash_on_cache_hit)",
            "payload_sha256": _canonical_json_sha256(summary_dict),
            "summary": summary_dict,
        }
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = cache_path.with_name(
            f"{cache_path.stem}.tmp.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex[:8]}.json"
        )
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(envelope, f, separators=(",", ":"), ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            for attempt in range(5):
                try:
                    os.replace(tmp_path, cache_path)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.02 * (attempt + 1))
            # Enforce bounded disk footprint for public coverage cache summaries
            try:
                entries = sorted(
                    cache_path.parent.glob("coverage_*.json"),
                    key=lambda p: p.stat().st_mtime_ns,
                )
                excess = len(entries) - 32
                for old_p in entries[: max(0, excess)]:
                    if old_p != cache_path:
                        old_p.unlink(missing_ok=True)
            except Exception:
                pass
        except Exception as exc:
            logger.warning(f"Failed writing coverage summary cache '{cache_path}': {exc}")
            try:
                tmp_path.unlink(missing_ok=True)
            except Exception:
                pass

    def get_dataset_coverage(
        self,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        n_points: Optional[int] = None,
        lat_min: Optional[float] = None,
        lat_max: Optional[float] = None,
        lon_min: Optional[float] = None,
        lon_max: Optional[float] = None,
    ) -> DatasetCoverageResponse:
        """
        Return authoritative observational coverage, distinguishing spatial ocean support
        from study-period temporal completeness across cached NOAA observations.

        Uses a deterministic atomic summary cache keyed by dataset identity, query bounds,
        land-sea mask SHA-256, manifest checksum digest, and file inventory stat metadata
        (file existence, byte size, nanosecond mtime). On any cache miss, stale inventory,
        or corruption/tampering, falls back transparently to live NetCDF validation.
        """
        bbox = self._resolve_bbox(lat_min=lat_min, lat_max=lat_max, lon_min=lon_min, lon_max=lon_max)
        mask, areas, eff_area = self._ensure_mask_and_areas(bbox=bbox)
        total_ocean_cells = int(mask.sum().values)
        if total_ocean_cells == 0:
            raise ValueError(f"Selected domain {bbox} contains zero ocean grid cells.")

        sp_start = start_date or settings.study_period.start_date
        sp_end = end_date or settings.study_period.end_date

        try:
            d_start = datetime.strptime(sp_start, "%Y-%m-%d").date()
            d_end = datetime.strptime(sp_end, "%Y-%m-%d").date()
        except ValueError as e:
            raise ValueError(f"Invalid date format ({sp_start} to {sp_end}): {e}") from e
        if d_start > d_end:
            raise ValueError(f"start_date ({sp_start}) cannot be after end_date ({sp_end}).")

        expected_dates = [ts.strftime("%Y-%m-%d") for ts in pd.date_range(d_start, d_end, freq="D")]
        total_expected_days = len(expected_dates)

        cache_dirs = self._cache_dirs()
        manifest_present, manifest_checksums = self._load_manifest_checksums(cache_dirs)
        found_files, query_key, inventory_digest, manifest_digest, mask_sha256 = self._collect_coverage_fingerprint(
            cache_dirs=cache_dirs,
            manifest_checksums=manifest_checksums,
            bbox=bbox,
            sp_start=sp_start,
            sp_end=sp_end,
        )
        cache_path = self._coverage_cache_path(cache_dirs, query_key)
        cache_lock = _get_coverage_lock(os.path.normcase(str(cache_path.resolve())))

        with cache_lock:
            cached = self._try_load_coverage_cache(
                cache_path=cache_path,
                query_key=query_key,
                inventory_digest=inventory_digest,
                manifest_digest=manifest_digest,
                mask_sha256=mask_sha256,
                expected_file_count=len(found_files),
            )
            if cached is not None:
                return self._slice_coverage_response(cached, n_points)

            full_resp = self._compute_live_dataset_coverage(
                bbox=bbox,
                mask=mask,
                areas=areas,
                eff_area=eff_area,
                total_ocean_cells=total_ocean_cells,
                sp_start=sp_start,
                sp_end=sp_end,
                expected_dates=expected_dates,
                total_expected_days=total_expected_days,
                found_files=found_files,
                manifest_present=manifest_present,
                manifest_checksums=manifest_checksums,
            )
            self._write_coverage_cache_atomic(
                cache_path=cache_path,
                query_key=query_key,
                inventory_digest=inventory_digest,
                manifest_digest=manifest_digest,
                mask_sha256=mask_sha256,
                expected_file_count=len(found_files),
                full_response=full_resp,
            )
            return self._slice_coverage_response(full_resp, n_points)

    def _compute_live_dataset_coverage(
        self,
        bbox: BoundingBox,
        mask: xr.DataArray,
        areas: np.ndarray,
        eff_area: float,
        total_ocean_cells: int,
        sp_start: str,
        sp_end: str,
        expected_dates: List[str],
        total_expected_days: int,
        found_files: List[Path],
        manifest_present: bool,
        manifest_checksums: Dict[str, str],
    ) -> DatasetCoverageResponse:
        """Execute authoritative NetCDF-by-NetCDF coverage inspection."""

        seen_dates: Dict[str, CoverageTimePoint] = {}
        duplicate_files: List[str] = []
        duplicate_dates: List[str] = []
        invalid_files: List[str] = []
        out_of_period_files: List[str] = []

        expected_dates_set = set(expected_dates)
        bob_pattern = re.compile(r"^oisst_bob_(\d{4})(\d{2})(\d{2})\.nc$")

        target_lats = mask.lat.values
        target_lons = mask.lon.values

        for p in found_files:
            try:
                if p.stat().st_size == 0:
                    invalid_files.append(f"{p.name}: Empty file (0 bytes)")
                    continue

                m = bob_pattern.match(p.name)
                file_date: Optional[str] = None
                if m:
                    file_date = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
                    if expected_dates_set and file_date not in expected_dates_set:
                        out_of_period_files.append(p.name)
                        continue

                with NETCDF_IO_LOCK, netCDF4.Dataset(p, "r") as nc:
                    if "sst" not in nc.variables:
                        invalid_files.append(f"{p.name}: Missing required variable 'sst'")
                        continue
                    if "time" not in nc.variables:
                        invalid_files.append(f"{p.name}: Missing required coordinate 'time'")
                        continue
                    if "lat" not in nc.variables or "lon" not in nc.variables:
                        invalid_files.append(f"{p.name}: Missing required coordinates 'lat' or 'lon'")
                        continue

                    time_var = nc.variables["time"]
                    times = time_var[:]
                    if len(times) == 0:
                        invalid_files.append(f"{p.name}: Time coordinate is empty")
                        continue
                    if len(times) > 1:
                        invalid_files.append(f"{p.name}: Multiple timestamps ({len(times)}) in daily observation file")
                        continue
                    if np.ma.is_masked(times[0]) or pd.isna(times[0]):
                        invalid_files.append(f"{p.name}: Invalid NaT timestamp in time coordinate")
                        continue

                    time_units = getattr(time_var, "units", "")
                    if time_units:
                        try:
                            dt_val = netCDF4.num2date(times[0], time_units)
                            if hasattr(dt_val, "strftime"):
                                date_str = dt_val.strftime("%Y-%m-%d")
                            else:
                                date_str = f"{dt_val.year:04d}-{dt_val.month:02d}-{dt_val.day:02d}"
                        except Exception:
                            date_str = pd.Timestamp(times[0]).strftime("%Y-%m-%d")
                    else:
                        date_str = pd.Timestamp(times[0]).strftime("%Y-%m-%d")

                    raw_sst = nc.variables["sst"][:]
                    sst_vals = np.squeeze(raw_sst)
                    if np.ma.isMaskedArray(sst_vals):
                        sst_vals = sst_vals.filled(np.nan)

                    lats = np.asarray(nc.variables["lat"][:], dtype=float)
                    lons = np.asarray(nc.variables["lon"][:], dtype=float)

                    # Validate default Bay of Bengal geometry strictly; allow slicing when custom subdomain requested
                    is_default_bbox = (
                        bbox.lat_min == settings.bbox.lat_min
                        and bbox.lat_max == settings.bbox.lat_max
                        and bbox.lon_min == settings.bbox.lon_min
                        and bbox.lon_max == settings.bbox.lon_max
                    )
                    if is_default_bbox:
                        if sst_vals.shape != mask.shape:
                            invalid_files.append(f"{p.name}: Spatial shape {sst_vals.shape} != {mask.shape}")
                            continue
                        if not (np.allclose(lats, target_lats, atol=0.05) and np.allclose(lons, target_lons, atol=0.05)):
                            invalid_files.append(
                                f"{p.name}: Spatial coordinates do not match Bay of Bengal domain bounds"
                            )
                            continue
                        sub_sst = sst_vals
                    elif sst_vals.shape == mask.shape and np.allclose(lats, target_lats, atol=0.05) and np.allclose(lons, target_lons, atol=0.05):
                        sub_sst = sst_vals
                    else:
                        lat_idx = np.where((lats >= target_lats.min() - 0.05) & (lats <= target_lats.max() + 0.05))[0]
                        lon_idx = np.where((lons >= target_lons.min() - 0.05) & (lons <= target_lons.max() + 0.05))[0]
                        if (
                            len(lat_idx) != len(target_lats)
                            or len(lon_idx) != len(target_lons)
                            or not np.allclose(np.sort(lats[lat_idx]), target_lats, atol=0.05)
                            or not np.allclose(np.sort(lons[lon_idx]), target_lons, atol=0.05)
                        ):
                            invalid_files.append(
                                f"{p.name}: Spatial shape {sst_vals.shape} != {mask.shape} or out of domain bounds"
                            )
                            continue
                        sub_sst = sst_vals[np.ix_(lat_idx, lon_idx)]

                    if file_date is not None and date_str != file_date:
                        invalid_files.append(
                            f"{p.name}: Internal date '{date_str}' does not match filename date '{file_date}'"
                        )
                        continue

                    if date_str not in expected_dates_set:
                        out_of_period_files.append(p.name)
                        continue

                    if date_str in seen_dates:
                        duplicate_files.append(p.name)
                        if date_str not in duplicate_dates:
                            duplicate_dates.append(date_str)
                        continue

                    valid_mask = np.isfinite(sub_sst) & mask.values
                    n_valid = int(valid_mask.sum())
                    if n_valid == 0:
                        invalid_files.append(f"{p.name}: Zero valid ocean SST pixels (all missing/NaN)")
                        continue

                    valid_area = float((areas * valid_mask).sum())
                    pct = float((n_valid / total_ocean_cells) * 100.0)

                    seen_dates[date_str] = CoverageTimePoint(
                        date=date_str,
                        valid_ocean_area_km2=round(valid_area, 1),
                        coverage_percentage=round(pct, 2),
                        n_valid_cells=n_valid,
                        source_file=p.name,
                        sha256_checksum=manifest_checksums.get(p.name),
                    )
            except Exception as e:
                logger.warning(f"Error reading coverage point from {p}: {e}")
                invalid_files.append(f"{p.name}: {str(e)}")

        study_period_points = sorted(seen_dates.values(), key=lambda x: x.date)

        unique_available_valid_dates = len(study_period_points)
        missing_dates = [d for d in expected_dates if d not in seen_dates]
        missing_date_count = len(missing_dates)

        temporal_coverage_pct = (
            round((unique_available_valid_dates / total_expected_days) * 100.0, 2)
            if total_expected_days > 0
            else 0.0
        )
        mean_spatial_coverage_pct = (
            round(float(np.mean([p.coverage_percentage for p in study_period_points])), 2)
            if study_period_points
            else 0.0
        )
        is_complete = (unique_available_valid_dates == total_expected_days) and total_expected_days > 0

        sample_checksums: Dict[str, str] = {}
        for pt in (study_period_points[:3] + study_period_points[-2:]):
            if pt.source_file and pt.sha256_checksum:
                sample_checksums[pt.source_file] = pt.sha256_checksum

        return DatasetCoverageResponse(
            study_period_start=sp_start,
            study_period_end=sp_end,
            total_expected_days=total_expected_days,
            unique_available_valid_dates=unique_available_valid_dates,
            missing_date_count=missing_date_count,
            missing_dates=missing_dates,
            invalid_file_count=len(invalid_files),
            invalid_files=invalid_files,
            duplicate_file_count=len(duplicate_files),
            duplicate_dates=duplicate_dates,
            out_of_period_file_count=len(out_of_period_files),
            out_of_period_files=out_of_period_files,
            temporal_coverage_pct=temporal_coverage_pct,
            mean_spatial_coverage_pct=mean_spatial_coverage_pct,
            is_complete_archive=is_complete,
            effective_ocean_area_km2=round(eff_area, 2),
            total_ocean_cells=total_ocean_cells,
            coverage_timeseries=study_period_points,
            cache_manifest_present=manifest_present,
            manifest_checksum_count=sum(1 for pt in study_period_points if pt.sha256_checksum),
            sample_checksums=sample_checksums,
            overall_mean_coverage_pct=mean_spatial_coverage_pct,
            sample_timesteps=unique_available_valid_dates,
        )

    def get_representations(self, include_sampling_presets: bool = False) -> RepresentationsListResponse:
        """Return specifications for supported oceanographic representations."""
        reps: List[RepresentationInfo] = []
        dim_map = {
            "REP_0": "baseline",
            "REP_1": "temporal_resolution",
            "REP_2": "temporal_resolution",
            "REP_3": "spatial_resolution",
            "REP_4": "spatial_resolution",
        }
        notes_map = {
            "REP_0": "Mandatory 0.25 deg daily NOAA OISST v2.1 baseline.",
            "REP_1": "ISO Monday-Sunday weekly aggregation preserving strict calendar-day denominator.",
            "REP_2": "Calendar monthly aggregation preserving strict calendar-day denominator.",
            "REP_3": "Exact spherical quadrangle area-weighted 0.50 deg spatial coarsening (2x2).",
            "REP_4": "Exact spherical quadrangle area-weighted 1.00 deg spatial coarsening (4x4); requires domain cells divisible by 4.",
        }
        for rep_id, cfg in FROZEN_REPRESENTATIONS.items():
            reps.append(
                RepresentationInfo(
                    id=cfg.id,
                    name=cfg.name,
                    temporal_resolution=cfg.temporal_resolution,  # type: ignore[arg-type]
                    spatial_resolution=cfg.spatial_resolution,
                    description=cfg.description,
                    min_valid_fraction=cfg.min_valid_fraction,
                    is_baseline=(cfg.id == "REP_0"),
                    status="SUPPORTED",
                    dimension=dim_map[rep_id],  # type: ignore[arg-type]
                    sampling_density=1.0,
                    sampling_strategy=None,
                    capability_notes=notes_map.get(rep_id),
                )
            )
        if include_sampling_presets:
            for density, pct_label in ((0.75, "75%"), (0.50, "50%"), (0.25, "25%")):
                reps.append(
                    RepresentationInfo(
                        id=f"REP_SAMP_{pct_label.rstrip('%')}",
                        name=f"Subsampled Daily 0.25° ({pct_label})",
                        temporal_resolution="daily",
                        spatial_resolution=0.25,
                        description=(
                            f"Deterministic seeded subsampling retaining {pct_label} of valid baseline observations "
                            f"without interpolation or zero-filling."
                        ),
                        min_valid_fraction=0.50,
                        is_baseline=False,
                        status="SUPPORTED",
                        dimension="sampling_density",
                        sampling_density=density,
                        sampling_strategy="stratified_observation",
                        capability_notes="Supports stratified_observation, spatial_pixel, and temporal_random strategies with explicit seed.",
                    )
                )
        return RepresentationsListResponse(representations=reps)

    def get_representation_capabilities(self) -> Dict[str, Any]:
        """Return explicit support status across all canonical representation dimensions.

        ``canonical_dimensions`` is serialized verbatim from
        ``representation.dimensions.capability_report()``, the engine's single
        source of truth. The ``dimensions`` block keeps the legacy keys clients
        already read and annotates each canonical dimension with the same
        execution capability, so the two can never disagree.
        """
        canonical = capability_report()
        dimensions: Dict[str, Dict[str, Any]] = {
            "temporal_resolution": {
                "status": "SUPPORTED",
                "baseline": "daily",
                "alternatives": ["weekly", "monthly"],
                "notes": "Selectable weekly (W-MON) and monthly (MS) temporal aggregations with contributing observation counts.",
            },
            "spatial_resolution": {
                "status": "SUPPORTED",
                "baseline": 0.25,
                "alternatives": [0.50, 1.00],
                "notes": "Exact spherical quadrangle area-weighted coarsening (0.50 deg requires 0.25 deg cells % 2 == 0; 1.00 deg requires % 4 == 0).",
            },
            "sampling_density": {
                "status": "SUPPORTED",
                "baseline": 1.0,
                "presets": [0.75, 0.50, 0.25],
                "strategies": ["stratified_observation", "spatial_pixel", "temporal_random"],
                "notes": "Deterministic seeded non-imputing observation retention; same-cadence PMBB on common daily support, Method B strictly disallowed.",
            },
            "multi_sensor_satellite": {"status": "UNSUPPORTED", "notes": "Out of scope for NOAA OISST AVHRR-only dataset."},
            "in_situ_argo": {
                "status": "UNSUPPORTED",
                "notes": "Cross-sensor statistical TOST equivalence inference UNSUPPORTED; genuine ARGO ingestion, descriptive depth slices, and compatibility reports active via /api/v1/sources (canonical depth_regime is PARTIALLY_IMPLEMENTED; source_composition is PARTIALLY_IMPLEMENTED with independence checks and feasibility assessments).",
            },
            "depth_representation": {
                "status": "UNSUPPORTED",
                "notes": "Cross-depth statistical TOST equivalence inference UNSUPPORTED against ~0.2m NOAA SST; genuine vertical binning, descriptive depth slices, and pressure-to-depth conversion active via /api/v1/sources.",
            },
        }
        for dimension, capability in DIMENSION_CAPABILITIES.items():
            entry = dimensions.get(dimension.value)
            if entry is None:
                entry = {
                    "status": _CAPABILITY_TO_API_STATUS[capability],
                    **_ADDITIONAL_DIMENSION_DESCRIPTIONS[dimension],
                }
                dimensions[dimension.value] = entry
            entry["execution_capability"] = capability.value

        return {
            "baseline": {"temporal_resolution": "daily", "spatial_resolution": 0.25, "sampling_density": 1.0, "status": "SUPPORTED"},
            "canonical_dimensions": canonical,
            "dimensions": dimensions,
            "multisource_capabilities": {
                "argo_ingestion": "SUPPORTED",
                "rama_boboa_ingestion": "SUPPORTED",
                "depth_binning_and_filtering": "SUPPORTED",
                "compatibility_assessment": "SUPPORTED",
                "cross_sensor_tost_inference": "UNSUPPORTED",
            },
        }

    def get_spatial_grid_sample(
        self,
        lat_min: Optional[float] = None,
        lat_max: Optional[float] = None,
        lon_min: Optional[float] = None,
        lon_max: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Return sample spatial coordinates and real NOAA landsea mask grid for frontend rendering.
        Never fabricates synthetic SST fields when local NetCDF cache observations are unavailable.
        """
        bbox = self._resolve_bbox(lat_min=lat_min, lat_max=lat_max, lon_min=lon_min, lon_max=lon_max)
        mask, _areas, _eff_area = self._ensure_mask_and_areas(bbox=bbox)
        lats = mask.lat.values.astype(float).tolist()
        lons = mask.lon.values.astype(float).tolist()
        ocean_mask = mask.values.astype(int)

        cache_dirs = self._cache_dirs()
        _manifest_present, manifest_checksums = self._load_manifest_checksums(cache_dirs)

        sample_file: Optional[Path] = None
        for cdir in cache_dirs:
            cand = cdir / "oisst_bob_20210101.nc"
            if cand.exists() and cand.stat().st_size > 0:
                sample_file = cand
                break
        if sample_file is None:
            for cdir in cache_dirs:
                if cdir.exists():
                    cands = [f for f in sorted(cdir.glob("oisst_bob_*.nc")) if f.stat().st_size > 0]
                    if cands:
                        sample_file = cands[0]
                        break

        sample_sst_arr: Optional[np.ndarray] = None
        sample_date: Optional[str] = None
        sample_sha256: Optional[str] = None
        unavailable_reason: Optional[str] = None

        if sample_file is not None and sample_file.exists():
            try:
                with NETCDF_IO_LOCK, xr.open_dataset(sample_file, engine="netcdf4") as ds:
                    if "time" in ds.coords and len(ds.time) > 0:
                        sample_date = pd.Timestamp(ds.time.values[0]).strftime("%Y-%m-%d")
                    sub = ds.sel(
                        lat=slice(mask.lat.values.min() - 0.01, mask.lat.values.max() + 0.01),
                        lon=slice(mask.lon.values.min() - 0.01, mask.lon.values.max() + 0.01),
                    )
                    sst = np.squeeze(sub["sst"].values)
                    if sst.shape == ocean_mask.shape:
                        sample_sst_arr = sst.copy().astype(float)
                        sample_sst_arr[ocean_mask == 0] = np.nan
                        sample_sha256 = manifest_checksums.get(sample_file.name)
                        if sample_sha256 is None:
                            h = hashlib.sha256()
                            with open(sample_file, "rb") as fb:
                                while chunk := fb.read(65536):
                                    h.update(chunk)
                            sample_sha256 = h.hexdigest()
                    else:
                        unavailable_reason = (
                            f"Cached observation '{sample_file.name}' does not match requested domain shape "
                            f"({sst.shape} vs {ocean_mask.shape})."
                        )
            except Exception as e:
                logger.warning(f"Could not load sample SST from {sample_file}: {e}")
                unavailable_reason = f"Failed reading cached NetCDF '{sample_file.name}': {e}"
        else:
            unavailable_reason = "No local cached NOAA OISST observation file is available for SST preview."

        return {
            "lats": lats,
            "lons": lons,
            "ocean_mask": ocean_mask.tolist(),
            "sst_available": sample_sst_arr is not None,
            "sample_sst": (
                np.where(np.isnan(sample_sst_arr), None, np.round(sample_sst_arr, 2)).tolist()
                if sample_sst_arr is not None
                else None
            ),
            "sample_file": sample_file.name if sample_sst_arr is not None and sample_file is not None else None,
            "sample_date": sample_date if sample_sst_arr is not None else None,
            "sample_sha256": sample_sha256 if sample_sst_arr is not None else None,
            "sst_unavailable_reason": unavailable_reason,
            "lat_bounds": [float(bbox.lat_min), float(bbox.lat_max)],
            "lon_bounds": [float(bbox.lon_min), float(bbox.lon_max)],
        }
