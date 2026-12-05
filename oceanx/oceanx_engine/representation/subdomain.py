"""
Spatial subdomain contract helpers.

A spatial subdomain is a *controlled*, strictly nested geographic restriction of
the baseline evidence domain. It is a distinct representation dimension
(``spatial_subdomain``), not a spatial-resolution change: the native 0.25° grid,
temporal cadence, study period, and evidence composition are held fixed.

This module is deliberately dependency-light so that manifest construction,
API validation, and the scientific evidence validator can share one definition
of nesting and grid alignment without importing the materialization stack.
"""

from __future__ import annotations

from typing import Dict, Mapping, Sequence

BBOX_KEYS = ("lat_min", "lat_max", "lon_min", "lon_max")
NATIVE_GRID_RESOLUTION_DEG = 0.25


class SpatialSubdomainValidationError(ValueError):
    """Raised when a proposed subdomain violates the controlled contract."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


def normalize_bbox(bbox: Mapping[str, float]) -> Dict[str, float]:
    """Return a plain float bounding box, rejecting missing or non-finite keys."""
    missing = [key for key in BBOX_KEYS if key not in bbox]
    if missing:
        raise SpatialSubdomainValidationError(
            "MISSING_KEYS",
            f"Spatial subdomain bounding_box must include keys {list(BBOX_KEYS)}; missing {missing}.",
        )

    normalized: Dict[str, float] = {}
    for key in BBOX_KEYS:
        try:
            value = float(bbox[key])
        except (TypeError, ValueError) as exc:
            raise SpatialSubdomainValidationError(
                "NONFINITE",
                f"Spatial subdomain coordinate {key}={bbox[key]!r} is not a finite number.",
            ) from exc
        if value != value or value in (float("inf"), float("-inf")):
            raise SpatialSubdomainValidationError(
                "NONFINITE",
                f"Spatial subdomain coordinate {key}={bbox[key]!r} is not a finite number.",
            )
        normalized[key] = value
    return normalized


def bboxes_equal(
    a: Mapping[str, float],
    b: Mapping[str, float],
    *,
    tolerance: float = 1e-6,
) -> bool:
    """Compare two bounding boxes with a small numeric tolerance."""
    try:
        aa = normalize_bbox(a)
        bb = normalize_bbox(b)
    except SpatialSubdomainValidationError:
        return False
    return all(abs(aa[key] - bb[key]) <= tolerance for key in BBOX_KEYS)


def validate_spatial_subdomain_bbox(
    bbox: Mapping[str, float],
    baseline_bbox: Mapping[str, float],
    *,
    grid_resolution_deg: float = NATIVE_GRID_RESOLUTION_DEG,
    tolerance: float = 1e-6,
) -> Dict[str, float]:
    """
    Validate that ``bbox`` is a strictly nested, native-grid-aligned subdomain.

    The baseline bounding box describes grid *cell edges*. A valid subdomain must
    share those edge conventions and align to integer multiples of the native
    grid resolution relative to the baseline edges. Subdomains may share one or
    more baseline boundaries, but must be strictly smaller in at least one axis.
    """
    candidate = normalize_bbox(bbox)
    baseline = normalize_bbox(baseline_bbox)

    if candidate["lat_max"] <= candidate["lat_min"] or candidate["lon_max"] <= candidate["lon_min"]:
        raise SpatialSubdomainValidationError(
            "INVERTED_OR_EMPTY",
            "Spatial subdomain must satisfy lat_min < lat_max and lon_min < lon_max; "
            f"got lat=[{candidate['lat_min']}, {candidate['lat_max']}], "
            f"lon=[{candidate['lon_min']}, {candidate['lon_max']}].",
        )

    nested = (
        candidate["lat_min"] >= baseline["lat_min"] - tolerance
        and candidate["lat_max"] <= baseline["lat_max"] + tolerance
        and candidate["lon_min"] >= baseline["lon_min"] - tolerance
        and candidate["lon_max"] <= baseline["lon_max"] + tolerance
    )
    if not nested:
        raise SpatialSubdomainValidationError(
            "NOT_NESTED",
            f"Spatial subdomain {candidate} must be strictly nested within baseline domain {baseline}.",
        )

    same_lat_span = abs(
        (candidate["lat_max"] - candidate["lat_min"]) - (baseline["lat_max"] - baseline["lat_min"])
    ) <= tolerance
    same_lon_span = abs(
        (candidate["lon_max"] - candidate["lon_min"]) - (baseline["lon_max"] - baseline["lon_min"])
    ) <= tolerance
    if same_lat_span and same_lon_span:
        raise SpatialSubdomainValidationError(
            "NOT_A_SUBDOMAIN",
            f"Spatial subdomain {candidate} is identical to the baseline domain {baseline}; "
            "a subdomain alternative must restrict geographic support.",
        )

    resolution = float(grid_resolution_deg)
    if not resolution > 0.0:
        raise SpatialSubdomainValidationError(
            "INVALID_RESOLUTION",
            f"grid_resolution_deg must be positive, got {grid_resolution_deg}.",
        )

    for key in BBOX_KEYS:
        steps = (candidate[key] - baseline[key]) / resolution
        if abs(steps - round(steps)) > 1e-6:
            raise SpatialSubdomainValidationError(
                "NOT_GRID_ALIGNED",
                f"Spatial subdomain edge {key}={candidate[key]} is not aligned to the "
                f"{resolution:g}° baseline grid anchored at {baseline[key]}.",
            )

    return candidate


def infer_grid_edge_bbox(
    lats: Sequence[float],
    lons: Sequence[float],
    *,
    fallback_resolution_deg: float = NATIVE_GRID_RESOLUTION_DEG,
) -> Dict[str, float]:
    """Infer the cell-edge bounding box of a regular lon/lat cell-center grid."""
    if len(lats) == 0 or len(lons) == 0:
        raise SpatialSubdomainValidationError(
            "EMPTY_GRID",
            "Cannot infer a bounding box from an empty latitude or longitude coordinate.",
        )

    def _spacing(values: Sequence[float]) -> float:
        positive = [
            abs(float(values[i + 1]) - float(values[i]))
            for i in range(len(values) - 1)
            if abs(float(values[i + 1]) - float(values[i])) > 0.0
        ]
        return min(positive) if positive else float(fallback_resolution_deg)

    dlat = _spacing(lats)
    dlon = _spacing(lons)
    lat_low, lat_high = sorted((float(min(lats)), float(max(lats))))
    lon_low, lon_high = sorted((float(min(lons)), float(max(lons))))
    return {
        "lat_min": lat_low - dlat / 2.0,
        "lat_max": lat_high + dlat / 2.0,
        "lon_min": lon_low - dlon / 2.0,
        "lon_max": lon_high + dlon / 2.0,
    }


def format_spatial_subdomain_rep_id(bbox: Mapping[str, float]) -> str:
    """Build a deterministic representation ID from a normalized subdomain."""
    candidate = normalize_bbox(bbox)

    def _token(value: float) -> str:
        return f"{round(float(value), 4):.2f}".replace("-", "m").replace(".", "p")

    return "REP_SUBDOMAIN_" + "_".join(_token(candidate[key]) for key in BBOX_KEYS)


__all__ = [
    "BBOX_KEYS",
    "NATIVE_GRID_RESOLUTION_DEG",
    "SpatialSubdomainValidationError",
    "bboxes_equal",
    "format_spatial_subdomain_rep_id",
    "infer_grid_edge_bbox",
    "normalize_bbox",
    "validate_spatial_subdomain_bbox",
]
