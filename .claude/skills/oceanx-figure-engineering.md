---
name: oceanx-figure-engineering
description: Generates reproducible scientific figures from OceanX evidence files. Writes Python matplotlib scripts that read from docs/evidence/ JSON files. All figures use verified data.
---

# OceanX Figure Engineering Skill

## Trigger conditions
Use when:
- Generating or updating paper figures
- Adding a new figure to the manuscript
- Fixing a figure that rendered incorrectly

## Python environment
System Python with matplotlib 3.11.2, numpy 2.5.1 available.

Run figures from repository root:
```bash
cd /c/Users/admin/Desktop/Mini-Project-reconciliation
python research_paper/content_complete/scripts/SCRIPT_NAME.py
```

## Available figure scripts
| Script | Figure | Data source |
|---|---|---|
| `architecture_flow.py` | System pipeline diagram | (no data — layout only) |
| `sensitivity_forest.py` | 22 experiments forest plot | docs/evidence/sensitivity_results.json |
| `hac_bandwidth.py` | p-value vs. HAC bandwidth | docs/evidence/trend_robustness/results.json |
| `calibration.py` | Calibration gate result | docs/evidence/calibration_holdout_results.json |
| `benchmark.py` | Confusion matrix + metrics | docs/evidence/benchmark_results.json |

## Figure design standards
- **Color palette** (colorblind-safe): STABLE=`#2ecc71`, INCONCLUSIVE=`#95a5a6`, UNSTABLE=`#e74c3c`, UNSUPPORTED=`#e67e22`
- **Figure sizes**: 3.5" (single-column) or 7" (full-width)
- **Font**: DejaVu Sans, 10pt minimum
- **DPI**: 300 for PNG, vector for PDF
- **No gridlines** unless they help interpretation
- **Legends** inside the plot when possible (avoid external legends that get cropped)

## Data reading template
```python
import json, pathlib
REPO = pathlib.Path(__file__).resolve().parents[2]  # repository root
data = json.loads((REPO / "docs/evidence/sensitivity_results.json").read_text())
```

## Output files
Save to `research_paper/content_complete/figures/`:
- `fig1_architecture.png` and `fig1_architecture.pdf`
- `fig2_sensitivity.png` and `fig2_sensitivity.pdf`
- etc.

## Verification
After generating each figure:
1. Open the PNG and visually inspect
2. Confirm all labels are readable (font ≥ 10pt)
3. Confirm data values are correct (spot-check against JSON)
4. Confirm colorblind-safe palette is used
