"""
Finding Stability Engine, Two One-Sided Tests (TOST) Equivalence, and Four-Tier Classification.

Implements the Schuirmann Two One-Sided Tests (TOST) equivalence framework using the frozen
pilot threshold PROT = ±0.010 °C/year (Absolute Practical Regional Ocean Tolerance).

Four mutually exclusive classification states (with explicit evaluation precedence):
1. DIRECTIONAL_REVERSAL: Baseline and alternative trends establish statistically significant opposite directions.
2. STABLE: 90% confidence interval lies strictly within [-PROT, +PROT] (TOST p < 0.05).
3. UNSTABLE: Statistically significant trend discrepancy |Delta| >= PROT with 95% CI excluding zero.
4. INCONCLUSIVE: Data lacks statistical power or precision to confirm stability or prove instability.
"""

import logging
from typing import Any, Dict, Literal, Optional, Tuple
import numpy as np
from scipy import stats

from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
    TOSTResult,
)
from oceanx.oceanx_engine.analysis.method_b_contract import (
    MethodBApplicabilityClause,
    MethodBApplicabilityEvaluation,
    MethodBApplicabilityViolation,
    evaluate_method_b_applicability,
)

logger = logging.getLogger(__name__)

# Frozen Pilot Practical Regional Ocean Tolerance
DEFAULT_PROT_THRESHOLD: float = 0.010  # °C/year

# Scientific thresholds for directional reversal detection
DEFAULT_NOISE_FLOOR: float = 0.002  # °C/year: minimum baseline trend magnitude to assert directionality
DEFAULT_REVERSAL_MIN_DELTA: float = 0.005  # °C/year: minimum divergence magnitude to constitute reversal


def compute_tost_equivalence(
    delta: float,
    se: float,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    alpha: float = 0.05,
    df: Optional[int] = None,
    se_method: str = "paired",
    limitations: Optional[str] = None,
) -> TOSTResult:
    """
    Perform Schuirmann Two One-Sided Tests (TOST) for practical equivalence.

    Lower test: H01: delta <= -PROT vs HA1: delta > -PROT
        t1 = (delta - (-PROT)) / SE = (delta + PROT) / SE
        p1 = P(T > t1)
    Upper test: H02: delta >= +PROT vs HA2: delta < +PROT
        t2 = (PROT - delta) / SE
        p2 = P(T > t2)

    Combined TOST p-value:
        p_TOST = max(p1, p2)
    Rejection of both null hypotheses at level alpha establishes equivalence:
        is_equivalent = p_TOST < alpha

    By Schuirmann's theorem, this decision is mathematically identical to the (1 - 2*alpha)
    confidence interval lying strictly inside [-PROT, +PROT].
    """
    delta_val = float(delta)
    se_val = float(se)
    prot = abs(float(prot_threshold))

    # Guard against invalid or non-finite inputs
    if not np.isfinite(delta_val) or not np.isfinite(se_val) or se_val <= 0.0 or prot <= 0.0:
        lim = limitations or "Invalid, non-positive, or non-finite standard error or delta."
        return TOSTResult(
            delta_trend=delta_val if np.isfinite(delta_val) else np.nan,
            prot_threshold=prot,
            se=se_val if np.isfinite(se_val) else np.nan,
            se_method=se_method,
            df=df,
            alpha=alpha,
            t1=np.nan,
            p1=np.nan,
            t2=np.nan,
            p2=np.nan,
            tost_p_value=np.nan,
            is_equivalent=False,
            ci_90_lower=np.nan,
            ci_90_upper=np.nan,
            ci_95_lower=np.nan,
            ci_95_upper=np.nan,
            inference_limitations=lim,
        )

    logger.debug(
        "TOST inputs: delta=%.6f, SE=%.6f, PROT=±%.4f, alpha=%.3f, df=%s, se_method=%s",
        delta_val, se_val, prot, alpha, df, se_method,
    )

    t1 = (delta_val + prot) / se_val
    t2 = (prot - delta_val) / se_val

    use_t = (df is not None and df > 0)
    if use_t:
        p1 = float(stats.t.sf(t1, df=df))
        p2 = float(stats.t.sf(t2, df=df))
        crit_90 = float(stats.t.ppf(1.0 - alpha, df=df))
        crit_95 = float(stats.t.ppf(1.0 - alpha / 2.0, df=df))
    else:
        p1 = float(stats.norm.sf(t1))
        p2 = float(stats.norm.sf(t2))
        crit_90 = float(stats.norm.ppf(1.0 - alpha))
        crit_95 = float(stats.norm.ppf(1.0 - alpha / 2.0))

    tost_p = max(p1, p2)
    is_equiv = bool(tost_p < alpha)

    logger.debug(
        "TOST computed: t1=%.4f (p1=%.4f), t2=%.4f (p2=%.4f) => tost_p=%.4f, "
        "is_equivalent=%s, distribution=%s",
        t1, p1, t2, p2, tost_p, is_equiv, "t" if use_t else "normal",
    )

    ci_90_low = delta_val - crit_90 * se_val
    ci_90_high = delta_val + crit_90 * se_val
    ci_95_low = delta_val - crit_95 * se_val
    ci_95_high = delta_val + crit_95 * se_val

    return TOSTResult(
        delta_trend=delta_val,
        prot_threshold=prot,
        se=se_val,
        se_method=se_method,
        df=df if use_t else None,
        alpha=alpha,
        t1=t1,
        p1=p1,
        t2=t2,
        p2=p2,
        tost_p_value=tost_p,
        is_equivalent=is_equiv,
        ci_90_lower=ci_90_low,
        ci_90_upper=ci_90_high,
        ci_95_lower=ci_95_low,
        ci_95_upper=ci_95_high,
        inference_limitations=limitations,
    )


def resolve_comparison_uncertainty(
    paired_result: PairedInferenceResult,
    se_choice: Literal["auto", "paired", "independent", "upper_bound", "method_b"] = "auto",
    method_b_eval: Optional[MethodBApplicabilityEvaluation] = None,
) -> Tuple[float, str, Optional[str]]:
    """
    Determine the appropriate standard error and inference basis for a comparison.

    Implements Phase 2.1 Audit Rule 9 & SDR-009:
    - Same-cadence comparisons (REP_3, REP_4 vs REP_0): use paired_se (PMBB).
    - Cross-cadence comparisons (REP_1, REP_2 vs REP_0): use independent_se_diff
      because contemporaneous bivariate pairing is physically unavailable across cadences.
      Conditionally conservative under the explicit assumption that Cov(beta_A, beta_B) >= 0.
    - Explicit 'upper_bound': uses covariance-independent upper bound SE_upper = SE_0 + SE_k,
      which is universally conservative across all possible covariances (worst-case rho = -1).
    - Explicit 'method_b': Common-Calendar Moving Block Bootstrap. Permitted ONLY when
      all 7 clauses of the Method B Production Applicability Contract are fulfilled.
      If any clause fails, immediately routes to Method A (independent_se_diff) fallback.
    """
    method_str = getattr(paired_result, "method", "").lower()
    is_cross_cadence = (
        "multi-scale" in method_str
        or "quantile" in method_str
        or "cross-cadence" in method_str
        or (paired_result.alternative_id in ("REP_1", "REP_2") and "pmbb" not in method_str)
    )

    if se_choice == "upper_bound":
        if getattr(paired_result, "se_upper_bound", None) is not None:
            se = float(paired_result.se_upper_bound)
        elif (
            getattr(paired_result, "se_baseline", None) is not None
            and getattr(paired_result, "se_alternative", None) is not None
        ):
            se = float(paired_result.se_baseline + paired_result.se_alternative)
        else:
            se = float(paired_result.independent_se_diff * np.sqrt(2))
        method = "upper_bound"
        lim = (
            "Covariance-independent upper bound SE_upper = SE_0 + SE_k. "
            "Universally conservative regardless of estimator covariance Cov(beta_A, beta_B), "
            "representing the worst-case variance under correlation rho = -1.0."
        )
    elif se_choice == "method_b":
        if method_b_eval is None or not method_b_eval.is_permitted:
            # Fallback to Method A because applicability contract failed or was not evaluated
            se = float(paired_result.independent_se_diff)
            method = "independent"
            reasons = "; ".join(method_b_eval.rejection_reasons) if method_b_eval else "Contract evaluation missing"
            lim = (
                f"Method B requested but rejected by applicability contract ({reasons}). "
                f"Rerouted to Method A independent standard error under Phase 2.1 Audit Rule 9."
            )
        else:
            # Method B permitted: utilizes common-calendar paired standard error
            se = float(paired_result.paired_se)
            method = "method_b"
            lim = (
                "Common-Calendar Moving Block Bootstrap (Method B) preserving analytical multi-scale "
                "estimator covariance under the strict pure linear temporal aggregation contract on shared source observations."
            )
    elif se_choice == "independent" or (se_choice == "auto" and is_cross_cadence):
        se = float(paired_result.independent_se_diff)
        method = "independent"
        lim = (
            "Cross-cadence comparison lacks contemporaneous 1-to-1 temporal support; "
            "utilizing independent standard error sqrt(Var_A + Var_B). "
            "Conditionally conservative under the assumption of non-negative estimator covariance Cov(beta_A, beta_B) >= 0; "
            "in scenarios with negative covariance, independent standard error would be anti-conservative."
        )
    else:
        se = float(paired_result.paired_se)
        method = "paired"
        lim = "Synchronous same-cadence Paired Moving Block Bootstrap preserving empirical covariance."

    return se, method, lim


def check_directional_reversal(
    b_base: float,
    b_alt: float,
    delta: float,
    ci_95: Tuple[float, float],
    se_base: Optional[float] = None,
    se_alt: Optional[float] = None,
    noise_floor: float = DEFAULT_NOISE_FLOOR,
    min_delta: float = DEFAULT_REVERSAL_MIN_DELTA,
) -> Tuple[bool, str]:
    """
    Statistically robust directional reversal evaluation.

    Requirements for directional reversal:
    1. Opposing signs: sign(b_base) != sign(b_alt) and neither is zero.
    2. Baseline trend is statistically distinguishable from zero:
       |b_base| >= max(noise_floor, 1.96 * se_base) using the declared 95%
       two-sided normal significance convention. If the baseline SE is missing,
       non-finite, or non-positive, a reversal is NOT confirmed.
    3. Alternative trend is distinguishable from zero using the same convention
       and the same missing-uncertainty guard.
    4. Practical discrepancy magnitude: |delta| >= min_delta (default 0.005 °C/yr).
    5. Trend difference is statistically significant: 95% CI of delta excludes zero.

    Missing or invalid per-estimate uncertainty never silently confirms a reversal;
    the caller falls through to the existing STABLE/UNSTABLE/INCONCLUSIVE
    classification without ever claiming an established direction flip.
    """
    b_base_val = float(b_base)
    b_alt_val = float(b_alt)
    delta_val = float(delta)

    if not np.isfinite(b_base_val) or not np.isfinite(b_alt_val) or not np.isfinite(delta_val):
        return False, "Non-finite trend estimates."

    # 1. Sign check
    if np.sign(b_base_val) == np.sign(b_alt_val) or b_base_val == 0.0 or b_alt_val == 0.0:
        return False, "Trends share the same sign direction or are exactly zero."

    # 2. Baseline directionality check (requires valid uncertainty)
    se_base_val = float(se_base) if se_base is not None else float("nan")
    if not np.isfinite(se_base_val) or se_base_val <= 0.0:
        return False, (
            "Baseline trend standard error SE_0 is missing, non-finite, or non-positive; "
            "the baseline direction cannot be distinguished from zero, so no directional "
            "reversal is confirmed."
        )
    base_thresh = max(float(noise_floor), 1.96 * se_base_val)
    if abs(b_base_val) < base_thresh:
        return False, (
            f"Baseline trend |beta_0|={abs(b_base_val):.5f} is below the statistical directionality "
            f"floor ({base_thresh:.5f} °C/yr = max(noise_floor, 1.96*SE_0)); cannot assert baseline direction."
        )

    # 3. Alternative directionality check (requires valid uncertainty)
    se_alt_val = float(se_alt) if se_alt is not None else float("nan")
    if not np.isfinite(se_alt_val) or se_alt_val <= 0.0:
        return False, (
            "Alternative trend standard error SE_alt is missing, non-finite, or non-positive; "
            "the alternative direction cannot be distinguished from zero, so no directional "
            "reversal is confirmed."
        )
    alt_thresh = max(float(noise_floor), 1.96 * se_alt_val)
    if abs(b_alt_val) < alt_thresh:
        return False, (
            f"Alternative trend |beta_alt|={abs(b_alt_val):.5f} is below the statistical directionality "
            f"floor ({alt_thresh:.5f} °C/yr = max(noise_floor, 1.96*SE_alt)); cannot assert alternative direction."
        )

    # 4. Practical discrepancy magnitude
    if abs(delta_val) < min_delta:
        return False, (
            f"Discrepancy magnitude |Delta|={abs(delta_val):.5f} is below the practical reversal "
            f"threshold ({min_delta:.5f} °C/yr)."
        )

    # 5. Difference statistical significance (95% CI excludes zero)
    if not (ci_95[0] > 0.0 or ci_95[1] < 0.0):
        return False, (
            f"Trend discrepancy 95% CI [{ci_95[0]:+.5f}, {ci_95[1]:+.5f}] spans zero; "
            f"divergence is not statistically significant at alpha=0.05."
        )

    return True, "Statistically and practically established directional sign reversal."


def classify_finding_stability(
    paired_result: PairedInferenceResult,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
    alpha: float = 0.05,
    df: Optional[int] = None,
    se_choice: Literal["auto", "paired", "independent", "upper_bound", "method_b"] = "auto",
    noise_floor: float = DEFAULT_NOISE_FLOOR,
    min_reversal_delta: float = DEFAULT_REVERSAL_MIN_DELTA,
    base_evidence_cfg: Optional[Any] = None,
    alt_evidence_cfg: Optional[Any] = None,
    changed_dimension: str = "temporal_resolution",
    calendar_overlap_days: int = 1826,
    has_independent_sensor_noise: bool = False,
    has_incompatible_missing_data_rules: bool = False,
    method_b_eval: Optional[MethodBApplicabilityEvaluation] = None,
    source_file_checksum_baseline: Optional[str] = None,
    source_file_checksum_alternative: Optional[str] = None,
    lineage_provenance: Optional[Dict[str, Any]] = None,
    is_lineage_verified: bool = False,
    require_verified_lineage: bool = False,
    empirical_covariance: Optional[float] = None,
) -> StabilityClassificationResult:
    """
    Perform TOST practical equivalence testing and classify finding stability
    into the mutually exclusive four-tier taxonomy:
    1. DIRECTIONAL_REVERSAL
    2. STABLE
    3. UNSTABLE
    4. INCONCLUSIVE
    (Or INVALID for failed / non-finite inputs).
    """
    delta_beta = float(paired_result.delta_trend)
    b_A = float(paired_result.trend_baseline)
    b_B = float(paired_result.trend_alternative)

    logger.debug(
        "classify_finding_stability: baseline=%s, alternative=%s, "
        "b_A=%.6f, b_B=%.6f, delta=%.6f, prot=%.4f, se_choice=%s",
        paired_result.baseline_id, paired_result.alternative_id,
        b_A, b_B, delta_beta, prot_threshold, se_choice,
    )

    if empirical_covariance is None:
        empirical_covariance = getattr(paired_result, "covariance", None)

    # Explicit uncertainty resolution before contract metadata evaluation when not using 'method_b',
    # avoiding ID heuristics inside method_b_contract and keeping SE selection unchanged.
    pre_resolved_method: Optional[str] = None
    if se_choice != "method_b":
        se_val, se_method, lim = resolve_comparison_uncertainty(
            paired_result, se_choice=se_choice, method_b_eval=method_b_eval
        )
        pre_resolved_method = se_method

    # Rigorous Method B applicability contract evaluation
    if method_b_eval is None:
        method_b_eval = evaluate_method_b_applicability(
            base_rep_id=paired_result.baseline_id,
            alt_rep_id=paired_result.alternative_id,
            changed_dimension=changed_dimension,
            base_evidence_cfg=base_evidence_cfg,
            alt_evidence_cfg=alt_evidence_cfg,
            calendar_overlap_days=calendar_overlap_days,
            has_independent_sensor_noise=has_independent_sensor_noise,
            has_incompatible_missing_data_rules=has_incompatible_missing_data_rules,
            se_choice_requested=se_choice,
            source_file_checksum_baseline=source_file_checksum_baseline,
            source_file_checksum_alternative=source_file_checksum_alternative,
            lineage_provenance=lineage_provenance,
            is_lineage_verified=is_lineage_verified,
            require_verified_lineage=require_verified_lineage,
            empirical_covariance=empirical_covariance,
            resolved_uncertainty_method=pre_resolved_method,
        )
    elif pre_resolved_method is not None and method_b_eval.selected_uncertainty_method != pre_resolved_method:
        method_b_eval = method_b_eval.model_copy(
            update={"selected_uncertainty_method": pre_resolved_method}
        )

    if se_choice == "method_b":
        se_val, se_method, lim = resolve_comparison_uncertainty(
            paired_result, se_choice=se_choice, method_b_eval=method_b_eval
        )

    # Compute Schuirmann TOST
    tost = compute_tost_equivalence(
        delta=delta_beta,
        se=se_val,
        prot_threshold=prot_threshold,
        alpha=alpha,
        df=df,
        se_method=se_method,
        limitations=lim,
    )

    ci_90 = (tost.ci_90_lower, tost.ci_90_upper)
    ci_95 = (tost.ci_95_lower, tost.ci_95_upper)

    if not np.isfinite(se_val) or se_val <= 0.0 or not np.isfinite(delta_beta):
        return StabilityClassificationResult(
            baseline_id=paired_result.baseline_id,
            alternative_id=paired_result.alternative_id,
            delta_trend=delta_beta,
            prot_threshold=prot_threshold,
            status=StabilityStatus.INVALID,
            paired_ci_90=ci_90,
            paired_ci_95=ci_95,
            tost_p_value=np.nan,
            is_directional_reversal=False,
            justification="Standard error or trend difference is non-positive or undefined.",
            tost_result=tost,
            uncertainty_method_selected=se_method,
            method_b_evaluation=method_b_eval.model_dump() if method_b_eval else None,
        )

    # Directional reversal evaluation with noise floor protection and
    # per-estimate uncertainty (O5: missing/invalid SE never confirms reversal).
    is_reversal, reversal_reason = check_directional_reversal(
        b_base=b_A,
        b_alt=b_B,
        delta=delta_beta,
        ci_95=ci_95,
        se_base=getattr(paired_result, "se_baseline", None),
        se_alt=getattr(paired_result, "se_alternative", None),
        noise_floor=noise_floor,
        min_delta=min_reversal_delta,
    )

    logger.debug(
        "Reversal check: is_reversal=%s, reason=%s",
        is_reversal, reversal_reason,
    )

    # Precedence Step 1: DIRECTIONAL_REVERSAL
    if is_reversal:
        status = StabilityStatus.DIRECTIONAL_REVERSAL
        base_dir = "warming" if b_A >= 0.0 else "cooling"
        alt_dir = "warming" if b_B >= 0.0 else "cooling"
        justification = (
            f"DIRECTIONAL REVERSAL DETECTED: The baseline finding indicates a {base_dir} trend of "
            f"{b_A:+.4f} °C/yr, but alternative representation {paired_result.alternative_id} establishes "
            f"an opposite {alt_dir} trend of {b_B:+.4f} °C/yr (divergence Delta = {delta_beta:+.4f} °C/yr, "
            f"95% CI [{ci_95[0]:+.4f}, {ci_95[1]:+.4f}] excludes zero). The scientific conclusion flips direction."
        )

    # Precedence Step 2: STABLE (TOST equivalence confirmed within PROT)
    elif tost.is_equivalent:
        status = StabilityStatus.STABLE
        justification = (
            f"The 90% confidence interval [{ci_90[0]:+.4f}, {ci_90[1]:+.4f}] °C/yr lies "
            f"strictly inside the ±{prot_threshold:.3f} °C/yr tolerance bound (TOST p={tost.tost_p_value:.4f} < {alpha}, "
            f"{se_method} SE={se_val:.5f}). The finding is scientifically equivalent and stable under this representation."
        )

    # Precedence Step 3: UNSTABLE (Statistically significant divergence exceeding PROT)
    elif abs(delta_beta) >= prot_threshold and (ci_95[0] > 0.0 or ci_95[1] < 0.0):
        status = StabilityStatus.UNSTABLE
        justification = (
            f"The trend discrepancy |Delta|={abs(delta_beta):.4f} °C/yr exceeds the practical threshold "
            f"PROT={prot_threshold:.3f} °C/yr and the 95% CI [{ci_95[0]:+.4f}, {ci_95[1]:+.4f}] "
            f"excludes zero (TOST p={tost.tost_p_value:.4f} >= {alpha}, {se_method} SE={se_val:.5f}). "
            f"The finding is practically and statistically unstable."
        )

    # Precedence Step 4: INCONCLUSIVE (Insufficient precision or power)
    else:
        status = StabilityStatus.INCONCLUSIVE
        justification = (
            f"The 90% confidence interval [{ci_90[0]:+.4f}, {ci_90[1]:+.4f}] °C/yr extends beyond "
            f"the practical bound ±{prot_threshold:.3f} °C/yr (TOST p={tost.tost_p_value:.4f} >= {alpha}, "
            f"{se_method} SE={se_val:.5f}). The evidence lacks sufficient precision to confirm stability "
            f"or definitively establish instability."
        )

    logger.info(
        f"Stability Classification ({paired_result.baseline_id} -> {paired_result.alternative_id}): "
        f"Delta={delta_beta:+.4f} °C/yr | Status={status.value} (TOST p={tost.tost_p_value:.4f}, SE={se_val:.5f} [{se_method}])"
    )

    return StabilityClassificationResult(
        baseline_id=paired_result.baseline_id,
        alternative_id=paired_result.alternative_id,
        delta_trend=delta_beta,
        prot_threshold=prot_threshold,
        status=status,
        paired_ci_90=ci_90,
        paired_ci_95=ci_95,
        tost_p_value=tost.tost_p_value,
        is_directional_reversal=(status == StabilityStatus.DIRECTIONAL_REVERSAL),
        justification=justification,
        tost_result=tost,
        uncertainty_method_selected=se_method,
        method_b_evaluation=method_b_eval.model_dump() if method_b_eval else None,
    )
