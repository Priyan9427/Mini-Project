# Unresolved Questions

**Status at time of writing:** 3 of 4 investigation agents complete.
**Updated:** 2026-12-19

---

## Q1 — ARGO "25 pairs" reference [RESOLVED — MANUSCRIPT ERROR]

**Issue:** The independent reviewer flagged that the ARGO table's mean difference statistic is "labelled as being based on a sample of only 25 pairs" while the total pair count is 294.

**Investigation result:** CONFIRMED MANUSCRIPT ERROR. Line 710 of `OceanX_Research_Paper.tex` reads:
```
Mean $\Delta$ (ARGO $-$ OISST) & $-$0.00\,\degC\ (sample of 25 pairs) \\
```
The preceding line 709 reads:
```
Spatial tolerance & $\leq$25\,km to 0.25$^\circ$ cell centre \\
```
The "25" in "sample of 25 pairs" was confused with the 25 km spatial tolerance. All statistics in the evidence are computed over **n=294 pairs**. The "(sample of 25 pairs)" annotation is wrong.

**Required fix:** Change line 710 from `(sample of 25 pairs)` to `(n\,=\,294)`.

**Awaiting user approval.**

---

## Q2 — Earlier RSI value 0.5959143907173985 [PRIORITY: MEDIUM]

**Issue:** A prior audit reported RSI = 0.5959143907173985. Current evidence shows RSI = 0.5995581764290283.

**Investigation result:** The 0.5995 value is confirmed from current evidence in `docs/evidence/sensitivity_results.json`. The 0.5959 value is not traceable to any current evidence file.

**Hypothesis:** The 0.5959 value may come from an earlier experiment run before EXP_S02 results were updated, or from a different RSI option (Option B vs Option A).

**Resolution needed:** Check `docs/evidence/sensitivity_results.json` for multiple RSI options. The confirmed value is Option A = 0.5995581764290283.

---

## Q3 — Figure numbering conflict [PRIORITY: HIGH]

**Issue:** Figure scripts hardcode "Figure N" in titles. LaTeX assigns different numbers based on appearance order. Figures 2 and 3 are swapped; Figures 4 and 5 are swapped.

**Investigation result:** Confirmed by agent 3. The fix is to remove hardcoded "Figure N:" prefixes from script suptitle/title strings.

**Files to fix:**
- `research_paper/content_complete/scripts/fig2_sensitivity_forest.py`
- `research_paper/content_complete/scripts/fig3_hac_bandwidth.py`
- `research_paper/content_complete/scripts/fig4_calibration.py`
- `research_paper/content_complete/scripts/fig5_benchmark.py`

**Awaiting user approval** before modifying figure scripts.

---

## Q4 — Abstract STABLE count wording [PRIORITY: HIGH]

**Issue:** Abstract says "3 experiments (spatial coarsening to 0.5° and 1.0°)" — this names only 2 coarsening levels but claims 3 experiments.

**Investigation result:** Evidence confirms EXP_S01 (0.5°), EXP_S02 (1.0°), EXP_S03 (2.0°) all STABLE. The abstract omits 2.0°. The count "3" is correct but the parenthetical description is wrong.

**Required fix:** Change "(spatial coarsening to 0.5° and 1.0°)" to "(spatial coarsening to 0.5°, 1.0°, and 2.0°)".

**Awaiting user approval.**

---

## Q5 — RSI equation missing min() clamp in paper [PRIORITY: HIGH]

**Issue:** The source code implements `min(1.0, ratio)` to clamp the inconclusive score. The paper's equation omits this clamp, implying the score is unbounded.

**Investigation result:** Confirmed by agent 2 (stats engine). The code is correct; the paper equation is incomplete.

**Required fix:** Add the `min(1, ·)` clamp to the inconclusive score equation in the manuscript.

**Awaiting user approval.**

---

## Q6 — Benchmark false-stable rate formula in paper text [RESOLVED — MANUSCRIPT ERROR]

**Issue:** Evidence stores the correct value 3/655 = 0.00458. The reviewer says the paper shows "3/652" as the formula.

**Investigation result:** CONFIRMED MANUSCRIPT ERROR. Line 623 of `OceanX_Research_Paper.tex` reads:
```
False-stable rate & 0.46\% & $3/(652) \approx 0.5\%$ \\
```
The denominator should be TP+FN = 652+3 = 655. The displayed percentage 0.46% ≈ 3/655 = 0.458% is approximately correct but the formula is wrong.

**Required fix:** Change `$3/(652) \approx 0.5\%$` to `$3/(655) = 0.46\%$`.

**Awaiting user approval.**

---

## Q7 — Spatial CI precision in Table 4 [PRIORITY: MEDIUM]

**Issue:** EXP_S01–S03 delta values are on the order of 10⁻⁵ to 10⁻⁴ °C/yr. At 3 decimal places they all show "0.000", which is insufficient to demonstrate equivalence.

**Required fix:** Use scientific notation (e.g., 1.2×10⁻⁵) or more decimal places (e.g., 5) in Table 4 for the spatial experiments.

**Awaiting user approval.**
