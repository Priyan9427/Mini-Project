# 08 — CLAIMS-TO-EVIDENCE MATRIX

**OceanX V2 — Representation-Aware Stability Analysis of Multisource Ocean Evidence**
**Document ID:** `SUB-08-CLAIMS-MATRIX`
**Version:** 1.0.0
**Date:** 2026-12-02
**Status:** Authoritative for the submission package. Every other document in `submission/` must be consistent with this matrix.

---

## 1. Purpose and rules of use

This matrix is the **single gate** for what the submission may assert. A claim may appear in the report, the presentation, or the demonstration **only if** its status column here permits it, and only in the wording given.

### 1.1 Status taxonomy (do not conflate)

| Status | Definition | What it licenses |
|---|---|---|
| **IMPLEMENTED** | A code path exists and is reachable from a production entry point (API route, CLI script, or orchestration service). | "The system implements …" |
| **TESTED** | An automated test module asserts the behaviour and is **reported** passing. Not re-executed in this environment. | "A test suite covers …" |
| **EMPIRICALLY_DEMONSTRATED** | A real-observation experiment produced the stated result within this project's data scope. | "On the Bay of Bengal record (2021–2025), we find …" |
| **SCIENTIFICALLY_VALIDATED** | Independently replicated by a third party, or confirmed on a held-out region/product. | "Established" / "validated" |
| **PROPOSED** | Designed and documented but never executed. | "We propose …" / "future work" |
| **NOT_SUPPORTED** | Evidence is absent, contradictory, or the experiment failed. | May only be reported **as a limitation or negative result** |

> **Hard rule.** `IMPLEMENTED ≠ TESTED ≠ EMPIRICALLY_DEMONSTRATED ≠ SCIENTIFICALLY_VALIDATED`. The most common failure in this project's own documents is writing "verified" when the correct status is `REPORTED`-only or `IMPLEMENTED`.

### 1.2 Result of the audit, in one line

> **No claim in OceanX currently reaches `SCIENTIFICALLY_VALIDATED`.** The project is single-region, single-product, single-analyst, and its own persistence layer reports `0` replay verifications. The strongest status achieved is `EMPIRICALLY_DEMONSTRATED` for the satellite representation results, and that status is itself conditional on results that were never regenerated after the last code change.

---

## 2. Master matrix

Column key: **Impl** = implementation location; **Test** = test module (reported); **Exp** = experiment/artifact; **Safe** = safe to publish as stated.

### 2.1 Data and provenance

| ID | Claim | Impl | Test | Exp / evidence | Status | Limitation | Safe |
|---|---|---|---|---|---|---|---|
| C-01 | The study uses NOAA OISST v2.1 AVHRR-only daily bulk SST (~0.2 m) on a 0.25° grid, Bay of Bengal 5–15°N / 80–90°E, 2021-01-01 → 2025-12-31. | `oceanx_engine/ingestion/`, `preprocessing/masks.py` | `tests/ingestion/*`, `tests/preprocessing/*` | `PHASE_4C` §2–3 | **EMPIRICALLY_DEMONSTRATED** | Single product; AVHRR-only (no in-situ correction); gap-filled | **Yes** |
| C-02 | The archive contains 1,826/1,826 daily NetCDF files (100% temporal completeness), each `(40, 40)` with 1,517 finite ocean cells and 83 masked land cells. | `ingestion/cache.py` (`NetCDFCache`) | `tests/ingestion/test_cache*.py` | `PHASE_4C` §3; `cache_manifest.json` | **EMPIRICALLY_DEMONSTRATED** (`REPORTED` completeness) | Not re-verified in this environment | **Yes** |
| C-03 | Effective ocean area is 1,152,651.66 km², computed by exact spherical quadrangle integration with `R_E = 6371.007181 km`. | `representation/spherical.py` | `tests/representation/test_spherical*.py` | `PHASE_4C` §2 | **EMPIRICALLY_DEMONSTRATED** | Depends on mask threshold `M_i ≥ 0.50` | **Yes** |
| C-04 | ARGO data were genuinely ingested: 18 floats, 57 profiles, 8,159 raw → 8,152 accepted values, Jan 2024, source ID `argo_b12b502e0dbd`. | `ingestion/argo.py` (per `PHASE_4C`) | `tests/ingestion/test_argo*.py` | `PHASE_4C`; `data/sources/argo/*.nc` (3 files present) | **EMPIRICALLY_DEMONSTRATED** | One month only; file contents not independently re-opened | **Yes, with "one month"** |
| C-05 | In-domain RAMA/BOBOA data are effectively unusable: 1 valid observation of 735 ingested records (734 missing/NaN), source `rama_d8316ed2aa34`. | `ingestion/rama.py` | `tests/ingestion/test_rama*.py` | `PHASE_4C` | **EMPIRICALLY_DEMONSTRATED** (as a negative result) | Out-of-domain RAMA (`8.0°S 65.0°E`) cannot corroborate a Bay of Bengal finding | **Yes — as a negative result only** |
| C-06 | Data provenance is cryptographically reproducible end-to-end. | `orchestration/provenance.py` | `tests/orchestration/test_provenance*.py` | `09_PROJECT_STATUS_SUMMARY.md` (`DEF-029A`) | **NOT_SUPPORTED** | Wall-clock time enters an immutable field; placeholder source checksum; hash differs per run | **No — must be published as an open defect** |

### 2.2 Seven representation dimensions

| ID | Claim | Impl | Test | Exp / evidence | Status | Limitation | Safe |
|---|---|---|---|---|---|---|---|
| C-07 | Seven canonical representation dimensions are **defined** in a single authority module. | `representation/dimensions.py` (`RepresentationDimension`, 7 members) | `tests/representation/test_dimensions*.py` | `VERIFIED IN CODE` | **IMPLEMENTED** | Definition ≠ execution | **Yes** |
| C-08 | **Four** dimensions are fully executable end-to-end: `spatial_resolution`, `temporal_resolution`, `sampling_density`, `spatial_subdomain`. | `representation/dimensions.py::DIMENSION_CAPABILITIES` | `tests/representation/*`; `tests/orchestration/test_spatial_subdomain_e2e.py` | `VERIFIED IN CODE`; `PHASE_4C` (spatial, temporal); subdomain API e2e test present (not re-run in this audit) | **IMPLEMENTED + E2E TEST PRESENT** | Static declaration plus an end-to-end API test for the subdomain path | **Yes** |
| C-09 | `temporal_window` is **partially** implemented. | same capability table | `tests/orchestration/test_investigation*.py` | `VERIFIED IN CODE`; `PHASE_7_3` windows | **IMPLEMENTED (partial)** | Boundary/season semantics restricted | **Yes — must say "partial"** |
| C-10 | `spatial_subdomain` is **IMPLEMENTED_AND_EXECUTABLE** in the general pipeline. | same capability table | `tests/orchestration/test_spatial_subdomain_e2e.py` | `VERIFIED IN CODE`; e2e test present (not re-run in this audit) | **IMPLEMENTED + E2E TEST PRESENT** | Phase 7.3 headline subbasin results came from a bespoke script; the product path (API → `COMPLETED` → persisted bbox → nested-support comparison → replay) is separately covered | **Yes** |
| C-11 | `depth_regime` is **UNSUPPORTED**: the generator refuses to fabricate subsurface structure from skin/bulk SST. | `DepthRepresentationGenerator` | `tests/orchestration/test_representation_generators.py` | `T1-DEPTH-UNSUPPORTED` | **IMPLEMENTED (refusal)** | No empirical depth experiment exists | **Yes — as a design strength** |
| C-12 | `source_composition` is **SCHEMA_ONLY** in the general pipeline. | same capability table | — | `VERIFIED IN CODE` | **IMPLEMENTED (identity only)** | Cross-sensor comparison is therefore not a first-class product capability | **Yes — as a limitation** |
| C-13 | All seven dimensions are empirically exercised and comparable. | — | — | — | **NOT_SUPPORTED** | Only 4 fully executable; 1 partial; 1 schema-only; 1 unsupported | **No** |

### 2.3 Statistical inference

| ID | Claim | Impl | Test | Exp / evidence | Status | Limitation | Safe |
|---|---|---|---|---|---|---|---|
| C-14 | Harmonic OLS with annual cycle is fitted by QR decomposition; `β₁` is the linear trend in °C/yr. | `regression/harmonic.py` | `tests/regression/*` | `PHASE_4C` §4 | **IMPLEMENTED + TESTED** | Linear trend + annual harmonic only | **Yes** |
| C-15 | Newey–West HAC covariance with Bartlett kernel is used for serial-correlation-robust inference. | `analysis/hac.py` | `tests/analysis/test_hac*.py` | `PHASE_4C` §4 | **IMPLEMENTED + TESTED** | Method is established prior art (1987) | **Yes** |
| C-16 | Baseline trend is `+0.080738 °C/yr` (HAC SE `0.025396`, 95% CI `[+0.030929, +0.130548]`, `t = 3.1791`, `p = 0.001502`, `R² = 0.4406`, amplitude `0.720764 °C`, phase `2.8356 rad`, N = 1,826). | `regression/`, `analysis/hac.py` | `tests/regression/test_harmonic*.py` | `PHASE_4C` §4 | **EMPIRICALLY_DEMONSTRATED** | Results not regenerated after `temporal.py` fix | **Yes, with the caveat stated** |
| C-17 | Schuirmann TOST at `α = 0.05` against `PROT = ±0.010 °C/yr` produces a four-way disposition (`STABLE` / `UNSTABLE` / `INCONCLUSIVE` / `DIRECTIONAL_REVERSAL`, plus `INVALID`). | `analysis/stability.py` | `tests/analysis/test_tost.py` | `PHASE_4C` §6 | **IMPLEMENTED + TESTED + EMPIRICALLY_DEMONSTRATED** | TOST is established prior art (1987) | **Yes** |
| C-18 | Uncertainty routing (`se_choice="auto"`): paired PMBB for same-cadence, independent SE for cross-cadence. | `analysis/stability.py`, `analysis/paired.py` | `tests/analysis/test_tost.py`, `test_paired*.py` | `T1-CADENCE-ROUTING` | **IMPLEMENTED + TESTED** | Method B covariance is deliberately fail-closed | **Yes** |
| C-19 | Paired MBB is seeded and bit-reproducible for a fixed seed and block length. | `analysis/bootstrap.py` | `tests/analysis/test_bootstrap*.py` | `T1-PMBB-SEED-DETERMINISM` | **TESTED** (`REPORTED` PASS) | Component-level only, not experiment-level replay | **Yes — say "component-level"** |
| C-20 | Politis–White automatic block-length selection is used. | `analysis/bootstrap.py::select_politis_white_block_length` | `tests/analysis/test_block_length*.py` | `PHASE_7_2` | **IMPLEMENTED + TESTED** | Established prior art (2004/2009) | **Yes** |

### 2.4 Stability results

| ID | Claim | Impl | Test | Exp / evidence | Status | Limitation | Safe |
|---|---|---|---|---|---|---|---|
| C-21 | Spatial coarsening to 0.50° and 1.00° preserves the regional trend within `PROT` (`Δβ = −0.000034` and `+0.000010`; paired SE `0.000051` / `0.000093`). | `representation/builder.py`, `analysis/paired.py` | `tests/representation/*` | `PHASE_4C` §6; `T2-REPRESENTATION-MATRIX` | **EMPIRICALLY_DEMONSTRATED** | Regional mean trend only — spatial *pattern* invariance untested | **Yes** |
| C-22 | Weekly and monthly cadence comparisons are `INCONCLUSIVE` (90% CI `[−0.131662, +0.129069]` and `[−0.136093, +0.138252]`; max TOST `p` `0.4563` / `0.4574`). | `analysis/stability.py` | `tests/analysis/test_tost.py` | `PHASE_4C` §6 | **EMPIRICALLY_DEMONSTRATED** | Verdict is structurally forced by N (262 / 60), not by ocean fragility | **Yes — with the power explanation** |
| C-23 | Zero directional reversals were observed across the four comparisons (`0/4`), under a `0.002 °C/yr` noise floor. | `analysis/stability.py::check_directional_reversal` | `tests/analysis/test_stability*.py` | `PHASE_4C` §6 | **EMPIRICALLY_DEMONSTRATED** | "0/4" is jointly a property of data **and** of the noise floor; floor sensitivity unreported | **Yes — with the noise-floor caveat** |
| C-24 | Temporal windowing dominates representation sensitivity: early (2021–23) `+0.036615`, mid (2021–24) `+0.153248`, late (2023–25) `+0.125943` °C/yr. | `preprocessing/temporal.py`, bespoke Phase 7.3 harness | `tests/preprocessing/test_temporal*.py` | `PHASE_7_3` | **EMPIRICALLY_DEMONSTRATED** | 22-experiment matrix; overlapping windows; bespoke harness | **Yes** |
| C-25 | The early-vs-late window difference (`Δβ = +0.0893 °C/yr`, SE `0.0827`, `t = 1.08`, `p = 0.28`) is **not statistically significant**, so no acceleration claim is made. | — | — | `PHASE_7_3`; `PHASE_7_5` §6.3 | **EMPIRICALLY_DEMONSTRATED** (as a null result) | Windows share 2023; covariance unmodelled | **Yes — as a null result** |
| C-26 | Shelf (`+0.095845`) and deep-basin (`+0.068220`) subdomains differ descriptively by `0.0276 °C/yr`. | bespoke Phase 7.3 harness | — | `PHASE_7_3` | **EMPIRICALLY_DEMONSTRATED (descriptive)** | No significance test reported; headline comparison came from a bespoke harness (the product pipeline is executable and e2e-tested for subdomains, but this result was not regenerated through it) | **Yes — descriptive only** |

### 2.5 RSI and attribution

| ID | Claim | Impl | Test | Exp / evidence | Status | Limitation | Safe |
|---|---|---|---|---|---|---|---|
| C-27 | RSI Option A is computed as a coverage-adjusted mean of per-representation `S_k`, capped at `0.30` on directional reversal. | `analysis/rsi.py` | `tests/analysis/test_rsi*.py` | `T1-RSI-OPTION-A` | **IMPLEMENTED + TESTED** | Composite index of a project-specific construction, not a validated statistic | **Yes** |
| C-28 | The observed `RSI = 0.599558` maps to "Representation-Sensitive" (the band immediately below "Moderately Stable"). | `analysis/rsi.py::categorize_rsi` (0.60 threshold) | `tests/analysis/test_rsi*.py` | `PHASE_4C` §8 | **EMPIRICALLY_DEMONSTRATED** | RSI conflates `UNSTABLE` (disagreement) with `INCONCLUSIVE` (ignorance) | **Yes — with both caveats** |
| C-29 | Attribution decomposes perturbation impact as 98.17% temporal (`I = 0.001188`) and 1.83% spatial (`I = 0.00002209`). | `stability/attribution.py`, `analysis/attribution.py` | `tests/analysis/test_attribution*.py` | `PHASE_4C` §9 | **EMPIRICALLY_DEMONSTRATED (descriptive)** | Share of *declared* perturbation, not causal identification | **Yes — never as "caused by"** |
| C-30 | Attribution recovers the true changed dimension with 100% consistency in synthetic benchmarks. | `analysis/attribution.py` | `tests/analysis/test_phase7_2*.py` | `PHASE_7_2` §4 | **TESTED (synthetic)** | Measures metadata bookkeeping, not scientific insight; author-chosen scenarios | **Yes — as "structural consistency"** |
| C-31 | RSI is a scientifically validated measure of oceanographic stability. | — | — | — | **NOT_SUPPORTED** | No external validation; no psychometric-style validation; mixes disagreement with ignorance | **No** |

### 2.6 Calibration and power

| ID | Claim | Impl | Test | Exp / evidence | Status | Limitation | Safe |
|---|---|---|---|---|---|---|---|
| C-32 | Synthetic ground-truth validation: 1,400 Monte Carlo runs over 14 scenarios; decided accuracy 97.34% (1,172/1,204); sensitivity 99.54% (652/655); specificity 94.72% (520/549); critical false-stable 0.46% (3/655). | `benchmarks/` | `tests/analysis/test_phase7_2_synthetic_benchmarks.py` (8/8 reported) | `PHASE_7_2` §3–4 | **TESTED + EMPIRICALLY_DEMONSTRATED (synthetic only)** | Author-chosen scenarios; ground truth by construction; boundary cases labelled as truth | **Yes — labelled "synthetic"** |
| C-33 | Unconditional accuracy over all 1,400 runs is 83.71% (1,172/1,400). | arithmetic | — | `INFERRED` from `PHASE_7_2` confusion matrix | **EMPIRICALLY_DEMONSTRATED (synthetic)** | The source reports only the conditional figure; both must be shown | **Yes — mandatory to report both** |
| C-34 | The pipeline gates low power into `INCONCLUSIVE` rather than `STABLE`: 93% (93/100) in SCEN_08. | `analysis/stability.py` | `tests/analysis/test_phase7_2*.py` | `PHASE_7_2` §3 | **TESTED (synthetic)** | Single scenario; 196/1,400 overall abstention rate | **Yes** |
| C-35 | Reversal detection accuracy is 100% (100/100). | — | — | `PHASE_7_5` §4 **vs** `PHASE_7_2` §3 (`SCEN_04` reversal rate 54.0%) | **NOT_SUPPORTED** | Two mutually inconsistent figures for the same quantity; unresolved | **No — publish the contradiction** |
| C-36 | The seasonal diagnostic's conditional type-I error is 1.5067805% (60/3,982; 95% Wilson CI ≈ [1.17%, 1.93%]) against a pre-declared 1.5% ceiling → gate **NOT ACCEPTED**. | `analysis/seasonal_bootstrap.py` | `tests/analysis/test_seasonal*.py` | `T2-CALIBRATION-GATE-REPRODUCTION`; `DEFECT-ISSUE-1.3` | **EMPIRICALLY_DEMONSTRATED (failure)** | Suspected AR(p≤6) sieve truncation is a *hypothesis*, not a confirmed cause | **Yes — as a disclosed failure** |
| C-37 | The calibration gate passes. | — | — | — | **NOT_SUPPORTED** | Directly contradicted by C-36 | **No** |

### 2.7 Reproducibility and replay

| ID | Claim | Impl | Test | Exp / evidence | Status | Limitation | Safe |
|---|---|---|---|---|---|---|---|
| C-38 | Canonical JSON (RFC 8785) hashing is key-order invariant and rejects NaN. | `orchestration/provenance.py` | `tests/orchestration/test_canonical*.py` | `T1-REPLAY-CANONICAL` | **TESTED** | Component-level | **Yes** |
| C-39 | Replay verification is persisted and auditable for the headline experiment. | `orchestration/persistence.py::replay_verifications` | `tests/orchestration/test_replay*.py` | `09_PROJECT_STATUS_SUMMARY.md`: **0 rows** | **NOT_SUPPORTED** | The table exists and a `POST /experiments/{id}/replay` route exists, but no replay row was ever persisted | **No** |
| C-40 | The headline results are bit-for-bit reproducible by replay. | — | — | `PHASE_7_5` §4 ("100.00%") vs 0 replay rows | **NOT_SUPPORTED** | No replay exists to substantiate the claim | **No** |
| C-41 | The headline results were produced by the current code. | — | — | `09_PROJECT_STATUS_SUMMARY.md` ("results re-executed: No"); `temporal.py` end-date fix is newer | **NOT_SUPPORTED** | Identified drift `−3.72e-05` / `+6.60e-05 °C/yr` (0.37% / 0.66% of `PROT`) | **No — results must be labelled "pre-fix"** |

### 2.8 Multisource

| ID | Claim | Impl | Test | Exp / evidence | Status | Limitation | Safe |
|---|---|---|---|---|---|---|---|
| C-42 | ARGO is warmer than colocated OISST by `+0.0729 °C` (RMSE `0.2595 °C`, 294 pairs over 23 dates). | `api/services/multisource_service.py` | `tests/api/test_sources*.py` | `PHASE_4C` §11 | **EMPIRICALLY_DEMONSTRATED (descriptive)** | One month; 23 dates; bias stationarity untested | **Yes — descriptive only** |
| C-43 | Cross-sensor equivalence is formally `UNSUPPORTED` on the available in-situ data. | `analysis/stability.py` | `tests/analysis/test_tost.py` | `PHASE_4C` §11 | **EMPIRICALLY_DEMONSTRATED (as a refusal)** | Correct scientific restraint | **Yes — as a refusal** |
| C-44 | Multisource evidence strengthens the robustness of the satellite conclusion. | — | — | — | **NOT_SUPPORTED** | One month, no formal equivalence, RAMA in-domain unusable | **No** |
| C-45 | The system is a "multisource" stability-analytics platform. | — | — | — | **NOT_SUPPORTED (as a demonstrated capability)** | Title-level aspiration; ingestion exists but inference does not | **No — restrict to "multisource ingestion + descriptive comparison"** |

### 2.9 Workflow, security, platform

| ID | Claim | Impl | Test | Exp / evidence | Status | Limitation | Safe |
|---|---|---|---|---|---|---|---|
| C-46 | A researcher can configure, execute, inspect, export, and replay an investigation through a React UI backed by a FastAPI service. | `frontend/src/views/*` (14 views), 9 routers | `frontend/src/test/*` (36 reported), `tests/api/*` | `PHASE_7_1` 14-step audit | **IMPLEMENTED + TESTED** | Not exercised in this environment (no runtime) | **Yes** |
| C-47 | Multi-tenant isolation and RBAC are enforced server-side (`admin` / `researcher` / `auditor`), with fail-closed startup when no credentials are configured. | `api/security/auth.py` | `tests/api/test_auth*.py`, `tests/security/*` | `VERIFIED IN CODE` | **IMPLEMENTED + TESTED** | Tenant isolation at the API layer; `DEF-041` leaves `OCEANX_DATA_DIR` pointing at production `data/` in some paths | **Yes — with DEF-041 disclosed** |
| C-48 | The frontend performs no statistical computation (Single Mathematical Authority). | `frontend/src/` (presentational) | `frontend/src/test/*` | `VERIFIED IN CODE` (module layout); `docs/project/ARCHITECTURE.md` §1.1 | **IMPLEMENTED** | Static reading; invariants enforced by convention and review | **Yes** |
| C-49 | The system is production-ready / release-ready. | — | — | Open `DEF-014`, `DEF-018`, `DEF-029A`, `DEF-041` (partial); failed calibration gate; un-regenerated results | **NOT_SUPPORTED** | Say "research prototype, research-grade" | **No** |
| C-50 | The system is a novel statistical method. | — | — | — | **NOT_SUPPORTED** | All estimators are established prior art (1987–2009) | **No** |

---

## 3. Status distribution

Counted by the **highest** status each claim achieves (a claim listed as `IMPLEMENTED + TESTED` counts once, under `TESTED`). The 50 rows in §2 sum exactly to the 50 below.

| Status | Count | Claims |
|---|---:|---|
| IMPLEMENTED (highest status) | 6 | C-07, C-09, C-10, C-11, C-12, C-48 |
| TESTED (highest status, not empirically demonstrated) | 12 | C-08, C-14, C-15, C-18, C-19, C-20, C-27, C-30, C-34, C-38, C-46, C-47 |
| EMPIRICALLY_DEMONSTRATED (highest status) | 20 | C-01…C-05, C-16, C-17, C-21…C-26, C-28, C-29, C-32, C-33, C-36, C-42, C-43 |
| SCIENTIFICALLY_VALIDATED | **0** | — |
| NOT_SUPPORTED | 12 | C-06, C-13, C-31, C-35, C-37, C-39, C-40, C-41, C-44, C-45, C-49, C-50 |
| **Total** | **50** | |

> The decisive figures are **0 validated** and **12 unsupported**. The 20 "empirically demonstrated" claims are all conditional: single region, single product, single analyst, and (for the headline results) not regenerated since the last code change.

---

## 4. Proposed-but-unexecuted items (must never appear as results)

| ID | Proposal | Where it is described | Why it is not a result |
|---|---|---|---|
| P-01 | Physical ARGO/RAMA depth-aware multisource stability analysis | `PHASE_7_5` §7 recommendation 1 | In-situ record is one month; `depth_regime` is `UNSUPPORTED` |
| P-02 | Multi-decadal (25-year) extension for cadence power | `PHASE_7_5` §7 recommendation 2 | Data not acquired |
| P-03 | Seasonally-standardized MBB (SDR-010) | `docs/decisions/SDR-010_*.md` | Specification only |
| P-04 | Method B covariance adoption for cross-sensor inference | `analysis/method_b_contract.py` (fail-closed) | Deliberately blocked pending calibration model |
| P-05 | Distributed multi-node execution (Celery/Redis) | `ARCHITECTURE.md` §8 | Deferred post-V2 |
| P-06 | Representation-space search / optimal-representation selection | Not implemented | Not designed either |

---

## 5. Publishability verdict per section of the submission

| Document section | May use | Must avoid |
|---|---|---|
| Abstract | C-01…C-05, C-16, C-21, C-22, C-28, C-32, C-36 | Any superlative; "validated"; "multisource robustness"; "reproducible" |
| Introduction / motivation | Problem framing | Claiming the problem is new |
| Methodology | C-14, C-15, C-17, C-18, C-27 | Claiming TOST/HAC/MBB novelty |
| Architecture | C-07…C-12, C-46…C-48 | Describing schema-only dimensions as implemented |
| Results | C-16, C-21…C-29, C-32, C-33, C-36, C-42, C-43 | C-35, C-40, C-44 |
| Discussion | All, with statuses | C-31, C-45, C-49, C-50 |
| Limitations | C-06, C-13, C-31, C-35, C-37, C-39, C-40, C-41, C-44, C-49 | — |
| Conclusion | C-07…C-12, C-21…C-29 | Comparative superiority claims |
| Demonstration | C-46 plus live-only behaviour | Any pre-recorded result presented as live |

---

## 6. Wording substitutions (mandatory)

| Do not write | Write |
|---|---|
| "validated" | "demonstrated on the Bay of Bengal record" |
| "reproducible" | "seeded and deterministic at component level; end-to-end replay not yet persisted" |
| "multisource analysis" | "satellite-derived analysis with a descriptive one-month in-situ comparison" |
| "verified" (without qualification) | "reported" / "tested by module X" |
| "seven dimensions analysed" | "seven dimensions defined; four fully executable end-to-end" |
| "97.34% accuracy" | "97.34% decided accuracy (1,172/1,204); 83.71% across all 1,400 runs" |
| "100% reversal detection" | "reversal metric currently inconsistent between two project reports; withdrawn pending reconciliation" |
| "production-ready" | "research-grade prototype" |
| "novel method" | "integration and operationalization of established methods" |

---

**End of document.** Downstream documents: `01`, `02`, `03`, `04`, `05`, `06`, `07`, `09`.
