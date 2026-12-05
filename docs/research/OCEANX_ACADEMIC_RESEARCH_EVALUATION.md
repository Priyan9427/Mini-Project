# OCEANX — ACADEMIC RESEARCH EVALUATION AND EXPERIMENTAL VALIDATION

**Document ID:** `DOC-EVAL-ACADEMIC-RESEARCH-2026-12-02`
**Evaluation date:** 2026-12-02
**Subject:** OceanX V2.0.0 — *Representation-Aware Stability Analysis of Multisource Ocean Evidence*
**Repository:** OceanX repository (path-independent)
**Git HEAD:** `cb12426d4e00b2627983896b0c7d8dbac178c24b` (`main`)
**Evaluation mode:** Static document-and-code audit. No experiment was re-executed for this report.
**Commit policy:** Read-only. 0 commits, 0 pushes, 0 staging, 0 working-tree modification other than the creation of this file.

---

## Evidence legend used throughout

| Label | Meaning |
|---|---|
| `VERIFIED IN CODE` | Read directly from the current source file at HEAD, in this session. |
| `VERIFIED BY TEST` | A test run in **this** session produced the stated result. |
| `REPORTED` | Stated in a repository document, result file, or summary. **Not** re-executed here. |
| `INFERRED` | Arithmetic or logic derived from `REPORTED`/`VERIFIED` inputs; derivation shown. |
| `UNKNOWN` | Not determined; stated as unknown rather than guessed. |

> **Critical disclosure.** Every numerical scientific result in this report is `REPORTED`. No `pytest`, `vitest`, `npm`, `python`, or Playwright command could be executed in this environment: the harness permission policy returns `permission.rejected` for all shell invocations. Therefore **this document contains zero `VERIFIED BY TEST` claims**, and any statement that a result "passes" refers only to what the repository asserts. Where arithmetic can be checked from reported components, it is labelled `INFERRED` and the computation is shown.

---

## 0. EVALUATION BASIS — SOURCE AUDIT, RECONCILIATION AND STOP-CONDITION LEDGER (PHASE 0)

### 0.1 Why this section exists first

The mission required reading the original proposal, review report, executive summary, prior-work document, presentation, literature references, methodology documentation, and experimental reports — and stating explicitly when a source is unavailable rather than inventing it. This section performs that audit before any scientific claim is made.

### 0.2 Source inventory

| Requested material | Located in repository? | Actual artifact | Status |
|---|---|---|---|
| **Original proposal** | **No** | No proposal document exists. `docs/project/PROJECT_OVERVIEW.md` (v2.0.0, 2026-11-16, `AUTHORITATIVE`) functions as the research charter: official research title, pilot domain, and the IS / IS-NOT boundary definition. | **Substitute only.** The pre-project proposal that preceded the charter is **UNKNOWN / not in repository**. |
| **Review report** | **Partial** | No standalone review report in the published tree. Four external review archives were referenced during this evaluation (`OCEANX_INDEPENDENT_REVIEW_PACKAGE.zip`, `OceanX_Second_Independent_Review.zip`, `OceanX_Independent_Review.zip`, `OceanX_Final_Remediation_Review.zip`) but are not included here. In-repo substitute: `archive/remediation_reports/PHASE_7_5_FINAL_SCIENTIFIC_EVALUATION.md` (self-described independent evaluation board). | **Substitutes only.** External reviewer verdicts inside the zips are **UNKNOWN**. |
| **Executive summary** | **Yes** (distributed) | No single document. Distributed across `README.md`, `PROJECT_OVERVIEW.md` §1, `PHASE_4C_SCIENTIFIC_DEMONSTRATION_REPORT.md`, `archive/remediation_reports/PHASE_7_5_FINAL_SCIENTIFIC_EVALUATION.md` §1. | Reconstructed from four sources; any divergence between them is reported in §0.5. |
| **Prior-work document** | **No** | No related-work or literature-review document exists. Citations are embedded inline in reports only: Newey & West (1987), Politis & White (2004), Patton/Politis/White (2009), Schuirmann (1987), Künsch (1989), Liu & Singh (1992), Saunders & Fofonoff (1976). | **Absent.** No systematic prior-work positioning exists. This is a substantive gap for an academic submission (§12, §15). |
| **Presentation** | **No** | `glob **/*.{pptx,ppt,pdf,docx,doc,tex,odp}` returned **no files**. No research slide deck exists in the research artifact set; the submission package contains a separate presentation source. | **Absent.** Must not be described as if it existed. |
| **Literature references** | **Partial** | Embedded citations only (seven references above), plus benchmark tables naming Bartlett kernel, HAC, MBB, TOST. No bibliography file, no BibTeX. | **Insufficient** for a methods paper; adequate for a software paper. |
| **Methodology documentation** | **Yes** | `docs/project/SCIENTIFIC_METHODOLOGY.md`, `docs/decisions/SCIENTIFIC_DECISIONS*` (SDR series), `docs/project/ARCHITECTURE.md`. | `REPORTED`; the governed constants (`PROT`, Model A, Method A, RSI Option A) are stated in `SCIENTIFIC_METHODOLOGY.md`. |
| **Experimental reports** | **Yes** | `PHASE_4C_SCIENTIFIC_DEMONSTRATION_REPORT.md`; `archive/remediation_reports/PHASE_7_{2,3,5}*`; `docs/remediation/PHASE_7_4_MULTISOURCE_RESULTS.json`; `docs/remediation/reproducibility/T1-*/T2-*`; `docs/remediation/evidence/`. | `REPORTED`; partial independent re-derivation possible (§7.5, §9). |

**Consequence for the evaluation.** Three of the eight requested Phase 0 sources (proposal, prior-work document, presentation) are **absent**, and one (review report) is **sealed inside unreadable archives**. This evaluation therefore reconstructs the research intent from the charter plus the decision records, and flags that reconstruction as `INFERRED` wherever the charter is silent. It does **not** claim to evaluate the original proposal's claims.

### 0.3 Objective → method → implementation → capability → result

| Layer | Content | Evidence |
|---|---|---|
| **Stated objective** | Determine whether a scientific finding remains stable under multiple scientifically reasonable representations of heterogeneous ocean observations. | `REPORTED` — `PROJECT_OVERVIEW.md` §1 (title + charter). |
| **Proposed methodology** | Generate controlled alternative representations; compute paired trend inference; test equivalence with TOST against a fixed margin; attribute instability to representation dimensions; summarize with an index; expose via API/UI. | `REPORTED` — `PROJECT_OVERVIEW.md`, `SCIENTIFIC_DECISIONS` SDR-006 (PROT), SDR-008 (RSI Option A). |
| **Implemented platform** | Python engine (`oceanx/oceanx_engine/`) + FastAPI + SQLite(WAL) + React 19 SPA. Single Mathematical Authority: all statistics in `oceanx_engine`. | `VERIFIED IN CODE` — module tree, `docs/project/ARCHITECTURE.md`. |
| **Executable capability** | Representation generation (cadence, coarsening, window, sampling, missingness, subsets), harmonic OLS via QR, Newey–West HAC, Politis–White block selection, synchronized paired MBB, Schuirmann TOST with `se_choice="auto"`, directional reversal check, classification, RSI, attribution, provenance hashing, replay verification. **Depth representation deliberately refuses to manufacture subsurface data from skin SST.** | `VERIFIED IN CODE` — `analysis/stability.py`, `analysis/rsi.py`, `analysis/bootstrap.py`, `analysis/paired.py`, `preprocessing/temporal.py`; `REPORTED` — `T1-DEPTH-UNSUPPORTED.summary.md`. |
| **Actual empirical results** | Bay of Bengal 5-year NOAA OISST: trend `+0.080738 °C/yr`, HAC SE `0.025396`, `t=3.1791`, `p=0.001502`, `R²=0.4406`, `N=1826`. Five representations, four comparisons: 2 `STABLE`, 2 `INCONCLUSIVE`, 0 reversals, `RSI=0.599558`. 22-experiment sensitivity matrix. 1,400-run synthetic benchmark. One-month ARGO colocation only. | `REPORTED` — `PHASE_4C`, `PHASE_7_3`, `PHASE_7_2`. |

### 0.4 Stop-condition ledger (mission §STOP CONDITIONS)

| Stop condition | Triggered? | Basis |
|---|---|---|
| Original research materials cannot be accessed | **Partially** | Proposal, prior-work document and presentation do not exist in the repository; four review archives are unreadable. Charter + decision records used as substitute, with the substitution disclosed. **Evaluation proceeds as a partial reconstruction, not a full proposal-vs-outcome audit.** |
| Data provenance cannot be established | **No, with a caveat** | NOAA OISST v2.1 AVHRR-only is a citable public product; 1,826/1,826 daily files `REPORTED` present. ARGO/BOBOA/RAMA source `.nc` files were `VERIFIED` present on disk by `glob` (`data/sources/argo/*.nc` ×3, `data/sources/rama/*.nc` ×2), but their **contents were not opened** — variable names, QC flags and units are `UNKNOWN` to this evaluation. |
| A case study lacks defensible comparability | **Partially** | The ARGO↔NOAA colocation covers 294 pairs over 23 dates in one month, with a `+0.0729 °C` level bias and `0.2595 °C` RMSE. Formal cross-sensor TOST is `UNSUPPORTED`. Retained as a **descriptive** case only; no equivalence claim is made (§6.5). |
| Required experiments cannot be reproduced | **Yes — partly** | `replay_verifications` holds **0** rows; `submission/09_PROJECT_STATUS_SUMMARY.md` records that results were **not re-executed** for the submission package after the `temporal.py` end-date fix; all runtime reproduction is blocked by host permission policy. Reproducibility is therefore **asserted, not demonstrated, in this evaluation**. |
| Research claims exceed actual evidence | **Yes — in the source documents** | Several source documents overstate: `PHASE_7_5` labels the full 14-step replay "bit-for-bit" while the DB has 0 replay rows; the title claims "Multisource" while in-domain in-situ evidence is one month of ARGO; the seasonal calibration gate remains **NOT ACCEPTED**. These are logged in §14, not silently propagated. |
| A proposed baseline cannot be evaluated fairly | **Yes** | No independently executed baseline system exists. The two baselines are simulator-embedded comparators inside the same harness, and Baseline B is a deliberately weak construction. Declared in §5.5. |

**Net effect.** Four of six stop conditions are triggered at least partially. The honest response is **not** to abort the whole evaluation, but to downgrade it: this document evaluates what the *implemented, reported* system supports, and states in every section what it cannot support. No finding here should be read as an independent replication.

### 0.5 Reconciliation of contradicting source documents

The repository contains genuinely contradictory statements. They are recorded, not resolved by preference.

| # | Contradiction | Resolution adopted in this evaluation |
|---|---|---|
| 1 | `PHASE_7_5` (2026-11-22): "zero raw ARGO profiling NetCDFs or RAMA buoy files are present on disk", in-situ ingestion `0.00% (0 files)`. `PHASE_4C` (2026-11-28): genuine ingestion of ARGO + BOBOA + RAMA, with source IDs. `glob` confirms 3 ARGO `.nc` and 2 RAMA `.nc` on disk. | **Later evidence wins for existence.** In-situ data exists; the *empirical cross-sensor equivalence claim* remains `UNSUPPORTED`. `PHASE_7_5` describes a state superseded within six days. |
| 2 | `PHASE_7_3` / `PHASE_4C` share `REP_0` = `+0.080738`, but `PHASE_7_2` §1 and §3 of `PHASE_7_5` quote `+0.08074` and `RSI 0.5996`; `PHASE_4C` quotes `RSI 0.599558`. | Rounding only. Values are consistent to the reported precision; no conflict. |
| 3 | Historical internal status notes (no longer published) reported "630 passed, 1 skipped" in one place and "812 collected" in another. | Both `REPORTED`, neither current. Test counts are **UNKNOWN** now. |
| 4 | `PHASE_7_5`: "Deterministic Replay Match 100.00%, bit-for-bit." `submission/09_PROJECT_STATUS_SUMMARY.md`: `replay_verifications` = **0 rows**. | **Unresolved.** A replay cannot be bit-for-bit verified if no replay row exists. The replay claim is treated as `UNSUPPORTED` (§14). |
| 5 | `PHASE_4C` header: `NOT APPROVED — BLOCKED PENDING P0-D`. `temporal.py` now implements half-open inclusive slicing. | The **code** defect is fixed (`VERIFIED IN CODE`, lines 55–83). The **scientific gate** is not re-run, so approval status is `UNKNOWN`, not "passed". |
| 6 | `PHASE_7_5` §4: "Conclusion Reversal Detection 100.00% (100/100)". `PHASE_7_2` §3: `SCEN_04` reversal rate **54.0%**. | **Unresolved internal inconsistency.** Two different quantities are being labelled the same way. Treated as a reporting defect (§7.5.2, §10.1). |

---

## 1. RESEARCH CONTRIBUTION STATEMENT

### 1.1 The research problem

A single oceanographic dataset admits many defensible analytical representations: native daily `0.25°` grid, weekly or monthly cadence, coarsened `1°`/`2°` cells, early/middle/late time windows, shelf versus deep-basin subdomains, sampled or masked subsets. Conventional practice fixes one representation, fits one model, and reports one `p`-value. That `p`-value answers *"is the trend distinguishable from zero?"* and says nothing about *"would the conclusion survive a different, equally defensible representation?"*

The problem OceanX addresses is real and separately documented in the climate literature as specification/scale sensitivity. It is **not** a new problem.

### 1.2 What is established and must not be claimed as OceanX novelty

| Component | Status | Note |
|---|---|---|
| Newey–West HAC covariance | Established (1987) | Used as the serial-correlation-robust SE. |
| Politis–White automatic block-length selection | Established (2004); Patton–Politis–White (2009) | Used to choose MBB block length from the data. |
| Moving-block bootstrap / synchronized paired MBB | Established (Künsch 1989; Liu & Singh 1992) | The *synchronization* of resampling indices across paired series is a standard paired-bootstrap device. |
| QR-based OLS | Established numerical linear algebra | Implementation detail, not a contribution. |
| Schuirmann TOST and TOST↔CI duality | Established (1987) | OceanX *applies* it to representation pairs. |
| Harmonic annual-cycle regression | Established | Model A: `y = β₀ + β₁t + β₂cos ωt + β₃sin ωt`. |
| Equivalence-margin reasoning | Established (clinical/regulatory statistics) | The choice `PROT = ±0.010 °C/yr` is a *convention of this project* (SDR-006), not a derived constant. |
| Sensitivity analysis as a concept | Established | Multi-model, multi-resolution, multi-parameter ensembles are decades old. |
| Data fusion / multisensor merging | Established | OISST itself is a fusion product. |
| Automated reasoning / agent orchestration | Established | OceanX uses no novel AI reasoning method; the LLM layer, where present, is orchestration glue. |
| Representation Stability Index (RSI) | **A constructed composite index** | OceanX-specific *operationalization*, not a new statistical estimand. Its weights and cap are conventions (SDR-008). |

### 1.3 What OceanX actually contributes

A **single, closed, auditable loop** that turns a well-known statistical question into a repeatable pipeline:

1. **Declared representation space** — the set of alternative representations is generated from the baseline by typed, parameterized transforms, each tagged with the dimension it perturbs.
2. **Paired inference under a *fixed* equivalence corridor** — every alternative is compared to the *same* baseline under the *same* `PROT`, with uncertainty routing (`se_choice="auto"`: paired MBB SE for same-cadence, independent SE for cross-cadence).
3. **Explicit four-way disposition** — `STABLE` / `UNSTABLE` / `INCONCLUSIVE` / `DIRECTIONAL_REVERSAL`, with `INCONCLUSIVE` as a first-class, *reported* outcome rather than a silent non-result.
4. **Dimension attribution** — instability is mapped back to the transform that caused it, producing a decomposition rather than a scalar.
5. **Aggregate index** — `RSI ∈ [0,1]`, coverage-adjusted mean `S_k`, capped at `0.30` on directional reversal.
6. **Provenance and replay contract** — canonical JSON (RFC 8785), composite SHA-256 evidence bundles, replay verification records.
7. **Fail-closed refusal** — depth representation refuses to synthesize subsurface structure from skin SST (`T1-DEPTH-UNSUPPORTED`); cross-cadence uncertainty falls back to a conservative rule rather than an unverified covariance model.

The contribution is therefore **systems-level integration and operationalization of a controlled representation-aware stability-testing workflow** — plus one genuinely distinctive *design* choice worth naming: **treating `INCONCLUSIVE` as a reported scientific outcome that gates interpretation**, rather than collapsing "cannot decide" into "no difference" or "no effect".

### 1.4 Intended versus demonstrated

| Element | Intended (charter) | Demonstrated | Gap |
|---|---|---|---|
| Representation-aware stability testing on real satellite SST | Core | **Demonstrated** on 1 region, 1 variable, 1 product, 5 years, 22 representations | Single-region; single-product |
| Dimension attribution | Core | **Demonstrated** structurally (100% synthetic mapping consistency) and on real data (98.17% temporal / 1.83% spatial) | Attribution is a variance/impact decomposition, not causal identification |
| Multisource robustness | In the title | **Not demonstrated.** One month of ARGO colocation (`n=294` pairs, 23 dates); in-domain RAMA effectively unusable (1 valid of 734 field values in `boboa`); cross-sensor TOST `UNSUPPORTED` | The "Multisource" half of the title is aspirational |
| Depth / vertical structure | Implied by "ocean evidence" | **Refused by design** (`DepthRepresentationGenerator`) | Correct refusal, but it means subsurface claims are out of scope |
| Reproducible replay | Core | **Asserted, not demonstrated.** 0 replay rows persisted; results not regenerated after `temporal.py` fix | Reproducibility is the weakest demonstrated pillar |
| Sequential/seasonal calibration | Diagnostic gate | **Failed gate**, retained openly: `60/3982 = 1.5067805%` vs `1.5%` ceiling | Not accepted; not hidden |

### 1.5 Contribution statement (one sentence, with its scope conditions)

> OceanX demonstrates that a **typed representation-generation space, a fixed-margin paired equivalence test, an explicit `INCONCLUSIVE` class, and dimension-level attribution can be composed into a working, auditable pipeline** that produces materially more cautious and more informative conclusions than a single fixed-representation analysis — **for one satellite SST product, one region, one five-year period, and one linear-trend estimand**, and only to the extent that its reported results can be trusted, which this evaluation could not independently re-execute.

---

## 2. RESEARCH QUESTIONS

The mission allowed five candidate questions and required dropping any the system cannot actually evaluate. Retained questions are those with an executed experiment behind them.

### 2.1 Retained

| ID | Question | Evaluable with executed evidence? | Evidence source | Status |
|---|---|---|---|---|
| **RQ1** | How often do scientific conclusions remain unchanged under supported representation variations? | **Yes** | 22-experiment matrix; 4 TOST comparisons; 1 control-free repetition of `REP_0` | **Partially answered** (4 comparisons; all within `PROT` in point estimate; 2 decided `STABLE`, 2 `INCONCLUSIVE`) |
| **RQ2** | Which representation dimensions produce the greatest conclusion sensitivity? | **Yes** | 22-experiment matrix + attribution decomposition | **Answered for this dataset** (temporal windowing dominates; spatial coarsening nearly inert) |
| **RQ3** | Can OceanX identify representation changes associated with weakening, disappearance, or reversal? | **Yes** | 22-experiment matrix (`EXP_DEP01` `UNSUPPORTED`; windows `UNSTABLE`/`INCONCLUSIVE`), reversal check, synthetic SCEN_04 | **Partially answered** — detection *within the declared space* works; 0 real reversals observed, so real-data reversal detection is untested |
| **RQ4** | How do uncertainty and power affect the ability to establish equivalence across representations? | **Yes** | Monthly-cadence HAC SE ≈ `0.053 °C/yr` vs `PROT = 0.010`; SCEN_08 power gating 93%; 95% Wilson CIs | **Answered** — power, not trend difference, is the binding constraint |
| **RQ5** | Where does multisource evidence strengthen or weaken the robustness of a conclusion? | **Only descriptively** | ARGO colocation bias `+0.0729 °C`, RMSE `0.2595 °C`, 294 pairs/23 dates; cross-sensor TOST `UNSUPPORTED`; out-of-domain RAMA | **Not answered**; downgraded to a descriptive sub-question (§6.5) |

### 2.2 Dropped, with reasons

| Candidate question | Why dropped |
|---|---|
| Does depth representation change the conclusion? | The system **refuses** to manufacture depth from skin SST (`T1-DEPTH-UNSUPPORTED`). No empirical depth experiment exists. Dropping is correct; refusing to drop would be the defect. |
| Is the seasonal diagnostic statistically calibrated? | It is a *diagnostic harness validation* question, not a research question about ocean evidence — and its gate **fails** at `1.5068%`. It is reported as a validity threat (§9.7), not as an RQ. |
| Does the framework generalize to other regions/products? | No second region or product was executed. Unfalsifiable here. |
| Does representation instability indicate a physical process? | Requires causal design. OceanX produces a **descriptive decomposition only**. Retained as an explicit *non-claim* (§9.6). |
| Does automated representation search outperform expert-chosen representations? | No representation-search component and no expert comparator exist. |
| Does data fusion improve stability? | No fusion experiment; OISST is a single fused product, not a fusion of OceanX's own sources. |

### 2.3 Wording discipline

RQ1 is **not** "how often are conclusions *stable*?" in a population sense. With `n = 4` comparisons in one region, the only defensible statement is a **census of four comparisons**, not a rate estimate. Reporting it as a rate (e.g., "50% of representations are stable") would be a category error; §8.4 keeps it as a count.

---

## 3. EXPERIMENTAL DESIGN

### 3.1 Common skeleton

All real-data studies share one design:

- **Dataset:** NOAA OISST v2.1 AVHRR-only, daily bulk SST at ~0.2 m.
- **Domain:** Bay of Bengal, `5–15°N`, `80–90°E`, `0.25°` grid, `40 × 40 = 1600` cells, **1,517 ocean**, **83 land**, `A_eff = 1,152,651.66 km²`.
- **Period:** `2021-01-01 → 2025-12-31`, `1,826` daily files.
- **Model:** Model A — `y = β₀ + β₁t + β₂cos ωt + β₃sin ωt`, fitted by QR-OLS, `ω = 2π/365.25`.
- **Uncertainty:** Newey–West HAC; Method A with `se_choice="auto"` (paired PMBB for same-cadence, independent SE across cadence).
- **Decision rule:** Schuirmann TOST, `α = 0.05`, `PROT = ±0.010 °C/yr`; 90% CI must lie entirely inside `[−PROT, +PROT]` for `STABLE`.
- **Disposition:** `STABLE` / `UNSTABLE` / `INCONCLUSIVE` / `DIRECTIONAL_REVERSAL` (`INVALID` on non-finite input).
- **Aggregate:** RSI Option A, coverage-adjusted mean `S_k`, reversal cap `0.30`.
- **Attribution:** dimension-tagged transforms → impact decomposition.

### 3.2 Per-question design

| Field | RQ1 | RQ2 | RQ3 | RQ4 | RQ5 |
|---|---|---|---|---|---|
| **Hypothesis** | Most same-estimand representations agree within `PROT` | Temporal windowing perturbs the trend more than spatial coarsening | Window/subset changes can cross `PROT` and, in principle, flip sign | Cross-cadence comparisons are power-limited, not trend-limited | In-situ data can corroborate the satellite trend within `PROT` |
| **Dataset** | OISST v2.1 | OISST v2.1 | OISST v2.1 | OISST v2.1 + synthetic | OISST + ARGO + BOBOA/RAMA |
| **Source** | `data/cache/` | `data/cache/` | `data/cache/` | `data/cache/`, synthetic generator | `data/sources/argo/`, `data/sources/rama/` |
| **Domain** | BoB `5–15N/80–90E` | same | same | same | same + `8.0°S 65.0°E` out-of-domain RAMA |
| **Period** | 2021–2025 | 2021–2025 (windows 2021–23, 2021–24, 2023–25) | same | 2021–2025 | ARGO: 2024-01; BOBOA: 2021-01-01→04-04 |
| **Dimensions** | cadence, coarsening, sampling, missingness, subsets | + windowing, subbasin | + windowing, subbasin | cadence (power) | source |
| **Baseline** | `REP_0` native daily `0.25°` | `REP_0` | `REP_0` | `REP_0` | OISST colocated |
| **Controlled change** | one transform per run | one transform per run | one transform per run | cadence only | sensor only |
| **Method** | TOST + HAC/PMBB | TOST + attribution | TOST + reversal check | analytic power + TOST | descriptive bias/RMSE + TOST |
| **Metric** | status per comparison; RSI | `S_k`, `Δβ`, attribution share | status + reversal flag | SE, CI half-width, inconclusive rate | bias, RMSE, `n`, TOST status |
| **Acceptance** | 90% CI ⊂ `[−PROT, PROT]` | monotone `S_k` response | reversal flagged, not suppressed | inconclusive when CI exceeds `PROT` | equivalent within `PROT` with adequate `n` |
| **Reproducibility** | fixed seed 42, PMBB; replay record | same | same | same | same |
| **Limitation** | `n=4` comparisons | single region | no real reversal observed | single cadence ladder | one month, one sensor, level bias |

### 3.3 Real-data versus synthetic separation (hard boundary)

| Experiment class | What it may be used to claim | What it may **not** be used to claim |
|---|---|---|
| **Real-data** (`PHASE_4C`, `PHASE_7_3`, `T2-REPRESENTATION-MATRIX`) | Empirical statements about Bay of Bengal SST 2021–2025 in this product | Nothing about method accuracy, calibration, or power — no ground truth exists |
| **Synthetic** (`PHASE_7_2`, 1,400 runs; calibration gate) | Behaviour of the *estimator* against a known `Δβ` under stated generative assumptions | **Any** oceanographic finding. Synthetic scenarios are not observations. |
| **Analytical stress tests** (`PHASE_7_4` pre-`PHASE_4C`) | That routing guards fail closed under parameterized error models | Empirical multisource corroboration |

No synthetic result is allowed to appear in §6 (empirical case studies). No real-data result is allowed to support a claim about classification accuracy (§7). This separation is honoured throughout.

### 3.4 Design weaknesses

1. **No pre-registration.** Acceptance gates exist, but the repository shows no timestamped pre-result registration of those gates. The `DEFECT-ISSUE-1.3` gate was demonstrably fixed *before* results in documentary order, but this evaluation cannot prove gate-before-data for the RSI weights or the `0.30` reversal cap.
2. **No held-out region.** Every real-data experiment uses the same 1,600-cell box. There is no spatial holdout, so no external-validity test exists.
3. **One metric per question is not implemented as a single score** — which is *correct* per the mission, but it also means no power analysis was done to size the experiment for RQ2.
4. **Fixed margin, no margin-sensitivity decision rule.** The `PROT` sweep (`0.005/0.010/0.015`) is reported, but the *acceptance* uses only `0.010`. Choosing a margin is a policy act; the report shows the sweep but does not justify `0.010` from physical reasoning (it is asserted as SDR-006).
5. **Reversal noise floor** (`0.002 °C/yr`) is a convention that suppresses small sign changes. Defensible, but it means "0/4 reversals" is partly a consequence of the floor.

### 3.5 Reproducibility requirements and their actual status

| Requirement | Status |
|---|---|
| Fixed RNG seed for PMBB | `REPORTED` seed 42 / `20260101` / `20261125` in different harnesses |
| Deterministic block length | Politis–White, `REPORTED` |
| Canonical JSON (RFC 8785) for hashing | `VERIFIED IN CODE` path exists; `T1-REPLAY-CANONICAL` `REPORTED` PASS |
| Persisted replay record per experiment | **FAILED** — `replay_verifications` = 0 rows |
| Results regenerated after code fix | **FAILED** — `submission/09_PROJECT_STATUS_SUMMARY.md` records results were not re-executed |
| Bitwise provenance hash stability | **FAILED** — `DEF-029A` open: wall-clock time in an immutable field + placeholder source checksum |
| Environment pinning | `REPORTED` (`pyproject.toml`, lockfile presence not verified here) |

**Design verdict.** The design is **internally coherent and unusually disciplined about negative results**, but its reproducibility contract is **not satisfied by the repository's own state**. A reviewer must treat every headline number as provisional.

---

## 4. DATASET AND SOURCE INVENTORY

### 4.1 Primary: NOAA OISST v2.1 (AVHRR-only)

| Attribute | Value | Evidence |
|---|---|---|
| Variable | Bulk SST, °C, ~0.2 m | `REPORTED` — charter |
| Grid | `0.25°` global, subset to `40 × 40` | `REPORTED` |
| Temporal | Daily, 2021-01-01 → 2025-12-31 | `REPORTED` |
| Archive | 1,826 daily NetCDF, 100% complete, 104.45 MB | `REPORTED` |
| Land/ocean | 1,517 ocean, 83 land, `A_eff = 1,152,651.66 km²` | `REPORTED` (spherical cell areas) |
| Provenance | Public product; archive fingerprint `2c5a22ea...` | `REPORTED` |
| Verified here? | **No** — cache not opened (prohibited) |  |

**Known strengths:** long-standing, well-documented, gap-filled, single consistent processing chain → representation experiments are not confounded by product-version changes.
**Known weaknesses:** AVHRR-only means no in-situ correction; bulk SST at 0.2 m is not skin SST and not subsurface; gap-filling imposes its own smoothness which can *understate* sensitivity.

### 4.2 Secondary: ARGO

| Attribute | Value | Evidence |
|---|---|---|
| Files on disk | 3 (all/depth-sliced/0–5 m variants) for 2024-01, 5–15N/80–90E | `VERIFIED` by `glob` |
| Ingestion record | `argo_b12b502e0dbd` | `REPORTED` — `PHASE_4C` |
| Content | 18 floats, 57 profiles, 8,159 raw → 8,152 accepted | `REPORTED` |
| Colocation with OISST | 294 pairs, 23 dates | `REPORTED` |
| Comparability | **Limited** — one month, sparse profiles, skin/bulk/`0–5 m` mismatch | `INFERRED` |

### 4.3 Secondary: RAMA / BOBOA

| Attribute | Value | Evidence |
|---|---|---|
| Files on disk | 2 (`boboa_2021-01-01_2021-04-04.nc`, `rama_hourly_2024-01-01_2024-01-03_all_sites.nc`) | `VERIFIED` by `glob` |
| BOBOA record | `rama_d8316ed2aa34`; **1 valid / 734 NaN** field values | `REPORTED` |
| In-domain usability | **Effectively zero** after QC | `INFERRED` from 1/734 |
| Out-of-domain RAMA | `rama_492a38ce44cd`; 1,141 records, 16 depths, `8.0°S 65.0°E` | `REPORTED` |
| Comparability | **None in-domain** — out-of-domain buoy cannot corroborate a BoB finding | `INFERRED` |

### 4.4 Ancillary and derived

| Artifact | Role | Status |
|---|---|---|
| `data/ancillary/lsmask.oisst.nc` | Land–sea mask | `REPORTED` present; used for 1,517/83 split |
| `cache_manifest.json` | Archive manifest | `REPORTED` |
| `data/oceanx_experiments.db` | Production SQLite (WAL), `21,262,336` bytes, SHA-256 `687C…4089D` | `REPORTED` bytes/hash; **not opened** |
| `data/sources/multisource_catalog.db` | Companion catalog | `REPORTED`; **not opened** |
| `docs/remediation/evidence/phase7_3_representation_radar.svg` | One figure | `VERIFIED` present by `glob` |
| Synthetic generator (`benchmarks/`) | 14 scenario classes | `VERIFIED` module presence; behaviour `REPORTED` |

### 4.5 Synthetic data

14 scenarios × 100 replications = 1,400 runs, with **analytically constructed ground truth** (`True Δβ` set by construction). This is legitimate for estimator validation **only if** the generative model is realistic. The scenarios include an AR(1)/MA-type serial structure, Student-t(4) heavy tails, 30% dropout, and boundary cases at `Δβ = 0.009` and `0.010`. They do **not** include: non-stationary variance, regime shifts, irregular sampling calendars, spatial correlation between cells, or multiple-testing across a grid. Those omissions cap what synthetic success can prove (§7.7).

### 4.6 Provenance verdict

| Question | Answer |
|---|---|
| Is the satellite provenance establishable? | **Yes** — public product, complete archive, citable. |
| Is the in-situ provenance establishable? | **Partially** — records have IDs and counts, but source URLs, QC flags, calibration versions are `UNKNOWN` in this evaluation. |
| Is provenance *reproducible* end-to-end? | **No** — `DEF-029A` (hash instability) and 0 replay rows. |

---

## 5. BASELINE COMPARISON METHODOLOGY

This is the weakest pillar of the work and is treated accordingly.

### 5.1 Baseline A — single fixed-representation OLS

**Construction.** Fit Model A to `REP_0` only; test `H₀: β₁ = 0` at `α = 0.05`.

**What it measures.** Whether a researcher using the conventional single-scale workflow would report a significant trend.

**Fairness.** It is the **correct** comparator for the *epistemic* claim ("single-scale practice misses fragility"), because it is exactly what the field does. It is *not* a comparator for the *statistical* claim, because it answers a different question (`β ≠ 0` vs `|Δβ| < PROT`). Comparing the two on "who is right" is a category error, and the source report partially commits it by scoring Baseline A as 22–49% "significant" in scenarios where the true `Δβ` is large — as if significance were the error. In those scenarios Baseline A is *correct about its own hypothesis* (there really is a non-zero trend) and simply *silent* about representation stability.

### 5.2 Baseline B — naive unadjusted two-sample difference

**Construction.** Fit separate models to `REP_0` and `REP_k`; form `Δβ̂`; test `H₀: β₀ = β_k` using `SE_naive = √(SE₀² + SE_k²)`, with no equivalence margin.

**Fairness: poor.** The source report itself states the paired series correlate at `> 0.99`, so `SE_naive` inflates variance by "over 25×". A competent analyst comparing two representations of the *same* ocean would use the **paired** difference and its paired SE. Baseline B is therefore a **straw man**: it is defeated by ignoring covariance, not by OceanX's equivalence logic. Its 100% failure rate in five scenarios is an artifact of construction.

**Consequence.** The claim "OceanX prevents errors Baseline B makes" (`PHASE_7_2` §5.2) is **not evidentially supported**, because Baseline B was built to fail.

### 5.3 Baselines that were *not* implemented — and should have been

| Missing baseline | Why it matters | Effort |
|---|---|---|
| **Paired difference, paired SE, no margin** (`H₀: Δβ = 0`) | The honest statistical competitor. Would show whether the *margin* or the *pairing* does the work. | Low — reuses existing paired PMBB |
| **Manual sensitivity analysis** (same 22 runs, human tabulation, no attribution/RSI) | The mission's most relevant baseline: does automation add anything over a diligent analyst? | Low |
| **Attribution-disabled workflow** (statuses computed, attribution suppressed) | Isolates the attribution contribution | Trivial flag |
| **Multiplicity-adjusted fixed set** (Bonferroni over the same reps) | Tests whether the *equivalence* framing beats a conventional multiplicity correction | Low |
| **Alternative margin policies** (e.g., `PROT` scaled to trend magnitude, or a % -of-trend margin) | Tests sensitivity of conclusions to the margin convention | Low |

None exist. Therefore **no claim of superiority over "conventional practice" can be substantiated**, only a claim of *complementarity* (see §5.6).

### 5.4 Fairness scoring

| Baseline | Implemented as executable system? | Independent of OceanX harness? | Defensible as a competitor? | Verdict |
|---|---|---|---|---|
| A — single OLS | No (simulator-embedded) | No | Yes for the *epistemic* claim | **Conditionally fair** |
| B — naive two-sample | No (simulator-embedded) | No | **No** | **Unfair / straw man** |
| Paired-difference | No | No | Yes | **Missing** |
| Manual sensitivity | No | No | Yes | **Missing** |
| Attribution-off | No | No | Yes | **Missing** |

### 5.5 Declared limitation

> **No baseline in this work has been executed as an independent system.** Both reported baselines are code paths *inside* the same benchmark harness that scores OceanX. They share the simulator, the RNG, the scenario definitions, and the reporting layer. This is a **within-harness comparator study**, not a head-to-head benchmark. The mission's stop condition ("a proposed baseline cannot be evaluated fairly") is therefore **triggered for Baseline B**, and partially for Baseline A.

### 5.6 What can honestly be said

- OceanX reports a *different quantity* (equivalence of paired representations) than Baseline A (non-zero trend).
- That quantity is **not produced** by the conventional workflow, so a single-scale study genuinely cannot answer RQ1–RQ3. This is a **capability gap**, not a demonstrated performance advantage.
- Whether OceanX's specific implementation is *better* than a careful analyst with the same tests remains **untested**.

---

## 6. EMPIRICAL CASE STUDIES

All values below are `REPORTED`. Nothing was re-executed.

### 6.1 Case 1 — Bay of Bengal 5-year baseline (`REP_0`)

| Item | Value |
|---|---|
| **Research question** | RQ1/RQ4: is the 2021–2025 SST trend robust across representations? |
| **Source** | NOAA OISST v2.1 AVHRR-only, `data/cache/` |
| **Coverage** | 1,826/1,826 days, 1,517 ocean cells, `A_eff = 1,152,651.66 km²` |
| **Variable / depth** | Bulk SST (~0.2 m) |
| **QC** | Product-level gap filling; no additional QC described |
| **Trend** | **`+0.080738 °C/yr`** |
| **HAC SE** | `0.025396` |
| **t / p** | `3.1791` / `0.001502` |
| **Amplitude / phase** | `0.720764 °C` / `2.8356 rad` |
| **R²** | `0.4406` |
| **N** | `1,826` |
| **Interpretation** | A statistically significant warming trend of ~`0.081 °C/yr` over five years, with a strong annual cycle explaining 44% of variance. |
| **Limitation** | Five years is short for a climate trend; `N=1826` daily points are serially correlated, so effective sample size is far below 1,826. |

`INFERRED` note: `0.080738 × 5 ≈ 0.404 °C` cumulative over the study period. That is a large signal relative to `PROT = 0.010 °C/yr`, which is why most representation perturbations stay within the margin.

### 6.2 Case 2 — Representation comparison (5 representations, 4 TOST comparisons)

| Rep | Transform | Trend (°C/yr) | Δ vs `REP_0` | Δ as % of `PROT` | Status |
|---|---|---|---|---|---|
| `REP_0` | native daily `0.25°` | `+0.080738` | — | — | baseline |
| `REP_1` | weekly cadence | `+0.079442` | `−0.001296` | 12.96% | **`INCONCLUSIVE`** |
| `REP_2` | monthly cadence | `+0.081818` | `+0.001080` | 10.80% | **`INCONCLUSIVE`** |
| `REP_3` | coarsened spatial | `+0.080704` | `−0.000034` | 0.34% | **`STABLE`** |
| `REP_4` | sampled / subset | `+0.080748` | `+0.000010` | 0.10% | **`STABLE`** |

`INFERRED` arithmetic from the reported values. `Δ` values are computed here, not copied.

**Key reading.** Every *point estimate* lies within `PROT`. The two `INCONCLUSIVE` verdicts are **not** caused by large discrepancies (12.96% and 10.80% of `PROT`); they are caused by **uncertainty**. This is exactly the distinction OceanX exists to expose, and it is the single most defensible empirical finding in the project. Reports: `REP_3`/`REP_4` `STABLE`, `REP_1`/`REP_2` `INCONCLUSIVE`, reversals `0/4`, `RSI = 0.599558`.

### 6.3 Case 3 — 22-experiment sensitivity matrix

| Dimension | Experiment | Trend (°C/yr) | Disposition |
|---|---|---|---|
| **Temporal window** | 2021–2023 | `+0.036615` | `UNSTABLE` (vs full-period) |
| | 2021–2024 | `+0.153248` | `UNSTABLE` |
| | 2023–2025 | `+0.125943` | `UNSTABLE` |
| **Subbasin** | shelf | `+0.095845` | `UNSTABLE` |
| | deep basin | `+0.068220` | `UNSTABLE` |
| **Non-spatial dims** (cadence, sampling, missingness, subsets, interactions) | all | `S_k = 0.2000` | `INCONCLUSIVE` |
| **Depth** | `EXP_DEP01` | — | **`UNSUPPORTED`** (refused by design) |

**Reading.** Windowing is the dominant fragility: the early-window trend is **less than half** the full-period trend (`0.0366` vs `0.0807`), and the late window is **56% higher** (`0.1259`). The subbasin split shows a `0.0276 °C/yr` coastal-to-basin difference, i.e. the shelf warms ~40% faster. Both are real-data effects, but neither is a *statistical* claim of acceleration or of a physical mechanism — see §9.3.

### 6.4 Case 4 — Attribution decomposition

| Dimension | Impact | Share |
|---|---|---|
| Temporal | `I = 0.001188` | **98.17%** |
| Spatial | `I = 0.000022` | **1.83%** |

`INFERRED` check: `0.001188 / (0.001188 + 0.000022) = 0.98181…`; `0.000022 / 0.001210 = 0.01818…`. Consistent with the reported 98.17% / 1.83%.

**Reading.** Consistent with Case 3: windowing drives the variability; coarsening is nearly inert. The decomposition is a **variance-share of the declared experimental perturbation**, not a causal partition of the physical ocean. Stating it as "98.17% of instability is caused by temporal representation" would be an overreach.

### 6.5 Case 5 — Multisource colocation (ARGO)

| Item | Value |
|---|---|
| **Research question** | RQ5 (descriptive only) |
| **Source** | ARGO `argo_b12b502e0dbd` (18 floats, 57 profiles, 8,152 accepted values), 2024-01, `5–15N/80–90E` |
| **Variable / depth** | Temperature, `0–5 m` and `50–200 m` slices present |
| **QC** | 8,159 → 8,152 accepted (`7` rejected) |
| **Colocation** | 294 matched pairs, 23 dates |
| **Bias (ARGO − NOAA)** | **`+0.0729 °C`** |
| **RMSE** | **`0.2595 °C`** |
| **Formal cross-sensor TOST** | **`UNSUPPORTED`** |
| **RAMA (in-domain)** | `rama_d8316ed2aa34`, **1 valid / 734 NaN** → unusable |
| **RAMA (out-of-domain)** | `rama_492a38ce44cd`, `8.0°S 65.0°E`, 1,141 records, 16 depths → **not comparable** |
| **Interpretation** | A `+0.073 °C` warm bias of ARGO relative to the satellite skin/bulk estimate is physically plausible (skin–bulk and diurnal effects) and **comparable in magnitude to one year's trend increment**. Any cross-sensor trend comparison must therefore remove a level bias of this size, and cannot be done naively. |
| **Limitation** | One month, 57 profiles, 23 dates. Trend estimand cannot be evaluated from 23 dates. TOST correctly refuses. |

`INFERRED` comparison worth flagging: the bias (`0.0729 °C`) is ~90% of the annual trend increment (`0.0807 °C/yr`). A sensor swap would therefore move the *level* by nearly a full year of trend. This is the strongest scientific argument in the project *for* multisource caution — and simultaneously the reason the multisource claim cannot be made.

### 6.6 Case 6 — Depth representation (documented refusal)

`DepthRepresentationGenerator` refuses to fabricate subsurface structure from skin SST. `T1-DEPTH-UNSUPPORTED` asserts this and is `REPORTED` PASS. `EXP_DEP01` is recorded as `UNSUPPORTED`, not as a failed experiment.

**This is correct behaviour** and should be presented as a strength (fail-closed science) rather than a missing capability.

### 6.7 Case-study limitations (consolidated)

1. **Single region, single product, single variable, five years.** No spatial or product holdout.
2. **`n = 4` representation comparisons** in the headline TOST table. Not a rate estimate.
3. **No real-data reversal observed** — so real-data reversal detection is untested (only synthetic SCEN_04 covers it).
4. **Multisource evidence is descriptive and thin** (one month ARGO; RAMA unusable in-domain).
5. **No independent replication** of any number in this section.

---

## 7. SYNTHETIC VALIDATION

### 7.1 Design

14 scenarios × 100 replications = **1,400** Monte Carlo runs. Ground truth is *constructed*: the generator sets `Δβ` analytically, so the correct disposition is known by design. Scenarios cover 10 canonical representation regimes and 4 boundary/edge regimes.

### 7.2 Scenario outcomes (as reported)

| Scenario | True `Δβ` | Ground truth | Mean `Δβ̂` | `STABLE` rate | `UNSTABLE` | `INCONC` | Reversal | Attr. |
|---|---|---|---|---|---|---|---|---|
| SCEN_01 stable | `+0.001` | STABLE | `+0.00071` | **100%** | 0% | 0% | 0% | 100% |
| SCEN_02 spatial attenuation | `−0.025` | UNSTABLE | `−0.02495` | 0% | **100%** | 0% | 12% | 100% |
| SCEN_03 temporal aggregation | `+0.025` | UNSTABLE | `+0.02524` | 0% | **100%** | 0% | 10% | 100% |
| SCEN_04 sign reversal | `−0.050` | REVERSAL | `−0.05008` | 0% | **100%** | 0% | **54%** | 100% |
| SCEN_05 sampling density | `−0.018` | UNSTABLE | `−0.01810` | 0% | **100%** | 0% | 10% | 100% |
| SCEN_06 subsets | `+0.022` | UNSTABLE | `+0.02170` | 0% | **100%** | 0% | 18% | 100% |
| SCEN_07 source dependence | `+0.020` | UNSTABLE | `+0.01969` | 0% | **100%** | 0% | 8% | 100% |
| SCEN_08 insufficient evidence | `+0.003` | INCONCLUSIVE | `+0.00158` | 0% | 7% | **93%** | 0% | 100% |
| SCEN_09 missing observations | `+0.002` | STABLE | `+0.00215` | **100%** | 0% | 0% | 0% | 100% |
| SCEN_10 broad coarsening | `+0.001` | STABLE | `+0.00102` | **100%** | 0% | 0% | 0% | 100% |
| EDGE_01 `Δβ=0.009` | `+0.009` | BOUNDARY STABLE | `+0.00884` | **20%** | 22% | **58%** | 3% | 100% |
| EDGE_02 `Δβ=0.010` | `+0.010` | BOUNDARY UNSTABLE | `+0.01002` | **3%** | **52%** | 45% | 6% | 100% |
| EDGE_03 t(4) noise | `+0.002` | STABLE | `+0.00190` | **100%** | 0% | 0% | 0% | 100% |
| EDGE_04 near-zero trend | `−0.002` | STABLE | `−0.00203` | **100%** | 0% | 0% | 0% | 100% |

### 7.3 Confusion matrix (as reported)

|  | Predicted STABLE | Predicted UNSTABLE/REVERSAL | Predicted INCONCLUSIVE | Total |
|---|---|---|---|---|
| **Actual STABLE** | **520** (TN) | **29** (FP) | 151 | 700 |
| **Actual UNSTABLE/REVERSAL** | **3** (FN) | **652** (TP) | 45 | 700 |
| **Total** | 523 | 681 | **196** | **1,400** |

### 7.4 Metric definitions, values, and what each actually measures

| Metric | Definition | Value | Correct reading |
|---|---|---|---|
| **Decided accuracy** | `(TP+TN)/(TP+TN+FP+FN)` | `97.34%` (1,172/1,204) | Accuracy **conditional on a decision being reached**. Excludes 196 abstentions. |
| **Unconditional accuracy** | `(TP+TN)/1400` | `83.71%` (1,172/1,400) `INFERRED` | The number a practitioner actually experiences. Not reported by the source. |
| **Sensitivity** | `TP/(TP+FN)` | `99.54%` (652/655) | Good — but 655 includes 100 boundary cases where "unstable" is a labelling convention. |
| **Specificity** | `TN/(TN+FP)` | `94.72%` (520/549) | 5.28% false-unstable is the dominant error mode. |
| **Precision (unstable)** | `TP/(TP+FP)` | `95.74%` (652/681) | Fine. |
| **Critical false-stable** | `FN/(TP+FN)` | `0.46%` (3/655) | **All 3 come from EDGE_02, exactly at the margin.** Not a general-population rate. |
| **Attribution accuracy** | correct dimension / total | `100%` (1,400/1,400) | Measures software bookkeeping fidelity, not scientific insight. |
| **Inconclusive power gate** | `INCONC / underpowered` | `93%` (93/100, SCEN_08) | Good, but single-scenario. |
| **Runtime** | wall clock | `98.87 s` / 1,400 ≈ **70.6 ms/run** `INFERRED` | Fast; no performance claim beyond this. |

### 7.5 Critical re-readings (this evaluation's own analysis)

**7.5.1 Decided accuracy is an optimistic framing.** Reporting `97.34%` while the unconditional figure is `83.71%` is not dishonest — the definition is stated — but it is the more flattering of two defensible framings. An academic paper must report **both**. `INFERRED`: `1172/1400 = 0.837142…`.

**7.5.2 The reversal metric is internally inconsistent.** `PHASE_7_5` §4 reports "Conclusion Reversal Detection `100.00%` (100/100)". `PHASE_7_2` §3 reports SCEN_04 reversal rate **54.0%**, with nonzero reversal rates in six other scenarios (8–18%). These cannot both be "reversal detection" over the same 1,400 runs. The most likely explanation is that §4 counts "reversal *or* instability correctly flagged" while §3 counts "explicitly labelled `DIRECTIONAL_REVERSAL`". **The repository does not say which.** This is a genuine reporting defect and must be corrected before any submission. Until then, the reversal claim is **`UNRESOLVED`**.

**7.5.3 Boundary ground truth is a convention.** EDGE_01 is labelled "BOUNDARY STABLE" at `Δβ = 0.009` and EDGE_02 "BOUNDARY UNSTABLE" at `Δβ = 0.010`. At the exact margin, no estimator can be "right"; TOST's own null is `|Δβ| ≥ PROT`. Labelling the true state at `0.010` as UNSTABLE makes the test's designed conservatism look like correctness. A cleaner design would treat boundary cases as a **third truth class** (`AMBIGUOUS`) and exclude them from sensitivity/specificity, reporting them separately.

**7.5.4 The 0.46% critical false-stable rate is measured almost entirely at the boundary.** With 3 FN all from EDGE_02, the metric does not establish a general false-stable rate. For the 555 non-boundary unstable cases, FN = 0. That is *good news*, but it is a different claim: "zero false-stable in 555 interior unstable cases."

**7.5.5 The `PROT` sweep is informative but does not validate the margin.** At `PROT=0.005`, SCEN_01 drops to 92% stable and EDGE_01 to 0%; at `0.015`, EDGE_02 rises to 87%. This shows the pipeline tracks the margin smoothly — good engineering — but it also shows that **conclusions are margin-dependent**, which is a substantive limitation, not a validation.

### 7.6 Threshold sensitivity (reported)

| `PROT` | SCEN_01 stable | EDGE_01 (0.009) | EDGE_02 (0.010) | Reading |
|---|---|---|---|---|
| `0.005` | 92% | 0% | 0% | Too tight for `N` available |
| `0.010` (baseline) | 100% | 20% | 3% | Chosen operating point |
| `0.015` | 100% | 97% | 87% | Boundary becomes interior |

Monotone and smooth → the implementation is correct. The *choice* of `0.010` remains a policy decision without a physical derivation in the repository.

### 7.7 What synthetic validation does and does not establish

**Establishes (conditionally on the generative model):**
- The TOST + power-gating logic behaves as designed across the declared scenarios.
- `INCONCLUSIVE` is emitted under low power rather than being coerced to `STABLE` — the key anti-pattern the project targets.
- Attribution bookkeeping is faithful to the transform metadata.

**Does not establish:**
- Any oceanographic fact.
- Realistic behaviour under non-stationary variance, regime shifts, or spatial correlation (absent from the generator).
- That the 14 scenarios are representative of real representation perturbations (they are chosen by the authors).
- That `PROT = 0.010` is the right margin.
- Calibration of the seasonal diagnostic — **that gate fails** (§9.7).

---

## 8. RESULTS AND VISUALIZATIONS

### 8.1 Result inventory (real data)

| # | Result | Value | Source | Tier |
|---|---|---|---|---|
| R1 | Baseline trend | `+0.080738 °C/yr` | `PHASE_4C` | `REPORTED` |
| R2 | HAC SE | `0.025396` | `PHASE_4C` | `REPORTED` |
| R3 | `t`, `p` | `3.1791`, `0.001502` | `PHASE_4C` | `REPORTED` |
| R4 | Annual amplitude, phase | `0.720764 °C`, `2.8356 rad` | `PHASE_4C` | `REPORTED` |
| R5 | `R²`, `N` | `0.4406`, `1,826` | `PHASE_4C` | `REPORTED` |
| R6 | Representation trends | `0.079442 / 0.081818 / 0.080704 / 0.080748` | `PHASE_4C` | `REPORTED` |
| R7 | TOST dispositions | 2 `STABLE`, 2 `INCONCLUSIVE`, 0 reversal | `PHASE_4C` | `REPORTED` |
| R8 | RSI | `0.599558` ("Representation-Sensitive") | `PHASE_4C` | `REPORTED` |
| R9 | Attribution | temporal `98.17%` (`I=0.001188`), spatial `1.83%` (`I=0.000022`) | `PHASE_4C` | `REPORTED` |
| R10 | Window trends | `0.036615 / 0.153248 / 0.125943` | `PHASE_7_3` | `REPORTED` |
| R11 | Subbasin trends | shelf `0.095845`, deep `0.068220` | `PHASE_7_3` | `REPORTED` |
| R12 | Non-spatial `S_k` | `0.2000` for all | `PHASE_7_3` | `REPORTED` |
| R13 | Depth | `EXP_DEP01` `UNSUPPORTED` | `PHASE_7_3` | `REPORTED` |
| R14 | ARGO colocation | bias `+0.0729 °C`, RMSE `0.2595 °C`, 294 pairs / 23 dates | `PHASE_4C` | `REPORTED` |
| R15 | Cross-sensor TOST | `UNSUPPORTED` | `PHASE_4C` | `REPORTED` |
| R16 | Coarsening / sampling check | `0.000108979…` / `0.000553891…` both inside `±0.010` | `T2-REPRESENTATION-MATRIX` | `REPORTED` |

### 8.2 Synthetic result inventory

| # | Result | Value | Tier |
|---|---|---|---|
| S1 | Runs / scenarios | 1,400 / 14 | `REPORTED` |
| S2 | Confusion matrix | 520 / 29 / 151 / 3 / 652 / 45 | `REPORTED` |
| S3 | Decided accuracy | `97.34%` (1,172/1,204) | `REPORTED` |
| S4 | Unconditional accuracy | `83.71%` | `INFERRED` from S2 |
| S5 | Sensitivity / specificity | `99.54%` / `94.72%` | `REPORTED` |
| S6 | Critical false-stable | `0.46%` (3/655) | `REPORTED` |
| S7 | Reversal detection | `100%` **or** `54%` — contradictory | **`UNRESOLVED`** |
| S8 | Attribution consistency | `100%` | `REPORTED` |
| S9 | Power gating | `93%` (SCEN_08) | `REPORTED` |
| S10 | Runtime | `98.87 s` | `REPORTED` |
| S11 | `PROT` sweep | `0.005 / 0.010 / 0.015` | `REPORTED` |

### 8.3 Figures

| Figure | Path | Status |
|---|---|---|
| Representation sensitivity radar | `docs/remediation/evidence/phase7_3_representation_radar.svg` | **Present** (`VERIFIED` by `glob`) |
| Any figure generated for this report | — | **None.** Plotting requires runtime execution, which is blocked. |
| Any figure in `PHASE_4C` | — | Not verified as embedded image data; report text only was read. |

**Honest statement.** This evaluation produced **no new figures**. All numeric tables above are transcriptions of `REPORTED` values. A reader wanting visual evidence must open the source report and the single SVG.

### 8.4 Sample sizes and uncertainty (real data)

| Quantity | `n` | Uncertainty | Note |
|---|---|---|---|
| Daily SST observations | 1,826 days × 1,517 cells | HAC SE `0.025396` on `β₁` | Effective `n` much lower due to serial correlation |
| Representation comparisons | **4** | Wilson-style intervals not reported for `n=4` | **Do not report as a rate** |
| Sensitivity experiments | 22 | point estimates only | windows overlap → not independent |
| ARGO colocation pairs | 294 pairs / 23 dates | bias `+0.0729`, RMSE `0.2595` | no CI reported |
| `EXP_DEP01` | 0 | — | refused |

### 8.5 Missingness

| Source | Missingness reported |
|---|---|
| OISST cache | 0% (1,826/1,826) |
| Land cells | 83/1,600 excluded by mask |
| Missing-data experiments | 5–20% synthetic dropout, `STABLE` down to 20% |
| BOBOA RAMA | **99.86% missing in-domain** (734 NaN of 735 field values) |
| ARGO | 7/8,159 rejected (0.09%) |
| `replay_verifications` | **100% missing** (0 rows) |

### 8.6 Failed and inconclusive cases — explicitly listed

1. **`REP_1` (weekly)** — `INCONCLUSIVE`. Not a failure of the system; a power limitation.
2. **`REP_2` (monthly)** — `INCONCLUSIVE`. `N=60`, HAC SE ≈ `0.053`, CI half-width ≈ `0.087` ≫ `PROT = 0.010`.
3. **All non-spatial dimensions** — `INCONCLUSIVE`, `S_k = 0.2000`.
4. **`EXP_DEP01`** — `UNSUPPORTED` (correct refusal).
5. **Cross-sensor TOST** — `UNSUPPORTED`.
6. **Seasonal calibration gate** — **`NOT ACCEPTED`**, `1.5067805%` vs `1.5%` ceiling.
7. **`DEF-029A` provenance hash** — **failed reproducibility** (open governance item).
8. **Replay verification** — **not run** (0 rows).
9. **Baseline B** — failed as a comparator (straw man).

None of these is excluded from this report. Several were excluded or softened in the source reports; the differences are noted in §10.1.

---

## 9. STATISTICAL INTERPRETATION

### 9.1 Significance is not stability — the central and correct distinction

`REP_0` has `p = 0.001502` against `H₀: β₁ = 0`, i.e. strong evidence of a non-zero trend. That is compatible with `INCONCLUSIVE` under `H₀: |Δβ| ≥ PROT` for `REP_1`/`REP_2`. **Both statements are true simultaneously**: the trend is real and the *cross-cadence equivalence* is unestablished. Conflating "significant" with "stable" is exactly the error OceanX is built to prevent, and the system avoids it correctly here.

### 9.2 Why `REP_1`/`REP_2` are `INCONCLUSIVE` — arithmetic, not trend disagreement

`INFERRED`:

- `REP_2` (monthly) has `N = 60` points over 5 years.
- A 90% CI half-width of roughly `1.645 × 0.053 ≈ 0.087 °C/yr` is reported-consistent (`PHASE_7_5` §6.2 quotes HAC SE ≈ `0.053`).
- For `STABLE`, the entire CI must fit inside `[−0.010, +0.010]`, i.e. half-width `< 0.010`.
- `0.087 / 0.010 ≈ 8.7×` too wide.

Therefore the verdict is **structurally guaranteed** by the cadence, independent of the data. The report is right to call this a power limit. It also means "2 of 4 representations are `INCONCLUSIVE`" is **not** evidence about ocean fragility — it is arithmetic about `N`. Any paper must say this explicitly, or readers will misread `RSI = 0.5996` as a physical sensitivity.

### 9.3 Temporal windowing: large difference, not significant, not acceleration

- Early (2021–23) `+0.036615`, late (2023–25) `+0.125943`; `Δβ = +0.0893 °C/yr`.
- Independent SE `0.0827`, `t = 1.08`, `p = 0.28`.
- **Correct interpretation:** short-window linear trends are unstable estimators; the difference is **not** statistically significant; **no acceleration claim is warranted**.
- **Incorrect interpretation (must be avoided):** "the trend accelerated 3.4× after 2023". The windows overlap in 2023, are not independent, and the difference is within noise.
- `INFERRED`: the two windows share the year 2023, so even the "independent SE" is a conservative approximation; the true covariance structure is not reported.

**Statistical subtlety worth crediting:** the report *does* call `p = 0.28` non-significant and refuses the acceleration claim. That is a genuinely honest handling of an inconvenient result and should be preserved in any derivative work.

### 9.4 Spatial coarsening: the one clean invariance result

`Δβ = −0.000034` (`REP_3`) and `+0.000010` (`REP_4`), both `STABLE`; `T2-REPRESENTATION-MATRIX` independently reports coarsened `0.000108979` and sampling `0.000553891`, both inside `±0.010`. `S_k ≥ 0.9986` per `PHASE_7_5`.

**Interpretation:** for a **regionally averaged** SST trend over a 1,600-cell box, spatial coarsening from `0.25°` to `2.0°` does not materially change the trend. This is physically unsurprising (a spatial mean of a smooth field is nearly invariant) but it is a **genuine empirical invariance** and the strongest positive result in the project.

**Caveat:** it is an invariance of the *regional mean trend*, not of *local* trends, and not of *spatial pattern*. Coarsening could destroy spatial structure while preserving the mean. The experiment does not test that.

### 9.5 RSI `0.5996` — read with care

RSI = coverage-adjusted mean `S_k`, capped at `0.30` on directional reversal (`VERIFIED IN CODE` — `analysis/rsi.py`; Option A per SDR-008). At `0.5996` the finding is classified "Representation-Sensitive" — a mid-range value driven by the two `INCONCLUSIVE` cadence comparisons (`S_k = 0.2000`) and the stable spatial ones.

**Problem.** RSI mixes two epistemically different things: *disagreement* (`UNSTABLE`) and *ignorance* (`INCONCLUSIVE`). Both push `S_k` down. A low RSI can therefore mean "the finding is fragile" **or** "we lacked power". For `REP_1`/`REP_2` it is the latter. **The index is not interpretable as a stability measure without conditioning on the reason for each `S_k`.** This is a construct-validity issue, not a bug (§10.2), but it constrains what `RSI = 0.5996` may be said to mean. It is a reporting convention, not a validated psychometric-style index.

### 9.6 Attribution is descriptive, not causal

`98.17%` temporal / `1.83%` spatial is a **share of the declared perturbation impact**, computed from the transforms the authors chose. It does not identify a physical mechanism, and it is conditional on:
- the chosen transform magnitudes (window length, coarsening factor),
- the chosen set of dimensions,
- the additivity assumption of the decomposition.

Calling this "98.17% of the instability is caused by temporal representation" is acceptable only as shorthand for "in this experiment set". Causal language is unsupported.

### 9.7 The seasonal calibration gate **fails**, and that must be stated plainly

| Item | Value |
|---|---|
| Conditional type-I error, holdout `MA(1) θ=+0.40` | **`60/3982 = 1.5067805%`** |
| 95% Wilson CI | ≈ `[1.17%, 1.93%]` |
| Pre-declared ceiling | `1.5%` |
| Gate decision | **`NOT ACCEPTED — REMAINING STATISTICAL DEFECTS`** |
| Second occurrence | Dev `ARMA(1,1) t(4)` at `1.51%` |
| Reproduction harness | `T2-CALIBRATION-GATE-REPRODUCTION` `PASSED` — i.e. it faithfully reproduces the **FAIL** |
| Suspected cause | finite-order `AR(p ≤ 6)` sieve truncation on invertible MA tails — **hypothesis, not confirmed** |

The reproduction harness "PASSED" means *the harness correctly refuses to accept the gate*: `expected_rate == observed_rate` to `1e-12`, and the expected behaviour is `FAIL`. This is good infrastructure and must not be reported as "calibration passed". The distinction between "test passed" and "gate passed" is a trap a careless summary would fall into.

**Scope of the failure:** the seasonal bootstrap is a **diagnostic** path. Whether it contaminates the headline trend results is `UNKNOWN` from the documents; the trend inference uses HAC/PMBB, not the seasonal sieve. But a paper that mentions the seasonal diagnostic must disclose the failed gate.

### 9.8 Reversal noise floor

`noise_floor = 0.002 °C/yr` suppresses sign changes below that magnitude. Therefore "0/4 reversals" is jointly a property of the data **and** of the floor. Sensitivity to the floor is not reported → `UNKNOWN`.

### 9.9 What cannot be concluded from these numbers

1. That OceanX is more accurate than conventional practice (no fair baseline).
2. That the Bay of Bengal finding is "stable" overall (`RSI 0.5996` says sensitive; 2/4 comparisons undecided).
3. That the trend accelerated (p=0.28).
4. That multisource evidence corroborates the satellite trend (TOST `UNSUPPORTED`).
5. That depth structure is invariant (never tested).
6. That results reproduce (0 replay rows; un-regenerated).
7. That the classification engine is calibrated for real data (calibration is synthetic-only, and one gate fails).

---

## 10. THREATS TO VALIDITY

### 10.1 Internal validity

| # | Threat | Severity | Evidence | Effect on conclusions |
|---|---|---|---|---|
| I1 | **Persisted `REP_1`/`REP_2` results predate the `temporal.py` end-date fix.** `replay_verifications` = 0; `submission/09_PROJECT_STATUS_SUMMARY.md` records results were not re-executed. Identified drift `−3.717272e-05` (`REP_1`) and `+6.601417e-05 °C/yr` (`REP_2`), i.e. `0.37%` and `0.66%` of `PROT`. | **High** | `REPORTED` | Direction of each verdict is very unlikely to flip (drift ≪ `PROT`), but the *numbers are not from the current code*. Any paper must either regenerate or label results as pre-fix. |
| I2 | **Zero persisted replay rows** contradicts "bit-for-bit replay" claims. | **High** | `REPORTED` (`submission/09_PROJECT_STATUS_SUMMARY.md`) | Replay determinism is **not demonstrated**. |
| I3 | **`DEF-029A`: `MASTER_PROVENANCE` stamps wall-clock time into an immutable field and hashes a placeholder source checksum** → canonical hash changes across replays. Fix requires governance sign-off. | **High** | `REPORTED` (open defect) | Provenance reproducibility fails by design. |
| I4 | **`DEF-018` coverage pollution** — coverage accounting contaminated by non-study cells. | Medium | `REPORTED` (open) | `N`, `A_eff`, and coverage-adjusted `S_k` may be slightly off. |
| I5 | **`DEF-014` boundary** left unchanged. | Medium | `REPORTED` (open) | Affects edge case handling. |
| I6 | **`DEF-041` only partially remediated** — `OCEANX_DATA_DIR` still points at production `data/`. | Medium | `REPORTED` | Test isolation risk: a test run could touch production data. |
| I7 | **Metric inconsistency on reversal detection** (`100%` vs `54%`). | **High (reporting)** | `REPORTED`, internally contradictory | Undermines trust in the metric table as a whole. |
| I8 | **Phase 4C self-blocked on `P0-D`**; gate resolved in code, never re-run. | Medium | `VERIFIED IN CODE` (`temporal.py` 55–83) + `REPORTED` status | Approval status `UNKNOWN`. |
| I9 | **Synthetic ground truth is author-constructed** — scenarios chosen by the authors, no adversarial scenario generation. | Medium | `INFERRED` | Accuracy figures are conditional on scenario design. |
| I10 | **Boundary cases labelled as truth** inflate apparent correctness at the margin. | Medium | `REPORTED` + `INFERRED` | `0.46%` false-stable is boundary-concentrated. |

### 10.2 Construct validity

| # | Threat | Explanation |
|---|---|---|
| C1 | **"Stability" is operationalized as equivalence within `PROT`.** | A different but equally defensible operationalization (e.g., rank stability, sign stability, spatial-pattern correlation, CI overlap) would give different answers. The construct is *one* legitimate reading, not *the* reading. |
| C2 | **RSI conflates disagreement with ignorance.** | `UNSTABLE` and `INCONCLUSIVE` both lower `S_k`. A low RSI cannot be interpreted without the disposition breakdown (§9.5). |
| C3 | **Attribution measures perturbation impact, not causal structure.** | The decomposition is conditional on the chosen transform set and magnitudes. |
| C4 | **"Multisource" is a title-level construct not operationalized.** | One month of ARGO without formal equivalence does not instantiate multisource robustness. |
| C5 | **`PROT = 0.010 °C/yr` is a convention.** | Physically, `0.01 °C/yr` over 5 years is `0.05 °C` — smaller than typical OISST uncertainty and smaller than the observed ARGO–satellite bias (`0.0729 °C`). The margin is **tighter than the measurement disagreement it is meant to tolerate**, which is a substantive construct problem: a cross-sensor comparison can never be `STABLE` under this margin if the bias exceeds it. |
| C6 | **"Conclusion" is restricted to a linear trend coefficient.** | The finding being tested is `β₁` of Model A. Claims about seasonal amplitude, phase, or spatial pattern are not tested for stability. |

**C5 deserves emphasis.** `INFERRED`: a `+0.0729 °C` level bias is not a trend bias, so it does not automatically break a trend-equivalence test — but if the bias drifts with time (not measured here), it maps into a trend bias of order `bias / period`. Over 5 years, a slow `0.0729 °C` drift would be `~0.0146 °C/yr`, which **exceeds `PROT`**. The repository does not test bias stationarity. This is the most serious *scientific* threat to the multisource program.

### 10.3 External validity

| # | Threat | Scope of the limit |
|---|---|---|
| E1 | **Single region** (Bay of Bengal) | No basis to generalize to other basins, boundary currents, or the global ocean. `RSI 0.5996` is region-specific (the source report says so). |
| E2 | **Single product** (OISST AVHRR-only) | Other products (CCI, OSTIA, MUR) have different gap-filling and bias structures. |
| E3 | **Single variable, single depth** (~0.2 m bulk SST) | No subsurface, no salinity, no air–sea flux. |
| E4 | **Five years** | Too short for climate-trend claims; window instability is partly a small-`T` artifact. |
| E5 | **One trend model** (linear + annual harmonic) | Non-linear trends, regime shifts, ENSO/IOD modulation untested. |
| E6 | **In-situ comparability unestablished** | One month, 23 dates, 57 profiles. |
| E7 | **No second analyst / no inter-rater check** | Representative space chosen by the authors. |

### 10.4 Statistical conclusion validity

| # | Threat | Note |
|---|---|---|
| S1 | **Serial correlation** | Addressed by HAC/PMBB — appropriate. |
| S2 | **Multiple comparisons** | 22 experiments + 4 TOSTs + 14×100 synthetic, **no multiplicity control reported**. Family-wise error is `UNKNOWN`. |
| S3 | **Overlapping windows** | 2021–23, 2021–24, 2023–25 share years → not independent; the independent-SE treatment is conservative but the covariance is unmodelled. |
| S4 | **Power** | Monthly cadence structurally underpowered (§9.2). |
| S5 | **Equivalence margin not pre-derived** | `PROT` chosen by policy. |
| S6 | **`INCONCLUSIVE` rate 14%** (196/1400) | Handled correctly, but a 14% abstention rate must be reported as a cost, not just a virtue. |
| S7 | **No confidence intervals on real-data `Δβ`** | The TOST dispositions are reported, but the actual paired CIs for `REP_1`–`REP_4` are `UNKNOWN` to this evaluation. Without them, the dispositions cannot be audited. |

### 10.5 Reproducibility threats

| # | Threat | Status |
|---|---|---|
| P1 | Results not regenerated after code fix | Open |
| P2 | 0 replay rows | Open |
| P3 | Provenance hash instability (`DEF-029A`) | Open, governance-gated |
| P4 | No environment lockfile verified | `UNKNOWN` |
| P5 | Test counts contradictory (`630` vs `812`) | `UNKNOWN` |
| P6 | Zip archives unreadable → external review unverifiable | `UNKNOWN` |

### 10.6 Threat summary

The **statistical machinery** is sound and conventional. The **scientific claims** are constrained by a single-region/single-product design. The **reproducibility posture is the weakest link** and is the one a reviewer will attack first, because it is self-contradicted by the repository's own governance documents.

---

## 11. RESEARCH LIMITATIONS

| # | Limitation | Impact | Mitigation available |
|---|---|---|---|
| L1 | Single region, product, variable, depth | No external validity | Add a second basin and a second product |
| L2 | Five-year record | Trend power; window instability | Extend to 25 years (recommended in `PHASE_7_5`) |
| L3 | In-situ evidence one month, no formal equivalence | RQ5 unanswered | Multi-year ARGO + RAMA with QC and OA mapping |
| L4 | In-domain RAMA unusable (1/734) | No buoy corroboration | Acquire complete BOBOA/RAMA archives |
| L5 | Depth refused by design | No subsurface claims | Add CTD/ARGO depth-aware estimand, not skin-SST extrapolation |
| L6 | No fair baseline | No superiority claim | Implement paired-difference and manual-sensitivity comparators |
| L7 | No multiplicity control | Family-wise error unknown | Pre-register a correction |
| L8 | `PROT` convention, no physical derivation | Margin-dependence | Derive margin from OISST uncertainty budget |
| L9 | RSI conflates instability and ignorance | Index hard to interpret | Report `S_k` decomposed by disposition |
| L10 | Attribution is descriptive | No causal claim | Frame as sensitivity share |
| L11 | Results not regenerated; 0 replay rows | Reproducibility unproven | Re-run and persist replay records |
| L12 | Provenance hash unstable (`DEF-029A`) | Replay identity broken | Governance-approved split of scientific vs execution hash |
| L13 | Seasonal calibration gate fails (`1.5068%`) | Diagnostic not accepted | Sieve-order investigation (governance-gated) |
| L14 | No pre-registration | Analyst degrees of freedom | Register next study |
| L15 | Synthetic scenarios author-chosen | Optimistic accuracy | Adversarial scenario expansion |
| L16 | No real-data reversal observed | Reversal detection untested empirically | Longer record or stronger perturbation |
| L17 | Review archives unreadable | External review unassessed | Extract and summarize |
| L18 | Runtime blocked in this environment | Zero independent verification | Re-run gates in a permitted environment |

---

## 12. NOVELTY BOUNDARIES

### 12.1 Component-level attribution

| Component | Origin | OceanX's role | Novelty claim |
|---|---|---|---|
| Newey–West HAC | Newey & West (1987) | Applied | **None** |
| Politis–White block selection | Politis & White (2004); Patton et al. (2009) | Applied | **None** |
| Moving-block bootstrap | Künsch (1989); Liu & Singh (1992) | Applied, synchronized pairing | **None** (paired bootstrap is standard) |
| QR-OLS | Numerical linear algebra | Applied | **None** |
| Harmonic annual model | Classical climatology | Applied (Model A) | **None** |
| Schuirmann TOST | Schuirmann (1987) | Applied to representation pairs | **None** for the test; see 12.2 for the application |
| TOST↔CI duality | Classical | Used for interpretation | **None** |
| Sensitivity analysis concept | Long-standing | Automated, typed, dimension-tagged | **None** as a concept |
| Data fusion | Long-standing | Not performed (single product) | **None** |
| AI/automated reasoning | Long-standing | Orchestration only | **None** |
| `PROT = 0.010 °C/yr` | Project convention (SDR-006) | Fixed margin | **Convention**, not a discovery |
| RSI (Option A) | Project construction (SDR-008) | Composite index | **A constructed index**, not a validated statistic |
| Depth refusal | Project design | Fail-closed guard | **A good engineering practice**, not a scientific result |

### 12.2 The narrow, defensible novelty claim

> **Applying a fixed-margin paired equivalence test to a *generated, typed space* of representations of the same oceanographic estimand, with pre-declared dimension tags that make each verdict attributable, and reporting `INCONCLUSIVE` as a first-class outcome — composed as a single auditable pipeline.**

Three parts of that sentence are individually unremarkable. The **composition** is the contribution, and specifically:

1. **Representations are generated from typed transforms, not hand-picked** — this makes the sensitivity space *enumerable and auditable*, which a manual multi-resolution study is not.
2. **Every comparison uses the same margin against the same baseline** — this makes verdicts *comparable across dimensions*, which ad-hoc sensitivity tables are not.
3. **`INCONCLUSIVE` is preserved and surfaced** — most automated pipelines collapse it into a binary, which is exactly the failure mode the project exists to prevent.

That is a **systems/methodology-integration** contribution. It is publishable in a software or environmental-modelling venue. It is **not** a statistical-methods contribution, and it is **not** an oceanographic-discovery contribution.

### 12.3 Claims the title implies but the work does not support

| Title element | Supported? |
|---|---|
| "Representation-Aware" | **Yes** — demonstrated on 22 representations |
| "Stability Analysis" | **Yes** — equivalence-based, with an explicit undecided class |
| "Multisource" | **No** — one product dominates; in-situ is one month and `UNSUPPORTED` |
| "Ocean Evidence" | **Partially** — surface SST only; depth refused |

A more accurate title for the demonstrated work: *"A representation-aware stability-audit pipeline for satellite sea surface temperature trends: design and single-region evaluation."*

---

## 13. CLAIMS SUPPORTED BY EVIDENCE

Each claim is stated at the **weakest level its evidence supports**, with the tier and the residual caveat.

| # | Claim | Evidence | Tier | Strength | Residual caveat |
|---|---|---|---|---|---|
| 1 | The pipeline computes a HAC-robust trend for the BoB 2021–2025 OISST record. | `REPORTED` `+0.080738`, SE `0.025396`, `p=0.001502` | `REPORTED` | Strong within project | Not re-executed here |
| 2 | Spatial coarsening (`0.25°→2°`) leaves the regional mean trend within `±0.010 °C/yr`. | `Δβ = −0.000034`; independent check `0.000108979` | `REPORTED` | **Strong** | Regional mean only, not spatial pattern |
| 3 | Sampling/subsetting leaves the regional trend within `±0.010`. | `Δβ = +0.000010`; check `0.000553891` | `REPORTED` | **Strong** | Single sampling scheme |
| 4 | Monthly-cadence comparison is **undecidable** with 5 years of data, and the pipeline says so rather than declaring stability. | HAC SE ≈ `0.053`, `N=60`, `INCONCLUSIVE` | `REPORTED` + `INFERRED` arithmetic | **Strong** | Verdict is structurally forced — a property of `N`, not the ocean |
| 5 | The 2021–23 vs 2023–25 trend difference is **not statistically significant**. | `Δβ = +0.0893`, `t=1.08`, `p=0.28` | `REPORTED` | **Strong** | Overlapping windows; covariance unmodelled |
| 6 | Shelf and deep-basin trends differ descriptively. | shelf `+0.095845`, deep `+0.068220` | `REPORTED` | Moderate | No significance test reported for the contrast |
| 7 | Temporal windowing, not spatial coarsening, dominates the perturbation impact in this experiment set. | `98.17%` vs `1.83%` | `REPORTED` + `INFERRED` check | Moderate | Conditional on chosen transforms |
| 8 | The pipeline refuses to fabricate depth structure from skin SST. | `EXP_DEP01` `UNSUPPORTED`; `T1-DEPTH-UNSUPPORTED` | `REPORTED` | **Strong** | Design choice |
| 9 | In synthetic scenarios with known `Δβ`, the pipeline does not convert low power into `STABLE`. | `93%` `INCONCLUSIVE` in SCEN_08 | `REPORTED` | Moderate | Single scenario |
| 10 | In synthetic scenarios, `INCONCLUSIVE` is emitted rather than coerced in underpowered regimes. | SCEN_08 93%; SCEN_01 0% | `REPORTED` | Moderate | Author-chosen scenarios |
| 11 | The system distinguishes statistical significance from representational stability operationally. | `p=0.001502` alongside two `INCONCLUSIVE` | `REPORTED` + `INFERRED` | **Strong** | Core design claim; well instantiated |
| 12 | ARGO shows a `+0.073 °C` warm offset vs OISST at colocated points. | bias `+0.0729`, RMSE `0.2595`, 294 pairs | `REPORTED` | Moderate (descriptive) | One month, 23 dates |
| 13 | A cross-sensor equivalence test on one month of ARGO is not supportable. | TOST `UNSUPPORTED` | `REPORTED` | **Strong** (as a refusal) | Correct scientific restraint |
| 14 | The seasonal diagnostic's type-I calibration gate **fails**. | `60/3982 = 1.5067805%` > `1.5%` | `REPORTED` + reproduced by `T2` harness | **Strong** | The *failure* is well documented |
| 15 | All 1,826 daily OISST files are present and accounted for. | 100% completeness | `REPORTED` | Moderate | Not verified here |
| 16 | The system is architecturally single-authority for mathematics (frontend does not compute statistics). | `VERIFIED IN CODE` module layout + `docs/project/ARCHITECTURE.md` §1.1 | `VERIFIED IN CODE` | **Strong** | Static reading only |

---

## 14. CLAIMS NOT YET SUPPORTED

| # | Claim | Why unsupported | What would be needed |
|---|---|---|---|
| 1 | "OceanX is more accurate / safer than conventional practice." | No fair baseline; Baseline B is a straw man; Baseline A answers a different question. | Paired-difference baseline + manual-sensitivity baseline, independently implemented. |
| 2 | "Results are bit-for-bit reproducible." | `replay_verifications` = 0; `DEF-029A` hash instability; results not regenerated. | Persist replay rows; fix provenance split with governance approval; regenerate. |
| 3 | "The finding is robust / stable overall." | `RSI = 0.5996` = "Representation-Sensitive"; 2/4 comparisons `INCONCLUSIVE`; windowing `UNSTABLE`. | Multi-decadal record; report `S_k` by disposition. |
| 4 | "The Bay of Bengal trend accelerated." | `p = 0.28`; overlapping windows. | Longer record; change-point / trend-break test with proper covariance. |
| 5 | "Multisource evidence corroborates the satellite trend." | One month, 23 dates, `UNSUPPORTED` TOST; RAMA in-domain unusable. | Multi-year, QC'd, bias-corrected in-situ record with formal equivalence test. |
| 6 | "The framework generalizes to other regions/products." | No second region or product executed. | Spatial and product holdout. |
| 7 | "Subsurface structure is representation-stable." | Depth refused by design; never tested. | Depth-aware estimand with real profiles. |
| 8 | "The classification engine is calibrated on real data." | Calibration is synthetic-only. | Real-data ground truth (hard) or semi-synthetic calibration. |
| 9 | "Reversal detection works at 100%." | `100/100` vs `54.0%` contradiction, unresolved. | Reconcile the metric definition; report one number. |
| 10 | "Attribution identifies the cause of instability." | Descriptive variance share, conditional on chosen transforms. | Causal design or explicit non-causal framing. |
| 11 | "RSI is a validated stability index." | No psychometric/statistical validation of the composite; conflates ignorance with disagreement. | Separate axes; sensitivity analysis of weights and cap. |
| 12 | "The system is release-ready / production-grade." | Open defects `DEF-014`, `DEF-018`, `DEF-029A`, `DEF-041` partial; failed calibration gate; un-regenerated results. | Close defects; re-run full gates. |
| 13 | "The independent review accepted the work." | Review archives unreadable; `PHASE_7_5` is self-authored and says "Partially Complete". | Extract archives; report external verdict verbatim. |
| 14 | "Seasonal diagnostics are statistically valid." | Gate fails at `1.5068%`. | Sieve-order remediation, governance-approved. |
| 15 | "Zero false-stable rate is a general property." | The 3 false-stables are all at the exact boundary. | Interior-case stress scenarios; report the interior rate separately. |
| 16 | "The `PROT` margin is physically justified." | It is a project convention (SDR-006); no uncertainty-budget derivation. | Derive from OISST error budget / skin–bulk physics. |
| 17 | "Automation outperforms a careful analyst." | No manual-sensitivity comparator was run. | Run the 22 representations manually and compare time and conclusions. |

---

## 15. RECOMMENDED ACADEMIC POSITIONING

### 15.1 What this work is

A **carefully engineered, unusually honest audit harness** for testing whether an oceanographic trend conclusion survives a declared space of defensible representations, with a principled refusal to conflate "not significant" with "equivalent" and with explicit fail-closed guards where the data cannot support an inference.

The engineering quality is high: single mathematical authority, typed transforms, provenance scaffolding, a `NOT ACCEPTED` calibration gate left visible, and a depth generator that refuses to fabricate.

### 15.2 What this work is not

- Not a new statistical method.
- Not an oceanographic discovery.
- Not a validated multisource system.
- Not a reproducible artifact in its current repository state.
- Not a system that has been benchmarked against a fair baseline.

### 15.3 Positioning options

| Option | Fit | Requirements | Recommended? |
|---|---|---|---|
| **A. Software / methods-implementation paper** (e.g. *Environmental Modelling & Software*, *JOSS*, *Geoscientific Model Development* "model description") | **Best fit.** The contribution is precisely the integration, the auditable representation space, and the `INCONCLUSIVE`-preserving design. | Working install, reproducible tests, docs, fair-ish baseline discussion, honest limitations. Close reproducibility defects first. | **Yes** |
| **B. Application/regional case-study paper** (e.g. *Regional Studies in Marine Science*, AMS/AGU poster) | Good secondary. The BoB windowing + subbasin contrast are real, modest results. | Must *not* claim acceleration; must report `INCONCLUSIVE` frankly; must add a second product or acknowledge single-product limitation. | **Yes, as a companion** |
| **C. Statistical-methodology paper** (e.g. *Environmetrics*, *Technometrics*) | **Poor fit.** No new estimator, no theory, no calibration results that pass. | Would need: a formal estimand, asymptotic results, a fair baseline suite, and the seasonal gate fixed. | **No** |
| **D. Climate-data-science contribution with generalisation claims** | **Not defensible.** One region, one product, five years. | Multi-region, multi-product, multi-decadal. | **No** |
| **E. "Multisource fusion" paper** | **Not defensible.** In-situ evidence is one month and `UNSUPPORTED`. | Multi-year QC'd in-situ with formal equivalence, bias model, and stationarity test. | **No** |

### 15.4 Minimum work to make Option A submittable

1. **Regenerate all results with current code** and persist `replay_verifications` rows — resolves I1/I2.
2. **Governance-approved `DEF-029A` split** into `scientific_provenance_sha256` and `execution_lineage_sha256` — resolves P3.
3. **Reconcile the reversal metric** (`100%` vs `54%`) — resolves I7.
4. **Report both decided and unconditional accuracy** (`97.34%` and `83.71%`) — resolves §7.5.1.
5. **Add one fair baseline**: paired difference with paired SE and no margin, plus a manual-sensitivity tabulation — resolves §5.
6. **Report paired CIs for `REP_1`–`REP_4`** so the TOST dispositions are auditable — resolves S7.
7. **State the calibration gate failure in the abstract-level limitations** — protects against the most damaging reviewer objection.
8. **Correct the title** to match the demonstrated scope, or demonstrate multisource.

### 15.5 Suggested framing

> *We present a representation-aware stability-audit pipeline for satellite SST trend estimation. The pipeline generates a typed space of defensible alternative representations, compares each to a fixed baseline under a pre-declared equivalence margin using a paired moving-block bootstrap, and reports a four-way disposition in which `INCONCLUSIVE` is a first-class outcome. On the 2021–2025 Bay of Bengal NOAA OISST record we find that the regional warming trend (`0.081 °C/yr`, HAC `p = 0.0015`) is invariant to spatial coarsening and sampling (both within `0.001 °C/yr` of the baseline), but undecidable at weekly and monthly cadence because five years of data cannot resolve a `0.010 °C/yr` margin at those cadences. Temporal windowing accounts for 98% of the observed representation sensitivity. We show on 1,400 synthetic replications that the pipeline does not convert low statistical power into a stability claim, and we report a failed type-I calibration gate for the seasonal diagnostic rather than suppressing it.*

That paragraph is **entirely defensible** with current evidence. It claims no novelty for the statistics, no multisource result, no acceleration, and it discloses the failure.

### 15.6 Final positioning verdict

**Publishable as a software/systems contribution with an honest single-region evaluation, after the reproducibility defects are closed.** Not publishable as a statistical-methods or multisource-discovery contribution. The strongest assets are the `INCONCLUSIVE`-preserving design, the spatial invariance result, the explicit temporal-windowing fragility, and the cultural discipline of leaving a failed gate visible. The weakest assets are reproducibility (self-contradicted), baselines (unfair or missing), and scope (one region, one product, one month of in-situ data).

---

## Appendix A — Evidence ledger

| Artifact | Claim sourced | Tier |
|---|---|---|
| `docs/project/PROJECT_OVERVIEW.md` | Title, charter, IS/IS-NOT | `VERIFIED IN CODE` (file read) |
| `docs/project/SCIENTIFIC_METHODOLOGY.md` | Frozen scientific invariants (`PROT`, statuses, Model A, Method A) | `VERIFIED IN CODE` (file read) |
| `PHASE_4C_SCIENTIFIC_DEMONSTRATION_REPORT.md` | Baseline, 5 reps, TOST, RSI, attribution, ARGO/RAMA IDs, colocation | `REPORTED` |
| `archive/remediation_reports/PHASE_7_3_REPRESENTATION_SENSITIVITY_REPORT.md` | 22-experiment matrix, windows, subbasins, `S_k=0.2000`, `EXP_DEP01` | `REPORTED` |
| `archive/remediation_reports/PHASE_7_2_SYNTHETIC_BENCHMARK_REPORT.md` | 1,400 runs, confusion matrix, gates, Baseline A/B, `PROT` sweep, reversal inconsistency | `REPORTED` |
| `archive/remediation_reports/PHASE_7_5_FINAL_SCIENTIFIC_EVALUATION.md` | Metrics table with Wilson CIs, verdict "Partially Complete", threats | `REPORTED` |
| `docs/remediation/PHASE_7_4_MULTISOURCE_RESULTS.json` | Analytical-only multisource status at that date | `REPORTED` |
| `submission/09_PROJECT_STATUS_SUMMARY.md` | Phase status, "results not re-executed", calibration gate | `REPORTED` |
| `docs/research/OCEANX_TASK07_FINAL_SCIENTIFIC_VALIDATION.md` §9 | `DEFECT-ISSUE-1.3` disposition | `REPORTED` |
| `submission/09_PROJECT_STATUS_SUMMARY.md` | `DEF-014/018/029A/041`, `replay_verifications=0` | `REPORTED` |
| `docs/remediation/reproducibility/T2-CALIBRATION-GATE-REPRODUCTION.summary.md` | `60/3982`, expected FAIL, `PASSED` harness | `REPORTED` |
| `docs/remediation/reproducibility/T2-REPRESENTATION-MATRIX.summary.md` | `0.000108979`, `0.000553891` | `REPORTED` |
| `oceanx/oceanx_engine/preprocessing/temporal.py` 55–83 | Half-open inclusive slicing | `VERIFIED IN CODE` |
| `oceanx/oceanx_engine/analysis/stability.py` | TOST, `se_choice`, classification precedence | `VERIFIED IN CODE` (entry points) |
| `oceanx/oceanx_engine/analysis/rsi.py` | RSI Option A, reversal cap `0.30` | `VERIFIED IN CODE` (entry points) |
| `data/sources/argo/*.nc`, `data/sources/rama/*.nc` | File existence (3 + 2) | `VERIFIED` by `glob`; contents `UNKNOWN` |
| `docs/remediation/evidence/phase7_3_representation_radar.svg` | Figure existence | `VERIFIED` by `glob` |

## Appendix B — What this evaluation could not do

1. **Execute anything.** All runtime verification blocked by host permission policy (`permission.rejected`). Zero `VERIFIED BY TEST` claims.
2. **Open the data.** OISST cache, production DB, and in-situ `.nc` files were not read (prohibited / not opened). Variable names, QC flags and units are `UNKNOWN`.
3. **Extract the review archives.** Four external review archives referenced by this evaluation are not included in the published tree; external review verdicts are `UNKNOWN`.
4. **Reconcile the reversal metric.** `100/100` vs `54.0%` could not be resolved from the documents.
5. **Resolve the schema discrepancy.** On-disk schema `3` vs code `SCHEMA_VERSION = 6` is `REPORTED`, not verified.
6. **Verify test counts.** `630 passed / 812 collected` are `REPORTED` and mutually inconsistent.
7. **Produce figures.** No plotting possible without runtime.

Any claim in this document not marked `INFERRED` or `VERIFIED IN CODE` is a transcription of a repository assertion and should be treated as provisional until re-executed in a permitted environment.
