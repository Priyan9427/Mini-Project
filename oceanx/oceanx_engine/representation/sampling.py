"""
Deterministic Observational Sampling Density Engine.

Constructs controlled sparse-observation representations from genuine baseline
observations by deterministic subsampling without fabrication, interpolation,
or zero-filling. Preserves NOAA OISST v2.1 coordinate structure, static area
accounting, and permanent geographic land/sea masks.

Reproducibility notes
---------------------
All strategy RNGs use PCG64 seeded with ``[seed, <strategy_salt>]``. The salts
below are fixed named constants so changes are auditable. Passing ``seed=None``
selects entropy-seeded non-deterministic sampling — suitable for exploratory use
only; results are not reproducible across runs.
"""

from typing import Any, Dict, Literal, Optional
import logging
import numpy as np
import xarray as xr

from oceanx.oceanx_engine.ingestion.validation import CoordinateError, VariableError
from oceanx.oceanx_engine.preprocessing.masks import create_analysis_mask, create_valid_sst_mask
from oceanx.oceanx_engine.preprocessing.missing import verify_no_zero_filling

logger = logging.getLogger(__name__)

SamplingStrategy = Literal["stratified_observation", "spatial_pixel", "temporal_random"]
ALLOWED_SAMPLING_STRATEGIES = ("stratified_observation", "spatial_pixel", "temporal_random")

# Strategy-specific PCG64 salts — fixed constants used as the second element of
# the two-integer seed vector [seed, salt].  Changing these values changes all
# results, so treat them as part of the scientific record.
_SPATIAL_PIXEL_SALT: int = 1009
_TEMPORAL_RANDOM_SALT: int = 2027


def format_sampling_rep_id(density: float) -> str:
    """Create a canonical representation ID for a retained sampling density fraction."""
    pct = round(float(density) * 100.0, 4)
    if abs(pct - round(pct)) < 1e-6:
        token = f"{int(round(pct))}"
    else:
        token = f"{pct:g}".replace(".", "P")
    return f"REP_SAMP_{token}"


def apply_sampling_density(
    baseline_ds: xr.Dataset,
    density: float,
    strategy: SamplingStrategy = "stratified_observation",
    seed: Optional[int] = 42,
    rep_id: Optional[str] = None,
) -> xr.Dataset:
    """
    Create a deterministically subsampled representation from an area-enriched baseline dataset.

    Parameters
    ----------
    baseline_ds : xr.Dataset
        Area-enriched 0.25 deg daily baseline dataset containing 'sst', 'geographic_ocean_mask',
        and 'cell_area_km2'. Not mutated in place.
    density : float
        Target fraction of valid observations to retain, strictly in (0.0, 1.0].
    strategy : SamplingStrategy
        - 'stratified_observation': per-timestep deterministic selection of valid ocean cells.
        - 'spatial_pixel': deterministic subset of eligible ocean grid cells across all dates.
        - 'temporal_random': deterministic subset of valid dates across all ocean cells.
    seed : int or None
        Non-negative integer PRNG seed for PCG64. When ``None`` the RNG is
        initialised from OS entropy and results are **non-deterministic** — do
        not use ``None`` for scientific experiments that must be reproducible.
        Defaults to 42 for backward-compatible deterministic behaviour.
    rep_id : Optional[str]
        Representation identifier stamped onto dataset attributes.
    """
    if not isinstance(baseline_ds, xr.Dataset):
        raise TypeError("apply_sampling_density requires an xarray.Dataset input.")
    if "sst" not in baseline_ds.data_vars:
        raise VariableError("Dataset must contain 'sst' variable for sampling.")
    for coord in ("time", "lat", "lon"):
        if coord not in baseline_ds.coords:
            raise CoordinateError(f"Dataset must contain '{coord}' coordinate for sampling.")
    if "geographic_ocean_mask" not in baseline_ds or "cell_area_km2" not in baseline_ds:
        raise VariableError("Dataset must contain 'geographic_ocean_mask' and 'cell_area_km2'.")

    density_val = float(density)
    if not np.isfinite(density_val) or density_val <= 0.0 or density_val > 1.0:
        raise ValueError(f"sampling_density must be within (0.0, 1.0], got {density!r}.")
    if strategy not in ALLOWED_SAMPLING_STRATEGIES:
        raise ValueError(
            f"Unsupported sampling strategy {strategy!r}. Allowed: {ALLOWED_SAMPLING_STRATEGIES}."
        )
    # Validate seed: None → non-deterministic (entropy-seeded); int → must be non-negative.
    if seed is None:
        seed_int: Optional[int] = None
        logger.debug(
            "apply_sampling_density: seed=None — results will be non-deterministic "
            "(suitable for exploratory use only)."
        )
    else:
        seed_int = int(seed)
        if seed_int < 0:
            raise ValueError(f"sampling_seed must be non-negative, got {seed_int}.")

    out = baseline_ds.copy(deep=True)
    if "zlev" in out.dims:
        out = out.squeeze("zlev", drop=True)

    geo_mask = out["geographic_ocean_mask"].values.astype(bool)
    sst_vals = np.asarray(out["sst"].values, dtype=np.float64)
    if sst_vals.ndim != 3:
        raise VariableError(f"Expected 3D 'sst' array (time, lat, lon), got shape {sst_vals.shape}.")

    n_time, n_lat, n_lon = sst_vals.shape
    valid_obs_3d = np.isfinite(sst_vals) & geo_mask[None, :, :]
    original_obs_count = int(np.sum(valid_obs_3d))
    if original_obs_count == 0:
        raise ValueError("Baseline dataset has zero valid ocean SST observations to sample from.")

    # Early-stage log: captured before subsampling work begins so a failure mid-loop
    # still shows what was attempted.
    logger.info(
        "Sampling %d of %d observations (fraction=%.4f, seed=%s, strategy=%s).",
        max(1, int(np.round(density_val * original_obs_count))),
        original_obs_count,
        density_val,
        str(seed_int),
        strategy,
    )

    if density_val >= 1.0 - 1e-12:
        keep_mask_3d = valid_obs_3d.copy()
    elif strategy == "stratified_observation":
        keep_mask_3d = np.zeros_like(valid_obs_3d, dtype=bool)
        for t_idx in range(n_time):
            day_valid_flat = np.flatnonzero(valid_obs_3d[t_idx])
            n_day = int(day_valid_flat.size)
            if n_day == 0:
                continue
            k_keep = min(n_day, max(1, int(np.round(density_val * n_day))))
            if seed_int is None:
                rng = np.random.default_rng()
            else:
                rng = np.random.Generator(np.random.PCG64([seed_int, t_idx]))
            chosen = rng.choice(day_valid_flat, size=k_keep, replace=False)
            day_keep_flat = keep_mask_3d[t_idx].ravel()
            day_keep_flat[chosen] = True
    elif strategy == "spatial_pixel":
        obs_cell_mask = np.any(valid_obs_3d, axis=0)
        ocean_flat = np.flatnonzero(obs_cell_mask)
        n_ocean = int(ocean_flat.size)
        if n_ocean == 0:
            raise ValueError("Dataset contains zero ocean pixels with valid observations.")
        k_cells = min(n_ocean, max(1, int(np.round(density_val * n_ocean))))
        if seed_int is None:
            rng = np.random.default_rng()
        else:
            rng = np.random.Generator(np.random.PCG64([seed_int, _SPATIAL_PIXEL_SALT]))
        chosen_cells = rng.choice(ocean_flat, size=k_cells, replace=False)
        keep_2d = np.zeros((n_lat, n_lon), dtype=bool)
        keep_2d.ravel()[chosen_cells] = True
        keep_mask_3d = valid_obs_3d & keep_2d[None, :, :]
    else:  # temporal_random
        day_has_obs = np.any(valid_obs_3d, axis=(1, 2))
        valid_days = np.flatnonzero(day_has_obs)
        n_valid_days = int(valid_days.size)
        if n_valid_days == 0:
            raise ValueError("Dataset contains zero valid observation dates.")
        k_days = min(n_valid_days, max(1, int(np.round(density_val * n_valid_days))))
        if seed_int is None:
            rng = np.random.default_rng()
        else:
            rng = np.random.Generator(np.random.PCG64([seed_int, _TEMPORAL_RANDOM_SALT]))
        chosen_days = np.sort(rng.choice(valid_days, size=k_days, replace=False))
        keep_days = np.zeros(n_time, dtype=bool)
        keep_days[chosen_days] = True
        keep_mask_3d = valid_obs_3d & keep_days[:, None, None]

    # Mask unselected observational variables to NaN (strict non-imputation; never zero-fill)
    obs_var_candidates = ("sst", "anom", "err", "ice")
    for var_name in list(out.data_vars):
        da = out[var_name]
        if da.dims == ("time", "lat", "lon") and (var_name in obs_var_candidates or "sst" in var_name):
            arr = np.asarray(da.values, dtype=np.float64).copy()
            arr[~keep_mask_3d] = np.nan
            out[var_name] = xr.DataArray(
                arr,
                dims=da.dims,
                coords=da.coords,
                attrs=da.attrs.copy(),
            )
            out[var_name].attrs["sampling_density"] = density_val
            out[var_name].attrs["sampling_strategy"] = strategy
            out[var_name].attrs["sampling_seed"] = seed_int

    geo_da = out["geographic_ocean_mask"]
    valid_sst_mask = create_valid_sst_mask(out)
    analysis_msk = create_analysis_mask(geo_da, valid_sst_mask)
    cell_areas = out["cell_area_km2"]

    out["valid_sst_mask"] = valid_sst_mask
    out["analysis_mask"] = analysis_msk

    valid_area_3d = xr.where(analysis_msk, cell_areas, 0.0)
    valid_area_3d.name = "valid_ocean_area_km2"
    valid_area_3d.attrs = {"long_name": "Time-dependent valid observed ocean area", "units": "km^2"}
    out["valid_ocean_area_km2"] = valid_area_3d

    val_frac_3d = xr.where(geo_da, valid_sst_mask.astype(np.float64), 0.0)
    val_frac_3d.name = "time_dependent_valid_fraction"
    val_frac_3d.attrs = {"long_name": "Time-dependent fraction of effective ocean area observed", "units": "dimensionless"}
    out["time_dependent_valid_fraction"] = val_frac_3d

    verify_no_zero_filling(out["sst"], geo_da)

    retained_obs_count = int(np.sum(keep_mask_3d))
    retained_days = int(np.sum(np.any(keep_mask_3d, axis=(1, 2))))
    retained_cells = int(np.sum(np.any(keep_mask_3d, axis=0)))
    resolved_rep_id = rep_id or format_sampling_rep_id(density_val)

    out.attrs["representation_id"] = resolved_rep_id
    out.attrs["temporal_resolution"] = "daily"
    out.attrs["spatial_resolution"] = "0.25 degree"
    out.attrs["spatial_res_deg"] = 0.25
    out.attrs["sampling_density"] = density_val
    out.attrs["sampling_strategy"] = strategy
    out.attrs["sampling_seed"] = seed_int
    out.attrs["original_observation_count"] = original_obs_count
    out.attrs["retained_observation_count"] = retained_obs_count
    out.attrs["realized_retention_fraction"] = float(retained_obs_count / original_obs_count)
    out.attrs["retained_timesteps_with_data"] = retained_days
    out.attrs["retained_unique_ocean_cells"] = retained_cells

    _determinism = "deterministic" if seed_int is not None else "non-deterministic"
    logger.info(
        "Applied %s sampling (%s): strategy=%s, target_density=%.2f%%, "
        "retained=%d/%d (%.2f%%), seed=%s.",
        _determinism,
        resolved_rep_id,
        strategy,
        density_val * 100.0,
        retained_obs_count,
        original_obs_count,
        retained_obs_count / original_obs_count * 100.0,
        str(seed_int),
    )
    return out


def summarize_sampling_coverage(ds: xr.Dataset) -> Dict[str, Any]:
    """Return structured observation retention diagnostics for a sampled or baseline dataset."""
    geo_mask = ds["geographic_ocean_mask"].values.astype(bool)
    valid_3d = np.isfinite(ds["sst"].values) & geo_mask[None, :, :]
    retained_obs = int(np.sum(valid_3d))
    eligible_cells = int(np.sum(geo_mask))
    total_timesteps = int(valid_3d.shape[0])
    orig_obs = int(ds.attrs.get("original_observation_count", total_timesteps * eligible_cells))
    return {
        "sampling_density": float(ds.attrs.get("sampling_density", 1.0)),
        "sampling_strategy": str(ds.attrs.get("sampling_strategy", "full")),
        "sampling_seed": ds.attrs.get("sampling_seed"),
        "original_observation_count": orig_obs,
        "retained_observation_count": retained_obs,
        "realized_retention_fraction": float(retained_obs / orig_obs) if orig_obs > 0 else 0.0,
        "retained_timesteps_with_data": int(np.sum(np.any(valid_3d, axis=(1, 2)))),
        "total_timesteps": total_timesteps,
        "retained_unique_ocean_cells": int(np.sum(np.any(valid_3d, axis=0))),
        "eligible_ocean_cells": eligible_cells,
    }
