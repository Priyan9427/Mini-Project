# Final Evidence Index

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

- **Document ID:** `DOC-FINAL-EVIDENCE-INDEX`
- **Date:** 2026-12-11
- **Branch:** `reconcile/local-improvements`
- **Purpose:** One map of every artifact, document, test, and command that
  supports the OceanX MVP validation. Start here, then follow the links.

> **Update 2026-12-17.** The representation capability map now records **5 of 7
> dimensions `IMPLEMENTED_AND_EXECUTABLE`** (adding `temporal_window`);
> `depth_regime` is `PARTIALLY_IMPLEMENTED` (descriptive slices only) and
> `source_composition` is `SCHEMA_ONLY`, with cross-depth/cross-sensor
> statistical inference `UNSUPPORTED`. Genuine
> observational evidence is persisted in
> `docs/evidence/seven_dimension_representation_evidence/` (bundle SHA-256
> `9830d145a01770877f9bfd53a75d460994c457f6b012fb9ede0cc5feaa7ffcd5`). The
> 2026-12-11 sections below are retained as the historical acceptance snapshot;
> documents dated before 2026-12-17 that state "4 of 7" are historical.

> **Update 2026-12-18.** `docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md` records
> SDR-010 to SDR-012. The reported provisional RSI is `0.5995581764290283`, the
> mean of the four specified scores; `0.5959143907173985` is withdrawn because no
> computation produces it. The `±0.010 °C/yr` margin is exploratory. The primary
> trend estimate is `+0.0575 °C/yr` with the semiannual cycle, and the trend is
> statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags). The RSI values in the rows below were
> updated to match; the other dated content is unchanged.

---

## 1. Start here

| Question | Read |
|---|---|
| What is the final verdict? | `OCEANX_MVP_VALIDATION_REPORT.md` |
| What is the current release-readiness state after remediation? | `POST_PHASE5A_RELEASE_READINESS_AUDIT.md` §15 |
| What can and cannot be claimed? | `OCEANX_CLAIM_EVIDENCE_REGISTER.md`, `KNOWN_LIMITATIONS.md` |
| What was the scientific decision for each fix? | `SCIENTIFIC_DECISION_BRIEFS.md` |
| Did the implementation match the method? | `SCIENTIFIC_METHOD_AUDIT.md` |
| Which dimensions actually execute? | `REPRESENTATION_DIMENSION_VALIDATION.md` |
| How was the real database protected? | `LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` |
| How do I reproduce the results? | `REPRODUCIBILITY_PROTOCOL.md` |
| How do I run the current live demonstration? | `../DEMONSTRATION_GUIDE.md` (authoritative; supersedes the historical runbooks below) |
| How did the 15-step acceptance demo work? | `MVP_DEMONSTRATION_RUNBOOK.md` (historical) |
| How did the 14-step empirical mentor demo work? | `MENTOR_DEMONSTRATION_RUNBOOK.md` (historical) |
| What will a mentor ask? | `MENTOR_QA_EVIDENCE_MATRIX.md` |
| How do I learn or explain the project? | `../education/README.md` |
| What was previously audited and fixed? | `FINAL_REMAINING_ISSUES_AUDIT.md` |

## 2. Database and acceptance evidence (2026-12-11 baseline)

The rows below record the pre-Phase-5B acceptance state. The release database
was later migrated to schema v7 under the separately authorized Phase 5B; the
current release state is in §11 (21,360,640 B, SHA-256 `DEE8F664…9461`).

| Evidence | Path / value |
|---|---|
| Real database (untouched) | `data/oceanx_experiments.db` |
| Real database size | `21,262,336` bytes |
| Real database SHA-256 | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |
| Acceptance copy | `scratch/acceptance_e1/oceanx_experiments.db` (git-ignored) |
| Copy SHA-256 before migration | identical to the real database hash |
| Copy SHA-256 after migration | `D025BFA817845D1ADD043062D2F59BBE22889BF3D5A208F4774C297F13BDA76F` |
| Copy schema after migration | v7 (`schema_version` rows 1–7) |
| Durable migration backup | `scratch/acceptance_e1/backups/oceanx_experiments__v3_to_v7__20261210T030726884493Z__pid21064__d0cd1460a96a.db` |
| Backup SHA-256 | `fe257560aa1850b747b092ca782cf653e48e1fd4b11cf19af1f620cc93ac7a63` |
| Structural verifier | `scratch/acceptance_e1_verify.py` → `STRUCTURAL_ACCEPTANCE: PASS` |
| API smoke | `scratch/acceptance_e1_api_smoke.py` → `API_ACCEPTANCE: PASS` |
| Protocol document | `docs/validation/LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` |
| Production fail-closed check | `scratch/production_fail_closed_check.py` → `PRODUCTION_FAIL_CLOSED: PASS` |
| Final acceptance DB | `scratch/acceptance_e1/oceanx_experiments.db` → SHA-256 `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A`, `21,843,968` B |
| Final sources copy | `scratch/acceptance_e1/sources_live` (copy of original catalogue, SHA-256 `C7E91FFBFEF76B4691D07677197CC2B1ED6F5E0D1509154156272BE055A6EF43`) |
| Cache manifest | `C:\Users\admin\Desktop\Mini-Project\data\cache\cache_manifest.json` → SHA-256 `C29E54668DE799363CA2650A0D22D1E3E86AE0B867EF0BFE53CB6C76F62BE1A5` |
| 15-step browser demo | `scratch/final_audit/demo/demo_15_ui.json` → **16/16 checks**, 0 console/page/HTTP errors |
| Demo screenshots and downloads | `scratch/final_audit/demo/*.png`, `scratch/final_audit/demo/downloads/` |
| Acceptance security probe | `scratch/final_audit/security_acceptance/security_probe.json` → **48/48** |
| Responsive sweep | `scratch/final_audit/prod/responsive_sweep.json` → 56 views, 0 overflows |
| Final backend evidence | `scratch/final_audit/backend_api_security_final2.txt`, `backend_regression_final3.txt` |
| Final frontend evidence | `scratch/final_audit/unit_run_final.txt`, `build_final.txt`, `responsive_spec_run2.txt` |

The `scratch/` tree is git-ignored. These transcripts are reproducible from the
commands in the protocol document; they are not committed as data.

### 2.1 Mentor demonstration evidence (2026-12-12)

The 14-step empirical mentor runbook (`MENTOR_DEMONSTRATION_RUNBOOK.md`) was
verified against a separate **scratch** database, never the real database or the
acceptance copy.

| Evidence | Path / value |
|---|---|
| Runtime database | `scratch/final_audit/ui_runtime/ui_inspect.db` (schema v7, 24 persisted investigations) |
| Runtime DB SHA-256 (after demo replay) | `5DFF6F16CF28AAA8C44EF2866FC19B91782DCBCA3D5FC2BB63073DE64CDC4AA5` |
| Primary investigation | `inv_21594d304d98` — empirical NOAA OISST 2021–2023, 7 runs, 6 alternatives, overall `INCONCLUSIVE`, RSI `0.5947101946403873` |
| Backup investigation | `inv_37d68b4bb6f3` — empirical NOAA OISST 2021–2022, 7 runs, 6 alternatives, overall `INCONCLUSIVE`, RSI `0.5918686947695138` |
| Runtime verification | `scratch/final_audit/prompt5/evidence/runtime_verification.txt` / `.json` → **43/43 assertions PASS** across primary and backup |
| Verify script | `scratch/final_audit/prompt5/verify_runtime.py` (read-only GETs; key from `OCEANX_DEMO_API_KEY`, never written) |
| Browser evidence | `scratch/final_audit/prompt5/evidence/01_primary_summary.png` … `09_primary_inspector_alt2.png` (summary, stability profile, lineage, telemetry, replay/report, backup, inspector) |
| New demo replay | `creplay_inv_21594d304d98_0c8c7a46` — `EXACT_REPLAY`, `max_abs_diff=0`, all parity true |
| Exports | `scratch/final_audit/prompt5/exports/oceanx_investigation_inv_21594d304d98.{json,csv,md}` — JSON 73,466 B / 11 sections; CSV 5,526 B / 7 rows / 30 columns; Markdown 6,254 B |
| Export validation | `scratch/final_audit/prompt5/verify_exports.py`; headers in `exports/headers_*.txt` |
| Preserved outcomes | `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, reported provisional RSI `0.5995581764290283` (SDR-010; `0.5959143907173985` withdrawn); investigation RSIs are Option A values, not the reported governance value |
| Console/runtime errors | 0 after reload and section scroll |

Caveat: the runtime DB is a git-ignored scratch copy, not committed evidence.
The hash above reflects the demonstration replay (`(2)` history rows); a
pristine copy has one replay (`(1)`). At the time of this 2026-12-12
demonstration, the real database (`data/oceanx_experiments.db`) was schema v3
with no investigation tables; it was later migrated to v7 under Phase 5B (§11).

### 2.2 Final integration audit (2026-12-12)

The Prompt 6 integration audit ran against an **isolated copy** of the demo
database (`scratch/final_audit/prompt6/ui_inspect_p6.db`). The documented demo
database `scratch/final_audit/ui_runtime/ui_inspect.db` (SHA-256
`5DFF6F16CF28AAA8C44EF2866FC19B91782DCBCA3D5FC2BB63073DE64CDC4AA5`) was not
modified; replay rows added during repeated audits live only in the copy.

| Evidence | Path / value |
|---|---|
| Browser audit harness | `scratch/final_audit/prompt6/ui_prompt6_audit.cjs` |
| Machine-readable evidence | `scratch/final_audit/prompt6/browser_audit.json` |
| Result | **86/86 checks passed**, 14/14 tabs, 19 screenshots, 5 downloads, 0 page errors |
| Negative tests | 6 expected HTTP/console errors and 3 aborted requests, each classified by phase; no unexpected error |
| Route-injected state | `UNSUPPORTED` profile rendering exercised by a response override recorded in `browser_audit.json`; not persisted and not a scientific result |
| Demo states covered | 12-step Workbench flow, all 14 tabs, direct routes and refresh, switching, repeated downloads, loading/empty/failed/stale/unsupported states, failed-baseline and invalid-configuration investigations |
| Responsive | 390 px and 320 px viewports; 320 px horizontal overflow **0 px** after wrapping fixes |
| Focused backend | `17 passed` — spatial support/`UNSUPPORTED` separation, stability attribution, export traceability |
| Frontend gates | `npm run test` **99/99** (11 files); `tsc -b` 0; `oxlint` 0; `vite build` 0 |
| Readiness classification | **`DEMONSTRABLE WITH LIMITATIONS`** — software readiness only; scientific validity is not established (`INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`) |

The capability guide is authoritative at **7 canonical dimensions, 5 executable**
(spatial resolution, temporal resolution, sampling density, temporal window,
spatial subdomain), with `depth_regime` partially implemented (descriptive slices
only) and `source_composition` schema only (validated, never run). Cross-depth and
cross-sensor statistical inference is `UNSUPPORTED`. The 2026-12-11 acceptance
snapshot recorded 4 executable, 1 partial, 1 unsupported, 1 schema-only; that
record is superseded by the current map in `representation/dimensions.py` and
`docs/validation/REPRESENTATION_DIMENSION_VALIDATION.md`.


## 3. Committed scientific evidence

| Evidence | Path |
|---|---|
| Benchmark results and manifests | `docs/evidence/reproducibility/` |
| Calibration dev/holdout results | `docs/evidence/calibration_dev_results.json`, `docs/evidence/calibration_holdout_results.json` |
| Calibration raw records | `docs/evidence/calibration_holdout_raw_records.json` |
| Multisource forest plot | `docs/evidence/figures/multisource_forest_plot.svg` |
| Sensitivity radar | `docs/evidence/figures/sensitivity_representation_radar.svg` |
| Benchmark results summary | `docs/evidence/benchmark_results.json`, `docs/BENCHMARK_RESULTS.json` |
| Scientific governance | `docs/SCIENTIFIC_VALIDATION.md` |
| Seven-dimension genuine evidence package | `docs/evidence/seven_dimension_representation_evidence/` (`README.md`, manifest, results, implementation matrix, reproducibility report, failure/exclusion report, checksums) |
| Methodology | `docs/SCIENTIFIC_METHODOLOGY.md` |
| RSI specification | `docs/RSI_SPECIFICATION.md` |
| Project handover/test log | `docs/PROJECT_TAKEOVER_STATUS.md` |

## 4. Code surfaces changed in this work

| Concern | Code |
|---|---|
| O1 tenant-scoped transformation records | `oceanx/oceanx_engine/orchestration/persistence.py` (schema v7) |
| O2 subdomain labelling | `oceanx/oceanx_engine/representation/generators/protocol.py` |
| O3 spatial support | `oceanx/oceanx_engine/stability/normalizer.py`, `comparator.py`, `profile.py`, `reporting.py` |
| O5 uncertainty-aware reversal | `oceanx/oceanx_engine/analysis/stability.py` |
| O6 `UNSUPPORTED` separation | `normalizer.py`, `comparator.py`, `profile.py`, `reporting.py`, `orchestration/investigation_engine.py`, frontend client/components/views |
| O10 Compose defaults | `docker-compose.yml`, `docker-compose.dev.yml`, `README.md` |
| O11 capability map | `oceanx/oceanx_engine/representation/dimensions.py`, `oceanx/api/services/dataset_service.py` |
| O12 catalogue auth/banner | `oceanx/api/routes/sources.py`, `frontend/src/views/MultisourceView.tsx` |
| Replay terminal-state guard | `oceanx/api/services/orchestration_service.py`, `frontend/src/views/ProvenanceView.tsx` |
| Mobile stepper overflow | `frontend/src/components/DemonstrationStepper.tsx` |
| Lazy chart loading fallback | `frontend/src/components/PlotlyChart.tsx` |
| Responsive narrow-viewport repairs | `frontend/src/views/ExecutionMonitorView.tsx`, `ReportsView.tsx`, `InterpretationView.tsx`, `ProvenanceView.tsx`, `MultisourceView.tsx`, `EvaluationPlatformView.tsx` |
| Standalone regression import fix | lazy `HarmonicRegression` imports in `oceanx/oceanx_engine/analysis/hac.py`, `bootstrap.py`, `paired.py` |

## 5. Regression tests added or updated

| Test file | Purpose |
|---|---|
| `tests/analysis/test_uncertainty_aware_reversal.py` | O5: 11 reversal/uncertainty regressions |
| `tests/analysis/test_spatial_support_and_unsupported.py` | O3 support semantics + O6 unsupported separation, incl. RSI coverage exclusion |
| `tests/orchestration/test_spatial_subdomain_generation.py` | O2: subdomain candidates labelled correctly |
| `tests/orchestration/test_transformation_tenant_isolation.py` | O1: tenant-scoped transformation records |
| `tests/representation/test_capability_map_contract.py` | O11: canonical capability contract |
| `tests/security/test_production_hardening.py` | O10: static Compose safety regressions |
| `frontend/src/test/unsupported_status_rendering.test.tsx` | O6: UI distinguishes `UNSUPPORTED` |
| `tests/api/test_phase4b_multisource.py` | O12: catalogue authentication |
| `frontend/src/test/def036_multisource_history.test.tsx` | O12: banner/auth behaviour |
| `tests/api/test_phase2_targeted_remediation.py` | Replay rejects non-terminal experiments (new deterministic guard test) |
| `frontend/src/test/frontend.test.tsx` | 83 unit/component tests, including responsive selector regressions |
| `frontend/e2e/responsive_layout.spec.ts` | Durable narrow-viewport E2E guard (320/390 px) |
| `tests/regression/test_harmonic.py` | Includes `test_regression_package_imports_standalone_without_cycle` |

## 6. Verification command ledger

Run from `C:\Users\admin\Desktop\Mini-Project-reconciliation` with the project
Python unless noted. Exact outcomes are recorded in
`OCEANX_MVP_VALIDATION_REPORT.md` §5.

```powershell
# focused backend
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest `
  tests/analysis/test_uncertainty_aware_reversal.py `
  tests/analysis/test_spatial_support_and_unsupported.py `
  tests/orchestration/test_spatial_subdomain_generation.py `
  tests/orchestration/test_transformation_tenant_isolation.py `
  tests/representation/test_capability_map_contract.py `
  tests/security/test_production_hardening.py `
  tests/api/test_phase4b_multisource.py

# replay / guard regressions
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest `
  tests/api/test_phase2_progress_and_replay.py `
  tests/api/test_phase2_targeted_remediation.py::test_replay_rejects_non_terminal_experiment

# full backend (excludes opt-in real NOAA)
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest tests/ -m "not real_noaa"

# real NOAA archive (1,826 files)
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest tests/ -m real_noaa

# frontend unit/component
Set-Location frontend; npm run test

# E2E (synthetic; OCEANX_PYTHON required when the repo-local .venv is absent)
$env:OCEANX_PYTHON="C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe"
npm run test:e2e

# reproducibility
Set-Location ..
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" scripts/run_reproducibility_harness.py --tier tier_1 --out scratch/reproducibility_acceptance/tier_1
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" scripts/run_reproducibility_harness.py --tier tier_2 --out scratch/reproducibility_acceptance/tier_2

# final-tree API + security and regression reruns
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest tests/api tests/security -q
& "C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe" -m pytest tests/regression -q

# responsive E2E guard (from frontend/)
$env:OCEANX_PYTHON="C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe"
npx playwright test e2e/responsive_layout.spec.ts
```

## 7. Claims that are explicitly not supported

See `OCEANX_CLAIM_EVIDENCE_REGISTER.md` §6 and `KNOWN_LIMITATIONS.md`. In short:
no depth stability, no cross-sensor TOST, no new ARGO/RAMA/BOBOA ingestion, no
causal attribution, no validated oceanographic hypothesis, no generalization
beyond the Bay of Bengal / 2021–2025 / OISST, and no Docker runtime claim.

## 8. Repository state

| Item | Value |
|---|---|
| Branch | `reconcile/local-improvements` |
| Base HEAD before this remediation | `19865019f9d2ce061560b6c26bb3b40a209aaa68` |
| Release commit | `276524479bac1486333535dc2cc3623aefd2cf87` |
| Documentation commit | `ce13e2c7aa8e09e63b5ed733ee92530adcc13a0d` |
| Correction commit | `d59f778069bdc16da75f89b3285df4743146fc9e` |
| Final hardening commits | `be9c0310ec1ba5e77b3c17529969f1444618f09f` (frontend); `831d2d8909db10709a653bcee6511c923aec888a` (backend import fix) |
| Documentation commit (2026-12-11 release) | `2e92e0d3e3f0245b9b7abda62c1c20a5a940057a` |
| Original checkout | `C:\Users\admin\Desktop\Mini-Project` — source tree not modified; artifact root additively extended by 2 synthetic experiment directories (30 files; no existing artifact changed) |
| Push (2026-12-11 release) | pushed to `origin/reconcile/local-improvements` up to `2e92e0d3e3f0245b9b7abda62c1c20a5a940057a`; no force, merge, PR, reset, or history rewrite |
| Prompt 6 audit base | `03b39cb485a5e5bbf3ed295f664dde36005edb83` |
| Final local release commit | this commit — final integration audit and mentor evidence; local only, not pushed |
| Secrets | none committed; `.env` git-ignored |
| Real DB / artifacts (2026-12-11 state) | DB was unchanged at that time: SHA-256 `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` (21,262,336 B); existing artifacts unchanged. Superseded by the authorized Phase 5B migration; current state is in §11. |
| Acceptance DB (2026-12-11 state) | Recorded as unchanged at that time: SHA-256 `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A` (21,843,968 B). |

## 9. UI workflow stabilization evidence (2026-12-13 to 2026-12-14)

These documents cover the UI/scientific-consistency remediation audit and its
four implementation phases. They are additive to the release evidence above.
The UI test runs used a disposable database; the release database was not
modified by this work. Its current schema-v7 state comes from the separately
authorized Phase 5B migration (§11).

| Phase | Document / evidence |
|---|---|
| Audit | `UI_WORKFLOW_STABILIZATION_AUDIT.md` (root-cause findings, P3-1…P3-11, R4-1…R4-6) |
| Phase 0 | `UI_WORKFLOW_PHASE0_BASELINE.md`, `phase0-assets/` |
| Phase 1 | `UI_WORKFLOW_PHASE1_DELIVERY.md`, `phase1-matrix.json`, `phase1-assets/` |
| Phase 2 | `UI_WORKFLOW_PHASE2_DELIVERY.md`, `phase2-assets/` |
| Phase 3 | `UI_WORKFLOW_PHASE3_DELIVERY.md`, `phase3-assets/` (`phase3-focused-final.log`, `phase3-static-gates-final.log`, `playwright-phase3-final.log`, `vitest-full-phase3-final.log`, screenshots) |
| Phase 4 | `UI_WORKFLOW_PHASE4_FINAL_VERIFICATION.md`, `phase4-assets/` (`playwright-phase4-final.log`, `playwright-responsive-final.log`, `playwright-beginner-final.log`, `playwright-full-synthetic-final.log`, `vitest-full-final.log`, `phase4-static-gates-final.log`, state/subdomain/stepper screenshots) |

Final Phase 4 re-verification (2026-12-14): Phase 4 gate **4/4 passed**,
complete synthetic Playwright suite **39/39 passed** (5.9 m), complete Vitest
suite **17 files, 185/185 passed** (140.92 s), responsive guard across
**14 tabs × 320/375/768/1280/1920 px**, beginner contract **9/9 passed**, and
typecheck/lint/build exit 0. Two presentation defects were found and fixed:
completed comparisons now use the persisted `SUCCESS` status, and a genuine
768 px Execution Monitor overflow was removed. A beginner-suite timing race was
fixed without weakening its no-refetch/no-change assertions.

Readiness classification: **`DEMONSTRABLE WITH LIMITATIONS`**.

Current release DB: schema **v7**, **21,360,640 B**, SHA-256
`DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461`,
`integrity_check=ok`, zero foreign-key violations. Runtime verification used the
disposable schema-v7 database `scratch/e2e_pw.db`, not the release database.
Genuine populated Workbench A→B→C switching, browser-level
`INELIGIBLE_DOMAIN`, native select popup geometry, real ARGO/RAMA/BOBOA
multisource ingestion, and P3-5 per-record provenance remain `NOT VERIFIED`.

## 10. Phase 5A migration readiness (2026-12-14)

Phase 5A inspected the schema v3 → v7 migration, verified an independent backup,
ran the genuine migration on a disposable copy, verified restoration-based
rollback, and exercised the application against the migrated copy. The release
database was **not** migrated.

| Evidence | Value / path |
|---|---|
| Readiness report | `UI_WORKFLOW_PHASE5A_MIGRATION_READINESS.md` |
| Classification | **`READY FOR SEPARATE MIGRATION AUTHORIZATION`** |
| Release DB before and after | SHA-256 `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D`, schema v3, 21,262,336 B (unchanged) |
| Genuine migration command | `python -m oceanx.oceanx_engine.orchestration.migrate --db-path scratch/phase5a/disposable_pre_migration.db --artifact-dir scratch/phase5a/artifacts_isolated --backup-dir scratch/phase5a/migration_backups --json` |
| Migration result | v3 → v7, exit 0, `integrity_check=ok`, 0 foreign-key violations |
| Pre-migration backup | `scratch/phase5a/migration_backups/*.db`, SHA-256 `1F91F12255E3D4EB5F4AEF524B0ACB66F3D7893AE00CECD1AE676CBE215057A9` |
| Data preservation | all 8 pre-existing data tables have identical row counts and per-table content digests; only `schema_version` changed (3 → 7) |
| Schema growth | 9 → 15 tables, 10 → 18 indexes; new evidence, transformation and controlled-investigation tables are empty |
| Rollback | no reverse migrations; restoration from the verified backup reproduced schema v3, integrity `ok`, 0 FK violations and identical content |
| Startup policy | v3 raises `SchemaMigrationRequiredError` and is unchanged; v7 constructs without modification |
| Application compatibility | isolated port 8023, schema-v7 disposable DB only: health, experiments, workspace summary, history, detail, artifacts, results, comparisons, provenance, report, export, representations and investigations list all returned 200; missing investigation returned 404 |
| Scientific invariants | `INCONCLUSIVE`, `UNSUPPORTED`, failed-run exclusion and all table content unchanged; v3/v7 service parity exact (experiment RSI `0.59609753078591`, overall `INCONCLUSIVE`) |
| Migration regression tests | `tests/orchestration/test_migration_policy.py` + `test_migration_v3_to_v6.py`: **37 passed in 34.24 s** |
| Disposable evidence | `scratch/phase5a/` (git-ignored) |

Residual preconditions: controlled-investigation creation is not exercised
end-to-end because the v3 database has no registered evidence configurations;
the first migration attempt retries once on a DELETE-journal database because the
transaction switches to WAL; artifact migration is inert for the current layout
but artifact storage should still be backed up. None of these is a migration
defect. Phase 5 remains separately gated by explicit written authorization and a
fresh verified backup.

## 11. Phase 5B authorized release migration (2026-12-14)

Phase 5B executed the authorized schema v3 → v7 migration against the release
database after every Phase 5A gate was re-verified, with a fresh database backup
and a full artifact-storage backup. Classification:
**`MIGRATION COMPLETE — VERIFIED`**.

| Evidence | Value / path |
|---|---|
| Phase 5B report | `UI_WORKFLOW_PHASE5B_RELEASE_MIGRATION.md` |
| Release DB before | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D`, 21,262,336 B, schema v3, 9 tables, 10 indexes, `ok`, 0 FK |
| Fresh verified backup | `data/backups/phase5b_20261214T054757Z/release_v3_verified_backup.db`, SHA-256 `1F91F12255E3D4EB5F4AEF524B0ACB66F3D7893AE00CECD1AE676CBE215057A9` |
| Migration command | `python -m oceanx.oceanx_engine.orchestration.migrate --db-path data\oceanx_experiments.db --artifact-dir data\artifacts --backup-dir data\backups\phase5b_20261214T054757Z\migration_backups --json` |
| Migration outcome | exit 0, first attempt, 12 s, `migrated=true`, `integrity_check=ok`, 0 FK violations |
| Post-migration schema | v7 (rows 1–7), 15 tables, 18 indexes, new evidence/transformation/investigation tables empty |
| Data preservation | all 8 pre-existing data tables have identical row counts and per-table content digests; only `schema_version` changed (3 → 7) |
| Scientific invariants | 792 `INCONCLUSIVE` and 3,374 `UNSUPPORTED` unchanged; failed-run exclusion unchanged; v3/v7 service parity exact (RSI `0.59609753078591`, overall `INCONCLUSIVE`, 4 comparisons, 247 experiments) |
| Artifact backup | 3,906 files / 16,770,623,219 B copied to `.../artifacts_backup`; 2,517/2,517 referenced artifacts SHA-256-identical; manifest `e22ec6d17f2e7d6f58da6229789da011c9630cfa9c9994c3bb7b9719a402b3ea` |
| Application compatibility | release DB on isolated port 8024: health, experiments, workspace summary, history, detail, artifacts, results, comparisons, provenance, report, export, events, status, representations, investigations list all 200; unauthenticated 401; cross-tenant 404; missing investigation 404 |
| Controlled-investigation creation | `NOT VERIFIED` (0 registered evidence configurations; no fabricated evidence) |
| Post-migration v7 backup | `.../release_v7_post_migration_backup.db`, SHA-256 `D63A887E462C727DF271ED210217A56E776E72BDAF29C8C449DBFF1B32979723`, verified |
| Migration regression tests | 37 passed in 16.53 s |
| Final release DB | schema v7, 21,360,640 B, SHA-256 `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461`, `ok`, 0 FK, WAL 0 B |
| Git | HEAD `26c756090eaae06cd4a15acec73342bba72f3d18` unchanged; no commit or push |

The main-file hash change from `687C280D…` to `DEE8F664…` is the expected result
of writing the new schema and checkpointing the WAL on clean shutdown; logical
equivalence is proven by identical per-table digests and the verified v3 backup.
Recovery remains restoration-only from the verified pre-migration backup.

## 12. Consolidated implementation report (Phases 0-5B)

The consolidated record of the whole programme lives in
`UI_WORKFLOW_PHASES_0_TO_5B_CONSOLIDATED_REPORT.md`. It is the single
authoritative summary of Phases 0, 1, 2, 3, 4, 5A and 5B and supersedes the
shorter consolidated draft it replaces; every per-phase report and evidence
directory listed in this index remains the underlying record.

| Evidence | Value / path |
|---|---|
| Consolidated report | `UI_WORKFLOW_PHASES_0_TO_5B_CONSOLIDATED_REPORT.md` |
| Scope | Phases 0-5B: baseline audit, navigation, data states, scientific disclosure, runtime verification, migration readiness, authorized release migration |
| Final readiness | `READY FOR CONTROLLED MENTOR DEMONSTRATION - WITH DOCUMENTED LIMITATIONS` |
| Migration classification | `MIGRATION COMPLETE - VERIFIED` |
| Scientific status | `INCONCLUSIVE`; `CALIBRATION_NOT_ACCEPTED`; `SCIENTIFICALLY_VALIDATED = 0` |
| Final release DB | schema v7, 21,360,640 B, SHA-256 `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| Git | HEAD `26c756090eaae06cd4a15acec73342bba72f3d18`; no commit or push |
| Independent re-check | 2026-12-14: schema, hashes, row counts, invariant tokens, backups and build artefact re-verified against the report; no discrepancy |

The consolidated report is a software and database enablement record. It does
not convert any `NOT VERIFIED` scenario into a pass and it is not a scientific
validation claim. Its 27/27 E2E and 148/148 Vitest figures are the phase-time
snapshot; the subsequent Phase 4 re-verification recorded in §9 passed 39/39
synthetic E2E and 185/185 Vitest. The consolidated report's demonstration-readiness
wording corresponds to the current Phase 4 classification
`DEMONSTRABLE WITH LIMITATIONS`.

## 13. Navigation alignment (2026-12-14)

Focused correction of the top navigation order and grouping. Scientific sections
now follow the canonical 13-step workflow exactly, supporting workspace tools are
a separate visually distinct group, and both are derived from the single
`DEMONSTRATION_STAGES` definition instead of a second hardcoded list. No
scientific content, calculation, threshold, classification or persisted result
was touched.

| Evidence | Value / path |
|---|---|
| Delivery report | `UI_NAVIGATION_ALIGNMENT_DELIVERY.md` |
| Screenshots / measurements | `nav-alignment-assets/` (`header-step13-{320,390,1024,1280,1440,1920}.png`, `viewport-step13-*.png`, tool/step headers, `capture-metrics.json`) |
| Classification | `NAVIGATION ALIGNMENT COMPLETE - VERIFIED` |
| Root cause | `Navigation.tsx` rendered its own hardcoded tab array, in a different order from `WORKFLOW_TABS`/`WORKSPACE_TABS`, interleaving Multisource and the three workspace tools |
| Final order | Overview, Dataset Explorer, Representations, Stability Analysis, Attribution, Multisource, Interpretation, Provenance \| divider \| Experiments, Configure Experiment, Execution Monitor, Reports, Research Workbench, Evaluation |
| Files changed | `frontend/src/components/Navigation.tsx`; `frontend/e2e/workflow_navigation.spec.ts`; selectors in `responsive_layout.spec.ts` and `phase2_data_states.spec.ts`; new `frontend/src/test/navigation_order.test.tsx` |
| Responsive | document width equals viewport at 320, 390, 1024, 1280, 1440 and 1920 px (320 px header session-chip overflow of 11 px found and fixed) |
| Tests | typecheck exit 0; lint exit 0 (4 pre-existing warnings); build exit 0; navigation unit tests 22/22; Playwright `workflow_navigation` 9/9, `responsive_layout` 1/1, `phase2_data_states` 7/7, combined re-run 17/17 |
| Runtime | production bundle on `127.0.0.1:8022`; Playwright used the disposable `scratch/e2e_pw.db` |
| Release DB | unchanged: schema v7, 21,360,640 B, SHA-256 `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| Scientific governance | unchanged: `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, RSI `0.5995581764290283` (reported provisional value, SDR-010; `0.5959143907173985` withdrawn) |
| Git | HEAD `26c756090eaae06cd4a15acec73342bba72f3d18` unchanged; no commit or push |

The navigation contract test that asserted the left scroll control is always
enabled at step 13 was replaced with a scroll-position-conditional assertion
(left enabled only when `scrollLeft > 1`), not deleted: with the scientific
sections first, step 13 is legitimately reachable at scroll position 0.

## 14. Beginner-friendly experience (2026-12-14)

Simple View is the default experience and Research View remains complete. Both
levels read one glossary and one per-screen explanation registry, so there is a
single engine and a single result set behind two explanation levels. The layer is
presentation only: no calculation, threshold, seed, bootstrap, classification,
coverage factor or persisted result was touched, and switching levels issues no
API request.

| Evidence | Value / path |
|---|---|
| Delivery report | `BEGINNER_FRIENDLY_EXPERIENCE_DELIVERY.md` |
| Reference documents | `../education/OCEANX_BEGINNER_GUIDE.md`, `../education/OCEANX_SCREEN_EXPLANATION_MAP.md` |
| Screenshots / measurements | `beginner-experience-assets/` (`simple-*`, `research-*`, `term-help-open-1280.png`, `beginner-capture-metrics.json`) |
| Classification | `BEGINNER-FRIENDLY EXPERIENCE COMPLETE - VERIFIED` |
| Architecture | `frontend/src/education/viewMode.ts` (key `oceanx_view_mode`, default `simple`) + `useViewMode.ts` (`useSyncExternalStore`); `glossary.ts` (76 terms), `screenExplanations.ts` (14 records), `classificationMeanings.ts` (8 classes); `ScreenGuide` rendered once in `App.tsx` |
| Components | `PlainLanguageExplanation`, `TermHelp`, `WhyThisMatters`, `ResultInterpretation`, `ResearchDetails`, `NextStepGuidance`, plus `ViewModeToggle` |
| Coverage | 13 of 13 workflow steps across 8 scientific sections; 6 of 6 workspace tools; every screen carries the "does not establish" list |
| Toggle placement | header placement rejected (640 px document width 782 px); control now lives in the ScreenGuide header row, labels visible at every measured width |
| Responsive | document width equals viewport at 320, 390, 1024, 1280, 1440 and 1920 px in both views |
| Copy fix | `Baseline β: Not available °C/yr` corrected to emit the unit only with a value |
| Tests | typecheck exit 0; lint exit 0 (4 pre-existing warnings); build exit 0; vitest 17 files, 167/167 (14 beginner); Playwright beginner 9/9; full synthetic suite 37/37. Phase-time figures; current totals in §9: 39/39 synthetic E2E, 185/185 Vitest. |
| Missing inputs | the five named research documents do not exist on this machine; nothing in the phase is attributed to them |
| Scientific governance | unchanged: `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, RSI `0.5995581764290283` (reported provisional value, SDR-010; `0.5959143907173985` withdrawn) |
| Release DB | unchanged: schema v7, 21,360,640 B, SHA-256 `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| Git | HEAD `26c756090eaae06cd4a15acec73342bba72f3d18` unchanged; no commit or push |

The beginner contract suite holds the claims that matter most: `INCONCLUSIVE` is
never rendered as stability, instability or a failed execution; unsupported
capabilities stay `UNSUPPORTED`; the RSI is shown with its source label (since
SDR-010 the reported value is `0.5995581764290283`); and a missing value is shown as `Not available`, never as `0`.

## 15. Post-audit release remediation (2026-12-15)

The read-only post-Phase-5A audit (`POST_PHASE5A_RELEASE_READINESS_AUDIT.md`)
found the active artifact root empty and classified the release `NOT READY`.
That blocker and the other actionable findings were remediated in the same
worktree and re-verified. Section 15 of the audit report is the authoritative
current-state record; this section indexes its evidence.

| Evidence | Value / path |
|---|---|
| Superseding report section | `POST_PHASE5A_RELEASE_READINESS_AUDIT.md` §15 |
| Artifacts restored | **2,517 / 2,517** files, 16,273,546,325 B, 0 missing, 0 duplicate identities |
| Restore manifest | `artifact-reconciliation-manifest.json` (2,092,327 B; 2,517 `restored`; `verified_in_active_root=2517`) |
| Live reference probe | 2,517 rows; 2,517 legacy absolute references; 0 unmapped; 0 missing files; 0 size mismatches |
| Backup tree | `data/backups/phase5b_20261214T054757Z/artifacts_backup`, 3,906 files / 16,770,623,219 B, untouched; 1,389 unreferenced extras not activated |
| Portable resolver | Canonical `tenant_id/experiment_id/filename` for new records; legacy absolute mapping via `OCEANX_LEGACY_ARTIFACT_ROOTS` and `/data/artifacts/`; tenant/experiment re-validation; traversal, symlink and junction rejection; SHA-256 on serve |
| Artifact/security tests | 44 passed, 2 environment skips (symlink policy); Windows junction test passed |
| Demonstration guide | `../DEMONSTRATION_GUIDE.md` - authoritative live instructions; disposable DB copy, port 8000, verified values, teardown, fallbacks |
| Release DB | Unchanged: 21,360,640 B, SHA-256 `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| Path rebase rehearsal | Disposable copy: 2,517 updated; verified backup SHA-256 `3a1147d8ae4b5a8cb788e9adb2c56ffc2cfba7db6744c3d45c11893e62e225ad`; integrity `ok`; 0 FK violations; row counts preserved; rollback byte-identical |
| Path rebase on release DB | Not applied; requires explicit authorization (`scripts/rebase_artifact_paths.py --apply --allow-release-db`) |
| CLI contract | Exit `0` success, `1` unexpected, `2` migration/database failure, `3` post-commit attention, `64` usage; covered by `test_migration_policy.py` |
| Browser E2E isolation | Run-specific directories, ownership marker, guarded cleanup; 39/39 synthetic passed in 6.1 min, exit 0; repository fixtures byte-identical |
| Frontend | Typecheck exit 0; lint exit 0 (4 pre-existing warnings); 18 files / 200 tests passed; build exit 0 |
| Backend | 1,384 passed, 6 skipped, 0 failed, 1,390 selected, exit 0, 32m21s; 6 host-policy skips |
| Docker | **`BLOCKED — DOCKER UNAVAILABLE`** |
| Scientific governance | Unchanged: `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, RSI `0.5995581764290283` (reported provisional value, SDR-010; `0.5959143907173985` withdrawn) |
| Git | HEAD `26c756090eaae06cd4a15acec73342bba72f3d18` unchanged; 0 staged; no commit, push or reset |
| Final classification | **`DEMONSTRABLE WITH LIMITATIONS`** |

The earlier readiness statement in §2 (2026-12-11) and the consolidated report's
demonstration wording are historical snapshots. This section is the current
software-readiness statement. It does not establish scientific validity, and it
does not convert Docker, real-fixture E2E, or the release path-rebase write into
verified passes. Raising the classification requires container execution of the
artifact path, explicit authorization for the release rebase, and real-fixture
browser E2E.
