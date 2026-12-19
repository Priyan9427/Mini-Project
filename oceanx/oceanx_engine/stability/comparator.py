"""
OceanX Implementation 04 — Phase 3 & Phase 5:
Finding Comparison Engine and Conclusion Flip Detector.

Preserves all approved production OceanX thresholds (PROT = 0.010 °C/yr,
noise_floor = 0.002 °C/yr, reversal min_delta = 0.005 °C/yr, TOST alpha = 0.05)
while providing rich 7-facet comparison records and explicit conclusion-change
classification without ever coercing INCONCLUSIVE or MISSING results.
"""

from __future__ import annotations

from enum import Enum
import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from pydantic import BaseModel, Field

from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_NOISE_FLOOR,
    DEFAULT_PROT_THRESHOLD,
    DEFAULT_REVERSAL_MIN_DELTA,
    check_directional_reversal,
    classify_finding_stability,
    compute_tost_equivalence,
)
from oceanx.oceanx_engine.orchestration.investigation_contracts import (
    AlternativeRunRecord,
    InvestigationRunOutcome,
)
from oceanx.oceanx_engine.stability.normalizer import (
    EligibilityStatus,
    NormalizedFinding,
    assess_spatial_support,
    evaluate_comparison_eligibility,
)


class ComparisonCategory(str, Enum):
    """Comprehensive scientific comparison outcome across baseline vs alternative."""

    STABLE = "STABLE"
    WEAKENED = "WEAKENED"
    DISAPPEARED = "DISAPPEARED"
    DIRECTIONAL_REVERSAL = "DIRECTIONAL_REVERSAL"
    DIFFERENTLY_EXPLAINED = "DIFFERENTLY_EXPLAINED"
    UNSTABLE = "UNSTABLE"
    INCONCLUSIVE = "INCONCLUSIVE"
    UNSUPPORTED = "UNSUPPORTED"
    MISSING_OR_INELIGIBLE = "MISSING_OR_INELIGIBLE"


class ConclusionFlipType(str, Enum):
    """Granular scientific conclusion change markers."""

    DIRECTION_REVERSAL = "DIRECTION_REVERSAL"
    SIGNIFICANCE_LOSS = "SIGNIFICANCE_LOSS"
    EFFECT_ATTENUATION = "EFFECT_ATTENUATION"
    FINDING_DISAPPEARANCE = "FINDING_DISAPPEARANCE"
    EMERGENT_FINDING = "EMERGENT_FINDING"
    CONDITION_SPECIFIC = "CONDITION_SPECIFIC"


class FindingComparisonRecord(BaseModel):
    """Structured 7-aspect comparison between a normalized baseline and alternative finding."""

    comparison_id: str
    baseline_config_id: str
    alternative_config_id: str
    rep_id: str
    changed_dimensions: List[str] = Field(default_factory=list)

    # Eligibility & Missing Guard
    eligibility: EligibilityStatus
    ineligibility_reason: Optional[str] = None
    is_valid_comparison: bool = False

    # Geographic support & estimand qualification
    spatial_support_relationship: Optional[str] = None
    baseline_bounding_box: Optional[Dict[str, float]] = None
    alternative_bounding_box: Optional[Dict[str, float]] = None
    baseline_spatial_area_km2: Optional[float] = None
    alternative_spatial_area_km2: Optional[float] = None
    alternative_area_fraction_of_baseline: Optional[float] = None
    spatial_support_nested: Optional[bool] = None
    estimand_qualification: Optional[str] = None

    # 1. Direction of relationship
    baseline_direction: str
    alternative_direction: str
    same_direction: Optional[bool] = None

    # 2. Magnitude of effect
    baseline_effect: Optional[float] = None
    alternative_effect: Optional[float] = None
    delta_effect: Optional[float] = None
    abs_delta_effect: Optional[float] = None
    attenuation_ratio: Optional[float] = None

    # 3. Statistical evidence
    baseline_significant: Optional[bool] = None
    alternative_significant: Optional[bool] = None
    baseline_p_value: Optional[float] = None
    alternative_p_value: Optional[float] = None

    # 4. Confidence intervals
    baseline_ci_95: Optional[Tuple[float, float]] = None
    alternative_ci_95: Optional[Tuple[float, float]] = None
    ci_95_overlap: Optional[bool] = None
    paired_ci_90: Optional[Tuple[float, float]] = None
    paired_ci_95: Optional[Tuple[float, float]] = None

    # 5. Equivalence criteria (approved Schuirmann TOST / PROT)
    prot_threshold: float = DEFAULT_PROT_THRESHOLD
    effective_se: Optional[float] = None
    independent_se_diff: Optional[float] = None
    paired_se: Optional[float] = None
    se_method: Optional[str] = None
    tost_p_value: Optional[float] = None
    tost_equivalent: Optional[bool] = None
    approved_stability_status: str = "INVALID"

    # 6. Sample & coverage differences
    sample_size_baseline: Optional[int] = None
    sample_size_alternative: Optional[int] = None
    sample_size_diff: Optional[int] = None
    sample_size_ratio: Optional[float] = None
    coverage_notes: List[str] = Field(default_factory=list)

    # 7. Conclusion category & Flip markers
    conclusion_category: ComparisonCategory
    conclusion_flips: List[ConclusionFlipType] = Field(default_factory=list)
    summary: str = ""


class ConclusionChangeDetector:
    """
    Detects conclusion-change patterns using approved OceanX thresholds while
    never coercing INCONCLUSIVE or MISSING comparisons into STABLE/UNSTABLE.
    """

    def __init__(
        self,
        *,
        prot_threshold: float = DEFAULT_PROT_THRESHOLD,
        noise_floor: float = DEFAULT_NOISE_FLOOR,
        min_reversal_delta: float = DEFAULT_REVERSAL_MIN_DELTA,
        alpha: float = 0.05,
    ):
        self.prot_threshold = float(prot_threshold)
        self.noise_floor = float(noise_floor)
        self.min_reversal_delta = float(min_reversal_delta)
        self.alpha = float(alpha)

    def detect(
        self,
        *,
        baseline: NormalizedFinding,
        alternative: NormalizedFinding,
        approved_status: StabilityStatus,
        delta: float,
        paired_ci_95: Tuple[float, float],
        tost_equivalent: bool,
    ) -> Tuple[ComparisonCategory, List[ConclusionFlipType], str]:
        flips: List[ConclusionFlipType] = []
        b_eff = float(baseline.effect_estimate or 0.0)
        a_eff = float(alternative.effect_estimate or 0.0)
        b_abs = abs(b_eff)
        a_abs = abs(a_eff)
        b_sig = baseline.statistical_significance
        a_sig = alternative.statistical_significance

        ev_cfg = alternative.evidence_configuration
        is_conditional = bool(
            ev_cfg.get("temporal_windows")
            or ev_cfg.get("seasonal_selections")
            or ev_cfg.get("observation_subsets")
        )

        # Evaluate statistically significant flip signals while keeping INCONCLUSIVE strictly uncoerced
        is_reversal_flag = approved_status == StabilityStatus.DIRECTIONAL_REVERSAL
        if is_reversal_flag:
            flips.append(ConclusionFlipType.DIRECTION_REVERSAL)

        # Significance transitions.
        # SIG-LOSS fix: only flag SIGNIFICANCE_LOSS when the TREND CHANGE is non-trivial
        # (|delta| >= noise_floor).  For identical or nearly-identical series (delta ≈ 0),
        # random bootstrap fluctuations can cause one SE to cross the significance threshold
        # while the other does not — that is a numerical artefact, not a genuine significance
        # transition.  When the finding genuinely disappears or weakens (|delta| is non-trivial),
        # SIGNIFICANCE_LOSS is still flagged correctly.
        if b_sig is True and a_sig is False and abs(delta) >= self.noise_floor:
            flips.append(ConclusionFlipType.SIGNIFICANCE_LOSS)
        elif b_sig is False and a_sig is True and abs(delta) >= self.prot_threshold:
            flips.append(ConclusionFlipType.EMERGENT_FINDING)

        # Attenuation & Disappearance (only same-direction weakening)
        attenuated = (
            not is_reversal_flag
            and b_abs >= self.noise_floor
            and a_abs < 0.65 * b_abs
            and abs(delta) >= self.prot_threshold
        )
        disappeared = (
            not is_reversal_flag
            and b_abs >= self.noise_floor
            and (a_sig is False)
            and (a_abs < max(self.noise_floor, 0.25 * b_abs))
        )
        if disappeared:
            if ConclusionFlipType.SIGNIFICANCE_LOSS not in flips:
                flips.append(ConclusionFlipType.SIGNIFICANCE_LOSS)
            flips.append(ConclusionFlipType.FINDING_DISAPPEARANCE)
        elif attenuated:
            flips.append(ConclusionFlipType.EFFECT_ATTENUATION)

        if is_conditional and approved_status != StabilityStatus.STABLE:
            flips.append(ConclusionFlipType.CONDITION_SPECIFIC)

        # Preserve approved 4-state taxonomy without coercing INCONCLUSIVE
        if approved_status == StabilityStatus.DIRECTIONAL_REVERSAL:
            return (
                ComparisonCategory.DIRECTIONAL_REVERSAL,
                flips,
                f"Direction reversal detected ({b_eff:+.4f} -> {a_eff:+.4f} °C/yr; Delta={delta:+.4f}).",
            )
        if approved_status == StabilityStatus.INCONCLUSIVE:
            return (
                ComparisonCategory.INCONCLUSIVE,
                flips,
                f"Inconclusive TOST equivalence (Delta={delta:+.4f}, paired 95% CI [{paired_ci_95[0]:+.4f}, {paired_ci_95[1]:+.4f}]). "
                "Cannot coerce inconclusive precision into STABLE or UNSTABLE.",
            )
        if approved_status == StabilityStatus.STABLE and tost_equivalent:
            return (
                ComparisonCategory.STABLE,
                flips,
                f"Equivalent within ±{self.prot_threshold:.3f} °C/yr PROT (Delta={delta:+.4f}).",
            )

        # approved_status == UNSTABLE: distinguish WEAKENED / DISAPPEARED / DIFFERENTLY_EXPLAINED / UNSTABLE
        if ConclusionFlipType.FINDING_DISAPPEARANCE in flips:
            return (
                ComparisonCategory.DISAPPEARED,
                flips,
                f"Baseline finding disappeared under alternative representation ({b_eff:+.4f} -> {a_eff:+.4f} °C/yr).",
            )
        if ConclusionFlipType.EFFECT_ATTENUATION in flips or ConclusionFlipType.SIGNIFICANCE_LOSS in flips:
            return (
                ComparisonCategory.WEAKENED,
                flips,
                f"Finding weakened or lost statistical significance ({b_eff:+.4f} -> {a_eff:+.4f} °C/yr).",
            )
        if ConclusionFlipType.EMERGENT_FINDING in flips or ConclusionFlipType.CONDITION_SPECIFIC in flips:
            return (
                ComparisonCategory.DIFFERENTLY_EXPLAINED,
                flips,
                f"Finding became significant or condition-specific under alternative representation ({b_eff:+.4f} -> {a_eff:+.4f} °C/yr).",
            )
        return (
            ComparisonCategory.UNSTABLE,
            flips,
            f"Statistically significant divergence |Delta|={abs(delta):.4f} >= PROT ({self.prot_threshold:.3f} °C/yr).",
        )


_VALID_PERSISTED_SE_METHODS = frozenset({"paired", "independent", "method_b", "upper_bound"})


def _pos_finite(val: Optional[float]) -> Optional[float]:
    if val is None:
        return None
    f = float(val)
    return f if (math.isfinite(f) and f > 0.0) else None


def _resolve_persisted_se(
    *,
    baseline: NormalizedFinding,
    alternative: NormalizedFinding,
    run_record: AlternativeRunRecord,
) -> Tuple[Optional[float], Optional[str], Optional[str]]:
    """Resolve TOST SE strictly from persisted SDR-009 metadata without fallback fabrication."""
    rec_method = run_record.se_method
    if rec_method not in _VALID_PERSISTED_SE_METHODS:
        return (
            None,
            rec_method,
            "Persisted run_record lacks valid SDR-009 se_method metadata; refusing to substitute paired_se or fabricate a fallback.",
        )

    base_cad = baseline.evidence_configuration.get("temporal_aggregation")
    alt_cad = alternative.evidence_configuration.get("temporal_aggregation")
    explicit_cross_cadence = bool(base_cad and alt_cad and str(base_cad) != str(alt_cad))
    if explicit_cross_cadence and rec_method == "paired":
        return (
            None,
            rec_method,
            "Contradictory SDR-009 metadata: cross-cadence comparison cannot use paired SE method.",
        )

    rec_eff = _pos_finite(run_record.effective_se)
    rec_ind = _pos_finite(run_record.independent_se_diff)
    rec_paired = _pos_finite(run_record.paired_se)

    if rec_eff is not None:
        if rec_method == "independent" and rec_ind is not None:
            if abs(rec_eff - rec_ind) > 1e-9 * max(1.0, rec_ind):
                return (
                    None,
                    rec_method,
                    "Contradictory SDR-009 metadata: independent_se_diff does not match effective_se.",
                )
        return (rec_eff, rec_method, None)

    if rec_method == "independent" and rec_ind is not None:
        return (rec_ind, "independent", None)

    if rec_method in ("paired", "method_b") and rec_paired is not None:
        return (rec_paired, rec_method, None)

    return (
        None,
        rec_method,
        f"Persisted run_record lacks valid positive SE for se_method='{rec_method}'.",
    )


class FindingComparisonEngine:
    """Executes structured comparisons between normalized baseline and alternative findings."""

    def __init__(
        self,
        *,
        prot_threshold: float = DEFAULT_PROT_THRESHOLD,
        noise_floor: float = DEFAULT_NOISE_FLOOR,
        min_reversal_delta: float = DEFAULT_REVERSAL_MIN_DELTA,
        alpha: float = 0.05,
    ):
        self.prot_threshold = float(prot_threshold)
        self.noise_floor = float(noise_floor)
        self.min_reversal_delta = float(min_reversal_delta)
        self.alpha = float(alpha)
        self.flip_detector = ConclusionChangeDetector(
            prot_threshold=self.prot_threshold,
            noise_floor=self.noise_floor,
            min_reversal_delta=self.min_reversal_delta,
            alpha=self.alpha,
        )

    def compare(
        self,
        baseline: NormalizedFinding,
        alternative: NormalizedFinding,
        *,
        run_record: Optional[AlternativeRunRecord] = None,
        paired_result: Optional[PairedInferenceResult] = None,
        stability_result: Optional[StabilityClassificationResult] = None,
        paired_se_override: Optional[float] = None,
    ) -> FindingComparisonRecord:
        comp_id = f"{baseline.rep_id}_vs_{alternative.rep_id}"
        elig, inelig_reason = evaluate_comparison_eligibility(baseline, alternative)
        support = assess_spatial_support(baseline, alternative)
        if run_record is not None and run_record.outcome_status == InvestigationRunOutcome.UNSUPPORTED_ANALYSIS:
            elig = "UNSUPPORTED"
            inelig_reason = (
                run_record.error_message
                or inelig_reason
                or "Run outcome is UNSUPPORTED_ANALYSIS; no legitimate stability comparison exists."
            )
        support_fields: Dict[str, Any] = {
            "spatial_support_relationship": support.relationship,
            "baseline_bounding_box": support.baseline_bounding_box,
            "alternative_bounding_box": support.alternative_bounding_box,
            "baseline_spatial_area_km2": support.baseline_area_km2,
            "alternative_spatial_area_km2": support.alternative_area_km2,
            "alternative_area_fraction_of_baseline": support.alternative_area_fraction_of_baseline,
            "spatial_support_nested": support.nested,
            "estimand_qualification": support.estimand_qualification,
        }

        n_base = baseline.sample_size
        n_alt = alternative.sample_size
        n_diff = (n_alt - n_base) if (n_base is not None and n_alt is not None) else None
        n_ratio = (float(n_alt) / float(n_base)) if (n_base and n_alt is not None and n_base > 0) else None
        cov_notes: List[str] = []
        if support.estimand_qualification:
            cov_notes.append(support.estimand_qualification)
        if n_ratio is not None and n_ratio < 0.50:
            cov_notes.append(f"Alternative retains {n_ratio * 100:.1f}% of baseline timesteps ({n_alt}/{n_base}).")

        if elig != "ELIGIBLE":
            is_unsupported = elig == "UNSUPPORTED"
            return FindingComparisonRecord(
                comparison_id=comp_id,
                baseline_config_id=baseline.config_id,
                alternative_config_id=alternative.config_id,
                rep_id=alternative.rep_id,
                changed_dimensions=list(alternative.changed_dimensions),
                eligibility=elig,
                ineligibility_reason=inelig_reason or alternative.ineligibility_reason,
                is_valid_comparison=False,
                **support_fields,
                baseline_direction=baseline.direction,
                alternative_direction=alternative.direction,
                same_direction=None,
                baseline_effect=baseline.effect_estimate,
                alternative_effect=alternative.effect_estimate,
                baseline_significant=baseline.statistical_significance,
                alternative_significant=alternative.statistical_significance,
                baseline_p_value=baseline.p_value,
                alternative_p_value=alternative.p_value,
                baseline_ci_95=baseline.confidence_interval_95,
                alternative_ci_95=alternative.confidence_interval_95,
                prot_threshold=self.prot_threshold,
                approved_stability_status="UNSUPPORTED" if is_unsupported else "INVALID",
                sample_size_baseline=n_base,
                sample_size_alternative=n_alt,
                sample_size_diff=n_diff,
                sample_size_ratio=n_ratio,
                coverage_notes=cov_notes,
                conclusion_category=(
                    ComparisonCategory.UNSUPPORTED
                    if is_unsupported
                    else ComparisonCategory.MISSING_OR_INELIGIBLE
                ),
                conclusion_flips=[],
                summary=(
                    f"Unsupported comparison: {inelig_reason or alternative.ineligibility_reason}"
                    if is_unsupported
                    else f"Ineligible or missing comparison: {inelig_reason or alternative.ineligibility_reason}"
                ),
            )

        assert baseline.effect_estimate is not None and alternative.effect_estimate is not None
        b_eff = float(baseline.effect_estimate)
        a_eff = float(alternative.effect_estimate)
        delta = (
            float(run_record.delta_trend)
            if (run_record is not None and run_record.delta_trend is not None and math.isfinite(run_record.delta_trend))
            else (a_eff - b_eff)
        )
        abs_delta = abs(delta)
        atten_ratio = (abs(a_eff) / abs(b_eff)) if abs(b_eff) > 1e-12 else None

        # Resolve approved TOST classification using existing engine contracts without altering rules
        diag_paired_se: Optional[float] = (
            _pos_finite(getattr(paired_result, "paired_se", None))
            if paired_result is not None
            else (_pos_finite(run_record.paired_se) if run_record is not None else None)
        )
        diag_ind_se: Optional[float] = (
            _pos_finite(getattr(paired_result, "independent_se_diff", None))
            if paired_result is not None
            else (_pos_finite(run_record.independent_se_diff) if run_record is not None else None)
        )
        eff_se_used: Optional[float] = None
        se_method_used: Optional[str] = None
        invalid_reason: Optional[str] = None

        if stability_result is not None:
            approved_status = stability_result.status
            tost_p = float(stability_result.tost_p_value) if math.isfinite(stability_result.tost_p_value) else None
            tost_equiv = bool(approved_status == StabilityStatus.STABLE)
            p_ci90 = stability_result.paired_ci_90
            p_ci95 = stability_result.paired_ci_95
            if getattr(stability_result, "tost_result", None) is not None:
                eff_se_used = _pos_finite(stability_result.tost_result.se)
            se_method_used = getattr(stability_result, "uncertainty_method_selected", None) or (
                run_record.se_method if run_record is not None else None
            )
            if eff_se_used is None and run_record is not None:
                eff_se_used = _pos_finite(run_record.effective_se)
        elif paired_result is not None:
            stab = classify_finding_stability(
                paired_result,
                prot_threshold=self.prot_threshold,
                alpha=self.alpha,
                noise_floor=self.noise_floor,
                min_reversal_delta=self.min_reversal_delta,
            )
            approved_status = stab.status
            tost_p = float(stab.tost_p_value) if math.isfinite(stab.tost_p_value) else None
            tost_equiv = bool(approved_status == StabilityStatus.STABLE)
            p_ci90 = stab.paired_ci_90
            p_ci95 = stab.paired_ci_95
            if getattr(stab, "tost_result", None) is not None:
                eff_se_used = _pos_finite(stab.tost_result.se)
            se_method_used = getattr(stab, "uncertainty_method_selected", None)
        else:
            # Evaluate directly from persisted SDR-009 metadata, explicit override, or standalone finding SE
            se_for_tost: Optional[float] = _pos_finite(paired_se_override)
            if se_for_tost is not None:
                se_method_used = "override"
            elif run_record is not None:
                se_for_tost, se_method_used, invalid_reason = _resolve_persisted_se(
                    baseline=baseline,
                    alternative=alternative,
                    run_record=run_record,
                )
            elif baseline.uncertainty_se is not None and alternative.uncertainty_se is not None:
                se_for_tost = _pos_finite(math.sqrt(baseline.uncertainty_se ** 2 + alternative.uncertainty_se ** 2))
                if se_for_tost is not None:
                    se_method_used = "independent_approx"

            eff_se_used = se_for_tost

            if se_for_tost is None or not math.isfinite(se_for_tost) or se_for_tost <= 0.0:
                approved_status = StabilityStatus.INVALID
                tost_p = None
                tost_equiv = False
                p_ci90 = (np.nan, np.nan)
                p_ci95 = (np.nan, np.nan)
                if invalid_reason is None:
                    invalid_reason = "TOST standard error or divergence undefined/INVALID."
            else:
                tost = compute_tost_equivalence(
                    delta=delta,
                    se=se_for_tost,
                    prot_threshold=self.prot_threshold,
                    alpha=self.alpha,
                    se_method=se_method_used or "paired_or_independent",
                )
                p_ci90 = (tost.ci_90_lower, tost.ci_90_upper)
                p_ci95 = (tost.ci_95_lower, tost.ci_95_upper)
                tost_p = float(tost.tost_p_value)
                tost_equiv = bool(tost.is_equivalent)
                is_rev, _ = check_directional_reversal(
                    b_base=b_eff,
                    b_alt=a_eff,
                    delta=delta,
                    ci_95=p_ci95,
                    se_base=baseline.uncertainty_se,
                    se_alt=alternative.uncertainty_se,
                    noise_floor=self.noise_floor,
                    min_delta=self.min_reversal_delta,
                )
                if run_record is not None and run_record.stability_status in {s.value for s in StabilityStatus}:
                    approved_status = StabilityStatus(run_record.stability_status)
                elif is_rev:
                    approved_status = StabilityStatus.DIRECTIONAL_REVERSAL
                elif tost.is_equivalent:
                    approved_status = StabilityStatus.STABLE
                elif abs(delta) >= self.prot_threshold and (p_ci95[0] > 0.0 or p_ci95[1] < 0.0):
                    approved_status = StabilityStatus.UNSTABLE
                else:
                    approved_status = StabilityStatus.INCONCLUSIVE

        if approved_status == StabilityStatus.INVALID:
            return FindingComparisonRecord(
                comparison_id=comp_id,
                baseline_config_id=baseline.config_id,
                alternative_config_id=alternative.config_id,
                rep_id=alternative.rep_id,
                changed_dimensions=list(alternative.changed_dimensions),
                eligibility="MISSING_DATA",
                ineligibility_reason=invalid_reason or "TOST standard error or divergence undefined/INVALID.",
                is_valid_comparison=False,
                **support_fields,
                baseline_direction=baseline.direction,
                alternative_direction=alternative.direction,
                baseline_effect=b_eff,
                alternative_effect=a_eff,
                delta_effect=delta,
                prot_threshold=self.prot_threshold,
                effective_se=eff_se_used,
                independent_se_diff=diag_ind_se,
                paired_se=diag_paired_se,
                se_method=se_method_used,
                approved_stability_status="INVALID",
                sample_size_baseline=n_base,
                sample_size_alternative=n_alt,
                sample_size_diff=n_diff,
                sample_size_ratio=n_ratio,
                conclusion_category=ComparisonCategory.MISSING_OR_INELIGIBLE,
                summary=invalid_reason or "Comparison marked INVALID due to non-finite or non-positive standard error.",
            )

        ci_overlap: Optional[bool] = None
        if baseline.confidence_interval_95 and alternative.confidence_interval_95:
            b_lo, b_hi = baseline.confidence_interval_95
            a_lo, a_hi = alternative.confidence_interval_95
            ci_overlap = bool(max(b_lo, a_lo) <= min(b_hi, a_hi))

        cat, flips, summary = self.flip_detector.detect(
            baseline=baseline,
            alternative=alternative,
            approved_status=approved_status,
            delta=delta,
            paired_ci_95=p_ci95,
            tost_equivalent=tost_equiv,
        )

        clean_ci90 = (
            (float(p_ci90[0]), float(p_ci90[1]))
            if (p_ci90 and math.isfinite(p_ci90[0]) and math.isfinite(p_ci90[1]))
            else None
        )
        clean_ci95 = (
            (float(p_ci95[0]), float(p_ci95[1]))
            if (p_ci95 and math.isfinite(p_ci95[0]) and math.isfinite(p_ci95[1]))
            else None
        )

        if support.relationship == "NESTED_SUBDOMAIN" and support.estimand_qualification:
            summary = f"{summary} {support.estimand_qualification}"
        elif support.relationship == "UNKNOWN_SUPPORT":
            summary = f"{summary} Spatial support could not be independently verified."

        return FindingComparisonRecord(
            comparison_id=comp_id,
            baseline_config_id=baseline.config_id,
            alternative_config_id=alternative.config_id,
            rep_id=alternative.rep_id,
            changed_dimensions=list(alternative.changed_dimensions),
            eligibility="ELIGIBLE",
            is_valid_comparison=True,
            **support_fields,
            baseline_direction=baseline.direction,
            alternative_direction=alternative.direction,
            same_direction=(baseline.direction == alternative.direction),
            baseline_effect=b_eff,
            alternative_effect=a_eff,
            delta_effect=delta,
            abs_delta_effect=abs_delta,
            attenuation_ratio=atten_ratio,
            baseline_significant=baseline.statistical_significance,
            alternative_significant=alternative.statistical_significance,
            baseline_p_value=baseline.p_value,
            alternative_p_value=alternative.p_value,
            baseline_ci_95=baseline.confidence_interval_95,
            alternative_ci_95=alternative.confidence_interval_95,
            ci_95_overlap=ci_overlap,
            paired_ci_90=clean_ci90,
            paired_ci_95=clean_ci95,
            prot_threshold=self.prot_threshold,
            effective_se=eff_se_used,
            independent_se_diff=diag_ind_se,
            paired_se=diag_paired_se,
            se_method=se_method_used,
            tost_p_value=tost_p,
            tost_equivalent=tost_equiv,
            approved_stability_status=approved_status.value,
            sample_size_baseline=n_base,
            sample_size_alternative=n_alt,
            sample_size_diff=n_diff,
            sample_size_ratio=n_ratio,
            coverage_notes=cov_notes,
            conclusion_category=cat,
            conclusion_flips=flips,
            summary=summary,
        )
