"""
Comprehensive Verification and Adversarial Quality Suite for Method B Production Enforcement.

Tests cover:
1. Monte Carlo scenario integrity and reproducible seed reconciliation.
2. TOST exact boundary classification and Wilson score interval calculations.
3. Confidence interval coverage consistency.
4. Independent-source rejection (cross-sensor, ARGO vs satellite, buoy vs satellite).
5. Missing-data compatibility and insufficient-overlap rejection (< 365 days).
6. Spatial coarsening rejection (REP_3, REP_4) and nonlinear transformation rejection.
7. Independent sensor measurement noise rejection.
8. Production runner applicability enforcement and diagnostic accounting.
9. Invariant fallback to Method A under Phase 2.1 Audit Rule 9.
10. Replay and provenance fidelity verification.
"""

import math
from typing import Any, Dict
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from oceanx.oceanx_engine.analysis.contracts import (
    PairedInferenceResult,
    StabilityClassificationResult,
    StabilityStatus,
)
from oceanx.oceanx_engine.analysis.method_b_contract import (
    MethodBApplicabilityClause,
    MethodBApplicabilityEvaluation,
    evaluate_method_b_applicability,
)
from oceanx.oceanx_engine.analysis.stability import (
    DEFAULT_PROT_THRESHOLD,
    classify_finding_stability,
    compute_tost_equivalence,
    resolve_comparison_uncertainty,
)
from oceanx.oceanx_engine.orchestration.contracts import (
    CapabilityStatus,
    ComparisonExecutionResult,
    EvidenceComposition,
    EvidenceConfiguration,
    EvidenceRepresentation,
)


# ============================================================================
# 1. MONTE CARLO INTEGRITY & STATISTICAL REPRODUCIBILITY TESTS
# ============================================================================

def test_wilson_interval_calculation_exact():
    """Verify Wilson score confidence interval calculation against analytical standard."""
    def calc_wilson(k: int, n: int, confidence: float = 0.95):
        z = stats.norm.ppf(1.0 - (1.0 - confidence) / 2.0)
        p = float(k) / float(n)
        denom = 1.0 + (z**2) / float(n)
        center = (p + (z**2) / (2.0 * float(n))) / denom
        margin = (z / denom) * math.sqrt((p * (1.0 - p) / float(n)) + ((z**2) / (4.0 * float(n)**2)))
        return center - margin, center + margin

    low, high = calc_wilson(472, 10000, 0.95)
    assert 0.043 < low < 0.044
    assert 0.051 < high < 0.052
    assert low <= 0.05 <= high  # Cleanly contains nominal 5% level


def test_tost_exact_boundary_classification():
    """Verify exact TOST behavior at positive and negative PROT boundaries."""
    prot = 0.010
    se = 0.00130

    # Exactly at +PROT: delta = +0.010
    tost_pos = compute_tost_equivalence(delta=+prot, se=se, prot_threshold=prot, alpha=0.05)
    # At exact boundary, upper statistic t2 = (0.010 - 0.010) / se = 0.0 -> p2 = 0.50 >= 0.05
    assert not tost_pos.is_equivalent
    assert tost_pos.tost_p_value >= 0.05

    # Exactly at -PROT: delta = -0.010
    tost_neg = compute_tost_equivalence(delta=-prot, se=se, prot_threshold=prot, alpha=0.05)
    # Lower statistic t1 = (-0.010 - (-0.010)) / se = 0.0 -> p1 = 0.50 >= 0.05
    assert not tost_neg.is_equivalent
    assert tost_neg.tost_p_value >= 0.05

    # Strictly inside boundary: delta = +0.004
    tost_int = compute_tost_equivalence(delta=0.004, se=se, prot_threshold=prot, alpha=0.05)
    assert tost_int.is_equivalent
    assert tost_int.tost_p_value < 0.05


def test_confidence_interval_coverage_consistency():
    """Verify empirical 90% confidence interval coverage matches nominal level."""
    # Under standard normal error e ~ N(0, se^2), interval is delta_hat +/- 1.644853 * se
    rng = np.random.default_rng(42)
    n_trials = 2000
    se = 0.00130
    true_delta = 0.005
    obs = true_delta + rng.normal(0, se, size=n_trials)
    z_90 = 1.6448536269514722
    ci_low = obs - z_90 * se
    ci_high = obs + z_90 * se
    covered = (ci_low <= true_delta) & (true_delta <= ci_high)
    empirical_coverage = float(np.mean(covered))
    assert 0.88 <= empirical_coverage <= 0.92  # Centered on 90%


# ============================================================================
# 2. METHOD B PRODUCTION APPLICABILITY CONTRACT REJECTION TESTS
# ============================================================================

def test_contract_rejects_cross_sensor_provenance():
    """Clause 1: Cross-sensor comparison (e.g. NOAA AVHRR vs Sentinel-3 SLSTR) must be rejected."""
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        source_provenance_baseline="NOAA_OISST:AVHRR:v02r01",
        source_provenance_alternative="COPERNICUS:SENTINEL_3_SLSTR:L3C",
        se_choice_requested="method_b",
    )
    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert eval_res.fallback_method == "independent"
    assert MethodBApplicabilityClause.CLAUSE_1_IDENTICAL_SOURCE_PROVENANCE.value in eval_res.clauses_failed


def test_contract_rejects_argo_versus_satellite():
    """Clause 1: In-situ Argo vs Satellite comparison must be rejected."""
    base_cfg = EvidenceConfiguration(
        representation=EvidenceRepresentation(
            temporal_resolution="daily",
            spatial_resolution=0.25,
            bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
            study_period={"start_date": "2021-01-01", "end_date": "2025-12-31"},
        ),
        composition=EvidenceComposition(
            source_dataset="NOAA Daily OISST",
            in_situ_argo=CapabilityStatus.UNSUPPORTED,
        ),
    )
    alt_cfg = EvidenceConfiguration(
        representation=EvidenceRepresentation(
            temporal_resolution="weekly",
            spatial_resolution=0.25,
            bounding_box={"lat_min": 5.0, "lat_max": 15.0, "lon_min": 80.0, "lon_max": 90.0},
            study_period={"start_date": "2021-01-01", "end_date": "2025-12-31"},
        ),
        composition=EvidenceComposition(
            source_dataset="Argo In-Situ Float Array",
            in_situ_argo=CapabilityStatus.SUPPORTED,
        ),
    )
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        base_evidence_cfg=base_cfg,
        alt_evidence_cfg=alt_cfg,
        se_choice_requested="method_b",
    )
    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert any("ARGO" in r or "Source provenance" in r for r in eval_res.rejection_reasons)


def test_contract_rejects_spatial_coarsening():
    """Clause 3: Spatial coarsening (REP_3 0.50° or REP_4 1.00°) must be rejected for Method B."""
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_3",
        changed_dimension="spatial_resolution",
        transformation_type="spatial_quadrangle_coarsening",
        se_choice_requested="method_b",
    )
    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert MethodBApplicabilityClause.CLAUSE_3_DETERMINISTIC_LINEAR_TEMPORAL_AGGREGATION.value in eval_res.clauses_failed


def test_contract_rejects_independent_sensor_noise():
    """Clause 4: Independent sensor measurement noise must be strictly rejected."""
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        has_independent_sensor_noise=True,
        se_choice_requested="method_b",
    )
    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert MethodBApplicabilityClause.CLAUSE_4_ZERO_INDEPENDENT_SENSOR_NOISE.value in eval_res.clauses_failed


def test_contract_rejects_insufficient_calendar_overlap():
    """Clause 5: Calendar overlap < 365 days must be rejected."""
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        calendar_overlap_days=180,  # 180 < 365
        min_required_overlap_days=365,
        se_choice_requested="method_b",
    )
    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert MethodBApplicabilityClause.CLAUSE_5_SUFFICIENT_CALENDAR_OVERLAP.value in eval_res.clauses_failed


def test_contract_rejects_incompatible_missing_data_rules():
    """Clause 6: Incompatible missing-data rules must be rejected."""
    eval_res = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_1",
        changed_dimension="temporal_resolution",
        has_incompatible_missing_data_rules=True,
        se_choice_requested="method_b",
    )
    assert not eval_res.is_permitted
    assert eval_res.selected_uncertainty_method == "independent"
    assert MethodBApplicabilityClause.CLAUSE_6_COMPATIBLE_MISSING_DATA_RULES.value in eval_res.clauses_failed


# ============================================================================
# 3. PRODUCTION ROUTING & AUDIT RULE 9 PRESERVATION TESTS
# ============================================================================

def test_production_auto_routing_preserves_method_a_under_rule_9():
    """
    Verifies that when all contract clauses are satisfied, se_choice='auto' still routes
    to Method A ('independent') under Phase 2.1 Audit Rule 9 until SDR-009 is ratified.
    """
    paired_result = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.080,
        trend_alternative=0.079,
        delta_trend=-0.001,
        paired_se=0.002,
        covariance=0.0037,
        correlation=0.9994,
        independent_se_diff=0.086,
        se_baseline=0.061,
        se_alternative=0.060,
        se_upper_bound=0.121,
        paired_ci_90_lower=-0.004,
        paired_ci_90_upper=+0.002,
        paired_ci_95_lower=-0.005,
        paired_ci_95_upper=+0.003,
        method="Multi-Scale Cadence MBB with Quantile-Synchronized Approximation",
    )

    stability_res = classify_finding_stability(
        paired_result=paired_result,
        se_choice="auto",
        changed_dimension="temporal_resolution",
        calendar_overlap_days=1826,
    )

    # In production 'auto', selected method MUST be 'independent' (Method A)
    assert stability_res.uncertainty_method_selected == "independent"
    assert stability_res.tost_result is not None
    assert stability_res.tost_result.se_method == "independent"
    assert stability_res.method_b_evaluation is not None
    assert stability_res.method_b_evaluation["is_permitted"] is True
    assert stability_res.method_b_evaluation["fallback_method"] == "independent"
    assert "Rule 9" in stability_res.method_b_evaluation["fallback_reason"]


def test_production_explicit_method_b_executes_when_permitted():
    """
    Verifies that when explicitly requested (se_choice='method_b') and contract is satisfied,
    Method B is executed and recorded in the stability classification result.
    """
    paired_result = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.080,
        trend_alternative=0.079,
        delta_trend=-0.001,
        paired_se=0.002,
        covariance=0.0037,
        correlation=0.9994,
        independent_se_diff=0.086,
        se_baseline=0.061,
        se_alternative=0.060,
        se_upper_bound=0.121,
        paired_ci_90_lower=-0.004,
        paired_ci_90_upper=+0.002,
        paired_ci_95_lower=-0.005,
        paired_ci_95_upper=+0.003,
        method="Multi-Scale Cadence MBB with Quantile-Synchronized Approximation",
    )

    stability_res = classify_finding_stability(
        paired_result=paired_result,
        se_choice="method_b",
        changed_dimension="temporal_resolution",
        calendar_overlap_days=1826,
    )

    assert stability_res.uncertainty_method_selected == "method_b"
    assert stability_res.tost_result is not None
    assert stability_res.tost_result.se == 0.002
    assert stability_res.method_b_evaluation is not None
    assert stability_res.method_b_evaluation["is_permitted"] is True
    assert stability_res.method_b_evaluation["selected_uncertainty_method"] == "method_b"


def test_production_explicit_method_b_falls_back_when_contract_violated():
    """
    Verifies that when se_choice='method_b' is requested but contract fails (e.g. spatial coarsening),
    the system automatically falls back to Method A and records the rejection reason.
    """
    paired_result = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_3",
        trend_baseline=0.080,
        trend_alternative=0.078,
        delta_trend=-0.002,
        paired_se=0.005,
        covariance=0.0030,
        correlation=0.985,
        independent_se_diff=0.085,
        se_baseline=0.061,
        se_alternative=0.059,
        se_upper_bound=0.120,
        paired_ci_90_lower=-0.008,
        paired_ci_90_upper=+0.004,
        paired_ci_95_lower=-0.010,
        paired_ci_95_upper=+0.006,
        method="Paired Moving Block Bootstrap (PMBB)",
    )

    stability_res = classify_finding_stability(
        paired_result=paired_result,
        se_choice="method_b",
        changed_dimension="spatial_resolution",  # Violates Clause 3!
        calendar_overlap_days=1826,
    )

    # Must fall back to independent standard error
    assert stability_res.uncertainty_method_selected == "independent"
    assert stability_res.tost_result is not None
    assert stability_res.tost_result.se == 0.085
    assert stability_res.method_b_evaluation is not None
    assert stability_res.method_b_evaluation["is_permitted"] is False
    assert stability_res.method_b_evaluation["fallback_method"] == "independent"
    assert any("Clause 3 Violated" in r for r in stability_res.method_b_evaluation["rejection_reasons"])


# ============================================================================
# 4. ORCHESTRATION & PROVENANCE REPLAY INTEGRITY TESTS
# ============================================================================

def test_comparison_result_persists_method_b_accounting():
    """
    Verifies that ComparisonExecutionResult correctly holds and serializes
    uncertainty_method_selected and method_b_evaluation.
    """
    comp_res = ComparisonExecutionResult(
        comparison_id="COMP_REP_0_vs_REP_1",
        baseline_id="REP_0",
        alternative_id="REP_1",
        changed_dimension="temporal_resolution",
        fixed_dimensions={"spatial_resolution": 0.25},
        status="SUCCESS",
        uncertainty_method_selected="independent",
        method_b_evaluation={
            "is_permitted": True,
            "selected_uncertainty_method": "independent",
            "fallback_method": "independent",
            "fallback_reason": "Rule 9 operational default",
            "clauses_passed": ["identical_source_provenance", "deterministic_linear_temporal_aggregation"],
            "clauses_failed": [],
        },
    )

    dumped = comp_res.model_dump()
    assert dumped["uncertainty_method_selected"] == "independent"
    assert dumped["method_b_evaluation"]["is_permitted"] is True
    assert dumped["method_b_evaluation"]["fallback_method"] == "independent"


def test_def032_uncertainty_metadata_consistency_across_se_choices():
    """
    DEF-032: `method_b_evaluation['selected_uncertainty_method']` must always match
    `StabilityClassificationResult.uncertainty_method_selected` without changing
    any actual SE calculation or Method A default routing.
    """
    cross_paired = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_1",
        trend_baseline=0.080,
        trend_alternative=0.079,
        delta_trend=-0.001,
        paired_se=0.002,
        covariance=0.0037,
        correlation=0.9994,
        independent_se_diff=0.086,
        se_baseline=0.061,
        se_alternative=0.060,
        se_upper_bound=0.121,
        paired_ci_90_lower=-0.004,
        paired_ci_90_upper=+0.002,
        paired_ci_95_lower=-0.005,
        paired_ci_95_upper=+0.003,
        method="Multi-Scale Cadence MBB with Quantile-Synchronized Approximation",
    )
    same_paired = PairedInferenceResult(
        baseline_id="REP_0",
        alternative_id="REP_3",
        trend_baseline=0.080,
        trend_alternative=0.0799,
        delta_trend=-0.0001,
        paired_se=0.0005,
        covariance=0.0030,
        correlation=0.999,
        independent_se_diff=0.085,
        se_baseline=0.061,
        se_alternative=0.059,
        se_upper_bound=0.120,
        paired_ci_90_lower=-0.001,
        paired_ci_90_upper=+0.0008,
        paired_ci_95_lower=-0.0012,
        paired_ci_95_upper=+0.0010,
        method="Paired Moving Block Bootstrap (PMBB)",
    )

    # 1. Same-cadence auto -> 'paired' in BOTH places (previously reported 'independent' in method_b_evaluation)
    res_same_auto = classify_finding_stability(
        paired_result=same_paired,
        se_choice="auto",
        changed_dimension="spatial_resolution",
        calendar_overlap_days=1826,
    )
    assert res_same_auto.uncertainty_method_selected == "paired"
    assert res_same_auto.tost_result.se == 0.0005
    assert res_same_auto.method_b_evaluation["is_permitted"] is False
    assert res_same_auto.method_b_evaluation["selected_uncertainty_method"] == "paired"

    # 2. Explicit 'paired' on cross-cadence REP_1 -> 'paired' in BOTH places
    res_cross_paired = classify_finding_stability(
        paired_result=cross_paired,
        se_choice="paired",
        changed_dimension="temporal_resolution",
        calendar_overlap_days=1826,
    )
    assert res_cross_paired.uncertainty_method_selected == "paired"
    assert res_cross_paired.tost_result.se == 0.002
    assert res_cross_paired.method_b_evaluation["is_permitted"] is True
    assert res_cross_paired.method_b_evaluation["selected_uncertainty_method"] == "paired"

    # 3. Explicit 'upper_bound' on both cross-cadence and spatial -> 'upper_bound' in BOTH places
    for pr, dim, exp_se in [(cross_paired, "temporal_resolution", 0.121), (same_paired, "spatial_resolution", 0.120)]:
        res_ub = classify_finding_stability(
            paired_result=pr,
            se_choice="upper_bound",
            changed_dimension=dim,
            calendar_overlap_days=1826,
        )
        assert res_ub.uncertainty_method_selected == "upper_bound"
        assert res_ub.tost_result.se == exp_se
        assert res_ub.method_b_evaluation["selected_uncertainty_method"] == "upper_bound"

    # 4. Standalone evaluate_method_b_applicability honors explicit paired/upper_bound requests
    standalone_ub = evaluate_method_b_applicability(
        base_rep_id="REP_0",
        alt_rep_id="REP_3",
        changed_dimension="spatial_resolution",
        se_choice_requested="upper_bound",
        calendar_overlap_days=1826,
    )
    assert standalone_ub.selected_uncertainty_method == "upper_bound"
