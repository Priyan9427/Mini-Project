# OceanX Claim–Evidence Register

- **Document ID:** `DOC-CLAIM-EVIDENCE-REGISTER`
- **Date:** 2026-12-10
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
| E2 | Baseline HAC SE / p / R² | SE `0.025396`, p `0.001502`, R² `0.4406` | Same as E1 | `EVIDENCE-BACKED` |
| E3 | Reference sensitivity across 5 representations | span `+0.07944` to `+0.08182 °C/yr`; max \|Δtrend\| `0.00130 °C/yr` | `docs/evidence/` representation matrix; demo stage 6 | `EVIDENCE-BACKED` |
| E4 | TOST classification of the pilot | 2 `STABLE` (spatial grids, paired SE), 2 `INCONCLUSIVE` (temporal aggregation, independent SE), 0 reversals | `docs/evidence/`; benchmark `T1-TOST-BOUNDARY-MATRIX`; `tests/analysis/*` | `EVIDENCE-BACKED` |
| E5 | RSI Option A in the 5-year pilot | `0.5996` (1.00 coverage, 0 reversals), provisional band | `docs/evidence/`, `T1-RSI-OPTION-A` | `EVIDENCE-BACKED` (provisional, G4) |
| E6 | Attribution | 98.17% temporal (`I_temp=0.001188`), 1.83% spatial (`I_spat=0.000022`) | `docs/evidence/`; `T1-ATTRIBUTION-DIMENSIONS` | `EVIDENCE-BACKED` |
| E7 | ARGO–NOAA descriptive colocation bias | `+0.0729 °C` over 294 pairs / 23 dates; TOST `UNSUPPORTED` | `docs/evidence/` multisource diagnostics | `EVIDENCE-BACKED` (descriptive only) |
| E8 | Multisource inventory | ARGO 18 floats/57 profiles/8,152 QC levels; BOBOA 1/735; RAMA 8s65e 1,141 profiles/16 depths | Demo stage 10; previously ingested evidence | `EVIDENCE-BACKED`, not re-ingested |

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

## 4. Capability claims

| # | Claim | Evidence | Status |
|---|---|---|---|
| C1 | Exactly 4 of 7 representation dimensions are fully executable | `DIMENSION_CAPABILITIES`; `REPRESENTATION_DIMENSION_VALIDATION.md` | `VERIFIED IN CODE` + `VERIFIED BY TEST` |
| C2 | `temporal_window` is partial (controlled investigations only) | Capability map; F4 guard tests | `VERIFIED BY TEST` |
| C3 | `source_composition` is schema-only and `NOT_COMPARABLE` | Capability map; `tests/api/test_phase4b_multisource.py` | `VERIFIED BY TEST` |
| C4 | `depth_regime` is unsupported for cross-depth TOST | `T1-DEPTH-UNSUPPORTED`; O6 tests | `VERIFIED BY TEST` |
| C5 | Spatial subdomain executes on both experiment and controlled-investigation paths | `builder.py`, `investigation_engine.py`, capability detail | `VERIFIED IN CODE` + `VERIFIED BY TEST` |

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
| N1 | Depth-resolved warming or stability | OISST is surface-only (~0.2 m) |
| N2 | Cross-sensor equivalence (ARGO/RAMA/BOBOA vs OISST) | TOST is `UNSUPPORTED`; diagnostics are descriptive |
| N3 | New ARGO/RAMA/BOBOA ingestion in this acceptance | Not performed |
| N4 | Causal attribution | OAT decomposition is associational |
| N5 | Validation of the oceanographic hypothesis | Governance remains `INCONCLUSIVE` |
| N6 | Generalization beyond the Bay of Bengal / 2021–2025 / OISST | Out of scope |
| N7 | Production readiness under Docker | Docker unavailable; static verification only |
| N8 | Reproduced canonical RSI `0.5959143907173985` | Not reproducible from committed scores; disclosed |

## 7. How to audit a claim

1. Locate the claim ID above.
2. Open the cited evidence.
3. For `VERIFIED BY TEST`, run the cited test file.
4. For `EVIDENCE-BACKED`, recompute from `docs/evidence/` or the raw cache as
   described in `REPRODUCIBILITY_PROTOCOL.md`.
5. Treat anything not listed here as not claimed.
