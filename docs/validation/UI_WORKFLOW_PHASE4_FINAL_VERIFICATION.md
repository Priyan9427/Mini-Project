# UI Workflow Phase 4 — Final Runtime Verification and Regression Gate

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

**Date:** 2026-12-14
**Branch:** `reconcile/local-improvements`
**HEAD:** `26c756090eaae06cd4a15acec73342bba72f3d18`
**Worktree:** `C:\Users\admin\Desktop\Mini-Project-reconciliation`
**Scope:** Phase 4 runtime verification from `docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md` against the production frontend build, plus the complete frontend regression gates.
**Readiness classification:** **`DEMONSTRABLE WITH LIMITATIONS`**
**Status:** Phase 4 is complete. Every executable gate passed. Scenarios that require genuine fixtures or non-capturable browser chrome remain explicitly `NOT VERIFIED`. Phase 5 was not started in this pass.

> **Evidence rule.** A visual change is not evidence of a fix. Every result below is tied to an executed command, a browser assertion, or a code-level contract. Forced `403`/`500` responses and the empty synthetic Workbench are explicit test conditions, not fabricated scientific records. The release database was inspected read-only.

---

## 1. Repository and database state

| Item | Value |
|---|---|
| Branch | `reconcile/local-improvements` |
| HEAD | `26c756090eaae06cd4a15acec73342bba72f3d18` |
| Release DB | `data/oceanx_experiments.db` |
| Release DB schema | **v7** (`schema_version` rows 1–7; no Alembic table) |
| Release DB size | **21,360,640 bytes** |
| Release DB SHA-256 | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| Release DB integrity | `integrity_check = ok`; 0 foreign-key violations |
| Runtime DB | `scratch/e2e_pw.db` — disposable, schema v7, reseeded by Playwright `globalSetup` |
| Production artifact | `frontend/dist` served by the real FastAPI application on `127.0.0.1:8019` |
| Working tree | **72 entries: 31 modified tracked, 41 untracked, 0 staged, 0 deleted** |
| Commits / pushes / migrations in this pass | None |

The release database is at schema v7 because the separately authorized Phase 5B migration has already been completed and is documented in `UI_WORKFLOW_PHASE5B_RELEASE_MIGRATION.md` and §11 of `FINAL_EVIDENCE_INDEX.md`. **This Phase 4 pass executed no migration.** It opened the release database read-only to verify schema, size, hash, and integrity before and after the test runs.

No release data, artifact, manifest, mask, evidence file, backup, or database was modified. No reset, clean, stash, rebase, branch switch, checkout, commit, push, or merge was performed.

---

## 2. Gate summary

| Gate | Command | Result |
|---|---|---|
| Phase 4 browser gate | `npx playwright test e2e/phase4_final_verification.spec.ts --project=synthetic` | **4/4 passed**, 1.3 m, exit 0 |
| Responsive layout regression | `npx playwright test e2e/responsive_layout.spec.ts --project=synthetic` | **1/1 passed**, 2.1 m total, exit 0 |
| Beginner-experience contract | `npx playwright test e2e/beginner_experience.spec.ts --project=synthetic` | **9/9 passed**, 1.1 m, exit 0 |
| Complete synthetic E2E suite | `npx playwright test --project=synthetic` | **39/39 passed**, 5.9 m, exit 0 |
| Full frontend unit/component suite | `npx vitest run` | **17 files, 185/185 passed**, 140.92 s, exit 0 |
| Typecheck | `npx tsc --noEmit -p tsconfig.app.json` | Exit 0 |
| Lint | `npx oxlint` | Exit 0; 4 pre-existing warnings, 0 errors |
| Production build | `npx vite build` | Exit 0, 4.51 s; existing Plotly chunk-size warning only |
| Release DB hash/size | `Get-FileHash` + read-only SQLite query | Unchanged: `DEE8F664…9461`, 21,360,640 B, schema v7 |

Current build artifacts include entry `dist/assets/index-DJOGySP2.js`, stylesheet `dist/assets/index-BWObZ75l.css`, and the monitor chunk `dist/assets/ExecutionMonitorView-D-vZRj8Y.js`.

Evidence logs:

| Log | Content |
|---|---|
| `docs/validation/phase4-assets/playwright-phase4-final.log` | Phase 4 gate, 4 tests |
| `docs/validation/phase4-assets/playwright-responsive-final.log` | Responsive layout, 1 test |
| `docs/validation/phase4-assets/playwright-beginner-final.log` | Beginner contract, 9 tests |
| `docs/validation/phase4-assets/playwright-full-synthetic-final.log` | Complete synthetic suite, 39 tests |
| `docs/validation/phase4-assets/vitest-full-final.log` | Full Vitest suite |
| `docs/validation/phase4-assets/phase4-static-gates-final.log` | Typecheck, lint, and build with exit codes |

The synthetic project intentionally excludes the four real-fixture specs (`phase4c_p1`, `multisource_auth`, `workbench_evaluation`, `prompt4_real_reliability`); they remain opt-in through `OCEANX_E2E_REAL_FIXTURES=1` and are not counted as passes here. No test was skipped, relaxed, or deleted to obtain these results.

---

## 3. Defects found and repaired during Phase 4

### 3.1 Completed-comparison status mismatch

**Finding.** `RepresentationsView` counted a comparison as completed only when its persisted status was `COMPLETED`, but the backend comparison contract persists `SUCCESS` or `FAILED`. Real experiments therefore displayed `Completed comparisons: 0 of N` even when every comparison had completed.

**Root cause.** The presentation predicate used the wrong status token. Unit and Phase 3 fixtures had copied the same impossible token, so the defect was masked.

**Repair.** `frontend/src/views/RepresentationsView.tsx` now counts `status === 'SUCCESS'`. The impossible `COMPLETED` fixtures in `frontend/src/test/scientific_scope_phase3.test.tsx` and `frontend/e2e/phase3_scientific_scope.spec.ts` were corrected. The Phase 4 gate asserts `Completed comparisons: 1 of 1`; the Phase 3 gate asserts `2 of 2`.

**Scope.** Presentation-only. No scientific calculation, classification, threshold, or persisted value changed.

### 3.2 Execution Monitor overflow at 768 px

**Finding.** The widened responsive gate failed at 768 px: the document width was **1012 px**. The offending element was `main > div > div > div > select`, width **799 px**, right edge **1012 px**.

**Root cause.** With two deliberately long experiment names, the native `<option>` text forced the monitor experiment `<select>` to its intrinsic width. The select sat in a flex row whose controls container lacked `min-w-0`, and the header could not wrap at `sm` and above. The flex row therefore expanded the document.

**Repair.** In `frontend/src/views/ExecutionMonitorView.tsx`:

- the header now uses `sm:flex-wrap`;
- the controls container now uses `min-w-0 max-w-full`.

**Regression guard.** `frontend/e2e/responsive_layout.spec.ts` checks all 14 tabs at **320, 375, 768, 1280, and 1920 px**, verifies document width against the viewport, and checks that protected experiment selectors retain a layout box inside the viewport. After the fix: **1/1 passed**, 2.1 m. No scientific content changed.

### 3.3 Beginner-suite timing race (test defect, not an application defect)

**Finding.** In the full suite, `switching the explanation level never refetches or changes a result` failed because the pre-toggle snapshot captured `Capability metadata loading…`, while the post-toggle snapshot contained the loaded `Canonical API metadata`.

**Root cause.** The test compared two snapshots taken across an unrelated asynchronous capability fetch. The application did not change a scientific value or issue a new result request.

**Repair.** `frontend/e2e/beginner_experience.spec.ts` now waits for `scientific-scope-disclosure` to stop containing `Capability metadata loading` before taking the baseline snapshot. The no-refetch and no-change assertions were preserved unchanged. Result: **9/9 passed**.

### 3.4 Strengthened Phase 4 gate

The final gate is four tests, not three:

1. loading is explicit (never `EMPTY`), a Dataset Explorer `500` renders `ERROR`, and retry recovers;
2. `403` renders `FORBIDDEN` on Dashboard, Dataset Explorer, and Multisource, and retry recovers;
3. the nested subdomain is added, duplicate-rejected, removed, re-added, executed, and checked against JSON, CSV, and Markdown exports plus the Reports view;
4. the stepper control is checked at **320, 375, 768, 1280, and 1920 px**.

---

## 4. R4-1 — Nested subdomain runtime behavior

The Phase 4 gate configures a nested subdomain through the real UI, executes a real experiment against the disposable schema-v7 database, and verifies persistence, UI counts, and exports. The experiment uses deterministic synthetic data; it is software evidence, not empirical observational evidence.

| Check | Result | Evidence |
|---|---|---|
| Non-grid edge (`lat_min = 6.1`) rejected before submission | **PASS** | `align to the native 0.25°` status; Add disabled |
| Out-of-bounds edge (`lat_max = 16`) rejected | **PASS** | `strictly nested within the baseline domain`; Add disabled |
| Valid `6–12°N, 82–88°E` accepted | **PASS** | Appears in `Selected spatial subdomains` |
| Duplicate re-add rejected | **PASS** | `already selected`; Add disabled |
| Remove clears the alternative and restores the count | **PASS** | List empties; `Currently selected: 1 representation(s) = REP_0 + 0 alternative(s).`; Add enabled |
| Re-add restores the second representation | **PASS** | `Currently selected: 2 representation(s) = REP_0 + 1 alternative(s).` |
| Experiment executes to a terminal state | **PASS** | `COMPLETED` polled through `/status` |
| Generated representation ID | **PASS** | `REP_SUBDOMAIN_6p00_12p00_82p00_88p00` |
| Persisted comparison dimension | **PASS** | `spatial_subdomain` |
| Support relationship | **PASS** | `nested_subdomain`; shared ocean cells and shared cell-day observations `> 0` |
| Six-category conclusion | **PASS** | `conclusion_category` is one of the six required categories |
| UI executed/completed counts | **PASS** | `Executed representations: 2 (REP_0 + 1 alternatives)`; `Completed comparisons: 1 of 1` |
| Stability view dimension and overall status | **PASS** | `spatial_subdomain` row and exported overall status visible |
| Genuine `INELIGIBLE_DOMAIN` browser rendering | **NOT VERIFIED** | Client validation prevents an invalid subdomain from reaching the backend; backend generation is pytest-covered only |

Screenshots: `configure-nested-subdomain-1440x1000.png`, `representations-nested-subdomain-1440x1000.png`, `stability-nested-subdomain-1440x1000.png`, `reports-nested-subdomain-1440x1000.png`.

---

## 5. R4-2 — Stepper jump control at five widths

`frontend/e2e/phase4_final_verification.spec.ts` checks the native `Jump to scientific workflow stage` select at 320, 375, 768, 1280, and 1920 px.

| Check | Result |
|---|---|
| Control visible at every width | **PASS** |
| Non-null layout box; left edge ≥ 0; right edge within viewport | **PASS** at all five widths |
| Document scroll width ≤ viewport | **PASS** at all five widths |
| Focusable via keyboard | **PASS** at all five widths |
| Exactly 13 options | **PASS** at all five widths |
| Selecting step 7 navigates to `?step=7&tab=stability` | **PASS** at 1280 and 1920 px |
| Selecting step 1 returns to `?step=1&tab=dashboard` | **PASS** at 1280 and 1920 px |

Screenshot: `stepper-dropdown-1280x1000.png`.

**Limitation.** The open native `<select>` popup is drawn by the browser/OS, not the page, so its internal popup geometry cannot be captured by Playwright. The control, bounding box, focus, options, and navigation are verified; the popup's drawn position is `NOT VERIFIED`.

---

## 6. R4-3 — Canonical 13-step matrix

`frontend/e2e/workflow_navigation.spec.ts` (9 tests, all passed) runs all 13 direct URLs, then forward and reverse traversal. Each assertion checks `STEP n OF 13`, the `step` URL parameter, the derived `tab` parameter, and the active workspace tab label.

| Step | Canonical tab | View | Direct URL | Forward | Reverse |
|---:|---|---|---|---|---|
| 1 | Overview | `DashboardView` | PASS | — | PASS |
| 2 | Overview | `DashboardView` | PASS | PASS | PASS |
| 3 | Dataset Explorer | `DatasetExplorerView` | PASS | PASS | PASS |
| 4 | Representations | `RepresentationsView` | PASS | PASS | PASS |
| 5 | Representations | `RepresentationsView` | PASS | PASS | PASS |
| 6 | Representations | `RepresentationsView` | PASS | PASS | PASS |
| 7 | Stability Analysis | `StabilityAnalysisView` | PASS | PASS | PASS |
| 8 | Attribution | `AttributionView` | PASS | PASS | PASS |
| 9 | Attribution | `AttributionView` | PASS | PASS | PASS |
| 10 | Multisource | `MultisourceView` | PASS | PASS | PASS |
| 11 | Multisource | `MultisourceView` | PASS | PASS | PASS |
| 12 | Interpretation | `InterpretationView` | PASS | PASS | PASS |
| 13 | Provenance | `ProvenanceView` | PASS | PASS | — |

Additional verified transitions:

| Contract | Result |
|---|---|
| Next traverses 1→13; Previous traverses 13→1 | **PASS** |
| Browser back and forward restore the exact step in both directions | **PASS** |
| Each explicit Next/Previous action creates one history entry | **PASS** |
| Refresh preserves `step=9`, `exp=exp_phase1`, and `inv=inv_phase1` | **PASS** |
| Shared-step banner carries the exact active step for steps 1, 2, 4, 5, 6, 8, 9, 10, 11 | **PASS** |
| Shared-step banner is absent at steps without shared content | **PASS** |
| Workflow tab clicks open each tab's canonical first step | **PASS** |
| Workspace-only tabs hide the stepper and show the workspace context bar | **PASS** |
| Resume workflow returns to step 9 without duplicating Workbench UI; `exp` and `inv` survive | **PASS** |
| Legacy `?tab=attribution` canonicalizes to step 8 without an extra application entry | **PASS** |
| Valid `step=5` wins over conflicting `tab=provenance` while preserving `exp` | **PASS** |
| Invalid `step=99`/`tab=bogus` recovers to step 1 via replace semantics while preserving `inv` | **PASS** |
| Step 13 direct URL is stable | **PASS** |

---

## 7. R4-4 — Loading, authentication, empty, error, forbidden, retry, and isolation

### 7.1 Loading and server-error states

| Check | Result |
|---|---|
| Dashboard record request held open renders `dashboard-experiments-loading` | **PASS** |
| Loading state is not rendered as `EMPTY` or `ERROR` | **PASS** |
| Releasing the request renders a real overview or explicit empty state | **PASS** |
| Dataset grid `500` renders `data-state="ERROR"` | **PASS** |
| Dataset `500` is not rendered as `EMPTY` | **PASS** |
| Retry after the simulated outage renders the real Plotly grid | **PASS** |

Screenshots: `dashboard-loading-1280x800.png`, `dataset-error-1280x800.png`.

### 7.2 HTTP 403 and retry recovery

| Surface | Forbidden render | Not rendered as empty | Retry recovery |
|---|---|---|---|
| Dashboard experiment list | `data-state="FORBIDDEN"`, `ACCESS FORBIDDEN` | `dashboard-experiments-empty` absent | Real overview renders |
| Dataset Explorer grid | `data-state="FORBIDDEN"`, `ACCESS FORBIDDEN` | `dataset-grid-empty` absent | Real Plotly grid renders |
| Multisource catalogue | `data-state="FORBIDDEN"`, `ACCESS FORBIDDEN` | `multisource-catalog-empty` absent | Tenant catalogue renders |

Screenshots: `dashboard-forbidden-1280x800.png`, `dataset-forbidden-1280x800.png`, `multisource-forbidden-1280x800.png`.

### 7.3 Phase 2 state matrix (8 tests, all passed)

| State | Result |
|---|---|
| Signed-out views expose authentication states and no protected data | **PASS** |
| Authenticated empty workspace states are explicit, not failures or fabricated zeros | **PASS** |
| Authenticated populated workspace renders real counts and separates record types | **PASS** |
| Switching authentication context clears the previous tenant's experiment records | **PASS** |
| Failed retrieval shows an error with retry and never an empty claim | **PASS** |
| Dataset Explorer renders real grids and an explicit geographic empty state | **PASS** |
| Multisource separates the tenant catalogue from absent tenant datasets | **PASS** |
| Signed-out state panels stay within six viewports without horizontal overflow | **PASS** |

### 7.4 Workbench and investigation isolation

| Check | Level | Result |
|---|---|---|
| Empty Workbench is explicit, not fabricated evidence | Browser | **PASS** |
| Selected investigation persists across refresh and direct routes | Browser | **PASS** |
| Stale `inv=` link recovers or shows an explicit retryable error | Browser | **PASS** |
| Workflow/workspace navigation does not duplicate Workbench UI | Browser | **PASS** |
| Changing `investigationId` clears generation summary, replay banner, inspector, and pending alternatives while preserving the draft | Component | **PASS** |
| Rapid A→B→C switching between two genuinely populated persisted investigations | Browser | **NOT VERIFIED** |

The synthetic scratch database contains no persisted controlled investigations. The component test covers the state-reset contract with two investigation IDs, and the browser test covers empty and stale-link behavior. No investigation record was fabricated.

### 7.5 No stale results or cross-investigation attribution

| Check | Level | Result |
|---|---|---|
| Switching `experimentId` clears stale replay state, isolates `sessionStorage`, avoids cross-experiment queries, and stops polling on terminal | Component | **PASS** |
| Switching investigations updates the baseline and clears stale generated state | Component | **PASS** |
| Stale refresh shows last-known-good data only behind an explicit stale banner | Component | **PASS** |
| Changing tenant/session clears the previous tenant's records | Browser | **PASS** |
| Reports remain bound to the selected `exp`; active-context strip shows the same experiment name, ID prefix, `COMPLETED`, and `SYNTHETIC EVIDENCE` | Browser | **PASS** |

No cross-investigation attribution was observed. A genuine populated two-tenant browser A→B→C test remains unavailable (see §11).

---

## 8. R4-5 — Scientific consistency, report identity, and export identity

Verified across the canonical component suite, the Phase 3 browser spec, the Phase 4 nested experiment, and its exports:

| Check | Result |
|---|---|
| Capability counts: `4 of 7` fully executable, 1 partial, 1 unsupported, 1 schema-only | **PASS** |
| `depth_regime` remains `UNSUPPORTED` | **PASS** |
| Six presentation categories always render: `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, `DIRECTIONAL_REVERSAL`, `UNSUPPORTED`, `MISSING_OR_INELIGIBLE` | **PASS** |
| Missing counts render `Not reported`, never `0` | **PASS** |
| `UNSUPPORTED` and `MISSING_OR_INELIGIBLE` are counted from comparison records and not as stability evidence | **PASS** |
| Legacy `WEAKENED`/`DISAPPEARED`/`DIFFERENTLY_EXPLAINED` stay outside the six counts | **PASS** |
| Canonical RSI `0.5959143907173985` and four-score mean `0.5995581764290283` displayed separately | **PASS** |
| Governance: overall `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0` | **PASS** |
| Method A/B seven clauses and per-comparison selected/permitted/failed clauses | **PASS** |
| Sampling disclosure: `PCG64`, seed `42`, `replace=False`, deterministic subsets are not independent evidence | **PASS** |
| Representation counts: 5 standard / 8 configured / selected / executed / completed, all derived | **PASS** |
| Depth and multisource disclosures separate catalogue, ingestion, fusion, and inference | **PASS** |
| Reference values and live investigation values are labelled separately | **PASS** |

### 8.1 Report and export identity

| Check | Result |
|---|---|
| JSON export version `1.0.0` and matching experiment ID | **PASS** |
| JSON representations exactly `REP_0` + `REP_SUBDOMAIN_6p00_12p00_82p00_88p00` | **PASS** |
| JSON comparison dimension `spatial_subdomain` | **PASS** |
| JSON overall stability equals `/results` | **PASS** |
| CSV header is the 13-column comparison contract | **PASS** |
| CSV contains exactly one data row with the comparison ID, `spatial_subdomain`, and comparison status | **PASS** |
| Markdown contains the subdomain representation ID, `SDR-008 Option A`, and the exported overall status | **PASS** |
| Report evidence banner labels the run `SYNTHETIC DEMONSTRATION REPORT — Not Empirical Observational Evidence` | **PASS** |
| Report note states exports record `provisional findings` and do not establish `calibration acceptance or scientific validation` | **PASS** |
| Reports view shows canonical RSI `0.5959143907173985` and the reference/live export note | **PASS** |
| Active-context strip binds the report to the executed experiment (`name`, ID prefix, `STATE: COMPLETED`, `SYNTHETIC EVIDENCE`) | **PASS** |

The JSON, CSV, and Markdown exports therefore describe the same experiment, representations, comparison dimension, classification, and provisional status that the UI renders. No export substitutes a reference value for a live result.

---

## 9. Dataset Explorer, Multisource, Workbench, and Evaluation coverage

| Surface | Verified | Not verified |
|---|---|---|
| Dataset Explorer | Real grid rendering; explicit geographic empty state; loading; `500` + retry; `403` + retry; no fabricated data | A physically empty genuine geographic domain is not available in the synthetic fixture |
| Multisource | Tenant catalogue; absent tenant datasets; geography overlay; `403` + retry; catalogue/ingestion/fusion/inference separation; depth disclosure | Genuine ARGO, RAMA, or BOBOA tenant ingestion; real five-year NOAA fixtures |
| Workbench | Empty state; selected-investigation persistence; stale-link recovery; state-reset on investigation change; no duplicated UI; export/replay contracts where a genuine fixture exists | Rapid populated A→B→C browser switching; `workbench_evaluation.spec.ts` real-fixture run; controlled-investigation creation |
| Evaluation | Component/unit contracts; synthetic navigation and rendering | Real-fixture evaluation run; persisted investigation evaluation |

The `oceanx.spec.ts` synthetic workflow completed Dataset → Configure → Execute → Representations → Stability → Attribution → Reports → Provenance → Replay → History in 48.1 s. It is a software workflow proof on synthetic data, not empirical validation.

---

## 10. Responsive regression

| Check | Result |
|---|---|
| 14 tabs at 320, 375, 768, 1280, and 1920 px (70 tab-width checks) | **PASS** |
| Document width ≤ viewport + 1 px on every tab and width | **PASS** |
| Tab strip keeps all tabs on one row | **PASS** |
| Scroll controls appear only when the tab strip actually overflows | **PASS** |
| Protected experiment selectors render with an in-viewport layout box at every width | **PASS** |
| No runtime page errors during the matrix | **PASS** |

The 768 px Execution Monitor defect described in §3.2 was found by this guard and is now covered by it.

---

## 11. Explicitly not verified

| Item | Reason |
|---|---|
| Genuine populated second/third investigation A→B→C browser switching | Synthetic Workbench store is empty; no genuine fixture available. Component-level reset contract passes. |
| Genuine ARGO/RAMA/BOBOA tenant ingestion and real five-year NOAA fixtures | Fixtures unavailable; no data was fabricated. `multisource_auth.spec.ts` and `phase4c_p1.spec.ts` were not run. |
| Browser rendering of a genuine `INELIGIBLE_DOMAIN` comparison | Client validation prevents invalid subdomains from reaching the backend; backend generation is pytest-covered only. |
| Native `<select>` popup drawn geometry | OS/browser-rendered popup cannot be captured by Playwright. |
| P3-5 per-record provenance/as-of metadata | `SourceDatasetRecordSchema` lacks tenant ID and as-of fields; badges/dates were not invented. |
| Release-database browser/API compatibility in this pass | Phase 4 browser gates use the disposable scratch DB. Release DB integrity was verified read-only; its application compatibility is recorded in the Phase 5B report. |
| Controlled-investigation creation | Zero registered evidence configurations; no evidence was fabricated. |
| Phase 5 controlled-investigation enablement | Not started in this pass; separately gated. |

---

## 12. Files added or changed in Phase 4

| File | Change |
|---|---|
| `frontend/e2e/phase4_final_verification.spec.ts` | Four-test final gate: loading + `500`/retry; `403`/retry; nested subdomain add/remove/duplicate/out-of-bounds/non-grid + JSON/CSV/Markdown + report identity/provisional note; stepper at five widths |
| `frontend/e2e/responsive_layout.spec.ts` | Five-width, 14-tab guard with conditional scroll controls and protected selector boxes |
| `frontend/e2e/beginner_experience.spec.ts` | Wait for capability metadata to settle before the before/after snapshot comparison |
| `frontend/src/views/ExecutionMonitorView.tsx` | 768 px overflow fix: `sm:flex-wrap` header and `min-w-0 max-w-full` controls |
| `frontend/src/views/RepresentationsView.tsx` | Completed-comparison count uses `SUCCESS` |
| `frontend/src/test/scientific_scope_phase3.test.tsx` | Comparison fixtures corrected to `SUCCESS` |
| `frontend/e2e/phase3_scientific_scope.spec.ts` | Comparison fixtures corrected to `SUCCESS`; Phase 3 browser gate retained |
| `docs/validation/UI_WORKFLOW_PHASE4_FINAL_VERIFICATION.md` | This document |
| `docs/validation/FINAL_EVIDENCE_INDEX.md` | Current Phase 4 evidence and database state |
| `docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md` | Phase 4 / R4 dispositions and current verification figures |
| `docs/validation/phase4-assets/` | Logs and screenshots listed in §2 and §13 |

All Phase 1–3 changes remain in the working tree, uncommitted and unpushed.

---

## 13. Evidence inventory

### Current evidence

| Artifact | Content |
|---|---|
| `playwright-phase4-final.log` | Phase 4 gate: 4/4 passed, 1.3 m |
| `playwright-responsive-final.log` | Responsive layout: 1/1 passed, 2.1 m |
| `playwright-beginner-final.log` | Beginner contract: 9/9 passed, 1.1 m |
| `playwright-full-synthetic-final.log` | Complete synthetic suite: 39/39 passed, 5.9 m |
| `vitest-full-final.log` | Vitest: 17 files, 185/185 passed, 140.92 s |
| `phase4-static-gates-final.log` | Typecheck/lint/build, all exit 0 |
| `dashboard-loading-1280x800.png` | Explicit loading state |
| `dataset-error-1280x800.png` | Dataset Explorer `500` + retry state |
| `dashboard-forbidden-1280x800.png` | Dashboard `403` state |
| `dataset-forbidden-1280x800.png` | Dataset Explorer `403` state |
| `multisource-forbidden-1280x800.png` | Multisource catalogue `403` state |
| `configure-nested-subdomain-1440x1000.png` | Valid nested subdomain selected, counts visible |
| `representations-nested-subdomain-1440x1000.png` | Executed 2 representations, 1 of 1 comparison |
| `stability-nested-subdomain-1440x1000.png` | Subdomain comparison and overall status |
| `reports-nested-subdomain-1440x1000.png` | Canonical RSI, synthetic banner, provisional note |
| `stepper-dropdown-1280x1000.png` | Jump control at 1280 px |

### Superseded evidence

| Artifact | Status |
|---|---|
| `playwright-phase4.log` | Superseded by `playwright-phase4-final.log` (3-test draft) |
| `vitest-full.log` | Superseded by `vitest-full-final.log` (148-test run) |
| `static-gates-build-final.log`, `build-after-monitor-fix.log` | Superseded by `phase4-static-gates-final.log` |

---

## 14. Exit criteria and readiness

| Phase 4 exit criterion | Status |
|---|---|
| All new and strengthened tests pass | **PASS** |
| No regression in the complete synthetic suite | **PASS** (39/39) |
| No regression in the complete frontend unit/component suite | **PASS** (17 files, 185/185) |
| Typecheck, lint, and production build pass | **PASS** (exit 0) |
| Full 13-step matrix on the release build | **PASS** |
| Stepper verified at the five required widths | **PASS**, with native-popup limitation recorded |
| Subdomain add/remove/duplicate/out-of-bounds/non-grid verified | **PASS**; browser `INELIGIBLE_DOMAIN` remains `NOT VERIFIED` |
| Loading/auth/empty/error/forbidden/retry states verified | **PASS** |
| Scientific disclosure, six categories, RSI, Method A/B, sampling, counts verified | **PASS** |
| Report/export identity and provisional status verified | **PASS** |
| Genuine populated Workbench switching and real multisource ingestion | **NOT VERIFIED** |
| Release DB integrity preserved | **PASS** (schema v7, hash unchanged) |

### Readiness classification

**`DEMONSTRABLE WITH LIMITATIONS`**

Rationale:

- The demonstration path is complete and evidence-backed for synthetic data: navigation, truthful states, scientific disclosures, report/export identity, responsive behavior, and the core workflow.
- The higher classification (`MVP SCIENTIFICALLY DEFENSIBLE WITHIN DECLARED SCOPE`) is not justified: genuine populated Workbench A→B→C, genuine ARGO/RAMA/BOBOA ingestion, browser-level `INELIGIBLE_DOMAIN`, and P3-5 per-record provenance remain unverified, and the governance status is explicitly `SCIENTIFICALLY_VALIDATED = 0`.
- `NOT READY` would understate the evidence: every executable Phase 4 gate passed after the two presentation fixes, with no known release-blocking defect remaining in scope.

Phase 4 is complete. Phase 5 controlled-investigation enablement was not started in this pass and remains separately gated.

---

## 15. Exact Git status at completion

Command: `git status --porcelain=v1`

Summary: **72 entries — 31 modified tracked, 41 untracked, 0 staged, 0 deleted.** Branch `reconcile/local-improvements`; HEAD `26c756090eaae06cd4a15acec73342bba72f3d18`. No commit, push, merge, reset, clean, stash, checkout, or branch switch was performed.

Modified tracked (31):

```text
README.md
docs/validation/FINAL_EVIDENCE_INDEX.md
frontend/e2e/responsive_layout.spec.ts
frontend/src/App.tsx
frontend/src/api/client.ts
frontend/src/components/ControlledOrchestrationPanel.tsx
frontend/src/components/DemonstrationStepper.tsx
frontend/src/components/InvestigationOverview.tsx
frontend/src/components/Navigation.tsx
frontend/src/components/demonstrationStages.ts
frontend/src/test/def036_multisource_history.test.tsx
frontend/src/test/frontend.test.tsx
frontend/src/test/investigation_presentation.test.tsx
frontend/src/test/multisource.test.tsx
frontend/src/test/research_workbench_evaluation.test.tsx
frontend/src/views/AttributionView.tsx
frontend/src/views/ConfigureExperimentView.tsx
frontend/src/views/DashboardView.tsx
frontend/src/views/DatasetExplorerView.tsx
frontend/src/views/ExecutionMonitorView.tsx
frontend/src/views/ExperimentsHistoryView.tsx
frontend/src/views/InterpretationView.tsx
frontend/src/views/MultisourceView.tsx
frontend/src/views/ProvenanceView.tsx
frontend/src/views/ReportsView.tsx
frontend/src/views/RepresentationsView.tsx
frontend/src/views/ResearchWorkbenchView.tsx
frontend/src/views/StabilityAnalysisView.tsx
frontend/src/views/experimentConfig.ts
oceanx/api/schemas.py
oceanx/api/services/orchestration_service.py
```

Untracked (41):

```text
docs/education/
docs/validation/BEGINNER_FRIENDLY_EXPERIENCE_DELIVERY.md
docs/validation/OCEANX_DOCUMENTATION_INTEGRATION.md
docs/validation/UI_NAVIGATION_ALIGNMENT_DELIVERY.md
docs/validation/UI_WORKFLOW_PHASE0_BASELINE.md
docs/validation/UI_WORKFLOW_PHASE1_DELIVERY.md
docs/validation/UI_WORKFLOW_PHASE2_DELIVERY.md
docs/validation/UI_WORKFLOW_PHASE3_DELIVERY.md
docs/validation/UI_WORKFLOW_PHASE4_FINAL_VERIFICATION.md
docs/validation/UI_WORKFLOW_PHASE5A_MIGRATION_READINESS.md
docs/validation/UI_WORKFLOW_PHASE5B_RELEASE_MIGRATION.md
docs/validation/UI_WORKFLOW_PHASES_0_TO_5B_CONSOLIDATED_REPORT.md
docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md
docs/validation/beginner-experience-assets/
docs/validation/nav-alignment-assets/
docs/validation/phase0-assets/
docs/validation/phase1-assets/
docs/validation/phase1-matrix.json
docs/validation/phase2-assets/
docs/validation/phase3-assets/
docs/validation/phase4-assets/
frontend/e2e/beginner_experience.spec.ts
frontend/e2e/phase2_data_states.spec.ts
frontend/e2e/phase3_scientific_scope.spec.ts
frontend/e2e/phase4_final_verification.spec.ts
frontend/e2e/workflow_navigation.spec.ts
frontend/src/components/DataStatePanel.tsx
frontend/src/components/RsiSourceLabel.tsx
frontend/src/components/ScientificScopeDisclosure.tsx
frontend/src/components/StabilityCategorySummary.tsx
frontend/src/components/WorkflowStepBanner.tsx
frontend/src/components/education/
frontend/src/components/navigationState.ts
frontend/src/education/
frontend/src/test/beginner_experience.test.tsx
frontend/src/test/data_states_phase2.test.tsx
frontend/src/test/navigationState.test.ts
frontend/src/test/navigation_order.test.tsx
frontend/src/test/scientific_scope_phase3.test.tsx
frontend/src/test/workbench_identity_phase2.test.tsx
frontend/src/utils/scientificGovernance.ts
```
