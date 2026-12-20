# Figure Numbering Audit
**Source:** research_paper/content_complete/scripts/*.py vs LaTeX figure order
**Status:** VERIFIED_FROM_SOURCE_AND_EVIDENCE

## Finding

The figure scripts hardcode figure numbers in their title strings. These numbers DO NOT match the LaTeX-assigned figure numbers (which are determined by order of appearance in the .tex file).

## Script-assigned vs LaTeX-assigned numbers

| Script file | Hardcoded title in script | LaTeX caption number | Match? |
|---|---|---|---|
| fig1_architecture_flow.py | "Figure 1: OceanX System Architecture..." | Figure 1 | ✓ |
| fig2_sensitivity_forest.py | "Figure 2: Sensitivity Experiment Results..." | Figure 3 | **MISMATCH** |
| fig3_hac_bandwidth.py | "Figure 3: HAC Bandwidth Sensitivity..." | Figure 2 | **MISMATCH** |
| fig4_calibration.py | "Figure 4: Calibration Gate..." | Figure 5 | **MISMATCH** |
| fig5_benchmark.py | "Figure 5: Synthetic Benchmark..." | Figure 4 | **MISMATCH** |

The PDF page-by-page inspection confirmed:
- Page 5: Figure 1 (architecture) ✓
- Page 9: Figure 2 caption + "Figure 3" in graphic title — MISMATCH
- Page 10: Figure 3 caption + "Figure 2" in graphic title — MISMATCH
- Page 12: Figure 4 caption + "Figure 5" in graphic title — MISMATCH
- Page 13: Figure 5 caption + "Figure 4" in graphic title — MISMATCH

## LaTeX figure order (actual order in .tex)

1. Architecture flow (fig1_architecture_flow.png) → Figure 1
2. HAC bandwidth (fig3_hac_bandwidth.png) → Figure 2 — NOTE: script named "fig3" but appears second in LaTeX
3. Forest plot (fig2_sensitivity_forest.png) → Figure 3 — NOTE: script named "fig2" but appears third in LaTeX
4. Benchmark (fig5_benchmark.png) → Figure 4 — NOTE: script named "fig5" but appears fourth in LaTeX
5. Calibration (fig4_calibration.png) → Figure 5 — NOTE: script named "fig4" but appears fifth in LaTeX

## Required fix

**Option A (recommended): Remove internal figure number strings from scripts.**

The figure scripts should NOT include "Figure N:" in their suptitle/title strings. LaTeX manages numbering via `\caption{}`. Removing the hardcoded prefix resolves the conflict without reordering anything.

Exact lines to change:

**fig2_sensitivity_forest.py** (line 68):
```python
# CURRENT (wrong):
ax.set_title('Figure 2: Sensitivity Experiment Results\n'
# CORRECTED:
ax.set_title('Sensitivity Experiment Results\n'
```

**fig3_hac_bandwidth.py** (line 41):
```python
# CURRENT (wrong):
fig.suptitle('Figure 3: HAC Bandwidth Sensitivity of Baseline Trend Inference\n'
# CORRECTED:
fig.suptitle('HAC Bandwidth Sensitivity of Baseline Trend Inference\n'
```

**fig4_calibration.py** (line 36):
```python
# CURRENT (wrong):
ax.set_title('Figure 4: Calibration Gate — Seasonal Diagnostic Sieve Bootstrap\n'
# CORRECTED:
ax.set_title('Calibration Gate — Seasonal Diagnostic Sieve Bootstrap\n'
```

**fig5_benchmark.py** (line 74):
```python
# CURRENT (wrong):
fig.suptitle('Figure 5: Synthetic Benchmark Evaluation (N=1400 evaluations, B=200 MBB)\n'
# CORRECTED:
fig.suptitle('Synthetic Benchmark Evaluation (N=1400 evaluations, B=200 MBB)\n'
```

**Option B:** Reorder figures in the LaTeX .tex file to match the script numbering (HAC after forest plot). This requires restructuring the results section.

Option A is simpler and correct — LaTeX should own figure numbering.
