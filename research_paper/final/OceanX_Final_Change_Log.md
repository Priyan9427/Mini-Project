# OceanX Final Change Log
*All files created for the IEEE research paper deliverable.*

## Created: 2026-12-19

| File | Description |
|------|-------------|
| `OceanX_Research_Evidence_Audit.md` | Verified numbers from all evidence JSON files; resolved discrepancies A–J including RSI derivation, benchmark confusion matrix, attribution accuracy scope, calibration details, HAC bandwidth, bootstrap B, margin sensitivity, OISST gap-filling, and ARGO statistics |
| `references.bib` | 20+ BibTeX entries covering NOAA OISST, TOST, Newey-West HAC, MBB, multiverse analysis, specification curves, Bay of Bengal SST, ARGO, reproducibility; DOIs verified where known |
| `OceanX_Claims_Register.md` | 30-entry register mapping every major paper claim to its evidence file, verification status, and caveat |
| `OceanX_Reproducibility_Instructions.md` | Step-by-step commands to reproduce all paper results: sensitivity experiments, benchmark, calibration, figures, PDF; includes software versions and checksums |
| `OceanX_Reviewer_Assessment.md` | Critical IEEE reviewer-style assessment: 10 sections covering novelty, statistical validity, reproducibility, dataset suitability, claims vs evidence, references, figures, limitations, and required revisions. Recommendation: Major Revision |
| `OceanX_IEEE_Paper.tex` | Complete IEEE two-column conference LaTeX manuscript: 10 sections, 6 tables, 5 figures, 17 cited references, all equations numbered, complete with IEEEtran formatting |
| `OceanX_IEEE_Paper.pdf` | Compiled 602 KB PDF via ReportLab fallback (pdflatex unavailable); mirrors LaTeX content with all tables, figures, equations, and references |
| `generate_pdf.py` | ReportLab Python script for PDF generation (fallback when pdflatex unavailable) |
| `figures/fig1_architecture.py` | Python matplotlib script for OceanX architecture flow diagram |
| `figures/fig1_architecture.png` | Architecture diagram (150 dpi PNG) |
| `figures/fig2_sensitivity_results.py` | Python matplotlib script for 22-experiment sensitivity results with 90% CIs |
| `figures/fig2_sensitivity_results.png` | Sensitivity results forest plot (150 dpi PNG) |
| `figures/fig3_hac_bandwidth.py` | Python matplotlib script for HAC bandwidth sensitivity (p-value and SE vs lags) |
| `figures/fig3_hac_bandwidth.png` | HAC bandwidth sensitivity (150 dpi PNG) |
| `figures/fig4_calibration.py` | Python matplotlib script for calibration gate results with acceptance corridor |
| `figures/fig4_calibration.png` | Calibration gate visualization (150 dpi PNG) |
| `figures/fig5_benchmark.py` | Python matplotlib script for synthetic benchmark confusion matrix and coverage |
| `figures/fig5_benchmark.png` | Benchmark results (150 dpi PNG) |

## Unchanged (not modified)

All source code, evidence files, database, and existing documentation were left unchanged. The LaTeX source and figures were created in `research_paper/final/` only.

## Production notes

- **LaTeX compilation:** `pdflatex` not found on this host. PDF generated via ReportLab fallback. LaTeX source (`OceanX_IEEE_Paper.tex`) is the authoritative manuscript and can be compiled with standard TeX distributions (TeX Live, MiKTeX).
- **Author block:** Placeholder `[Author names withheld for review]` — replace before submission.
- **Conference target:** Not specified. Layout uses generic `\documentclass[conference]{IEEEtran}`. Adjust `\author{}` and add `\thanks{}` affiliations when target is known.
- **Bibliography style:** `IEEEtran` — standard for IEEE conference papers.
