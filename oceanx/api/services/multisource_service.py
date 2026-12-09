"""
Multisource Ocean Evidence Service.

Orchestrates ARGO, RAMA/BOBOA, and NOAA OISST dataset discovery, ingestion,
depth slicing, compatibility evaluation, non-inferential colocation diagnostics,
and honest experiment capability planning without conflating heterogeneous
observing systems or bypassing OceanX's statistical methodology gates.
"""

import json
import logging
import math
import os
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional
import netCDF4
import numpy as np
import pandas as pd

from oceanx.oceanx_engine.config.settings import get_cache_dir, get_data_dir, resolve_sources_dir, settings
from oceanx.oceanx_engine.ingestion.argo import ArgoIngestor
from oceanx.oceanx_engine.ingestion.netcdf_lock import NETCDF_IO_LOCK
from oceanx.oceanx_engine.ingestion.compatibility import (
    describe_noaa_oisst_source_record,
    evaluate_source_compatibility,
)
from oceanx.oceanx_engine.ingestion.multisource_cache import (
    MultisourceCache,
    MultisourceSecurityError,
    reject_network_or_device_path,
    validate_multisource_tenant_id,
)
from oceanx.oceanx_engine.ingestion.rama import RamaIngestor
from oceanx.oceanx_engine.ingestion.sources_contracts import (
    CompatibilityReport,
    ObservationGeometry,
    PointProfileObservation,
    SourceCatalogEntry,
    SourceDatasetRecord,
    SourceSystem,
)
from oceanx.oceanx_engine.orchestration.multisource_store import MultisourceStore
from oceanx.oceanx_engine.representation.depth import filter_observations_by_depth_window

logger = logging.getLogger(__name__)

NOAA_BASELINE_ID = "noaa_oisst_v21_bob"


class MultisourceService:
    """Application service for multisource oceanographic ingestion & compatibility."""

    def __init__(
        self,
        data_dir: Optional[Path] = None,
        cache_dir: Optional[Path] = None,
        read_only: bool = False,
        sources_dir: Optional[Path] = None,
    ):
        self.data_dir = Path(data_dir) if data_dir is not None else get_data_dir()
        if cache_dir is not None:
            self.cache_dir = Path(cache_dir)
        elif data_dir is not None:
            self.cache_dir = self.data_dir / "cache"
        else:
            self.cache_dir = get_cache_dir()
        self.sources_dir = resolve_sources_dir(sources_dir=sources_dir, data_dir=data_dir)
        self.read_only = read_only
        self.store = MultisourceStore(sources_dir=self.sources_dir, read_only=read_only)
        self._tenant_ingestors_lock = threading.Lock()
        self._tenant_argo_ingestors: Dict[str, ArgoIngestor] = {}
        self._tenant_rama_ingestors: Dict[str, RamaIngestor] = {}
        if not read_only:
            self.argo_ingestor = ArgoIngestor(
                cache=MultisourceCache("argo", cache_dir=self.sources_dir / "argo")
            )
            self.rama_ingestor = RamaIngestor(
                cache=MultisourceCache("rama", cache_dir=self.sources_dir / "rama")
            )
        else:
            self.argo_ingestor = None  # type: ignore[assignment]
            self.rama_ingestor = None  # type: ignore[assignment]

    def _get_tenant_argo_ingestor(self, valid_tenant: str) -> ArgoIngestor:
        if self.read_only:
            raise PermissionError("MultisourceService is read-only and cannot perform ingestion.")
        with self._tenant_ingestors_lock:
            ing = self._tenant_argo_ingestors.get(valid_tenant)
            if ing is None:
                cache = MultisourceCache(
                    "argo",
                    cache_dir=self.sources_dir / "tenants" / valid_tenant / "argo",
                    tenant_id=valid_tenant,
                )
                ing = ArgoIngestor(cache=cache)
                self._tenant_argo_ingestors[valid_tenant] = ing
            return ing

    def _get_tenant_rama_ingestor(self, valid_tenant: str) -> RamaIngestor:
        if self.read_only:
            raise PermissionError("MultisourceService is read-only and cannot perform ingestion.")
        with self._tenant_ingestors_lock:
            ing = self._tenant_rama_ingestors.get(valid_tenant)
            if ing is None:
                cache = MultisourceCache(
                    "rama",
                    cache_dir=self.sources_dir / "tenants" / valid_tenant / "rama",
                    tenant_id=valid_tenant,
                )
                ing = RamaIngestor(cache=cache)
                self._tenant_rama_ingestors[valid_tenant] = ing
            return ing

    def _is_legacy_manifested_cache_file(self, resolved_file: Path, valid_tenant: str) -> bool:
        """Return True if resolved_file is listed in a legacy shared source_cache_manifest.json without tenant ownership."""
        for sub in ("argo", "rama"):
            legacy_dir = (self.sources_dir / sub).resolve()
            norm_file = Path(os.path.normcase(str(resolved_file)))
            norm_legacy = Path(os.path.normcase(str(legacy_dir)))
            if not norm_file.is_relative_to(norm_legacy):
                continue
            mpath = legacy_dir / "source_cache_manifest.json"
            if not mpath.exists():
                continue
            try:
                manifest = json.loads(mpath.read_text(encoding="utf-8"))
                files_map = manifest.get("files") if isinstance(manifest, dict) else None
                if isinstance(files_map, dict):
                    entry = files_map.get(resolved_file.name)
                    if isinstance(entry, dict) and entry.get("tenant_id") != valid_tenant:
                        return True
            except Exception:
                # Fail closed on unreadable legacy cache manifest
                return True
        return False

    def _local_allowed_roots_for_tenant(self, valid_tenant: str, source_system: str, local_files: List[str]) -> List[Path]:
        """Validate caller paths and return strict tenant-scoped allowed roots for local ingestion."""
        from oceanx.api.security.auth import is_dev_mode_enabled

        tenant_root = (self.sources_dir / "tenants" / valid_tenant).resolve()
        records_root = (self.sources_dir / "records" / valid_tenant).resolve()
        legacy_source_root = (self.sources_dir / source_system).resolve()
        tenants_parent = (self.sources_dir / "tenants").resolve()
        records_parent = (self.sources_dir / "records").resolve()

        allowed_roots = [tenant_root, records_root, legacy_source_root]
        if is_dev_mode_enabled():
            allowed_roots.append(Path("scratch").resolve())

        for raw in local_files:
            raw_s = str(raw)
            if ".." in raw_s or "\x00" in raw_s:
                raise MultisourceSecurityError(f"Unsafe path traversal characters in local source path: {raw_s}")
            # Must precede resolve(): resolving a UNC path contacts the named host.
            reject_network_or_device_path(raw_s)
            resolved = Path(raw_s).resolve()
            norm_res = Path(os.path.normcase(str(resolved)))
            # Explicitly reject any other tenant's private trees
            if norm_res.is_relative_to(Path(os.path.normcase(str(tenants_parent)))) and not norm_res.is_relative_to(
                Path(os.path.normcase(str(tenant_root)))
            ):
                raise MultisourceSecurityError("Cross-tenant source path access denied.")
            if norm_res.is_relative_to(Path(os.path.normcase(str(records_parent)))) and not norm_res.is_relative_to(
                Path(os.path.normcase(str(records_root)))
            ):
                raise MultisourceSecurityError("Cross-tenant observation records path access denied.")
            if self._is_legacy_manifested_cache_file(resolved, valid_tenant):
                raise MultisourceSecurityError(
                    "Legacy shared cached source files cannot be accessed without matching tenant ownership."
                )
        return allowed_roots

    def _build_noaa_baseline_record(self) -> SourceDatasetRecord:
        nc_files = sorted(self.cache_dir.glob("oisst_bob_*.nc")) if self.cache_dir.exists() else []
        dates = []
        for f in nc_files:
            stem = f.stem.replace("oisst_bob_", "")
            if len(stem) == 8 and stem.isdigit():
                dates.append(f"{stem[:4]}-{stem[4:6]}-{stem[6:8]}")
        start_d = dates[0] if dates else settings.study_period.start_date
        end_d = dates[-1] if dates else settings.study_period.end_date
        return describe_noaa_oisst_source_record(
            dataset_id=NOAA_BASELINE_ID,
            start_date=start_d,
            end_date=end_d,
            lat_min=float(settings.bbox.lat_min),
            lat_max=float(settings.bbox.lat_max),
            lon_min=float(settings.bbox.lon_min),
            lon_max=float(settings.bbox.lon_max),
            total_valid_dates=len(dates),
        )

    def get_source_catalog(self) -> List[SourceCatalogEntry]:
        """Return official observing system catalog entries with honest live availability notes."""
        return [
            SourceCatalogEntry(
                source_system=SourceSystem.NOAA_OISST,
                display_name="NOAA Daily OISST v2.1 (AVHRR-only)",
                provider="NOAA NCEI",
                observation_geometry=ObservationGeometry.GRIDDED_2D,
                availability_status="ACTIVE",
                primary_endpoint="https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/",
                variables=["sst", "anom", "err", "ice"],
                depth_capability="Surface (~0.2 m foundation/bulk SST on regular 0.25° daily grid)",
                spatial_coverage_note="Bay of Bengal (5°–15°N, 80°–90°E) local verified NetCDF archive",
                temporal_coverage_note="2021-01-01 to 2025-12-31 (1,826 daily files)",
                known_limitations=[
                    "Satellite L4 OI smoothing attenuates fine sub-grid frontal extremes.",
                    "Represents nominal ~0.2 m bulk SST, not arbitrary subsurface depth.",
                ],
            ),
            SourceCatalogEntry(
                source_system=SourceSystem.ARGO,
                display_name="ARGO Profiling Floats (Core T/S)",
                provider="Ifremer / Global Argo Data Assembly Centre (GDAC)",
                observation_geometry=ObservationGeometry.LAGRANGIAN_PROFILE,
                availability_status="ACTIVE",
                primary_endpoint="https://erddap.ifremer.fr/erddap/tabledap/ArgoFloats",
                backup_endpoints=["https://data-argo.ifremer.fr/dac/"],
                variables=["temp_adjusted", "temp", "pres_adjusted", "pres", "psal_adjusted"],
                depth_capability="Full depth-resolved vertical profiles (0–2000 dbar / Saunders depth_m)",
                spatial_coverage_note="Active drifting floats inside Bay of Bengal (5°–15°N, 80°–90°E)",
                temporal_coverage_note="Multi-year near-real-time ('R'/'A') and delayed-mode ('D') cycles (~10-day repeat)",
                known_limitations=[
                    "Sparse irregular Lagrangian sampling (~10-day float cycle) violates continuous daily area-mean PMBB assumptions.",
                    "Requires strict QC Reference Table 2 filtering and pressure-to-depth provenance separation.",
                ],
            ),
            SourceCatalogEntry(
                source_system=SourceSystem.RAMA,
                display_name="PMEL OceanSITES RAMA Moorings & BOBOA (Bay of Bengal)",
                provider="NOAA PMEL / OceanSITES / GTMBA",
                observation_geometry=ObservationGeometry.FIXED_MOORING,
                availability_status="CONDITIONAL",
                primary_endpoint="https://data.pmel.noaa.gov/pmel/erddap/tabledap/rama_hourly_temp",
                backup_endpoints=[
                    "https://data.pmel.noaa.gov/pmel/erddap/tabledap/pmel_co2_moorings_ee12_e5fb_4537",
                ],
                variables=["TEMP", "TEMP_QC", "TEMP_DM", "SST", "SSS"],
                depth_capability="Depth-resolved mooring thermistors (1–500 m in rama_hourly_temp; ~1 m SST in BOBOA)",
                spatial_coverage_note=(
                    "PMEL OceanSITES `rama_hourly_temp` currently serves Tropical Indian Ocean moorings "
                    "(4°S–8°S, 65°E–80.5°E, outside Bay of Bengal); PMEL `BOBOA` sits at 15°N, 90°E inside Bay of Bengal."
                ),
                temporal_coverage_note="rama_hourly_temp: 2007–2025; BOBOA: 2013-11-24 to 2021-04-04",
                known_limitations=[
                    "NOAA `coastwatch.pfeg.noaa.gov` GTMBA ERDDAP host (`pmelTaoDyT`/`pmelTaoDySst`) currently times out, affecting Bay of Bengal RAMA 90°E array feeds.",
                    "Fixed single-point moorings cannot represent full regional area means and frequently exhibit telemetry gaps.",
                ],
            ),
        ]

    def list_datasets(self, tenant_id: str = "default_tenant") -> List[SourceDatasetRecord]:
        valid_tenant = validate_multisource_tenant_id(tenant_id)
        noaa = self._build_noaa_baseline_record()
        stored = self.store.list_source_datasets(tenant_id=valid_tenant)
        return [noaa] + stored

    def get_dataset(self, source_dataset_id: str, tenant_id: str = "default_tenant") -> SourceDatasetRecord:
        valid_tenant = validate_multisource_tenant_id(tenant_id)
        if source_dataset_id == NOAA_BASELINE_ID:
            return self._build_noaa_baseline_record()
        return self.store.get_source_dataset(source_dataset_id, tenant_id=valid_tenant)

    def ingest_argo(
        self,
        *,
        mode: str = "ifremer",
        start_date: str = "2024-01-01",
        end_date: str = "2024-01-31",
        lat_min: float = 5.0,
        lat_max: float = 15.0,
        lon_min: float = 80.0,
        lon_max: float = 90.0,
        depth_min_m: Optional[float] = None,
        depth_max_m: Optional[float] = None,
        allow_raw_fallback: bool = True,
        force_refresh: bool = False,
        local_files: Optional[List[str]] = None,
        dataset_label: Optional[str] = None,
        tenant_id: str = "default_tenant",
    ) -> SourceDatasetRecord:
        valid_tenant = validate_multisource_tenant_id(tenant_id)
        ingestor = self._get_tenant_argo_ingestor(valid_tenant)
        bbox = {"lat_min": lat_min, "lat_max": lat_max, "lon_min": lon_min, "lon_max": lon_max}
        if mode == "local":
            if not local_files:
                raise ValueError("local_files must be provided when mode='local'.")
            allowed_roots = self._local_allowed_roots_for_tenant(valid_tenant, "argo", local_files)
            record, observations = ingestor.ingest_netcdf_files(
                [Path(p) for p in local_files],
                requested_bbox=bbox,
                depth_min_m=depth_min_m,
                depth_max_m=depth_max_m,
                allow_raw_fallback=allow_raw_fallback,
                dataset_label=dataset_label,
                allowed_roots=allowed_roots,
            )
        elif mode == "ifremer":
            record, observations = ingestor.ingest_from_ifremer(
                start_date=start_date,
                end_date=end_date,
                lat_min=lat_min,
                lat_max=lat_max,
                lon_min=lon_min,
                lon_max=lon_max,
                depth_min_m=depth_min_m,
                depth_max_m=depth_max_m,
                allow_raw_fallback=allow_raw_fallback,
                force_refresh=force_refresh,
                dataset_label=dataset_label,
            )
        else:
            raise ValueError(f"Unsupported ARGO ingestion mode '{mode}'. Use 'ifremer' or 'local'.")
        return self.store.save_source_dataset(record, observations, tenant_id=valid_tenant)

    def ingest_rama(
        self,
        *,
        feed: str = "pmel_rama_hourly",
        start_date: str = "2024-01-01",
        end_date: str = "2024-01-31",
        site_code: Optional[str] = None,
        lat_min: float = 5.0,
        lat_max: float = 15.0,
        lon_min: float = 80.0,
        lon_max: float = 90.0,
        depth_min_m: Optional[float] = None,
        depth_max_m: Optional[float] = None,
        force_refresh: bool = False,
        local_files: Optional[List[str]] = None,
        dataset_label: Optional[str] = None,
        tenant_id: str = "default_tenant",
    ) -> SourceDatasetRecord:
        valid_tenant = validate_multisource_tenant_id(tenant_id)
        ingestor = self._get_tenant_rama_ingestor(valid_tenant)
        bbox = {"lat_min": lat_min, "lat_max": lat_max, "lon_min": lon_min, "lon_max": lon_max}
        if feed == "local":
            if not local_files:
                raise ValueError("local_files must be provided when feed='local'.")
            allowed_roots = self._local_allowed_roots_for_tenant(valid_tenant, "rama", local_files)
            record, observations = ingestor.ingest_netcdf_files(
                [Path(p) for p in local_files],
                requested_bbox=bbox,
                depth_min_m=depth_min_m,
                depth_max_m=depth_max_m,
                dataset_label=dataset_label,
                allowed_roots=allowed_roots,
            )
        elif feed == "pmel_rama_hourly":
            record, observations = ingestor.ingest_rama_hourly_from_pmel(
                start_date=start_date,
                end_date=end_date,
                site_code=site_code,
                requested_bbox=bbox,
                depth_min_m=depth_min_m,
                depth_max_m=depth_max_m,
                force_refresh=force_refresh,
                dataset_label=dataset_label,
            )
        elif feed == "pmel_boboa":
            record, observations = ingestor.ingest_boboa_from_pmel(
                start_date=start_date,
                end_date=end_date,
                requested_bbox=bbox,
                force_refresh=force_refresh,
                dataset_label=dataset_label,
            )
        else:
            raise ValueError(f"Unsupported RAMA feed '{feed}'. Use 'pmel_rama_hourly', 'pmel_boboa', or 'local'.")
        return self.store.save_source_dataset(record, observations, tenant_id=valid_tenant)

    def get_observations(
        self,
        source_dataset_id: str,
        *,
        tenant_id: str = "default_tenant",
        min_depth_m: Optional[float] = None,
        max_depth_m: Optional[float] = None,
        limit: int = 1000,
    ) -> Dict[str, Any]:
        valid_tenant = validate_multisource_tenant_id(tenant_id)
        if source_dataset_id == NOAA_BASELINE_ID:
            raise ValueError("NOAA OISST gridded data is queried via /api/v1/dataset/grid-sample rather than point profiles.")
        record = self.store.get_source_dataset(source_dataset_id, tenant_id=valid_tenant)
        obs = self.store.load_observations(source_dataset_id, tenant_id=valid_tenant)
        if min_depth_m is not None or max_depth_m is not None:
            d0 = 0.0 if min_depth_m is None else float(min_depth_m)
            d1 = 1e6 if max_depth_m is None else float(max_depth_m)
            obs = filter_observations_by_depth_window(obs, min_depth_m=d0, max_depth_m=d1, inclusive_upper=True)
        total = len(obs)
        return {
            "source_dataset_id": source_dataset_id,
            "source_system": record.source_system.value,
            "total_matching": total,
            "returned_count": min(total, limit),
            "observations": [o.model_dump() for o in obs[:limit]],
            "vertical_bins": [v.model_dump() for v in record.vertical_bins],
            "station_summaries": [s.model_dump() for s in record.station_summaries],
            "profile_summaries": [p.model_dump() for p in record.profile_summaries[:200]],
        }

    def _compute_colocated_diagnostic(
        self,
        insitu_record: SourceDatasetRecord,
        insitu_obs: List[PointProfileObservation],
        near_surface_max_depth_m: float = 5.0,
    ) -> Dict[str, Any]:
        """
        Compute a strictly NON-INFERENTIAL point-to-grid nearest-cell colocation summary
        against local cached NOAA OISST daily files for surface (<= near_surface_max_depth_m) records.
        Never performs spatial interpolation or cross-sensor statistical inference.
        """
        surface_obs = [
            o for o in insitu_obs
            if o.depth_m is not None
            and o.depth_m <= near_surface_max_depth_m
            and settings.bbox.lat_min <= o.latitude <= settings.bbox.lat_max
            and settings.bbox.lon_min <= o.longitude <= settings.bbox.lon_max
        ]
        if not surface_obs:
            return {
                "colocated_pairs": 0,
                "status": "NO_SURFACE_OVERLAP",
                "note": (
                    f"Zero Bay of Bengal near-surface (<= {near_surface_max_depth_m} m) observations available for co-location."
                ),
            }

        by_date: Dict[str, List[PointProfileObservation]] = {}
        for o in surface_obs:
            by_date.setdefault(o.timestamp_utc[:10], []).append(o)

        diffs: List[float] = []
        matched_dates = 0
        sample_pairs: List[Dict[str, Any]] = []
        for date_str, items in sorted(by_date.items()):
            ymd = date_str.replace("-", "")
            nc_path = self.cache_dir / f"oisst_bob_{ymd}.nc"
            if not nc_path.exists():
                continue
            try:
                with NETCDF_IO_LOCK, netCDF4.Dataset(str(nc_path), "r") as ncf:
                    matched_dates += 1
                    lats = np.asarray(ncf.variables["lat"][:])
                    lons = np.asarray(ncf.variables["lon"][:])
                    sst_var = ncf.variables["sst"]
                    raw_sst = sst_var[:]
                    sst_arr = np.asarray(
                        raw_sst.filled(np.nan) if np.ma.isMaskedArray(raw_sst) else raw_sst,
                        dtype=np.float64,
                    )
                    dims = list(sst_var.dimensions)
                    if "lat" in dims and "lon" in dims:
                        lat_axis = dims.index("lat")
                        lon_axis = dims.index("lon")
                        slices = tuple(
                            slice(None) if idx in (lat_axis, lon_axis) else 0
                            for idx in range(sst_arr.ndim)
                        )
                        sst_2d = np.atleast_2d(np.asarray(sst_arr[slices], dtype=np.float64))
                        if lat_axis > lon_axis and sst_2d.ndim == 2:
                            sst_2d = sst_2d.T
                    else:
                        sst_2d = np.atleast_2d(np.squeeze(sst_arr))

                    lon_min = float(lons.min())
                    target_lats = [o.latitude for o in items]
                    target_lons = [
                        o.longitude + 360.0 if lon_min > 180.0 and o.longitude < 0 else o.longitude
                        for o in items
                    ]

                    try:
                        li_list = pd.Index(lats).get_indexer(target_lats, method="nearest")
                        lj_list = pd.Index(lons).get_indexer(target_lons, method="nearest")
                    except (ValueError, TypeError):
                        li_list = np.array([int(np.argmin(np.abs(lats - lt))) for lt in target_lats])
                        lj_list = np.array([int(np.argmin(np.abs(lons - ln))) for ln in target_lons])

                    for o, li, lj in zip(items, li_list, lj_list):
                        if int(li) < 0 or int(lj) < 0:
                            continue
                        sst_val = float(sst_2d[int(li), int(lj)])
                        if math.isfinite(sst_val):
                            diff = o.value - sst_val
                            diffs.append(diff)
                            if len(sample_pairs) < 25:
                                sample_pairs.append({
                                    "date": date_str,
                                    "platform_or_station_id": o.platform_or_station_id,
                                    "lat": o.latitude,
                                    "lon": o.longitude,
                                    "depth_m": o.depth_m,
                                    "insitu_temp_degC": round(o.value, 3),
                                    "noaa_oisst_degC": round(sst_val, 3),
                                    "diff_insitu_minus_noaa_degC": round(diff, 3),
                                })
            except Exception as exc:
                logger.warning(f"Failed colocation read on {nc_path.name}: {exc}")

        if not diffs:
            return {
                "colocated_pairs": 0,
                "matched_noaa_dates": matched_dates,
                "status": "NO_CACHED_NOAA_DATE_OVERLAP",
                "note": "No matching cached NOAA OISST daily NetCDF dates intersected valid near-surface points.",
            }

        arr = np.asarray(diffs, dtype=np.float64)
        return {
            "colocated_pairs": int(arr.size),
            "matched_noaa_dates": matched_dates,
            "near_surface_cutoff_m": near_surface_max_depth_m,
            "mean_diff_insitu_minus_noaa_degC": round(float(np.mean(arr)), 4),
            "rmse_degC": round(float(np.sqrt(np.mean(arr ** 2))), 4),
            "min_diff_degC": round(float(np.min(arr)), 4),
            "max_diff_degC": round(float(np.max(arr)), 4),
            "status": "DESCRIPTIVE_ONLY",
            "disclaimer": (
                "Descriptive nearest-0.25-deg colocation diagnostic ONLY (not statistical trend or TOST equivalence inference; "
                "near-surface depth up to 5m differs from NOAA OISST ~0.2m bulk SST)."
            ),
            "sample_pairs": sample_pairs,
        }

    def evaluate_compatibility(
        self,
        *,
        baseline_dataset_id: str,
        comparison_dataset_id: str,
        near_surface_max_depth_m: float = 5.0,
        tenant_id: str = "default_tenant",
        persist: bool = True,
    ) -> Dict[str, Any]:
        baseline = self.get_dataset(baseline_dataset_id, tenant_id=tenant_id)
        comparison = self.get_dataset(comparison_dataset_id, tenant_id=tenant_id)
        report: CompatibilityReport = evaluate_source_compatibility(
            baseline=baseline,
            comparison=comparison,
            near_surface_max_depth_m=near_surface_max_depth_m,
        )
        eval_id = (
            self.store.save_compatibility_report(report, tenant_id=tenant_id)
            if persist
            else "readonly_preview"
        )

        colocation: Optional[Dict[str, Any]] = None
        if baseline.source_dataset_id == NOAA_BASELINE_ID and comparison.source_dataset_id != NOAA_BASELINE_ID:
            obs = self.store.load_observations(comparison.source_dataset_id, tenant_id=tenant_id)
            colocation = self._compute_colocated_diagnostic(comparison, obs, near_surface_max_depth_m=near_surface_max_depth_m)
        elif comparison.source_dataset_id == NOAA_BASELINE_ID and baseline.source_dataset_id != NOAA_BASELINE_ID:
            obs = self.store.load_observations(baseline.source_dataset_id, tenant_id=tenant_id)
            colocation = self._compute_colocated_diagnostic(baseline, obs, near_surface_max_depth_m=near_surface_max_depth_m)

        return {
            "evaluation_id": eval_id,
            "report": report.model_dump(),
            "colocated_diagnostic": colocation,
        }

    def preview_multisource_experiment(
        self,
        *,
        baseline_dataset_id: str = NOAA_BASELINE_ID,
        candidate_dataset_ids: Optional[List[str]] = None,
        near_surface_max_depth_m: float = 5.0,
        include_source_removal: bool = True,
        tenant_id: str = "default_tenant",
        persist: bool = True,
    ) -> Dict[str, Any]:
        """
        Evaluate a multisource / source-removal / surface-vs-subsurface experiment plan.
        Explicitly separates SUPPORTED NOAA gridded stability runs from UNSUPPORTED
        cross-sensor statistical equivalence runs.
        """
        baseline = self.get_dataset(baseline_dataset_id, tenant_id=tenant_id)
        candidates = [cid for cid in (candidate_dataset_ids or []) if cid != baseline_dataset_id]
        assessments: List[Dict[str, Any]] = []
        for cid in candidates:
            assessments.append(
                self.evaluate_compatibility(
                    baseline_dataset_id=baseline_dataset_id,
                    comparison_dataset_id=cid,
                    near_surface_max_depth_m=near_surface_max_depth_m,
                    tenant_id=tenant_id,
                    persist=persist,
                )
            )

        return {
            "baseline_dataset_id": baseline.source_dataset_id,
            "baseline_execution_status": "SUPPORTED" if baseline.source_system == SourceSystem.NOAA_OISST else "DESCRIPTIVE_ONLY",
            "candidate_count": len(assessments),
            "include_source_removal": include_source_removal,
            "multisource_inference_policy": {
                "gridded_noaa_oisst_representations": "SUPPORTED (Model A HAC + MBB + TOST + Option A RSI via /api/v1/experiments)",
                "cross_sensor_stability_inference": "UNSUPPORTED (No approved estimator equates 0.25-deg L4 SST with Lagrangian floats or fixed moorings)",
                "source_addition_or_removal_tost": "UNSUPPORTED across distinct sensors; evaluated via compatibility matrix & descriptive colocation only",
                "subsurface_vs_surface_tost": "UNSUPPORTED (Physically non-comparable vertical regimes)",
            },
            "assessments": assessments,
        }
