"""
Depth-Resolved & Surface Vertical Evidence Representation Module.

Handles:
1. Explicit separation between ocean pressure (decibar) and geometric depth (meters).
2. Deterministic Saunders & Fofonoff (1976) pressure-to-depth conversion when depth_m
   is not natively supplied, preserving both raw pressure_dbar and derived depth_m
   with explicit formula and latitude provenance.
3. Non-interpolated discrete depth-bin aggregation and near-surface extraction.
4. Surface-vs-subsurface scope labeling without silently equating skin, bulk, or
   deep temperature layers.
"""

from dataclasses import dataclass
import math
from typing import List, Optional, Sequence, Tuple
import numpy as np

from oceanx.oceanx_engine.ingestion.sources_contracts import (
    DepthScope,
    PointProfileObservation,
    VerticalLevelSummary,
)


@dataclass(frozen=True)
class DepthBinSpec:
    """Half-open vertical depth bin [min_depth_m, max_depth_m)."""
    bin_id: str
    label: str
    min_depth_m: float
    max_depth_m: float
    depth_scope: DepthScope


DEFAULT_DEPTH_BINS: Tuple[DepthBinSpec, ...] = (
    DepthBinSpec("BIN_0_5", "Near-Surface (0–5 m)", 0.0, 5.0, DepthScope.NEAR_SURFACE),
    DepthBinSpec("BIN_5_20", "Upper Mixed Layer (5–20 m)", 5.0, 20.0, DepthScope.SUBSURFACE),
    DepthBinSpec("BIN_20_50", "Mixed Layer Base (20–50 m)", 20.0, 50.0, DepthScope.SUBSURFACE),
    DepthBinSpec("BIN_50_100", "Upper Thermocline (50–100 m)", 50.0, 100.0, DepthScope.SUBSURFACE),
    DepthBinSpec("BIN_100_200", "Main Thermocline (100–200 m)", 100.0, 200.0, DepthScope.SUBSURFACE),
    DepthBinSpec("BIN_200_500", "Upper Intermediate (200–500 m)", 200.0, 500.0, DepthScope.SUBSURFACE),
    DepthBinSpec("BIN_500_2000", "Intermediate / Deep (500–2000 m)", 500.0, 2000.0, DepthScope.SUBSURFACE),
)


def pressure_dbar_to_depth_m(pressure_dbar: float, latitude_deg: float) -> Tuple[float, str]:
    """
    Convert sea water pressure (decibar) to geometric depth (meters) using
    Saunders & Fofonoff (1976) / UNESCO 1983 standard polynomial approximation.

    Explicitly returns both the computed depth in meters and a provenance tag
    so callers never confuse raw sea_water_pressure with derived depth.
    """
    p = float(pressure_dbar)
    lat = float(latitude_deg)
    if not (math.isfinite(p) and math.isfinite(lat)):
        raise ValueError(f"Non-finite pressure ({pressure_dbar}) or latitude ({latitude_deg}).")
    if p < -5.0 or p > 12000.0:
        raise ValueError(f"Pressure {p} dbar outside valid oceanographic bounds [-5, 12000].")

    sin_lat_sq = math.sin(math.radians(lat)) ** 2
    gravity = (
        9.780318 * (1.0 + (5.2788e-3 + 2.36e-5 * sin_lat_sq) * sin_lat_sq)
        + 1.092e-6 * p
    )
    numerator = (((-1.82e-15 * p + 2.279e-10) * p - 2.2512e-5) * p + 9.72659) * p
    depth_m = max(0.0, numerator / gravity) if p >= 0.0 else numerator / gravity
    return round(float(depth_m), 4), f"saunders_fofonoff_1976(lat={lat:.4f})"


def resolve_observation_depth(
    pressure_dbar: Optional[float],
    depth_m: Optional[float],
    latitude_deg: float,
) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """
    Resolve explicit (pressure_dbar, depth_m, depth_method) without overwriting pressure.
    """
    clean_pres = None if pressure_dbar is None or not math.isfinite(float(pressure_dbar)) else float(pressure_dbar)
    clean_depth = None if depth_m is None or not math.isfinite(float(depth_m)) else float(depth_m)

    if clean_depth is not None and clean_pres is not None:
        return clean_pres, clean_depth, "native_pressure_and_depth"
    if clean_depth is not None:
        return None, clean_depth, "native_sensor_depth_m"
    if clean_pres is not None:
        derived_depth, method = pressure_dbar_to_depth_m(clean_pres, latitude_deg)
        return clean_pres, derived_depth, method
    return None, None, None


def classify_depth_scope(
    min_depth_m: Optional[float],
    max_depth_m: Optional[float],
    is_satellite_skin_bulk: bool = False,
    near_surface_cutoff_m: float = 5.0,
) -> DepthScope:
    """Classify vertical scope transparently without blurring surface and subsurface."""
    if is_satellite_skin_bulk:
        return DepthScope.SATELLITE_SURFACE
    if min_depth_m is None or max_depth_m is None:
        return DepthScope.UNKNOWN
    if max_depth_m <= near_surface_cutoff_m + 1e-6:
        return DepthScope.NEAR_SURFACE
    if min_depth_m >= near_surface_cutoff_m - 1e-6:
        return DepthScope.SUBSURFACE
    return DepthScope.DEPTH_RESOLVED


def filter_observations_by_depth_window(
    observations: Sequence[PointProfileObservation],
    min_depth_m: float = 0.0,
    max_depth_m: float = 5.0,
    inclusive_upper: bool = True,
) -> List[PointProfileObservation]:
    """
    Select raw observations strictly within [min_depth_m, max_depth_m] (or < max if half-open).
    Performs zero vertical interpolation across missing depth levels.
    """
    selected: List[PointProfileObservation] = []
    for obs in observations:
        if obs.depth_m is None or not math.isfinite(obs.depth_m):
            continue
        if obs.depth_m < min_depth_m:
            continue
        if inclusive_upper:
            if obs.depth_m <= max_depth_m:
                selected.append(obs)
        else:
            if obs.depth_m < max_depth_m:
                selected.append(obs)
    return selected


def summarize_vertical_bins(
    observations: Sequence[PointProfileObservation],
    bins: Sequence[DepthBinSpec] = DEFAULT_DEPTH_BINS,
    variable_filter: Optional[str] = None,
) -> List[VerticalLevelSummary]:
    """
    Aggregate validated point/profile measurements into explicit non-overlapping
    depth bins without imputing or interpolating sparse depth gaps.
    """
    filtered = [
        o for o in observations
        if (variable_filter is None or o.variable_name.lower() == variable_filter.lower())
        and o.depth_m is not None
        and math.isfinite(o.depth_m)
        and math.isfinite(o.value)
    ]

    summaries: List[VerticalLevelSummary] = []
    for idx, b in enumerate(bins):
        is_last = idx == len(bins) - 1
        in_bin = [
            o for o in filtered
            if o.depth_m is not None
            and o.depth_m >= b.min_depth_m
            and (o.depth_m <= b.max_depth_m if is_last else o.depth_m < b.max_depth_m)
        ]
        vals = np.array([o.value for o in in_bin], dtype=np.float64) if in_bin else np.array([], dtype=np.float64)
        unique_keys = {
            f"{o.platform_or_station_id}:{o.cycle_number if o.cycle_number is not None else 'ts'}"
            for o in in_bin
        }
        units = in_bin[0].units if in_bin else None
        summaries.append(
            VerticalLevelSummary(
                bin_id=b.bin_id,
                label=b.label,
                min_depth_m=b.min_depth_m,
                max_depth_m=b.max_depth_m,
                measurement_count=len(in_bin),
                valid_measurement_count=int(vals.size),
                unique_profiles_or_stations=len(unique_keys),
                mean_value=round(float(np.mean(vals)), 4) if vals.size > 0 else None,
                min_value=round(float(np.min(vals)), 4) if vals.size > 0 else None,
                max_value=round(float(np.max(vals)), 4) if vals.size > 0 else None,
                std_value=round(float(np.std(vals, ddof=1)), 4) if vals.size > 1 else (0.0 if vals.size == 1 else None),
                units=units,
                has_missing_gap=(vals.size == 0),
            )
        )
    return summaries


def build_depth_bin_specs(edges_m: Sequence[float]) -> List[DepthBinSpec]:
    """Validate strictly ascending custom depth bin edges and build DepthBinSpec objects."""
    if len(edges_m) < 2:
        raise ValueError("Depth bin specification requires at least two boundary depths (e.g., [0, 5, 50]).")
    cleaned = [float(x) for x in edges_m]
    for i in range(len(cleaned) - 1):
        if cleaned[i] >= cleaned[i + 1]:
            raise ValueError(f"Depth bin edges must be strictly increasing; got {cleaned}.")
    specs: List[DepthBinSpec] = []
    for i in range(len(cleaned) - 1):
        d0, d1 = cleaned[i], cleaned[i + 1]
        scope = DepthScope.NEAR_SURFACE if d1 <= 5.0 else DepthScope.SUBSURFACE
        specs.append(
            DepthBinSpec(
                bin_id=f"BIN_{int(d0) if d0.is_integer() else d0}_{int(d1) if d1.is_integer() else d1}",
                label=f"{d0:g}–{d1:g} m",
                min_depth_m=d0,
                max_depth_m=d1,
                depth_scope=scope,
            )
        )
    return specs
