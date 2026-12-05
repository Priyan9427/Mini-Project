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
from pydantic import BaseModel, Field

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
]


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

    finding_id: str
    config_id: str
    rep_id: str
    role: Literal["baseline", "alternative"]
    research_question: str
    variables: List[str] = Field(default_factory=lambda: ["sst"])
    effect_estimate: Optional[float] = None
    direction: Literal["warming", "cooling", "neutral", "unavailable"] = "unavailable"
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
    if isinstance(b_bbox, dict) and isinstance(c_bbox, dict) and b_bbox != c_bbox:
        return (
            "INELIGIBLE_DOMAIN",
            f"Geographic bounding box changed ({b_bbox} -> {c_bbox}); regional averages have mismatched spatial support.",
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
        research_question=baseline.research_question,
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
    )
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
        is_valid=is_valid,
        outcome_status=out_val,
        missing_fields=missing,
    )
    elig, reason = evaluate_comparison_eligibility(baseline_norm, cand)
    if not is_valid and elig == "ELIGIBLE":
        elig = "MISSING_DATA"
        reason = run.error_message or f"Run outcome is {out_val}"
    cand.comparison_eligibility = elig
    cand.ineligibility_reason = reason
    return cand
