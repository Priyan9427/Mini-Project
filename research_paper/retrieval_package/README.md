# OceanX Research Retrieval Package
**Created:** 2026-12-19
**Branch:** reconcile/local-improvements
**Repository:** C:\Users\admin\Desktop\Mini-Project-reconciliation
**Primary evidence root:** docs/evidence/

This package contains retrieved, independently verified scientific evidence for the OceanX research paper. No files from docs/evidence/ were modified. All numerical values were read from primary sources.

---

## Contents

### 04_empirical_results/
- `experiment_inventory.csv` — All 22 experiments with exact values from sensitivity_results.json
- `sensitivity_results.csv` — Same data sorted by dimension
- `baseline_results.json` — Model A and B trends, HAC bandwidth sensitivity table, residual autocorrelations
- `rsi_results.json` — RSI computation, design ceiling, STABLE count discrepancy, abstract error
- `empirical_results_report.md` — Full findings including **ABSTRACT ERROR** (2.0° coarsening missing)

### 05_synthetic_benchmark/
- `benchmark_results.json` — TP/TN/FP/FN, corrected false-stable denominator (3/655 not 3/652)
- `confusion_matrix.csv` — All metrics with correct formulas and verification status
- `benchmark_design.md` — 14 scenarios, 100 reps, B=200 MBB
- `benchmark_limitations.md` — Synthetic vs real SST, joint attribution failure, boundary instability

### 06_calibration_governance/
- `calibration_results.json` — All 15 scenarios, MA(1) θ=+0.40 failure reproduced
- `calibration_report.md` — 60/3982=1.507%, Wilson [1.17%,1.93%], what fails and what doesn't
- `governance_state.md` — INCONCLUSIVE, CALIBRATION_NOT_ACCEPTED, SCIENTIFICALLY_VALIDATED=0

### 09_visualization/figure_data/
- `figure_numbering_audit.md` — Scripts 2/3 swapped, scripts 4/5 swapped vs LaTeX numbering; exact fix

---

## Critical Corrections Identified

### 1. Abstract — STABLE count description (MUST FIX)
The abstract says "3 experiments (spatial coarsening to 0.5° and 1.0°)".
The evidence shows EXP_S01 (0.5°), EXP_S02 (1.0°), AND EXP_S03 (2.0°) are all STABLE.
The count 3 is correct. The description must add "and 2.0°".

### 2. Benchmark false-stable formula (MUST FIX)
The correct denominator is FN/(TP+FN) = 3/655 = 0.458%.
The evidence already stores the correct value 0.004580.
If the paper wrote "3/652" that formula is wrong; the displayed 0.46% is approximately correct.

### 3. Figure numbering (MUST FIX)
Scripts hardcode figure numbers that disagree with LaTeX-assigned numbers.
Figures 2/3 and 4/5 are swapped. See figure_numbering_audit.md for exact lines to change.

### 4. Spatial CI precision (INFORMATIONAL)
EXP_S01, S02, S03 show delta values rounded to 0.000 at 3 decimal places in Table 4.
Actual values: EXP_S01 Δ=-3.4e-5, EXP_S02 Δ=+9.9e-6, EXP_S03 Δ=-6.9e-6.
The CIs are extremely narrow (sub-0.001 °C/yr) due to paired uncertainty method.
Report in scientific notation: e.g., Δ = -3.4 × 10⁻⁵ °C/yr, 90% CI [-1.2×10⁻⁴, +5.4×10⁻⁵].

---

## Verification Status Key

- `VERIFIED_FROM_SOURCE_AND_EVIDENCE` — read from docs/evidence/ JSON and independently checked
- `VERIFIED_FROM_SOURCE_ONLY` — read from source code only
- `REPORTED_BUT_NOT_REPRODUCED` — value from paper not independently computed
- `CORRECTION_NEEDED` — discrepancy confirmed between paper and evidence
- `VERIFIED_WITH_CAVEAT` — value confirmed but requires interpretive note
