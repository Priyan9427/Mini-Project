"""
Deterministic representation builder and provenance manifest generator.

Constructs, validates, and catalogs the five frozen scientific representations:
- REP_0: Daily, 0.25° (Baseline)
- REP_1: Weekly, 0.25° (Temporal Aggregation)
- REP_2: Monthly, 0.25° (Temporal Aggregation)
- REP_3: Daily, 0.50° (Spatial Coarsening)
- REP_4: Daily, 1.00° (Spatial Coarsening)

Ensures bit-for-bit reproducible representations, area conservation accounting,
RFC 8785 canonical manifest generation, and harmonic regression input preparation.
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
import xarray as xr

from oceanx.oceanx_engine.config.settings import StudyPeriod, settings
from oceanx.oceanx_engine.ingestion.validation import CoordinateError, ValidationError, VariableError
from oceanx.oceanx_engine.preprocessing.masks import (
    create_analysis_mask,
    create_geographic_ocean_mask,
    create_valid_sst_mask,
)
from oceanx.oceanx_engine.preprocessing.missing import verify_no_zero_filling
from oceanx.oceanx_engine.preprocessing.spatial import compute_spatial_mean
from oceanx.oceanx_engine.preprocessing.temporal import aggregate_temporal_resolution
from oceanx.oceanx_engine.representation.canonicalization import (
    compute_canonical_sha256,
    normalize_to_jcs,
)
from oceanx.oceanx_engine.representation.coarsening import coarsen_spatial_representation
from oceanx.oceanx_engine.representation.subdomain import (
    bboxes_equal,
    infer_grid_edge_bbox,
    validate_spatial_subdomain_bbox,
)
from oceanx.oceanx_engine.representation.contracts import (
    RepresentationConfig,
    RepresentationID,
    RepresentationManifest,
    RepresentationProvenance,
)
from oceanx.oceanx_engine.representation.sampling import (
    apply_sampling_density,
    format_sampling_rep_id,
)
from oceanx.oceanx_engine.representation.spherical import (
    EARTH_RADIUS_AUTHALIC_KM,
    compute_exact_grid_cell_areas,
)

logger = logging.getLogger(__name__)


# Authoritative Five Frozen Oceanographic Representations
FROZEN_REPRESENTATIONS: Dict[RepresentationID, RepresentationConfig] = {
    "REP_0": RepresentationConfig(
        id="REP_0",
        name="Baseline Daily 0.25°",
        temporal_resolution="daily",
        spatial_resolution=0.25,
        description="Baseline representation: daily temporal cadence on native 0.25° spatial grid.",
        min_valid_fraction=0.50,
    ),
    "REP_1": RepresentationConfig(
        id="REP_1",
        name="Aggregated Weekly 0.25°",
        temporal_resolution="weekly",
        spatial_resolution=0.25,
        description="Weekly temporal aggregation (ISO Monday-Sunday) on native 0.25° spatial grid.",
        min_valid_fraction=0.50,
    ),
    "REP_2": RepresentationConfig(
        id="REP_2",
        name="Aggregated Monthly 0.25°",
        temporal_resolution="monthly",
        spatial_resolution=0.25,
        description="Monthly temporal aggregation (calendar month) on native 0.25° spatial grid.",
        min_valid_fraction=0.50,
    ),
    "REP_3": RepresentationConfig(
        id="REP_3",
        name="Coarsened Daily 0.50°",
        temporal_resolution="daily",
        spatial_resolution=0.50,
        description="Daily temporal cadence spatially coarsened to 0.50° using exact spherical quadrangle area weighting.",
        min_valid_fraction=0.50,
    ),
    "REP_4": RepresentationConfig(
        id="REP_4",
        name="Coarsened Daily 1.00°",
        temporal_resolution="daily",
        spatial_resolution=1.00,
        description="Daily temporal cadence spatially coarsened to 1.00° using exact spherical quadrangle area weighting.",
        min_valid_fraction=0.50,
    ),
}


def attach_baseline_area_accounting(
    ds: xr.Dataset,
    r_e_km: float = EARTH_RADIUS_AUTHALIC_KM,
) -> xr.Dataset:
    """
    Enrich the 0.25° baseline dataset with exact spherical area fields so that all
    representations share an identical, typed area accounting contract.
    """
    out = ds.copy(deep=True)
    if "zlev" in out.dims:
        out = out.squeeze("zlev", drop=True)

    lats = out["lat"].values
    lons = out["lon"].values

    cell_areas = compute_exact_grid_cell_areas(lats, lons, resolution=0.25, r_e_km=r_e_km)
    out["cell_area_km2"] = cell_areas

    if "geographic_ocean_mask" not in out:
        out["geographic_ocean_mask"] = create_geographic_ocean_mask(out)

    geo_mask = out["geographic_ocean_mask"]

    # On native 0.25° binary mask, fractional ocean coverage is 1.0 (ocean) or 0.0 (land)
    f_ocean = geo_mask.astype(np.float64)
    f_ocean.name = "fractional_ocean_coverage"
    f_ocean.attrs = {
        "long_name": "Static fractional ocean area coverage",
        "units": "dimensionless",
        "description": "On native 0.25° grid, binary NOAA mask: 1.0 = ocean, 0.0 = land",
    }
    out["fractional_ocean_coverage"] = f_ocean

    eff_area = cell_areas * geo_mask.astype(np.float64)
    eff_area.name = "effective_ocean_area_km2"
    eff_area.attrs = {
        "long_name": "Static effective physical ocean area represented",
        "units": "km^2",
    }
    out["effective_ocean_area_km2"] = eff_area

    # Excluded coastal area on native grid is 0.0 (no fractional cell dropouts)
    ex_area = xr.DataArray(
        np.zeros_like(cell_areas.values),
        dims=("lat", "lon"),
        coords={"lat": lats, "lon": lons},
        name="excluded_coastal_area_km2",
        attrs={"long_name": "Ocean area excluded by geographic eligibility", "units": "km^2"},
    )
    out["excluded_coastal_area_km2"] = ex_area

    # If time dimension present, compute dynamic area fields
    if "time" in out.coords:
        if "valid_sst_mask" not in out:
            out["valid_sst_mask"] = create_valid_sst_mask(out)
        if "analysis_mask" not in out:
            out["analysis_mask"] = create_analysis_mask(geo_mask, out["valid_sst_mask"])

        # valid_ocean_area is cell_area where analysis_mask is True
        valid_area_3d = xr.where(out["analysis_mask"], cell_areas, 0.0)
        valid_area_3d.name = "valid_ocean_area_km2"
        valid_area_3d.attrs = {
            "long_name": "Time-dependent valid observed ocean area",
            "units": "km^2",
        }
        out["valid_ocean_area_km2"] = valid_area_3d

        # time_dependent_valid_fraction is 1.0 where valid, 0.0 where missing
        val_frac_3d = xr.where(geo_mask, out["valid_sst_mask"].astype(np.float64), 0.0)
        val_frac_3d.name = "time_dependent_valid_fraction"
        val_frac_3d.attrs = {
            "long_name": "Time-dependent fraction of effective ocean area observed",
            "units": "dimensionless",
        }
        out["time_dependent_valid_fraction"] = val_frac_3d

    # Attributes
    out.attrs["spatial_resolution"] = "0.25 degree"
    out.attrs["spatial_res_deg"] = 0.25
    out.attrs["total_geometric_area_km2"] = float(cell_areas.sum().values)
    out.attrs["total_effective_ocean_area_km2"] = float(eff_area.sum().values)
    out.attrs["total_admitted_ocean_area_km2"] = float(eff_area.sum().values)
    out.attrs["total_excluded_coastal_area_km2"] = 0.0

    return out


def slice_spatial_subdomain(
    ds: xr.Dataset,
    bbox: Dict[str, float],
) -> xr.Dataset:
    """Slice a gridded dataset to a cell-edge subdomain and refresh exact areas.

    The input dataset is never mutated. The returned dataset preserves the
    official NOAA land-sea mask and recomputes spherical cell areas, effective
    ocean area, and dynamic coverage fields for the restricted grid.
    """
    out = ds.copy(deep=True)
    if "zlev" in out.dims:
        out = out.squeeze("zlev", drop=True)

    lats = out["lat"].values
    if len(lats) == 0:
        raise CoordinateError("Dataset has empty 'lat' coordinate.")
    if lats[0] <= lats[-1]:
        lat_slice = slice(float(bbox["lat_min"]), float(bbox["lat_max"]))
    else:
        lat_slice = slice(float(bbox["lat_max"]), float(bbox["lat_min"]))
    lon_slice = slice(float(bbox["lon_min"]), float(bbox["lon_max"]))

    sub = out.sel(lat=lat_slice, lon=lon_slice).copy(deep=True)
    if sub.sizes.get("lat", 0) == 0 or sub.sizes.get("lon", 0) == 0:
        raise CoordinateError(f"Spatial subdomain slice {bbox} yielded zero grid cells.")

    return attach_baseline_area_accounting(sub)


def build_representation(
    baseline_ds: xr.Dataset,
    rep_id: RepresentationID,
    study_period: Optional[StudyPeriod] = None,
    config: Optional[RepresentationConfig] = None,
) -> xr.Dataset:
    """
    Construct a single oceanographic representation from the baseline 0.25 deg daily dataset.

    Parameters
    ----------
    baseline_ds : xr.Dataset
        Assembled 0.25 deg daily baseline dataset.
    rep_id : RepresentationID
        Representation identifier (e.g. 'REP_0'..'REP_4' or configured sampling ID).
    study_period : Optional[StudyPeriod]
        Study period for temporal aggregation bounds. Defaults to settings.study_period.
    config : Optional[RepresentationConfig]
        Explicit configuration override supporting arbitrary sampling densities or subsets.
    """
    if config is not None:
        cfg = config
    elif rep_id in FROZEN_REPRESENTATIONS:
        cfg = FROZEN_REPRESENTATIONS[rep_id]
    else:
        raise ValueError(
            f"Unknown representation '{rep_id}' without explicit config. "
            f"Known frozen representations: {list(FROZEN_REPRESENTATIONS.keys())}"
        )

    if study_period is None:
        study_period = settings.study_period

    logger.info(f"Building representation {cfg.id}: {cfg.name}...")

    source_grid_shape = (int(baseline_ds.sizes["lat"]), int(baseline_ds.sizes["lon"]))

    # Restrict geographic support before area accounting so every downstream
    # transformation sees correctly recomputed subdomain areas.
    if cfg.bounding_box is not None:
        source_bbox = infer_grid_edge_bbox(
            baseline_ds["lat"].values,
            baseline_ds["lon"].values,
        )
        if bboxes_equal(cfg.bounding_box, source_bbox):
            enriched_baseline = attach_baseline_area_accounting(baseline_ds)
        else:
            validate_spatial_subdomain_bbox(cfg.bounding_box, source_bbox)
            enriched_baseline = slice_spatial_subdomain(baseline_ds, cfg.bounding_box)
    else:
        enriched_baseline = attach_baseline_area_accounting(baseline_ds)

    is_sampled = cfg.sampling_density is not None and float(cfg.sampling_density) < 1.0 - 1e-12
    is_temporal = cfg.temporal_resolution in ("weekly", "monthly")
    is_coarse = float(cfg.spatial_resolution) > 0.25 + 1e-6

    def _apply_temporal(src_ds: xr.Dataset) -> xr.Dataset:
        target_freq = cfg.temporal_resolution
        static_var_names = [
            "cell_area_km2",
            "fractional_ocean_coverage",
            "effective_ocean_area_km2",
            "geographic_ocean_mask",
            "excluded_coastal_area_km2",
        ]
        static_vars = {v: src_ds[v].copy(deep=True) for v in static_var_names if v in src_ds}
        time_ds = src_ds.drop_vars(
            [v for v in ["valid_sst_mask", "analysis_mask", "time_dependent_valid_fraction", "valid_ocean_area_km2"] if v in src_ds]
        )
        out_ds = aggregate_temporal_resolution(
            time_ds,
            target_freq=target_freq,
            study_period=study_period,
            min_valid_frac=cfg.min_valid_fraction,
        )
        for v_name, v_da in static_vars.items():
            out_ds[v_name] = v_da
        geo_mask = out_ds["geographic_ocean_mask"]
        valid_sst_mask = create_valid_sst_mask(out_ds)
        analysis_msk = create_analysis_mask(geo_mask, valid_sst_mask)
        out_ds["valid_sst_mask"] = valid_sst_mask
        out_ds["analysis_mask"] = analysis_msk
        cell_areas = out_ds["cell_area_km2"]
        valid_area_3d = xr.where(analysis_msk, cell_areas, 0.0)
        valid_area_3d.name = "valid_ocean_area_km2"
        valid_area_3d.attrs = {"long_name": "Time-dependent valid observed ocean area", "units": "km^2"}
        out_ds["valid_ocean_area_km2"] = valid_area_3d
        val_frac_3d = xr.where(geo_mask, valid_sst_mask.astype(np.float64), 0.0)
        val_frac_3d.name = "time_dependent_valid_fraction"
        val_frac_3d.attrs = {"long_name": "Time-dependent fraction of effective ocean area observed", "units": "dimensionless"}
        out_ds["time_dependent_valid_fraction"] = val_frac_3d
        return out_ds

    if (1 if is_sampled else 0) + (1 if is_temporal else 0) + (1 if is_coarse else 0) >= 2:
        # Multidimensional controlled combination path
        rep_ds = enriched_baseline
        if is_sampled:
            rep_ds = apply_sampling_density(
                rep_ds,
                density=float(cfg.sampling_density),
                strategy=cfg.sampling_strategy if cfg.sampling_strategy and cfg.sampling_strategy != "full" else "stratified_observation",  # type: ignore[arg-type]
                seed=42 if cfg.sampling_seed is None else int(cfg.sampling_seed),
                rep_id=cfg.id,
            )
        if is_coarse:
            rep_ds = coarsen_spatial_representation(
                rep_ds,
                target_res=float(cfg.spatial_resolution),
                min_valid_fraction=cfg.min_valid_fraction,
            )
        if is_temporal:
            rep_ds = _apply_temporal(rep_ds)
        rep_ds.attrs["representation_id"] = cfg.id
        rep_ds.attrs["representation_name"] = cfg.name
        rep_ds.attrs["representation_description"] = cfg.description
        rep_ds.attrs["dimension_role"] = cfg.dimension_role or "multidimensional"
        rep_ds.attrs["temporal_resolution"] = cfg.temporal_resolution
        rep_ds.attrs["spatial_resolution"] = f"{float(cfg.spatial_resolution):.2f} degree"
        rep_ds.attrs["spatial_res_deg"] = float(cfg.spatial_resolution)
    elif is_sampled:
        rep_ds = apply_sampling_density(
            enriched_baseline,
            density=float(cfg.sampling_density),
            strategy=cfg.sampling_strategy if cfg.sampling_strategy and cfg.sampling_strategy != "full" else "stratified_observation",  # type: ignore[arg-type]
            seed=42 if cfg.sampling_seed is None else int(cfg.sampling_seed),
            rep_id=cfg.id,
        )
        rep_ds.attrs["representation_name"] = cfg.name
        rep_ds.attrs["representation_description"] = cfg.description
        rep_ds.attrs["dimension_role"] = cfg.dimension_role or "sampling_density"
    elif is_temporal and not is_coarse:
        # Temporal aggregation: weekly or monthly on 0.25 deg grid
        rep_ds = _apply_temporal(enriched_baseline)

        # Metadata attributes
        rep_ds.attrs["representation_id"] = cfg.id
        rep_ds.attrs["representation_name"] = cfg.name
        rep_ds.attrs["representation_description"] = cfg.description
        rep_ds.attrs["dimension_role"] = cfg.dimension_role or "temporal_resolution"
        rep_ds.attrs["temporal_resolution"] = cfg.temporal_resolution
        rep_ds.attrs["spatial_resolution"] = "0.25 degree"
        rep_ds.attrs["spatial_res_deg"] = 0.25
    elif is_coarse:
        # Spatial coarsening: daily 0.50 deg or 1.00 deg
        target_res = float(cfg.spatial_resolution)
        coarsened = coarsen_spatial_representation(
            enriched_baseline,
            target_res=target_res,
            min_valid_fraction=cfg.min_valid_fraction,
        )

        rep_ds = coarsened
        rep_ds.attrs["representation_id"] = cfg.id
        rep_ds.attrs["representation_name"] = cfg.name
        rep_ds.attrs["representation_description"] = cfg.description
        rep_ds.attrs["dimension_role"] = cfg.dimension_role or "spatial_resolution"
        rep_ds.attrs["temporal_resolution"] = "daily"
    else:
        # Baseline representation: daily 0.25 deg
        rep_ds = enriched_baseline.copy(deep=True)
        rep_ds.attrs["representation_id"] = cfg.id
        rep_ds.attrs["representation_name"] = cfg.name
        rep_ds.attrs["representation_description"] = cfg.description
        rep_ds.attrs["dimension_role"] = cfg.dimension_role or "baseline"
        rep_ds.attrs["temporal_resolution"] = "daily"
        rep_ds.attrs["spatial_resolution"] = "0.25 degree"
        rep_ds.attrs["spatial_res_deg"] = 0.25

    resulting_grid_shape = (int(rep_ds.sizes["lat"]), int(rep_ds.sizes["lon"]))
    rep_ds.attrs["source_grid_shape"] = source_grid_shape
    rep_ds.attrs["resulting_grid_shape"] = resulting_grid_shape
    if "geographic_ocean_mask" in rep_ds:
        geo_bool = rep_ds["geographic_ocean_mask"].values.astype(bool)
        rep_ds.attrs["eligible_ocean_cells"] = int(np.sum(geo_bool))
        if "sst" in rep_ds:
            rep_ds.attrs["valid_observation_count"] = int(
                np.sum(np.isfinite(rep_ds["sst"].values) & geo_bool[None, :, :])
            )

    # Enforce non-imputation check
    if "sst" in rep_ds.data_vars and "geographic_ocean_mask" in rep_ds:
        verify_no_zero_filling(rep_ds["sst"], rep_ds["geographic_ocean_mask"])

    # Stamp UTC timestamp
    rep_ds.attrs["representation_created_at_utc"] = datetime.now(timezone.utc).isoformat()

    return rep_ds


def build_all_representations(
    baseline_ds: xr.Dataset,
    study_period: Optional[StudyPeriod] = None,
    configs: Optional[Dict[str, RepresentationConfig]] = None,
) -> Dict[RepresentationID, xr.Dataset]:
    """
    Construct oceanographic representations (defaults to all five canonical representations).

    Ensures dataset immutability: baseline_ds is not mutated in-place.
    """
    target_cfgs = configs if configs is not None else FROZEN_REPRESENTATIONS
    reps: Dict[RepresentationID, xr.Dataset] = {}
    for rep_id, rep_cfg in target_cfgs.items():
        reps[rep_id] = build_representation(baseline_ds, rep_id, study_period=study_period, config=rep_cfg)
    return reps


def generate_representation_manifest(
    representations: Dict[RepresentationID, xr.Dataset],
    study_period: Optional[StudyPeriod] = None,
    configs: Optional[Dict[str, RepresentationConfig]] = None,
) -> RepresentationManifest:
    """
    Generate an RFC 8785 canonical RepresentationManifest cataloging all built representations.

    Computes SHA-256 cryptographic provenance digests over the normalized metadata of each representation.
    """
    if study_period is None:
        study_period = settings.study_period

    now_utc = datetime.now(timezone.utc).isoformat()
    prov_records: Dict[str, RepresentationProvenance] = {}

    for rep_id, ds in sorted(representations.items()):
        if configs is not None and rep_id in configs:
            cfg = configs[rep_id]
        elif rep_id in FROZEN_REPRESENTATIONS:
            cfg = FROZEN_REPRESENTATIONS[rep_id]
        else:
            temp_res = str(ds.attrs.get("temporal_resolution", "daily"))
            spat_res = float(ds.attrs.get("spatial_res_deg", 0.25))
            samp_d = ds.attrs.get("sampling_density")
            cfg = RepresentationConfig(
                id=rep_id,
                name=str(ds.attrs.get("representation_name", rep_id)),
                temporal_resolution=temp_res,  # type: ignore[arg-type]
                spatial_resolution=spat_res,
                description=str(ds.attrs.get("representation_description", f"{rep_id} representation")),
                min_valid_fraction=float(ds.attrs.get("min_valid_fraction", 0.50)),
                dimension_role=ds.attrs.get("dimension_role"),
                sampling_density=float(samp_d) if samp_d is not None else None,
                sampling_strategy=ds.attrs.get("sampling_strategy"),
                sampling_seed=ds.attrs.get("sampling_seed"),
            )

        lats = ds["lat"].values
        lons = ds["lon"].values

        bbox_dict = {
            "lat_min": float(lats.min()),
            "lat_max": float(lats.max()),
            "lon_min": float(lons.min()),
            "lon_max": float(lons.max()),
        }

        # Build provenance dict for hashing (keep exact legacy keys unless sampling fields are present)
        meta_to_hash: Dict[str, Any] = {
            "rep_id": str(rep_id),
            "name": cfg.name,
            "temporal_resolution": cfg.temporal_resolution,
            "spatial_resolution": cfg.spatial_resolution,
            "study_period": {
                "start_date": study_period.start_date,
                "end_date": study_period.end_date,
            },
            "bounding_box": bbox_dict,
            "grid_shape": [len(lats), len(lons)],
            "timesteps": int(len(ds["time"])) if "time" in ds.coords else 0,
            "source_product": settings.dataset_name,
        }
        if cfg.sampling_density is not None and float(cfg.sampling_density) < 1.0 - 1e-12:
            meta_to_hash["sampling_density"] = float(cfg.sampling_density)
            meta_to_hash["sampling_strategy"] = cfg.sampling_strategy
            meta_to_hash["sampling_seed"] = cfg.sampling_seed
            meta_to_hash["retained_observation_count"] = ds.attrs.get("retained_observation_count")

        sha256_hash = compute_canonical_sha256(meta_to_hash)

        prov = RepresentationProvenance(
            rep_id=rep_id,
            name=cfg.name,
            temporal_resolution=cfg.temporal_resolution,
            spatial_resolution=cfg.spatial_resolution,
            study_period_start=study_period.start_date,
            study_period_end=study_period.end_date,
            bounding_box=bbox_dict,
            expected_timesteps=int(len(ds["time"])) if "time" in ds.coords else 0,
            actual_timesteps=int(len(ds["time"])) if "time" in ds.coords else 0,
            grid_shape=(len(lats), len(lons)),
            canonical_sha256=sha256_hash,
            created_at_utc=now_utc,
            source_product=settings.dataset_name,
            dimension_role=cfg.dimension_role or ds.attrs.get("dimension_role"),
            source_grid_shape=tuple(ds.attrs["source_grid_shape"]) if "source_grid_shape" in ds.attrs else None,
            spatial_aggregation_factor=int(ds.attrs["coarsening_block_factor"]) if "coarsening_block_factor" in ds.attrs else None,
            eligible_ocean_cells=int(ds.attrs["eligible_ocean_cells"]) if "eligible_ocean_cells" in ds.attrs else None,
            contributing_daily_observations_total=(
                int(ds.attrs["contributing_daily_observations_total"])
                if "contributing_daily_observations_total" in ds.attrs
                else None
            ),
            temporal_binning_rule=ds.attrs.get("temporal_binning_rule"),
            sampling_density=float(ds.attrs["sampling_density"]) if "sampling_density" in ds.attrs else None,
            sampling_strategy=ds.attrs.get("sampling_strategy"),
            sampling_seed=int(ds.attrs["sampling_seed"]) if ds.attrs.get("sampling_seed") is not None else None,
            retained_observation_count=(
                int(ds.attrs["retained_observation_count"])
                if "retained_observation_count" in ds.attrs
                else None
            ),
            original_observation_count=(
                int(ds.attrs["original_observation_count"])
                if "original_observation_count" in ds.attrs
                else None
            ),
        )
        prov_records[rep_id] = prov

    manifest = RepresentationManifest(
        manifest_version="1.0.0",
        created_at_utc=now_utc,
        canonicalization_standard="RFC 8785 (JSON Canonicalization Scheme)",
        hash_algorithm="SHA-256",
        source_dataset=settings.dataset_name,
        study_period={"start_date": study_period.start_date, "end_date": study_period.end_date},
        domain={
            "lat_min": settings.bbox.lat_min,
            "lat_max": settings.bbox.lat_max,
            "lon_min": settings.bbox.lon_min,
            "lon_max": settings.bbox.lon_max,
        },
        representations=prov_records,
    )

    return manifest


def prepare_harmonic_regression_input(
    ds: xr.Dataset,
    var_name: str = "sst",
    spatial_mode: str = "pixelwise",
) -> Dict[str, Any]:
    """
    Prepare typed, validated inputs for the AnnualHarmonicFitter from any representation.

    Parameters:
    -----------
    ds : xr.Dataset
        Input representation dataset (REP_0 through REP_4).
    var_name : str
        Variable name to extract (default: 'sst').
    spatial_mode : str
        'pixelwise' returns 3D gridded SST (time, lat, lon) and coordinates.
        'regional' returns 1D area-weighted regional mean time series (time,) weighted
        by time-dependent valid ocean area A_valid(C, t).

    Returns:
    --------
    Dict[str, Any]
        Dictionary ready for harmonic regression fitting:
        - 'sst_data': np.ndarray (1D or 3D)
        - 'timestamps': pd.DatetimeIndex
        - 'time_origin': pd.Timestamp
        - 'n_timestamps': int
        - 'spatial_mode': str
        - 'rep_id': str
        - 'coordinates': dict of lat/lon
    """
    if var_name not in ds.data_vars:
        raise VariableError(f"Variable '{var_name}' not found in representation dataset.")

    if "zlev" in ds.dims:
        ds = ds.squeeze("zlev", drop=True)

    if "time" not in ds.coords:
        raise CoordinateError("Representation dataset must have 'time' coordinate.")

    timestamps = pd.to_datetime(ds["time"].values)
    rep_id = str(ds.attrs.get("representation_id", "UNKNOWN"))

    if spatial_mode == "regional":
        # Calculate regional mean using time-dependent valid ocean area
        if "valid_ocean_area_km2" in ds:
            # Coarsened representation has valid_ocean_area_km2
            weights = ds["valid_ocean_area_km2"].fillna(0.0)
            sst_da = ds[var_name]
            # Weighted mean across lat and lon with dynamic weights
            regional_mean = sst_da.weighted(weights).mean(dim=("lat", "lon"), skipna=True)
            sst_data = regional_mean.values.astype(np.float64)
        else:
            # Fall back to compute_spatial_mean with spherical area weights
            regional_mean = compute_spatial_mean(
                ds[var_name],
                mask=ds.get("analysis_mask"),
                weighted=True,
            )
            sst_data = regional_mean.values.astype(np.float64)

        return {
            "sst_data": sst_data,
            "timestamps": timestamps,
            "time_origin": timestamps[0],
            "n_timestamps": len(timestamps),
            "spatial_mode": "regional",
            "rep_id": rep_id,
            "coordinates": {
                "lat": ds["lat"].values,
                "lon": ds["lon"].values,
            },
        }

    elif spatial_mode == "pixelwise":
        sst_3d = ds[var_name].values.astype(np.float64)
        return {
            "sst_data": sst_3d,
            "timestamps": timestamps,
            "time_origin": timestamps[0],
            "n_timestamps": len(timestamps),
            "spatial_mode": "pixelwise",
            "rep_id": rep_id,
            "coordinates": {
                "lat": ds["lat"].values,
                "lon": ds["lon"].values,
            },
        }
    else:
        raise ValueError(f"Unsupported spatial_mode: '{spatial_mode}'. Use 'pixelwise' or 'regional'.")


def validate_representation(
    ds: xr.Dataset,
    rep_id: RepresentationID,
) -> Dict[str, Any]:
    """
    Verify representation invariants:
    - Expected dimensions and coordinate monotonicity.
    - Missing-value preservation (no zero-filling).
    - Fractional ocean coverage and valid fraction in [0, 1].
    - Valid ocean area <= Effective ocean area <= Geometric area.
    - Coarse SST values within physically admissible limits (-3°C to 45°C) or NaN.
    """
    report: Dict[str, Any] = {"rep_id": rep_id, "valid": True, "invariants": {}}

    # Coordinate monotonicity
    lats = ds["lat"].values
    lons = ds["lon"].values
    lat_mono = bool(np.all(np.diff(lats) > 0) or np.all(np.diff(lats) < 0))
    lon_mono = bool(np.all(np.diff(lons) > 0))
    report["invariants"]["lat_monotonic"] = lat_mono
    report["invariants"]["lon_monotonic"] = lon_mono

    # Value bounds
    if "sst" in ds:
        sst_vals = ds["sst"].values
        finite_sst = sst_vals[np.isfinite(sst_vals)]
        if len(finite_sst) > 0:
            sst_in_bounds = bool(np.all((finite_sst >= -3.0) & (finite_sst <= 45.0)))
            no_zeros = bool(not np.any(finite_sst == 0.0))
        else:
            sst_in_bounds = True
            no_zeros = True
        report["invariants"]["sst_physically_bounded"] = sst_in_bounds
        report["invariants"]["no_zero_imputation"] = no_zeros

    # Area accounting invariants
    if "fractional_ocean_coverage" in ds:
        f_oc = ds["fractional_ocean_coverage"].values
        report["invariants"]["ocean_fraction_in_0_1"] = bool(np.all((f_oc >= 0.0) & (f_oc <= 1.0)))

    if "effective_ocean_area_km2" in ds and "cell_area_km2" in ds:
        eff_a = ds["effective_ocean_area_km2"].values
        geom_a = ds["cell_area_km2"].values
        report["invariants"]["eff_area_le_geom_area"] = bool(np.all(eff_a <= geom_a + 1e-6))

    if "valid_ocean_area_km2" in ds and "effective_ocean_area_km2" in ds:
        v_area = ds["valid_ocean_area_km2"].values
        eff_a = ds["effective_ocean_area_km2"].values
        if v_area.ndim == 3 and eff_a.ndim == 2:
            eff_a_bcast = np.broadcast_to(eff_a[np.newaxis, :, :], v_area.shape)
        else:
            eff_a_bcast = np.broadcast_to(eff_a, v_area.shape)
        finite = np.isfinite(v_area) & np.isfinite(eff_a_bcast)
        report["invariants"]["valid_area_le_eff_area"] = bool(np.all(v_area[finite] <= eff_a_bcast[finite] + 1e-6))

    for k, passed in report["invariants"].items():
        if not passed:
            report["valid"] = False

    return report
