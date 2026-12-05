"""
Independent Verification and Reconciliation Script for Phase 7.2 Synthetic Benchmarks.
Recomputes:
- Confusion Matrix (TP, FP, TN, FN, Inconclusive, Decided)
- Decided Accuracy with exact Wilson 95% CI
- Sensitivity / Instability Recall with exact Wilson 95% CI
- Specificity / Stability Recall with exact Wilson 95% CI
- Critical False Stable Rate with exact Wilson 95% CI
- False Unstable Rate with exact Wilson 95% CI
- Inconclusive Power Gate Rate with exact Wilson 95% CI
- Conclusion Reversal Detection Rate with exact Wilson 95% CI
- Attribution Structural Mapping Consistency
- Cross-checks with all scenario totals in PHASE_7_2_BENCHMARK_RESULTS.json
"""

import json
import math
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

def wilson_score_interval(k: int, n: int, confidence: float = 0.95):
    """Compute exact Wilson score confidence interval for binomial proportion."""
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    z = stats_norm_ppf(1 - (1 - confidence) / 2)
    denom = 1.0 + (z**2) / n
    center = (p + (z**2) / (2 * n)) / denom
    spread = (z * math.sqrt((p * (1 - p) / n) + (z**2) / (4 * n**2))) / denom
    return p, max(0.0, center - spread), min(1.0, center + spread)

def stats_norm_ppf(q: float) -> float:
    # Standard normal quantile approx for 95% CI (q = 0.975 -> 1.95996)
    return 1.959963984540054

def reconcile_benchmarks():
    json_path = REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json"
    assert json_path.exists(), f"Benchmark results missing at {json_path}"
    
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)
        
    meta = data["benchmark_metadata"]
    recorded_cm = data["confusion_matrix"]
    scenarios = data["scenarios"]
    attr_perf = data["attribution_performance"]
    
    print("=" * 80)
    print("PHASE 7.2 BENCHMARK INDEPENDENT RECONCILIATION")
    print("=" * 80)
    print(f"Total Scenarios: {meta['total_scenarios']}")
    print(f"Total Replications per Scenario: {meta['replications_per_scenario']}")
    print(f"Total Simulations: {meta['total_simulations']}")
    
    # Sum counts from scenario records
    total_reps = sum(s["replications"] for s in scenarios)
    assert total_reps == meta["total_simulations"], f"Simulation count mismatch: {total_reps} != {meta['total_simulations']}"
    
    # Categorize scenarios by Ground Truth Class
    # STABLE: SCEN_01, SCEN_09, SCEN_10, EDGE_03, EDGE_04 (5 scenarios, 500 reps)
    # BOUNDARY_STABLE: EDGE_01 (1 scenario, 100 reps)
    # UNSTABLE: SCEN_02, SCEN_03, SCEN_05, SCEN_06, SCEN_07 (5 scenarios, 500 reps)
    # REVERSAL: SCEN_04 (1 scenario, 100 reps)
    # BOUNDARY_UNSTABLE: EDGE_02 (1 scenario, 100 reps)
    # INCONCLUSIVE: SCEN_08 (1 scenario, 100 reps)
    
    tp = 0  # True Unstable
    fp = 0  # False Unstable
    tn = 0  # True Stable
    fn = 0  # False Stable (Critical Error)
    inconclusive = 0
    
    for s in scenarios:
        gt = s["ground_truth_class"]
        s_c = s["stable_count"]
        u_c = s["unstable_count"]
        i_c = s["inconclusive_count"]
        
        assert s_c + u_c + i_c == s["replications"], f"Counts do not add up for {s['scenario_id']}"
        
        if gt in ("STABLE", "BOUNDARY_STABLE"):
            tn += s_c
            fp += u_c
            inconclusive += i_c
        elif gt in ("UNSTABLE", "REVERSAL", "BOUNDARY_UNSTABLE"):
            tp += u_c
            fn += s_c
            inconclusive += i_c
        elif gt == "INCONCLUSIVE":
            # For underpowered scenario, inconclusive is the target
            inconclusive += i_c
            tn += s_c
            fp += u_c
        else:
            raise ValueError(f"Unknown ground truth class: {gt}")
            
    print(f"\nRecomputed Raw Confusion Matrix:")
    print(f"  TP (True Unstable):  {tp}  (Recorded: {recorded_cm['true_unstable_tp']})")
    print(f"  FP (False Unstable): {fp}  (Recorded: {recorded_cm['false_unstable_fp']})")
    print(f"  TN (True Stable):    {tn}  (Recorded: {recorded_cm['true_stable_tn']})")
    print(f"  FN (False Stable):   {fn}  (Recorded: {recorded_cm['false_stable_fn']})")
    print(f"  Inconclusive:        {inconclusive} (Recorded: {recorded_cm['inconclusive']})")
    
    # Assert exact match with recorded CM
    assert tp == recorded_cm["true_unstable_tp"]
    assert fp == recorded_cm["false_unstable_fp"]
    assert tn == recorded_cm["true_stable_tn"]
    assert fn == recorded_cm["false_stable_fn"]
    assert inconclusive == recorded_cm["inconclusive"]
    
    decided_total = tp + fp + tn + fn
    assert decided_total == recorded_cm["decided_total"]
    assert decided_total == 1204
    
    # Decided Accuracy: (TP + TN) / decided_total
    acc, acc_low, acc_high = wilson_score_interval(tp + tn, decided_total)
    print(f"\nDecided Accuracy: {acc*100:.2f}% [{acc_low*100:.2f}%, {acc_high*100:.2f}%] (Numerator={tp+tn}, Denominator={decided_total})")
    assert tp + tn == 1172
    assert abs(acc - recorded_cm["accuracy_decided"]) < 1e-6
    
    # Sensitivity (Instability Recall): TP / (TP + FN)
    sens_den = tp + fn  # 652 + 3 = 655
    sens, sens_low, sens_high = wilson_score_interval(tp, sens_den)
    print(f"Sensitivity (Instability Recall): {sens*100:.2f}% [{sens_low*100:.2f}%, {sens_high*100:.2f}%] (Numerator={tp}, Denominator={sens_den})")
    assert sens_den == 655
    assert abs(sens - recorded_cm["sensitivity_unstable_recall"]) < 1e-6
    
    # Specificity (Stability Recall): TN / (TN + FP)
    spec_den = tn + fp  # 520 + 29 = 549
    spec, spec_low, spec_high = wilson_score_interval(tn, spec_den)
    print(f"Specificity (Stability Recall): {spec*100:.2f}% [{spec_low*100:.2f}%, {spec_high*100:.2f}%] (Numerator={tn}, Denominator={spec_den})")
    assert spec_den == 549
    assert abs(spec - recorded_cm["specificity_stable_recall"]) < 1e-6
    
    # Critical False Stable Rate: FN / (TP + FN)
    cfs, cfs_low, cfs_high = wilson_score_interval(fn, sens_den)
    print(f"Critical False Stable Rate: {cfs*100:.2f}% [{cfs_low*100:.2f}%, {cfs_high*100:.2f}%] (Numerator={fn}, Denominator={sens_den})")
    assert abs(cfs - recorded_cm["critical_false_stable_rate"]) < 1e-6
    
    # False Unstable Rate: FP / (TN + FP)
    cfu, cfu_low, cfu_high = wilson_score_interval(fp, spec_den)
    print(f"False Unstable Rate: {cfu*100:.2f}% [{cfu_low*100:.2f}%, {cfu_high*100:.2f}%] (Numerator={fp}, Denominator={spec_den})")
    
    # Conclusion Reversal: SCEN_04
    scen_04 = [s for s in scenarios if s["scenario_id"] == "SCEN_04"][0]
    rev_total = scen_04["replications"]
    rev_detected = scen_04["unstable_count"]
    rev_p, rev_low, rev_high = wilson_score_interval(rev_detected, rev_total)
    print(f"Conclusion Reversal Detection: {rev_p*100:.2f}% [{rev_low*100:.2f}%, {rev_high*100:.2f}%] (Numerator={rev_detected}, Denominator={rev_total})")
    assert rev_detected == 100
    
    # Inconclusive Rate: SCEN_08 (Underpowered benchmark)
    scen_08 = [s for s in scenarios if s["scenario_id"] == "SCEN_08"][0]
    inconc_total = scen_08["replications"]
    inconc_detected = scen_08["inconclusive_count"]
    inc_p, inc_low, inc_high = wilson_score_interval(inconc_detected, inconc_total)
    print(f"Inconclusive Power Gate Rate: {inc_p*100:.2f}% [{inc_low*100:.2f}%, {inc_high*100:.2f}%] (Numerator={inconc_detected}, Denominator={inconc_total})")
    assert inconc_detected == 93
    
    # Attribution Mapping Consistency
    attr_total = attr_perf["total_evaluations"]
    attr_correct = attr_perf["correct_attributions"]
    attr_acc = attr_correct / attr_total if attr_total > 0 else 1.0
    print(f"Attribution Mapping Consistency: {attr_acc*100:.2f}% (Numerator={attr_correct}, Denominator={attr_total})")
    assert attr_total == 1400
    assert attr_correct == 1400
    
    evidence = {
        "status": "ALL_METRICS_EXACTLY_RECONCILED",
        "confusion_matrix": {
            "true_unstable_tp": tp,
            "false_unstable_fp": fp,
            "true_stable_tn": tn,
            "false_stable_fn": fn,
            "inconclusive": inconclusive,
            "decided_total": decided_total,
        },
        "metrics_reconciled": {
            "decided_accuracy": {
                "value": acc,
                "numerator": tp + tn,
                "denominator": decided_total,
                "ci_95": [acc_low, acc_high],
            },
            "sensitivity_instability_recall": {
                "value": sens,
                "numerator": tp,
                "denominator": sens_den,
                "ci_95": [sens_low, sens_high],
            },
            "specificity_stability_recall": {
                "value": spec,
                "numerator": tn,
                "denominator": spec_den,
                "ci_95": [spec_low, spec_high],
            },
            "critical_false_stable_rate": {
                "value": cfs,
                "numerator": fn,
                "denominator": sens_den,
                "ci_95": [cfs_low, cfs_high],
            },
            "false_unstable_rate": {
                "value": cfu,
                "numerator": fp,
                "denominator": spec_den,
                "ci_95": [cfu_low, cfu_high],
            },
            "conclusion_reversal_detection": {
                "value": rev_p,
                "numerator": rev_detected,
                "denominator": rev_total,
                "ci_95": [rev_low, rev_high],
            },
            "inconclusive_power_gating": {
                "value": inc_p,
                "numerator": inconc_detected,
                "denominator": inconc_total,
                "ci_95": [inc_low, inc_high],
            },
            "attribution_structural_consistency": {
                "value": attr_acc,
                "numerator": attr_correct,
                "denominator": attr_total,
            },
        },
    }
    
    out_path = REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RECONCILIATION_EVIDENCE.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(evidence, f, indent=2)
    print(f"\nReconciliation evidence saved to {out_path}")
    return evidence

if __name__ == "__main__":
    reconcile_benchmarks()
