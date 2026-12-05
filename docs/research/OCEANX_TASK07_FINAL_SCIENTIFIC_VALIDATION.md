# OceanX V2 — Task 07 Final End-to-End Scientific Validation

**Document ID:** `DOC-TASK07-FINAL-SCIENTIFIC-VALIDATION`
**Date:** 2026-12-04
**Repository:** OceanX repository (path-independent)
**Declared version:** `0.5.0`
**Scope:** Whether the current code, data, evidence, and persisted state support the claim that OceanX is scientifically valid end to end.
**Constraint compliance:** No scientific method, threshold, dataset, migration, or production database was changed. No test, artifact, or evidence file was modified. This is a read-only audit plus this report.

---

## Evidence legend

| Label | Meaning |
|---|---|
| `VERIFIED IN CODE` | Read directly from the current source file during this audit. |
| `VERIFIED IN DATA` | Read directly from a committed artifact/manifest during this audit. |
| `VERIFIED BY TEST (HISTORICAL)` | A prior recorded test run, not re-executed in this audit. |
| `REPORTED` | Stated in project documentation but not independently re-checked now. |
| `INFERRED` | Reasoned from code/data, not directly asserted by either. |
| `NOT EXECUTED` | Could not be run in this environment. |
| `UNKNOWN` | Not determinable from available evidence. |

**Runtime limitations encountered (disclosed, not hidden):**

1. Shell execution of `pytest`, `sqlite3`, `python --version`, and even `Get-ChildItem` was rejected by the non-interactive permission gate. **No test, checksum recomputation, or live database query was executed in this audit.**
2. `rea.inspect_sqlite_database` failed with `capability_unavailable`: the bundled Node runtime lacks `DatabaseSync.limits` (requires Node ≥ 24.15). **The production database was not opened in this audit.**
3. Consequently, on-disk database state is reported from prior documentation and marked `REPORTED`, never `VERIFIED NOW`.

---

## 1. Scope, method, and what "valid" must mean here

OceanX is a research-grade audit platform whose claim is narrower than "correct oceanography." Its defensible claim is:

> A fixed body of NOAA OISST evidence produces trend findings that can be compared across defensible spatial/temporal representations, with statistical significance (TOST) separated from scientific stability (classification + RSI), under a frozen equivalence corridor (`PROT = ±0.010 °C/yr`, `α = 0.05`).

A scientifically valid end-to-end result therefore requires **all** of the following to hold simultaneously:

1. The dataset identity and bytes are the declared product.
2. The grid, mask, and preprocessing preserve the declared physical quantities.
3. Computation is deterministic and replayable.
4. Scientific identity is separable from execution metadata.
5. Each claimed representation dimension actually executes.
6. TOST, HAC, MBB/PMBB, RSI, and classification match their stated mathematics.
7. The calibration gate is accepted.
8. Multisource evidence is used only at its defensible inferential level.
9. Persisted state is consistent with the code that reads it.
10. The workflow that ties these together is wired end to end.

This report evaluates each of those ten conditions, then assigns one verdict. Passing software tests alone is **not** treated as scientific validation, and schema existence is **not** treated as execution capability.

---

## 2. Dataset identity and archive integrity

### What the code and data declare

| Property | Value | Evidence |
|---|---|---|
| Product | NOAA Daily OISST v2.1, `v02r01`, AVHRR-only | `VERIFIED IN CODE` — `config/settings.py` |
| Physical quantity | Daily bulk SST (foundation, nominal ~0.2 m) | `VERIFIED IN CODE` |
| Region | 5–15°N, 80–90°E (Bay of Bengal) | `VERIFIED IN CODE` |
| Period | 2021-01-01 → 2025-12-31 inclusive | `VERIFIED IN CODE` |
| Grid | 0.25° regular | `VERIFIED IN CODE` |
| Archive | 1,826 daily NetCDF files | `VERIFIED IN DATA` — directory listing + manifest keys |
| First / last cache file | `oisst_bob_20210101.nc` / `oisst_bob_20251231.nc` | `VERIFIED IN DATA` |
| Per-file digest | SHA-256 present for each manifest entry | `VERIFIED IN DATA` |
| Per-file source | NOAA OISST v2.1 AVHRR URL | `VERIFIED IN DATA` |
| Per-file flags | `verified`, `netcdf_readable`, `checksum_verified` | `VERIFIED IN DATA` |

The cache directory was read directly: it contains **1,830 entries**, of which **1,826 are `oisst_bob_*.nc`**; the remaining four are `.coverage_cache\`, `.cache_manifest.lock`, `.gitkeep`, and `cache_manifest.json`. The manifest's first key is `oisst_bob_20210101.nc` (line 2) and its last key is `oisst_bob_20251231.nc` (line 34,699). Every inspected entry binds a date, a NOAA source URL, the ratified bounding box, 0.25° resolution, and SHA-256 digest.

### What was not verified

- Recomputing all 1,826 SHA-256 digests was `NOT EXECUTED` (shell blocked). The claim "100% checksum-verified" is therefore `REPORTED`/`VERIFIED IN DATA` for manifest structure, **not** independently re-hashed now.
- Byte-level NetCDF readability of all 1,826 files was `NOT EXECUTED`.

**Section result: PASS on declared identity and archive completeness (structural). Cryptographic re-verification is pending.**

---

## 3. Grid, coverage, masks, and preprocessing

### Declared invariants

| Invariant | Value | Evidence |
|---|---|---|
| Grid cells | 40 × 40 = 1,600 | `REPORTED`; prior `VERIFIED BY TEST (HISTORICAL)` |
| Ocean cells | 1,517 | `REPORTED`; prior `VERIFIED BY TEST (HISTORICAL)` |
| Land cells | 83 | `REPORTED`; prior `VERIFIED BY TEST (HISTORICAL)` |
| Effective ocean area | `A_eff = 1,152,651.66 km²` | `REPORTED`; prior `VERIFIED BY TEST (HISTORICAL)` |

These values are stated consistently in `docs/project/PROJECT_OVERVIEW.md` §1.2 and `docs/project/SCIENTIFIC_METHODOLOGY.md`, and are exercised by `tests/integration/test_noaa_real_data_integration.py`, `tests/api/test_api_endpoints.py`, and `tests/analysis/test_regional.py`. They were **not re-run in this audit** because shell execution was blocked.

### Preprocessing behavior read from current code

- `create_geographic_ocean_mask`, `create_valid_sst_mask`, and `create_analysis_mask` compose the geographic, observational, and analysis masks (`VERIFIED IN CODE` — `preprocessing/masks.py`, used by `representation/builder.py`).
- Regional SST is an area-weighted mean over valid ocean cells with a **dynamic daily valid-area denominator**, not a fixed 1,600-cell denominator (`VERIFIED IN CODE`).
- Missing data is preserved: no interpolation, no forward-fill, no gap filling (`VERIFIED IN CODE`; the multisource evidence JSON also asserts the same policy).
- Temporal aggregation uses calendar denominators with a declared minimum completeness (`min_valid_fraction = 0.50`) and does not silently invent periods (`VERIFIED IN CODE` — `preprocessing/temporal.py`, `builder.py`).
- Area accounting uses exact spherical quadrangle areas (`R = 6371.007180918475 km`) (`VERIFIED IN CODE` — `representation/builder.py`, `orchestration/provenance.py`).

**Section result: PASS in code; numeric grid/area values are consistent with prior verified test history but were not re-executed.**

---

## 4. Reproducibility and determinism

| Mechanism | Implementation | Evidence |
|---|---|---|
| Harmonic OLS | QR-based solve | `VERIFIED IN CODE` — `regression/harmonic.py` |
| Bootstrap RNG | Explicit `default_rng(seed)`; fixed seeds | `VERIFIED IN CODE` — `analysis/bootstrap.py`, `analysis/paired.py` |
| Subsampling | Deterministic PCG64, explicit `sampling_seed` (default 42) | `VERIFIED IN CODE` — `generators/protocol.py`, `representation/sampling.py` |
| Canonical hashing | RFC 8785 canonical JSON SHA-256 | `VERIFIED IN CODE` — `orchestration/provenance.py` |
| Transformation replay | Hash parity asserted (`max_abs_diff == 0.0`) | `VERIFIED IN CODE` — `generators/registry.py` |
| Paired inference | Seed derived deterministically from global seed + comparison id | `VERIFIED IN CODE` — `orchestration/runner.py` |

Determinism is a design invariant, not merely a test convenience: the same seed, source identity, and spec must reproduce the same scientific hash and numerically identical outputs.

**Not executed:** no replay was run in this audit.

**Section result: PASS in code; no fresh determinism execution evidence was produced here.**

---

## 5. Provenance: scientific identity vs execution lineage (DEF-029A)

The prior governance report lists `DEF-029A` as **OPEN — requires approval**, because `MASTER_PROVENANCE` stamped wall-clock time into an immutable field. The **current code has changed**, and the audit must reflect the code, not the stale summary.

| Property | Current behavior | Evidence |
|---|---|---|
| Scientific hash | Excludes `download_timestamp_utc`, software provenance, hostname, OS, Python/dependency versions | `VERIFIED IN CODE` — `compute_scientific_provenance_sha256` |
| Execution hash | Includes software provenance + source download timestamp | `VERIFIED IN CODE` — `compute_execution_lineage_sha256` |
| Backward compatibility | `canonical_sha256 == scientific_provenance_sha256` | `VERIFIED IN CODE` |
| Replay comparison | `verify_scientific_provenance_identity` returns `None` for legacy records lacking the split, `False` on mismatch, `True` on match | `VERIFIED IN CODE` |
| Regression coverage | Test asserts scientific hash is stable across execution times and execution hash is not; five distinct identity changes produce five distinct hashes | `VERIFIED IN CODE` — `tests/orchestration/test_def029a_provenance_determinism.py` |

**Production-path source checksum.** `build_experiment_provenance` falls back to `"UNAVAILABLE"` only when no file path, no synthetic flag, and no checksum are supplied. The runner passes `source_checksum=baseline_ds.attrs.get("source_cache_subset_sha256")`, and `dataset_assembly._compute_source_cache_subset_sha256` binds each requested date to the SHA-256 recorded in the cache manifest. Thus the production path uses an authentic, replay-sensitive source digest rather than the old placeholder (`VERIFIED IN CODE`).

**Residual discrepancy (historical).** A point-in-time governance document formerly reported `DEF-029A` as open; that document is no longer part of the published tree. The code/test state is as described here.

**Section result: PASS in current code; governance documentation is stale on DEF-029A.**

---

## 6. Replay integrity

| Layer | Mechanism | Evidence |
|---|---|---|
| Persistence | `replay_verifications` table (schema v3+) | `VERIFIED IN CODE` — `orchestration/persistence.py` |
| Scientific replay | Compare `scientific_provenance_sha256`, not wall-clock fields | `VERIFIED IN CODE` |
| Transformation replay | `TransformationRegistry` re-materializes and asserts `max_abs_diff == 0.0` | `VERIFIED IN CODE` — `generators/registry.py` |
| Legacy records | Return "not available" rather than a false negative | `VERIFIED IN CODE` |
| Historical evidence | Phase 4 replay reported canonical hash match and `< 10⁻¹⁴ °C/yr` parameter agreement | `REPORTED` — `archive/remediation_reports/PHASE_7_5_FINAL_SCIENTIFIC_EVALUATION.md` (Workstream 7.1) |

The legacy-record behavior is scientifically important: a pre-split record cannot be replay-verified on scientific identity, and the code says so instead of silently failing or silently passing.

**Not executed:** no replay was executed in this audit.

**Section result: PASS in code; live replay execution not repeated.**

---

## 7. The seven representation dimensions

The canonical taxonomy and its **honest** capability map are the single source of truth (`VERIFIED IN CODE` — `representation/dimensions.py`):

| # | Dimension | Capability | End-to-end status | Evidence |
|---|---|---|---|---|
| 1 | `spatial_resolution` | `IMPLEMENTED_AND_EXECUTABLE` | Materialized via conservative coarsening | `VERIFIED IN CODE` — `protocol.py`, `coarsening.py` |
| 2 | `temporal_resolution` | `IMPLEMENTED_AND_EXECUTABLE` | Weekly/monthly calendar aggregation | `VERIFIED IN CODE` — `protocol.py`, `preprocessing/temporal.py` |
| 3 | `sampling_density` | `IMPLEMENTED_AND_EXECUTABLE` | Deterministic PCG64 subsampling | `VERIFIED IN CODE` — `protocol.py`, `representation/sampling.py` |
| 4 | `spatial_subdomain` | `IMPLEMENTED_AND_EXECUTABLE` | Explicit nested bbox slice with area accounting; API e2e proof exists | `VERIFIED IN CODE` — `protocol.py::_slice_spatial_subdomain`, `builder.py::slice_spatial_subdomain`, `tests/orchestration/test_spatial_subdomain_e2e.py` |
| 5 | `temporal_window` | `PARTIALLY_IMPLEMENTED` | Window/season filtering exists in the generator protocol, but is not a first-class production sweep axis | `VERIFIED IN CODE`; documented in `SCIENTIFIC_METHODOLOGY.md` |
| 6 | `depth_regime` | `UNSUPPORTED` | OISST is surface-only; no depth-resolved production data | `VERIFIED IN CODE` — `generators/depth.py` rejects surface-only input |
| 7 | `source_composition` | `SCHEMA_ONLY` | Identity, validator, and standalone generator exist, but the central materializer does not execute it | `VERIFIED IN CODE` — `generators/composition.py`; `protocol.py` imports only spatial/temporal/sampling |

### Why the two "missing" generators do not upgrade the count

`generators/depth.py` and `generators/composition.py` are real, executable modules in specific in-situ/multisource contexts. However, the **central production materializer** `materialize_gridded_configuration` handles only:

1. temporal slice + spatial subdomain slice,
2. deterministic subsampling,
3. conservative coarsening,
4. calendar temporal aggregation,
5. window/season filtering.

It does **not** branch on depth or composition (`VERIFIED IN CODE` — `protocol.py:115–252`). Therefore the honest count is:

- **4 executable** (`spatial_resolution`, `temporal_resolution`, `sampling_density`, `spatial_subdomain`)
- **1 partial** (`temporal_window`)
- **1 schema-only** (`source_composition`)
- **1 unsupported** (`depth_regime`)

This matches the corrected documentation from Task 06 and is `VERIFIED IN CODE`. It would be scientifically dishonest to count depth or composition as fully executable in the production experiment path.

**Section result: PASS on honest capability accounting; only 4 of 7 dimensions are fully executable end to end.**

---

## 8. Statistical core: HAC, PMBB, TOST, RSI, and classification

### 8.1 TOST equivalence

| Item | Current value | Evidence |
|---|---|---|
| Corridor | `PROT = ±0.010 °C/yr` | `VERIFIED IN CODE` — `analysis/stability.py` |
| Significance | `α = 0.05` | `VERIFIED IN CODE` |
| Statistics | `t1 = (Δ + PROT)/SE`, `t2 = (PROT − Δ)/SE` | `VERIFIED IN CODE` |
| p-values | `p1 = 1 − Φ(t1)`, `p2 = 1 − Φ(t2)`, `p = max(p1, p2)` | `VERIFIED IN CODE` |
| Decision | `is_equivalent = p < α` | `VERIFIED IN CODE` |
| 90% CI | Contained in `[-PROT, +PROT]` for STABLE | `VERIFIED IN CODE` |

### 8.2 Uncertainty routing (`se_choice="auto"`)

- Same-cadence comparisons route to **paired PMBB**.
- Cross-cadence comparisons route to **independent SEs**.
- The routing decision is explicit and recorded, not inferred from a label (`VERIFIED IN CODE` — `resolve_comparison_uncertainty`).

### 8.3 HAC / Newey–West

| Item | Current behavior | Evidence |
|---|---|---|
| Kernel | Bartlett | `VERIFIED IN CODE` — `analysis/hac.py` |
| Bandwidth | `m = round(factor · (N/100)^(2/9))` | `VERIFIED IN CODE` |
| Floors | daily 7, weekly 3, monthly 2 | `VERIFIED IN CODE` |
| Cap | `m ≤ N // 4` | `VERIFIED IN CODE` |
| Small-sample correction | `q = N / (N − K)` | `VERIFIED IN CODE` |
| Missing data | Non-finite observations excluded from score moments | `VERIFIED IN CODE` |
| Positive semi-definiteness | Guaranteed by Bartlett/Fejér kernel | `VERIFIED IN CODE` |

### 8.4 MBB / PMBB

| Item | Current behavior | Evidence |
|---|---|---|
| Block length | Patton–Politis–White automated selection | `VERIFIED IN CODE` — `analysis/bootstrap.py` |
| Missing-data awareness | Calendar autocovariances; blocks never cross gaps | `VERIFIED IN CODE` |
| Paired resampling | Same block draw indices for baseline and alternative | `VERIFIED IN CODE` — `analysis/paired.py` |
| Common support | `find_common_temporal_support` aligns both series before resampling | `VERIFIED IN CODE` |
| Determinism | Explicit `default_rng(seed)` | `VERIFIED IN CODE` |

### 8.5 Classification

Precedence is `DIRECTIONAL_REVERSAL → STABLE → UNSTABLE → INCONCLUSIVE`, with `INVALID` for non-finite input or `SE ≤ 0` (`VERIFIED IN CODE`). A reversal requires **all** of: opposite signs, a noise-floor threshold, `|Δ| ≥ 0.005 °C/yr`, and a 95% CI excluding zero. This prevents a sign flip on numerically negligible differences from being reported as a scientific reversal.

### 8.6 RSI Option A

| Item | Current behavior | Evidence |
|---|---|---|
| Range | `[0, 1]` | `VERIFIED IN CODE` — `analysis/rsi.py` |
| Per-status score | STABLE `(0.60, 1.00]`; UNSTABLE `(0.001, 0.20]`; INCONCLUSIVE `[0.20, 0.50]`; REVERSAL `0` | `VERIFIED IN CODE` |
| Coverage discount | Penalizes missing/failed representations | `VERIFIED IN CODE` |
| Reversal dominance | Overall score capped at `0.30` if any reversal | `VERIFIED IN CODE` |
| Sub-indices | Only temporal, spatial, sampling | `VERIFIED IN CODE` — `RSI_SUBINDEX_DIMENSIONS` |
| Other dimensions | Contribute to overall mean only; documented limitation | `VERIFIED IN CODE` |

**Section result: PASS in code. The mathematics matches the documented contract. No fresh numerical execution was performed in this audit.**

---

## 9. Seasonal-diagnostic calibration gate

This is the single most important non-software finding.

| Item | Value | Evidence |
|---|---|---|
| Gate | Inclusive conditional type-I corridor `[0.005, 0.015]` | `VERIFIED IN CODE` — `analysis/calibration.py` |
| Machine status | `CALIBRATION_NOT_ACCEPTED` | `VERIFIED IN CODE` |
| Failing scenario | `MA(1) θ = +0.40`, holdout | `VERIFIED IN DATA` |
| Replications evaluated | 3,982 | `VERIFIED IN DATA` |
| Rejections | 60 | `VERIFIED IN DATA` |
| Conditional type-I error | 1.5068% (`0.0151`) | `VERIFIED IN DATA` |
| 95% Wilson CI | `[1.17%, 1.93%]` | `VERIFIED IN DATA` |
| Corridor upper bound | 1.5% | `VERIFIED IN CODE` |
| Disposition | Upper CI bound exceeds 1.5%; method **not accepted** | `VERIFIED IN DATA` + `VERIFIED IN CODE` |

Source artifact: `docs/remediation/SEASONAL_FINAL_CALIBRATION_HOLDOUT_RESULTS.json` (scenario block at lines 354–391; status correction at lines 10–15).

The failure is marginal in point estimate (`60/3982 = 1.5068%` vs `1.5%`) but decisive in governance terms: the **predeclared** criterion includes a Wilson upper bound that exceeds the ceiling. The code's fail-closed policy is correct: a measurement outside the corridor is `NOT_ACCEPTED`, and missing/malformed input is `INVALID`, never `ACCEPTED`.

**Project rule violated if ignored:** the calibration gate remains `NOT ACCEPTED — REMAINING STATISTICAL DEFECTS`; results produced with this diagnostic must not be described as "authoritatively validated" or "fully calibrated."

**Section result: FAIL. The calibration gate remains NOT ACCEPTED. This alone prevents a full `SCIENTIFICALLY VALIDATED` verdict.**

---

## 10. Multisource evidence, database state, and schema consistency

### 10.1 Multisource is descriptive-only, correctly

Current code explicitly refuses to apply the trend-equivalence machinery to instantaneous co-located samples (`VERIFIED IN CODE` — `multisource/agreement.py`):

- `equivalence_claimed = False`
- `tost_performed = False`
- `rsi_computed = False`
- explicit `inferential_limitation` text
- cluster-level mean and naive CI only

This is scientifically correct: TOST's estimand is a **trend difference**, not a one-day temperature offset. Computing TOST here would be a category error.

### 10.2 Real ARGO/OISST evidence

Source: `docs/remediation/multisource_real_evidence/exp_multisource_argo_oisst_descriptive_202401.evidence.json` (`VERIFIED IN DATA`).

| Quantity | Value |
|---|---|
| Matched pairs | 294 |
| Unique dates | 23 |
| OISST days available | 23 |
| Observation span | 30.418 days |
| Required span for Model A | 365.25 days |
| Annual-cycle coverage | 8.328% |
| Mean delta | 0.070436 °C |
| Cluster mean delta | 0.073837 °C |
| Cluster SD delta | 0.230517 °C |
| MAE | 0.166129 °C |
| Clusters | 57 |
| Platforms | 18 |
| Trend estimand verdict | `UNSUPPORTED_INSUFFICIENT_ANNUAL_CYCLE` |

The evidence itself states the blocking requirement: a 30.4-day span is 8.3% of the annual cycle, so the trend coefficient is not separable from the annual harmonic. No TOST, RSI, stability classification, or attribution is produced.

### 10.3 In-situ limitations that must not be overstated

- **RAMA 2021 (`rama_d8316ed2aa34`):** no QC variable, every value `QC_UNAVAILABLE`, none admitted. The evidence records 1 finite value and 734 gaps; describing this as "1 valid observation" overstates it (`VERIFIED IN DATA`).
- **RAMA 2024:** covers only 2024-01-01..2024-01-03 and sits at 8°S/80.5°E, **outside** the Bay of Bengal domain (`VERIFIED IN DATA`).
- **ARGO identifiers differ by role:** `argo_b12b502e0dbd` is the full-profile ingestion record; `argo_b404b0150aa7` is the 0–5 m co-location dataset used in this evidence. They are not interchangeable (`VERIFIED IN DATA`).

### 10.4 Submission numbers not reproducible from evidence

The submission states an ARGO bias of `+0.0729 °C` and RMSE of `0.2595 °C`. The committed evidence contains `mean_delta_c = 0.070436`, `cluster_mean_delta_c = 0.073837`, `cluster_sd_delta_c = 0.230517`, `mae_c = 0.166129`, and **no RMSE field** (`VERIFIED IN DATA`). The `0.0729` figure does not match either mean, and `0.2595` cannot be reproduced from the committed artifact. This is a **documentation/claims defect**, not a code defect, but it must be corrected before the submission is called evidence-backed.

### 10.5 `PHASE_7_4` is not empirical

`docs/remediation/PHASE_7_4_MULTISOURCE_RESULTS.json` self-identifies as `ANALYTICAL_STRESS_TESTING_AND_GOVERNANCE_AUDIT`, with `empirical_in_situ_ingestion_status = BLOCKED_PENDING_PHYSICAL_ARGO_AND_RAMA_CACHE`, and explicitly says Sources B/C and depth slices are analytical parameterizations (`VERIFIED IN DATA`). It must never be presented as empirical observation.

### 10.6 Database and schema

| Item | Value | Evidence |
|---|---|---|
| Code schema version | `SCHEMA_VERSION = 6` | `VERIFIED IN CODE` — `orchestration/persistence.py` |
| Migrations | 1–6 applied idempotently, verified pre-migration backup, `integrity_check`, `foreign_key_check` | `VERIFIED IN CODE` |
| WAL / FK | `journal_mode=WAL`, `PRAGMA foreign_keys=ON` | `VERIFIED IN CODE` |
| Tenant scoping | Queries scoped by `tenant_id` | `VERIFIED IN CODE` |
| On-disk `schema_version` rows | `1, 2, 3`; maximum `3` | `REPORTED` — `OCEANX_CONSOLIDATED_POST_IMPLEMENTATION_VERIFICATION.md:94,617` |
| Live DB re-inspection | `NOT EXECUTED` (rea Node capability + shell permission) | `UNKNOWN` now |

The documented on-disk maximum of 3 versus the code's declared 6 is a **material consistency risk**. The prior report explicitly says this was observed read-only and that no migration was attempted. This audit did not attempt a migration either. Under project rules, the production DB must not be migrated, reset, or hand-edited without a verified backup and explicit approval.

**Section result: MULTISOURCE PASS at the descriptive level, with submission-number discrepancies. DATABASE = REPORTED DRIFT (code v6 vs on-disk v3), live state UNKNOWN.**

---

## 11. End-to-end workflow consistency and final verdict

### 11.1 Wiring read from current code

| Stage | Wired? | Evidence |
|---|---|---|
| Ingestion → assembly | Yes | `orchestration/runner.py`, `ingestion/dataset_assembly.py` |
| Representation generation (REP_0..REP_4) | Yes | `representation/builder.py` |
| Controlled multidimensional generation | Yes (spatial/temporal/sampling/window/subdomain only) | `generators/protocol.py`, `api/services/orchestration_service.py` |
| HAC + harmonic regression | Yes | `analysis/hac.py`, `regression/harmonic.py` |
| MBB / PMBB | Yes | `analysis/bootstrap.py`, `analysis/paired.py` |
| TOST + classification | Yes | `analysis/stability.py` |
| RSI | Yes | `analysis/rsi.py`, `orchestration_service.py` |
| Persistence + provenance | Yes | `orchestration/persistence.py`, `orchestration/provenance.py` |
| API result exposure | Yes | `api/routes/*`, `api/main.py` |
| Subdomain API e2e | Test exists | `tests/orchestration/test_spatial_subdomain_e2e.py` |
| Depth / composition in production path | **No** | `protocol.py` has no depth/composition branch |
| Temporal window as first-class sweep | **Partial** | generator supports it; production manifest does not sweep it |

The core chain is genuinely connected: `runner.py` imports and calls bootstrap, paired inference, RSI, and classification; `orchestration_service.py` uses the controlled generator, `materialize_gridded_configuration`, and `compute_rsi`. This is a real pipeline, not a collection of orphaned modules.

### 11.2 What passes

- Dataset identity, region, period, and archive structure are consistent.
- Determinism is designed in (seeds, canonical hashing, hash-parity replay).
- Scientific vs execution provenance is separated in current code, with regression coverage.
- TOST, HAC, MBB/PMBB, RSI, and classification match their documented mathematics.
- The four executable dimensions are truly executable; the capability map is honest.
- Multisource is correctly non-inferential.
- The end-to-end control flow is wired.

### 11.3 What blocks full validation

1. **Calibration is NOT ACCEPTED.** `60/3982 = 1.5068%`, Wilson upper `1.93% > 1.5%`. This is a predeclared scientific acceptance failure, not a code bug.
2. **Only 4 of 7 dimensions are fully executable.** `temporal_window` is partial; `source_composition` is schema-only in the production path; `depth_regime` is unsupported.
3. **On-disk schema drift is documented but not re-verified.** Code declares v6; the last documented on-disk maximum is v3. Live state is `UNKNOWN`.
4. **Multisource submission numbers are not reproducible** from the committed evidence (`+0.0729` bias, `0.2595` RMSE absent).
5. **No fresh executable verification was possible** in this environment (tests, checksums, and DB inspection were all blocked). All "pass" claims above are code/data reads, not a current test run.

### 11.4 Why the verdict is not "NOT VALIDATED"

None of the blocking findings shows that the **core scientific machinery is wrong**:

- TOST is implemented correctly, with the documented p-value formula and CI duality.
- HAC uses the documented bandwidth rule and Bartlett kernel.
- PMBB preserves paired dependence with identical draw indices.
- RSI Option A matches its status mapping and reversal cap.
- Dataset identity and preprocessing contracts are internally consistent.

The failures are **acceptance-gate, capability-scope, persistence-state, and documentation** failures. They prevent a claim of complete scientific validation; they do not falsify the validated core.

---

## FINAL VERDICT

# `PARTIALLY VALIDATED`

**Basis:** The dataset identity, preprocessing contract, deterministic provenance separation, TOST/HAC/PMBB/RSI mathematics, and the four executable representation dimensions are internally consistent and correctly implemented in the current code. However, the predeclared seasonal-diagnostic calibration gate is **NOT ACCEPTED** (`60/3982 = 1.5068%`, Wilson upper `1.93% > 1.5%`), only 4 of 7 dimensions are fully executable end to end, the on-disk schema is documented as three versions behind the code with live state unverified, and some multisource submission figures are not reproducible from committed evidence. Under OceanX's own governance rules, the package therefore cannot be called `SCIENTIFICALLY VALIDATED`, and the core is too well-grounded to be called `SCIENTIFICALLY NOT VALIDATED`.

**Single next step (no scientific change):** obtain approval to run the isolated backend suite plus a read-only schema inspection of `data/oceanx_experiments.db` on a disposable copy, and correct the multisource submission numbers to the committed evidence values. Do not migrate the production database or rerun calibration without separate explicit approval.
