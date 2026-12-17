"""
ARGO Profiling Float Adapter & Scientific QC Engine.

Ingests genuine ARGO float temperature/salinity profile observations from:
1. Official Ifremer ARGO ERDDAP (`https://erddap.ifremer.fr/erddap/tabledap/ArgoFloats`, .ncCF)
2. Local official ARGO NetCDF files (both ERDDAP CF ragged-array `.ncCF` and
   standard Argo GDAC `(N_PROF, N_LEVELS)` multi-profile/single-profile schema).

Scientific & Provenance Guarantees:
- Never collapses Lagrangian floats onto NOAA OISST's 0.25° grid.
- Keeps pressure (`decibar`) explicitly separate from Saunders-derived `depth_m`.
- Enforces ARGO QC Reference Table 2 (`'1'` good, `'2'` probably good by default).
- Prefers `_ADJUSTED` variables whenever finite & QC-valid; tracks `DATA_MODE` (`D`/`A`/`R`)
  and `raw_fallback_measurement_count` explicitly.
- Never falls back to raw when the adjusted temperature is documented bad. Argo Reference
  Table 2 for delayed mode (NERC vocabulary RD2) defines adjusted flag 4 as "bad data, not
  adjustable" with the adjusted value replaced by FillValue. A missing adjusted value that
  carries flag 3 or 4 is therefore a documented rejection, not a missing adjustment. An
  empty or no-QC adjusted flag means no adjustment decision was made, so raw is allowed.
- Rejects levels whose pressure is documented bad, using the flag of the pressure actually
  used. If that flag is absent for an adjusted pressure, the raw pressure flag is used.
- Files without any pressure QC decision keep their levels, because older cached products
  omit it, but this is never treated as good pressure: the number of such levels is
  recorded in the provenance notes (`pressure_qc:`) and raised as a dataset warning.
- Deduplicates `(platform_number, cycle_number, pressure_dbar)` records deterministically.
- Applies physical plausibility bounds (`-2.5 <= temp <= 40.0 °C`, `-5 <= pres <= 12000 dbar`).
"""

from datetime import datetime, timedelta, timezone
import hashlib
import math
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Set, Tuple
from urllib.parse import quote
import uuid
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

IFREMER_ARGO_ERDDAP_BASE = "https://erddap.ifremer.fr/erddap/tabledap/ArgoFloats.ncCF"
_ACCEPTED_QC_DEFAULT = {"1", "2"}
_TEMP_MIN_C, _TEMP_MAX_C = -2.5, 40.0
_PRES_MIN_DBAR, _PRES_MAX_DBAR = -5.0, 12000.0


def _decode_scalar(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (bytes, bytearray, np.bytes_)):
        return bytes(val).decode("utf-8", errors="ignore").strip()
    if isinstance(val, np.ndarray) and val.ndim == 0:
        return _decode_scalar(val.item())
    if isinstance(val, float) and math.isnan(val):
        return ""
    text = str(val).strip()
    if text in {"nan", "NaN", "None", "b''"}:
        return ""
    return text


def _normalize_qc_flag(val: Any) -> str:
    s = _decode_scalar(val)
    if not s:
        return "9"
    if s.endswith(".0"):
        s = s[:-2]
    return s[0] if len(s) >= 1 else "9"


def _to_iso_utc(val: Any) -> Optional[str]:
    if val is None:
        return None
    if isinstance(val, np.datetime64):
        if np.isnat(val):
            return None
        s = np.datetime_as_string(val, unit="s")
        return f"{s}Z" if not s.endswith("Z") else s
    if isinstance(val, (int, float, np.integer, np.floating)):
        fval = float(val)
        if not math.isfinite(fval):
            return None
        # Handle Argo JULD (days since 1950-01-01) if within reasonable day range
        if 0.0 <= fval <= 50000.0:
            dt = datetime(1950, 1, 1, tzinfo=timezone.utc) + timedelta(days=fval)
            return dt.isoformat().replace("+00:00", "Z")
        return None
    s = _decode_scalar(val)
    if not s or s.lower() == "nat":
        return None
    if s.isdigit():
        return None
    return s if ("T" in s or "-" in s) else None


def _resolve_accepted_flags(accepted_qc_flags: Optional[Set[str]]) -> Set[str]:
    """Caller flags may narrow the documented acceptable set (1, 2) but never widen it."""
    requested = {str(f).strip() for f in (accepted_qc_flags or _ACCEPTED_QC_DEFAULT)}
    not_acceptable = requested - _ACCEPTED_QC_DEFAULT
    if not_acceptable:
        raise ValueError(
            f"accepted_qc_flags may only contain {sorted(_ACCEPTED_QC_DEFAULT)}; "
            f"{sorted(not_acceptable)} are not documented as good data in Argo Reference Table 2."
        )
    return requested


class _RawLevel(NamedTuple):
    """One vertical level as stored in the file. A pressure flag of None means no such variable."""

    temp: float
    temp_flag: Any
    temp_adjusted: float
    temp_adjusted_flag: Any
    pres: float
    pres_flag: Any
    pres_adjusted: float
    pres_adjusted_flag: Any


class _AcceptedLevel(NamedTuple):
    """Temperature and pressure that passed QC, with the temperature flag that justified them."""

    temp: float
    pres: float
    flag: str
    state: QCState
    is_adjusted: bool


def _pressure_qc_basis(level: _RawLevel, is_adjusted: bool) -> str:
    """Name the evidence for the pressure in use: one of the `qc_stats["pressure_qc"]` keys."""
    bad, good = QCState.REJECTED_DOCUMENTED, QCState.ACCEPTED_DOCUMENTED
    basis = "own_flag_good"
    if is_adjusted:
        adjusted_state = classify_qc_flag(level.pres_adjusted_flag)
        if adjusted_state is bad:
            # Also covers flag 4 with the adjusted pressure replaced by FillValue.
            return "rejected_bad"
        if math.isfinite(level.pres_adjusted):
            if adjusted_state is good:
                return "own_flag_good"
            basis = "raw_flag_for_adjusted_pressure"
    raw_state = classify_qc_flag(level.pres_flag)
    if raw_state is bad:
        return "rejected_bad"
    if raw_state is good:
        return basis
    has_variable = level.pres_flag is not None or (is_adjusted and level.pres_adjusted_flag is not None)
    return "no_decision" if has_variable else "unavailable"


def _accept_level(
    level: _RawLevel, *, qc_allow: Set[str], allow_raw_fallback: bool, qc_stats: Dict[str, Any]
) -> Optional[_AcceptedLevel]:
    """Apply temperature QC, pressure QC, and physical bounds to one level.

    Returns None when the level is rejected, after recording why in `qc_stats`.
    `qc_state_counts` and `qc_flag_counts` describe temperature flags only.
    """
    adj_state = classify_qc_flag(level.temp_adjusted_flag)
    raw_state = classify_qc_flag(level.temp_flag)
    has_adjusted, has_raw = math.isfinite(level.temp_adjusted), math.isfinite(level.temp)

    if not (has_adjusted or has_raw):
        qc_stats["qc_state_counts"][raw_state.value] += 1
        qc_stats["rejected_nan"] += 1
        return None

    # Documented-bad adjusted data is final, whether or not a value is stored.
    # Adjusted values with no QC decision are not an endorsement, so raw is tried.
    use_adjusted = adj_state is QCState.REJECTED_DOCUMENTED or (has_adjusted and adj_state is QCState.ACCEPTED_DOCUMENTED)
    if not use_adjusted and not (allow_raw_fallback and has_raw):
        resolved = adj_state if has_adjusted else raw_state
        qc_stats["qc_state_counts"][resolved.value] += 1
        if resolved is QCState.REJECTED_DOCUMENTED:
            qc_stats["rejected_qc"] += 1
        else:
            # A finite value exists but no documented QC decision covers it.
            qc_stats["rejected_qc_unavailable"] += 1
        return None

    if use_adjusted:
        temp, state, flag = level.temp_adjusted, adj_state, _normalize_qc_flag(level.temp_adjusted_flag)
        pres = level.pres_adjusted if math.isfinite(level.pres_adjusted) else level.pres
    else:
        temp, state, flag = level.temp, raw_state, _normalize_qc_flag(level.temp_flag)
        pres = level.pres

    qc_stats["qc_state_counts"][state.value] += 1
    qc_stats["qc_flag_counts"][flag] = qc_stats["qc_flag_counts"].get(flag, 0) + 1
    if state is QCState.REJECTED_DOCUMENTED:
        qc_stats["rejected_qc"] += 1
        return None
    if not (math.isfinite(temp) and math.isfinite(pres)):
        qc_stats["rejected_nan"] += 1
        return None
    if not is_acceptable(state):
        qc_stats["rejected_qc_unavailable"] += 1
        return None
    if flag not in qc_allow:
        qc_stats["rejected_qc"] += 1
        return None

    basis = _pressure_qc_basis(level, use_adjusted)
    qc_stats["pressure_qc"][basis] += 1
    if basis == "rejected_bad":
        qc_stats["rejected_qc"] += 1
        return None
    if not (_TEMP_MIN_C <= temp <= _TEMP_MAX_C and _PRES_MIN_DBAR <= pres <= _PRES_MAX_DBAR):
        qc_stats["rejected_bounds"] += 1
        return None
    return _AcceptedLevel(temp, pres, flag, state, use_adjusted)


class ArgoIngestor:
    """Ingests and validates official ARGO float profiles into OceanX multisource contracts."""

    def __init__(self, cache: Optional[MultisourceCache] = None):
        self.cache = cache or MultisourceCache("argo")

    def build_erddap_url(
        self,
        start_date: str,
        end_date: str,
        lat_min: float,
        lat_max: float,
        lon_min: float,
        lon_max: float,
        pres_min_dbar: Optional[float] = None,
        pres_max_dbar: Optional[float] = None,
    ) -> str:
        vars_csv = (
            "platform_number,cycle_number,time,latitude,longitude,"
            "position_qc,data_mode,pres,temp,temp_qc,pres_qc,"
            "pres_adjusted,pres_adjusted_qc,temp_adjusted,temp_adjusted_qc,psal_adjusted,psal_adjusted_qc"
        )
        constraints = [
            f"latitude>={float(lat_min):.4f}",
            f"latitude<={float(lat_max):.4f}",
            f"longitude>={float(lon_min):.4f}",
            f"longitude<={float(lon_max):.4f}",
            f"time>={start_date}T00:00:00Z",
            f"time<={end_date}T23:59:59Z",
        ]
        if pres_min_dbar is not None:
            constraints.append(f"pres>={float(pres_min_dbar):.2f}")
        if pres_max_dbar is not None:
            constraints.append(f"pres<={float(pres_max_dbar):.2f}")
        encoded_q = quote(f"{vars_csv}&" + "&".join(constraints), safe=">=<&:,TZ.")
        return f"{IFREMER_ARGO_ERDDAP_BASE}?{encoded_q}"

    def ingest_from_ifremer(
        self,
        start_date: str,
        end_date: str,
        lat_min: float = 5.0,
        lat_max: float = 15.0,
        lon_min: float = 80.0,
        lon_max: float = 90.0,
        depth_min_m: Optional[float] = None,
        depth_max_m: Optional[float] = None,
        allow_raw_fallback: bool = True,
        accepted_qc_flags: Optional[Set[str]] = None,
        force_refresh: bool = False,
        dataset_label: Optional[str] = None,
    ) -> Tuple[SourceDatasetRecord, List[PointProfileObservation]]:
        """Download (or reuse verified cache) official Ifremer ARGO floats and ingest with QC."""
        pres_max = None if depth_max_m is None else float(depth_max_m) * 1.05 + 5.0
        url = self.build_erddap_url(
            start_date=start_date,
            end_date=end_date,
            lat_min=lat_min,
            lat_max=lat_max,
            lon_min=lon_min,
            lon_max=lon_max,
            pres_min_dbar=None if depth_min_m is None else max(0.0, float(depth_min_m) * 0.95 - 2.0),
            pres_max_dbar=pres_max,
        )
        cache_key = sanitize_cache_key(
            f"argo_{start_date}_{end_date}_{lat_min:.2f}_{lat_max:.2f}_{lon_min:.2f}_{lon_max:.2f}"
            f"_{depth_min_m if depth_min_m is not None else 'all'}_{depth_max_m if depth_max_m is not None else 'all'}.nc"
        )
        local_path, sha256_hex, cache_hit = self.cache.download_and_cache(
            url=url,
            cache_key=cache_key,
            force_refresh=force_refresh,
        )
        return self.ingest_netcdf_files(
            [local_path],
            endpoint_url=url,
            requested_bbox={"lat_min": lat_min, "lat_max": lat_max, "lon_min": lon_min, "lon_max": lon_max},
            depth_min_m=depth_min_m,
            depth_max_m=depth_max_m,
            allow_raw_fallback=allow_raw_fallback,
            accepted_qc_flags=accepted_qc_flags,
            dataset_label=dataset_label or f"ARGO Floats ({start_date}..{end_date})",
            extra_notes=[f"cache_hit={cache_hit}", f"file_sha256={sha256_hex}"],
        )

    def ingest_netcdf_files(
        self,
        file_paths: Sequence[Path],
        endpoint_url: Optional[str] = None,
        requested_bbox: Optional[Dict[str, float]] = None,
        depth_min_m: Optional[float] = None,
        depth_max_m: Optional[float] = None,
        allow_raw_fallback: bool = True,
        accepted_qc_flags: Optional[Set[str]] = None,
        dataset_label: Optional[str] = None,
        extra_notes: Optional[List[str]] = None,
        allowed_roots: Optional[List[Path]] = None,
    ) -> Tuple[SourceDatasetRecord, List[PointProfileObservation]]:
        """Ingest one or more official ARGO NetCDF files (ERDDAP .ncCF or GDAC format).

        `accepted_qc_flags` can narrow the acceptable flags to a subset of {"1", "2"}; any
        other flag raises ValueError. Pressure rejections are part of
        `rejected_qc_measurements`. Levels from files without pressure QC are kept and
        disclosed, not certified as good (see the module docstring).
        """
        if not file_paths:
            raise ValueError("At least one ARGO NetCDF file path is required.")

        qc_allow = _resolve_accepted_flags(accepted_qc_flags)
        all_obs: List[PointProfileObservation] = []
        seen_keys: Set[Tuple[str, Optional[int], float]] = set()

        qc_stats = {
            "total_raw": 0,
            "accepted": 0,
            "rejected_qc": 0,
            "rejected_nan": 0,
            "rejected_bounds": 0,
            "rejected_dup": 0,
            "rejected_qc_unavailable": 0,
            "excluded_depth": 0,
            "adjusted_count": 0,
            "raw_count": 0,
            "data_mode_counts": {},
            "qc_flag_counts": {},
            "qc_state_counts": {state.value: 0 for state in QCState},
            # Evidence for the pressure of levels whose temperature passed QC.
            "pressure_qc": {
                "own_flag_good": 0,
                "raw_flag_for_adjusted_pressure": 0,
                "no_decision": 0,
                "unavailable": 0,
                "rejected_bad": 0,
            },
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
                qc_allow=qc_allow,
                allow_raw_fallback=allow_raw_fallback,
                depth_min_m=depth_min_m,
                depth_max_m=depth_max_m,
                seen_keys=seen_keys,
                all_obs=all_obs,
                qc_stats=qc_stats,
            )

        record = self._build_dataset_record(
            all_obs=all_obs,
            qc_stats=qc_stats,
            qc_allow=qc_allow,
            allow_raw_fallback=allow_raw_fallback,
            requested_bbox=requested_bbox,
            cached_file_meta=cached_file_meta,
            file_hashes=file_hashes,
            endpoint_url=endpoint_url,
            dataset_label=dataset_label or "ARGO Profiling Floats (Sea Water Temperature)",
            extra_notes=extra_notes or [],
            depth_min_m=depth_min_m,
            depth_max_m=depth_max_m,
        )
        return record, all_obs

    def _parse_single_netcdf(
        self,
        path: Path,
        file_sha: str,
        qc_allow: Set[str],
        allow_raw_fallback: bool,
        depth_min_m: Optional[float],
        depth_max_m: Optional[float],
        seen_keys: Set[Tuple[str, Optional[int], float]],
        all_obs: List[PointProfileObservation],
        qc_stats: Dict[str, Any],
    ) -> None:
        with NETCDF_IO_LOCK, xr.open_dataset(path) as ds:
            if "obs" in ds.sizes and "rowSize" in ds:
                self._parse_erddap_nccf(
                    ds, path.name, file_sha, qc_allow, allow_raw_fallback,
                    depth_min_m, depth_max_m, seen_keys, all_obs, qc_stats
                )
            elif "N_PROF" in ds.sizes and "N_LEVELS" in ds.sizes:
                self._parse_gdac_profile(
                    ds, path.name, file_sha, qc_allow, allow_raw_fallback,
                    depth_min_m, depth_max_m, seen_keys, all_obs, qc_stats
                )
            else:
                raise ValueError(
                    f"Unrecognized ARGO NetCDF schema in {path.name}: dims={dict(ds.sizes)}, vars={list(ds.variables)}"
                )

    def _parse_erddap_nccf(
        self,
        ds: xr.Dataset,
        filename: str,
        file_sha: str,
        qc_allow: Set[str],
        allow_raw_fallback: bool,
        depth_min_m: Optional[float],
        depth_max_m: Optional[float],
        seen_keys: Set[Tuple[str, Optional[int], float]],
        all_obs: List[PointProfileObservation],
        qc_stats: Dict[str, Any],
    ) -> None:
        from oceanx.oceanx_engine.representation.depth import resolve_observation_depth

        row_sizes = np.asarray(ds["rowSize"].values, dtype=int)
        n_profiles = len(row_sizes)
        traj_idx_arr = np.asarray(ds["trajectoryIndex"].values, dtype=int) if "trajectoryIndex" in ds else None
        offset = 0

        def _get_prof_val(var_name: str, p_idx: int) -> Any:
            var = ds[var_name]
            if var.ndim == 0:
                return var.values
            dim0 = var.dims[0]
            if dim0 == "trajectory":
                t_idx = int(traj_idx_arr[p_idx]) if traj_idx_arr is not None and p_idx < len(traj_idx_arr) else p_idx
                return var.values[t_idx]
            return var.values[p_idx]

        for p_idx in range(n_profiles):
            count = int(row_sizes[p_idx])
            if count <= 0:
                continue
            sl = slice(offset, offset + count)
            offset += count

            plat = _decode_scalar(_get_prof_val("platform_number", p_idx)) if "platform_number" in ds else f"unknown_{p_idx}"
            cyc_raw = _get_prof_val("cycle_number", p_idx) if "cycle_number" in ds else None
            cyc = int(round(float(cyc_raw))) if cyc_raw is not None and math.isfinite(float(cyc_raw)) else None
            ts = _to_iso_utc(_get_prof_val("time", p_idx)) if "time" in ds else None
            lat = float(_get_prof_val("latitude", p_idx)) if "latitude" in ds else float("nan")
            lon = float(_get_prof_val("longitude", p_idx)) if "longitude" in ds else float("nan")
            pos_qc_raw = _get_prof_val("position_qc", p_idx) if "position_qc" in ds else None
            pos_state = classify_qc_flag(pos_qc_raw)
            pos_qc = _normalize_qc_flag(pos_qc_raw) if "position_qc" in ds else None
            dmode = (_decode_scalar(_get_prof_val("data_mode", p_idx)) or "R").upper()[:1] if "data_mode" in ds else "R"
            qc_stats["data_mode_counts"][dmode] = qc_stats["data_mode_counts"].get(dmode, 0) + count

            if ts is None or not (math.isfinite(lat) and math.isfinite(lon)):
                qc_stats["total_raw"] += count
                qc_stats["rejected_nan"] += count
                continue
            # Only a documented rejection disqualifies the profile's position.
            # Missing position QC is recorded, never upgraded to acceptance.
            if pos_state is QCState.REJECTED_DOCUMENTED:
                qc_stats["total_raw"] += count
                qc_stats["rejected_qc"] += count
                continue

            pres_raw = np.asarray(ds["pres"].values[sl], dtype=float) if "pres" in ds else np.full(count, np.nan)
            temp_raw = np.asarray(ds["temp"].values[sl], dtype=float) if "temp" in ds else np.full(count, np.nan)
            pres_qc = ds["pres_qc"].values[sl] if "pres_qc" in ds else None
            pres_adj_qc = ds["pres_adjusted_qc"].values[sl] if "pres_adjusted_qc" in ds else None
            temp_qc_arr = ds["temp_qc"].values[sl] if "temp_qc" in ds else np.full(count, "9")
            pres_adj = np.asarray(ds["pres_adjusted"].values[sl], dtype=float) if "pres_adjusted" in ds else np.full(count, np.nan)
            temp_adj = np.asarray(ds["temp_adjusted"].values[sl], dtype=float) if "temp_adjusted" in ds else np.full(count, np.nan)
            temp_adj_qc_arr = ds["temp_adjusted_qc"].values[sl] if "temp_adjusted_qc" in ds else np.full(count, "9")
            psal_adj = np.asarray(ds["psal_adjusted"].values[sl], dtype=float) if "psal_adjusted" in ds else np.full(count, np.nan)
            psal_adj_qc_arr = ds["psal_adjusted_qc"].values[sl] if "psal_adjusted_qc" in ds else np.full(count, "9")

            for i in range(count):
                qc_stats["total_raw"] += 1
                accepted = _accept_level(
                    _RawLevel(
                        temp=float(temp_raw[i]),
                        temp_flag=temp_qc_arr[i],
                        temp_adjusted=float(temp_adj[i]),
                        temp_adjusted_flag=temp_adj_qc_arr[i],
                        pres=float(pres_raw[i]),
                        pres_flag=None if pres_qc is None else pres_qc[i],
                        pres_adjusted=float(pres_adj[i]),
                        pres_adjusted_flag=None if pres_adj_qc is None else pres_adj_qc[i],
                    ),
                    qc_allow=qc_allow,
                    allow_raw_fallback=allow_raw_fallback,
                    qc_stats=qc_stats,
                )
                if accepted is None:
                    continue
                t_val, p_val, t_qc, t_state, is_adj = accepted

                pres_dbar, depth_m, depth_method = resolve_observation_depth(p_val, None, lat)
                if depth_m is None:
                    qc_stats["rejected_nan"] += 1
                    continue
                if depth_min_m is not None and depth_m < depth_min_m:
                    qc_stats["excluded_depth"] += 1
                    continue
                if depth_max_m is not None and depth_m > depth_max_m:
                    qc_stats["excluded_depth"] += 1
                    continue

                dedup_key = (plat, cyc, round(float(pres_dbar), 2))
                if dedup_key in seen_keys:
                    qc_stats["rejected_dup"] += 1
                    continue
                seen_keys.add(dedup_key)

                sal_val = float(psal_adj[i]) if math.isfinite(float(psal_adj[i])) else None
                sal_qc = _normalize_qc_flag(psal_adj_qc_arr[i]) if sal_val is not None else None
                if sal_qc not in qc_allow:
                    sal_val = None

                qc_stats["accepted"] += 1
                if is_adj:
                    qc_stats["adjusted_count"] += 1
                else:
                    qc_stats["raw_count"] += 1

                all_obs.append(
                    PointProfileObservation(
                        observation_id=f"argo:{plat}:{cyc or 0}:{i}",
                        source_system=SourceSystem.ARGO,
                        platform_or_station_id=plat,
                        wmo_platform_code=plat if plat.isdigit() else None,
                        cycle_number=cyc,
                        timestamp_utc=ts,
                        latitude=round(lat, 5),
                        longitude=round(lon, 5),
                        pressure_dbar=round(float(pres_dbar), 3),
                        depth_m=depth_m,
                        depth_method=depth_method,
                        variable_name="temp_adjusted" if is_adj else "temp",
                        value=round(t_val, 4),
                        units="degree_Celsius",
                        qc_flag=t_qc,
                        qc_state=t_state.value,
                        data_mode=dmode,
                        is_adjusted=is_adj,
                        salinity_psu=round(sal_val, 4) if sal_val is not None else None,
                        salinity_qc_flag=sal_qc,
                        source_file=filename,
                        source_sha256=file_sha,
                    )
                )

    def _parse_gdac_profile(
        self,
        ds: xr.Dataset,
        filename: str,
        file_sha: str,
        qc_allow: Set[str],
        allow_raw_fallback: bool,
        depth_min_m: Optional[float],
        depth_max_m: Optional[float],
        seen_keys: Set[Tuple[str, Optional[int], float]],
        all_obs: List[PointProfileObservation],
        qc_stats: Dict[str, Any],
    ) -> None:
        from oceanx.oceanx_engine.representation.depth import resolve_observation_depth

        n_prof = int(ds.sizes["N_PROF"])
        n_levels = int(ds.sizes["N_LEVELS"])

        for p_idx in range(n_prof):
            plat = _decode_scalar(ds["PLATFORM_NUMBER"].values[p_idx]) if "PLATFORM_NUMBER" in ds else f"unknown_{p_idx}"
            cyc_raw = ds["CYCLE_NUMBER"].values[p_idx] if "CYCLE_NUMBER" in ds else None
            cyc = int(round(float(cyc_raw))) if cyc_raw is not None and math.isfinite(float(cyc_raw)) else None
            ts = _to_iso_utc(ds["JULD"].values[p_idx]) if "JULD" in ds else None
            lat = float(ds["LATITUDE"].values[p_idx])
            lon = float(ds["LONGITUDE"].values[p_idx])
            pos_qc_raw = ds["POSITION_QC"].values[p_idx] if "POSITION_QC" in ds else None
            pos_state = classify_qc_flag(pos_qc_raw)
            pos_qc = _normalize_qc_flag(pos_qc_raw) if "POSITION_QC" in ds else None
            dmode = (_decode_scalar(ds["DATA_MODE"].values[p_idx]) or "R").upper()[:1] if "DATA_MODE" in ds else "R"
            qc_stats["data_mode_counts"][dmode] = qc_stats["data_mode_counts"].get(dmode, 0) + n_levels

            if ts is None or not (math.isfinite(lat) and math.isfinite(lon)):
                qc_stats["total_raw"] += n_levels
                qc_stats["rejected_nan"] += n_levels
                continue
            # Only a documented rejection disqualifies the profile's position.
            if pos_state is QCState.REJECTED_DOCUMENTED:
                qc_stats["total_raw"] += n_levels
                qc_stats["rejected_qc"] += n_levels
                continue

            pres_raw = np.asarray(ds["PRES"].values[p_idx], dtype=float)
            temp_raw = np.asarray(ds["TEMP"].values[p_idx], dtype=float)
            pres_qc = ds["PRES_QC"].values[p_idx] if "PRES_QC" in ds else None
            pres_adj_qc = ds["PRES_ADJUSTED_QC"].values[p_idx] if "PRES_ADJUSTED_QC" in ds else None
            temp_qc = ds["TEMP_QC"].values[p_idx] if "TEMP_QC" in ds else np.full(n_levels, "9")
            pres_adj = np.asarray(ds["PRES_ADJUSTED"].values[p_idx], dtype=float) if "PRES_ADJUSTED" in ds else np.full(n_levels, np.nan)
            temp_adj = np.asarray(ds["TEMP_ADJUSTED"].values[p_idx], dtype=float) if "TEMP_ADJUSTED" in ds else np.full(n_levels, np.nan)
            temp_adj_qc = ds["TEMP_ADJUSTED_QC"].values[p_idx] if "TEMP_ADJUSTED_QC" in ds else np.full(n_levels, "9")
            psal_adj = np.asarray(ds["PSAL_ADJUSTED"].values[p_idx], dtype=float) if "PSAL_ADJUSTED" in ds else np.full(n_levels, np.nan)
            psal_adj_qc = ds["PSAL_ADJUSTED_QC"].values[p_idx] if "PSAL_ADJUSTED_QC" in ds else np.full(n_levels, "9")

            for i in range(n_levels):
                qc_stats["total_raw"] += 1
                accepted = _accept_level(
                    _RawLevel(
                        temp=float(temp_raw[i]),
                        temp_flag=temp_qc[i],
                        temp_adjusted=float(temp_adj[i]),
                        temp_adjusted_flag=temp_adj_qc[i],
                        pres=float(pres_raw[i]),
                        pres_flag=None if pres_qc is None else pres_qc[i],
                        pres_adjusted=float(pres_adj[i]),
                        pres_adjusted_flag=None if pres_adj_qc is None else pres_adj_qc[i],
                    ),
                    qc_allow=qc_allow,
                    allow_raw_fallback=allow_raw_fallback,
                    qc_stats=qc_stats,
                )
                if accepted is None:
                    continue
                t_val, p_val, t_qc, t_state, is_adj = accepted

                pres_dbar, depth_m, depth_method = resolve_observation_depth(p_val, None, lat)
                if depth_m is None:
                    qc_stats["rejected_nan"] += 1
                    continue
                if depth_min_m is not None and depth_m < depth_min_m:
                    qc_stats["excluded_depth"] += 1
                    continue
                if depth_max_m is not None and depth_m > depth_max_m:
                    qc_stats["excluded_depth"] += 1
                    continue

                dedup_key = (plat, cyc, round(float(pres_dbar), 2))
                if dedup_key in seen_keys:
                    qc_stats["rejected_dup"] += 1
                    continue
                seen_keys.add(dedup_key)

                qc_stats["accepted"] += 1
                if is_adj:
                    qc_stats["adjusted_count"] += 1
                else:
                    qc_stats["raw_count"] += 1

                sal_val = float(psal_adj[i]) if math.isfinite(float(psal_adj[i])) else None
                sal_qc = _normalize_qc_flag(psal_adj_qc[i]) if sal_val is not None else None
                if sal_qc not in qc_allow:
                    sal_val = None

                all_obs.append(
                    PointProfileObservation(
                        observation_id=f"argo:{plat}:{cyc or 0}:{i}",
                        source_system=SourceSystem.ARGO,
                        platform_or_station_id=plat,
                        wmo_platform_code=plat if plat.isdigit() else None,
                        cycle_number=cyc,
                        timestamp_utc=ts,
                        latitude=round(lat, 5),
                        longitude=round(lon, 5),
                        pressure_dbar=round(float(pres_dbar), 3),
                        depth_m=depth_m,
                        depth_method=depth_method,
                        variable_name="temp_adjusted" if is_adj else "temp",
                        value=round(t_val, 4),
                        units="degree_Celsius",
                        qc_flag=t_qc,
                        qc_state=t_state.value,
                        data_mode=dmode,
                        is_adjusted=is_adj,
                        salinity_psu=round(sal_val, 4) if sal_val is not None else None,
                        salinity_qc_flag=sal_qc,
                        source_file=filename,
                        source_sha256=file_sha,
                    )
                )

    def _build_dataset_record(
        self,
        all_obs: List[PointProfileObservation],
        qc_stats: Dict[str, Any],
        qc_allow: Set[str],
        allow_raw_fallback: bool,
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
        pressures = [o.pressure_dbar for o in all_obs if o.pressure_dbar is not None]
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

        # Group profiles by (platform, cycle, timestamp)
        by_prof: Dict[str, List[PointProfileObservation]] = {}
        by_plat: Dict[str, List[PointProfileObservation]] = {}
        for o in all_obs:
            pkey = f"{o.platform_or_station_id}:{o.cycle_number if o.cycle_number is not None else o.timestamp_utc[:10]}"
            by_prof.setdefault(pkey, []).append(o)
            by_plat.setdefault(o.platform_or_station_id, []).append(o)

        profile_summaries: List[SourceProfileSummary] = []
        for pkey, items in sorted(by_prof.items()):
            p_depths = [x.depth_m for x in items if x.depth_m is not None]
            surf_vals = [x.value for x in items if x.depth_m is not None and x.depth_m <= 5.0]
            all_vals = [x.value for x in items]
            first = items[0]
            profile_summaries.append(
                SourceProfileSummary(
                    profile_key=pkey,
                    platform_or_station_id=first.platform_or_station_id,
                    cycle_number=first.cycle_number,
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

        station_summaries: List[SourceStationSummary] = []
        for plat, items in sorted(by_plat.items()):
            p_depths = sorted({round(x.depth_m, 1) for x in items if x.depth_m is not None})
            surf_vals = [x.value for x in items if x.depth_m is not None and x.depth_m <= 5.0]
            p_times = sorted(x.timestamp_utc for x in items)
            station_summaries.append(
                SourceStationSummary(
                    platform_or_station_id=plat,
                    wmo_platform_code=plat if plat.isdigit() else None,
                    source_system=SourceSystem.ARGO,
                    latitude=items[-1].latitude,
                    longitude=items[-1].longitude,
                    in_requested_bbox=any(_in_bbox(x) for x in items),
                    available_depths_m=p_depths[:30],
                    start_utc=p_times[0] if p_times else None,
                    end_utc=p_times[-1] if p_times else None,
                    total_measurements=len(items),
                    valid_measurements=len(items),
                    mean_surface_temp_degC=round(float(np.mean(surf_vals)), 4) if surf_vals else None,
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
        if accepted == 0:
            warnings.append("No ARGO measurements survived quality-control and bounds filtering.")
        if qc_stats["data_mode_counts"].get("R", 0) > 0:
            warnings.append(
                f"Includes {qc_stats['data_mode_counts']['R']} raw level(s) in real-time ('R') mode."
            )

        pressure_qc = qc_stats["pressure_qc"]
        unverified_pressure = pressure_qc["unavailable"] + pressure_qc["no_decision"]
        if unverified_pressure > 0:
            warnings.append(
                f"{unverified_pressure} level(s) that passed temperature QC have no pressure QC decision; "
                "they are kept, but their pressure and derived depth are unverified."
            )
        pressure_note = "pressure_qc: " + ", ".join(f"{key}={count}" for key, count in pressure_qc.items())

        temp_spec = SourceVariableSpec(
            name="temp_adjusted",
            standard_name="sea_water_temperature",
            canonical_quantity="temperature",
            units="degree_Celsius",
            is_adjusted=True,
            qc_variable="temp_adjusted_qc / temp_qc",
            notes="ARGO in-situ temperature along drifting vertical pressure profiles (preferring delayed/adjusted mode).",
        )
        return SourceDatasetRecord(
            source_dataset_id=f"argo_{variant_sig[:12]}",
            source_system=SourceSystem.ARGO,
            dataset_label=dataset_label,
            observation_geometry=ObservationGeometry.LAGRANGIAN_PROFILE,
            variables=[
                temp_spec,
                SourceVariableSpec(
                    name="pres_adjusted",
                    standard_name="sea_water_pressure",
                    canonical_quantity="pressure",
                    units="decibar",
                    is_adjusted=True,
                    qc_variable="pres_adjusted_qc / pres_qc",
                ),
            ],
            primary_variable=temp_spec,
            depth_range=DepthRange(
                min_depth_m=round(min_d, 3) if min_d is not None else None,
                max_depth_m=round(max_d, 3) if max_d is not None else None,
                min_pressure_dbar=round(min(pressures), 3) if pressures else None,
                max_pressure_dbar=round(max(pressures), 3) if pressures else None,
                depth_scope=depth_scope,
                depth_derivation_method="saunders_fofonoff_1976",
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
                expected_nominal_cadence="irregular (~10-day profiling cycle per float)",
                mean_observations_per_day=round(len(all_obs) / unique_dates, 2) if unique_dates > 0 else None,
            ),
            qc_accounting=QCAccounting(
                qc_standard="Argo Reference Table 2",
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
                adjusted_preferred=True,
                adjusted_measurement_count=qc_stats["adjusted_count"],
                raw_fallback_measurement_count=qc_stats["raw_count"],
            ),
            profile_count=len(profile_summaries),
            platform_or_station_count=len(station_summaries),
            vertical_bins=summarize_vertical_bins(all_obs),
            station_summaries=station_summaries,
            profile_summaries=profile_summaries,
            provenance=SourceProvenanceRecord(
                source_system=SourceSystem.ARGO,
                provider="Ifremer / Global Argo Data Assembly Centre (GDAC)",
                dataset_name="ArgoFloats Core Temperature & Salinity Profiles",
                endpoint_url=endpoint_url,
                cached_files=cached_file_meta,
                combined_sha256=combined_sha,
                notes=[*extra_notes, pressure_note],
            ),
            warnings=warnings,
        )
