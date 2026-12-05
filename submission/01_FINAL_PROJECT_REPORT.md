# 01 — FINAL PROJECT REPORT

**OceanX V2 — Representation-Aware Stability Analysis of Multisource Ocean Evidence**

**Document ID:** `SUB-01-FINAL-REPORT`
**Version:** 1.0.0
**Date:** 2026-12-02
**Software version:** OceanX 0.5.0
**Repository HEAD:** `cb12426d4e00b2627983896b0c7d8dbac178c24b` (branch `main`)
**Report status:** Academic submission draft, consistent with `08_CLAIMS_TO_EVIDENCE_MATRIX.md`

---

# 1. TITLE PAGE

<div align="center">

## OceanX V2

### Representation-Aware Stability Analysis of Multisource Ocean Evidence

#### A representation-aware stability-audit pipeline for satellite sea-surface-temperature trends

<br>

**A mini-project report submitted in partial fulfilment of the requirements for the award of the degree**

**[DEGREE NAME — INSERT]**

<br>

**Submitted by**

**[STUDENT NAME — INSERT]**
**[ROLL / REGISTRATION NUMBER — INSERT]**

<br>

**Under the supervision of**

**[SUPERVISOR NAME AND DESIGNATION — INSERT]**

<br>

**[DEPARTMENT NAME — INSERT]**
**[INSTITUTION NAME — INSERT]**
**[CITY, COUNTRY — INSERT]**

<br>

**Academic year [YYYY–YY — INSERT]**

<br>

**Software artefact:** `OceanX 0.5.0`, MIT licence
**Repository HEAD at submission:** `cb12426`

</div>

> **Note on authorship.** The repository declares the project author as "OceanX Research Team" (`pyproject.toml`, `[project].authors`). The individual student, supervisor, department and institution are **not recorded anywhere in the repository** and are therefore left as explicit `[INSERT]` placeholders rather than invented.

---

# 2. CERTIFICATE AND DECLARATION PLACEHOLDERS

> **Assumption A-2.** No institutional template, certificate wording, or declaration text exists in the repository. The two blocks below are generic placeholders. Replace them with the exact wording mandated by the institution. Nothing here should be treated as the institution's official text.

## 2.1 Certificate

> This is to certify that the mini-project report entitled **"OceanX V2 — Representation-Aware Stability Analysis of Multisource Ocean Evidence"** submitted by **[STUDENT NAME]**, bearing registration number **[ROLL NUMBER]**, in partial fulfilment of the requirements for the award of **[DEGREE]**, is a bona fide record of work carried out under my supervision at **[DEPARTMENT, INSTITUTION]** during **[ACADEMIC YEAR]**.
>
> The work embodied in this report has not been submitted elsewhere for the award of any other degree or diploma.
>
> <br>
> **[SUPERVISOR SIGNATURE]** &nbsp;&nbsp;&nbsp;&nbsp; **[HEAD OF DEPARTMENT SIGNATURE]**
> <br>
> Date: **[DD/MM/YYYY]** &nbsp;&nbsp;&nbsp;&nbsp; Date: **[DD/MM/YYYY]**

## 2.2 Declaration

> I, **[STUDENT NAME]**, hereby declare that this report and the accompanying software artefact are the result of my own work, except where otherwise acknowledged. All external sources, libraries and datasets are cited. The empirical results reported here were produced by the OceanX pipeline as documented, and all known limitations are disclosed in Chapter 26.
>
> <br>
> Place: **[CITY]** &nbsp;&nbsp;&nbsp;&nbsp; Signature: **[STUDENT SIGNATURE]** &nbsp;&nbsp;&nbsp;&nbsp; Date: **[DD/MM/YYYY]**

---

# 3. ACKNOWLEDGEMENT

> **[PLACEHOLDER — to be written by the student.]**
>
> Suggested points to cover: the supervising faculty member; the department's computing facilities; the maintainers of the open-source libraries the artefact depends on (NumPy, SciPy, pandas, xarray, netCDF4, FastAPI, React, Vite, Plotly); and NOAA for producing and distributing the OISST v2.1 product used in this study. No text is pre-filled because acknowledgement wording is personal and institutional.

---

# 4. ABSTRACT

Conventional oceanographic trend analysis fixes a single spatial and temporal representation of a dataset, fits one regression, and reports a single significance test. That test answers "is the trend distinguishable from zero?" and is silent on "would the conclusion survive an equally defensible re-expression of the same evidence?" OceanX addresses this by composing a closed, auditable pipeline: a typed space of alternative representations is generated from one baseline, each alternative is compared to that baseline under a fixed equivalence margin using paired inference, and each comparison receives one of four explicit dispositions — `STABLE`, `UNSTABLE`, `INCONCLUSIVE` or `DIRECTIONAL_REVERSAL`.

On the complete 2021–2025 NOAA OISST v2.1 AVHRR-only record for the Bay of Bengal (5–15°N, 80–90°E; 1,826 daily files; 1,517 ocean cells; 1,152,651.66 km²), the baseline regional warming trend is **+0.080738 °C/yr** (Newey–West HAC SE 0.025396; 95% CI [+0.030929, +0.130548]; p = 0.001502; R² = 0.4406). Spatial coarsening to 0.50° and 1.00° leaves the trend within ±0.000034 °C/yr, and both comparisons are `STABLE` under a ±0.010 °C/yr margin with paired moving-block-bootstrap standard errors of 0.000051 and 0.000093. Weekly and monthly cadence comparisons are `INCONCLUSIVE`, not because the point estimates disagree (they differ by 12.96% and 10.80% of the margin) but because 262 and 60 observations cannot resolve a 0.010 °C/yr corridor. The composite Representation Stability Index is **0.599558**, classified "Representation-Sensitive", and temporal windowing accounts for 98.17% of the perturbation impact against 1.83% for spatial coarsening. Across 1,400 synthetic Monte Carlo runs the pipeline achieves 97.34% decided accuracy (1,172/1,204) and 83.71% accuracy over all runs inclusive of abstentions, with a 0.46% critical false-stable rate concentrated entirely at the equivalence boundary.

The contribution is **integration and operationalization**, not new statistics: Newey–West HAC, Politis–White block selection, the moving-block bootstrap, QR-based OLS and Schuirmann's TOST are all established methods. What is new here is the composition — a declared, typed representation space; a fixed-margin paired comparison against a single baseline; dimension-level attribution; and the treatment of `INCONCLUSIVE` as a reportable scientific outcome rather than a silent failure. Three limitations bound the claims: the study covers one region, one product and one five-year window; the multisource component is a one-month descriptive comparison whose formal equivalence test is `UNSUPPORTED`; and the headline results predate the most recent code fix and were not regenerated, so they are reported as pre-fix measurements. A type-I calibration gate for the seasonal diagnostic is disclosed as **failing** (1.5067805% against a 1.5% ceiling).

**Keywords:** representation stability; equivalence testing; TOST; sea surface temperature; Bay of Bengal; NOAA OISST; moving-block bootstrap; Newey–West HAC; reproducibility; scientific software.

---

# 5. TABLE OF CONTENTS

| Chapter | Title |
|---|---|
| 1 | Title page |
| 2 | Certificate and declaration placeholders |
| 3 | Acknowledgement |
| 4 | Abstract |
| 5 | Table of contents |
| 6 | List of figures |
| 7 | List of tables |
| 8 | Introduction |
| 9 | Problem statement |
| 10 | Research motivation |
| 11 | Research objectives |
| 12 | Existing approaches |
| 13 | Literature and prior work |
| 14 | Research gap |
| 15 | Proposed methodology |
| 16 | System architecture |
| 17 | Data sources and provenance |
| 18 | Scientific methodology |
| 19 | Representation-aware stability workflow |
| 20 | Statistical analysis |
| 21 | RSI and attribution |
| 22 | Implementation details |
| 23 | Experimental design |
| 24 | Results |
| 25 | Discussion |
| 26 | Limitations |
| 27 | Security and reproducibility |
| 28 | Conclusion |
| 29 | Future work |
| 30 | References |
| 31 | Appendices |

Companion documents in this package: `02_FINAL_PRESENTATION.md`, `03_EXECUTIVE_SUMMARY.md`, `04_SYSTEM_ARCHITECTURE.md`, `05_EXPERIMENTAL_RESULTS_APPENDIX.md`, `06_DEMONSTRATION_SCRIPT.md`, `07_REPRODUCIBILITY_GUIDE.md`, `08_CLAIMS_TO_EVIDENCE_MATRIX.md`, `09_PROJECT_STATUS_SUMMARY.md`.

---

# 6. LIST OF FIGURES

| Figure | Title | Location |
|---|---|---|
| Figure 1 | Representation trend deviation from baseline against the ±0.010 °C/yr corridor | §24.3; `figures/fig1_representation_delta.svg` |
| Figure 2 | Regional trend estimate by temporal window | §24.4; `figures/fig2_window_trends.svg` |
| Figure 3 | Synthetic validation metrics against pre-declared acceptance gates | §24.6; `figures/fig3_synthetic_gates.svg` |
| Figure 4 | High-level system architecture | §16.2 |
| Figure 5 | Representation-aware stability workflow (nine stages) | §19.2 |
| Figure 6 | TOST decision and classification precedence | §20.4 |
| Figure 7 | RSI and attribution computation flow | §21.4 |

Figures 4–7 are Mermaid diagrams rendered from source; they must be exported to PNG/SVG for a print submission (see §31.3).

---

# 7. LIST OF TABLES

| Table | Title | Location |
|---|---|---|
| Table 1 | Frozen scientific configuration | §18.1 |
| Table 2 | Seven canonical representation dimensions and execution capability | §18.3 |
| Table 3 | Canonical representation set (`REP_0`–`REP_4`) | §19.1 |
| Table 4 | Baseline regression estimates | §24.1 |
| Table 5 | Representation estimates and TOST dispositions | §24.2 |
| Table 6 | Per-representation stability scores and RSI assembly | §24.5 |
| Table 7 | Synthetic scenario outcomes (14 scenarios) | §24.6 |
| Table 8 | Operational confusion matrix | §24.7 |
| Table 9 | Synthetic quality metrics with Wilson intervals | §24.8 |
| Table 10 | 22-experiment sensitivity matrix | §24.9 |
| Table 11 | Multisource descriptive comparison | §24.10 |
| Table 12 | Defect and gate status register | §26.2 |
| Table 13 | Claims by validation status | §28.2 |

---

# 8. INTRODUCTION

Oceanographic conclusions are conditional on analytical choices. The same satellite record can be analysed daily or monthly, on a 0.25° or a 1.00° grid, over the full study period or an early/late sub-window, with all cells or a sampled subset. Each choice is defensible; each produces a number. A single reported trend is therefore one draw from a space of defensible analyses, and the conventional significance test does not quantify how much that number moves across the space.

OceanX is a research-grade software platform that makes that space explicit, enumerable and auditable. It takes one baseline representation of one body of evidence, generates controlled alternatives by typed transforms, and asks a single question of each alternative: **is the alternative's trend estimate equivalent to the baseline's within a pre-declared practical tolerance?** The answer is not a p-value against zero but a disposition under an equivalence hypothesis, with `INCONCLUSIVE` retained as a first-class outcome.

The system is delivered as a Python scientific engine, a FastAPI service, a SQLite (WAL) persistence layer with an explicit experiment lifecycle, and a React research interface. The scientific pilot is the Bay of Bengal over 2021–2025 using NOAA OISST v2.1 AVHRR-only daily sea surface temperature.

This report documents what was implemented, what was tested, what was empirically demonstrated, and — with equal emphasis — what remains scientifically unvalidated.

---

# 9. PROBLEM STATEMENT

**Given** an oceanographic finding derived from a single fixed representation of a dataset, and **given** a set of scientifically defensible alternative representations of the same underlying evidence, **determine** whether the finding's conclusion is invariant across that set, and **identify** which representation dimensions are responsible when it is not.

Formally, for baseline trend estimate `β̂₀` and alternative `β̂ₖ`, the question is not `H₀: β₁ = 0` but `H₀: |β̂ₖ − β̂₀| ≥ PROT`. The first hypothesis asks whether a trend exists; the second asks whether the trend is *the same trend* under a different, equally reasonable view of the same ocean.

A second, subtler problem follows: when the data cannot resolve the equivalence question, a binary classifier must either guess or collapse the case into "no significant difference". Both are wrong. The system must be able to say **"undecided"** and must say so in a way the researcher can act on.

---

# 10. RESEARCH MOTIVATION

1. **Epistemic.** Significance and stability are different properties. A trend can be overwhelmingly significant and simultaneously unstable across representations; a stable trend can be non-significant in a short record. Reporting only the former invites overconfidence.
2. **Practical.** Spatial and temporal aggregation choices are made for computational or presentational convenience, not because they are scientifically privileged. If a conclusion flips when the grid is coarsened, that is a property of the conclusion worth knowing before publication.
3. **Methodological.** Automating the representation sweep makes the analysis reproducible and enumerable, which hand-built sensitivity tables usually are not.
4. **Pedagogical.** The `INCONCLUSIVE` class is a concrete, demonstrable corrective to the "absence of evidence is evidence of absence" fallacy that appears whenever a non-significant difference test is read as agreement.
5. **Software-engineering.** A single mathematical authority, an explicit lifecycle, provenance scaffolding and fail-closed guards are transferable patterns for scientific software.

**Scope discipline.** OceanX does not claim that representation sensitivity is a new discovery. Multi-resolution and multi-model sensitivity analysis is decades old. The motivation is to *operationalize* it in a way that is auditable and that distinguishes disagreement from ignorance.

---

# 11. RESEARCH OBJECTIVES

| ID | Objective | Outcome in this report |
|---|---|---|
| O1 | Specify a typed, enumerable space of scientifically defensible representations of one body of ocean evidence. | Achieved: seven canonical dimensions defined; four fully executable, one partial, one schema-only, one unsupported (§18.3) |
| O2 | Determine whether a trend conclusion is invariant across that space using a pre-declared equivalence margin. | Achieved for four canonical alternatives (§24.2) |
| O3 | Attribute non-invariance to specific representation dimensions. | Achieved descriptively: 98.17% temporal / 1.83% spatial (§24.5) |
| O4 | Represent overall stability as a bounded, interpretable index. | Achieved: `RSI = 0.599558` (§24.5) |
| O5 | Preserve `INCONCLUSIVE` as a first-class outcome and never coerce it. | Achieved and tested (§24.2, §24.8) |
| O6 | Provide an end-to-end researcher workflow: configure → execute → inspect → export → replay. | Achieved as software; replay persistence not demonstrated (§27.4) |
| O7 | Validate the classifier's behaviour against known synthetic ground truth. | Partially achieved: 1,400 runs; one calibration gate fails (§24.6–24.8) |
| O8 | Extend stability analysis to heterogeneous (multisource) evidence. | **Not achieved.** One-month descriptive comparison only (§24.10) |

Objectives O1–O7 are met to the extent documented; **O8 is not met** and is reported as the principal gap between the title and the demonstrated system.

---

# 12. EXISTING APPROACHES

| Approach | What it does | What it does not do |
|---|---|---|
| **Single-configuration OLS with HAC** | Estimates a trend and a serial-correlation-robust standard error at one resolution | Says nothing about sensitivity to that resolution |
| **Multi-model ensembles (CMIP-style)** | Quantifies spread across *models* | Different estimand: model uncertainty, not representation uncertainty of one observational body |
| **Multi-resolution / scale-sensitivity studies (manual)** | Re-runs analysis at several scales and tabulates results | Typically ad hoc, non-enumerable, no fixed comparison margin, no attribution, no undecided class |
| **Robustness / specification-curve analysis** | Enumerates analytical specifications and reports the distribution of estimates | Rarely framed as *paired equivalence* against a declared margin; no dimension attribution |
| **Equivalence testing in clinical statistics** | Tests `|Δ| < margin` with TOST | Rarely applied to geophysical representation pairs |
| **Data assimilation / fusion products** | Merge heterogeneous observations into one analysed field | Produces a product, not a stability verdict; fusion uncertainty is not representation uncertainty |
| **Interactive visual analytics** | Lets an analyst explore scales by hand | Not reproducible as a fixed protocol |

OceanX's position among these is discussed in §13 and §14.

---

# 13. LITERATURE AND PRIOR WORK

> **Source-audit disclosure.** The repository contains **no standalone literature-review or prior-work document**. Citations appear only inline in technical reports. The seven references below are the complete set that could be located in the repository (§30). No additional citations have been invented for this report.

### 13.1 Statistical foundations (established, not OceanX's)

- **Serial-correlation-robust covariance.** Newey & West (1987) provide the HAC estimator with Bartlett kernel weighting; OceanX uses it for the trend standard error.
- **Block bootstrap.** Künsch (1989) introduces the moving-block bootstrap for dependent data; Liu & Singh (1992) analyse its properties. OceanX resamples paired blocks synchronously across baseline and alternative series.
- **Automatic block-length selection.** Politis & White (2004) and Patton, Politis & White (2009) provide the spectral and corrected selection rules OceanX uses instead of a hand-set block length.
- **Equivalence testing.** Schuirmann (1987) formalizes the two one-sided tests procedure and its relationship to confidence-interval inclusion. OceanX applies TOST to representation pairs rather than to treatment groups.
- **Spherical geometry.** Saunders & Fofonoff (1976) is the oceanographic reference for spherical area computation; OceanX integrates exact spherical quadrangles rather than using a cosine-midpoint approximation.

### 13.2 Domain context

Sea surface temperature trend estimation from satellite radiometry is a long-established activity. The specific product used here, NOAA OISST v2.1 AVHRR-only, is a daily, gap-filled, 0.25° analysed field. **No paper is cited in the repository for the product itself**; the product is identified by name, version, variable and depth, and the archive is described by its on-disk manifest rather than by a bibliographic entry. This is a documentation gap for a formal submission and is listed in §26.

### 13.3 What the repository asserts about prior work

The project's novelty boundary is explicit: Newey–West HAC, Politis–White block selection, moving-block bootstrap, QR-based OLS, Schuirmann TOST and TOST↔CI duality are established techniques, and OceanX's contribution is the *integration and audit design* — paired representation comparison under a fixed equivalence corridor, multi-dimensional attribution, and RSI — not the invention of those primitives.

This report adopts that boundary without qualification.

---

# 14. RESEARCH GAP

The gap OceanX targets is **operational, not conceptual**:

1. **No enumerable representation space.** Manual sensitivity studies choose scales by convenience. There is no typed, validated, reproducible enumeration of "all defensible representations" against which a finding can be audited.
2. **No fixed comparison corridor.** Re-running at several scales produces several p-values against zero, which are not comparable to each other. A single declared margin makes verdicts commensurable across dimensions.
3. **No attribution.** A table of trends at four scales does not say *which dimension* moved the answer. Attribution requires transforms to be tagged with the dimension they perturb.
4. **No undecided class.** Binary "stable / unstable" forces a guess when power is insufficient. Aggregation studies typically report whatever the test says and move on.
5. **No audit trail.** Ad hoc sensitivity analyses are rarely replayable or provenance-stamped.

**The gap is therefore a systems and methodology-integration gap.** It is real and worth addressing, but it is not a gap in statistical theory, and this report does not claim otherwise.

---

# 15. PROPOSED METHODOLOGY

The methodology has five stages, each of which corresponds to code that exists (§22):

1. **Fix the evidence.** One dataset, one domain, one period, one variable, one depth, one land–sea mask. The baseline representation `REP_0` is immutable and its hash is recorded.
2. **Generate controlled alternatives.** Each alternative is produced by exactly one typed transform applied to the baseline (or a curated interaction of two), and each transform is tagged with the canonical dimension it perturbs.
3. **Estimate and compare.** Each representation yields a regional area-weighted series and a harmonic-trend estimate with HAC standard error. Each alternative is compared to the baseline as a paired difference `Δβ = β̂ₖ − β̂₀` with an uncertainty estimator chosen by cadence (`se_choice="auto"`).
4. **Test equivalence, not significance.** Schuirmann TOST at α = 0.05 against `PROT = ±0.010 °C/yr`; a 90% confidence interval contained in the corridor yields `STABLE`; an interval entirely outside yields `UNSTABLE`; otherwise `INCONCLUSIVE`; a sign reversal with |β̂ₖ| above the noise floor yields `DIRECTIONAL_REVERSAL`.
5. **Aggregate and attribute.** Per-representation scores `S_k` are aggregated into the Representation Stability Index with a coverage discount and a reversal cap; perturbation impact is decomposed by dimension.

The methodology is **descriptive and conditional**. It does not estimate a causal effect of representation on the ocean; it measures the sensitivity of an estimator to declared analytical choices.

---

# 16. SYSTEM ARCHITECTURE

## 16.1 Architectural rule

**Single Mathematical Authority.** Every statistical and physical computation lives in `oceanx/oceanx_engine/`. The React frontend renders numbers; it never computes trends, standard errors, p-values, confidence intervals or indices. This is enforced by module layout and by review, and is asserted as an invariant in `docs/project/ARCHITECTURE.md` §1.1.

## 16.2 High-level architecture

**Figure 4 — High-level system architecture.**

```mermaid
flowchart TB
    subgraph CLIENT["Presentation layer (no statistics)"]
        UI["React 19 + TypeScript SPA<br/>14 views, TanStack Query/Router, Plotly"]
    end

    subgraph API["Service layer"]
        FASTAPI["FastAPI /api/v1<br/>9 routers, Pydantic v2 schemas"]
        AUTH["Auth & RBAC<br/>API key -> tenant, role"]
        ORCH["OrchestrationService<br/>lifecycle FSM, worker threads"]
    end

    subgraph ENGINE["Scientific engine (single mathematical authority)"]
        ING["Ingestion &amp; cache<br/>OISST, ARGO, RAMA"]
        PRE["Preprocessing<br/>mask, calendar slicing"]
        REP["Representation<br/>7 dimensions, transforms"]
        REG["Regression<br/>QR harmonic OLS"]
        INF["Inference<br/>HAC, PMBB, paired"]
        STAB["Stability<br/>TOST, classification"]
        RSI["RSI &amp; attribution"]
        PROV["Provenance<br/>RFC 8785, SHA-256"]
    end

    subgraph DATA["Persistence"]
        DB[("SQLite WAL<br/>schema v6")]
        ART[("Artifacts<br/>NetCDF / JSON")]
        CACHE[("OISST cache<br/>1,826 files")]
    end

    UI -->|"REST/JSON"| FASTAPI
    FASTAPI --> AUTH
    FASTAPI --> ORCH
    ORCH --> REP
    ORCH --> REG
    ORCH --> INF
    ORCH --> STAB
    ORCH --> RSI
    ORCH --> PROV
    ING --> CACHE
    ING --> PRE
    PRE --> REP
    REP --> REG
    REG --> INF
    INF --> STAB
    STAB --> RSI
    ORCH --> DB
    ORCH --> ART
```

Full sub-architecture, ingestion flow, provenance flow, persistence schema and tenant boundaries are documented in `04_SYSTEM_ARCHITECTURE.md`, with one diagram per subsystem. Every diagram there is derived from source files at HEAD, not from the older `docs/project/ARCHITECTURE.md` (which is stale: it lists ingestion as "Planned (Phase 6)" although ingestion is implemented).

## 16.3 Component responsibilities

| Component | Responsibility | Key module |
|---|---|---|
| Ingestion | Acquire, validate, checksum and cache NetCDF sources | `oceanx_engine/ingestion/` |
| Preprocessing | Land–sea masking, time-dependent valid-area weighting, inclusive calendar slicing, calendar aggregation | `oceanx_engine/preprocessing/` |
| Representation | Typed transforms across seven dimensions; spherical area; JCS hashing | `oceanx_engine/representation/` |
| Regression | Harmonic OLS via QR; delta-method standard errors | `oceanx_engine/regression/` |
| Inference | HAC covariance; Politis–White block length; synchronized paired MBB | `oceanx_engine/analysis/` |
| Stability | TOST, uncertainty routing, reversal check, four-way classification | `analysis/stability.py` |
| Index & attribution | `S_k`, RSI Option A, dimension decomposition | `analysis/rsi.py`, `stability/attribution.py` |
| Orchestration | Lifecycle FSM, runner, persistence, provenance, investigations | `oceanx_engine/orchestration/` |
| Service | REST routing, auth, job dispatch, report assembly | `oceanx/api/` |
| Presentation | Rendering, navigation, export triggers | `frontend/src/` |

## 16.4 Experiment lifecycle

The lifecycle is enforced by `orchestration/lifecycle.py`:

```
CREATED → VALIDATING → QUEUED → RUNNING → COMPLETED
                                  ↓
                               FAILED
                                  ↓
                          CANCELLING → CANCELLED → FAILED
```

Terminal states (`COMPLETED`, `FAILED`, `CANCELLED`) admit no further transitions. `CANCELLING` is reachable only from `RUNNING`; `CANCELLED` is reachable from `CREATED`, `VALIDATING` or `QUEUED` directly. This source-level FSM differs from the older `docs/project/ARCHITECTURE.md` schema comment, which lists `SUBMITTED`; the FSM in code is authoritative for this report.

---

# 17. DATA SOURCES AND PROVENANCE

## 17.1 Primary source

| Attribute | Value |
|---|---|
| Product | NOAA High-Resolution Daily Optimum Interpolation Sea Surface Temperature (OISST) v2.1, AVHRR-only |
| Variable | Bulk sea surface temperature, °C, ~0.2 m depth |
| Native grid | 0.25° × 0.25° |
| Study subset | 5.0°–15.0°N, 80.0°–90.0°E → 40 × 40 = 1,600 cells |
| Ocean / land cells | 1,517 ocean (94.8125%), 83 land (5.1875%) |
| Mask | `data/ancillary/lsmask.oisst.nc`, threshold `M_i ≥ 0.50` |
| Effective ocean area | 1,152,651.66 km² (spherical quadrangle integration, `R_E = 6371.007181 km`) |
| Period | 2021-01-01 → 2025-12-31 inclusive, 1,826 daily timestamps |
| Archive | 1,826 / 1,826 daily NetCDF files, 104.45 MB, manifest `data/cache/cache_manifest.json` (1,257,234 bytes) |
| Integrity | 0 SHA-256 checksum mismatches in the manifest (reported) |

## 17.2 Secondary sources (in-situ)

| Source | Identifier | Content | Usability |
|---|---|---|---|
| ARGO | `argo_b12b502e0dbd` | 18 floats, 57 profiles, 8,159 raw → 8,152 accepted, Jan 2024, 5–15°N / 80–90°E | Descriptive comparison only; one month |
| RAMA/BOBOA | `rama_d8316ed2aa34` | 1 valid observation of 735 ingested records (734 missing/NaN), Jan–Apr 2021 | **Unusable in-domain** |
| RAMA (out of domain) | `rama_492a38ce44cd` | 1,141 records, 16 depths, 8.0°S 65.0°E | Not comparable to the Bay of Bengal |

Source files present on disk: `data/sources/argo/*.nc` (3 files), `data/sources/rama/*.nc` (2 files).

## 17.3 Provenance chain

```
NOAA distribution
   │  download / staging
   ▼
data/staging → validation (shape (40,40), variable checks) → SHA-256
   │
   ▼
data/cache/<file>.nc  +  cache_manifest.json
   │  load + mask + area weighting
   ▼
regional series → representation → estimate → comparison → verdict
   │
   ▼
SQLite record (experiments, representations, comparisons, provenance_records)
   + JSON/NetCDF artifacts
```

**Known provenance defects (disclosed, not fixed):**
- `DEF-029A`: `MASTER_PROVENANCE` embeds wall-clock time in an immutable field and hashes a placeholder source checksum, so the canonical provenance hash differs across runs of identical inputs. Separating scientific provenance from execution lineage requires governance approval.
- `replay_verifications` contains **0 rows**, so no experiment in the production database has a persisted replay verification.
- `DEF-041` is only partially remediated: some configuration paths still resolve `OCEANX_DATA_DIR` to the production `data/` directory, which is a test-isolation risk.

---

# 18. SCIENTIFIC METHODOLOGY

## 18.1 Frozen configuration

**Table 1 — Frozen scientific configuration.**

| Parameter | Value | Source |
|---|---|---|
| Data product | NOAA OISST v2.1 AVHRR-only, daily bulk SST ~0.2 m | charter |
| Region | 5–15°N, 80–90°E | charter |
| Period | 2021-01-01 → 2025-12-31 inclusive | charter |
| Grid | 40 × 40; 1,517 ocean; 83 land | mask |
| Effective area | 1,152,651.66 km² | spherical integration |
| Model | Model A: `y = β₀ + β₁t + β₂cos ωt + β₃sin ωt` | `regression/harmonic.py` |
| Annual frequency | `ω = 2π/365.25` rad/day | `regression/harmonic.py` |
| Covariance | Newey–West HAC, Bartlett kernel, automatic lag | `analysis/hac.py` |
| Bootstrap | Synchronized paired moving-block bootstrap, Politis–White block length | `analysis/bootstrap.py` |
| Uncertainty routing | `se_choice="auto"`: paired for same cadence, independent across cadence | `analysis/stability.py` |
| Equivalence margin | `PROT = ±0.010 °C/yr` | SDR-006 |
| Test | Schuirmann TOST, α = 0.05, 90% CI | `analysis/stability.py` |
| Index | RSI Option A, range [0, 1], reversal cap 0.30 | SDR-008 |
| Reversal noise floor | 0.002 °C/yr | `analysis/rsi.py` / reversal check |
| Statuses | `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, `DIRECTIONAL_REVERSAL`; `INVALID` for non-finite input | `analysis/contracts.py` |

## 18.2 What is and is not novel

Established and used as-is: HAC (Newey–West 1987), block-bootstrap inference (Künsch 1989; Liu & Singh 1992), automatic block length (Politis–White 2004; Patton et al. 2009), QR-based OLS, harmonic regression, Schuirmann TOST (1987), spherical area integration (Saunders & Fofonoff 1976).

OceanX-specific constructions: the seven-dimension taxonomy; the typed representation generator with dimension tags; the `se_choice="auto"` routing policy; the four-way disposition with a first-class `INCONCLUSIVE`; RSI Option A (an aggregate index with bracket mapping, coverage discount and reversal cap); the attribution decomposition; the single-authority architecture.

## 18.3 The seven canonical dimensions

**Table 2 — Seven canonical dimensions and their execution capability** (`representation/dimensions.py::DIMENSION_CAPABILITIES`).

| # | Canonical dimension | UI label | Execution capability | Evidence |
|---|---|---|---|---|
| 1 | `spatial_resolution` | Spatial Resolution | **IMPLEMENTED_AND_EXECUTABLE** | Phase 4C `REP_3`, `REP_4` |
| 2 | `temporal_resolution` | Temporal Resolution | **IMPLEMENTED_AND_EXECUTABLE** | Phase 4C `REP_1`, `REP_2` |
| 3 | `sampling_density` | Sampling Density | **IMPLEMENTED_AND_EXECUTABLE** | Phase 7.3 sampling experiments |
| 4 | `temporal_window` | Temporal Window / Season | **PARTIALLY_IMPLEMENTED** | Phase 7.3 window experiments |
| 5 | `spatial_subdomain` | Spatial Subdomain | **IMPLEMENTED_AND_EXECUTABLE** | API end-to-end test `tests/orchestration/test_spatial_subdomain_e2e.py`; Phase 7.3 subbasin results used a bespoke harness |
| 6 | `depth_regime` | Depth Regime | **UNSUPPORTED** | Generator refuses; `EXP_DEP01` `UNSUPPORTED` |
| 7 | `source_composition` | Source Composition | **SCHEMA_ONLY** | Descriptive colocation only; TOST `UNSUPPORTED` |

**This table is the honest statement of the "seven dimensions" claim: seven identities are defined, four are fully executable end-to-end, one is partial, one is schema-only, and one is unsupported.** Any claim that seven dimensions were analysed is unsupported (`C-13`).

---

# 19. REPRESENTATION-AWARE STABILITY WORKFLOW

## 19.1 Canonical representation set

**Table 3 — Canonical representation set.**

| ID | Temporal resolution | Spatial resolution | Aggregation contract | Valid-support condition | N |
|---|---|---|---|---|---|
| `REP_0` | Daily | 0.25° | Native grid, area-weighted regional mean | `M_i ≥ 0.50`, valid SST | 1,826 |
| `REP_1` | Weekly (`W-MON`) | 0.25° | ISO 7-day calendar mean | ≥ 4 valid days per week | 262 |
| `REP_2` | Monthly (`MS`) | 0.25° | Calendar-month mean | ≥ 15 valid days per month | 60 |
| `REP_3` | Daily | 0.50° | 2 × 2 fine-cell block average | ≥ 50% ocean area valid | 1,826 |
| `REP_4` | Daily | 1.00° | 4 × 4 fine-cell block average | ≥ 50% ocean area valid | 1,826 |

Ocean-cell counts after coarsening: `REP_3` 383, `REP_4` 96.

## 19.2 Workflow

**Figure 5 — Representation-aware stability workflow.**

```mermaid
flowchart LR
    A["1. Fix evidence<br/>dataset, domain, period, mask"] --> B["2. Baseline REP_0<br/>area-weighted series"]
    B --> C["3. Generate alternatives<br/>typed 1-D / curated 2-D transforms"]
    C --> D["4. Estimate per rep<br/>QR harmonic OLS + HAC"]
    D --> E["5. Pair vs baseline<br/>Delta-beta + routed uncertainty"]
    E --> F["6. TOST vs PROT<br/>90% CI in corridor?"]
    F --> G{"Disposition"}
    G -->|in| H1["STABLE"]
    G -->|out| H2["UNSTABLE"]
    G -->|straddles| H3["INCONCLUSIVE"]
    G -->|sign flip| H4["DIRECTIONAL_REVERSAL"]
    H1 & H2 & H3 & H4 --> I["7. Per-rep score S_k"]
    I --> J["8. RSI = coverage-adjusted mean, capped 0.30 on reversal"]
    I --> K["9. Attribution by dimension"]
    J & K --> L["Report: markdown, JSON, CSV"]
```

Stages 1–5 are implemented in the engine; stage 6–7 in `analysis/stability.py`; stage 8 in `analysis/rsi.py`; stage 9 in `stability/attribution.py` and `analysis/attribution.py`; the report is assembled by `reporting/stability_report.py` and exported through the API.

## 19.3 Design commitments

1. **One factor at a time.** Each single-dimension experiment changes exactly one transform parameter. Curated two-factor interactions are labelled as interactions and never attributed to a single dimension.
2. **Immutable baseline.** `REP_0` is generated once; alternatives are derived from the same masked dataset, not re-ingested.
3. **Declared margin.** `PROT` is fixed before comparison; the margin sweep (0.005/0.010/0.015) is reported as sensitivity analysis, not used to select a favourable verdict.
4. **No silent coercion.** `INVALID` (non-finite input) is distinct from `INCONCLUSIVE` (insufficient evidence) and from `UNSTABLE` (established difference).
5. **Refusal over fabrication.** Where a representation cannot be constructed honestly — depth from a surface-only product — the generator refuses.

---

# 20. STATISTICAL ANALYSIS

## 20.1 Regression

For each representation, the regional area-weighted series `T̄(t)` is fitted by

`T̄(t) = β₀ + β₁ t + β₂ cos(ωt) + β₃ sin(ωt) + ε(t)`

estimated by QR decomposition. The annual amplitude is `A = √(β₂² + β₃²)`; the phase is `θ = atan2(−β₃, β₂)`; `β₁` is the trend in °C/yr.

## 20.2 Covariance and resampling

- **HAC.** Bartlett-kernel Newey–West covariance with automatic lag truncation `m = ⌊4(N/100)^{2/9}⌋`.
- **Block bootstrap.** Moving-block bootstrap with block length selected by the Politis–White spectral rule. For paired comparisons, baseline and alternative series are resampled with **identical block indices**, preserving their covariance.
- **Routing.** `se_choice="auto"` selects paired PMBB for same-cadence pairs (`REP_3`, `REP_4` at daily cadence) and the independent multi-scale SE for cross-cadence pairs (`REP_1`, `REP_2`), where contemporaneous pairing is undefined. The independent route is deliberately conservative: it sacrifices power rather than assuming a covariance structure that has not been verified.

## 20.3 Equivalence test

`Δβ = β̂ₖ − β̂₀`

`H₀₁: Δβ ≤ −PROT` and `H₀₂: Δβ ≥ +PROT`, each tested at α = 0.05.

- Reject **both** → the 90% CI lies entirely within `(−PROT, +PROT)` → `STABLE`.
- Fail to reject **both** → CI entirely outside the corridor → `UNSTABLE`.
- Otherwise → `INCONCLUSIVE`.

TOST is equivalent to requiring the 90% CI to be contained in the corridor; the implementation uses the CI form.

## 20.4 Classification precedence

**Figure 6 — TOST decision and classification precedence.**

```mermaid
flowchart TD
    S["Input: Delta-beta, SE, 90% CI, PROT"] --> V{"Finite &amp; estimable?"}
    V -->|no| X["INVALID"]
    V -->|yes| R{"Sign flip with |beta_k| &gt; noise floor?"}
    R -->|yes| REV["DIRECTIONAL_REVERSAL<br/>S_k = 0.00"]
    R -->|no| C{"90% CI entirely inside [-PROT, +PROT]?"}
    C -->|yes| ST["STABLE"]
    C -->|no| U{"90% CI entirely outside [-PROT, +PROT]?"}
    U -->|yes| UN["UNSTABLE"]
    U -->|no| INC["INCONCLUSIVE"]
```

Precedence matters: reversal is checked before the interval test so that a sign flip is never reported as a benign `STABLE`, and non-finite input is separated from genuine undecidability.

## 20.5 Power

Power, not disagreement, is the binding constraint on cross-cadence comparisons. With `N = 60` monthly observations the HAC SE is 0.052714 and the independent comparison SE is 0.083395, giving a 90% CI half-width of ≈ 0.137 °C/yr — roughly 13.7 times the margin. Equivalence at monthly cadence is therefore **arithmetically impossible** with a five-year record, irrespective of what the ocean did. Weekly cadence (N = 262) improves the comparison SE to 0.079257, still ≈ 8 times too wide.

---

# 21. RSI AND ATTRIBUTION

## 21.1 Per-representation score

With `r_k = |Δ_k| / PROT`:

| Disposition | `S_k` | Range |
|---|---|---|
| `STABLE` | `1.00 − 0.40 · r_k` | (0.60, 1.00] |
| `INCONCLUSIVE` | `0.50 · max(0.40, min(1.0, PROT / W₉₀))` | [0.20, 0.50] |
| `UNSTABLE` | `0.20 / r_k` (floored at 0.001) | [0.001, 0.20] |
| `DIRECTIONAL_REVERSAL` | `0.00` | 0 |
| `INVALID` | `NaN` | undefined |

`W₉₀` is the maximum absolute extent of the 90% CI. The discontinuity at `r_k = 1.0` (0.60 → 0.20) is intentional: crossing the margin with confidence is a qualitative change of state, not a smooth degradation.

## 21.2 Index

`RSI = mean(S_k over evaluated representations) × coverage_ratio`, capped at `0.30` if any directional reversal occurred, where `coverage_ratio = min(1, k_valid / total_expected)`.

Qualitative bands (`categorize_rsi`): ≥ 0.80 "Robustly Stable"; ≥ 0.60 "Moderately Stable"; ≥ 0.40 "Representation-Sensitive"; ≥ 0.20 "Unstable"; otherwise "Severe Instability / Reversal".

## 21.3 Attribution

For each dimension `d`, the perturbation impact `I_d` is the aggregated absolute deviation attributable to experiments that changed only `d`, and the reported share is `I_d / Σ I`. This is a **variance/impact share of the declared experimental perturbation**, not a causal decomposition of the ocean.

## 21.4 Flow

**Figure 7 — RSI and attribution computation flow.**

```mermaid
flowchart LR
    C["Comparison records<br/>status, Delta, CI"] --> SK["Per-rep S_k<br/>bracket mapping"]
    SK --> MEAN["mean(S_k)"]
    SK --> COV["coverage ratio<br/>k_valid / expected"]
    MEAN --> RAW["RSI_raw"]
    COV --> ADJ["RSI = RSI_raw x coverage"]
    RAW --> ADJ
    SK --> REV{"any reversal?"}
    REV -->|yes| CAP["cap at 0.30"]
    REV -->|no| KEEP["keep RSI"]
    CAP & KEEP --> CAT["categorise<br/>0.80 / 0.60 / 0.40 / 0.20"]
    C --> ATTR["impact I_d by dimension"]
    ATTR --> SHARE["share I_d / sum(I)"]
```

## 21.5 Interpretive limits

RSI aggregates two epistemically different signals: *disagreement* (`UNSTABLE`) and *ignorance* (`INCONCLUSIVE`). Both lower `S_k`. A low RSI therefore does not by itself distinguish "the finding is fragile" from "the data cannot decide". In this study both undecided comparisons are driven by ignorance, so `RSI = 0.599558` should be read as *representation-sensitive largely because two dimensions are underpowered*, not as evidence that the Bay of Bengal trend is physically unstable. The disposition breakdown in §24.2 must always accompany the index.

---

# 22. IMPLEMENTATION DETAILS

## 22.1 Stack

| Layer | Technology | Version |
|---|---|---|
| Language (engine/API) | Python | ≥ 3.11 (validated on 3.13) |
| Numerics | NumPy, SciPy, pandas, xarray, netCDF4 | see `pyproject.toml` |
| API | FastAPI + Uvicorn, Pydantic v2 | FastAPI ≥ 0.115 |
| Persistence | SQLite with WAL, `foreign_keys=ON` | schema v6 |
| Canonical hashing | RFC 8785 | `rfc8785` ≥ 0.1.4 |
| Frontend | React 19, TypeScript (strict), Vite | 19.3 / 7.0 / 8.3 |
| UI data | TanStack Query / Router, Zod, Plotly | see `frontend/package.json` |
| Lint / test | oxlint, Vitest, Playwright | see `frontend/package.json` |

## 22.2 Code organisation

```
oceanx/
├── oceanx_engine/
│   ├── ingestion/        OISST, ARGO, RAMA, atomic cache, assembly
│   ├── preprocessing/    masks, missingness, spatial bounds, calendar aggregation
│   ├── representation/   spherical areas, coarsening, builder, JCS hashing, dimensions
│   ├── regression/       harmonic OLS via QR, delta-method SEs
│   ├── analysis/         HAC, bootstrap, paired PMBB, stability, RSI, attribution
│   ├── stability/        comparison, normalisation, profiling, reporting helpers
│   ├── orchestration/    runner, lifecycle FSM, persistence, provenance, investigations
│   ├── evidence/         evidence registry, schemas, validation
│   └── config/           settings + fail-closed test isolation
├── api/                  9 routers, Pydantic schemas, auth, services
├── benchmarks/           synthetic OISST generators and harnesses
└── reporting/            stability_report.py
frontend/                 React SPA (14 views)
tests/                    pytest suite (10 subpackages)
scripts/                  ingest, verification, calibration, benchmark entry points
```

## 22.3 API surface

Nine routers under `/api/v1`: `health`, `dataset`, `representations`, `experiments`, `results`, `export`, `sources`, `evidence`, `investigations`. Representative endpoints:

| Purpose | Endpoint |
|---|---|
| Health | `GET /health` |
| Dataset metadata / coverage | `GET /dataset/info`, `GET /dataset/coverage` |
| Representation catalogue / capabilities | `GET /representations`, `GET /representations/capabilities` |
| Generate alternatives | `POST /representations/generate` |
| Create / list experiments | `POST /experiments`, `GET /experiments` |
| Live status, events, artifacts | `GET /experiments/{id}/status`, `/events`, `/artifacts` |
| Replay | `POST /experiments/{id}/replay`, `POST /experiments/{id}/replay/jobs` |
| Results, comparisons, provenance | `GET /experiments/{id}/results`, `/comparisons`, `/provenance` |
| Report / export | `GET /experiments/{id}/report`, `GET /experiments/{id}/export` |
| Controlled investigation | `POST /investigations`, `GET /investigations/{id}/report` |
| Multisource | `GET /sources/catalog`, `GET /sources/datasets`, `POST /sources/compatibility/evaluate` |

## 22.4 Persistence

SQLite at `data/oceanx_experiments.db` with `journal_mode=WAL` and `foreign_keys=ON`. `SCHEMA_VERSION = 6`. Core tables: `experiments`, `lifecycle_events`, `representations`, `comparisons`, `provenance_records`, `result_artifacts`, `validation_diagnostics`, `replay_verifications`, `transformation_records`, `controlled_investigations`, `controlled_investigation_runs`, `evidence_configurations`, `evidence_validation_history`, `experiment_evidence_links`.

> **Published discrepancy.** A previous audit observed the on-disk database at schema version **3** while the code declares **6**. This report does not resolve it. It is recorded as `REPORTED`, not verified. The database must not be migrated, vacuumed or rebuilt without an approved backup.

## 22.5 Frontend

Fourteen views: Dashboard, Dataset Explorer, Configure Experiment, Execution Monitor, Results/Stability Analysis, Representations, Attribution, Multisource, Interpretation, Provenance, Reports, Experiments History, Research Workbench, Evaluation Platform. The frontend is presentational; all statistics arrive pre-computed from the API.

## 22.6 Testing

Backend: pytest with `testpaths=["tests"]`, `--strict-markers`, 10 subpackages plus root remediation suites. Frontend: Vitest unit tests and Playwright E2E. **Test counts are `REPORTED` and inconsistent between documents** (630 passed / 1 skipped in one place, 812 collected in another). This report states the inconsistency rather than choosing a number.

---

# 23. EXPERIMENTAL DESIGN

## 23.1 Two evidence classes, never mixed

| Class | Purpose | Permitted use |
|---|---|---|
| **Real observation** (OISST; ARGO descriptive) | Empirical statements about the Bay of Bengal record | §24.1–24.5, §24.9–24.10 |
| **Synthetic** (Monte Carlo with constructed ground truth) | Validation of estimator *behaviour* | §24.6–24.8 only; never an oceanographic finding |

## 23.2 Real-data experiments

| ID | Experiment | Factor | Levels | Comparison |
|---|---|---|---|---|
| E1 | Baseline | — | `REP_0` | reference |
| E2 | Temporal cadence | `temporal_resolution` | weekly, monthly | vs `REP_0` |
| E3 | Spatial coarsening | `spatial_resolution` | 0.50°, 1.00° | vs `REP_0` |
| E4 | Temporal window | `temporal_window` | 2021–23, 2021–24, 2023–25 | vs full period |
| E5 | Spatial subdomain | `spatial_subdomain` | shelf, deep basin | vs full domain |
| E6 | Sampling density | `sampling_density` | reduced sampling | vs `REP_0` |
| E7 | Missingness | `sampling_density` | 5–20% dropout | vs `REP_0` |
| E8 | Depth | `depth_regime` | 25/50/100 m requested | `UNSUPPORTED` |
| E9 | Multisource | `source_composition` | ARGO vs OISST | descriptive; TOST `UNSUPPORTED` |

E1–E3 constitute the headline five-representation study (4 comparisons). E4–E8 constitute the 22-experiment sensitivity matrix. E9 is descriptive only.

## 23.3 Synthetic experiments

14 scenarios × 100 replications = 1,400 runs. Ten canonical regimes (true stability, spatial attenuation, temporal aggregation, sign reversal, sampling density, subset, source dependence, insufficient evidence, missing data, broad coarsening) and four boundary regimes (`Δβ = 0.009`, `Δβ = 0.010`, Student-t(4) noise, near-zero baseline). Every run is also classified at `PROT ∈ {0.005, 0.010, 0.015}` for threshold sensitivity.

Ground truth is **constructed** (`Δβ` is set by the generator), which makes the confusion matrix computable but also means the scenarios are author-chosen.

## 23.4 Acceptance criteria (declared, not post hoc)

| Criterion | Gate |
|---|---|
| Decided accuracy | ≥ 95% |
| Sensitivity | ≥ 95% |
| Specificity | ≥ 90% |
| Precision (unstable) | ≥ 90% |
| Precision (stable) | ≥ 95% |
| Critical false-stable rate | ≤ 5% |
| Attribution consistency | ≥ 95% |
| Inconclusive power gating | ≥ 80% |
| Type-I calibration (seasonal diagnostic) | ≤ 1.5% |
| Replay drift | < 1e-12 |

The type-I gate is **not met** (§24.11).

## 23.5 Reproducibility design

Fixed seeds per harness (`42`, `20260101`, `20261125`), deterministic Politis–White block length, RFC 8785 canonical JSON, SHA-256 composite evidence bundles. **Design intent exceeds demonstrated state:** no replay row exists, and the headline results were not regenerated after the last engine fix.

---

# 24. RESULTS

> **Evidence label.** Every number in this chapter is `REPORTED` from a project report or artifact and transcribed here. None was re-executed for this submission. Where a figure is derived arithmetically from reported components, it is marked *derived*.

## 24.1 Baseline

**Table 4 — Baseline regression estimates (`REP_0`).**

| Quantity | Value | Unit |
|---|---|---|
| Linear trend `β̂₁` | **+0.080738** | °C/yr |
| HAC standard error | 0.025396 | °C/yr |
| 95% HAC CI | [+0.030929, +0.130548] | °C/yr |
| t statistic (H₀: β₁ = 0) | 3.1791 | — |
| p value | 0.001502 | — |
| Annual amplitude | 0.720764 | °C |
| Annual phase | 2.8356 | rad |
| Peak day of year | 166 | day |
| R² | 0.4406 | — |
| RMSE | 0.5832 | °C |
| N | 1,826 | days |
| Cumulative 5-year change | ≈ +0.404 | °C |

The trend is statistically significant and physically plausible for the Bay of Bengal. The annual cycle explains 44% of daily variance, as expected for a monsoon-influenced basin.

## 24.2 Representations and TOST

**Table 5 — Representation estimates and TOST dispositions.**

| Representation | Cadence / grid | Ocean cells | N | Trend (°C/yr) | HAC SE | Δ vs `REP_0` | Δ as % of `PROT` | Comparison SE | 90% TOST CI | max p | Disposition |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---|
| `REP_0` | daily 0.25° | 1,517 | 1,826 | +0.080738 | 0.025396 | — | — | — | — | — | baseline |
| `REP_1` | weekly 0.25° | 1,517 | 262 | +0.079442 | 0.045229 | −0.001296 | 12.96% | 0.079257 (indep.) | [−0.131662, +0.129069] | 0.4563 | **`INCONCLUSIVE`** |
| `REP_2` | monthly 0.25° | 1,517 | 60 | +0.081818 | 0.052714 | +0.001080 | 10.80% | 0.083395 (indep.) | [−0.136093, +0.138252] | 0.4574 | **`INCONCLUSIVE`** |
| `REP_3` | daily 0.50° | 383 | 1,826 | +0.080704 | 0.025391 | −0.000034 | 0.34% | 0.000051 (paired) | [−0.000119, +0.000050] | 0.0 | **`STABLE`** |
| `REP_4` | daily 1.00° | 96 | 1,826 | +0.080748 | 0.025404 | +0.000010 | 0.10% | 0.000093 (paired) | [−0.000143, +0.000163] | 0.0 | **`STABLE`** |

*Derived:* the "% of `PROT`" column is `|Δ| / 0.010 × 100`. Directional reversals: **0/4**.

**Interpretation.** All five point estimates lie in a band of width 0.002376 °C/yr. The two `INCONCLUSIVE` verdicts are caused by uncertainty, not by disagreement: their point estimates differ from the baseline by only 13.0% and 10.8% of the margin, but their confidence intervals are 13.2 and 13.8 times the margin wide. This is the single clearest empirical demonstration in the project.

## 24.3 Figure 1

**Figure 1 — Representation trend deviation from baseline against the ±0.010 °C/yr corridor.**

See `figures/fig1_representation_delta.svg`. The figure plots `Δβ` for the four alternatives on a ±0.012 °C/yr axis with the `PROT` corridor shaded. All four point estimates sit deep inside the corridor; `REP_3` and `REP_4` are visually coincident with zero. **The figure deliberately shows point estimates only.** Confidence intervals for the two cross-cadence comparisons extend far beyond the axis and are given numerically in Table 5; the figure therefore must not be used to infer dispositions.

## 24.4 Temporal windowing

**Figure 2 — Regional trend estimate by temporal window.**

| Window | Trend (°C/yr) | Note |
|---|---:|---|
| Full period 2021–2025 | +0.080738 | baseline |
| Early 2021–2023 | **+0.036615** | less than half the full-period estimate |
| Middle 2021–2024 | **+0.153248** | nearly double |
| Late 2023–2025 | **+0.125943** | 56% above |

The early-vs-late difference is `Δβ = +0.0893 °C/yr` with independent SE 0.0827, `t = 1.08`, `p = 0.28`. **This difference is not statistically significant**, and no acceleration claim is made. The windows overlap in 2023, so they are not independent samples.

## 24.5 RSI and attribution

**Table 6 — Per-representation scores and RSI assembly.**

| Representation | Disposition | `|Δ|` | `r = |Δ|/PROT` | `W₉₀` | `S_k` |
|---|---|---:|---:|---:|---:|
| `REP_1` | `INCONCLUSIVE` | 0.001296 | 0.1296 | 0.131662 | **0.2000** |
| `REP_2` | `INCONCLUSIVE` | 0.001080 | 0.1080 | 0.138252 | **0.2000** |
| `REP_3` | `STABLE` | 0.00003424 | 0.003424 | — | **0.998630** |
| `REP_4` | `STABLE` | 0.00000994 | 0.000994 | — | **0.999602** |

*Derived:* `mean(S_k) = (0.2000 + 0.2000 + 0.998630 + 0.999602) / 4 = 0.599558`. Coverage ratio = 4/4 = 1.0. No reversal, so no cap. **RSI = 0.599558**, band "Representation-Sensitive" (0.40 ≤ RSI < 0.60). The value sits 0.000442 below the "Moderately Stable" boundary; that proximity should be reported rather than rounded to 0.60.

Attribution: temporal `I = 0.001188` (98.17%); spatial `I = 0.00002209` (1.83%).

## 24.6 Synthetic scenarios

**Table 7 — Synthetic scenario outcomes (100 replications each).**

| Scenario | True `Δβ` | Ground truth | Mean `Δβ̂` | `STABLE` | `UNSTABLE` | `INCONC` | Attr. |
|---|---:|---|---:|---:|---:|---:|---:|
| SCEN_01 stable | +0.001 | STABLE | +0.00071 | 100% | 0% | 0% | 100% |
| SCEN_02 spatial attenuation | −0.025 | UNSTABLE | −0.02495 | 0% | 100% | 0% | 100% |
| SCEN_03 temporal aggregation | +0.025 | UNSTABLE | +0.02524 | 0% | 100% | 0% | 100% |
| SCEN_04 sign reversal | −0.050 | REVERSAL | −0.05008 | 0% | 100% | 0% | 100% |
| SCEN_05 sampling density | −0.018 | UNSTABLE | −0.01810 | 0% | 100% | 0% | 100% |
| SCEN_06 observation subset | +0.022 | UNSTABLE | +0.02170 | 0% | 100% | 0% | 100% |
| SCEN_07 source dependence | +0.020 | UNSTABLE | +0.01969 | 0% | 100% | 0% | 100% |
| SCEN_08 insufficient evidence | +0.003 | INCONCLUSIVE | +0.00158 | 0% | 7% | 93% | 100% |
| SCEN_09 missing observations | +0.002 | STABLE | +0.00215 | 100% | 0% | 0% | 100% |
| SCEN_10 broad coarsening | +0.001 | STABLE | +0.00102 | 100% | 0% | 0% | 100% |
| EDGE_01 near boundary | +0.009 | BOUNDARY STABLE | +0.00884 | 20% | 22% | 58% | 100% |
| EDGE_02 exact boundary | +0.010 | BOUNDARY UNSTABLE | +0.01002 | 3% | 52% | 45% | 100% |
| EDGE_03 heavy tails t(4) | +0.002 | STABLE | +0.00190 | 100% | 0% | 0% | 100% |
| EDGE_04 near-zero trend | −0.002 | STABLE | −0.00203 | 100% | 0% | 0% | 100% |

**Figure 3 — Synthetic validation metrics against pre-declared acceptance gates.** See `figures/fig3_synthetic_gates.svg`.

## 24.7 Confusion matrix

**Table 8 — Operational confusion matrix across 1,400 runs.**

|  | Predicted `STABLE` | Predicted `UNSTABLE`/`REVERSAL` | Predicted `INCONCLUSIVE` | Total |
|---|---:|---:|---:|---:|
| Actual `STABLE` | 520 (TN) | 29 (FP) | 151 | 700 |
| Actual `UNSTABLE`/`REVERSAL` | 3 (FN) | 652 (TP) | 45 | 700 |
| **Total** | 523 | 681 | 196 | **1,400** |

## 24.8 Synthetic quality metrics

**Table 9 — Synthetic quality metrics with 95% Wilson intervals.**

| Metric | Definition | Value | 95% Wilson CI | Gate | Result |
|---|---|---:|---|---:|---|
| Decided accuracy | (TP+TN)/(TP+TN+FP+FN) | **97.34%** (1,172/1,204) | [96.27%, 98.11%] | ≥95% | PASS |
| Unconditional accuracy | (TP+TN)/1,400 | **83.71%** (1,172/1,400) *derived* | — | — | reported for completeness |
| Sensitivity | TP/(TP+FN) | 99.54% (652/655) | [98.66%, 99.84%] | ≥95% | PASS |
| Specificity | TN/(TN+FP) | 94.72% (520/549) | [92.52%, 96.30%] | ≥90% | PASS |
| Precision (unstable) | TP/(TP+FP) | 95.74% (652/681) | — | ≥90% | PASS |
| Precision (stable) | TN/(TN+FN) | 99.43% (520/523) | — | ≥95% | PASS |
| Critical false-stable | FN/(TP+FN) | 0.46% (3/655) | [0.16%, 1.34%] | ≤5% | PASS |
| False unstable | FP/(TN+FP) | 5.28% (29/549) | [3.70%, 7.48%] | — | reported |
| Attribution consistency | correct/total | 100% (1,400/1,400) | [99.73%, 100%] | ≥95% | PASS |
| Power gating | INCONC/underpowered | 93% (93/100) | [86.30%, 96.63%] | ≥80% | PASS |
| Reversal detection | — | **withdrawn** | — | ≥95% | **inconsistent between reports** |
| Runtime | wall clock | 98.87 s | — | — | ≈70.6 ms/run *derived* |

**Two mandatory caveats.**

1. *Decided accuracy is conditional on a decision being reached.* Across all 1,400 runs the figure is 83.71%. Both must be reported.
2. *All three false-stable cases occur in EDGE_02, exactly at the margin.* The 0.46% rate therefore does not establish a general false-stable rate; for the 555 non-boundary unstable cases the false-stable count is zero.

## 24.9 Sensitivity matrix

**Table 10 — 22-experiment sensitivity matrix (summary).**

| Dimension | Experiment | Result (°C/yr or metric) | Disposition |
|---|---|---|---|
| Temporal window | 2021–2023 | +0.036615 | **UNSTABLE** vs full period |
| Temporal window | 2021–2024 | +0.153248 | **UNSTABLE** |
| Temporal window | 2023–2025 | +0.125943 | **UNSTABLE** |
| Spatial subdomain | shelf | +0.095845 | **UNSTABLE** (descriptive) |
| Spatial subdomain | deep basin | +0.068220 | **UNSTABLE** (descriptive) |
| Temporal resolution | weekly, monthly | see Table 5 | **INCONCLUSIVE** |
| Sampling density | reduced sampling | `S_k = 0.2000` | **INCONCLUSIVE** |
| Missingness | 5–20% dropout | `S_k = 0.2000` | **INCONCLUSIVE** |
| Observation subset | seasonal subset | `S_k = 0.2000` | **INCONCLUSIVE** |
| Interaction | curated 2-factor | `S_k = 0.2000` | **INCONCLUSIVE** |
| Depth regime | 25/50/100 m | — | **UNSUPPORTED** (`EXP_DEP01`) |

The non-spatial dimensions all return `S_k = 0.2000`, the floor of the `INCONCLUSIVE` bracket: their confidence intervals are so wide relative to `PROT` that `PROT/W₉₀ < 0.40`. This is a power statement, not a stability statement.

## 24.10 Multisource (descriptive)

**Table 11 — ARGO vs OISST colocation (January 2024).**

| Quantity | Value |
|---|---|
| ARGO source | `argo_b12b502e0dbd` (18 floats, 57 profiles) |
| Accepted values | 8,152 of 8,159 |
| Colocated pairs | 294 |
| Distinct dates | 23 |
| Bias (ARGO − OISST) | **+0.0729 °C** |
| RMSE | **0.2595 °C** |
| Formal cross-sensor TOST | **`UNSUPPORTED`** |
| In-domain RAMA | 1 valid of 735 records (734 missing) — unusable |

*Derived context:* the bias (+0.0729 °C) is about 90% of one year's trend increment (+0.0807 °C). A sensor substitution would therefore shift the level by nearly a full year of trend. This is a substantive caution and the main reason the multisource claim is withheld.

## 24.11 Failed and unsupported results (complete list)

| Item | Status | Meaning |
|---|---|---|
| Seasonal type-I calibration, holdout MA(1) θ=+0.40 | **NOT ACCEPTED** — 60/3,982 = 1.5067805% vs 1.5% ceiling (95% Wilson CI ≈ [1.17%, 1.93%]) | Diagnostic gate fails; suspected AR(p≤6) sieve truncation is a hypothesis, not a confirmed cause |
| `EXP_DEP01` depth representation | `UNSUPPORTED` | Correct refusal; no subsurface data |
| Cross-sensor equivalence | `UNSUPPORTED` | One month, 23 dates |
| Replay verification | **not run** — 0 persisted rows | Determinism not demonstrated end-to-end |
| Provenance hash stability | **failed** (`DEF-029A`) | Same inputs, different canonical hash |
| Reversal detection accuracy | **withdrawn** | 100% and 54% reported for the same quantity |
| Results vs current code | **not regenerated** | Drift −3.72e-05 / +6.60e-05 °C/yr (0.37% / 0.66% of `PROT`) |

---

# 25. DISCUSSION

## 25.1 What the results actually show

The strongest result is a **negative-but-informative** one: spatial coarsening from 0.25° to 1.00° does essentially nothing to the regional trend, while weekly and monthly aggregation produce intervals so wide that equivalence cannot be established. Read together, these say: *for this basin, over this period, the trend estimate is robust to the spatial representation and unresolvable in the temporal one.* Neither statement is a statement about the ocean's physical stability; both are statements about the estimator's behaviour.

The second result is the windowing sensitivity: the early three-year trend is 0.0366 °C/yr and the late three-year trend is 0.1259 °C/yr. This is a large difference, but `p = 0.28`. The correct reading is that **short-window linear trends are unstable estimators**, not that warming accelerated.

The third result is that the classifier does not convert low power into stability: SCEN_08 gates 93% of underpowered cases into `INCONCLUSIVE`. That is the behavioural property the project set out to build.

## 25.2 Where the system is genuinely differentiating

Not in any individual statistic. In the **composition**: a declared space, one margin, one baseline, four dispositions, attribution, and an index, all produced by one pipeline and persisted. A researcher using conventional tooling would have to assemble that by hand, and would rarely think to include an explicit undecided category.

## 25.3 Where the claims must be restrained

- **Superiority over conventional practice is not demonstrated.** No fair baseline was executed (§26.4).
- **Reproducibility is asserted, not shown.** Zero replay rows.
- **Multisource robustness is not demonstrated.** One month, `UNSUPPORTED`.
- **RSI is not a validated measure.** It conflates disagreement with ignorance.
- **The classifier's accuracy figures are synthetic** and measured on author-chosen scenarios.

## 25.4 Why the honesty itself is a contribution

The repository preserves a failing calibration gate, records `UNSUPPORTED` rather than guessing, refuses to fabricate depth, and states that the headline results were not regenerated. In a field where sensitivity analyses are often reported only when favourable, that discipline is worth documenting — and it is the reason this report can be defended line by line.

---

# 26. LIMITATIONS

## 26.1 Scientific scope

| # | Limitation | Consequence |
|---|---|---|
| L1 | One region (Bay of Bengal) | No external validity |
| L2 | One product (OISST AVHRR-only) | Product-specific bias and gap-filling not addressed |
| L3 | One variable, one depth (~0.2 m bulk SST) | No subsurface, salinity or flux conclusions |
| L4 | Five years | Too short for climate-trend claims; window instability partly a small-T artifact |
| L5 | One trend model (linear + annual harmonic) | Non-linear trends and regime shifts untested |
| L6 | In-situ record one month, 23 dates | Multisource objective unmet |
| L7 | In-domain RAMA unusable | No buoy corroboration |
| L8 | Depth refused by design | No vertical claims |
| L9 | Margin `PROT = 0.010 °C/yr` is a convention | Conclusions are margin-dependent; the sweep is reported but `0.010` is not physically derived |

## 26.2 Engineering and validation status

**Table 12 — Defect and gate status register.**

| Item | Status | Impact on this submission |
|---|---|---|
| `DEF-014` | Open (boundary handling) | Edge-case behaviour may differ |
| `DEF-018` | Open (coverage pollution) | Coverage-adjusted metrics may be slightly off |
| `DEF-029A` | Open, governance-gated | Provenance hash not reproducible |
| `DEF-041` | Partially remediated | `OCEANX_DATA_DIR` may resolve to production data in some paths |
| `DEF-024`, `DEF-028` | Closed | — |
| `DEF-044` | Documented convention (`+1` day peak-DOY offset) | Not a defect |
| `DEFECT-ISSUE-1.3` | **NOT ACCEPTED** (1.5067805% > 1.5%) | Seasonal diagnostic disclosed as failing |
| `replay_verifications` | 0 rows | Replay claim withheld |
| Results vs current code | Not regenerated | Headline numbers labelled pre-fix |

## 26.3 Metrics and inference

| # | Limitation | Consequence |
|---|---|---|
| L10 | No multiplicity control across 22 experiments | Family-wise error unknown |
| L11 | Overlapping windows treated as independent | Covariance unmodelled; `p = 0.28` is indicative |
| L12 | Reversal noise floor 0.002 °C/yr | "0/4 reversals" partly a floor artifact |
| L13 | No paired CIs reported beyond TOST bounds | Dispositions auditable but marginal cases opaque |
| L14 | `INCONCLUSIVE` rate 14% (196/1,400) in synthetic runs | Abstention is a real cost, not only a virtue |
| L15 | Boundary cases labelled as ground truth | Inflates apparent correctness at the margin |

## 26.4 Baselines

| Baseline | Implemented as an independent system? | Fair? |
|---|---|---|
| A — single fixed-representation OLS | No (simulator-embedded) | Fair for the epistemic claim; answers a different hypothesis |
| B — naive unadjusted two-sample | No (simulator-embedded) | **No.** Ignores pairing where correlation exceeds 0.99; it is constructed to fail |
| Paired-difference (no margin) | Not implemented | — |
| Manual sensitivity analysis | Not implemented | — |
| Attribution-disabled workflow | Not implemented | — |

**Therefore: no comparative-superiority claim is made anywhere in this submission.**

## 26.5 Reproducibility

| # | Limitation |
|---|---|
| L16 | 0 persisted replay verifications |
| L17 | Headline results predate the `temporal.py` end-date fix |
| L18 | Provenance hash changes across identical runs (`DEF-029A`) |
| L19 | Test counts inconsistent between documents (630 vs 812) |
| L20 | Four review archives unreadable in this environment; external review unassessed |
| L21 | On-disk schema reported as v3 vs code v6; unverified |

## 26.6 Documentation

| # | Limitation |
|---|---|
| L22 | No standalone literature review; seven inline citations only |
| L23 | No proposal document, no prior-work document, no presentation in the repository |
| L24 | `docs/project/ARCHITECTURE.md` is stale relative to code (lists implemented components as planned) |
| L25 | `DEFECT-ISSUE-1.3` root cause remains a hypothesis |

---

# 27. SECURITY AND REPRODUCIBILITY

## 27.1 Authentication and authorisation

- API keys are stored as SHA-256 hashes in a server-side registry; raw keys are never persisted.
- Startup is **fail-closed**: if neither `OCEANX_API_KEYS` nor explicit `OCEANX_DEV_MODE=1` is set, the API refuses to start rather than falling back to default credentials in production.
- Roles: `admin`, `researcher`, `auditor`. Destructive or registering operations require `admin` or `researcher`; `auditor` is read-only for those routes.
- Tenant identifiers are format-validated (3–64 characters, alphanumeric plus `-`/`_`) to prevent path traversal.
- Every tenant-scoped database query is filtered by `tenant_id`.

## 27.2 Transport and error handling

- CORS allowlist defaults to local development origins; `*` is rejected when credentialed CORS is enabled.
- Security headers: `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, CSP, HSTS on HTTPS or `/api/` paths.
- Unhandled exceptions return a correlation ID and a generic message; internal paths and stack traces are not exposed. Replay job status is redacted of server filesystem paths before serialisation.
- `Cache-Control: no-store` on API responses.

## 27.3 Data isolation

- Tests must set `OCEANX_DB_PATH`, `OCEANX_ARTIFACT_DIR`, `OCEANX_DATA_DIR`, `OCEANX_CACHE_DIR`, `OCEANX_SOURCES_DIR`; `tests/conftest.py` enforces isolation with `OCEANX_ENFORCE_TEST_ISOLATION=1`.
- **Residual risk:** `DEF-041` is only partially remediated, so some paths can still resolve to the production `data/` directory. The demonstration and reproduction instructions in this package therefore require an explicit isolated data directory (§`06`, §`07`).

## 27.4 Reproducibility status

| Requirement | Status |
|---|---|
| Seeded bootstrap, deterministic block length | Implemented and component-tested |
| Canonical JSON (RFC 8785) hashing | Implemented and component-tested |
| Experiment-level replay record | **Not demonstrated** (0 rows) |
| Results regenerated after last code fix | **No** |
| Provenance hash identical across identical runs | **No** (`DEF-029A`) |
| Environment pinning | Declared in `pyproject.toml`; lockfile not verified |

**Reproducibility claim permitted in this submission:** *"The pipeline is deterministic at component level (seeded resampling, canonical hashing) and its design specifies a replay contract; end-to-end experiment replay was not persisted in the archived database and is therefore not claimed."*

---

# 28. CONCLUSION

## 28.1 What was achieved

OceanX demonstrates that a representation-aware stability audit can be built as a single auditable pipeline, and it produces a coherent, interpretable result on a complete five-year satellite record. The pipeline:

- defines seven canonical representation dimensions and executes four of them end-to-end;
- compares alternatives to a fixed baseline under a declared margin, using paired inference where pairing is valid and a conservative fallback where it is not;
- distinguishes `STABLE`, `UNSTABLE`, `INCONCLUSIVE` and `DIRECTIONAL_REVERSAL`, and never coerces the undecided class;
- reports a bounded index (`RSI = 0.599558`) and a dimension-level attribution (98.17% temporal / 1.83% spatial);
- refuses to fabricate depth structure and refuses to declare cross-sensor equivalence on one month of data.

## 28.2 Evidence status summary

**Table 13 — Claims by validation status.**

| Status | Count | Representative claims |
|---|---:|---|
| IMPLEMENTED (highest status) | 6 | Seven-dimension taxonomy; partial window; executable subdomain; schema-only source composition; depth refusal; frontend presentational |
| TESTED (highest status) | 12 | Seeded PMBB; RFC 8785 canonicalisation; cadence routing; RSI definition; API/RBAC; workflow |
| EMPIRICALLY_DEMONSTRATED | 20 | Baseline trend; spatial invariance; cadence undecidability; windowing sensitivity; RSI; attribution; synthetic accuracy; calibration failure; ARGO bias |
| SCIENTIFICALLY_VALIDATED | **0** | — |
| NOT_SUPPORTED | 12 | Multisource robustness; reproducibility; reversal detection; RSI validity; production readiness; methodological novelty |
| **Total** | **50** | |

## 28.3 What remains scientifically unvalidated

1. Multisource stability analysis (objective O8).
2. Experiment-level replay and provenance identity.
3. Reversal detection (metric contradictory).
4. External validity beyond one region, product and period.
5. Validity of RSI as a measure.
6. Seasonal type-I calibration (gate fails).
7. Comparative advantage over conventional or manual practice (no fair baseline).

## 28.4 Final statement

The defensible contribution of this project is a **working, honest, auditable integration** of established statistical tools into a representation-aware stability-testing workflow, evaluated on one satellite record, with its failures disclosed. It is a credible software-and-methodology mini-project. It is not a validated oceanographic discovery, not a new statistical method, and not a demonstrated multisource system — and this report does not claim otherwise.

---

# 29. FUTURE WORK

| # | Item | Rationale | Prerequisite |
|---|---|---|---|
| F1 | Regenerate all headline results with current code and persist replay rows | Closes the two highest-severity validity threats | Runtime access; no governance gate |
| F2 | Governance-approved split of `scientific_provenance_sha256` from `execution_lineage_sha256` | Fixes `DEF-029A` | Explicit approval |
| F3 | Reconcile the reversal metric into a single definition | Removes an internal contradiction | None |
| F4 | Implement a fair baseline suite (paired difference; manual sensitivity; attribution-off) | Enables a superiority claim, if one exists | Engineering |
| F5 | Extend to ≥ 20 years for cadence power | Monthly equivalence becomes testable | Data acquisition |
| F6 | Multi-year QC'd ARGO/RAMA ingestion with objective-analysis mapping | Instantiates the multisource objective | Data + implementation |
| F7 | Second region and second product holdout | External validity | Data + runtime |
| F8 | Resolve `DEFECT-ISSUE-1.3` sieve truncation | Enables the seasonal diagnostic | Approved investigation |
| F9 | Formal validation study of RSI (separate axes for disagreement vs ignorance) | Makes the index interpretable | Design + data |
| F10 | Pre-register the next study's gates | Removes analyst degrees of freedom | Process |
| F11 | Implement `temporal_window` and `source_composition` end-to-end; regenerate headline subdomain results through the product pipeline | Closes the remaining capability gap and aligns Phase 7.3 subdomain evidence with the executable path | Engineering |

---

# 30. REFERENCES

> **Provenance of this list.** These seven references are the complete set located in the repository (inline citations in `README.md` §5, the methodology documents, and the phase reports). No reference has been invented or added from memory. Bibliographic details below are the standard, minimal identifying information; the student should verify page numbers and DOIs against the cited works before final submission.

1. Newey, W. K., & West, K. D. (1987). A simple, positive semi-definite, heteroskedasticity and autocorrelation consistent covariance matrix. *Econometrica*, 55(3), 703–708.
2. Künsch, H. R. (1989). The jackknife and the bootstrap for general stationary observations. *The Annals of Statistics*, 17(3), 1217–1241.
3. Liu, R. Y., & Singh, K. (1992). Moving blocks jackknife and bootstrap capture weak dependence. In *Exploring the Limits of Bootstrap* (pp. 225–248). Wiley.
4. Politis, D. N., & White, H. (2004). Automatic block-length selection for the dependent bootstrap. *Econometric Reviews*, 23(1), 53–70.
5. Patton, A., Politis, D. N., & White, H. (2009). Correction to "Automatic block-length selection for the dependent bootstrap". *Econometric Reviews*, 28(4), 372–375.
6. Schuirmann, D. J. (1987). A comparison of the two one-sided tests procedure and the power approach for assessing the equivalence of average bioavailability. *Journal of Pharmacokinetics and Biopharmaceutics*, 15(6), 657–680.
7. Saunders, P. M., & Fofonoff, N. P. (1976). An oceanographic anomaly. *Deep-Sea Research*, 23, 109–111.

### Dataset and software (identification, not bibliographic citation)

- **NOAA OISST v2.1 AVHRR-only**, daily 0.25° sea surface temperature, accessed as 1,826 daily NetCDF files for 2021-01-01 → 2025-12-31. No bibliographic entry for this product exists in the repository; the student should add the official product citation before submission.
- **OceanX 0.5.0**, MIT licence, repository HEAD `cb12426`.
- NumPy, SciPy, pandas, xarray, netCDF4, FastAPI, Uvicorn, Pydantic, rfc8785, React, TypeScript, Vite, TanStack Query/Router, Plotly, Zod, pytest, Vitest, Playwright, oxlint.

---

# 31. APPENDICES

## 31.1 Appendix A — Frozen configuration quick reference

```
Region           5.0–15.0 N, 80.0–90.0 E
Grid             40 x 40 = 1,600 cells; 1,517 ocean; 83 land
Effective area   1,152,651.66 km2
Period           2021-01-01 .. 2025-12-31 (1,826 days)
Model            beta0 + beta1 t + beta2 cos(wt) + beta3 sin(wt)
Omega            2*pi/365.25 rad/day
Covariance       Newey-West HAC, Bartlett kernel
Bootstrap        synchronized paired moving-block, Politis-White length
Routing          se_choice = auto (paired same-cadence / independent cross-cadence)
Margin           PROT = +/- 0.010 degC/yr
Test             Schuirmann TOST, alpha = 0.05, 90% CI
Statuses         STABLE | UNSTABLE | INCONCLUSIVE | DIRECTIONAL_REVERSAL | INVALID
RSI              Option A, [0,1], reversal cap 0.30
Noise floor      0.002 degC/yr
Schema version   6
```

## 31.2 Appendix B — Result provenance table

| Result | Source artifact | Label |
|---|---|---|
| Baseline estimates | `PHASE_4C_SCIENTIFIC_DEMONSTRATION_REPORT.md` §4 | `REPORTED` |
| Representation estimates | `PHASE_4C` §5 | `REPORTED` |
| TOST dispositions | `PHASE_4C` §6 | `REPORTED` |
| RSI assembly | `PHASE_4C` §8 | `REPORTED` + *derived* mean check |
| Attribution | `PHASE_4C` §9 | `REPORTED` |
| Sensitivity matrix | `archive/remediation_reports/PHASE_7_3_REPRESENTATION_SENSITIVITY_REPORT.md` | `REPORTED` |
| Synthetic results | `archive/remediation_reports/PHASE_7_2_SYNTHETIC_BENCHMARK_REPORT.md` | `REPORTED` |
| Synthetic CIs | `archive/remediation_reports/PHASE_7_5_FINAL_SCIENTIFIC_EVALUATION.md` §4 | `REPORTED` |
| ARGO/RAMA | `PHASE_4C` §11 | `REPORTED` |
| Calibration failure | `docs/remediation/reproducibility/T2-CALIBRATION-GATE-REPRODUCTION.summary.md` | `REPORTED` |
| Defect status | `submission/09_PROJECT_STATUS_SUMMARY.md` | `REPORTED` |
| Dimension capabilities | `oceanx_engine/representation/dimensions.py` | **`VERIFIED IN CODE`** |
| Lifecycle FSM | `oceanx_engine/orchestration/lifecycle.py` | **`VERIFIED IN CODE`** |
| RSI constants | `oceanx_engine/analysis/rsi.py` | **`VERIFIED IN CODE`** |
| Auth model | `oceanx/api/security/auth.py` | **`VERIFIED IN CODE`** |
| API surface | `oceanx/api/main.py`, `oceanx/api/routes/*.py` | **`VERIFIED IN CODE`** |

## 31.3 Appendix C — Figure export notes

Figures 4–7 are Mermaid source blocks. An exported vector version of Figure 4 is provided at `figures/architecture_high_level.svg` (it is also the figure used on slide 6 of `02`). For a print submission, export Figures 5–7 with any Mermaid CLI or a Mermaid-capable Markdown renderer, or redraw them in a vector tool. Figures 1–3 are already vector SVG and require no export step. No screenshot is included in this report because no runtime environment was available to capture one; the demonstration script (`06`) specifies exactly which screens to capture live.

## 31.4 Appendix D — Package contents

| File | Contents |
|---|---|
| `01_FINAL_PROJECT_REPORT.md` | This report |
| `02_FINAL_PRESENTATION.md` | 21-slide deck source (title + 20 numbered) + speaker notes + setup appendix |
| `03_EXECUTIVE_SUMMARY.md` | Two-page executive summary |
| `04_SYSTEM_ARCHITECTURE.md` | Thirteen Mermaid diagrams with source traceability |
| `05_EXPERIMENTAL_RESULTS_APPENDIX.md` | Full results package with captions and units |
| `06_DEMONSTRATION_SCRIPT.md` | Twelve-step live demonstration with recovery actions |
| `07_REPRODUCIBILITY_GUIDE.md` | Setup, run, test, benchmark, reproduce |
| `08_CLAIMS_TO_EVIDENCE_MATRIX.md` | 50 claims with status and publishability |
| `09_PROJECT_STATUS_SUMMARY.md` | One-page status and acceptance checklist |
| `figures/` | Three vector figures |
