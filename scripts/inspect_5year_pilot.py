#!/usr/bin/env python3
import sqlite3
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

def inspect_5year():
    con = sqlite3.connect("data/oceanx_experiments.db")
    cur = con.cursor()
    exp_id = "exp_noaa_oisst_20210101_20251231"
    
    cur.execute("SELECT name, manifest_hash, duration_seconds FROM experiments WHERE experiment_id = ?", (exp_id,))
    exp_meta = cur.fetchone()
    print(f"EXPERIMENT: {exp_id}")
    print(f"  Name: {exp_meta[0]}")
    print(f"  Manifest Hash: {exp_meta[1]}")
    print(f"  Duration: {exp_meta[2]:.2f}s")
    
    cur.execute("SELECT rep_id, status, regional_trend, hac_se, seasonal_amplitude, seasonal_phase_rad, result_json FROM representations WHERE experiment_id = ? ORDER BY rep_id", (exp_id,))
    reps = cur.fetchall()
    print("\nREPRESENTATIONS:")
    for r in reps:
        res = json.loads(r[6])
        hac = res.get("hac_inference", {})
        print(f"  {r[0]}: Trend={r[2]:.6f} °C/yr, HAC_SE={r[3]:.6f}, p={hac.get('p_value_trend', 0.0):.6f}, R2={hac.get('r_squared', 0.0):.4f}, Amp={r[4]:.4f} °C, Phase={r[5]:.4f} rad, N={hac.get('n_observations')}")

    cur.execute("SELECT comparison_id, baseline_id, alternative_id, changed_dimension, delta_trend, paired_se, tost_p_value, stability_status, is_directional_reversal, details_json FROM comparisons WHERE experiment_id = ? ORDER BY comparison_id", (exp_id,))
    comps = cur.fetchall()
    print("\nCOMPARISONS:")
    for c in comps:
        details = json.loads(c[9])
        paired = details.get("paired_inference", {})
        tost = details.get("stability_classification", {})
        print(f"  {c[0]} ({c[3]}):")
        print(f"    Delta={c[4]:.8f} °C/yr, Paired_SE={c[5]:.8f}, TOST_p={c[6]:.6f}, Status={c[7]}, Reversal={bool(c[8])}")
        print(f"    Corr={paired.get('correlation')}, N_paired={paired.get('n_paired')}, Method={details.get('uncertainty_method_selected')}")

    from oceanx.api.services.orchestration_service import OrchestrationService
    orch = OrchestrationService()
    results = orch.get_experiment_results(exp_id, tenant_id="tenant_alpha")
    print("\nSTABILITY ANALYSIS:")
    print(f"  RSI: {results.rsi.rsi_final:.4f} (Qualitative: {results.rsi.qualitative_category})")
    print(f"  Raw RSI: {results.rsi.rsi_raw:.4f}, Coverage Ratio: {results.rsi.coverage_ratio:.2f}")
    print(f"  Scores by Rep: {results.rsi.scores_by_rep}")
    print(f"  Multidimensional Attribution: Dominant = {results.multidimensional_attribution.dominant_dimension}")
    print(f"  Weight Temporal: {results.multidimensional_attribution.weight_temporal:.4f}, Weight Spatial: {results.multidimensional_attribution.weight_spatial:.4f}")
    print(f"  Statement: {results.multidimensional_attribution.attribution_statement}")

if __name__ == "__main__":
    inspect_5year()
