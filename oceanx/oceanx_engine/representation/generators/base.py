"""
Shared contracts, coverage accounting snapshots, canonical provenance hashing, and workload
estimation for the OceanX Multidimensional Representation Generation Engine (Implementation 02).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
from typing import Any, Dict, List, Optional, Sequence
import numpy as np
from pydantic import BaseModel, ConfigDict, Field
import xarray as xr

from oceanx.oceanx_engine.evidence.schemas import EvidenceConfigSpec
from oceanx.oceanx_engine.evidence.validator import ValidationOutcome
from oceanx.oceanx_engine.ingestion.sources_contracts import PointProfileObservation
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256


TRANSFORMATION_ENGINE_VERSION = "2.0.0"


class CoverageSnapshot(BaseModel):
    """Structured observation and coverage metrics before/after a representation transform."""

    model_config = ConfigDict(extra="forbid")

    total_cells_or_records: int
    valid_observations: int
    missing_observations: int
    missing_fraction: float
    timestep_count: int = 0
    grid_shape: Optional[List[int]] = None
    effective_ocean_area_km2: Optional[float] = None
    mean_spatial_coverage_fraction: Optional[float] = None
    depth_min_m: Optional[float] = None
    depth_max_m: Optional[float] = None
    data_sha256: Optional[str] = None


class TransformationProvenanceRecord(BaseModel):
    """Cryptographically hashed provenance ledger entry for a single representation transform."""

    model_config = ConfigDict(extra="forbid")

    transformation_id: str
    parent_config_id: str
    parent_config_hash: str
    output_config_id: str
    output_config_hash: str
    dimension: str
    changed_dimensions: List[str] = Field(default_factory=list)
    original_parameters: Dict[str, Any] = Field(default_factory=dict)
    new_parameters: Dict[str, Any] = Field(default_factory=dict)
    source_dataset_ids: List[str] = Field(default_factory=list)
    input_coverage: CoverageSnapshot
    output_coverage: CoverageSnapshot
    input_observation_count: int
    output_observation_count: int
    transformation_version: str = TRANSFORMATION_ENGINE_VERSION
    deterministic_seed: Optional[int] = None
    validation_outcome: ValidationOutcome
    validation_reasons: List[str] = Field(default_factory=list)
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    canonical_sha256: str = ""

    def finalize_hash(self) -> "TransformationProvenanceRecord":
        payload = {
            "transformation_id": self.transformation_id,
            "parent_config_id": self.parent_config_id,
            "parent_config_hash": self.parent_config_hash,
            "output_config_id": self.output_config_id,
            "output_config_hash": self.output_config_hash,
            "dimension": self.dimension,
            "changed_dimensions": self.changed_dimensions,
            "original_parameters": self.original_parameters,
            "new_parameters": self.new_parameters,
            "source_dataset_ids": sorted(self.source_dataset_ids),
            "input_coverage": self.input_coverage.model_dump(),
            "output_coverage": self.output_coverage.model_dump(),
            "input_observation_count": self.input_observation_count,
            "output_observation_count": self.output_observation_count,
            "transformation_version": self.transformation_version,
            "deterministic_seed": self.deterministic_seed,
            "validation_outcome": self.validation_outcome.value,
        }
        self.canonical_sha256 = compute_canonical_sha256(payload)
        return self


@dataclass
class TransformationExecutionResult:
    """In-memory output bundling transformed data alongside config & provenance."""

    output_config: EvidenceConfigSpec
    provenance: TransformationProvenanceRecord
    dataset: Optional[xr.Dataset] = None
    observations: Optional[List[PointProfileObservation]] = None
    summary: Optional[Dict[str, Any]] = None


def compute_gridded_data_sha256(ds: xr.Dataset, var_name: str = "sst") -> str:
    """Compute a deterministic SHA-256 over coordinate + primary gridded variable bytes."""
    h = hashlib.sha256()
    for coord in ("time", "lat", "lon"):
        if coord in ds.coords:
            arr = np.ascontiguousarray(ds[coord].values)
            h.update(coord.encode("utf-8"))
            h.update(arr.tobytes())
    if var_name in ds.data_vars:
        vals = np.ascontiguousarray(np.asarray(ds[var_name].values, dtype=np.float64))
        h.update(var_name.encode("utf-8"))
        h.update(vals.tobytes())
    return h.hexdigest()


def compute_gridded_coverage_snapshot(ds: xr.Dataset, var_name: str = "sst") -> CoverageSnapshot:
    """Measure non-mutating observation count, missingness, and ocean area coverage on a gridded xr.Dataset."""
    work = ds.squeeze("zlev", drop=True) if "zlev" in ds.dims else ds
    arr = np.asarray(work[var_name].values, dtype=np.float64)
    n_t = int(arr.shape[0]) if arr.ndim == 3 else 1
    grid_shape = [int(work.sizes["lat"]), int(work.sizes["lon"])] if "lat" in work.dims and "lon" in work.dims else None

    if "geographic_ocean_mask" in work:
        geo_mask = work["geographic_ocean_mask"].values.astype(bool)
        if arr.ndim == 3:
            ocean_mask = np.broadcast_to(geo_mask[np.newaxis, :, :], arr.shape)
        else:
            ocean_mask = geo_mask
    else:
        ocean_mask = np.ones_like(arr, dtype=bool)

    total_slots = int(np.sum(ocean_mask))
    valid_obs = int(np.sum(np.isfinite(arr) & ocean_mask))
    missing_obs = max(0, total_slots - valid_obs)
    missing_frac = round(missing_obs / total_slots, 6) if total_slots > 0 else 1.0

    eff_area: Optional[float] = None
    if "effective_ocean_area_km2" in work:
        eff_area = round(float(np.nansum(work["effective_ocean_area_km2"].values)), 4)

    mean_cov: Optional[float] = None
    if "time_dependent_valid_fraction" in work and "geographic_ocean_mask" in work:
        gm_da = work["geographic_ocean_mask"].astype(bool)
        tvf_da = work["time_dependent_valid_fraction"]
        if bool(gm_da.any()) and "time" in tvf_da.dims:
            mean_cov = round(float(tvf_da.where(gm_da).mean(skipna=True).values), 6)
    elif total_slots > 0:
        mean_cov = round(valid_obs / total_slots, 6)

    return CoverageSnapshot(
        total_cells_or_records=total_slots,
        valid_observations=valid_obs,
        missing_observations=missing_obs,
        missing_fraction=missing_frac,
        timestep_count=n_t,
        grid_shape=grid_shape,
        effective_ocean_area_km2=eff_area,
        mean_spatial_coverage_fraction=mean_cov,
        data_sha256=compute_gridded_data_sha256(work, var_name=var_name),
    )


def compute_point_coverage_snapshot(
    observations: Sequence[PointProfileObservation],
) -> CoverageSnapshot:
    """Measure observation count, finite validity, depth span, and canonical hash over in-situ points."""
    total = len(observations)
    valid = sum(1 for o in observations if np.isfinite(o.value))
    missing = total - valid
    depths = [float(o.depth_m) for o in observations if o.depth_m is not None and np.isfinite(o.depth_m)]
    payload = [
        {
            "id": o.observation_id,
            "t": o.timestamp_utc,
            "lat": round(float(o.latitude), 6),
            "lon": round(float(o.longitude), 6),
            "d": None if o.depth_m is None else round(float(o.depth_m), 4),
            "v": round(float(o.value), 6) if np.isfinite(o.value) else None,
        }
        for o in sorted(observations, key=lambda x: (x.timestamp_utc, x.observation_id))
    ]
    digest = compute_canonical_sha256(payload)
    unique_days = len({o.timestamp_utc[:10] for o in observations})
    return CoverageSnapshot(
        total_cells_or_records=total,
        valid_observations=valid,
        missing_observations=missing,
        missing_fraction=round(missing / total, 6) if total > 0 else 1.0,
        timestep_count=unique_days,
        depth_min_m=round(min(depths), 4) if depths else None,
        depth_max_m=round(max(depths), 4) if depths else None,
        data_sha256=digest,
    )


def estimate_configuration_workload(
    config: EvidenceConfigSpec,
    *,
    bootstrap_replications: int = 200,
) -> Dict[str, Any]:
    """Estimate computational workload for executing one evidence configuration."""
    sp = config.representation.spatial
    tm = config.representation.temporal
    sm = config.representation.sampling

    bbox = sp.bounding_box
    res = float(sp.grid_resolution_deg or 0.25)
    n_lat = max(1, int(round((bbox["lat_max"] - bbox["lat_min"]) / res)))
    n_lon = max(1, int(round((bbox["lon_max"] - bbox["lon_min"]) / res)))
    n_cells = n_lat * n_lon

    from datetime import date

    s_dt = date.fromisoformat(tm.start_date)
    e_dt = date.fromisoformat(tm.end_date)
    raw_days = max(1, (e_dt - s_dt).days + 1)
    if tm.aggregation == "weekly":
        n_steps = max(1, raw_days // 7)
    elif tm.aggregation == "monthly":
        n_steps = max(1, (e_dt.year - s_dt.year) * 12 + (e_dt.month - s_dt.month) + 1)
    else:
        n_steps = raw_days

    cell_steps = int(round(n_cells * n_steps * float(sm.sampling_density)))
    # Approximate vectorized regression + MBB cost calibrated for OceanX pipelines
    est_seconds = round(0.05 + (cell_steps * 8e-7) + (n_cells * 0.0004) + (bootstrap_replications * 0.002), 3)
    return {
        "grid_cells": n_cells,
        "temporal_steps": n_steps,
        "effective_cell_timesteps": cell_steps,
        "estimated_runtime_seconds": est_seconds,
    }


def make_transformation_id(
    parent_config: EvidenceConfigSpec,
    output_config: EvidenceConfigSpec,
    dimension: str,
    seed: Optional[int] = None,
) -> str:
    """Create a deterministic transformation identifier from canonical hashes and dimension."""
    digest = compute_canonical_sha256({
        "parent_hash": parent_config.config_hash(),
        "output_hash": output_config.config_hash(),
        "dimension": dimension,
        "seed": seed,
        "version": TRANSFORMATION_ENGINE_VERSION,
    })
    return f"tx_{digest[:16]}"
