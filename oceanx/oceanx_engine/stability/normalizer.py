"""
OceanX Implementation 04 — Phase 2: Finding Normalization Engine.

Converts heterogeneous investigation outputs (BaselineFindingRecord,
AlternativeRunRecord, RepresentationExecutionResult, or direct metric inputs)
into a uniform `NormalizedFinding` contract with explicit comparison-eligibility
gating so incomparable research questions, target variables, or missing data
are never silently compared or treated as stable.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Literal, Optional, Tuple
from pydantic import BaseModel, ConfigDict, Field, field_validator

from oceanx.oceanx_engine.evidence.schemas import EvidenceConfigSpec
from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    AlternativeRunRecord,
    BaselineFindingRecord,
    InvestigationRunOutcome,
)


EligibilityStatus = Literal[
    "ELIGIBLE",
    "INELIGIBLE_RESEARCH_QUESTION",
    "INELIGIBLE_VARIABLE",
    "INELIGIBLE_METHOD",
    "INELIGIBLE_DOMAIN",
    "MISSING_DATA",
    "UNSUPPORTED",
]

_EARTH_RADIUS_KM = 6371.0088
_SPATIAL_BBOX_KEYS = ("lat_min", "lat_max", "lon_min", "lon_max")


class SpatialSupportAssessment(BaseModel):
    """Explicit audit of geographic support and the estimand it implies.

    A nested subdomain is a legitimate controlled comparison, but it estimates
    an area-weighted regional mean over restricted support. It must never be
    reported as if it were a same-support replicate.
    """

    relationship: Literal[
        "SAME_SUPPORT",
        "NESTED_SUBDOMAIN",
        "INCOMPATIBLE_SUPPORT",
        "UNKNOWN_SUPPORT",
    ]
    baseline_bounding_box: Optional[Dict[str, float]] = None
    alternative_bounding_box: Optional[Dict[str, float]] = None
    baseline_area_km2: Optional[float] = None
    alternative_area_km2: Optional[float] = None
    alternative_area_fraction_of_baseline: Optional[float] = None
    nested: bool = False
    changed_support: bool = False
    estimand_qualification: Optional[str] = None
    reason: Optional[str] = None


def _coerce_bbox(raw: Any) -> Optional[Dict[str, float]]:
    if not isinstance(raw, dict):
        return None
    try:
        bbox = {k: float(raw[k]) for k in _SPATIAL_BBOX_KEYS}
    except (KeyError, TypeError, ValueError):
        return None
    if any(not math.isfinite(v) for v in bbox.values()):
        return None
    if bbox["lat_max"] <= bbox["lat_min"] or bbox["lon_max"] <= bbox["lon_min"]:
        return None
    return bbox


def _bbox_area_km2(bbox: Dict[str, float]) -> float:
    lat_lo, lat_hi = sorted((bbox["lat_min"], bbox["lat_max"]))
    lon_lo, lon_hi = sorted((bbox["lon_min"], bbox["lon_max"]))
    dlon_deg = min(360.0, abs(lon_hi - lon_lo))
    return float(
        _EARTH_RADIUS_KM
        * _EARTH_RADIUS_KM
        * math.radians(dlon_deg)
        * abs(math.sin(math.radians(lat_hi)) - math.sin(math.radians(lat_lo)))
    )


def _bbox_within(
    candidate: Dict[str, float],
    baseline: Dict[str, float],
    *,
    tolerance: float = 1e-6,
) -> bool:
    return (
        candidate["lat_min"] >= baseline["lat_min"] - tolerance
        and candidate["lat_max"] <= baseline["lat_max"] + tolerance
        and candidate["lon_min"] >= baseline["lon_min"] - tolerance
        and candidate["lon_max"] <= baseline["lon_max"] + tolerance
    )


def assess_spatial_support(
    baseline: NormalizedFinding,
    candidate: NormalizedFinding,
) -> SpatialSupportAssessment:
    """Classify baseline vs candidate geographic support without guessing.

    ``SAME_SUPPORT`` is returned when both bounding boxes are present and equal,
    or when neither finding declares one. ``UNKNOWN_SUPPORT`` records the case
    where exactly one bounding box is available and no spatial-support change is
    declared: the comparison stays eligible, but identical support is
    unconfirmed and explicitly qualified. A strictly nested candidate is
    ``NESTED_SUBDOMAIN`` (with an explicit different-estimand qualification).
    A declared subdomain change without verifiable bounding boxes, or any other
    changed, partially overlapping, or disjoint support, is
    ``INCOMPATIBLE_SUPPORT``.
    """
    b_raw = baseline.evidence_configuration.get("bounding_box")
    c_raw = candidate.evidence_configuration.get("bounding_box")
    b_bbox = _coerce_bbox(b_raw)
    c_bbox = _coerce_bbox(c_raw)
    declares_subdomain = (
        candidate.dimension_role == "spatial_subdomain"
        or "spatial_subdomain" in candidate.changed_dimensions
    )

    if b_bbox is None and c_bbox is None:
        if declares_subdomain:
            return SpatialSupportAssessment(
                relationship="INCOMPATIBLE_SUPPORT",
                changed_support=True,
                reason=(
                    "The alternative declares a spatial subdomain change but neither "
                    "configuration provides a valid bounding box; nesting and estimand "
                    "shift cannot be verified."
                ),
            )
        return SpatialSupportAssessment(
            relationship="SAME_SUPPORT",
            reason="Neither finding carries a bounding box; no spatial-support change is declared.",
        )
    if b_bbox is None or c_bbox is None:
        if declares_subdomain:
            return SpatialSupportAssessment(
                relationship="INCOMPATIBLE_SUPPORT",
                baseline_bounding_box=b_bbox,
                alternative_bounding_box=c_bbox,
                changed_support=True,
                reason=(
                    "The alternative declares a spatial subdomain change but at least one bounding "
                    "box is missing or invalid; nesting and estimand shift cannot be verified."
                ),
            )
        return SpatialSupportAssessment(
            relationship="UNKNOWN_SUPPORT",
            baseline_bounding_box=b_bbox,
            alternative_bounding_box=c_bbox,
            nested=False,
            changed_support=False,
            estimand_qualification=(
                "Spatial support could not be independently verified because one configuration "
                "lacks a valid bounding box. No spatial-support change is declared, so the "
                "comparison remains eligible, but identical geographic support is unconfirmed."
            ),
        )

    b_area = _bbox_area_km2(b_bbox)
    c_area = _bbox_area_km2(c_bbox)
    fraction = (c_area / b_area) if b_area > 0.0 else None
    same = all(abs(b_bbox[k] - c_bbox[k]) <= 1e-6 for k in _SPATIAL_BBOX_KEYS)
    if same:
        return SpatialSupportAssessment(
            relationship="SAME_SUPPORT",
            baseline_bounding_box=b_bbox,
            alternative_bounding_box=c_bbox,
            baseline_area_km2=b_area,
            alternative_area_km2=c_area,
            alternative_area_fraction_of_baseline=fraction,
            nested=False,
            changed_support=False,
        )

    if _bbox_within(c_bbox, b_bbox) and c_area < b_area:
        return SpatialSupportAssessment(
            relationship="NESTED_SUBDOMAIN",
            baseline_bounding_box=b_bbox,
            alternative_bounding_box=c_bbox,
            baseline_area_km2=b_area,
            alternative_area_km2=c_area,
            alternative_area_fraction_of_baseline=fraction,
            nested=True,
            changed_support=True,
            estimand_qualification=(
                "Nested spatial subdomain: the alternative covers "
                f"{c_area:,.0f} km² ({100.0 * fraction:.2f}% of the baseline {b_area:,.0f} km²). "
                "Its estimand is the area-weighted regional mean over restricted geographic "
                "support, not the full-domain mean. Differences therefore include a geographic "
                "estimand shift and are not same-estimand replicate variability."
            ),
        )

    return SpatialSupportAssessment(
        relationship="INCOMPATIBLE_SUPPORT",
        baseline_bounding_box=b_bbox,
        alternative_bounding_box=c_bbox,
        baseline_area_km2=b_area,
        alternative_area_km2=c_area,
        alternative_area_fraction_of_baseline=fraction,
        nested=False,
        changed_support=True,
        reason=(
            f"Alternative support {c_bbox} is not a strictly nested subdomain of baseline "
            f"{b_bbox}; the geographic estimands are incompatible."
        ),
    )


def _finite(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _norm_question(text: Optional[str]) -> str:
    if not text:
        return ""
    return " ".join(text.strip().lower().split())


def _extract_config_features(cfg: Optional[EvidenceConfigSpec], fallback: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if cfg is not None:
        r = cfg.representation
        sp = r.spatial
        tm = r.temporal
        dp = r.depth
        sm = r.sampling
        cm = cfg.composition
        return {
            "config_id": cfg.config_id,
            "config_hash": cfg.config_hash(),
            "bounding_box": dict(sp.bounding_box),
            "spatial_resolution_deg": float(sp.grid_resolution_deg) if sp.grid_resolution_deg is not None else None,
            "temporal_aggregation": tm.aggregation,
            "temporal_windows": [w.model_dump() for w in tm.temporal_windows],
            "seasonal_selections": list(tm.seasonal_selections),
            "start_date": tm.start_date,
            "end_date": tm.end_date,
            "depth_scope": dp.depth_scope.value if hasattr(dp.depth_scope, "value") else str(dp.depth_scope),
            "vertical_layers": list(dp.vertical_layers),
            "min_depth_m": dp.min_depth_m,
            "max_depth_m": dp.max_depth_m,
            "sampling_density": float(sm.sampling_density),
            "sampling_strategy": sm.sampling_strategy,
            "observation_subsets": {
                s.source_dataset_id: dict(s.observation_subsets)
                for s in cm.sources
                if s.observation_subsets
            },
            "included_sources": [s.source_dataset_id for s in cm.sources if s.included],
            "excluded_sources": list(cm.excluded_sources),
            "combination_mode": cm.combination_mode,
        }
    return dict(fallback or {})


class NormalizedFinding(BaseModel):
    """Canonical finding representation across baseline and alternative configurations."""

    model_config = ConfigDict(protected_namespaces=())

    finding_id: str
    config_id: str
    rep_id: str
    role: Literal["baseline", "alternative"]
    research_question: str = ""
    variables: List[str] = Field(default_factory=lambda: ["sst"])
    effect_estimate: Optional[float] = None
    direction: Literal["warming", "cooling", "neutral", "unavailable"] = "unavailable"

    @field_validator("research_question", mode="before")
    @classmethod
    def _coerce_none_rq(cls, v: object) -> str:
        return "" if v is None else v
    confidence_interval_95: Optional[Tuple[float, float]] = None
    p_value: Optional[float] = None
    statistical_significance: Optional[bool] = None
    uncertainty_se: Optional[float] = None
    sample_size: Optional[int] = None
    analysis_method: str = "harmonic_regression_hac_mbb"
    model_specification: str = "model_a"
    evidence_configuration: Dict[str, Any] = Field(default_factory=dict)
    coverage_information: Dict[str, Any] = Field(default_factory=dict)
    changed_dimensions: List[str] = Field(default_factory=list)
    dimension_role: Optional[str] = None
    is_valid: bool = True
    outcome_status: Optional[str] = None
    missing_fields: List[str] = Field(default_factory=list)
    comparison_eligibility: EligibilityStatus = "ELIGIBLE"
    ineligibility_reason: Optional[str] = None


def evaluate_comparison_eligibility(
    baseline: NormalizedFinding,
    candidate: NormalizedFinding,
) -> Tuple[EligibilityStatus, Optional[str]]:
    """
    Verify semantic and methodological comparability between a baseline and candidate finding.
    Never permits comparison when research questions, variables, or methods disagree,
    or when required numerical outputs are missing.
    """
    q_base = _norm_question(baseline.research_question)
    q_cand = _norm_question(candidate.research_question)
    if not q_base or not q_cand or q_base != q_cand:
        return (
            "INELIGIBLE_RESEARCH_QUESTION",
            f"Research questions differ or are missing ('{baseline.research_question}' vs '{candidate.research_question}').",
        )

    vars_base = {v.lower() for v in baseline.variables if v}
    vars_cand = {v.lower() for v in candidate.variables if v}
    if not vars_base or not vars_cand or not (vars_base & vars_cand):
        return (
            "INELIGIBLE_VARIABLE",
            f"Target variables do not overlap ({sorted(vars_base)} vs {sorted(vars_cand)}).",
        )

    if (
        baseline.analysis_method != candidate.analysis_method
        or baseline.model_specification != candidate.model_specification
    ):
        return (
            "INELIGIBLE_METHOD",
            f"Analysis procedure mismatch ({baseline.analysis_method}/{baseline.model_specification} vs "
            f"{candidate.analysis_method}/{candidate.model_specification}).",
        )

    b_bbox = baseline.evidence_configuration.get("bounding_box")
    c_bbox = candidate.evidence_configuration.get("bounding_box")
    support = assess_spatial_support(baseline, candidate)
    if support.relationship == "INCOMPATIBLE_SUPPORT":
        return (
            "INELIGIBLE_DOMAIN",
            support.reason
            or f"Geographic support changed incompatibly ({b_bbox} -> {c_bbox}).",
        )
    if support.relationship == "NESTED_SUBDOMAIN":
        if candidate.dimension_role != "spatial_subdomain":
            return (
                "INELIGIBLE_DOMAIN",
                f"Alternative bounding box {c_bbox} is nested within baseline {b_bbox}, but the "
                "candidate does not declare dimension_role='spatial_subdomain'. A geographic "
                "estimand change must be registered explicitly, not inferred.",
            )

    if not baseline.is_valid or not candidate.is_valid or baseline.effect_estimate is None or candidate.effect_estimate is None:
        reasons = []
        if not candidate.is_valid:
            reasons.append(f"candidate invalid/failed ({candidate.outcome_status or 'FAILED'})")
        if candidate.missing_fields:
            reasons.append("missing=" + ",".join(candidate.missing_fields))
        return (
            "MISSING_DATA",
            "Cannot compare finding with missing/failed scientific outputs (" + "; ".join(reasons) + ").",
        )

    return "ELIGIBLE", None


def normalize_baseline_finding(
    baseline: BaselineFindingRecord,
    *,
    config: Optional[EvidenceConfigSpec] = None,
    alpha: float = 0.05,
) -> NormalizedFinding:
    """Convert `BaselineFindingRecord` into a validated `NormalizedFinding`."""
    eff = _finite(baseline.effect_estimate.get("effective_trend_degC_per_yr"))
    if eff is None:
        eff = _finite(baseline.effect_estimate.get("hac_trend_degC_per_yr"))
    se = _finite(baseline.uncertainty_information.get("bootstrap_se")) or _finite(
        baseline.uncertainty_information.get("hac_se")
    )
    ci_lo = _finite(baseline.uncertainty_information.get("bootstrap_ci_95_lower"))
    ci_hi = _finite(baseline.uncertainty_information.get("bootstrap_ci_95_upper"))
    ci = (ci_lo, ci_hi) if (ci_lo is not None and ci_hi is not None) else None
    pval = _finite(baseline.uncertainty_information.get("hac_p_value"))
    sig: Optional[bool] = None
    if ci is not None:
        sig = bool(ci[0] > 0.0 or ci[1] < 0.0)
    elif pval is not None:
        sig = bool(pval < alpha)

    n_obs = baseline.sample_size.get("n_timesteps")
    missing: List[str] = []
    if eff is None:
        missing.append("effect_estimate")
    if se is None:
        missing.append("uncertainty_se")
    if n_obs is None:
        missing.append("sample_size")

    cfg_id = str(baseline.evidence_configuration.get("config_id") or (config.config_id if config else "baseline"))
    ev_cfg = _extract_config_features(config, fallback=baseline.evidence_configuration)
    model_spec = str(baseline.statistical_parameters.get("model_specification", "model_a"))

    direction = baseline.finding_direction if eff is not None else "unavailable"
    return NormalizedFinding(
        finding_id=baseline.finding_id,
        config_id=cfg_id,
        rep_id="REP_0",
        role="baseline",
        research_question=baseline.research_question or "",
        variables=list(baseline.target_variables or ["sst"]),
        effect_estimate=eff,
        direction=direction,  # type: ignore[arg-type]
        confidence_interval_95=ci,
        p_value=pval,
        statistical_significance=sig,
        uncertainty_se=se,
        sample_size=int(n_obs) if n_obs is not None else None,
        analysis_method=baseline.analysis_method,
        model_specification=model_spec,
        evidence_configuration=ev_cfg,
        coverage_information=dict(baseline.temporal_and_spatial_coverage),
        changed_dimensions=[],
        dimension_role="baseline",
        is_valid=eff is not None and se is not None,
        outcome_status="SUCCESS",
        missing_fields=missing,
        comparison_eligibility="ELIGIBLE" if (eff is not None and se is not None) else "MISSING_DATA",
        ineligibility_reason=None if (eff is not None and se is not None) else "Baseline missing finite effect/SE.",
    )


def normalize_alternative_run(
    run: AlternativeRunRecord,
    baseline_norm: NormalizedFinding,
    *,
    alt_config: Optional[EvidenceConfigSpec] = None,
    alpha: float = 0.05,
    research_question_override: Optional[str] = None,
    variables_override: Optional[List[str]] = None,
    analysis_method_override: Optional[str] = None,
) -> NormalizedFinding:
    """Convert an `AlternativeRunRecord` into `NormalizedFinding` with explicit eligibility audit."""
    eff = _finite(run.effect_estimate)
    se = _finite(run.uncertainty_se)
    ci: Optional[Tuple[float, float]] = None
    sig: Optional[bool] = None
    pval: Optional[float] = None
    if eff is not None and se is not None and se > 0.0:
        half = 1.959963984540054 * se
        ci = (eff - half, eff + half)
        sig = bool(ci[0] > 0.0 or ci[1] < 0.0)
        z = abs(eff / se)
        pval = float(math.erfc(z / math.sqrt(2.0)))
        sig = bool(pval < alpha)

    valid_outcomes = {InvestigationRunOutcome.SUCCESS.value, InvestigationRunOutcome.STATISTICAL_INCONCLUSIVE.value}
    out_val = run.outcome_status.value if hasattr(run.outcome_status, "value") else str(run.outcome_status)
    missing: List[str] = []
    if eff is None:
        missing.append("effect_estimate")
    if se is None:
        missing.append("uncertainty_se")
    if run.sample_size is None:
        missing.append("sample_size")

    is_valid = out_val in valid_outcomes and eff is not None and se is not None
    ev_cfg = _extract_config_features(
        alt_config,
        fallback={
            "config_id": run.config_id,
            "config_version": run.config_version,
            "config_hash": run.config_hash,
        },
    )

    rq = (
        research_question_override
        if research_question_override is not None
        else (alt_config.research_question if alt_config is not None else baseline_norm.research_question)
    ) or ""
    vars_list = (
        variables_override
        if variables_override is not None
        else (
            sorted({v for s in alt_config.composition.sources for v in s.variables} or {alt_config.composition.primary_variable or "sst"})
            if alt_config is not None
            else list(baseline_norm.variables)
        )
    )
    model_spec = (
        run.lineage.model_specification
        if run.lineage is not None
        else baseline_norm.model_specification
    )
    analysis_method = analysis_method_override or baseline_norm.analysis_method
    alt_role = (
        alt_config.dimension_role
        if alt_config is not None
        else ("spatial_subdomain" if "spatial_subdomain" in run.changed_dimensions else None)
    )

    direction_raw = run.finding_direction or ("neutral" if eff is not None and abs(eff) <= 1e-6 else ("warming" if (eff or 0) > 0 else "cooling"))
    direction = direction_raw if eff is not None else "unavailable"

    cand = NormalizedFinding(
        finding_id=run.run_id,
        config_id=run.config_id,
        rep_id=run.rep_id,
        role="alternative",
        research_question=rq,
        variables=vars_list,
        effect_estimate=eff,
        direction=direction,  # type: ignore[arg-type]
        confidence_interval_95=ci,
        p_value=pval,
        statistical_significance=sig,
        uncertainty_se=se,
        sample_size=run.sample_size,
        analysis_method=analysis_method,
        model_specification=model_spec,
        evidence_configuration=ev_cfg,
        coverage_information={
            "sample_size": run.sample_size,
            "baseline_sample_size": baseline_norm.sample_size,
        },
        changed_dimensions=list(run.changed_dimensions),
        dimension_role=alt_role,
        is_valid=is_valid,
        outcome_status=out_val,
        missing_fields=missing,
    )
    if out_val == InvestigationRunOutcome.UNSUPPORTED_ANALYSIS.value:
        cand.comparison_eligibility = "UNSUPPORTED"
        cand.ineligibility_reason = run.error_message or (
            "Run outcome is UNSUPPORTED_ANALYSIS: this comparison cannot legitimately be "
            "performed and must not be counted as stability or instability evidence."
        )
        return cand
    elig, reason = evaluate_comparison_eligibility(baseline_norm, cand)
    if not is_valid and elig == "ELIGIBLE":
        elig = "MISSING_DATA"
        reason = run.error_message or f"Run outcome is {out_val}"
    cand.comparison_eligibility = elig
    cand.ineligibility_reason = reason
    return cand
