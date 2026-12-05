# OceanX V2 — Submission Package

**Representation-Aware Stability Analysis of Multisource Ocean Evidence**
Software: OceanX `0.5.0` · MIT · repository HEAD `cb12426` · Package version `1.0.0` · 2026-12-02

This folder is a **self-contained submission and demonstration package**. It adds files; it does not modify, replace or delete any existing repository document, database or data artefact.

---

## Start here

| If you are… | Read |
|---|---|
| the **examiner** with 5 minutes | [`03_EXECUTIVE_SUMMARY.md`](03_EXECUTIVE_SUMMARY.md) |
| the **examiner** marking the report | [`01_FINAL_PROJECT_REPORT.md`](01_FINAL_PROJECT_REPORT.md) |
| **presenting** | [`02_FINAL_PRESENTATION.md`](02_FINAL_PRESENTATION.md) + [`06_DEMONSTRATION_SCRIPT.md`](06_DEMONSTRATION_SCRIPT.md) |
| **checking a claim** | [`08_CLAIMS_TO_EVIDENCE_MATRIX.md`](08_CLAIMS_TO_EVIDENCE_MATRIX.md) |
| **rebuilding** the system | [`07_REPRODUCIBILITY_GUIDE.md`](07_REPRODUCIBILITY_GUIDE.md) |
| **auditing** numbers | [`05_EXPERIMENTAL_RESULTS_APPENDIX.md`](05_EXPERIMENTAL_RESULTS_APPENDIX.md) |
| **reviewing** the design | [`04_SYSTEM_ARCHITECTURE.md`](04_SYSTEM_ARCHITECTURE.md) |
| **checking** status and errata | [`09_PROJECT_STATUS_SUMMARY.md`](09_PROJECT_STATUS_SUMMARY.md) |

---

## File map

| File | What it is | Size |
|---|---|---|
| `01_FINAL_PROJECT_REPORT.md` | 31-section academic report (title page, certificate/declaration placeholders, abstract, methodology, results, limitations, references, appendices) | 13 tables, 7 figures |
| `02_FINAL_PRESENTATION.md` | 21-slide deck source (title + 20 numbered, Marp-compatible) with speaker notes, question handling and a setup appendix | title + 20 slides |
| `03_EXECUTIVE_SUMMARY.md` | Two-page summary: question, evidence, findings, what is *not* claimed | 2 pages |
| `04_SYSTEM_ARCHITECTURE.md` | 13 Mermaid diagrams derived from code at HEAD, each with source traceability | 13 diagrams |
| `05_EXPERIMENTAL_RESULTS_APPENDIX.md` | Full results package: dataset inventory, coverage, power analysis, synthetic validation, negative-results register N1–N13 | 15 sections |
| `06_DEMONSTRATION_SCRIPT.md` | 12-step live demo: action, expected screen/result, API operation, evidence, recovery | 12 steps |
| `07_REPRODUCIBILITY_GUIDE.md` | Environment, dependencies, configuration, data, tests, benchmarks, run, reproduce | 13 sections |
| `08_CLAIMS_TO_EVIDENCE_MATRIX.md` | 50 claims × 6 statuses; **the governing gate for every other document** | 50 claims |
| `09_PROJECT_STATUS_SUMMARY.md` | Status, verification ledger, errata E-1…E-6, assumptions A-1…A-8, acceptance checklist | 10 sections |
| `figures/fig1_representation_delta.svg` | Representation deviation vs the `PROT` corridor | vector |
| `figures/fig2_window_trends.svg` | Regional trend by temporal window | vector |
| `figures/fig3_synthetic_gates.svg` | Synthetic metrics vs pre-declared gates | vector |
| `figures/architecture_high_level.svg` | Four-layer architecture | vector |

---

## The one rule that governs this package

> **No document may assert more than `08_CLAIMS_TO_EVIDENCE_MATRIX.md` permits.**

The statuses are strictly separated and **must not be conflated**:

`IMPLEMENTED` ≠ `TESTED` ≠ `EMPIRICALLY_DEMONSTRATED` ≠ `SCIENTIFICALLY_VALIDATED`

Current totals (counted by highest status): **0 scientifically validated**, **12 not supported**, **20 empirically demonstrated** (all conditional), **12 tested**, **6 implemented-only** — 50 claims in total.

---

## The result in five lines

- Baseline: **+0.080738 °C/yr** on 1,826 daily NOAA OISST files (HAC SE 0.025396, p = 0.001502).
- 0.50° and 1.00° coarsening: **`STABLE`** (Δβ −0.000034 / +0.000010).
- Weekly and monthly: **`INCONCLUSIVE`** — intervals 13× the margin; not a disagreement.
- **RSI 0.599558** ("Representation-Sensitive"); attribution **98.17% temporal / 1.83% spatial**.
- Synthetic: **97.34%** decided accuracy (1,172/1,204) and **83.71%** across all 1,400 runs.

---

## The result in one sentence

> OceanX is a working, auditable instrument for asking whether an oceanographic conclusion survives a change of representation — and on this record it shows that the **grid does not matter, the calendar does, and the data cannot yet decide the calendar question.**

---

## Before submitting (student actions)

1. Fill every `[INSERT]` placeholder in `01` §1–§3.
2. Verify the seven references; add the official NOAA OISST v2.1 citation.
3. Export the Mermaid figures (4–7) to images for the print copy.
4. Export the deck to PDF **and** PPTX; test on the venue laptop.
5. Run the demo once in an isolated environment and capture real screens.
6. Re-run the test suite and record the actual count with a date.

Full list: `09_PROJECT_STATUS_SUMMARY.md` §9.

---

## Exporting the deck

```powershell
npm i -g @marp-team/marp-cli
marp 02_FINAL_PRESENTATION.md --html --pdf oceanx_presentation.pdf
marp 02_FINAL_PRESENTATION.md --html --pptx oceanx_presentation.pptx
```

If figures do not embed in PPTX, paste the SVGs from `figures/` into the slides manually — they are plain vector files and insert cleanly.

---

## Safety notes

- Never point a demo or test at `data/oceanx_experiments.db`; use isolated `OCEANX_*` paths (see `07` §5).
- Never print, screenshot or commit an API key.
- Never modify, vacuum, migrate or reset the production database.
- The live replay step will very likely report `NOT_RUN`. That is the correct, documented outcome.
