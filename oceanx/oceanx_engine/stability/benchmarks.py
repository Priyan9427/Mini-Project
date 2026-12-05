"""
OceanX Implementation 04 — Phase 7:
Controlled Synthetic Benchmark Evaluation Suite for Stability & Attribution Engines.

Evaluates known ground-truth scenarios cleanly without conflating synthetic
ground-truth evaluation with genuine NOAA OISST empirical findings:
- Stability classification accuracy
- Instability detection sensitivity
- False-stable rate
- False-instability rate
- Attribution precision & recall
- Multi-dimensional interaction detection rate
"""

from __future__ import annotations

from typing import Any, Dict, List
from pydantic import BaseModel, Field

from oceanx.oceanx_engine.analysis.stability import DEFAULT_PROT_THRESHOLD
from oceanx.oceanx_engine.stability.comparator import (
    ComparisonCategory,
    ConclusionFlipType,
    FindingComparisonEngine,
)
from oceanx.oceanx_engine.stability.normalizer import NormalizedFinding
from oceanx.oceanx_engine.stability.profile import build_multidimensional_stability_profile


class SyntheticScenarioResult(BaseModel):
    scenario_id: str
    description: str
    expected_status: str
    observed_status: str
    expected_associated_dims: List[str] = Field(default_factory=list)
    observed_associated_dims: List[str] = Field(default_factory=list)
    expected_interaction: bool = False
    observed_interaction: bool = False
    expected_flips: List[str] = Field(default_factory=list)
    observed_flips: List[str] = Field(default_factory=list)
    passed: bool


class StabilityBenchmarkEvaluation(BaseModel):
    benchmark_type: str = "controlled_synthetic_ground_truth"
    n_scenarios: int
    stability_classification_accuracy: float
    instability_detection_sensitivity: float
    false_stable_rate: float
    false_instability_rate: float
    attribution_precision: float
    attribution_recall: float
    interaction_detection_rate: float
    scenarios: List[SyntheticScenarioResult] = Field(default_factory=list)


def _synth_finding(
    rep_id: str,
    role: str,
    eff: float,
    se: float,
    p_val: float,
    sig: bool,
    cfg: Dict[str, Any],
    n: int = 730,
) -> NormalizedFinding:
    half = 1.96 * se
    return NormalizedFinding(
        finding_id=f"f_{rep_id}",
        config_id=f"cfg_{rep_id}",
        rep_id=rep_id,
        role=role,  # type: ignore[arg-type]
        research_question="Does SST trend remain stable across representations?",
        variables=["sst"],
        effect_estimate=eff,
        direction="warming" if eff > 1e-6 else ("cooling" if eff < -1e-6 else "neutral"),
        confidence_interval_95=(eff - half, eff + half),
        p_value=p_val,
        statistical_significance=sig,
        uncertainty_se=se,
        sample_size=n,
        evidence_configuration=cfg,
        is_valid=True,
    )


def evaluate_stability_detection_benchmarks(
    *,
    prot_threshold: float = DEFAULT_PROT_THRESHOLD,
) -> StabilityBenchmarkEvaluation:
    """Execute 6 controlled synthetic scenarios with known ground-truth stability and attribution."""
    comp_eng = FindingComparisonEngine(prot_threshold=prot_threshold)
    base_cfg = {
        "spatial_resolution_deg": 0.25,
        "temporal_aggregation": "daily",
        "sampling_density": 1.0,
        "depth_scope": "satellite_surface",
        "included_sources": ["noaa_oisst"],
    }

    scenarios_out: List[SyntheticScenarioResult] = []

    # 1. Known STABLE
    b1 = _synth_finding("REP_0", "baseline", 0.040, 0.002, 1e-6, True, base_cfg)
    a1 = _synth_finding("REP_S1", "alternative", 0.041, 0.002, 1e-6, True, {**base_cfg, "spatial_resolution_deg": 0.50})
    c1 = comp_eng.compare(b1, a1, paired_se_override=0.002)
    p1 = build_multidimensional_stability_profile(baseline=b1, alternatives_by_rep={"REP_S1": a1}, comparisons=[c1])
    scenarios_out.append(
        SyntheticScenarioResult(
            scenario_id="S1_KNOWN_STABLE",
            description="Negligible 0.001 shift with tight paired SE -> expected STABLE",
            expected_status="STABLE",
            observed_status=p1.overall_finding_status,
            expected_associated_dims=[],
            observed_associated_dims=p1.attribution.primary_associated_dimensions,
            passed=(p1.overall_finding_status == "STABLE" and not p1.attribution.primary_associated_dimensions),
        )
    )

    # 2. Known WEAKENING / ATTENUATION under temporal coarsening
    b2 = _synth_finding("REP_0", "baseline", 0.080, 0.004, 1e-6, True, base_cfg)
    a2 = _synth_finding("REP_T1", "alternative", 0.030, 0.005, 1e-5, True, {**base_cfg, "temporal_aggregation": "monthly"}, n=60)
    c2 = comp_eng.compare(b2, a2, paired_se_override=0.006)
    p2 = build_multidimensional_stability_profile(baseline=b2, alternatives_by_rep={"REP_T1": a2}, comparisons=[c2])
    scenarios_out.append(
        SyntheticScenarioResult(
            scenario_id="S2_EFFECT_ATTENUATION",
            description="Baseline +0.080 attenuated to +0.030 under monthly aggregation",
            expected_status="UNSTABLE",
            observed_status=p2.overall_finding_status,
            expected_associated_dims=["temporal_scale"],
            observed_associated_dims=p2.attribution.primary_associated_dimensions,
            expected_flips=[ConclusionFlipType.EFFECT_ATTENUATION.value],
            observed_flips=[f.value for f in c2.conclusion_flips],
            passed=(
                p2.overall_finding_status == "UNSTABLE"
                and c2.conclusion_category == ComparisonCategory.WEAKENED
                and "temporal_scale" in p2.attribution.primary_associated_dimensions
            ),
        )
    )

    # 3. Known SIGNIFICANCE LOSS + DISAPPEARANCE under sampling sparsity
    b3 = _synth_finding("REP_0", "baseline", 0.050, 0.005, 1e-6, True, base_cfg)
    a3 = _synth_finding("REP_M1", "alternative", 0.001, 0.008, 0.90, False, {**base_cfg, "sampling_density": 0.25}, n=180)
    c3 = comp_eng.compare(b3, a3, paired_se_override=0.008)
    p3 = build_multidimensional_stability_profile(baseline=b3, alternatives_by_rep={"REP_M1": a3}, comparisons=[c3])
    scenarios_out.append(
        SyntheticScenarioResult(
            scenario_id="S3_FINDING_DISAPPEARANCE",
            description="Significant trend +0.050 collapses to insignificant +0.001 under 25% sampling",
            expected_status="UNSTABLE",
            observed_status=p3.overall_finding_status,
            expected_associated_dims=["sampling_density"],
            observed_associated_dims=p3.attribution.primary_associated_dimensions,
            expected_flips=[ConclusionFlipType.SIGNIFICANCE_LOSS.value, ConclusionFlipType.FINDING_DISAPPEARANCE.value],
            observed_flips=[f.value for f in c3.conclusion_flips],
            passed=(
                p3.overall_finding_status == "UNSTABLE"
                and c3.conclusion_category == ComparisonCategory.DISAPPEARED
                and "sampling_density" in p3.attribution.primary_associated_dimensions
            ),
        )
    )

    # 4. Known DIRECTIONAL REVERSAL
    b4 = _synth_finding("REP_0", "baseline", 0.060, 0.004, 1e-6, True, base_cfg)
    a4 = _synth_finding("REP_R1", "alternative", -0.050, 0.005, 1e-6, True, {**base_cfg, "spatial_resolution_deg": 1.00})
    c4 = comp_eng.compare(b4, a4, paired_se_override=0.006)
    p4 = build_multidimensional_stability_profile(baseline=b4, alternatives_by_rep={"REP_R1": a4}, comparisons=[c4])
    scenarios_out.append(
        SyntheticScenarioResult(
            scenario_id="S4_DIRECTIONAL_REVERSAL",
            description="Warming +0.060 flips to cooling -0.050 at 1.00° coarsening",
            expected_status="DIRECTIONAL_REVERSAL",
            observed_status=p4.overall_finding_status,
            expected_associated_dims=["spatial_scale"],
            observed_associated_dims=p4.attribution.primary_associated_dimensions,
            expected_flips=[ConclusionFlipType.DIRECTION_REVERSAL.value],
            observed_flips=[f.value for f in c4.conclusion_flips],
            passed=(
                p4.overall_finding_status == "DIRECTIONAL_REVERSAL"
                and "spatial_scale" in p4.attribution.primary_associated_dimensions
            ),
        )
    )

    # 5. Known INCONCLUSIVE (must NOT be coerced)
    b5 = _synth_finding("REP_0", "baseline", 0.030, 0.015, 0.045, True, base_cfg)
    a5 = _synth_finding("REP_I1", "alternative", 0.025, 0.018, 0.16, False, {**base_cfg, "temporal_aggregation": "weekly"})
    c5 = comp_eng.compare(b5, a5, paired_se_override=0.022)
    p5 = build_multidimensional_stability_profile(baseline=b5, alternatives_by_rep={"REP_I1": a5}, comparisons=[c5])
    scenarios_out.append(
        SyntheticScenarioResult(
            scenario_id="S5_INCONCLUSIVE",
            description="Wide SE=0.022 > PROT -> expected INCONCLUSIVE (zero coercion)",
            expected_status="INCONCLUSIVE",
            observed_status=p5.overall_finding_status,
            expected_associated_dims=[],
            observed_associated_dims=p5.attribution.primary_associated_dimensions,
            passed=(p5.overall_finding_status == "INCONCLUSIVE" and c5.conclusion_category == ComparisonCategory.INCONCLUSIVE),
        )
    )

    # 6. Known 2D MULTI-DIMENSIONAL INTERACTION (1D marginals STABLE; joint 2D shifts beyond PROT)
    b6 = _synth_finding("REP_0", "baseline", 0.050, 0.002, 1e-6, True, base_cfg)
    a6_sp = _synth_finding("REP_S", "alternative", 0.052, 0.002, 1e-6, True, {**base_cfg, "spatial_resolution_deg": 0.50})
    a6_tm = _synth_finding("REP_T", "alternative", 0.051, 0.002, 1e-6, True, {**base_cfg, "temporal_aggregation": "monthly"}, n=60)
    a6_2d = _synth_finding(
        "REP_ST",
        "alternative",
        0.020,
        0.003,
        1e-5,
        True,
        {**base_cfg, "spatial_resolution_deg": 0.50, "temporal_aggregation": "monthly"},
        n=60,
    )
    c6_sp = comp_eng.compare(b6, a6_sp, paired_se_override=0.002)
    c6_tm = comp_eng.compare(b6, a6_tm, paired_se_override=0.002)
    c6_2d = comp_eng.compare(b6, a6_2d, paired_se_override=0.004)
    p6 = build_multidimensional_stability_profile(
        baseline=b6,
        alternatives_by_rep={"REP_S": a6_sp, "REP_T": a6_tm, "REP_ST": a6_2d},
        comparisons=[c6_sp, c6_tm, c6_2d],
    )
    scenarios_out.append(
        SyntheticScenarioResult(
            scenario_id="S6_INTERACTION_2D",
            description="1D spatial & monthly marginals STABLE; combined 2D drops +0.050 -> +0.020",
            expected_status="UNSTABLE",
            observed_status=p6.overall_finding_status,
            expected_associated_dims=["spatial_scale", "temporal_scale"],
            observed_associated_dims=p6.attribution.primary_associated_dimensions,
            expected_interaction=True,
            observed_interaction=p6.interaction_detected,
            passed=(
                p6.overall_finding_status == "UNSTABLE"
                and p6.interaction_detected is True
                and p6.attribution.attribution_mode == "interaction_dominated"
            ),
        )
    )

    n = len(scenarios_out)
    acc = sum(1 for s in scenarios_out if s.expected_status == s.observed_status) / float(n)

    # Instability detection metrics (positive = expected in {UNSTABLE, DIRECTIONAL_REVERSAL})
    instab_pos = {"UNSTABLE", "DIRECTIONAL_REVERSAL"}
    tp = sum(1 for s in scenarios_out if s.expected_status in instab_pos and s.observed_status in instab_pos)
    fn = sum(1 for s in scenarios_out if s.expected_status in instab_pos and s.observed_status not in instab_pos)
    sensitivity = tp / float(tp + fn) if (tp + fn) > 0 else 0.0

    non_stable = [s for s in scenarios_out if s.expected_status != "STABLE"]
    false_stable = sum(1 for s in non_stable if s.observed_status == "STABLE") / float(len(non_stable))

    non_instab = [s for s in scenarios_out if s.expected_status not in instab_pos]
    false_instab = sum(1 for s in non_instab if s.observed_status in instab_pos) / float(len(non_instab))

    # Attribution precision & recall across all scenarios expecting attribution
    att_tp = 0
    att_fp = 0
    att_fn = 0
    for s in scenarios_out:
        exp_set = set(s.expected_associated_dims)
        obs_set = set(s.observed_associated_dims)
        att_tp += len(exp_set & obs_set)
        att_fp += len(obs_set - exp_set)
        att_fn += len(exp_set - obs_set)
    att_prec = att_tp / float(att_tp + att_fp) if (att_tp + att_fp) > 0 else 0.0
    att_rec = att_tp / float(att_tp + att_fn) if (att_tp + att_fn) > 0 else 0.0

    inter_cases = [s for s in scenarios_out if s.expected_interaction]
    inter_rate = sum(1 for s in inter_cases if s.observed_interaction) / float(len(inter_cases)) if inter_cases else 0.0

    return StabilityBenchmarkEvaluation(
        n_scenarios=n,
        stability_classification_accuracy=acc,
        instability_detection_sensitivity=sensitivity,
        false_stable_rate=false_stable,
        false_instability_rate=false_instab,
        attribution_precision=att_prec,
        attribution_recall=att_rec,
        interaction_detection_rate=inter_rate,
        scenarios=scenarios_out,
    )
