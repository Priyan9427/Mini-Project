"""
RAMA Moored Buoy & PMEL OceanSITES Adapter.

Ingests genuine fixed-mooring temperature time series and vertical thermistor profiles from:
1. Official PMEL OceanSITES RAMA Hourly Temperature (`rama_hourly_temp` at `data.pmel.noaa.gov`)
   supporting depth-resolved fixed moorings (e.g., 1 m to 500 m) and Tropical Indian Ocean arrays.
2. Official PMEL Bay of Bengal BOBOA Mooring (`pmel_co2_moorings_ee12_e5fb_4537` at 15°N, 90°E)
   providing in-situ Bay of Bengal surface SST / SSS observations.
3. Official PMEL/GTMBA NetCDF files (local or configurable ERDDAP `.ncCF` using
   `T_20`/`QT_5020` subsurface temperature or `T_25`/`QT_5025` SST).

Scientific & Domain Transparency:
- Preserves exact fixed Eulerian mooring coordinates (`site_code`/`station_id`),
  WMO platform codes, sensor depths (`depth_m`), OceanSITES QC flags (`1`, `2`), and missing gaps.
- Explicitly flags when RAMA moorings sit outside a requested Bay of Bengal domain
  (`5°–15°N, 80°–90°E`) without fabricating or relocating station positions.
"""

from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple
from urllib.parse import quote
import numpy as np
import xarray as xr

from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK
from oceanx.oceanx_engine.ingestion.multisource_cache import (
    MultisourceCache,
    compute_sha256_file,
    sanitize_cache_key,
    validate_local_source_path,
)
from oceanx.oceanx_engine.ingestion.qc import QCState, classify_qc_flag, is_acceptable
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthRange,
    ObservationGeometry,
    PointProfileObservation,
    QCAccounting,
    SourceDatasetRecord,
    SourceProfileSummary,
    SourceProvenanceRecord,
    SourceStationSummary,
    SourceSystem,
    SourceVariableSpec,
    SpatialExtentSummary,
    TemporalExtentSummary,
)

PMEL_RAMA_HOURLY_TEMP_BASE = "https://data.pmel.noaa.gov/pmel/erddap/tabledap/rama_hourly_temp.ncCF"
PMEL_BOBOA_MOORING_BASE = "https://data.pmel.noaa.gov/pmel/erddap/tabledap/pmel_co2_moorings_ee12_e5fb_4537.ncCF"
_ACCEPTED_QC_DEFAULT = {"1", "2"}

# PMEL GTMBA quality codes (QT_5020 / QT_5025), used only for PMEL daily files. They are
# NOT Reference Table 2: 3 means "Adjusted Data" here but "probably bad" there. Published at
# https://www.pmel.noaa.gov/gtmba/data-quality-control/ :
#   1 highest quality, 2 default quality, 3 adjusted data, 4 lower quality (could not be
#   confidently adjusted), 5 sensor or tube failed.
# The ERDDAP pmelTaoDyT metadata adds 0 = missing data and -9 = contact PMEL, and
# recommends 1-3 for "probably valid data".
PMEL_GTMBA_QUALITY_CODES: Dict[str, QCState] = {
    "1": QCState.ACCEPTED_DOCUMENTED,
    "2": QCState.ACCEPTED_DOCUMENTED,
    "3": QCState.ACCEPTED_DOCUMENTED,
    "4": QCState.REJECTED_DOCUMENTED,
    "5": QCState.REJECTED_DOCUMENTED,
    "0": QCState.QC_UNAVAILABLE,
    "-9": QCState.QC_UNKNOWN,
}
_PMEL_ACCEPTED_QC = {k for k, v in PMEL_GTMBA_QUALITY_CODES.items() if v is QCState.ACCEPTED_DOCUMENTED}
_TEMP_MIN_C, _TEMP_MAX_C = -2.5, 40.0


def _decode_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (bytes, bytearray, np.bytes_)):
        return bytes(val).decode("utf-8", errors="ignore").strip()
    if isinstance(val, np.ndarray) and val.ndim == 0:
        return _decode_str(val.item())
    s = str(val).strip()
    return "" if s in {"nan", "NaN", "None"} else s


def _norm_qc(val: Any) -> str:
    s = _decode_str(val)
    if not s:
        return "9"
    if s.endswith(".0"):
        s = s[:-2]
    return s[0]


def _norm_pmel_qc(val: Any) -> str:
    """PMEL quality code as text; a missing value is code 0 (missing data)."""
    s = _decode_str(val)
    if not s:
        return "0"
    return s[:-2] if s.endswith(".0") else s


def _resolve_accepted_flags(requested: Optional[Set[str]], documented: Set[str]) -> Set[str]:
    """Apply a caller's QC choice to one file's documented acceptable flags.

    A caller may be stricter than the source's table but never more lenient.
    """
    if not requested:
        return set(documented)
    asked = {str(f).strip() for f in requested}
    if not asked <= documented:
        raise ValueError(
            f"accepted_qc_flags {sorted(asked - documented)} are not documented as acceptable for this "
            f"product; choose from {sorted(documented)}."
        )
    return asked


def _iso_utc(val: Any) -> Optional[str]:
    if isinstance(val, np.datetime64):
        if np.isnat(val):
            return None
        s = np.datetime_as_string(val, unit="s")
        return f"{s}Z" if not s.endswith("Z") else s
    s = _decode_str(val)
    return s if ("T" in s or "-" in s) else None


class RamaIngestor:
    """Ingests official PMEL / OceanSITES RAMA and Bay of Bengal BOBOA mooring datasets."""

    def __init__(self, cache: Optional[MultisourceCache] = None):
        self.cache = cache or MultisourceCache("rama")

    def build_rama_hourly_url(
        self,
        start_date: str,
        end_date: str,
        lat_min: Optional[float] = None,
        lat_max: Optional[float] = None,
        lon_min: Optional[float] = None,
        lon_max: Optional[float] = None,
        site_code: Optional[str] = None,
    ) -> str:
        vars_csv = "site_code,wmo_platform_code,profile_id,latitude,longitude,depth,time,TEMP,TEMP_QC,TEMP_DM"
        constraints = [
            f"time>={start_date}T00:00:00Z",
            f"time<={end_date}T23:59:59Z",
        ]
        if lat_min is not None:
            constraints.append(f"latitude>={float(lat_min):.4f}")
        if lat_max is not None:
            constraints.append(f"latitude<={float(lat_max):.4f}")
        if lon_min is not None:
            constraints.append(f"longitude>={float(lon_min):.4f}")
        if lon_max is not None:
            constraints.append(f"longitude<={float(lon_max):.4f}")
        if site_code:
            constraints.append(f'site_code="{site_code.strip()}"')
        q = quote(f"{vars_csv}&" + "&".join(constraints), safe='>=<&:,TZ."')
        return f"{PMEL_RAMA_HOURLY_TEMP_BASE}?{q}"

    def build_boboa_url(self, start_date: str, end_date: str) -> str:
        vars_csv = "station_id,time,latitude,longitude,SST,SSS"
        constraints = [
            f"time>={start_date}T00:00:00Z",
            f"time<={end_date}T23:59:59Z",
        ]
        q = quote(f"{vars_csv}&" + "&".join(constraints), safe=">=<&:,TZ.")
        return f"{PMEL_BOBOA_MOORING_BASE}?{q}"

    def ingest_rama_hourly_from_pmel(
        self,
        start_date: str,
        end_date: str,
        site_code: Optional[str] = None,
        requested_bbox: Optional[Dict[str, float]] = None,
        depth_min_m: Optional[float] = None,
        depth_max_m: Optional[float] = None,
        accepted_qc_flags: Optional[Set[str]] = None,
        force_refresh: bool = False,
        dataset_label: Optional[str] = None,
    ) -> Tuple[SourceDatasetRecord, List[PointProfileObservation]]:
        """Download (or load verified cached) OceanSITES `rama_hourly_temp` mooring data from PMEL."""
        url = self.build_rama_hourly_url(start_date=start_date, end_date=end_date, site_code=site_code)
        cache_key = sanitize_cache_key(
            f"rama_hourly_{start_date}_{end_date}_{site_code or 'all_sites'}.nc"
        )
        local_path, sha, hit = self.cache.download_and_cache(url=url, cache_key=cache_key, force_refresh=force_refresh)
        return self.ingest_netcdf_files(
            [local_path],
            endpoint_url=url,
            requested_bbox=requested_bbox,
            depth_min_m=depth_min_m,
            depth_max_m=depth_max_m,
            accepted_qc_flags=accepted_qc_flags,
            dataset_label=dataset_label or f"PMEL OceanSITES RAMA Moorings ({start_date}..{end_date})",
            extra_notes=[f"cache_hit={hit}", f"file_sha256={sha}"],
        )

    def ingest_boboa_from_pmel(
        self,
        start_date: str,
        end_date: str,
        requested_bbox: Optional[Dict[str, float]] = None,
        force_refresh: bool = False,
        dataset_label: Optional[str] = None,
    ) -> Tuple[SourceDatasetRecord, List[PointProfileObservation]]:
        """Download (or load verified cached) BOBOA Bay of Bengal surface mooring (15°N, 90°E) from PMEL."""
        url = self.build_boboa_url(start_date=start_date, end_date=end_date)
        cache_key = sanitize_cache_key(f"boboa_{start_date}_{end_date}.nc")
        local_path, sha, hit = self.cache.download_and_cache(url=url, cache_key=cache_key, force_refresh=force_refresh)
        return self.ingest_netcdf_files(
            [local_path],
            endpoint_url=url,
            requested_bbox=requested_bbox,
            dataset_label=dataset_label or f"PMEL BOBOA Bay of Bengal Mooring ({start_date}..{end_date})",
            extra_notes=[
                f"cache_hit={hit}",
                f"file_sha256={sha}",
                "BOBOA surface sensor nominal depth ~1.0 m (no numeric QC column in ERDDAP product; finite/range gated).",
            ],
        )

    def ingest_netcdf_files(
        self,
        file_paths: Sequence[Path],
        endpoint_url: Optional[str] = None,
        requested_bbox: Optional[Dict[str, float]] = None,
        depth_min_m: Optional[float] = None,
        depth_max_m: Optional[float] = None,
        accepted_qc_flags: Optional[Set[str]] = None,
        dataset_label: Optional[str] = None,
        extra_notes: Optional[List[str]] = None,
        allowed_roots: Optional[List[Path]] = None,
    ) -> Tuple[SourceDatasetRecord, List[PointProfileObservation]]:
        """Ingest one or more RAMA OceanSITES, BOBOA, or PMEL GTMBA mooring NetCDF files."""
        if not file_paths:
            raise ValueError("At least one RAMA/mooring NetCDF file is required.")

        requested_flags = set(accepted_qc_flags) if accepted_qc_flags else None
        all_obs: List[PointProfileObservation] = []
        seen_keys: Set[Tuple[str, str, float]] = set()
        qc_stats = {
            "total_raw": 0,
            "accepted": 0,
            "rejected_qc": 0,
            "rejected_nan": 0,
            "rejected_bounds": 0,
            "rejected_dup": 0,
            "rejected_qc_unavailable": 0,
            "excluded_depth": 0,
            "data_mode_counts": {},
            "qc_flag_counts": {},
            "qc_state_counts": {state.value: 0 for state in QCState},
            "qc_standard": "OceanSITES Reference Table 2",
            # Flags actually applied, filled in per file because PMEL daily files use other codes.
            "applied_flags": set(),
        }
        cached_file_meta: List[Dict[str, Any]] = []
        file_hashes: List[str] = []

        for fp in file_paths:
            safe_fp = validate_local_source_path(Path(fp), allowed_roots=allowed_roots)
            sha = compute_sha256_file(safe_fp)
            file_hashes.append(sha)
            cached_file_meta.append({"filename": safe_fp.name, "sha256": sha, "bytes": safe_fp.stat().st_size})
            self._parse_single_netcdf(
                safe_fp,
                sha,
                requested_flags=requested_flags,
                depth_min_m=depth_min_m,
                depth_max_m=depth_max_m,
                seen_keys=seen_keys,
                all_obs=all_obs,
                qc_stats=qc_stats,
            )

        record = self._build_dataset_record(
            all_obs=all_obs,
            qc_stats=qc_stats,
            qc_allow=qc_stats["applied_flags"] or requested_flags or set(_ACCEPTED_QC_DEFAULT),
            requested_bbox=requested_bbox,
            cached_file_meta=cached_file_meta,
            file_hashes=file_hashes,
            endpoint_url=endpoint_url,
            dataset_label=dataset_label or "RAMA Moored Buoy Observations",
            extra_notes=extra_notes or [],
            depth_min_m=depth_min_m,
            depth_max_m=depth_max_m,
        )
        return record, all_obs

    def _parse_single_netcdf(
        self,
        path: Path,
        file_sha: str,
        requested_flags: Optional[Set[str]],
        depth_min_m: Optional[float],
        depth_max_m: Optional[float],
        seen_keys: Set[Tuple[str, str, float]],
        all_obs: List[PointProfileObservation],
        qc_stats: Dict[str, Any],
    ) -> None:
        with NETCDF_IO_LOCK, xr.open_dataset(path) as ds:
            if "TEMP" in ds and ("site_code" in ds or "station" in ds):
                self._parse_oceansites_rama(ds, path.name, file_sha, requested_flags, depth_min_m, depth_max_m, seen_keys, all_obs, qc_stats)
            elif "SST" in ds and "station_id" in ds:
                self._parse_boboa_mooring(ds, path.name, file_sha, depth_min_m, depth_max_m, seen_keys, all_obs, qc_stats)
            elif ("T_20" in ds or "T_25" in ds) and ("station" in ds or "wmo_platform_code" in ds):
                self._parse_pmel_tao_daily(ds, path.name, file_sha, requested_flags, depth_min_m, depth_max_m, seen_keys, all_obs, qc_stats)
            else:
                raise ValueError(
                    f"Unrecognized RAMA/mooring NetCDF schema in {path.name}: vars={list(ds.variables)}"
                )

    def _parse_oceansites_rama(
        self,
        ds: xr.Dataset,
        filename: str,
        file_sha: str,
        requested_flags: Optional[Set[str]],
        depth_min_m: Optional[float],
        depth_max_m: Optional[float],
        seen_keys: Set[Tuple[str, str, float]],
        all_obs: List[PointProfileObservation],
        qc_stats: Dict[str, Any],
    ) -> None:
        qc_allow = _resolve_accepted_flags(requested_flags, _ACCEPTED_QC_DEFAULT)
        qc_stats["applied_flags"] |= qc_allow
        n_obs = int(ds.sizes["obs"]) if "obs" in ds.sizes else int(len(ds["TEMP"]))
        row_sizes = np.asarray(ds["rowSize"].values, dtype=int) if "rowSize" in ds else np.array([n_obs], dtype=int)
        ts_idx_arr = np.asarray(ds["timeseriesIndex"].values, dtype=int) if "timeseriesIndex" in ds else None

        # Map each obs index to timeseries index
        if ts_idx_arr is None and "timeseries" in ds.sizes:
            ts_idx_arr = np.zeros(n_obs, dtype=int)
            off = 0
            for t_i, r_sz in enumerate(row_sizes):
                if t_i < int(ds.sizes["timeseries"]):
                    ts_idx_arr[off:off + int(r_sz)] = t_i
                off += int(r_sz)

        temps = np.asarray(ds["TEMP"].values, dtype=float)
        depths = np.asarray(ds["depth"].values, dtype=float) if "depth" in ds else np.full(n_obs, np.nan)
        times = ds["time"].values
        # Reference Table 2 flag "0" = no QC performed. Used when the product
        # carries no QC variable at all, so absence never becomes acceptance.
        qc_arr = ds["TEMP_QC"].values if "TEMP_QC" in ds else np.full(n_obs, "0")
        dm_arr = ds["TEMP_DM"].values if "TEMP_DM" in ds else np.full(n_obs, "R")

        site_var = ds["site_code"] if "site_code" in ds else ds["station"]
        wmo_var = ds["wmo_platform_code"] if "wmo_platform_code" in ds else None
        lat_vals = np.asarray(ds["latitude"].values, dtype=float)
        lon_vals = np.asarray(ds["longitude"].values, dtype=float)

        def _elem(arr: np.ndarray, idx: int) -> Any:
            if arr.ndim == 0:
                return arr.item()
            if len(arr) == 1:
                return arr[0]
            return arr[idx]

        for i in range(n_obs):
            qc_stats["total_raw"] += 1
            t_idx = int(ts_idx_arr[i]) if ts_idx_arr is not None and i < len(ts_idx_arr) else 0
            site = _decode_str(site_var.values[t_idx] if site_var.ndim > 0 else site_var.values) or "unknown_rama"
            wmo = _decode_str(wmo_var.values[t_idx] if (wmo_var is not None and wmo_var.ndim > 0) else (wmo_var.values if wmo_var is not None else "")) or None
            lat = float(lat_vals.item()) if lat_vals.ndim == 0 else float(lat_vals[t_idx] if len(lat_vals) != n_obs else lat_vals[i])
            lon = float(lon_vals.item()) if lon_vals.ndim == 0 else float(lon_vals[t_idx] if len(lon_vals) != n_obs else lon_vals[i])
            ts = _iso_utc(_elem(np.asarray(times), i))
            t_val = float(_elem(temps, i))
            d_val = float(_elem(depths, i))
            qc = _norm_qc(_elem(np.asarray(qc_arr), i))
            dm = (_decode_str(_elem(np.asarray(dm_arr), i)) or "R").upper()[:1]
            qc_state = classify_qc_flag(qc)

            qc_stats["data_mode_counts"][dm] = qc_stats["data_mode_counts"].get(dm, 0) + 1
            qc_stats["qc_flag_counts"][qc] = qc_stats["qc_flag_counts"].get(qc, 0) + 1
            qc_stats["qc_state_counts"][qc_state.value] += 1

            if ts is None or not (math.isfinite(t_val) and math.isfinite(d_val) and math.isfinite(lat) and math.isfinite(lon)):
                qc_stats["rejected_nan"] += 1
                continue
            if qc_state is QCState.REJECTED_DOCUMENTED:
                qc_stats["rejected_qc"] += 1
                continue
            if not is_acceptable(qc_state):
                # No documented QC decision: the value must not enter analysis.
                qc_stats["rejected_qc_unavailable"] += 1
                continue
            if qc not in qc_allow:
                # Documented as good, but excluded by the caller's stricter policy.
                qc_stats["rejected_qc"] += 1
                continue
            if not (_TEMP_MIN_C <= t_val <= _TEMP_MAX_C and 0.0 <= d_val <= 6000.0):
                qc_stats["rejected_bounds"] += 1
                continue
            if depth_min_m is not None and d_val < depth_min_m:
                qc_stats["excluded_depth"] += 1
                continue
            if depth_max_m is not None and d_val > depth_max_m:
                qc_stats["excluded_depth"] += 1
                continue

            dedup_key = (site, ts, round(d_val, 2))
            if dedup_key in seen_keys:
                qc_stats["rejected_dup"] += 1
                continue
            seen_keys.add(dedup_key)

            qc_stats["accepted"] += 1
            all_obs.append(
                PointProfileObservation(
                    observation_id=f"rama:{site}:{ts}:{d_val:g}",
                    source_system=SourceSystem.RAMA,
                    platform_or_station_id=site,
                    wmo_platform_code=wmo,
                    timestamp_utc=ts,
                    latitude=round(lat, 5),
                    longitude=round(lon, 5),
                    depth_m=round(d_val, 3),
                    depth_method="oceansites_sensor_nominal_depth_m",
                    variable_name="TEMP",
                    value=round(t_val, 4),
                    units="degree_Celsius",
                    qc_flag=qc,
                    qc_state=qc_state.value,
                    data_mode=dm,
                    is_adjusted=(dm in {"D", "A"}),
                    source_file=filename,
                    source_sha256=file_sha,
                )
            )

    def _parse_boboa_mooring(
        self,
        ds: xr.Dataset,
        filename: str,
        file_sha: str,
        depth_min_m: Optional[float],
        depth_max_m: Optional[float],
        seen_keys: Set[Tuple[str, str, float]],
        all_obs: List[PointProfileObservation],
        qc_stats: Dict[str, Any],
    ) -> None:
        qc_stats["qc_standard"] = "Unavailable - PMEL BOBOA product exposes no QC variable (range/finite checks only)"
        n_obs = int(ds.sizes["obs"]) if "obs" in ds.sizes else int(len(ds["SST"]))
        site = _decode_str(ds["station_id"].values[0] if ds["station_id"].ndim > 0 else ds["station_id"].values) or "BOBOA"
        lat = float(ds["latitude"].values[0] if np.ndim(ds["latitude"].values) > 0 else ds["latitude"].values)
        lon = float(ds["longitude"].values[0] if np.ndim(ds["longitude"].values) > 0 else ds["longitude"].values)
        sst_vals = np.asarray(ds["SST"].values, dtype=float)
        times = ds["time"].values
        nominal_depth = 1.0

        if (depth_min_m is not None and nominal_depth < depth_min_m) or (
            depth_max_m is not None and nominal_depth > depth_max_m
        ):
            qc_stats["total_raw"] += n_obs
            qc_stats["excluded_depth"] += n_obs
            return

        for i in range(n_obs):
            qc_stats["total_raw"] += 1
            t_val = float(sst_vals[i])
            ts = _iso_utc(times[i])
            # This product exposes SST/SSS only: no QC variable exists, so every
            # value is QC_UNAVAILABLE. Range/finite checks are not a documented
            # QC decision and must not be promoted to acceptance.
            qc_state = QCState.QC_UNAVAILABLE
            qc_stats["qc_state_counts"][qc_state.value] += 1
            if ts is None or not math.isfinite(t_val):
                qc_stats["rejected_nan"] += 1
                continue
            if not (_TEMP_MIN_C <= t_val <= _TEMP_MAX_C):
                qc_stats["rejected_bounds"] += 1
                continue
            dedup_key = (site, ts, nominal_depth)
            if dedup_key in seen_keys:
                qc_stats["rejected_dup"] += 1
                continue
            seen_keys.add(dedup_key)

            # Finite, in-range, non-duplicate, but undocumented QC: excluded from
            # analysis and accounted separately.
            qc_stats["rejected_qc_unavailable"] += 1

    @staticmethod
    def _station_index_per_row(ds: xr.Dataset, n_obs: int, filename: str) -> np.ndarray:
        """Map each row to its station in an ERDDAP ``.ncCF`` file (all 0 for a flat file)."""
        if "rowSize" not in ds:
            return np.zeros(n_obs, dtype=int)
        row_sizes = np.atleast_1d(np.asarray(ds["rowSize"].values, dtype=int))
        if int(row_sizes.sum()) != n_obs:
            raise ValueError(f"{filename}: rowSize sums to {int(row_sizes.sum())} but the file has {n_obs} rows.")
        return np.repeat(np.arange(len(row_sizes)), row_sizes)

    def _parse_pmel_tao_daily(
        self,
        ds: xr.Dataset,
        filename: str,
        file_sha: str,
        requested_flags: Optional[Set[str]],
        depth_min_m: Optional[float],
        depth_max_m: Optional[float],
        seen_keys: Set[Tuple[str, str, float]],
        all_obs: List[PointProfileObservation],
        qc_stats: Dict[str, Any],
    ) -> None:
        qc_stats["qc_standard"] = "PMEL GTMBA Daily Quality Control Table"
        qc_allow = _resolve_accepted_flags(requested_flags, _PMEL_ACCEPTED_QC)
        qc_stats["applied_flags"] |= qc_allow
        temp_var = "T_20" if "T_20" in ds else "T_25"
        qc_var = "QT_5020" if "QT_5020" in ds else ("QT_5025" if "QT_5025" in ds else None)
        n_obs = len(ds[temp_var])
        station_of_row = self._station_index_per_row(ds, n_obs, filename)

        def _per_row(name: str, default: Any) -> np.ndarray:
            """Values on the row axis, whether the file stores them per row or per station."""
            if name not in ds:
                return np.full(n_obs, default)
            values = np.asarray(ds[name].values)
            if values.ndim == 0:
                return np.full(n_obs, values.item())
            return values[station_of_row] if ds[name].dims[0] == "timeseries" else values

        temps = np.asarray(ds[temp_var].values, dtype=float)
        # No QC variable is treated as code 0 (missing): absence is never acceptance.
        qcs = ds[qc_var].values if qc_var else np.full(n_obs, "0")
        depths = _per_row("depth", 1.0).astype(float)
        lats = _per_row("latitude", np.nan).astype(float)
        lons = _per_row("longitude", np.nan).astype(float)
        times = ds["time"].values
        stations = _per_row("station", "RAMA")
        wmos = _per_row("wmo_platform_code", "")

        for i in range(n_obs):
            qc_stats["total_raw"] += 1
            site = _decode_str(stations[i]) or "RAMA"
            wmo = _decode_str(wmos[i]) or None
            lat, lon, d_val, t_val = float(lats[i]), float(lons[i]), float(depths[i]), float(temps[i])
            ts = _iso_utc(times[i])
            qc = _norm_pmel_qc(qcs[i])
            qc_state = PMEL_GTMBA_QUALITY_CODES.get(qc, QCState.QC_METADATA_MALFORMED)
            qc_stats["qc_flag_counts"][qc] = qc_stats["qc_flag_counts"].get(qc, 0) + 1
            qc_stats["qc_state_counts"][qc_state.value] += 1

            if ts is None or not (math.isfinite(t_val) and math.isfinite(d_val) and math.isfinite(lat) and math.isfinite(lon)):
                qc_stats["rejected_nan"] += 1
                continue
            if qc_state is QCState.REJECTED_DOCUMENTED:
                qc_stats["rejected_qc"] += 1
                continue
            if not is_acceptable(qc_state):
                qc_stats["rejected_qc_unavailable"] += 1
                continue
            if qc not in qc_allow:
                # Documented as good, but excluded by the caller's stricter policy.
                qc_stats["rejected_qc"] += 1
                continue
            if not (_TEMP_MIN_C <= t_val <= _TEMP_MAX_C and 0.0 <= d_val <= 6000.0):
                qc_stats["rejected_bounds"] += 1
                continue
            if depth_min_m is not None and d_val < depth_min_m:
                qc_stats["excluded_depth"] += 1
                continue
            if depth_max_m is not None and d_val > depth_max_m:
                qc_stats["excluded_depth"] += 1
                continue

            dedup_key = (site, ts, round(d_val, 2))
            if dedup_key in seen_keys:
                qc_stats["rejected_dup"] += 1
                continue
            seen_keys.add(dedup_key)

            qc_stats["accepted"] += 1
            all_obs.append(
                PointProfileObservation(
                    observation_id=f"rama:{site}:{ts}:{d_val:g}",
                    source_system=SourceSystem.RAMA,
                    platform_or_station_id=site,
                    wmo_platform_code=wmo,
                    timestamp_utc=ts,
                    latitude=round(lat, 5),
                    longitude=round(lon, 5),
                    depth_m=round(d_val, 3),
                    depth_method="pmel_gtmpa_sensor_depth_m",
                    variable_name=temp_var,
                    value=round(t_val, 4),
                    units="degree_Celsius",
                    qc_flag=qc,
                    qc_state=qc_state.value,
                    is_adjusted=(qc == "3"),  # PMEL code 3 is "Adjusted Data"
                    source_file=filename,
                    source_sha256=file_sha,
                )
            )

    def _build_dataset_record(
        self,
        all_obs: List[PointProfileObservation],
        qc_stats: Dict[str, Any],
        qc_allow: Set[str],
        requested_bbox: Optional[Dict[str, float]],
        cached_file_meta: List[Dict[str, Any]],
        file_hashes: List[str],
        endpoint_url: Optional[str],
        dataset_label: str,
        extra_notes: List[str],
        depth_min_m: Optional[float] = None,
        depth_max_m: Optional[float] = None,
    ) -> SourceDatasetRecord:
        combined_sha = hashlib.sha256("|".join(sorted(file_hashes)).encode("utf-8")).hexdigest()
        variant_sig = hashlib.sha256(
            f"{combined_sha}|{depth_min_m}|{depth_max_m}|{sorted((requested_bbox or {}).items())}|{sorted(qc_allow)}".encode("utf-8")
        ).hexdigest()
        total_raw = qc_stats["total_raw"]
        accepted = qc_stats["accepted"]
        valid_frac = round(accepted / total_raw, 4) if total_raw > 0 else 0.0

        depths = [o.depth_m for o in all_obs if o.depth_m is not None]
        lats = [o.latitude for o in all_obs]
        lons = [o.longitude for o in all_obs]
        times = sorted(o.timestamp_utc for o in all_obs)
        unique_dates = len({t[:10] for t in times})

        def _in_bbox(o: PointProfileObservation) -> bool:
            if not requested_bbox:
                return True
            return (
                requested_bbox["lat_min"] <= o.latitude <= requested_bbox["lat_max"]
                and requested_bbox["lon_min"] <= o.longitude <= requested_bbox["lon_max"]
            )

        inside_count = sum(1 for o in all_obs if _in_bbox(o))
        outside_count = len(all_obs) - inside_count

        by_station: Dict[str, List[PointProfileObservation]] = {}
        by_day_station: Dict[str, List[PointProfileObservation]] = {}
        for o in all_obs:
            by_station.setdefault(o.platform_or_station_id, []).append(o)
            by_day_station.setdefault(f"{o.platform_or_station_id}:{o.timestamp_utc[:10]}", []).append(o)

        station_summaries: List[SourceStationSummary] = []
        for site, items in sorted(by_station.items()):
            s_depths = sorted({round(x.depth_m, 2) for x in items if x.depth_m is not None})
            surf_vals = [x.value for x in items if x.depth_m is not None and x.depth_m <= 5.0]
            s_times = sorted(x.timestamp_utc for x in items)
            station_summaries.append(
                SourceStationSummary(
                    platform_or_station_id=site,
                    wmo_platform_code=items[0].wmo_platform_code,
                    source_system=SourceSystem.RAMA,
                    latitude=items[0].latitude,
                    longitude=items[0].longitude,
                    in_requested_bbox=any(_in_bbox(x) for x in items),
                    available_depths_m=s_depths,
                    start_utc=s_times[0] if s_times else None,
                    end_utc=s_times[-1] if s_times else None,
                    total_measurements=len(items),
                    valid_measurements=len(items),
                    mean_surface_temp_degC=round(float(np.mean(surf_vals)), 4) if surf_vals else None,
                )
            )

        profile_summaries: List[SourceProfileSummary] = []
        for key, items in sorted(by_day_station.items())[:250]:
            p_depths = [x.depth_m for x in items if x.depth_m is not None]
            surf_vals = [x.value for x in items if x.depth_m is not None and x.depth_m <= 5.0]
            all_vals = [x.value for x in items]
            first = items[0]
            profile_summaries.append(
                SourceProfileSummary(
                    profile_key=key,
                    platform_or_station_id=first.platform_or_station_id,
                    timestamp_utc=first.timestamp_utc,
                    latitude=first.latitude,
                    longitude=first.longitude,
                    measurement_count=len(items),
                    valid_measurement_count=len(items),
                    min_depth_m=min(p_depths) if p_depths else None,
                    max_depth_m=max(p_depths) if p_depths else None,
                    near_surface_temp_degC=round(float(np.mean(surf_vals)), 4) if surf_vals else None,
                    mean_temp_degC=round(float(np.mean(all_vals)), 4) if all_vals else None,
                    data_mode=first.data_mode,
                    source_file=first.source_file,
                )
            )

        from oceanx.oceanx_engine.representation.depth import (
            classify_depth_scope,
            summarize_vertical_bins,
        )
        min_d = min(depths) if depths else None
        max_d = max(depths) if depths else None
        depth_scope = classify_depth_scope(min_d, max_d, is_satellite_skin_bulk=False)

        warnings: List[str] = []
        if requested_bbox and inside_count == 0 and len(all_obs) > 0:
            warnings.append(
                f"All {len(all_obs)} ingested mooring measurements sit OUTSIDE requested domain "
                f"[{requested_bbox['lat_min']}..{requested_bbox['lat_max']}N, "
                f"{requested_bbox['lon_min']}..{requested_bbox['lon_max']}E]; zero Bay of Bengal overlap."
            )
        if accepted == 0:
            warnings.append("No RAMA/mooring measurements survived QC and bounds filtering.")

        var_name = all_obs[0].variable_name if all_obs else "TEMP"
        temp_spec = SourceVariableSpec(
            name=var_name,
            standard_name="sea_water_temperature" if var_name != "SST" else "sea_surface_temperature",
            canonical_quantity="temperature",
            units="degree_Celsius",
            is_adjusted=False,
            qc_variable="TEMP_QC / QT_5020",
            notes="Fixed Eulerian moored buoy thermistor time series.",
        )

        return SourceDatasetRecord(
            source_dataset_id=f"rama_{variant_sig[:12]}",
            source_system=SourceSystem.RAMA,
            dataset_label=dataset_label,
            observation_geometry=ObservationGeometry.FIXED_MOORING,
            variables=[temp_spec],
            primary_variable=temp_spec,
            depth_range=DepthRange(
                min_depth_m=round(min_d, 3) if min_d is not None else None,
                max_depth_m=round(max_d, 3) if max_d is not None else None,
                depth_scope=depth_scope,
                depth_derivation_method="oceansites_sensor_nominal_depth_m",
            ),
            spatial_extent=SpatialExtentSummary(
                lat_min=min(lats) if lats else None,
                lat_max=max(lats) if lats else None,
                lon_min=min(lons) if lons else None,
                lon_max=max(lons) if lons else None,
                inside_requested_domain_count=inside_count,
                outside_requested_domain_count=outside_count,
                requested_bbox=requested_bbox,
            ),
            temporal_extent=TemporalExtentSummary(
                start_utc=times[0] if times else None,
                end_utc=times[-1] if times else None,
                unique_dates=unique_dates,
                expected_nominal_cadence="hourly / daily fixed mooring",
                mean_observations_per_day=round(len(all_obs) / unique_dates, 2) if unique_dates > 0 else None,
            ),
            qc_accounting=QCAccounting(
                qc_standard=qc_stats["qc_standard"],
                accepted_qc_flags=sorted(qc_allow),
                total_raw_measurements=total_raw,
                accepted_measurements=accepted,
                rejected_qc_measurements=qc_stats["rejected_qc"],
                rejected_missing_or_nan=qc_stats["rejected_nan"],
                rejected_physical_bounds=qc_stats["rejected_bounds"],
                rejected_duplicate_records=qc_stats["rejected_dup"],
                rejected_qc_unavailable=qc_stats["rejected_qc_unavailable"],
                excluded_outside_depth_window=qc_stats["excluded_depth"],
                valid_fraction=valid_frac,
                data_mode_counts=qc_stats["data_mode_counts"],
                qc_flag_counts=qc_stats["qc_flag_counts"],
                qc_state_counts=qc_stats["qc_state_counts"],
                adjusted_preferred=False,
                adjusted_measurement_count=sum(1 for o in all_obs if o.is_adjusted),
                raw_fallback_measurement_count=sum(1 for o in all_obs if not o.is_adjusted),
            ),
            profile_count=len(by_day_station),
            platform_or_station_count=len(station_summaries),
            vertical_bins=summarize_vertical_bins(all_obs),
            station_summaries=station_summaries,
            profile_summaries=profile_summaries,
            provenance=SourceProvenanceRecord(
                source_system=SourceSystem.RAMA,
                provider="NOAA PMEL / OceanSITES / GTMBA",
                dataset_name="RAMA Tropical Indian Ocean & BOBOA Mooring Observations",
                endpoint_url=endpoint_url,
                cached_files=cached_file_meta,
                combined_sha256=combined_sha,
                notes=extra_notes,
            ),
            warnings=warnings,
        )
