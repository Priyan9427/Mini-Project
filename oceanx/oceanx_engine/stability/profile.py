"""
OceanX Implementation 04 — Phase 6:
Multidimensional Stability Profile Builder.

Produces a transparent, researcher-readable multidimensional profile across
spatial, temporal-scale, temporal-window, depth, sampling, observation-subset,
and source dimensions — alongside approved RSI Option A, supporting comparisons,
effect differences, attribution evidence, warnings, and explicit scope limitations.
Never collapses everything into a single black-box score or coerces INCONCLUSIVE/MISSING.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, Sequence
import numpy as np
from pydantic import BaseModel, Field, field_validator

from oceanx.oceanx_engine.analysis.calibration import (
    CALIBRATION_STATUS_RATIONALE,
    METHOD_STATUS_CALIBRATION_ACCEPTED,
)
from oceanx.oceanx_engine.analysis.contracts import RSIResult, StabilityClassificationResult, StabilityStatus
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.analysis.stability import DEFAULT_PROT_THRESHOLD
from oceanx.oceanx_engine.evidence.schemas import EvidenceConfigSpec
from oceanx.oceanx_engine.orchestration.investigation_contracts import ControlledInvestigationResult
from oceanx.oceanx_engine.representation.dimensions import (
    ATTRIBUTION_BUCKET_TO_CANONICAL,
    UNRESOLVED_DIMENSION,
)
from oceanx.oceanx_engine.stability.attribution import (
    DIMENSION_DISPLAY_LABELS,
    InstabilityAttributionEngine,
    InstabilityAttributionReport,
    SUPPORTED_ATTRIBUTION_DIMENSIONS,
    resolve_fine_dimensions,
)
from oceanx.oceanx_engine.stability.comparator import (
    ComparisonCategory,
    ConclusionFlipType,
    FindingComparisonEngine,
    FindingComparisonRecord,
)
from oceanx.oceanx_engine.stability.normalizer import (
    NormalizedFinding,
    normalize_alternative_run,
    normalize_baseline_finding,
)


DimensionStabilityLevel = Literal[
    "HIGH", "MEDIUM", "LOW", "INCONCLUSIVE", "UNSUPPORTED", "UNAVAILABLE", "NOT_ASSESSED"
]


class DimensionProfileEntry(BaseModel):
    """Stability summary for one representation or composition dimension."""

    dimension: str
    display_label: str
    rating: DimensionStabilityLevel
    tested_count: int = 0
    valid_count: int = 0
    stable_count: int = 0
    unstable_count: int = 0
    reversal_count: int = 0
    inconclusive_count: int = 0
    unsupported_count: int = 0
    failed_or_ineligible_count: int = 0
    mean_abs_delta_effect: Optional[float] = None
    spatial_support_qualifications: List[str] = Field(default_factory=list)
    notes: str = ""


class MultidimensionalStabilityProfile(BaseModel):
    """Researcher-readable stability profile without black-box score collapse."""

    investigation_id: Optional[str] = None
    research_question: str = ""
    overall_finding_status: Literal["STABLE", "UNSTABLE", "DIRECTIONAL_REVERSAL", "INCONCLUSIVE", "UNSUPPORTED", "UNAVAILABLE"]

    @field_validator("research_question", mode="before")
    @classmethod
    def _coerce_none_rq(cls, v: object) -> str:
        return "" if v is None else v
    overall_status_explanation: str = ""
    dimension_ratings: Dict[str, DimensionStabilityLevel] = Field(default_factory=dict)
    dimension_profiles: Dict[str, DimensionProfileEntry] = Field(default_factory=dict)
    interaction_detected: bool = False

    tested_configurations_count: int = 0
    valid_comparisons_count: int = 0
    failed_or_ineligible_count: int = 0
    inconclusive_count: int = 0
    unsupported_count: int = 0
    reversals_count: int = 0

    supporting_comparisons: List[FindingComparisonRecord] = Field(default_factory=list)
    effect_differences: List[Dict[str, Any]] = Field(default_factory=list)
    attribution: InstabilityAttributionReport
    rsi_result: Optional[RSIResult] = None
    warnings: List[str] = Field(default_factory=list)
    spatial_support_qualifications: List[Dict[str, Any]] = Field(default_factory=list)
    scope_limitations: List[str] = Field(default_factory=list)
    rendered_summary: str = ""


def _rate_dimension(recs: Sequence[FindingComparisonRecord], dim: str) -> DimensionProfileEntry:
    label = DIMENSION_DISPLAY_LABELS.get(dim, dim)
    if not recs:
        return DimensionProfileEntry(
            dimension=dim,
            display_label=label,
            rating="NOT_ASSESSED",
            notes="No configurations tested along this dimension.",
        )

    valid = [r for r in recs if r.is_valid_comparison]
    unsupported = [
        r for r in recs if (not r.is_valid_comparison) and r.eligibility == "UNSUPPORTED"
    ]
    invalid = [
        r for r in recs if (not r.is_valid_comparison) and r.eligibility != "UNSUPPORTED"
    ]
    stable_c = sum(1 for r in valid if r.conclusion_category == ComparisonCategory.STABLE)
    rev_c = sum(1 for r in valid if r.conclusion_category == ComparisonCategory.DIRECTIONAL_REVERSAL)
    inc_c = sum(1 for r in valid if r.conclusion_category == ComparisonCategory.INCONCLUSIVE)
    unst_c = sum(
        1
        for r in valid
        if r.conclusion_category in (
            ComparisonCategory.UNSTABLE,
            ComparisonCategory.WEAKENED,
            ComparisonCategory.DISAPPEARED,
            ComparisonCategory.DIFFERENTLY_EXPLAINED,
        )
    )
    abs_d = [abs(float(r.delta_effect)) for r in valid if r.delta_effect is not None]
    mean_abs = float(np.mean(abs_d)) if abs_d else None
    support_quals = sorted(
        {r.estimand_qualification for r in recs if r.estimand_qualification}
    )

    if len(valid) == 0:
        if unsupported and not invalid:
            rating: DimensionStabilityLevel = "UNSUPPORTED"
            notes = (
                f"All {len(unsupported)} comparison(s) were UNSUPPORTED; no legitimate "
                "stability or instability evidence was produced."
            )
        elif invalid:
            rating = "UNAVAILABLE"
            notes = (
                f"None of {len(recs)} comparison(s) produced a valid evaluation; failed or ineligible "
                "runs are not evidence of stability, instability, or inconclusiveness"
                + (f" ({len(unsupported)} additionally UNSUPPORTED)." if unsupported else ".")
            )
        else:
            rating = "NOT_ASSESSED"
            notes = "No configurations tested along this dimension."
    elif rev_c > 0 or unst_c > 0 and (unst_c + rev_c) >= max(1, len(valid) // 2):
        rating = "LOW"
        notes = f"{unst_c} unstable / {rev_c} reversal out of {len(valid)} valid comparisons."
    elif unst_c > 0:
        rating = "MEDIUM"
        notes = f"Mixed stability: {stable_c} stable, {unst_c} unstable out of {len(valid)} valid comparisons."
    elif inc_c == len(valid):
        rating = "INCONCLUSIVE"
        notes = f"All {inc_c} valid comparison(s) were statistically inconclusive under TOST."
    elif inc_c > 0 or len(invalid) > 0:
        rating = "MEDIUM"
        notes = f"{stable_c} stable with {inc_c} inconclusive and {len(invalid)} failed/ineligible comparisons."
    else:
        rating = "HIGH"
        notes = f"All {stable_c} comparison(s) passed TOST practical equivalence."
    if unsupported and valid:
        notes = f"{notes} {len(unsupported)} UNSUPPORTED comparison(s) were excluded from this rating."
    if support_quals:
        notes = f"{notes} Includes nested-subdomain comparison(s) with a different geographic estimand."

    return DimensionProfileEntry(
        dimension=dim,
        display_label=label,
        rating=rating,
        tested_count=len(recs),
        valid_count=len(valid),
        stable_count=stable_c,
        unstable_count=unst_c,
        reversal_count=rev_c,
        inconclusive_count=inc_c,
        unsupported_count=len(unsupported),
        failed_or_ineligible_count=len(invalid),
        mean_abs_delta_effect=mean_abs,
        spatial_support_qualifications=support_quals,
        notes=notes,
    )


def build_multidimensional_stability_profile(
    *,
    baseline: NormalizedFinding,
    alternatives_by_rep: Dict[str, NormalizedFinding],
    comparisons: Sequence[FindingComparisonRecord],
    investigation_id: Optional[str] = None,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    rsi_stability_inputs: Optional[Dict[str, StabilityClassificationResult]] = None,
    extra_warnings: Optional[Sequence[str]] = None,
) -> MultidimensionalStabilityProfile:
    """Assemble the complete researcher-facing Multidimensional Stability Profile."""
    att_engine = InstabilityAttributionEngine(prot_threshold=prot_threshold)
    attribution = att_engine.attribute(
        baseline=baseline,
        alternatives_by_rep=alternatives_by_rep,
        comparisons=comparisons,
    )

    # Group comparisons by fine dimensions for per-dimension ratings
    dim_recs: Dict[str, List[FindingComparisonRecord]] = {d: [] for d in SUPPORTED_ATTRIBUTION_DIMENSIONS}
    for comp in comparisons:
        alt_norm = alternatives_by_rep.get(comp.rep_id)
        dims = (
            resolve_fine_dimensions(baseline, alt_norm, comp)
            if alt_norm is not None
            else [d for d in comp.changed_dimensions if d in SUPPORTED_ATTRIBUTION_DIMENSIONS]
        )
        for d in dims:
            if d in dim_recs:
                dim_recs[d].append(comp)

    dim_profiles: Dict[str, DimensionProfileEntry] = {}
    dim_ratings: Dict[str, DimensionStabilityLevel] = {}
    for d in SUPPORTED_ATTRIBUTION_DIMENSIONS:
        entry = _rate_dimension(dim_recs[d], d)
        dim_profiles[d] = entry
        dim_ratings[entry.display_label] = entry.rating

    tested_cnt = len(comparisons)
    valid_comps = [c for c in comparisons if c.is_valid_comparison]
    unsupported_comps = [
        c for c in comparisons if (not c.is_valid_comparison) and c.eligibility == "UNSUPPORTED"
    ]
    invalid_comps = [
        c for c in comparisons if (not c.is_valid_comparison) and c.eligibility != "UNSUPPORTED"
    ]
    failed_cnt = len(invalid_comps)
    unsupported_cnt = len(unsupported_comps)
    inconclusive_cnt = sum(1 for c in valid_comps if c.conclusion_category == ComparisonCategory.INCONCLUSIVE)
    reversals_cnt = sum(1 for c in valid_comps if c.conclusion_category == ComparisonCategory.DIRECTIONAL_REVERSAL)
    unstable_cnt = sum(
        1
        for c in valid_comps
        if c.conclusion_category in (
            ComparisonCategory.UNSTABLE,
            ComparisonCategory.WEAKENED,
            ComparisonCategory.DISAPPEARED,
            ComparisonCategory.DIFFERENTLY_EXPLAINED,
        )
    )
    nested_comps = [c for c in comparisons if c.spatial_support_relationship == "NESTED_SUBDOMAIN"]

    # Determine Overall Finding Status strictly without masking missing/failed runs,
    # coercing INCONCLUSIVE, or counting UNSUPPORTED analyses as stability evidence.
    if tested_cnt == 0:
        overall_status: Literal["STABLE", "UNSTABLE", "DIRECTIONAL_REVERSAL", "INCONCLUSIVE", "UNSUPPORTED", "UNAVAILABLE"] = "UNAVAILABLE"
    elif unsupported_cnt == tested_cnt:
        overall_status = "UNSUPPORTED"
    elif len(valid_comps) == 0 or failed_cnt > 0:
        overall_status = "UNAVAILABLE"
    elif reversals_cnt > 0:
        overall_status = "DIRECTIONAL_REVERSAL"
    elif unstable_cnt > 0:
        overall_status = "UNSTABLE"
    elif inconclusive_cnt > 0:
        overall_status = "INCONCLUSIVE"
    else:
        overall_status = "STABLE"

    # Deterministic, researcher-readable reason for the overall status. All values
    # come from the aggregated comparison counts above; nothing is inferred or invented.
    if overall_status == "UNAVAILABLE":
        if tested_cnt == 0:
            overall_explanation = (
                "No comparisons were tested, so no scientific stability conclusion can be drawn."
            )
        elif len(valid_comps) == 0:
            overall_explanation = (
                f"None of the {tested_cnt} tested comparison(s) produced a valid evaluation. "
                "Failed or ineligible runs are not evidence of stability, instability, or inconclusiveness."
            )
        else:
            overall_explanation = (
                f"{failed_cnt} of {tested_cnt} comparison(s) failed or were ineligible, so the overall "
                "finding status cannot be resolved. Failed execution is not a scientific conclusion."
            )
    elif overall_status == "UNSUPPORTED":
        overall_explanation = (
            f"All {tested_cnt} tested comparison(s) were UNSUPPORTED: the analysis cannot legitimately "
            "be performed on this evidence, so no stability conclusion is possible."
        )
    elif overall_status == "DIRECTIONAL_REVERSAL":
        overall_explanation = (
            f"{reversals_cnt} of {len(valid_comps)} valid comparison(s) established a directional reversal "
            "beyond the practical equivalence threshold."
        )
    elif overall_status == "UNSTABLE":
        overall_explanation = (
            f"{unstable_cnt} of {len(valid_comps)} valid comparison(s) exceeded the practical equivalence "
            "threshold, so the finding is not stable across tested representations."
        )
    elif overall_status == "INCONCLUSIVE":
        overall_explanation = (
            f"{inconclusive_cnt} of {len(valid_comps)} valid comparison(s) were statistically inconclusive: "
            "precision was insufficient to confirm equivalence or establish a difference. "
            "INCONCLUSIVE is not evidence of stability."
        )
    else:
        overall_explanation = (
            f"All {len(valid_comps)} valid comparison(s) passed TOST practical equivalence within the "
            "configured protection threshold."
        )

    # Preserve Option A RSI computation when StabilityClassificationResult inputs are available
    rsi_res: Optional[RSIResult] = None
    if rsi_stability_inputs:
        unsupported_reps = {c.rep_id for c in unsupported_comps}
        rsi_inputs = {
            rep_id: result
            for rep_id, result in rsi_stability_inputs.items()
            if rep_id not in unsupported_reps
        }
        dim_map: Dict[str, str] = {}
        for comp in comparisons:
            buckets = [d for d, lst in dim_recs.items() if comp in lst]
            canonical_dims = []
            for bucket in buckets:
                dim = ATTRIBUTION_BUCKET_TO_CANONICAL.get(bucket)
                if dim is not None and dim not in canonical_dims:
                    canonical_dims.append(dim)
            # Only a single, RSI-sub-indexed canonical dimension may populate a
            # sub-index. Windows/subdomains/depth/composition are never folded
            # into the resolution sub-indices.
            if len(canonical_dims) == 1 and canonical_dims[0].has_rsi_subindex:
                dim_map[comp.rep_id] = canonical_dims[0].value
            else:
                dim_map[comp.rep_id] = UNRESOLVED_DIMENSION
        rsi_res = compute_rsi(
            rsi_inputs,
            prot_threshold=prot_threshold,
            # UNSUPPORTED analyses are excluded from RSI evidence, including the
            # coverage denominator; they must not discount the score.
            total_expected_reps=max(1, tested_cnt - unsupported_cnt),
            dimension_by_rep=dim_map,
        )

    effect_diffs = [
        {
            "rep_id": c.rep_id,
            "alternative_config_id": c.alternative_config_id,
            "changed_dimensions": c.changed_dimensions,
            "eligibility": c.eligibility,
            "baseline_effect": c.baseline_effect,
            "alternative_effect": c.alternative_effect,
            "delta_effect": c.delta_effect,
            "approved_stability_status": c.approved_stability_status,
            "conclusion_category": c.conclusion_category.value,
            "flips": [f.value for f in c.conclusion_flips],
            "tost_p_value": c.tost_p_value,
            "spatial_support_relationship": c.spatial_support_relationship,
            "baseline_bounding_box": c.baseline_bounding_box,
            "alternative_bounding_box": c.alternative_bounding_box,
            "alternative_area_fraction_of_baseline": c.alternative_area_fraction_of_baseline,
            "estimand_qualification": c.estimand_qualification,
        }
        for c in comparisons
    ]

    warnings: List[str] = list(extra_warnings or [])
    if failed_cnt > 0:
        warnings.append(
            f"{failed_cnt} of {tested_cnt} comparison(s) failed or were ineligible/missing and were NOT treated as stable."
        )
    if unsupported_cnt > 0:
        warnings.append(
            f"{unsupported_cnt} of {tested_cnt} comparison(s) were UNSUPPORTED and were excluded from all "
            "stability and instability evidence."
        )
    if nested_comps:
        warnings.append(
            f"{len(nested_comps)} comparison(s) use a nested spatial subdomain. Their estimand is the "
            "area-weighted mean over restricted geographic support, not the full-domain mean; nested "
            "results are geographic-sensitivity comparisons and must not be read as same-estimand stability."
        )
    unknown_support_cnt = sum(
        1 for c in comparisons if c.spatial_support_relationship == "UNKNOWN_SUPPORT"
    )
    if unknown_support_cnt:
        warnings.append(
            f"{unknown_support_cnt} comparison(s) could not independently confirm identical geographic "
            "support (missing bounding box on one side). They remain eligible because no spatial-support "
            "change was declared, but same-support must not be asserted for them."
        )
    if inconclusive_cnt > 0:
        warnings.append(
            f"{inconclusive_cnt} valid comparison(s) remained INCONCLUSIVE; precision is insufficient to establish equivalence."
        )
    if attribution.interaction_attributions:
        warnings.append(
            f"Multi-dimensional interaction effects detected across {len(attribution.interaction_attributions)} joint configuration(s)."
        )
    if rsi_res is not None and rsi_res.rsi_final is not None and rsi_res.rsi_final >= 0.55:
        warnings.append(
            f"RSI ({rsi_res.rsi_final:.4f}) is near the design ceiling (~0.60) for this representation set. "
            "Values at or above 0.55 are in the saturation zone — the index cannot further discriminate stability. "
            "Add source-composition or depth-regime comparisons to increase the RSI dynamic range."
        )

    limitations = [
        f"Method status is {METHOD_STATUS_CALIBRATION_ACCEPTED}: {CALIBRATION_STATUS_RATIONALE}",
        "Attribution reports statistical associations across tested configurations; it does not establish physical causation.",
        "Satellite NOAA OISST baseline covers surface temperature (~0.2 m) only; subsurface depth stability is NOT_ASSESSED unless genuine depth profiles are provided.",
        "Leave-one-source-out sensitivity describes source dependency without implying causal instrument validity.",
        "UNSUPPORTED comparisons indicate the analysis cannot legitimately be performed; they are not evidence of stability, instability, or inconclusiveness.",
        "Nested-subdomain comparisons change the geographic estimand and cannot be interpreted as identical-support replicate stability.",
        "RSI is a provisional, design-dependent descriptor (0–1 scale). The design ceiling for 2 INCONCLUSIVE temporal + 2 STABLE spatial representations is ~0.60; proximity to ceiling limits discriminatory power.",
        "INCONCLUSIVE ≠ STABLE: an INCONCLUSIVE result does not confirm that two representations agree; it means the test lacked sufficient precision to decide in either direction.",
        "SCIENTIFICALLY_VALIDATED = 0: no finding in this analysis has achieved formal scientific validation.",
        "PROT threshold (±0.010 °C/yr) is derived from GCOS SST accuracy requirements and HAC uncertainty at N=1826; it coincides with GCOS SDR-011. A formal Bayesian derivation is future work.",
        "Five-year archive is insufficient for climate-trend attribution. TOST power requires SE ≤ 0.004 °C/yr at ±0.010 PROT; achieved SE ≈ 0.08 °C/yr at T=5 yr. T* ≈ 5 × (0.08/0.004)^(2/3) ≈ 42 years for 80% power. This study characterises representation sensitivity, not the existence of a long-term SST trend.",
        "RSI design ceiling: for this representation set (2 temporal INCONCLUSIVE + 2 spatial STABLE), the theoretical maximum RSI is ~0.60. RSI values near the ceiling cannot be meaningfully rank-ordered — the index saturates. Broaden the representation set or add source/depth comparisons to increase discriminatory range.",
    ]

    rsi_summary = (
        f"{rsi_res.rsi_final:.4f} (provisional, design ceiling ~0.60)"
        if rsi_res else "N/A"
    )
    summary_lines = [
        f"Spatial Stability: {dim_profiles['spatial_scale'].rating}",
        f"Temporal-Scale Stability: {dim_profiles['temporal_scale'].rating}",
        f"Temporal-Window Stability: {dim_profiles['temporal_window'].rating}",
        f"Depth Stability: {dim_profiles['depth'].rating}",
        f"Sampling Stability: {dim_profiles['sampling_density'].rating}",
        f"Observation-Subset Stability: {dim_profiles['observation_subset'].rating}",
        f"Source Stability: {dim_profiles['source_dependency'].rating}",
        f"Interaction Effects Detected: {'YES' if attribution.interaction_attributions else 'NO'}",
        f"Overall Finding Status: {overall_status}",
        f"RSI Score: {rsi_summary}",
        *(
            [x for x in [
                f"  RSI Temporal: {rsi_res.rsi_temporal:.4f}" if rsi_res and rsi_res.rsi_temporal is not None else None,
                f"  RSI Spatial: {rsi_res.rsi_spatial:.4f}" if rsi_res and rsi_res.rsi_spatial is not None else None,
                f"  RSI Sampling: {rsi_res.rsi_sampling:.4f}" if rsi_res and rsi_res.rsi_sampling is not None else None,
            ] if x is not None]
        ),
        f"PROT Threshold: ±{prot_threshold:.3f} °C/yr",
        f"Valid Comparisons: {len(valid_comps)} / {tested_cnt} tested",
    ]
    if unsupported_cnt > 0:
        summary_lines.insert(-1, f"Unsupported Comparisons: {unsupported_cnt}")
    if failed_cnt > 0:
        summary_lines.insert(-1, f"Failed/Ineligible Comparisons: {failed_cnt}")
    if nested_comps:
        summary_lines.insert(-1, f"Nested-Subdomain Comparisons: {len(nested_comps)}")

    spatial_quals = [
        {
            "rep_id": c.rep_id,
            "relationship": c.spatial_support_relationship,
            "baseline_bounding_box": c.baseline_bounding_box,
            "alternative_bounding_box": c.alternative_bounding_box,
            "alternative_area_fraction_of_baseline": c.alternative_area_fraction_of_baseline,
            "estimand_qualification": c.estimand_qualification,
        }
        for c in comparisons
        if c.estimand_qualification or c.spatial_support_relationship == "INCOMPATIBLE_SUPPORT"
    ]

    return MultidimensionalStabilityProfile(
        investigation_id=investigation_id,
        research_question=baseline.research_question or "",
        overall_finding_status=overall_status,
        overall_status_explanation=overall_explanation,
        dimension_ratings=dim_ratings,
        dimension_profiles=dim_profiles,
        interaction_detected=bool(attribution.interaction_attributions),
        tested_configurations_count=tested_cnt,
        valid_comparisons_count=len(valid_comps),
        failed_or_ineligible_count=failed_cnt,
        inconclusive_count=inconclusive_cnt,
        unsupported_count=unsupported_cnt,
        reversals_count=reversals_cnt,
        supporting_comparisons=list(comparisons),
        effect_differences=effect_diffs,
        attribution=attribution,
        rsi_result=rsi_res,
        warnings=warnings,
        spatial_support_qualifications=spatial_quals,
        scope_limitations=limitations,
        rendered_summary="\n".join(summary_lines),
    )


def analyze_controlled_investigation_stability(
    investigation: ControlledInvestigationResult,
    *,
    config_lookup: Optional[Dict[str, EvidenceConfigSpec]] = None,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
) -> MultidimensionalStabilityProfile:
    """
    Convenience adapter transforming a completed or partial `ControlledInvestigationResult`
    into a full `MultidimensionalStabilityProfile`.
    """
    if investigation.baseline_finding is None:
        raise ValueError(
            f"Cannot build stability profile for '{investigation.investigation_id}': baseline finding missing."
        )

    cfg_map = config_lookup or {}
    base_cfg = cfg_map.get(investigation.baseline_finding.evidence_configuration.get("config_id", ""))
    baseline_norm = normalize_baseline_finding(investigation.baseline_finding, config=base_cfg)

    comp_engine = FindingComparisonEngine(prot_threshold=prot_threshold)
    alt_norms: Dict[str, NormalizedFinding] = {}
    comparisons: List[FindingComparisonRecord] = []
    rsi_inputs: Dict[str, StabilityClassificationResult] = {}

    for run in investigation.runs:
        if run.role != "alternative":
            continue
        alt_cfg = cfg_map.get(run.config_id)
        alt_norm = normalize_alternative_run(run, baseline_norm, alt_config=alt_cfg)
        alt_norms[run.rep_id] = alt_norm
        comp = comp_engine.compare(baseline_norm, alt_norm, run_record=run)
        comparisons.append(comp)
        if comp.is_valid_comparison and comp.delta_effect is not None and comp.tost_p_value is not None:
            ci90 = comp.paired_ci_90 or (0.0, 0.0)
            ci95 = comp.paired_ci_95 or ci90
            rsi_inputs[run.rep_id] = StabilityClassificationResult(
                baseline_id="REP_0",
                alternative_id=run.rep_id,
                delta_trend=float(comp.delta_effect),
                prot_threshold=prot_threshold,
                status=StabilityStatus(comp.approved_stability_status),
                paired_ci_90=ci90,
                paired_ci_95=ci95,
                tost_p_value=float(comp.tost_p_value),
                is_directional_reversal=(comp.approved_stability_status == StabilityStatus.DIRECTIONAL_REVERSAL.value),
                uncertainty_method_selected=comp.se_method,
                justification=comp.summary,
            )

    extra_w = [investigation.error_message] if investigation.error_message else []
    return build_multidimensional_stability_profile(
        baseline=baseline_norm,
        alternatives_by_rep=alt_norms,
        comparisons=comparisons,
        investigation_id=investigation.investigation_id,
        prot_threshold=prot_threshold,
        rsi_stability_inputs=rsi_inputs or None,
        extra_warnings=extra_w,
    )
