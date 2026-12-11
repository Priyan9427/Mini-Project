# Final Evidence Index

- **Document ID:** `DOC-FINAL-EVIDENCE-INDEX`
- **Date:** 2026-12-11
- **Branch:** `reconcile/local-improvements`
- **Purpose:** One map of every artifact, document, test, and command that
  supports the OceanX MVP validation. Start here, then follow the links.

---

## 1. Start here

| Question | Read |
|---|---|
| What is the final verdict? | `OCEANX_MVP_VALIDATION_REPORT.md` |
| What can and cannot be claimed? | `OCEANX_CLAIM_EVIDENCE_REGISTER.md`, `KNOWN_LIMITATIONS.md` |
| What was the scientific decision for each fix? | `SCIENTIFIC_DECISION_BRIEFS.md` |
| Did the implementation match the method? | `SCIENTIFIC_METHOD_AUDIT.md` |
| Which dimensions actually execute? | `REPRESENTATION_DIMENSION_VALIDATION.md` |
| How was the real database protected? | `LOCAL_ACCEPTANCE_DATABASE_PROTOCOL.md` |
| How do I reproduce the results? | `REPRODUCIBILITY_PROTOCOL.md` |
| How do I run the 15-step demo? | `MVP_DEMONSTRATION_RUNBOOK.md` |
| How do I run the 14-step empirical mentor demo? | `MENTOR_DEMONSTRATION_RUNBOOK.md` |
| What will a mentor ask? | `MENTOR_QA_EVIDENCE_MATRIX.md` |
| What was previously audited and fixed? | `FINAL_REMAINING_ISSUES_AUDIT.md` |

## 2. Database and acceptance evidence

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
| Preserved outcomes | `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, canonical RSI `0.5959143907173985`, four-score mean `0.5995581764290283`; investigation RSIs are Option A values, not canonical |
| Console/runtime errors | 0 after reload and section scroll |

Caveat: the runtime DB is a git-ignored scratch copy, not committed evidence.
The hash above reflects the demonstration replay (`(2)` history rows); a
pristine copy has one replay (`(1)`). Never substitute the real database
(`data/oceanx_experiments.db`, schema v3, no investigation tables).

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

The capability guide is authoritative at **7 canonical dimensions, 4 executable**
(spatial resolution, temporal resolution, sampling density, spatial subdomain),
with temporal window partially supported, depth regime `UNSUPPORTED`, and source
composition `SCHEMA ONLY`.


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
| Real DB / artifacts | DB unchanged: SHA-256 `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` (21,262,336 B); existing artifacts unchanged |
| Acceptance DB | unchanged: SHA-256 `61642199C19CBF3A3B84533808A25C6C9667914A25A7E941BCE576892662F30A` (21,843,968 B) |
