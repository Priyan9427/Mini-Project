"""Observation harmonisation for cross-source comparison.

Scope
-----
This module performs the *narrowest possible* harmonisation that supports a
defensible co-located comparison:

* The target quantity is sea-water temperature in ``degree_Celsius``. Anything
  whose units are not recognised as Celsius is rejected rather than converted by
  guesswork.
* The comparison is restricted to the ratified Bay of Bengal domain and to a
  near-surface depth window (0-5 m) because OISST is a nominal ~0.2 m foundation
  SST. Deeper ARGO levels are *not* silently averaged in.
* Time matching is same-UTC-day only. No interpolation, no forward fill.
* Spatial matching snaps each observation to the nearest 0.25-degree OISST cell
  centre and rejects the pair when the great-circle distance exceeds tolerance.

Every emitted pair carries the original observation identity, its source file and
checksum, its resolved QC state, and the exact list of transformations applied.
Nothing is renamed, and nothing is invented.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from oceanx.oceanx_engine.ingestion.qc import QCState

logger = logging.getLogger(__name__)

#: Ratified Bay of Bengal analysis domain (5-15 N, 80-90 E).
BOB_BBOX: Dict[str, float] = {
    "lat_min": 5.0,
    "lat_max": 15.0,
    "lon_min": 80.0,
    "lon_max": 90.0,
}

_CELSIUS_TOKENS = frozenset(
    {"celsius", "degree_celsius", "degrees_celsius", "degree_c", "degrees_c", "degc", "deg_c", "c", "oc"}
)

#: WGS84 authalic sphere radius; matches the main OceanX representation engine
#: (``representation.spherical.EARTH_RADIUS_AUTHALIC_KM``).
_EARTH_RADIUS_KM: float = 6371.0072

#: Spatial tolerance for OISST cell co-location (25 km great-circle distance).
_MAX_MATCH_DISTANCE_KM: float = 25.0

#: Nominal NOAA OISST v2.1 grid resolution in degrees.
_OISST_CELL_SIZE_DEG: float = 0.25

#: QC states admitted to the co-location comparison.  Named so that adding a
#: second acceptable state does not require hunting for the string literal.
_ACCEPTED_QC_STATES: frozenset = frozenset({QCState.ACCEPTED_DOCUMENTED.value})


class HarmonizationError(ValueError):
    """Raised when a comparison would require manufacturing comparability."""


def require_celsius(units: Optional[str], *, role: str) -> str:
    """Return a normalised Celsius token or raise.

    Temperature units are never guessed. A Kelvin or Fahrenheit input is a
    deliberate conversion decision that must be approved explicitly, so this
    helper refuses it rather than converting silently.
    """
    token = (units or "").strip().lower().replace(" ", "_").replace("°", "")
    token = token.replace("degrees_", "degree_")
    if token in _CELSIUS_TOKENS:
        return "degree_Celsius"
    raise HarmonizationError(
        f"{role} units {units!r} are not recognised as Celsius; "
        "refusing to compare without an approved unit conversion."
    )


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres (WGS84 authalic sphere, R = 6371.0072 km)."""
    radius_km = _EARTH_RADIUS_KM
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * radius_km * math.asin(min(1.0, math.sqrt(a)))


def nearest_grid_center(
    lat: float,
    lon: float,
    grid_lat: Sequence[float],
    grid_lon: Sequence[float],
) -> Tuple[float, float, int, int]:
    """Return the nearest grid centre and its indices for a rectilinear grid."""
    lats = np.asarray(grid_lat, dtype=float)
    lons = np.asarray(grid_lon, dtype=float)
    if lats.ndim != 1 or lons.ndim != 1:
        raise HarmonizationError("Grid coordinates must be one-dimensional.")
    i = int(np.argmin(np.abs(lats - lat)))
    j = int(np.argmin(np.abs(lons - lon)))
    return float(lats[i]), float(lons[j]), i, j


@dataclass(frozen=True)
class OisstDay:
    """One daily OISST grid, already validated as Celsius."""

    day: str
    lat: np.ndarray
    lon: np.ndarray
    sst: np.ndarray
    units: str
    source_file: str
    source_sha256: Optional[str] = None


@dataclass
class HarmonizedPair:
    """A single co-located ARGO/RAMA observation and its OISST counterpart."""

    observation_id: str
    source_system: str
    platform_or_station_id: str
    timestamp_utc: str
    latitude: float
    longitude: float
    depth_m: float
    value: float
    units: str
    qc_flag: Optional[str]
    qc_state: str
    data_mode: Optional[str]
    source_file: str
    source_sha256: Optional[str]

    oisst_day: str
    oisst_lat: float
    oisst_lon: float
    oisst_sst: float
    oisst_units: str
    oisst_source_file: str

    distance_km: float
    delta_c: float

    transformations: List[str] = field(default_factory=list)

    #: Derived/harmonised provenance label for downstream persistence.
    data_provenance: str = "DERIVED_OR_HARMONIZED_OBSERVATION"


def match_near_surface_to_oisst(
    observations: Iterable[Any],
    day_grids: Mapping[str, OisstDay],
    *,
    max_distance_km: float = _MAX_MATCH_DISTANCE_KM,
    depth_min_m: float = 0.0,
    depth_max_m: float = 5.0,
    bbox: Optional[Mapping[str, float]] = None,
) -> Tuple[List[HarmonizedPair], Dict[str, int], List[str]]:
    """Co-locate QC-accepted near-surface temperature observations with OISST.

    ``observations`` must be ``PointProfileObservation`` instances (duck-typed:
    the attributes used here are the contract fields). ``day_grids`` maps an ISO
    date (``YYYY-MM-DD``) to an :class:`OisstDay`.

    Returns ``(pairs, rejection_counts, notes)``. Rejections are counted by
    reason so that nothing disappears silently.

    Non-independence disclosure
    ---------------------------
    OISST v2.1 uses ARGO observations in its bias correction step via the daily
    Optimum Interpolation procedure.  Agreement between matched ARGO/OISST pairs
    therefore does not constitute independent validation.  Any cross-source
    comparison produced here is explicitly descriptive only; see
    :mod:`~oceanx.oceanx_engine.multisource.composition_pipeline` for the
    full independence registry.
    """
    obs_list = list(observations)
    if not obs_list:
        raise ValueError("No ARGO profiles to match: observations iterable is empty.")

    domain = dict(bbox or BOB_BBOX)
    day_range = (
        f"{min(day_grids)!r}..{max(day_grids)!r}" if day_grids else "no OISST grids"
    )
    logger.info(
        "match_near_surface_to_oisst: %d input observations, %d OISST day-grids (%s), "
        "bbox=%s, depth_window=%.1f-%.1fm, max_distance_km=%.1f",
        len(obs_list),
        len(day_grids),
        day_range,
        domain,
        depth_min_m,
        depth_max_m,
        max_distance_km,
    )

    pairs: List[HarmonizedPair] = []
    rejected: Dict[str, int] = {}
    notes: List[str] = []

    def _reject(reason: str) -> None:
        rejected[reason] = rejected.get(reason, 0) + 1

    for obs in obs_list:
        qc_state = getattr(obs, "qc_state", None)
        if qc_state not in _ACCEPTED_QC_STATES:
            _reject("qc_not_documented_accepted")
            continue

        value = getattr(obs, "value", None)
        depth_m = getattr(obs, "depth_m", None)
        lat = getattr(obs, "latitude", None)
        lon = getattr(obs, "longitude", None)
        ts = getattr(obs, "timestamp_utc", None)
        if value is None or depth_m is None or lat is None or lon is None or ts is None:
            _reject("missing_required_field")
            continue
        if not (math.isfinite(value) and math.isfinite(depth_m)):
            _reject("non_finite_value_or_depth")
            continue
        if not (depth_min_m <= depth_m <= depth_max_m):
            _reject("outside_depth_window")
            continue
        if not (domain["lat_min"] <= lat <= domain["lat_max"] and domain["lon_min"] <= lon <= domain["lon_max"]):
            _reject("outside_domain")
            continue

        try:
            units = require_celsius(getattr(obs, "units", None), role="observation")
        except HarmonizationError:
            _reject("units_not_celsius")
            continue

        day = str(ts)[:10]
        grid = day_grids.get(day)
        if grid is None:
            _reject("no_oisst_day")
            continue

        g_lat, g_lon, i, j = nearest_grid_center(lat, lon, grid.lat, grid.lon)
        distance = haversine_km(lat, lon, g_lat, g_lon)
        if distance > max_distance_km:
            _reject("beyond_spatial_tolerance")
            continue

        sst = float(np.asarray(grid.sst)[i, j])
        if not math.isfinite(sst):
            _reject("oisst_missing_or_land")
            continue

        matches_day = grid.day == day
        if not matches_day:
            _reject("oisst_day_mismatch")
            continue

        pairs.append(
            HarmonizedPair(
                observation_id=getattr(obs, "observation_id", "unknown"),
                source_system=getattr(getattr(obs, "source_system"), "value", str(getattr(obs, "source_system"))),
                platform_or_station_id=getattr(obs, "platform_or_station_id", "unknown"),
                timestamp_utc=str(ts),
                latitude=float(lat),
                longitude=float(lon),
                depth_m=float(depth_m),
                value=float(value),
                units=units,
                qc_flag=getattr(obs, "qc_flag", None),
                qc_state=qc_state,
                data_mode=getattr(obs, "data_mode", None),
                source_file=getattr(obs, "source_file", "unknown"),
                source_sha256=getattr(obs, "source_sha256", None),
                oisst_day=grid.day,
                oisst_lat=g_lat,
                oisst_lon=g_lon,
                oisst_sst=sst,
                oisst_units=require_celsius(grid.units, role="OISST"),
                oisst_source_file=grid.source_file,
                distance_km=round(distance, 4),
                delta_c=round(float(value) - sst, 6),
                transformations=[
                    "qc_gate:ACCEPTED_DOCUMENTED_only",
                    f"depth_window:{depth_min_m:g}-{depth_max_m:g}m",
                    "spatial:nearest_0.25deg_cell_centre",
                    "temporal:same_utc_day_no_interpolation",
                    "unit:identity_degree_Celsius",
                ],
            )
        )

    n_dropped_qc = rejected.get("qc_not_documented_accepted", 0)
    n_total_rejected = sum(rejected.values())
    n_unique_platforms = len({p.platform_or_station_id for p in pairs})
    n_calendar_dates = len({p.oisst_day for p in pairs})
    logger.info(
        "match_near_surface_to_oisst: %d matched pairs, %d unique platforms, "
        "%d calendar dates; %d observations rejected (%d failed QC state gate, %d other)",
        len(pairs),
        n_unique_platforms,
        n_calendar_dates,
        n_total_rejected,
        n_dropped_qc,
        n_total_rejected - n_dropped_qc,
    )

    if not pairs:
        logger.warning(
            "match_near_surface_to_oisst: zero matched pairs from %d input observations — "
            "check domain bbox, depth window, QC states (%s), and OISST grid coverage",
            len(obs_list),
            sorted(_ACCEPTED_QC_STATES),
        )

    if rejected:
        notes.append(
            "Rejected candidate pairs by reason: "
            + ", ".join(f"{k}={v}" for k, v in sorted(rejected.items()))
        )
    notes.append(
        "No interpolation, gap filling, or cross-day matching was applied; "
        "each pair is a same-day nearest-cell co-location."
    )
    return pairs, rejected, notes
