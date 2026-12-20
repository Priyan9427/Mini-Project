---
name: oceanx-evidence-audit
description: Audits OceanX experiment evidence. Reads JSON files in docs/evidence/, extracts verified numbers, computes statistics, and produces a traceability table. Use before writing any section of the research paper.
---

# OceanX Evidence Audit Skill

## Trigger conditions
Use this skill when:
- Starting a new paper writing session
- Verifying a specific numerical claim
- Investigating a discrepancy between documentation and evidence files
- Preparing the EVIDENCE_TRACEABILITY.md document

## Workflow

### 1. Read primary evidence files
```
docs/evidence/sensitivity_results.json        → 22 experiments, baseline trend, RSI scores
docs/evidence/benchmark_results.json          → 1400 synthetic evaluations
docs/evidence/calibration_holdout_results.json → calibration gate status
docs/evidence/trend_robustness/results.json   → HAC bandwidth p-values (8/30/60/90 lags)
docs/evidence/multisource_evidence/*.json     → ARGO matchup statistics
docs/evidence/margin_sensitivity/results.json → PROT sensitivity (0.001–0.150)
```

### 2. Extract and compute
- Read each file with Read tool
- Extract specific key-value pairs
- Compute: RSI mean (arithmetic mean of 4 scores), Wilson CI for calibration
- Build confusion matrix from benchmark raw data
- Map 22 experiments to their representation dimensions

### 3. Cross-check against source code
- `oceanx/oceanx_engine/analysis/hac.py` → verify bandwidth formula produces m=8 at N=1826
- `oceanx/oceanx_engine/analysis/bootstrap.py` → verify default B
- `oceanx/oceanx_engine/api/schemas.py` → verify API default B
- `oceanx/oceanx_engine/analysis/rsi.py` → verify RSI score function

### 4. Required outputs
Return a structured table:
| Claim | Value | Source file | JSON key | Independently computed? |

## Failure conditions
- If a JSON file is missing: report as "(FILE NOT FOUND)"
- If a JSON key is absent: report as "(KEY NOT IN FILE)"
- If computed value disagrees with reported value: flag as "DISCREPANCY: reported X, computed Y"

## Scientific integrity
Never fill in missing values by assumption. Never compute a value "that should be there."
