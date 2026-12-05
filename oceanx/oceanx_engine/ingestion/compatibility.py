"""
Source Compatibility & Evidence Harmonization Assessment Engine.

Evaluates whether two observational datasets (or NOAA OISST baseline + an
alternative source/depth subset) can be scientifically compared, and on which
dimensions limitations or hard incompatibilities exist.

CRITICAL SCIENTIFIC INVARIANT:
- OceanX's approved inference machinery (Model A HAC + Method A / constrained
  Method B MBB + TOST equivalence + Option A RSI) is ONLY mathematically and
  statistically validated for gridded NOAA OISST representation axes
  (temporal cadence, spatial coarsening, sampling density).
- Comparing heterogeneous ocean observing systems (e.g., gridded L4 satellite SST
  vs Lagrangian ARGO float profiles vs fixed Eulerian RAMA moorings, or surface vs
  subsurface thermal layers) MUST NEVER silently invoke gridded PMBB/TOST as if
  sensors were interchangeable. Cross-sensor joint causal/equivalence inference
  is explicitly reported as UNSUPPORTED until a formally ratified multisource
  statistical harmonization protocol exists.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from oceanx.oceanx_engine.ingestion.sources_contracts import (
    CompatibilityDimensionResult,
    CompatibilityReport,
    CompatibilityStatus,
    DepthRange,
    DepthScope,
    ObservationGeometry,
    QCAccounting,
    SourceDatasetRecord,
    SourceSystem,
    SourceVariableSpec,
    SpatialExtentSummary,
    TemporalExtentSummary,
)


_TEMPERATURE_UNIT_ALIASES = {
    "degc",
    "deg_c",
    "degree_celsius",
    "degrees_celsius",
    "celsius",
    "°c",
    "c",
}
_KELVIN_ALIASES = {"k", "kelvin", "degk"}


def normalize_unit_family(units: Optional[str]) -> str:
    if not units or not str(units).strip():
        return "unknown"
    u = str(units).strip().lower().replace(" ", "")
    if u in _TEMPERATURE_UNIT_ALIASES:
        return "degC"
    if u in _KELVIN_ALIASES:
        return "kelvin"
    if u in {"psu", "1e-3", "practical_salinity_unit", "pss-78"}:
        return "psu"
    if u in {"dbar", "decibar", "decibars"}:
        return "dbar"
    if u in {"m", "meter", "meters", "metre"}:
        return "m"
    return u


def _bbox_intersection(a: SpatialExtentSummary, b: SpatialExtentSummary) -> Optional[Dict[str, float]]:
    if None in (a.lat_min, a.lat_max, a.lon_min, a.lon_max, b.lat_min, b.lat_max, b.lon_min, b.lon_max):
        return None
    lat_min = max(float(a.lat_min), float(b.lat_min))
    lat_max = min(float(a.lat_max), float(b.lat_max))
    lon_min = max(float(a.lon_min), float(b.lon_min))
    lon_max = min(float(a.lon_max), float(b.lon_max))
    if lat_min > lat_max or lon_min > lon_max:
        return None
    return {
        "lat_min": round(lat_min, 4),
        "lat_max": round(lat_max, 4),
        "lon_min": round(lon_min, 4),
        "lon_max": round(lon_max, 4),
    }


def _parse_iso_date(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    clean = str(ts).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(clean)
    except ValueError:
        try:
            return datetime.strptime(clean[:10], "%Y-%m-%d")
        except ValueError:
            return None


def _temporal_overlap_days(a: TemporalExtentSummary, b: TemporalExtentSummary) -> Tuple[Optional[int], Optional[str], Optional[str]]:
    a0, a1 = _parse_iso_date(a.start_utc), _parse_iso_date(a.end_utc)
    b0, b1 = _parse_iso_date(b.start_utc), _parse_iso_date(b.end_utc)
    if a0 is None or a1 is None or b0 is None or b1 is None:
        return None, None, None
    # Normalize naive vs aware to date level for overlap calculation
    d0 = max(a0.date(), b0.date())
    d1 = min(a1.date(), b1.date())
    if d1 < d0:
        return 0, None, None
    return (d1 - d0).days + 1, d0.isoformat(), d1.isoformat()


def _worst_status(statuses: List[CompatibilityStatus]) -> CompatibilityStatus:
    order = {
        CompatibilityStatus.COMPATIBLE: 0,
        CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS: 1,
        CompatibilityStatus.INSUFFICIENT_METADATA: 2,
        CompatibilityStatus.NOT_COMPATIBLE: 3,
    }
    return max(statuses, key=lambda s: order[s])


def evaluate_source_compatibility(
    baseline: SourceDatasetRecord,
    comparison: SourceDatasetRecord,
    near_surface_max_depth_m: float = 5.0,
) -> CompatibilityReport:
    """
    Evaluate full scientific compatibility between two observational source datasets.

    Returns explicit per-dimension assessments plus overall status and whether
    OceanX statistical equivalence testing is supported or UNSUPPORTED.
    """
    dimensions: List[CompatibilityDimensionResult] = []
    limitations: List[str] = []
    recommendations: List[str] = []

    # 1. Physical Variable Compatibility
    v1, v2 = baseline.primary_variable, comparison.primary_variable
    if v1.canonical_quantity == "other" or v2.canonical_quantity == "other":
        var_status = CompatibilityStatus.INSUFFICIENT_METADATA
        var_msg = f"Uncanonicalized variable comparison ({v1.name} vs {v2.name})."
    elif v1.canonical_quantity != v2.canonical_quantity:
        var_status = CompatibilityStatus.NOT_COMPATIBLE
        var_msg = (
            f"Incompatible physical quantities: '{v1.name}' ({v1.canonical_quantity}) "
            f"cannot be equated with '{v2.name}' ({v2.canonical_quantity})."
        )
    elif (v1.standard_name == "sea_surface_temperature" and v2.standard_name == "sea_water_temperature") or (
        v2.standard_name == "sea_surface_temperature" and v1.standard_name == "sea_water_temperature"
    ):
        var_status = CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS
        var_msg = (
            "Both measure ocean temperature, but foundation/bulk satellite SST "
            "(sea_surface_temperature) differs physically from in-situ water temperature (sea_water_temperature)."
        )
        limitations.append("Satellite foundation SST vs in-situ thermistor temperature can exhibit diurnal warming/cool-skin offsets.")
    else:
        var_status = CompatibilityStatus.COMPATIBLE
        var_msg = f"Both datasets measure {v1.canonical_quantity} ({v1.name} vs {v2.name})."
    dimensions.append(CompatibilityDimensionResult(
        dimension="physical_variable",
        status=var_status,
        summary=var_msg,
        details={"baseline_var": v1.model_dump(), "comparison_var": v2.model_dump()},
    ))

    # 2. Units & Scale Compatibility
    u1, u2 = normalize_unit_family(v1.units), normalize_unit_family(v2.units)
    if u1 == "unknown" or u2 == "unknown":
        unit_status = CompatibilityStatus.INSUFFICIENT_METADATA
        unit_msg = f"Missing or unrecognized physical units ({v1.units!r} vs {v2.units!r})."
    elif u1 == u2:
        unit_status = CompatibilityStatus.COMPATIBLE
        unit_msg = f"Units harmonize natively on '{u1}' ({v1.units} vs {v2.units})."
    elif {u1, u2} == {"degC", "kelvin"}:
        unit_status = CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS
        unit_msg = f"Convertible temperature scale difference ({v1.units} vs {v2.units}; requires explicit -273.15 offset)."
        limitations.append("Kelvin-to-Celsius offset conversion required prior to summary comparison.")
    else:
        unit_status = CompatibilityStatus.NOT_COMPATIBLE
        unit_msg = f"Non-convertible units: {v1.units} ({u1}) vs {v2.units} ({u2})."
    dimensions.append(CompatibilityDimensionResult(
        dimension="units",
        status=unit_status,
        summary=unit_msg,
        details={"baseline_unit_family": u1, "comparison_unit_family": u2},
    ))

    # 3. Depth & Vertical Structure Compatibility
    d1, d2 = baseline.depth_range, comparison.depth_range
    if d1.depth_scope == DepthScope.UNKNOWN or d2.depth_scope == DepthScope.UNKNOWN:
        depth_status = CompatibilityStatus.INSUFFICIENT_METADATA
        depth_msg = "Depth or pressure metadata is missing or insufficient for one or both sources."
    elif d1.depth_scope == DepthScope.SATELLITE_SURFACE and d2.depth_scope == DepthScope.SUBSURFACE:
        depth_status = CompatibilityStatus.NOT_COMPATIBLE
        depth_msg = (
            f"Surface satellite SST (~0.2 m) is NOT comparable with subsurface layer "
            f"[{d2.min_depth_m} m, {d2.max_depth_m} m] due to vertical thermal stratification."
        )
    elif d2.depth_scope == DepthScope.SATELLITE_SURFACE and d1.depth_scope == DepthScope.SUBSURFACE:
        depth_status = CompatibilityStatus.NOT_COMPATIBLE
        depth_msg = (
            f"Subsurface layer [{d1.min_depth_m} m, {d1.max_depth_m} m] is NOT comparable with "
            f"surface satellite SST (~0.2 m)."
        )
    elif {d1.depth_scope, d2.depth_scope} == {DepthScope.SATELLITE_SURFACE, DepthScope.NEAR_SURFACE}:
        depth_status = CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS
        depth_msg = (
            f"Satellite foundation SST (~0.2 m) vs near-surface in-situ (<= {near_surface_max_depth_m} m): "
            "usable for exploratory near-surface co-location with explicit depth-mismatch disclosure."
        )
        limitations.append(f"Vertical sampling mismatch: satellite ~0.2 m foundation SST vs in-situ depth up to {d2.max_depth_m or d1.max_depth_m} m.")
    elif DepthScope.DEPTH_RESOLVED in (d1.depth_scope, d2.depth_scope) and (
        DepthScope.SATELLITE_SURFACE in (d1.depth_scope, d2.depth_scope)
    ):
        depth_status = CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS
        depth_msg = (
            "Full profile dataset contains both near-surface (<= 5 m) and deep subsurface measurements; "
            "surface comparisons MUST filter explicitly to <= 5 m rather than averaging over depth."
        )
        limitations.append("Must restrict profile/mooring dataset to explicit near-surface bin (e.g., 0–5 m) before SST comparison.")
        recommendations.append("Select an explicit depth slice (0–5 m near-surface) before comparing against NOAA OISST.")
    elif d1.depth_scope == d2.depth_scope:
        depth_status = CompatibilityStatus.COMPATIBLE
        depth_msg = f"Aligned vertical scope ({d1.depth_scope.value})."
    else:
        depth_status = CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS
        depth_msg = f"Partially aligned vertical scopes ({d1.depth_scope.value} vs {d2.depth_scope.value}); inspect depth bin boundaries."
    dimensions.append(CompatibilityDimensionResult(
        dimension="depth_vertical_scope",
        status=depth_status,
        summary=depth_msg,
        details={"baseline_depth": d1.model_dump(), "comparison_depth": d2.model_dump()},
    ))

    # 4. Spatial Support & Domain Overlap
    s1, s2 = baseline.spatial_extent, comparison.spatial_extent
    overlap_bbox = _bbox_intersection(s1, s2)
    if overlap_bbox is None:
        spatial_status = CompatibilityStatus.NOT_COMPATIBLE
        spatial_msg = (
            "Zero geographic bounding-box overlap between datasets "
            f"([{s1.lat_min},{s1.lat_max}]x[{s1.lon_min},{s1.lon_max}] vs "
            f"[{s2.lat_min},{s2.lat_max}]x[{s2.lon_min},{s2.lon_max}])."
        )
        recommendations.append("Adjust domain or ingest source records inside the overlapping geographic region.")
    elif baseline.observation_geometry != comparison.observation_geometry:
        spatial_status = CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS
        spatial_msg = (
            f"Geometries differ ({baseline.observation_geometry.value} vs {comparison.observation_geometry.value}); "
            "regional area-weighted means cannot be silently equated with sparse drifting floats or single moorings."
        )
        limitations.append(
            f"Spatial support mismatch ({baseline.observation_geometry.value} vs {comparison.observation_geometry.value}) precludes direct paired pixel inference."
        )
    else:
        spatial_status = CompatibilityStatus.COMPATIBLE
        spatial_msg = f"Compatible spatial geometry ({baseline.observation_geometry.value}) with overlapping bounds."
    dimensions.append(CompatibilityDimensionResult(
        dimension="spatial_support",
        status=spatial_status,
        summary=spatial_msg,
        details={"overlap_bbox": overlap_bbox},
    ))

    # 5. Temporal Overlap
    overlap_days, ov_start, ov_end = _temporal_overlap_days(baseline.temporal_extent, comparison.temporal_extent)
    if overlap_days is None:
        temp_status = CompatibilityStatus.INSUFFICIENT_METADATA
        temp_msg = "Temporal extent metadata unavailable."
    elif overlap_days <= 0:
        temp_status = CompatibilityStatus.NOT_COMPATIBLE
        temp_msg = (
            f"Zero temporal overlap ({baseline.temporal_extent.start_utc}..{baseline.temporal_extent.end_utc} "
            f"vs {comparison.temporal_extent.start_utc}..{comparison.temporal_extent.end_utc})."
        )
    elif overlap_days < 30:
        temp_status = CompatibilityStatus.NOT_COMPATIBLE
        temp_msg = f"Insufficient temporal overlap ({overlap_days} days; minimum 30 days required even for descriptive diagnostics)."
    elif overlap_days < 365:
        temp_status = CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS
        temp_msg = f"Partial temporal overlap ({overlap_days} days: {ov_start} to {ov_end}; < 1 full annual cycle)."
        limitations.append(f"Only {overlap_days} overlapping days; annual harmonic trend estimation is underdetermined.")
    else:
        temp_status = CompatibilityStatus.COMPATIBLE
        temp_msg = f"Substantial temporal overlap ({overlap_days} days: {ov_start} to {ov_end})."
    dimensions.append(CompatibilityDimensionResult(
        dimension="temporal_overlap",
        status=temp_status,
        summary=temp_msg,
        details={"overlap_days": overlap_days, "overlap_start": ov_start, "overlap_end": ov_end},
    ))

    # 6. QC & Data Mode Integrity
    q1, q2 = baseline.qc_accounting, comparison.qc_accounting
    if q1.accepted_measurements == 0 or q2.accepted_measurements == 0:
        qc_status = CompatibilityStatus.NOT_COMPATIBLE
        qc_msg = "Zero QC-accepted measurements in one or both datasets."
    elif q1.qc_standard == "unspecified" or q2.qc_standard == "unspecified":
        qc_status = CompatibilityStatus.INSUFFICIENT_METADATA
        qc_msg = "QC standard metadata is missing."
    elif q2.data_mode_counts.get("R", 0) > 0 or q1.valid_fraction < 0.7 or q2.valid_fraction < 0.7:
        qc_status = CompatibilityStatus.COMPATIBLE_WITH_LIMITATIONS
        qc_msg = (
            f"QC limitations present (valid fractions: {q1.valid_fraction:.1%} vs {q2.valid_fraction:.1%}; "
            f"real-time unadjusted profiles included: {q2.data_mode_counts.get('R', 0)})."
        )
        limitations.append("Includes real-time (R) or partially filtered QC observations; inspect delayed-mode vs real-time sensitivity.")
    else:
        qc_status = CompatibilityStatus.COMPATIBLE
        qc_msg = f"QC gates satisfied ({q1.accepted_measurements} vs {q2.accepted_measurements} accepted measurements)."
    dimensions.append(CompatibilityDimensionResult(
        dimension="qc_integrity",
        status=qc_status,
        summary=qc_msg,
        details={"baseline_valid_fraction": q1.valid_fraction, "comparison_valid_fraction": q2.valid_fraction},
    ))

    # 7. Statistical Inference Eligibility (Hard Scientific Boundary)
    same_gridded_oisst = (
        baseline.source_system == SourceSystem.NOAA_OISST
        and comparison.source_system == SourceSystem.NOAA_OISST
        and baseline.observation_geometry == ObservationGeometry.GRIDDED_2D
        and comparison.observation_geometry == ObservationGeometry.GRIDDED_2D
    )
    if same_gridded_oisst:
        inference_supported = True
        inference_policy_status = "SUPPORTED"
        supported_modes = [
            "Model A Harmonic Regression + Frequency-Aware HAC",
            "Politis-White Circular MBB (Method A default / 7-clause constrained Method B)",
            "TOST Equivalence Testing (PROT = 0.010 degC/yr) + Option A RSI",
        ]
        unsupported_reason = None
    else:
        inference_supported = False
        inference_policy_status = "UNSUPPORTED"
        supported_modes = [
            "Metadata & Coverage Diagnostics",
            "Colocated Descriptive Point-vs-Grid Summary (Non-Inferential)",
            "Vertical Depth-Bin Descriptive Profiling (No Interpolation)",
        ]
        unsupported_reason = (
            f"UNSUPPORTED statistical equivalence / trend-stability inference between "
            f"{baseline.source_system.value} ({baseline.observation_geometry.value}, {baseline.depth_range.depth_scope.value}) "
            f"and {comparison.source_system.value} ({comparison.observation_geometry.value}, {comparison.depth_range.depth_scope.value}). "
            "OceanX's approved PMBB + TOST + Option A RSI estimators are only ratified for gridded NOAA OISST v2.1 representations "
            "and must not be misapplied across heterogeneous sensor geometries, drifting floats, single moorings, or subsurface layers."
        )
        recommendations.append(
            "Use descriptive co-location diagnostics and provenance-tracked compatibility summaries; "
            "do not merge into a unified array or run TOST stability classification across disparate sources."
        )

    overall_status = _worst_status([d.status for d in dimensions])

    return CompatibilityReport(
        baseline_dataset_id=baseline.source_dataset_id,
        comparison_dataset_id=comparison.source_dataset_id,
        baseline_source=baseline.source_system,
        comparison_source=comparison.source_system,
        overall_status=overall_status,
        dimensions=dimensions,
        statistical_inference_supported=inference_supported,
        inference_policy_status=inference_policy_status,
        supported_analysis_modes=supported_modes,
        unsupported_reason=unsupported_reason,
        limitations=limitations,
        recommendations=recommendations,
        overlap_metrics={
            "overlap_bbox": overlap_bbox,
            "overlap_days": overlap_days,
            "overlap_start_utc": ov_start,
            "overlap_end_utc": ov_end,
        },
    )


def describe_noaa_oisst_source_record(
    dataset_id: str = "noaa_oisst_v21_bob",
    start_date: str = "2021-01-01",
    end_date: str = "2025-12-31",
    lat_min: float = 5.0,
    lat_max: float = 15.0,
    lon_min: float = 80.0,
    lon_max: float = 90.0,
    total_valid_dates: int = 1826,
    source_sha256: str = "noaa-oisst-v21-baseline",
) -> SourceDatasetRecord:
    """Construct a SourceDatasetRecord representing the authoritative NOAA OISST v2.1 baseline."""
    from oceanx.oceanx_engine.ingestion.sources_contracts import (
        SourceProvenanceRecord,
    )

    sst_spec = SourceVariableSpec(
        name="sst",
        standard_name="sea_surface_temperature",
        canonical_quantity="temperature",
        units="degree_Celsius",
        is_adjusted=True,
        qc_variable="ice / err / lsmask",
        notes="Optimal Interpolation daily L4 analysis (~0.2 m foundation SST)",
    )
    return SourceDatasetRecord(
        source_dataset_id=dataset_id,
        source_system=SourceSystem.NOAA_OISST,
        dataset_label=f"NOAA OISST v2.1 AVHRR-only Daily ({start_date}..{end_date})",
        observation_geometry=ObservationGeometry.GRIDDED_2D,
        variables=[
            sst_spec,
            SourceVariableSpec(
                name="anom",
                standard_name="sea_surface_temperature_anomaly",
                canonical_quantity="temperature",
                units="degree_Celsius",
                is_adjusted=True,
            ),
            SourceVariableSpec(
                name="err",
                standard_name="sea_surface_temperature_error",
                canonical_quantity="error",
                units="degree_Celsius",
            ),
        ],
        primary_variable=sst_spec,
        depth_range=DepthRange(
            min_depth_m=0.2,
            max_depth_m=0.2,
            nominal_depth_m=0.2,
            depth_scope=DepthScope.SATELLITE_SURFACE,
            depth_derivation_method="noaa_oisst_v21_foundation_bulk_sst_nominal_0.2m",
        ),
        spatial_extent=SpatialExtentSummary(
            lat_min=lat_min,
            lat_max=lat_max,
            lon_min=lon_min,
            lon_max=lon_max,
            inside_requested_domain_count=total_valid_dates,
            outside_requested_domain_count=0,
            requested_bbox={"lat_min": lat_min, "lat_max": lat_max, "lon_min": lon_min, "lon_max": lon_max},
        ),
        temporal_extent=TemporalExtentSummary(
            start_utc=f"{start_date}T00:00:00Z",
            end_utc=f"{end_date}T23:59:59Z",
            unique_dates=total_valid_dates,
            expected_nominal_cadence="daily",
            mean_observations_per_day=1.0,
        ),
        qc_accounting=QCAccounting(
            qc_standard="NOAA OISST v2.1 land-sea mask & interpolation error bounds",
            accepted_qc_flags=["ocean_unmasked_finite"],
            total_raw_measurements=total_valid_dates,
            accepted_measurements=total_valid_dates,
            valid_fraction=1.0 if total_valid_dates > 0 else 0.0,
            adjusted_preferred=True,
            adjusted_measurement_count=total_valid_dates,
        ),
        profile_count=total_valid_dates,
        platform_or_station_count=1,
        provenance=SourceProvenanceRecord(
            source_system=SourceSystem.NOAA_OISST,
            provider="NOAA NCEI",
            dataset_name="NOAA Daily OISST v2.1 AVHRR-only",
            endpoint_url="https://www.ncei.noaa.gov/data/sea-surface-temperature-optimum-interpolation/v2.1/access/avhrr/",
            combined_sha256=source_sha256,
        ),
    )
