# OceanX Claim–Evidence Register

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-CLAIM-EVIDENCE-REGISTER`
- **Date:** 2026-12-17
- **Branch:** `reconcile/local-improvements`
- **Scope:** Every material claim this MVP makes, the evidence behind it, and
  the status of that evidence.
- **Rule:** A claim may not be stronger than its strongest evidence. CI success
  is not scientific validation.

Status vocabulary:

| Label | Meaning |
|---|---|
| `VERIFIED BY TEST` | Covered by an executed automated test that passed |
| `VERIFIED IN CODE` | Read and confirmed in the current source |
| `EVIDENCE-BACKED` | Reproducible from committed evidence/data, independently recomputed during this work |
| `DISCLOSED LIMITATION` | True and intentionally reported as a limit |
| `NOT CLAIMED` | Explicitly outside the supported scope |

---

## 1. Scientific governance claims

| # | Claim | Evidence | Status |
|---|---|---|---|
| G1 | Overall classification is `INCONCLUSIVE` | `docs/SCIENTIFIC_VALIDATION.md` §1; no evidence in this work changes it | `EVIDENCE-BACKED` |
| G2 | Seasonal calibration gate is `CALIBRATION_NOT_ACCEPTED` | `docs/evidence/calibration_*`; gate unchanged | `EVIDENCE-BACKED` |
| G3 | `SCIENTIFICALLY_VALIDATED = 0` | Governance record | `EVIDENCE-BACKED` |
| G4 | Canonical RSI `0.5959143907173985` is provisional and not reproducible from the four committed scores | Difference from reproducible mean `0.5995581764290283` is disclosed in `docs/SCIENTIFIC_VALIDATION.md` §2.2 | `DISCLOSED LIMITATION` |
| G5 | No threshold, calibration parameter, holdout, or canonical value was changed by this work | Diff review of O1/O2/O3/O5/O6/O10/O11/O12 and E1; only semantics/reporting changed | `VERIFIED IN CODE` |
| G6 | CI success is not scientific validation | `docs/SCIENTIFIC_VALIDATION.md` §1 | `EVIDENCE-BACKED` |

## 2. Empirical pilot claims

| # | Claim | Value | Evidence | Status |
|---|---|---|---|---|
| E1 | Baseline 5-year Bay of Bengal trend | `+0.08073837867954 °C/yr` (canonical; independent recomputation differs by `1.05e-15`) | `docs/evidence/`, `docs/PROJECT_TAKEOVER_STATUS.md` §9; recomputed from 1,826 raw files | `EVIDENCE-BACKED` |
| E2 | Baseline HAC SE / p / R² | SE `0.025396`, R² `0.4406`; p `0.001502` at the default 8-day bandwidth only (`0.064` at 30 days). With a semiannual cycle the trend is `+0.0575 °C/yr` | Same as E1; [README §8.1](../../README.md) | `EVIDENCE-BACKED` |
| E3 | Reference sensitivity across 5 representations | span `+0.07944` to `+0.08182 °C/yr`; max \|Δtrend\| `0.00130 °C/yr` | `docs/evidence/` representation matrix; demo stage 6 | `EVIDENCE-BACKED` |
| E4 | TOST classification of the pilot | 2 `STABLE` (spatial grids, paired SE), 2 `INCONCLUSIVE` (weekly and monthly, independent SE; equivalence at this margin is not testable with five years of data), 0 reversals | `docs/evidence/`; benchmark `T1-TOST-BOUNDARY-MATRIX`; `tests/analysis/*` | `EVIDENCE-BACKED` |
| E5 | RSI Option A in the 5-year pilot | `0.5996` (1.00 coverage, 0 reversals), provisional band | `docs/evidence/`, `T1-RSI-OPTION-A` | `EVIDENCE-BACKED` (provisional, G4) |
| E6 | Mean observed trend difference by dimension | `I_temp=0.001188`, `I_spat=0.000022` °C/yr. Both are below the `±0.010 °C/yr` margin, so no percentage split is claimed | `docs/evidence/` (`T1-ATTRIBUTION-DIMENSIONS` checks labels only) | `EVIDENCE-BACKED` (descriptive only) |
| E7 | ARGO–NOAA descriptive colocation bias | mean delta `+0.070436 °C` (cluster mean `+0.073837 °C`, RMSE `0.257068 °C`, MAE `0.166129 °C`) over 294 pairs / 23 dates / 57 platform-day clusters; TOST `UNSUPPORTED`; **not independent source validation** because OISST bias correction incorporates ARGO | `docs/evidence/seven_dimension_representation_evidence/`; deterministic payload SHA-256 `c70948b5...7e09fb3` | `EVIDENCE-BACKED` (descriptive only) |
| E8 | Genuine in-situ inventory | ARGO combined 8,152 accepted observations (18 platforms, 57 profiles, 23 unique dates, span 30.418 days / 8.328% annual cycle, depth 0.0–2014.696 m; 10159 raw, 11 rejected, 1996 duplicate); RAMA 2021 (BOBOA) 735 rows, 1 finite value, 0 accepted; RAMA 2024 1,141 accepted at 8.0°S, 65.0°E (outside domain) | Seven-dimension evidence package; `data/sources/` source manifests | `EVIDENCE-BACKED`, genuine ingestion executed |
| E9 | Genuine OISST seven-dimension representation sweep | Baseline `+0.080738 °C/yr`; spatial 0.50/1.00, sampling 0.50, subdomain 6–14°N/82–88°E `STABLE`; weekly/monthly, JJAS, 2022 window `INCONCLUSIVE` (weekly/monthly equivalence not testable with five years of data); 8 alternatives executed and persisted | Seven-dimension evidence package (`results.json`); `integration_checksums.json` bundle SHA-256 `9830d145...ffcd5` | `EVIDENCE-BACKED` |
| E10 | Deterministic evidence package replay | All 7 package files byte-identical across two independent temporary replays and final copy; bundle SHA-256 `9830d145a01770877f9bfd53a75d460994c457f6b012fb9ede0cc5feaa7ffcd5` | `docs/evidence/seven_dimension_representation_evidence/reproducibility_report.json` | `EVIDENCE-BACKED` |
| E11 | Source experiment, OISST and ARGO, 2021-2025 (research script, outside the application) | No effect resolved: sampling `-0.010` (`-0.032` to `+0.012`), source `+0.016` (`-0.003` to `+0.035`) °C/yr. With night profiles only, both exclude zero with opposite signs. Not independent validation | `docs/evidence/source_experiment_2021_2025/results.json`; `docs/FINAL_SPRINT/REAL_DATA_EXPERIMENT_REPORT.md` | `EVIDENCE-BACKED` |
| E12 | Synthetic Cases A to C and three extra scenarios | Predictions met, including predicted failures. They came from studying the code, so this does not validate the method. **Case C fails its pass rule** | `docs/evidence/synthetic_validation/`; `docs/FINAL_SPRINT/SYNTHETIC_VALIDATION_REPORT.md` | `EVIDENCE-BACKED` (synthetic only) |
| E13 | Depth sensitivity at RAMA 8°S 67°E, 2016-2020 | No trend at seven depths and none of three depth differences resolved. Outside the study box; depth sensitivity, not stability | `docs/evidence/depth_sensitivity_rama_8s67e/results.json`; `docs/FINAL_SPRINT/DEPTH_SENSITIVITY_EXPERIMENT.md` | `EVIDENCE-BACKED` |

## 3. Method-implementation claims (this work)

| # | Claim | Evidence | Status |
|---|---|---|---|
| M1 | Nested subdomains are eligible only with explicit `dimension_role="spatial_subdomain"`, qualified as a different geographic estimand | `stability/normalizer.py::assess_spatial_support`; `tests/analysis/test_spatial_support_and_unsupported.py` | `VERIFIED BY TEST` |
| M2 | Incompatible support (partial overlap, disjoint, declared subdomain without bbox) is rejected | Same test file | `VERIFIED BY TEST` |
| M3 | One missing bbox with no declared spatial change is `UNKNOWN_SUPPORT`: eligible, explicitly qualified, profile warning | Same test file; `stability/profile.py` | `VERIFIED BY TEST` |
| M4 | A reversal requires opposite signs and both estimates distinguishable from zero under `max(noise_floor, 1.96 × SE)` | `analysis/stability.py::check_directional_reversal`; `tests/analysis/test_uncertainty_aware_reversal.py` (11 tests) | `VERIFIED BY TEST` |
| M5 | Missing/non-finite/non-positive SE cannot confirm a reversal | Same regression file | `VERIFIED BY TEST` |
| M6 | `UNSUPPORTED` is distinct from `INCONCLUSIVE` in eligibility, comparison, profile, API, report, and frontend | `normalizer.py`, `comparator.py`, `profile.py`, `reporting.py`, `investigation_engine.py`, `frontend/src/test/unsupported_status_rendering.test.tsx` | `VERIFIED BY TEST` |
| M7 | Unsupported comparisons are excluded from stability, instability, and RSI evidence | `profile.py`; `tests/analysis/test_spatial_support_and_unsupported.py` | `VERIFIED BY TEST` |
| M8 | Tenant-scoped transformation records (O1) are keyed by `(tenant_id, transformation_id)` | `orchestration/persistence.py`; `tests/orchestration/test_transformation_tenant_isolation.py` | `VERIFIED BY TEST` |
| M9 | Generated subdomain candidates are labelled `spatial_subdomain`, not `spatial_resolution` (O2) | `representation/generators/protocol.py`; `tests/orchestration/test_spatial_subdomain_generation.py` | `VERIFIED BY TEST` |
| M10 | The canonical capability map is the single source for API/docs/tests (O11) | `representation/dimensions.py`; `dataset_service.capability_report`; `tests/representation/test_capability_map_contract.py` | `VERIFIED BY TEST` |
| M11 | Source catalogue remains tenant-authenticated; banner is accurate (O12) | `api/routes/sources.py`; `frontend/src/views/MultisourceView.tsx`; API acceptance 401/200 | `VERIFIED BY TEST` + `EVIDENCE-BACKED` |
| M12 | Registered experiments and controlled investigations materialize temporal windows/seasonal selections; empty windows fail closed; gridded materializer rejects composition and depth mutations | `orchestration/runner.py`, `representation/generators/protocol.py`, `tests/orchestration/test_registered_experiment_window_guard.py`, `tests/orchestration/test_representation_generators.py` | `VERIFIED BY TEST` |
| M13 | Depth and source-composition statistical inference is explicitly blocked and persisted with reasons; OISST subsurface fabrication is refused | `tests/representation/test_seven_dimension_evidence_package.py`; seven-dimension evidence package; `T1-DEPTH-UNSUPPORTED` | `VERIFIED BY TEST` + `EVIDENCE-BACKED` |
| M14 | ARGO pressure→depth conversion, QC accounting, explicit vertical bins and coverage are genuine and traceable; 11 accepted observations deeper than 2000 m are disclosed outside explicit bins | Seven-dimension evidence package `results.json` depth section; `tests/representation/test_seven_dimension_evidence_package.py` | `EVIDENCE-BACKED` |

## 4. Capability claims

| # | Claim | Evidence | Status |
|---|---|---|---|
| C1 | Exactly 5 of 7 representation dimensions are fully executable; `depth_regime` is `PARTIALLY_IMPLEMENTED` (descriptive slices only) and `source_composition` is `SCHEMA_ONLY` | `DIMENSION_CAPABILITIES`; `REPRESENTATION_DIMENSION_VALIDATION.md`; seven-dimension evidence package | `VERIFIED IN CODE` + `VERIFIED BY TEST` + `EVIDENCE-BACKED` |
| C2 | `temporal_window` is fully executable within limits: daily cadence only, more than one calendar month, and a span of at least 365.25 days; other windows are refused | Capability map; `tests/orchestration/test_registered_experiment_window_guard.py`; `tests/representation/test_seven_dimension_evidence_package.py` | `VERIFIED BY TEST` + `EVIDENCE-BACKED` |
| C3 | `source_composition` is `SCHEMA_ONLY`: configurations are described and validated, but no path runs a composition change; cross-sensor statistical fusion/trend/TOST/stability/RSI inference is `UNSUPPORTED` | Capability map; `tests/api/test_phase4b_multisource.py`; `tests/orchestration/test_representation_generators.py`; seven-dimension evidence package | `VERIFIED BY TEST` + `EVIDENCE-BACKED` |
| C4 | `depth_regime` partially executes genuine ARGO/RAMA ingestion, QC, pressure→depth conversion, explicit vertical bins and descriptive depth slices; cross-depth trend/TOST/stability inference against surface-only OISST is `UNSUPPORTED` and OISST subsurface values are never fabricated | `T1-DEPTH-UNSUPPORTED`; O6 tests; seven-dimension evidence package | `VERIFIED BY TEST` + `EVIDENCE-BACKED` |
| C5 | Spatial subdomain executes on both experiment and controlled-investigation paths | `builder.py`, `investigation_engine.py`, capability detail | `VERIFIED IN CODE` + `VERIFIED BY TEST` |
| C6 | ARGO–OISST agreement is not independent source validation because NOAA OISST v2.1 bias correction incorporates in-situ observations including ARGO | Seven-dimension evidence package provenance/disclosure; `docs/SCIENTIFIC_VALIDATION.md` §7 | `EVIDENCE-BACKED` |

## 5. Operational and security claims

| # | Claim | Evidence | Status |
|---|---|---|---|
| OPS1 | Base Compose is production-safe: `OCEANX_ENV=production`, `OCEANX_DEV_MODE=0`, `OCEANX_DB_MIGRATION_POLICY=manual` | `docker-compose.yml`; `tests/security/test_production_hardening.py` | `VERIFIED BY TEST` (static YAML) |
| OPS2 | Development mode requires an explicit `docker-compose.dev.yml` override | `docker-compose.dev.yml`; README; YAML tests | `VERIFIED BY TEST` (static YAML) |
| OPS3 | Production startup fails closed without `OCEANX_API_KEYS` | `scratch/production_fail_closed_check.py` exit 0, expected `RuntimeError` | `EVIDENCE-BACKED` |
| OPS4 | Compose runtime works | Docker is not installed on this host | `NOT CLAIMED` |
| OPS5 | `.env.example` is a production template | It remains development-oriented; host permission layer denied edits | `DISCLOSED LIMITATION` |
| OPS6 | E1 acceptance database is a byte-identical copy, migrated v3 → v7, with a verified backup | Pre-migration copy SHA-256 = source SHA-256 = `687C280D…65E4089D`; backup SHA-256 `fe257560…3ac7a63` | `EVIDENCE-BACKED` |
| OPS7 | Structural acceptance: integrity `ok`, 0 FK violations, 0 orphans, 0 missing artifact files (2,517) | `scratch/acceptance_e1_verify.py` → `STRUCTURAL_ACCEPTANCE: PASS` | `EVIDENCE-BACKED` |
| OPS8 | API acceptance against the copy: health/catalogue/experiments/artifacts/results/comparisons/report `200`; catalogue unauthenticated `401` | `scratch/acceptance_e1_api_smoke.py` → `API_ACCEPTANCE: PASS` | `EVIDENCE-BACKED` |
| OPS9 | The real database and original checkout were not modified | Real DB SHA-256 identical before/after; original worktree not edited | `EVIDENCE-BACKED` |
| OPS10 | Artifact repair `--apply` was not run on the real DB or the copy | E1 protocol non-actions | `EVIDENCE-BACKED` |

## 6. Explicit non-claims

| # | Non-claim | Reason |
|---|---|---|
| N1 | Depth-resolved warming or stability, or cross-depth TOST | OISST is surface-only (~0.2 m); in-situ span is only 30.418 days (~8.3% of annual cycle) and feasibility is blocked |
| N2 | Cross-sensor equivalence, sensor fusion, or source-removal trend stability (ARGO/RAMA/BOBOA vs OISST) | TOST/stability/source-composition inference is `UNSUPPORTED`; diagnostics are descriptive |
| N3 | Independent ARGO validation of OISST | OISST bias correction incorporates in-situ observations including ARGO |
| N4 | Causal attribution | OAT decomposition is associational |
| N5 | Validation of the oceanographic hypothesis | Governance remains `INCONCLUSIVE` |
| N6 | Generalization beyond the Bay of Bengal / 2021–2025 / OISST | Out of scope |
| N7 | Production readiness under Docker | Docker unavailable; static verification only |
| N8 | Reproduced canonical RSI `0.5959143907173985` | Not reproducible from committed scores; disclosed |
| N9 | Upgrading `depth_regime` or `source_composition` to full support | Depth runs descriptive slices only and source composition is validated but never run; statistical inference remains blocked |

## 7. How to audit a claim

1. Locate the claim ID above.
2. Open the cited evidence.
3. For `VERIFIED BY TEST`, run the cited test file.
4. For `EVIDENCE-BACKED`, recompute from `docs/evidence/` or the raw cache as
   described in `REPRODUCIBILITY_PROTOCOL.md`.
5. Treat anything not listed here as not claimed.
