# 03 — EXECUTIVE SUMMARY

**OceanX V2 — Representation-Aware Stability Analysis of Multisource Ocean Evidence**

**Document ID:** `SUB-03-EXECUTIVE`
**Version:** 1.0.0
**Date:** 2026-12-02
**Audience:** evaluation panel, supervisor, external examiner (2 pages)

---

## 1. The question

A published ocean trend is derived from one analysis: one grid, one cadence, one time window. Each of those choices is a scientific decision, and each could have been made differently without becoming indefensible. OceanX asks a question that a conventional significance test cannot answer:

> **If the same satellite evidence is re-expressed at another legitimate spatial or temporal resolution, is the conclusion the same?**

The system answers with one of four explicit outcomes — `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, `DIRECTIONAL_REVERSAL` — under a margin fixed in advance (`PROT = ±0.010 °C/yr`). The undecided outcome is a first-class result, never silently converted into "no significant difference".

## 2. What was built

A research-grade platform of four layers:

| Layer | Implementation |
|---|---|
| Scientific engine | Python: ingestion, masking, typed representation transforms, QR harmonic regression, Newey–West HAC, paired moving-block bootstrap, Schuirmann TOST, RSI, dimension attribution |
| Service | FastAPI, 9 routers under `/api/v1`, fail-closed API-key auth with `admin`/`researcher`/`auditor` roles and tenant isolation |
| Persistence | SQLite (WAL), schema v6, append-only lifecycle events, canonical JSON (RFC 8785) provenance |
| Interface | React 19 + strict TypeScript, 14 views, presentational only — no statistics in the browser |

**Architectural invariant:** one mathematical authority. Every number is computed in `oceanx/oceanx_engine/` and rendered, never recomputed, by the frontend.

## 3. The evidence

**Study:** NOAA OISST v2.1 AVHRR-only daily SST, Bay of Bengal (5–15°N, 80–90°E), 2021–2025. **1,826 / 1,826** daily files; 1,517 ocean cells of 1,600; effective area 1,152,651.66 km².

| Result | Value |
|---|---|
| Baseline trend (`REP_0`, daily 0.25°) | **+0.080738 °C/yr** (HAC SE 0.025396; 95% CI [+0.030929, +0.130548]; p = 0.001502; R² = 0.4406) |
| 0.50° coarsening (`REP_3`) | Δβ −0.000034 → **`STABLE`** |
| 1.00° coarsening (`REP_4`) | Δβ +0.000010 → **`STABLE`** |
| Weekly (`REP_1`) | 90% CI [−0.1317, +0.1291] → **`INCONCLUSIVE`** |
| Monthly (`REP_2`) | 90% CI [−0.1361, +0.1383] → **`INCONCLUSIVE`** |
| Directional reversals | **0 / 4** |
| Representation Stability Index | **0.599558** — "Representation-Sensitive" |
| Attribution | **98.17% temporal** (`I = 0.001188`), **1.83% spatial** (`I = 0.00002209`) |
| Synthetic validation (1,400 runs) | **97.34%** decided accuracy (1,172/1,204); **83.71%** across all runs; 0.46% critical false-stable |
| ARGO vs OISST (descriptive) | bias **+0.0729 °C**, RMSE 0.2595 °C, 294 pairs over 23 dates; formal TOST **`UNSUPPORTED`** |

## 4. The three findings worth remembering

1. **Spatial representation does not matter here; temporal representation cannot be resolved.** The five trend estimates lie within a 0.002376 °C/yr band — 23.8% of the margin. Two comparisons are undecided because their intervals are **13× the margin wide**, not because the estimates disagree.
2. **The undecidability is arithmetic, not oceanographic.** `STABLE` requires `SE ≤ 0.0061 °C/yr`; the monthly comparison has `SE = 0.0834`. Closing that by record length alone needs ≈ **188× more data**. The fix is a validated cross-cadence covariance model or a cadence-invariant estimand — not a longer series.
3. **The classifier abstains instead of guessing.** 93% of underpowered synthetic cases were gated to `INCONCLUSIVE`. All three false-stable errors sit exactly on the margin; on the 555 interior unstable cases the false-stable rate is **zero**.

## 5. What is explicitly *not* claimed

| Not claimed | Why |
|---|---|
| Independent scientific validation | Single region, single product, single analyst; **0 claims reach `SCIENTIFICALLY_VALIDATED`** |
| Multisource stability analysis | One month, 23 dates; TOST `UNSUPPORTED`; in-domain RAMA has 1 usable value of 735 records |
| A new statistical method | HAC, MBB, Politis–White, QR, TOST are all established (1976–2009) |
| Bit-for-bit reproducibility | `replay_verifications` has **0 rows** |
| Superiority over conventional practice | No fair independent baseline was implemented |
| Production readiness | Open `DEF-014`, `DEF-018`, `DEF-029A`; partial `DEF-041` |
| "Seven dimensions analysed" | Seven defined; **four** executable end-to-end, one partial, one schema-only and one refused |
| Acceleration | Early-vs-late difference `p = 0.28` |
| A passing calibration gate | Seasonal type-I **1.5067805%** against a **1.5%** ceiling → **NOT ACCEPTED** |
| A reversal-detection accuracy figure | Two project reports disagree (100% vs 54.0%); **withdrawn** |

## 6. Contribution

The statistics are not new. The contribution is the **integration and the audit design**:

- a *typed, enumerable* representation space with an explicit, honest capability boundary;
- a *fixed comparison corridor* enabling commensurable verdicts across dimensions;
- *paired inference with explicit routing*, conservative where pairing is invalid;
- a *first-class undecided class*, which prevents the common error of reading a non-significant difference as agreement;
- *dimension-level attribution* derived from transform tags, not from post-hoc narrative;
- a *single mathematical authority* with persistence, lifecycle and provenance scaffolding;
- and — unusually for a student project — a **disclosed failure register**: a failed calibration gate, an unusable buoy source, a refused depth representation, an unpersisted replay, and a provenance hash that does not hold.

## 7. Status at a glance

| Dimension | Status |
|---|---|
| Software implemented | Yes — engine, API, persistence, UI |
| Tests written | Yes (counts inconsistent across documents; not re-executed here) |
| Empirically demonstrated | Yes — one complete five-year record |
| Scientific validation | **No — 0 claims** |
| Known unsupported claims | **12** |
| Open defects | 3 (`DEF-014`, `DEF-018`, `DEF-029A` — the last is governance-gated) + partially remediated `DEF-041` |
| Recommended verdict | **Research prototype with a defensible negative result** — suitable for a mini-project submission, not for an operational or publication claim |

## 8. Package contents

| File | Role |
|---|---|
| `01_FINAL_PROJECT_REPORT.md` | 31-section academic report |
| `02_FINAL_PRESENTATION.md` | 21-slide deck (title + 20 numbered) with speaker notes |
| `03_EXECUTIVE_SUMMARY.md` | This document |
| `04_SYSTEM_ARCHITECTURE.md` | 13 code-derived diagrams |
| `05_EXPERIMENTAL_RESULTS_APPENDIX.md` | Full results, power analysis, negative-results register |
| `06_DEMONSTRATION_SCRIPT.md` | 12-step live demo with recovery actions |
| `07_REPRODUCIBILITY_GUIDE.md` | Setup, test, run, reproduce |
| `08_CLAIMS_TO_EVIDENCE_MATRIX.md` | 50 claims with status — the governing gate |
| `09_PROJECT_STATUS_SUMMARY.md` | Status, errata, acceptance checklist |
| `figures/` | Three vector figures + architecture diagram |

---

**One sentence for the examiner:** *OceanX is a working, auditable instrument for asking whether an oceanographic conclusion survives a change of representation — and on this record it shows that the grid does not matter, the calendar does, and the data cannot yet decide the calendar question.*
