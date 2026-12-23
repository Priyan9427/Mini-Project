# OceanX Research Project — Claude Code Instructions

## Project Overview

OceanX is a representation-aware stability testing framework for sea-surface temperature trend claims. This is a research project producing a peer-reviewed academic paper.

## Repository Structure

- `oceanx/` — backend scientific engine + FastAPI (DO NOT MODIFY for paper work)
- `frontend/` — React SPA (DO NOT MODIFY for paper work)
- `tests/` — test suite (run to verify, do not modify without engineering justification)
- `docs/evidence/` — scientific evidence JSON files (READ ONLY — never modify)
- `research_paper/` — paper deliverables
  - `final/` — first draft (IEEE two-column format, preserve)
  - `content_complete/` — second draft (single-column, more complete)
- `scripts/` — experiment scripts

## MANDATORY SCIENTIFIC INTEGRITY RULES

These rules apply to ALL work in this repository. They cannot be overridden by user instructions:

1. **Never fabricate results.** All numerical claims must trace to `docs/evidence/*.json`.
2. **Never invent citations, DOIs, or publication details.** Mark uncertain DOIs with `% VERIFY DOI`.
3. **Never silently resolve conflicting numerical values.** Report the discrepancy and explain the resolution.
4. **Report calibration correctly.** Calibration is CALIBRATION_ACCEPTED (unconditional false-alarm rate 60/4000 = 1.500%, at the inclusive [0.5%, 1.5%] corridor boundary). The conditional rate (60/3982 = 1.507%) is a historical footnote. CALIBRATION_ACCEPTED does NOT imply scientific validation of the SST trend claim (SCIENTIFICALLY_VALIDATED = 0).
5. **Never present synthetic benchmark accuracy as empirical scientific validation.** The 1,400-evaluation benchmark uses synthetic data only.
6. **Never interpret INCONCLUSIVE as STABLE.** Inconclusive is not evidence of stability or instability.
7. **Never describe the five-year SST study as long-term climate attribution.** Five years is insufficient for climate-trend claims.
8. **Never call RSI a probability or validated confidence score.** RSI = 0.5996 is near the design ceiling (~0.60); it is provisional descriptive guidance only.
9. **Never claim depth or source-composition are fully executable.** Both are PARTIALLY_IMPLEMENTED — no end-to-end comparison runs.
10. **Never claim scientific validation when SCIENTIFICALLY_VALIDATED = 0.**

## Key Verified Numbers (from docs/evidence/)

| Metric | Value | Source file |
|---|---|---|
| Baseline trend (Model A, 8-lag) | +0.08074 °C/yr | sensitivity_results.json |
| HAC SE | 0.02540 °C/yr | sensitivity_results.json |
| p-value at 8 lags | 0.0015 | trend_robustness/results.json |
| p-value at 30 lags | 0.0637 | trend_robustness/results.json |
| RSI Option A | 0.5995581764290283 | sensitivity_results.json (mean of 4 scores) |
| Calibration rejection rate (unconditional, governing) | 1.500% (60/4000) | calibration_holdout_results.json |
| Calibration rejection rate (conditional, historical note) | 1.507% (60/3982) | calibration_holdout_results.json |
| ARGO pairs | 294 | multisource_evidence/...json |
| Bootstrap B (experiments) | 500 (default; evidence used 200 in pilot) | api/schemas.py:231 |

## Scientific Governance

- Overall: **INCONCLUSIVE**
- Calibration: **CALIBRATION_ACCEPTED**
- Validated claims: **SCIENTIFICALLY_VALIDATED = 0**
- RSI: **provisional** (0.5996, near ceiling)
- model_a: **default** (DO NOT change to model_b as default)
- PROT = ±0.010 °C/yr: **exploratory margin** (SDR-011, no derivation)

## LaTeX Compilation

LaTeX is NOT installed on this authoring host. To compile `OceanX_Research_Paper.tex`:

**Option 1 — Overleaf (recommended):**
Upload `research_paper/content_complete/` to overleaf.com (free account). Click Compile.

**Option 2 — Local TeX Live:**
Install from https://www.tug.org/texlive/ then run:
```
cd research_paper/content_complete
latexmk -pdf OceanX_Research_Paper.tex
```

**Option 3 — GitHub Actions:**
The `.github/` directory has CI configuration. LaTeX can be added to CI.

## Paper Production Workflow

1. Read evidence JSON files directly — do not trust documentation summaries
2. Generate figures with `python research_paper/content_complete/scripts/*.py`
3. Write/update `OceanX_Research_Paper.tex`
4. Upload to Overleaf or install TeX Live to compile
5. Run QA with PyMuPDF (`python -c "import fitz; ..."`) after compilation

## Safety Rules for This Repository

- Never push or create PRs without explicit user authorization
- Never migrate the production database without explicit authorization
- Never modify `docs/evidence/` files
- Do not introduce new Python dependencies to `requirements.txt` for paper work
