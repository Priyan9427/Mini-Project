# OceanX Reproducibility Commands

**Repository:** `C:\Users\admin\Desktop\Mini-Project-reconciliation`
**Branch:** `reconcile/local-improvements`
**HEAD:** `57e3713`

---

## 1. Environment setup

```bash
# Activate project virtual environment
source .venv/Scripts/activate   # Windows Git Bash
# or
.venv\Scripts\activate.bat      # Windows CMD

# Verify key packages
python -c "import numpy, scipy, pandas, matplotlib, fitz; print('OK')"
```

## 2. Generate figures from evidence data

```bash
cd C:/Users/admin/Desktop/Mini-Project-reconciliation
export PATH="$PATH:/c/Users/admin/AppData/Local/Programs/MiKTeX/miktex/bin/x64"

python research_paper/content_complete/scripts/fig1_architecture_flow.py
python research_paper/content_complete/scripts/fig2_sensitivity_forest.py
python research_paper/content_complete/scripts/fig3_hac_bandwidth.py
python research_paper/content_complete/scripts/fig4_calibration.py
python research_paper/content_complete/scripts/fig5_benchmark.py
```

Figures output to: `research_paper/content_complete/figures/`

## 3. Compile LaTeX paper

```bash
export PATH="$PATH:/c/Users/admin/AppData/Local/Programs/MiKTeX/miktex/bin/x64"
cd research_paper/content_complete
latexmk -lualatex -interaction=nonstopmode OceanX_Research_Paper.tex
```

Output: `research_paper/content_complete/OceanX_Research_Paper.pdf` (19 pages)

## 4. Verify PDF with PyMuPDF

```bash
python -c "
import pymupdf, os, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
doc = pymupdf.open('research_paper/content_complete/OceanX_Research_Paper.pdf')
print(f'Pages: {len(doc)}, size: {os.path.getsize(\"research_paper/content_complete/OceanX_Research_Paper.pdf\"):,} bytes')
for i, page in enumerate(doc):
    words = page.get_text().split()
    imgs = page.get_images()
    print(f'  P{i+1:02d}: {len(words)} words, {len(imgs)} figure(s)')
doc.close()
"
```

## 5. Verify evidence checksums

```bash
cd C:/Users/admin/Desktop/Mini-Project-reconciliation
sha256sum --check research_paper/retrieval_package/12_integrity/evidence_checksums.sha256
```

## 6. Run test suite

```bash
cd C:/Users/admin/Desktop/Mini-Project-reconciliation
python -m pytest tests/ -v --tb=short 2>&1 | tail -30
```

## 7. Key evidence files for manual verification

| Claim | Evidence file | Key field |
|---|---|---|
| Baseline trend +0.0807°C/yr | `docs/evidence/sensitivity_results.json` | `baseline_trend` |
| HAC SE 0.02540 | `docs/evidence/sensitivity_results.json` | `baseline_hac_se` |
| p-value at 8 lags = 0.0015 | `docs/evidence/trend_robustness/results.json` | bandwidth 8 |
| p-value at 30 lags = 0.0637 | `docs/evidence/trend_robustness/results.json` | bandwidth 30 |
| RSI = 0.5996 | `docs/evidence/sensitivity_results.json` | `rsi_option_a` |
| Calibration 1.507% | `docs/evidence/calibration_holdout_results.json` | `type_i_error_rate` |
| ARGO 294 pairs | `docs/evidence/multisource_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json` | `n_pairs` |
| Benchmark TP/TN/FP/FN | `docs/evidence/benchmark_results.json` | confusion matrix fields |

## 8. OISST raw data location

1,826 daily NetCDF files are present in: `data/cache/`
No external download required for reproduction.
