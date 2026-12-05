"""
Comprehensive Unit and Regression Tests for Cross-Cadence Uncertainty Assumptions.

Verifies:
1. Positive covariance: Independent SE is conservative relative to true paired uncertainty
   (SE_indep > SE_true), inflating TOST p-values and protecting against false STABLE claims.
2. Zero covariance: Independent SE matches the covariance-adjusted uncertainty exactly
   (SE_indep == SE_true).
3. Negative covariance: Independent SE underestimates uncertainty (SE_indep < SE_true),
   potentially causing anti-conservative false STABLE classifications in TOST.
4. Covariance-independent upper bound (SE_upper = SE_0 + SE_k): Universally conservative
   regardless of covariance (even at rho = -1.0), but excessively conservative for practical
   equivalence testing against small tolerance margins (PROT = 0.010 °C/yr).
5. Correct TOST behavior under each tested uncertainty input.
6. Zero regression in same-cadence PMBB covariance preservation.
7. Zero regression in RSI Option A and four-tier stability classification precedence.
"""

import math
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
    TOSTResult,
)
from oceanx.oceanx_engine.analysis.paired import compute_paired_trend_inference
from oceanx.oceanx_engine.analysis.rsi import compute_rsi
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
    compute_tost_equivalence,
    resolve_comparison_uncertainty,
)


# =====================================================================
# 1. POSITIVE COVARIANCE REGIME: Independent SE is Conservative
# =====================================================================

def test_positive_covariance_independent_se_is_conservative():
    """
    When Cov(beta_0, beta_k) > 0:
        Var(beta_0 - beta_k) = Var_0 + Var_k - 2*Cov < Var_0 + Var_k
        SE_true < SE_indep = sqrt(Var_0 + Var_k)
    Demonstrates that independent SE is conservative: overstates uncertainty,
    widens confidence intervals, and yields higher TOST p-values.
    """
    se_0 = 0.003
    se_k = 0.003
    rho = 0.80  # Strong positive correlation typical of shared SST observations
    cov = rho * se_0 * se_k  # +0.0000072

    var_true = se_0**2 + se_k**2 - 2 * cov
    se_true = math.sqrt(var_true)  # ~0.001897
    se_indep = math.sqrt(se_0**2 + se_k**2)  # ~0.004243

    assert se_indep > se_true
    # Under positive covariance, independent SE is larger than true SE
    ratio = se_indep / se_true
    assert ratio > 1.50

    # Test TOST behavior with Delta near equivalence boundary: Delta = 0.006 °C/yr, PROT = 0.010 °C/yr
    delta = 0.006
    prot = 0.010

    tost_true = compute_tost_equivalence(delta=delta, se=se_true, prot_threshold=prot, alpha=0.05)
    tost_indep = compute_tost_equivalence(delta=delta, se=se_indep, prot_threshold=prot, alpha=0.05)

    # True paired uncertainty easily satisfies equivalence (tight CI)
    assert tost_true.is_equivalent is True
    assert tost_true.tost_p_value < 0.05
    assert tost_true.ci_90_upper < prot

    # Independent SE produces wider CI and higher p-value (conservative)
    assert tost_indep.tost_p_value > tost_true.tost_p_value
    assert (tost_indep.ci_90_upper - delta) > (tost_true.ci_90_upper - delta)


# =====================================================================
# 2. ZERO COVARIANCE REGIME: Independent SE is Exact
# =====================================================================

def test_zero_covariance_independent_se_is_exact():
    """
    When Cov(beta_0, beta_k) == 0:
        Var(beta_0 - beta_k) = Var_0 + Var_k - 2*(0) = Var_0 + Var_k
        SE_true == SE_indep = sqrt(Var_0 + Var_k)
    Demonstrates that independent SE is exact when estimators are orthogonal.
    """
    se_0 = 0.0025
    se_k = 0.0035
    cov = 0.0

    var_true = se_0**2 + se_k**2 - 2 * cov
    se_true = math.sqrt(var_true)
    se_indep = math.sqrt(se_0**2 + se_k**2)

    assert se_indep == pytest.approx(se_true, abs=1e-15)

    # TOST results must be numerically identical
    delta = 0.003
    prot = 0.010

    tost_true = compute_tost_equivalence(delta=delta, se=se_true, prot_threshold=prot, alpha=0.05)
    tost_indep = compute_tost_equivalence(delta=delta, se=se_indep, prot_threshold=prot, alpha=0.05)

    assert tost_true.is_equivalent == tost_indep.is_equivalent
    assert tost_true.tost_p_value == pytest.approx(tost_indep.tost_p_value, abs=1e-12)
    assert tost_true.ci_90_lower == pytest.approx(tost_indep.ci_90_lower, abs=1e-12)
    assert tost_true.ci_90_upper == pytest.approx(tost_indep.ci_90_upper, abs=1e-12)


# =====================================================================
# 3. NEGATIVE COVARIANCE REGIME: Independent SE Underestimates Uncertainty
# =====================================================================

def test_negative_covariance_independent_se_is_anti_conservative():
    """
    When Cov(beta_0, beta_k) < 0:
        Var(beta_0 - beta_k) = Var_0 + Var_k - 2*Cov = Var_0 + Var_k + 2*|Cov| > Var_0 + Var_k
        SE_true > SE_indep = sqrt(Var_0 + Var_k)
    Demonstrates that independent SE understates uncertainty under negative covariance
    and can lead to false STABLE classifications (anti-conservative bias).
    """
    se_0 = 0.0020
    se_k = 0.0020
    rho = -0.75  # Negative correlation scenario
    cov = rho * se_0 * se_k  # -0.0000030

    var_true = se_0**2 + se_k**2 - 2 * cov  # 0.000008 + 0.000006 = 0.000014
    se_true = math.sqrt(var_true)  # ~0.003742
    se_indep = math.sqrt(se_0**2 + se_k**2)  # ~0.002828

    # Independent SE underestimates true SE
    assert se_indep < se_true

    # Choose Delta near the boundary: Delta = 0.006 °C/yr with PROT = 0.010 °C/yr
    delta = 0.006
    prot = 0.010

    tost_true = compute_tost_equivalence(delta=delta, se=se_true, prot_threshold=prot, alpha=0.05)
    tost_indep = compute_tost_equivalence(delta=delta, se=se_indep, prot_threshold=prot, alpha=0.05)

    # True paired uncertainty: CI90 upper = 0.006 + 1.64485 * 0.003742 = 0.01215 > PROT (0.010)
    # The finding is NOT equivalent under true uncertainty (tost_p ~ 0.142 >= 0.05)
    assert tost_true.is_equivalent is False
    assert tost_true.tost_p_value > 0.05
    assert tost_true.ci_90_upper > prot

    # Underestimated independent SE: CI90 upper = 0.006 + 1.64485 * 0.002828 = 0.01065
    # For a slightly smaller delta = 0.0055:
    delta_edge = 0.0055
    tost_true_edge = compute_tost_equivalence(delta=delta_edge, se=se_true, prot_threshold=prot, alpha=0.05)
    tost_indep_edge = compute_tost_equivalence(delta=delta_edge, se=se_indep, prot_threshold=prot, alpha=0.05)

    # Here true CI upper = 0.0055 + 1.645*0.00374 = 0.01165 > 0.010 -> INCONCLUSIVE (p ~ 0.11)
    assert tost_true_edge.is_equivalent is False
    assert tost_true_edge.tost_p_value > 0.05

    # But independent SE: CI upper = 0.0055 + 1.645*0.00283 = 0.01015 (p ~ 0.055)
    # And for delta = 0.0050:
    delta_flip = 0.0050
    tost_true_flip = compute_tost_equivalence(delta=delta_flip, se=se_true, prot_threshold=prot, alpha=0.05)
    tost_indep_flip = compute_tost_equivalence(delta=delta_flip, se=se_indep, prot_threshold=prot, alpha=0.05)

    # True CI upper = 0.0050 + 1.645*0.00374 = 0.01115 > 0.010 -> INCONCLUSIVE (p ~ 0.09)
    assert tost_true_flip.is_equivalent is False
    assert tost_true_flip.tost_p_value >= 0.05

    # False STABLE under independent SE: CI upper = 0.0050 + 1.645*0.002828 = 0.00965 < 0.010 -> STABLE (p ~ 0.038)
    assert tost_indep_flip.is_equivalent is True
    assert tost_indep_flip.tost_p_value < 0.05

    # This directly proves that IF negative covariance existed, independent SE would be anti-conservative
    # by falsely declaring an inconclusive result as STABLE!


# =====================================================================
# 4. COVARIANCE-INDEPENDENT UPPER BOUND (SE_upper = SE_0 + SE_k)
# =====================================================================

def test_covariance_independent_upper_bound():
    """
    By Cauchy-Schwarz: -SE_0*SE_k <= Cov(beta_0, beta_k) <= +SE_0*SE_k.
    Therefore:
        Var_max = SE_0^2 + SE_k^2 - 2*(-SE_0*SE_k) = (SE_0 + SE_k)^2
        SE_upper = SE_0 + SE_k
    Demonstrates:
    1. SE_upper >= SE_true across positive, zero, and extreme negative covariance.
    2. SE_upper guarantees conservatism unconditionally.
    3. SE_upper is excessively wide for practical equivalence testing with tight margins.
    """
    se_0 = 0.004
    se_k = 0.003
    se_upper = se_0 + se_k  # 0.007

    # Test across a sweep of correlation coefficients from rho = -1.0 to +1.0
    for rho in np.linspace(-1.0, 1.0, 21):
        cov = rho * se_0 * se_k
        var_true = se_0**2 + se_k**2 - 2 * cov
        se_true = math.sqrt(max(0.0, var_true))

        # SE_upper must be greater than or equal to true SE for ALL rho
        assert se_upper >= se_true - 1e-12

    # Extreme worst case: rho = -1.0 (exact equality with upper bound)
    cov_worst = -1.0 * se_0 * se_k
    var_worst = se_0**2 + se_k**2 - 2 * cov_worst
    assert math.sqrt(var_worst) == pytest.approx(se_upper, abs=1e-12)

    # Practical limitation evaluation:
    # Under realistic oceanographic noise where se_0 ~ 0.056, se_k ~ 0.056:
    se_ocean_0 = 0.056
    se_ocean_k = 0.056
    se_ocean_indep = math.sqrt(se_ocean_0**2 + se_ocean_k**2)  # 0.0792 °C/yr
    se_ocean_upper = se_ocean_0 + se_ocean_k  # 0.1120 °C/yr

    # Inflation ratio over independent SE is sqrt(2) ~ 1.414 (41.4% wider)
    assert (se_ocean_upper / se_ocean_indep) == pytest.approx(math.sqrt(2), abs=1e-3)

    # Against PROT = 0.010, the 90% CI half-width under SE_upper is 1.645 * 0.1120 = 0.184 °C/yr,
    # which is over 18 times larger than PROT!
    ci_half_width_upper = 1.64485 * se_ocean_upper
    assert ci_half_width_upper > 18 * DEFAULT_PROT_THRESHOLD


# =====================================================================
# 5. RESOLVE_COMPARISON_UNCERTAINTY ROUTING & LIMITATION LABELS
# =====================================================================

def test_resolve_comparison_uncertainty_modes_and_provenance():
    """
    Verifies resolve_comparison_uncertainty across:
    - Same-cadence auto -> paired SE
    - Cross-cadence auto -> independent SE with conditional limitation
    - Explicit upper_bound -> SE_upper = SE_0 + SE_k with universal limitation
    """
    mock_cross = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.035,
        trend_alternative=0.036,
        delta_trend=0.001,
        paired_se=0.0015,
        covariance=0.00008,
        correlation=0.85,
        independent_se_diff=0.0042,
        se_baseline=0.0030,
        se_alternative=0.0029,
        se_upper_bound=0.0059,
        paired_ci_90_lower=-0.001,
        paired_ci_90_upper=0.003,
        paired_ci_95_lower=-0.002,
        paired_ci_95_upper=0.004,
        method="Multi-scale Cadence MBB (Quantile-Synchronized Approximation)",
    )

    # 1. Auto routing for cross-cadence -> independent
    se_auto, method_auto, lim_auto = resolve_comparison_uncertainty(mock_cross, se_choice="auto")
    assert se_auto == pytest.approx(0.0042)
    assert method_auto == "independent"
    assert "Conditionally conservative" in lim_auto
    assert "Cov(beta_A, beta_B) >= 0" in lim_auto
    assert "anti-conservative" in lim_auto

    # 2. Explicit independent
    se_indep, method_indep, lim_indep = resolve_comparison_uncertainty(mock_cross, se_choice="independent")
    assert se_indep == pytest.approx(0.0042)
    assert method_indep == "independent"

    # 3. Explicit upper bound
    se_upper, method_upper, lim_upper = resolve_comparison_uncertainty(mock_cross, se_choice="upper_bound")
    assert se_upper == pytest.approx(0.0059)
    assert method_upper == "upper_bound"
    assert "Universally conservative" in lim_upper
    assert "rho = -1.0" in lim_upper

    # 4. Same-cadence auto -> paired
    mock_same = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_3",
        trend_baseline=0.035,
        trend_alternative=0.0355,
        delta_trend=0.0005,
        paired_se=0.0008,
        covariance=0.0001,
        correlation=0.96,
        independent_se_diff=0.0035,
        se_baseline=0.0025,
        se_alternative=0.0025,
        se_upper_bound=0.0050,
        paired_ci_90_lower=0.0,
        paired_ci_90_upper=0.001,
        paired_ci_95_lower=-0.0005,
        paired_ci_95_upper=0.0015,
        method="Paired Moving Block Bootstrap",
    )
    se_same, method_same, lim_same = resolve_comparison_uncertainty(mock_same, se_choice="auto")
    assert se_same == pytest.approx(0.0008)
    assert method_same == "paired"
    assert "preserving empirical covariance" in lim_same


# =====================================================================
# 6. END-TO-END PIPELINE: NO REGRESSION IN SAME-CADENCE PMBB OR RSI
# =====================================================================

def test_same_cadence_pmbb_and_rsi_option_a_invariance():
    """
    Verifies that same-cadence PMBB and RSI Option A calculations remain
    100% invariant, maintaining strict compatibility with SDR-008.
    """
    # Create valid 4-alternative comparisons
    comparisons = {}
    alt_ids = ["REP_1", "REP_2", "REP_3", "REP_4"]
    for alt_id in alt_ids:
        is_cross = alt_id in ("REP_1", "REP_2")
        method = "Multi-scale Cadence MBB" if is_cross else "Paired Moving Block Bootstrap"
        p = PairedInferenceResult(
            baseline_id="REP_0",
            alternative_id=alt_id,
            trend_baseline=0.035,
            trend_alternative=0.036,
            delta_trend=0.001,
            paired_se=0.0012,
            covariance=0.00008,
            correlation=0.90,
            independent_se_diff=0.0035,
            se_baseline=0.0025,
            se_alternative=0.0025,
            se_upper_bound=0.0050,
            paired_ci_90_lower=-0.001,
            paired_ci_90_upper=0.003,
            paired_ci_95_lower=-0.002,
            paired_ci_95_upper=0.004,
            method=method,
        )
        res = classify_finding_stability(p, prot_threshold=DEFAULT_PROT_THRESHOLD)
        comparisons[alt_id] = res

        if is_cross:
            assert res.tost_result.se_method == "independent"
        else:
            assert res.tost_result.se_method == "paired"

        assert res.status == StabilityStatus.STABLE

    # Compute RSI Option A (SDR-008)
    rsi_result = compute_rsi(comparisons, prot_threshold=DEFAULT_PROT_THRESHOLD)

    # For Delta = 0.001, r = 0.001 / 0.010 = 0.10
    # Option A formula for STABLE: S_k = 1.0 - 0.40 * r = 1.0 - 0.04 = 0.96
    for score in rsi_result.scores_by_rep.values():
        assert score == pytest.approx(0.96, abs=1e-4)

    assert rsi_result.rsi_raw == pytest.approx(0.96, abs=1e-4)
    assert rsi_result.rsi_final == pytest.approx(0.96, abs=1e-4)
    assert rsi_result.coverage_ratio == pytest.approx(1.0, abs=1e-4)
    assert rsi_result.has_directional_reversal is False
