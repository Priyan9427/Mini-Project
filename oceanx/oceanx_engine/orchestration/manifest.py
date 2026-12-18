"""
Frozen experiment design generator and reproducible manifest builder.

Creates the authoritative one-factor-at-a-time experiment design around REP_0:
- Baseline: REP_0 (Daily 0.25°)
- Comparison 1: REP_0 vs REP_1 (Temporal Aggregation: Weekly 0.25°)
- Comparison 2: REP_0 vs REP_2 (Temporal Aggregation: Monthly 0.25°)
- Comparison 3: REP_0 vs REP_3 (Spatial Coarsening: Daily 0.50°)
- Comparison 4: REP_0 vs REP_4 (Spatial Coarsening: Daily 1.00°)

Computes bit-for-bit deterministic RFC 8785 canonical digests for manifest verification.
"""

from datetime import datetime, timezone
import uuid
from typing import Any, Dict, List, Optional
import pydantic

from oceanx.oceanx_engine.config.settings import settings
from oceanx.oceanx_engine.orchestration.contracts import (
    AnalysisSpecification,
    CapabilityStatus,
    ComparisonSpecification,
    EvidenceComposition,
    EvidenceConfiguration,
    EvidenceRepresentation,
    ExperimentManifestModel,
)
from oceanx.oceanx_engine.representation.canonicalization import compute_canonical_sha256
from oceanx.oceanx_engine.representation.sampling import (
    ALLOWED_SAMPLING_STRATEGIES,
    format_sampling_rep_id,
)
from oceanx.oceanx_engine.representation.subdomain import (
    format_spatial_subdomain_rep_id,
    validate_spatial_subdomain_bbox,
)

SUPPORTED_TEMPORAL_ALTERNATIVES = ("weekly", "monthly")
SUPPORTED_SPATIAL_ALTERNATIVES = (0.50, 1.00)


def create_frozen_evidence_configurations(
    start_date: str = "2021-01-01",
    end_date: str = "2025-12-31",
    lat_min: float = 5.0,
    lat_max: float = 15.0,
    lon_min: float = 80.0,
    lon_max: float = 90.0,
) -> Dict[str, EvidenceConfiguration]:
    """
    Construct the authoritative frozen evidence configurations for REP_0 through REP_4.
    """
    bbox = {
        "lat_min": float(lat_min),
        "lat_max": float(lat_max),
        "lon_min": float(lon_min),
        "lon_max": float(lon_max),
    }
    period = {
        "start_date": str(start_date),
        "end_date": str(end_date),
    }

    base_composition = EvidenceComposition(
        source_dataset="NOAA Daily Optimum Interpolation SST (OISST) v2.1",
        product_type="AVHRR-only",
        source_version="v02r01",
        source_inclusion_rules={"sources": ["AVHRR-only Daily"]},
        status=CapabilityStatus.SUPPORTED,
        multi_sensor_satellite=CapabilityStatus.UNSUPPORTED,
        in_situ_argo=CapabilityStatus.UNSUPPORTED,
        depth_representation=CapabilityStatus.UNSUPPORTED,
        source_removal_experiments=CapabilityStatus.UNSUPPORTED,
    )

    configs = {
        "REP_0": EvidenceConfiguration(
            representation=EvidenceRepresentation(
                temporal_resolution="daily",
                spatial_resolution=0.25,
                bounding_box=bbox,
                study_period=period,
                geographic_mask="NOAA official landsea mask",
                min_valid_fraction=0.50,
            ),
            composition=base_composition,
        ),
        "REP_1": EvidenceConfiguration(
            representation=EvidenceRepresentation(
                temporal_resolution="weekly",
                spatial_resolution=0.25,
                bounding_box=bbox,
                study_period=period,
                geographic_mask="NOAA official landsea mask",
                min_valid_fraction=0.50,
            ),
            composition=base_composition,
        ),
        "REP_2": EvidenceConfiguration(
            representation=EvidenceRepresentation(
                temporal_resolution="monthly",
                spatial_resolution=0.25,
                bounding_box=bbox,
                study_period=period,
                geographic_mask="NOAA official landsea mask",
                min_valid_fraction=0.50,
            ),
            composition=base_composition,
        ),
        "REP_3": EvidenceConfiguration(
            representation=EvidenceRepresentation(
                temporal_resolution="daily",
                spatial_resolution=0.50,
                bounding_box=bbox,
                study_period=period,
                geographic_mask="NOAA official landsea mask",
                min_valid_fraction=0.50,
            ),
            composition=base_composition,
        ),
        "REP_4": EvidenceConfiguration(
            representation=EvidenceRepresentation(
                temporal_resolution="daily",
                spatial_resolution=1.00,
                bounding_box=bbox,
                study_period=period,
                geographic_mask="NOAA official landsea mask",
                min_valid_fraction=0.50,
            ),
            composition=base_composition,
        ),
    }
    return configs


def create_frozen_comparisons(
    analysis_spec: AnalysisSpecification,
    configs: Dict[str, EvidenceConfiguration],
) -> List[ComparisonSpecification]:
    """
    Construct the one-factor-at-a-time comparison specifications around REP_0.
    """
    rep0_rep = configs["REP_0"].representation
    source_name = configs["REP_0"].composition.source_dataset

    comparisons = [
        ComparisonSpecification(
            comparison_id="REP_0_vs_REP_1",
            baseline_id="REP_0",
            alternative_id="REP_1",
            changed_dimension="temporal_resolution",
            fixed_dimensions={
                "spatial_resolution": rep0_rep.spatial_resolution,
                "bounding_box": rep0_rep.bounding_box,
                "study_period": rep0_rep.study_period,
                "min_valid_fraction": rep0_rep.min_valid_fraction,
                "source_dataset": source_name,
            },
            source_identity=source_name,
            expected_comparability=(
                "Weekly aggregation preserves underlying SST trends while damping high-frequency "
                "synoptic-scale variability. Paired testing isolates the effect of weekly temporal binning."
            ),
            statistical_comparison_method=(
                "Synchronous Paired Moving Block Bootstrap + Two One-Sided Tests (TOST) Equivalence"
            ),
        ),
        ComparisonSpecification(
            comparison_id="REP_0_vs_REP_2",
            baseline_id="REP_0",
            alternative_id="REP_2",
            changed_dimension="temporal_resolution",
            fixed_dimensions={
                "spatial_resolution": rep0_rep.spatial_resolution,
                "bounding_box": rep0_rep.bounding_box,
                "study_period": rep0_rep.study_period,
                "min_valid_fraction": rep0_rep.min_valid_fraction,
                "source_dataset": source_name,
            },
            source_identity=source_name,
            expected_comparability=(
                "Monthly calendar aggregation isolates seasonal and interannual signals. "
                "Paired testing determines whether monthly binning shifts trend estimates beyond PROT."
            ),
            statistical_comparison_method=(
                "Synchronous Paired Moving Block Bootstrap + Two One-Sided Tests (TOST) Equivalence"
            ),
        ),
        ComparisonSpecification(
            comparison_id="REP_0_vs_REP_3",
            baseline_id="REP_0",
            alternative_id="REP_3",
            changed_dimension="spatial_resolution",
            fixed_dimensions={
                "temporal_resolution": rep0_rep.temporal_resolution,
                "bounding_box": rep0_rep.bounding_box,
                "study_period": rep0_rep.study_period,
                "min_valid_fraction": rep0_rep.min_valid_fraction,
                "source_dataset": source_name,
            },
            source_identity=source_name,
            expected_comparability=(
                "Spatial coarsening from 0.25° to 0.50° via spherical quadrangle area weighting preserves "
                "effective ocean area while filtering mesoscale eddy gradients."
            ),
            statistical_comparison_method=(
                "Synchronous Paired Moving Block Bootstrap + Two One-Sided Tests (TOST) Equivalence"
            ),
        ),
        ComparisonSpecification(
            comparison_id="REP_0_vs_REP_4",
            baseline_id="REP_0",
            alternative_id="REP_4",
            changed_dimension="spatial_resolution",
            fixed_dimensions={
                "temporal_resolution": rep0_rep.temporal_resolution,
                "bounding_box": rep0_rep.bounding_box,
                "study_period": rep0_rep.study_period,
                "min_valid_fraction": rep0_rep.min_valid_fraction,
                "source_dataset": source_name,
            },
            source_identity=source_name,
            expected_comparability=(
                "Spatial coarsening from 0.25° to 1.00° tests whether large-scale climate models at 1-degree "
                "resolution preserve Bay of Bengal regional trends without subgrid masking bias."
            ),
            statistical_comparison_method=(
                "Synchronous Paired Moving Block Bootstrap + Two One-Sided Tests (TOST) Equivalence"
            ),
        ),
    ]
    return comparisons


def validate_domain_spatial_compatibility(
    lat_min: float,
    lat_max: float,
    lon_min: float,
    lon_max: float,
    spatial_resolutions: List[float],
) -> None:
    """Validate that domain spans cleanly align with 0.25 deg grid and requested coarse resolutions."""
    lat_span = float(lat_max) - float(lat_min)
    lon_span = float(lon_max) - float(lon_min)
    n_lat_f = lat_span / 0.25
    n_lon_f = lon_span / 0.25
    if abs(n_lat_f - round(n_lat_f)) > 1e-4 or abs(n_lon_f - round(n_lon_f)) > 1e-4:
        raise ValueError(
            f"Domain span ({lat_span:.3f} deg lat x {lon_span:.3f} deg lon) must be an exact multiple of 0.25 deg."
        )
    n_lat = int(round(n_lat_f))
    n_lon = int(round(n_lon_f))
    for res in spatial_resolutions:
        res_f = round(float(res), 2)
        if res_f not in SUPPORTED_SPATIAL_ALTERNATIVES:
            raise ValueError(
                f"Unsupported alternative spatial resolution {res}. Supported alternatives: {SUPPORTED_SPATIAL_ALTERNATIVES}."
            )
        factor = int(round(res_f / 0.25))
        if n_lat < factor or n_lon < factor or (n_lat % factor != 0) or (n_lon % factor != 0):
            raise ValueError(
                f"Domain grid ({n_lat}x{n_lon} cells at 0.25 deg) is incompatible with {res_f:.2f} deg coarsening "
                f"(requires lat and lon 0.25 deg cell counts divisible by {factor})."
            )


def create_configured_evidence_configurations(
    start_date: str = "2021-01-01",
    end_date: str = "2025-12-31",
    lat_min: float = 5.0,
    lat_max: float = 15.0,
    lon_min: float = 80.0,
    lon_max: float = 90.0,
    temporal_resolutions: Optional[List[str]] = None,
    spatial_resolutions: Optional[List[float]] = None,
    sampling_densities: Optional[List[float]] = None,
    spatial_subdomains: Optional[List[Dict[str, float]]] = None,
    sampling_strategy: str = "stratified_observation",
    sampling_seed: int = 42,
    seasonal_selections: Optional[List[List[int]]] = None,
) -> Dict[str, EvidenceConfiguration]:
    """Build configurable multi-dimension evidence configurations anchored to REP_0."""
    t_list = list(dict.fromkeys(
        str(t).strip().lower()
        for t in (SUPPORTED_TEMPORAL_ALTERNATIVES if temporal_resolutions is None else temporal_resolutions)
    ))
    s_list = list(dict.fromkeys(
        round(float(s), 2)
        for s in (SUPPORTED_SPATIAL_ALTERNATIVES if spatial_resolutions is None else spatial_resolutions)
    ))
    d_list = list(dict.fromkeys(
        round(float(d), 4)
        for d in ([] if sampling_densities is None else sampling_densities)
    ))

    baseline_bbox = {
        "lat_min": float(lat_min),
        "lat_max": float(lat_max),
        "lon_min": float(lon_min),
        "lon_max": float(lon_max),
    }
    sub_list: List[Dict[str, float]] = []
    seen_subdomains: set[tuple[float, float, float, float]] = set()
    for raw_subdomain in spatial_subdomains or []:
        sub_bbox = validate_spatial_subdomain_bbox(raw_subdomain, baseline_bbox)
        key = (
            sub_bbox["lat_min"],
            sub_bbox["lat_max"],
            sub_bbox["lon_min"],
            sub_bbox["lon_max"],
        )
        if key not in seen_subdomains:
            seen_subdomains.add(key)
            sub_list.append(sub_bbox)

    for t in t_list:
        if t not in SUPPORTED_TEMPORAL_ALTERNATIVES:
            raise ValueError(
                f"Unsupported alternative temporal resolution {t!r}. Allowed: {SUPPORTED_TEMPORAL_ALTERNATIVES}."
            )
    validate_domain_spatial_compatibility(lat_min, lat_max, lon_min, lon_max, s_list)

    if sampling_strategy not in ALLOWED_SAMPLING_STRATEGIES:
        raise ValueError(
            f"Unsupported sampling strategy {sampling_strategy!r}. Allowed: {ALLOWED_SAMPLING_STRATEGIES}."
        )
    if int(sampling_seed) < 0:
        raise ValueError(f"sampling_seed must be non-negative, got {sampling_seed}.")
    for d in d_list:
        if d <= 0.0 or d >= 1.0:
            raise ValueError(
                f"Alternative sampling_density must be strictly within (0.0, 1.0), got {d}."
            )

    # Normalize seasonal selections: deduplicate, validate month numbers
    season_list: List[List[int]] = []
    for months in (seasonal_selections or []):
        clean = sorted(set(int(m) for m in months if 1 <= int(m) <= 12))
        if len(clean) >= 2 and clean not in season_list:  # At least 2 distinct months
            season_list.append(clean)

    if len(t_list) + len(s_list) + len(d_list) + len(sub_list) + len(season_list) == 0:
        raise ValueError(
            "At least one alternative representation must be selected across temporal_resolutions, "
            "spatial_resolutions, sampling_densities, spatial_subdomains, or seasonal_selections."
        )

    base_all = create_frozen_evidence_configurations(
        start_date=start_date,
        end_date=end_date,
        lat_min=lat_min,
        lat_max=lat_max,
        lon_min=lon_min,
        lon_max=lon_max,
    )
    configs: Dict[str, EvidenceConfiguration] = {"REP_0": base_all["REP_0"]}
    if "weekly" in t_list:
        configs["REP_1"] = base_all["REP_1"]
    if "monthly" in t_list:
        configs["REP_2"] = base_all["REP_2"]
    if 0.50 in s_list:
        configs["REP_3"] = base_all["REP_3"]
    if 1.00 in s_list:
        configs["REP_4"] = base_all["REP_4"]

    rep0_rep = base_all["REP_0"].representation
    base_composition = base_all["REP_0"].composition
    strategy_labels = {
        "stratified_observation": "Stratified Daily Cell-Obs",
        "spatial_pixel": "Spatial Pixel Subset",
        "temporal_random": "Temporal Date Subset",
    }
    strat_label = strategy_labels.get(sampling_strategy, sampling_strategy)
    for d in d_list:
        samp_id = format_sampling_rep_id(d)
        configs[samp_id] = EvidenceConfiguration(
            representation=EvidenceRepresentation(
                temporal_resolution="daily",
                spatial_resolution=0.25,
                bounding_box=dict(rep0_rep.bounding_box),
                study_period=dict(rep0_rep.study_period),
                geographic_mask=rep0_rep.geographic_mask,
                min_valid_fraction=rep0_rep.min_valid_fraction,
                representation_id=samp_id,
                representation_name=f"Sampling {d:.0%} ({strat_label})",
                dimension_role="sampling_density",
                sampling_density=d,
                sampling_strategy=sampling_strategy,  # type: ignore[arg-type]
                sampling_seed=int(sampling_seed),
            ),
            composition=base_composition,
        )

    for sub_bbox in sub_list:
        sub_id = format_spatial_subdomain_rep_id(sub_bbox)
        configs[sub_id] = EvidenceConfiguration(
            representation=EvidenceRepresentation(
                temporal_resolution="daily",
                spatial_resolution=0.25,
                bounding_box=dict(sub_bbox),
                study_period=dict(rep0_rep.study_period),
                geographic_mask=rep0_rep.geographic_mask,
                min_valid_fraction=rep0_rep.min_valid_fraction,
                representation_id=sub_id,
                representation_name=(
                    "Nested Spatial Subdomain "
                    f"{sub_bbox['lat_min']:g}-{sub_bbox['lat_max']:g}°N, "
                    f"{sub_bbox['lon_min']:g}-{sub_bbox['lon_max']:g}°E"
                ),
                dimension_role="spatial_subdomain",
            ),
            composition=base_composition,
        )

    # Seasonal selection alternatives (temporal_window dimension)
    _SEASON_LABELS = {
        (6, 7, 8, 9): "JJAS",
        (12, 1, 2): "DJF",
        (3, 4, 5): "MAM",
        (10, 11, 12): "OND",
    }
    for months in season_list:
        season_key = tuple(sorted(months))
        season_name = _SEASON_LABELS.get(season_key) or f"M{''.join(str(m) for m in season_key)}"
        rep_id = f"REP_WINDOW_{season_name}"
        configs[rep_id] = EvidenceConfiguration(
            representation=EvidenceRepresentation(
                temporal_resolution="daily",
                spatial_resolution=0.25,
                bounding_box=dict(rep0_rep.bounding_box),
                study_period=dict(rep0_rep.study_period),
                geographic_mask=rep0_rep.geographic_mask,
                min_valid_fraction=rep0_rep.min_valid_fraction,
                representation_id=rep_id,
                representation_name=f"Seasonal Window ({season_name})",
                dimension_role="temporal_window",
                seasonal_selections=list(months),
            ),
            composition=base_composition,
        )

    return configs


def create_configured_comparisons(
    analysis_spec: AnalysisSpecification,
    configs: Dict[str, EvidenceConfiguration],
) -> List[ComparisonSpecification]:
    """Construct controlled one-factor-at-a-time comparisons for all configured alternatives."""
    if set(configs.keys()) == {"REP_0", "REP_1", "REP_2", "REP_3", "REP_4"}:
        return create_frozen_comparisons(analysis_spec, configs)

    rep0_rep = configs["REP_0"].representation
    source_name = configs["REP_0"].composition.source_dataset
    canonical_comps = {
        c.alternative_id: c
        for c in create_frozen_comparisons(analysis_spec, create_frozen_evidence_configurations(
            start_date=rep0_rep.study_period["start_date"],
            end_date=rep0_rep.study_period["end_date"],
            lat_min=rep0_rep.bounding_box["lat_min"],
            lat_max=rep0_rep.bounding_box["lat_max"],
            lon_min=rep0_rep.bounding_box["lon_min"],
            lon_max=rep0_rep.bounding_box["lon_max"],
        ))
    }

    comparisons: List[ComparisonSpecification] = []
    for alt_id, alt_cfg in configs.items():
        if alt_id == "REP_0":
            continue
        if alt_id in canonical_comps:
            comparisons.append(canonical_comps[alt_id])
            continue

        alt_rep = alt_cfg.representation
        if alt_rep.dimension_role == "spatial_subdomain":
            sub_bbox = dict(alt_rep.bounding_box)
            comparisons.append(
                ComparisonSpecification(
                    comparison_id=f"REP_0_vs_{alt_id}",
                    baseline_id="REP_0",
                    alternative_id=alt_id,
                    changed_dimension="spatial_subdomain",
                    fixed_dimensions={
                        "temporal_resolution": rep0_rep.temporal_resolution,
                        "spatial_resolution": rep0_rep.spatial_resolution,
                        "study_period": rep0_rep.study_period,
                        "min_valid_fraction": rep0_rep.min_valid_fraction,
                        "source_dataset": source_name,
                    },
                    source_identity=source_name,
                    expected_comparability=(
                        "Explicit nested spatial subdomain "
                        f"[{sub_bbox['lat_min']:g}, {sub_bbox['lat_max']:g}]°N x "
                        f"[{sub_bbox['lon_min']:g}, {sub_bbox['lon_max']:g}]°E "
                        "holds source product, temporal cadence, native 0.25° resolution, "
                        "and study period fixed. The subdomain estimand is the area-weighted "
                        "mean over restricted geographic support, so the comparison is a "
                        "controlled geographic-sensitivity test rather than an identical-support "
                        "replicate of the full-domain finding."
                    ),
                    statistical_comparison_method=(
                        "Synchronous Paired Moving Block Bootstrap + Two One-Sided Tests (TOST) Equivalence"
                    ),
                )
            )
            continue

        # Temporal window / seasonal selection alternatives
        if alt_rep.dimension_role == "temporal_window":
            seasons = alt_rep.seasonal_selections or []
            season_label = alt_rep.representation_name or alt_id
            comparisons.append(
                ComparisonSpecification(
                    comparison_id=f"REP_0_vs_{alt_id}",
                    baseline_id="REP_0",
                    alternative_id=alt_id,
                    changed_dimension="temporal_window",
                    fixed_dimensions={
                        "temporal_resolution": rep0_rep.temporal_resolution,
                        "spatial_resolution": rep0_rep.spatial_resolution,
                        "bounding_box": rep0_rep.bounding_box,
                        "study_period": rep0_rep.study_period,
                        "min_valid_fraction": rep0_rep.min_valid_fraction,
                        "source_dataset": source_name,
                        "seasonal_selections": seasons,
                    },
                    source_identity=source_name,
                    expected_comparability=(
                        f"{season_label} seasonal selection filters the daily time series to "
                        f"months {seasons}, holding all other representation dimensions fixed. "
                        "With five years of daily OISST data, weekly and seasonal comparisons "
                        "are expected to be INCONCLUSIVE (SE too large for the ±0.010 °C/yr margin)."
                    ),
                    statistical_comparison_method=(
                        "Multi-Scale Cadence MBB (Quantile-Synchronized Approximation) + TOST"
                    ),
                )
            )
            continue

        # Sampling density alternatives (fallthrough)
        if alt_rep.sampling_density is None:
            # Unknown alternative type — create a generic comparison
            comparisons.append(
                ComparisonSpecification(
                    comparison_id=f"REP_0_vs_{alt_id}",
                    baseline_id="REP_0",
                    alternative_id=alt_id,
                    changed_dimension=alt_rep.dimension_role or "unknown",
                    fixed_dimensions={"source_dataset": source_name},
                    source_identity=source_name,
                    expected_comparability=f"Alternative representation {alt_id}.",
                    statistical_comparison_method="Method A SE + TOST",
                )
            )
            continue

        comparisons.append(
            ComparisonSpecification(
                comparison_id=f"REP_0_vs_{alt_id}",
                baseline_id="REP_0",
                alternative_id=alt_id,
                changed_dimension="sampling_density",
                fixed_dimensions={
                    "temporal_resolution": rep0_rep.temporal_resolution,
                    "spatial_resolution": rep0_rep.spatial_resolution,
                    "bounding_box": rep0_rep.bounding_box,
                    "study_period": rep0_rep.study_period,
                    "min_valid_fraction": rep0_rep.min_valid_fraction,
                    "source_dataset": source_name,
                    "sampling_strategy": alt_rep.sampling_strategy,
                    "sampling_seed": alt_rep.sampling_seed,
                },
                source_identity=source_name,
                expected_comparability=(
                    f"Deterministic {alt_rep.sampling_density:.0%} observational subsampling "
                    f"({alt_rep.sampling_strategy}, seed={alt_rep.sampling_seed}) evaluates whether "
                    f"reduced sampling density shifts Bay of Bengal trend estimates beyond PROT."
                ),
                statistical_comparison_method=(
                    "Independent Method A SE + Two One-Sided Tests (TOST) Equivalence (non-aggregated subsampling)"
                ),
            )
        )
    return comparisons


def build_experiment_manifest(
    experiment_id: Optional[str] = None,
    name: str = "OceanX Pilot 1-Factor Stability Experiment",
    start_date: str = "2021-01-01",
    end_date: str = "2025-12-31",
    lat_min: float = 5.0,
    lat_max: float = 15.0,
    lon_min: float = 80.0,
    lon_max: float = 90.0,
    analysis_spec: Optional[AnalysisSpecification] = None,
    temporal_resolutions: Optional[List[str]] = None,
    spatial_resolutions: Optional[List[float]] = None,
    sampling_densities: Optional[List[float]] = None,
    spatial_subdomains: Optional[List[Dict[str, float]]] = None,
    sampling_strategy: Optional[str] = None,
    sampling_seed: Optional[int] = None,
    description: Optional[str] = None,
    research_question: Optional[str] = None,
    seasonal_selections: Optional[List[List[int]]] = None,
) -> ExperimentManifestModel:
    """
    Construct, validate, and cryptographically hash an authoritative ExperimentManifestModel.
    """
    if experiment_id is None:
        experiment_id = str(uuid.uuid4())

    if analysis_spec is None:
        analysis_spec = AnalysisSpecification()

    has_custom_selection = (
        temporal_resolutions is not None
        or spatial_resolutions is not None
        or bool(sampling_densities)
        or bool(spatial_subdomains)
        or bool(seasonal_selections)
    )
    if has_custom_selection:
        configs = create_configured_evidence_configurations(
            start_date=start_date,
            end_date=end_date,
            lat_min=lat_min,
            lat_max=lat_max,
            lon_min=lon_min,
            lon_max=lon_max,
            temporal_resolutions=temporal_resolutions,
            spatial_resolutions=spatial_resolutions,
            sampling_densities=sampling_densities,
            spatial_subdomains=spatial_subdomains,
            sampling_strategy=sampling_strategy or "stratified_observation",
            sampling_seed=42 if sampling_seed is None else int(sampling_seed),
            seasonal_selections=seasonal_selections,
        )
        comparisons = create_configured_comparisons(analysis_spec=analysis_spec, configs=configs)
    else:
        configs = create_frozen_evidence_configurations(
            start_date=start_date,
            end_date=end_date,
            lat_min=lat_min,
            lat_max=lat_max,
            lon_min=lon_min,
            lon_max=lon_max,
        )
        comparisons = create_frozen_comparisons(
            analysis_spec=analysis_spec,
            configs=configs,
        )

    now_utc = datetime.now(timezone.utc).isoformat()
    clean_desc = description.strip() if isinstance(description, str) and description.strip() else None
    clean_rq = research_question.strip() if isinstance(research_question, str) and research_question.strip() else None

    # Create dictionary payload for canonical hashing (excluding manifest_hash and unset optional metadata)
    manifest_payload: Dict[str, Any] = {
        "manifest_version": "1.0.0",
        "experiment_id": experiment_id,
        "name": name,
        "created_at_utc": now_utc,
        "representations": {k: v.to_canonical_manifest_dict() for k, v in configs.items()},
        "analysis_specification": analysis_spec.to_canonical_manifest_dict(profile="v3_seasonal_26"),
        "comparisons": [c.model_dump() for c in comparisons],
    }
    if clean_desc is not None:
        manifest_payload["description"] = clean_desc
    if clean_rq is not None:
        manifest_payload["research_question"] = clean_rq

    manifest_hash = compute_canonical_sha256(manifest_payload)

    manifest_model = ExperimentManifestModel(
        manifest_version="1.0.0",
        experiment_id=experiment_id,
        name=name,
        description=clean_desc,
        research_question=clean_rq,
        created_at_utc=now_utc,
        representations=configs,
        analysis_specification=analysis_spec,
        comparisons=comparisons,
        manifest_hash=manifest_hash,
    )
    manifest_model.set_verified_profile_id("v3_seasonal_26")
    return manifest_model
