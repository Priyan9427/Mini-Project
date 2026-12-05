"""
Audit script for OceanX V2 Phase 7 Scientific Remediation.
Investigates:
1. Synthetic benchmark confusion matrix and metrics in PHASE_7_2_BENCHMARK_RESULTS.json
2. Multisource evidence and data sources in PHASE_7_4_MULTISOURCE_RESULTS.json
3. Temporal window trend acceleration in PHASE_7_3_EXPERIMENT_RESULTS.json
4. Vertical depth values origin
5. Attribution and source dependence
"""

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

def audit_phase7_2():
    print("=" * 60)
    print("AUDIT 1: PHASE 7.2 SYNTHETIC BENCHMARK METRICS")
    print("=" * 60)
    p72_path = REPO_ROOT / "docs" / "remediation" / "PHASE_7_2_BENCHMARK_RESULTS.json"
    with open(p72_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    meta = data["benchmark_metadata"]
    cm = data["confusion_matrix"]
    attr = data["attribution_performance"]
    scenarios = data["scenarios"]
    
    print(f"Metadata total simulations: {meta['total_simulations']}")
    print(f"Metadata total scenarios: {meta['total_scenarios']}")
    print(f"Confusion Matrix recorded: {cm}")
    
    # Calculate directly from scenarios
    total_reps = sum(s["replications"] for s in scenarios)
    total_stable = sum(s["stable_count"] for s in scenarios)
    total_unstable = sum(s["unstable_count"] for s in scenarios)
    total_inconc = sum(s["inconclusive_count"] for s in scenarios)
    total_reversals = sum(s.get("reversal_count", 0) for s in scenarios)
    
    print(f"\nScenario Sums:")
    print(f"Total replications: {total_reps}")
    print(f"Total STABLE: {total_stable}")
    print(f"Total UNSTABLE: {total_unstable}")
    print(f"Total INCONCLUSIVE: {total_inconc}")
    print(f"Total classified: {total_stable + total_unstable + total_inconc}")
    
    # Check scenario breakdown by ground truth
    print("\nPer-Scenario Breakdown:")
    gt_classes = {}
    for s in scenarios:
        gt = s["ground_truth_class"]
        gt_classes.setdefault(gt, []).append(s)
        print(f"  {s['scenario_id']} ({gt}): N={s['replications']} | S={s['stable_count']}, U={s['unstable_count']}, I={s['inconclusive_count']}, Rev={s.get('reversal_count', 0)}")
    
    print("\nGround Truth Grouping:")
    for gt, sc_list in gt_classes.items():
        n = sum(s["replications"] for s in sc_list)
        s_c = sum(s["stable_count"] for s in sc_list)
        u_c = sum(s["unstable_count"] for s in sc_list)
        i_c = sum(s["inconclusive_count"] for s in sc_list)
        print(f"  GT={gt}: total={n}, S={s_c}, U={u_c}, I={i_c}")

    # Inspect TP, FP, TN, FN
    # What was considered positive/negative?
    # Usually: Positive = UNSTABLE, Negative = STABLE. Or vice-versa.
    # In cm:
    # true_unstable_tp = 652
    # false_unstable_fp = 29
    # true_stable_tn = 520
    # false_stable_fn = 3
    # inconclusive = 196
    # decided_total = 1204
    # Notice: 652 + 29 + 520 + 3 = 1204! And 1204 + 196 = 1400.
    # Where did 1,281 / 1,316 come from in Phase 7.5 report?
    # Let's find out!

def audit_phase7_3_temporal():
    print("\n" + "=" * 60)
    print("AUDIT 2: PHASE 7.3 TEMPORAL ACCELERATION CLAIM")
    print("=" * 60)
    p73_path = REPO_ROOT / "docs" / "remediation" / "PHASE_7_3_EXPERIMENT_RESULTS.json"
    with open(p73_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    exps = {e["experiment_id"]: e for e in data["experiments"]}
    for exp_id in ["EXP_W01", "EXP_W02", "EXP_W03"]:
        if exp_id in exps:
            e = exps[exp_id]
            print(f"  {exp_id}: {e['name']}")
            print(f"    trend_base={e['trend_baseline']:.5f}, trend_alt={e['trend_alternative']:.5f}, delta={e['delta_trend']:.5f}")
            print(f"    se_base={e['hac_se_baseline']:.5f}, se_alt={e['hac_se_alternative']:.5f}, se_delta={e['se_delta']:.5f}")
            print(f"    ci_90=[{e['ci_90_lower']:.5f}, {e['ci_90_upper']:.5f}], status={e['stability_status']}")

def audit_phase7_4_multisource():
    print("\n" + "=" * 60)
    print("AUDIT 3: PHASE 7.4 MULTISOURCE DATA ORIGIN")
    print("=" * 60)
    p74_path = REPO_ROOT / "docs" / "remediation" / "PHASE_7_4_MULTISOURCE_RESULTS.json"
    with open(p74_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    for c in data["candidate_datasets"]:
        print(f"Candidate {c['candidate_id']}: {c['name']}")
        print(f"  selection_disposition: {c['selection_disposition']}")
        print(f"  missing_data: {c['missing_data']}")
    
    for t in data["evaluation_results"]:
        print(f"  {t['test_id']} ({t['category']}): {t['name']}")
        print(f"    source_provenance: {t['source_provenance']}")
        print(f"    trend_alt: {t['trend_alternative']:.5f}, delta: {t['delta_trend']:.5f}")

if __name__ == "__main__":
    audit_phase7_2()
    audit_phase7_3_temporal()
    audit_phase7_4_multisource()
