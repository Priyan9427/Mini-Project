# UI Workflow Phase 3 Delivery — Scientific Presentation and Disclosure

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

**Date:** 2026-12-14 (audit revision)
**Branch:** `reconcile/local-improvements`
**HEAD:** `26c756090eaae06cd4a15acec73342bba72f3d18`
**Worktree:** `C:\Users\admin\Desktop\Mini-Project-reconciliation`
**Scope:** P3-1 through P3-11 from `docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md`.
**Status:** P3-1 through P3-11 implemented and verified, with P3-5 **partial** because the API/schema does not expose per-record provenance or as-of metadata. All work remains uncommitted and unpushed. Phase 4 was not started during this delivery pass.

> **Revision note.** This revision replaces stale figures in the earlier drafts: the release database is schema **v7** (not v3), the working tree has **71** entries (not 51), and the suites now contain **28** focused and **185** full tests (not 15/148 or 21/178). Every figure below was re-measured on 2026-12-14 after the second hardening pass. Earlier-run log files are explicitly marked as superseded in §9.

---

## 1. Repository state and preservation

| Item | Value |
|---|---|
| Branch | `reconcile/local-improvements` |
| HEAD | `26c756090eaae06cd4a15acec73342bba72f3d18` (unchanged) |
| Release DB | `data/oceanx_experiments.db` |
| Release DB schema | **v7** — `schema_version` rows 1–7; v4–v7 applied `2026-12-14T06:01:47Z` before this phase |
| Release DB size | 21,360,640 bytes |
| Release DB SHA-256 (before verification) | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| Release DB SHA-256 (after verification) | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` (byte-identical) |
| Integrity / foreign keys | `quick_check = ok`; startup log `foreign_key_violations=0` |
| Disposable E2E DB | `scratch/e2e_pw.db`, schema v7 (`quick_check = ok`), reseeded for each Playwright run |
| Second worktree | `C:\Users\admin\Desktop\Mini-Project` at `3f73ead [main]`, not modified |

The release database was opened **read-only** for schema inspection. No migration, release-data write, commit, push, merge, reset, clean, stash, rebase, or branch switch was performed. Runtime verification wrote only to `scratch/` and `frontend/dist/`.

---

## 2. Architecture

Phase 3 adds a presentation layer over existing scientific data. It does not change any scientific calculation, threshold, classification, RSI value, or persisted result.

1. **Frozen governance values.** `frontend/src/utils/scientificGovernance.ts` holds the exact canonical values and the capability/experiment labels. Canonical RSI and the four-score mean are separate constants and cannot be substituted for one another.
2. **Canonical capability metadata.** `summarizeCapabilities` reads `canonical_dimensions` and per-dimension `execution_capability` from `GET /api/v1/representations/capabilities` (backed by `DIMENSION_CAPABILITIES` / `capability_report()`), not from visible configuration controls. When the endpoint is unavailable, a documented profile is shown only with the label `Documented profile — API unavailable`.
3. **One shared disclosure.** `ScientificScopeDisclosure` renders status, calibration, validation count, both RSI values with their derivation distinction, the five-class information legend, capability counts/chips, the depth `UNSUPPORTED` block, context-specific notes, and the full multisource disclosure on the Multisource view. Compact form also names every non-fully-executable dimension and the two cross-cutting inference limits.
4. **Six-category accounting.** `StabilityCategorySummary` renders `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, `DIRECTIONAL_REVERSAL`, `UNSUPPORTED`, and `MISSING_OR_INELIGIBLE`. A missing field renders `Not reported`, never `0`. `WEAKENED`, `DISAPPEARED`, and `DIFFERENTLY_EXPLAINED` remain separate backend categories and are not folded into the six counts. Failed/ineligible runs are excluded from stability and instability evidence and are disclosed as sharing the backend `MISSING_OR_INELIGIBLE` bucket because the API exposes no separate sub-counts.
5. **Presentation-only backend adapter.** For legacy comparisons without a persisted `conclusion_category`, `_presentation_conclusion_category` maps the persisted status, stability status, directional-reversal flag, and justification/error fields to the six display categories. It does not rewrite the stored comparison or recompute inference.
6. **RSI source labels.** `RsiSourceLabel` distinguishes canonical governance RSI, four-score mean, persisted investigation RSI, recomputed profile RSI, and experiment-comparison RSI. `RSI_DISTINCTION` states that the canonical SDR-008 Option A value is not reproducible from the four-score arithmetic and that neither value establishes calibration acceptance or validation.
7. **Reference/live separation.** The demonstration stepper is explicitly a reference guide. Dashboard’s “Scientific Reference Grid” labels each card by source: study domain and equivalence margin are reference definitions, archive horizon is live dataset metadata when a dataset summary exists, and execution capability is canonical API metadata. Live result positions read only the selected experiment or investigation; absent values render `Not reported`/`Not available`, never reference-guide numbers.
8. **One five-class vocabulary.** `INFORMATION_CLASSES` defines reference/illustrative, public/tenant catalogue, current investigation, verified empirical, and synthetic/analytical information once; every disclosure renders that same legend.
9. **Method purpose and limits.** `METHOD_PURPOSE` explains Method A (independent standard errors, including cross-cadence comparisons without matched daily pairs) and Method B (common-calendar Moving Block Bootstrap when all seven clauses pass), and states that neither method is claimed more accurate or superior without evidence.

---

## 3. Hardening applied in this audit pass

The prior Phase 3 implementation was audited rather than rebuilt. Twelve presentation gaps were found and closed across two hardening passes:

| # | Gap | Change | Evidence |
|---|---|---|---|
| 1 | Compact disclosure showed only aggregate `4/7` counts, hiding which dimensions were degraded and never stating cross-sensor TOST or sampling non-independence. | Compact form now lists every non-fully-executable dimension chip (`Temporal window: Partially executable`, `Depth regime: Unsupported`, `Source composition: Schema only`) plus `scientific-scope-inference-limits`: `Cross-sensor TOST: UNSUPPORTED` and `Sampling alternatives: deterministic subsets, not independent evidence`. | Component tests; Dashboard/Stability/Representations screenshots. |
| 2 | The capability-source badge said nothing while metadata was loading, so a fallback or pending state could be misread. | `CapabilityBadge` accepts `loading` and renders `Capability metadata loading…`; the canonical invariants remain visible during that state. | Component test `keeps governance invariants visible while capability metadata loads`. |
| 3 | Dashboard and Stability legends still showed only four categories, omitting `UNSUPPORTED` and `MISSING_OR_INELIGIBLE`. | Both legends expanded to six cards/columns with explicit wording that `UNSUPPORTED` is not a stability finding and failed/ineligible runs are never counted as stable. | Component test + screenshots. |
| 4 | Empty and loading early returns bypassed the shared disclosure on Stability, Representations, Attribution, Interpretation, Provenance, and Reports. | The disclosure is now rendered inside those states (with the view's own context), so scope limits are visible before any result exists. | Component tests for Stability empty/loading; code inspection for the other five. |
| 5 | Dashboard RSI readouts had no source label. | Both Dashboard RSI surfaces now render `RsiSourceLabel` with `source="persisted_investigation"` and `showValue={false}`. | Component test asserting no canonical label appears on Dashboard. |
| 6 | Sampling note said alternatives are "not independent samples", which understated the evidential problem. | Reworded to "deterministic subsets of the same underlying daily observations … not independent evidence". | Configure/Sampling component test. |
| 7 | Cross-sensor inference status lived only in prose. | Added `MULTISOURCE_DISCLOSURE.crossSensorTostInference = 'UNSUPPORTED'` and rendered it in compact form. | Compact-disclosure component test. |
| 8 | The five required information classes existed only as scattered copy, so reference, catalogue, investigation, empirical and synthetic information could be conflated. | Added canonical `INFORMATION_CLASSES` and rendered the five-class legend in the shared disclosure on every surface. | Constant and disclosure tests; production browser. |
| 9 | Configure still showed hardcoded `SUPPORTED` badges (including `BASELINE • SUPPORTED`), competing with the canonical capability metadata. | Temporal/spatial/sampling/subdomain badges now derive from `summarizeCapabilities`; fallback renders `Documented: …`; baseline is `BASELINE • ANCHORED`, not a capability claim. | Component tests for canonical and fallback badges; production browser. |
| 10 | ARGO 0–5 m temperature was not explicitly distinguished from OISST foundation SST. | Added `MULTISOURCE_DISCLOSURE.argoFoundationSst`, a seventh disclosure point, and a caption inside the Multisource colocation diagnostic. | Constant/disclosure tests and Multisource component test. |
| 11 | Method A/B copy named the clauses but not each method’s analytical purpose, inviting an unsupported superiority reading. | Added `METHOD_PURPOSE` for both methods plus a non-superiority statement in Configure and Stability details. | Component tests for Configure and expanded Stability row; production browser. |
| 12 | Dashboard’s reference grid had one static `Reference guide` badge even when the archive horizon came from live dataset metadata. | Per-card source chips now distinguish `Reference` from `Live dataset`; the section badge reads `Reference + live dataset` only when a dataset summary exists. | Component tests for mixed and reference-only states; production browser. |

Focused tests grew from 15 to **28** with coverage for the five information classes, RSI derivation distinction, ARGO/foundation-SST wording, canonical/fallback Configure badges, Method A/B purpose and non-superiority, failed/ineligible bucket wording, and the mixed versus reference-only Dashboard grid.

---

## 4. P3-1 through P3-11 disposition

| Fix | Status | Implementation and evidence |
|---|---|---|
| `P3-1` | **DELIVERED** | `DashboardView` derives `4 of 7 fully executable` and `1 partial • 1 unsupported • 1 schema-only` from canonical capability metadata; `ScientificScopeDisclosure` lists all seven dimensions with execution-capability chips, and Configure’s temporal/spatial/sampling/subdomain badges derive from the same metadata. Fallback is labelled `Documented: …`/`Documented profile — API unavailable`; loading is labelled `Capability metadata loading…`. Evidence: focused capability tests, Phase 3 E2E capability source and `depth_regime=UNSUPPORTED`, Dashboard screenshot. |
| `P3-2` | **DELIVERED** | Backend adds `ComparisonDetailResponse.conclusion_category` and workspace `unsupported_count`/`missing_or_ineligible_count`; `StabilityCategorySummary` renders all six categories, and `countsFromComparisons` counts only those six. The previous stable-by-subtraction path is gone. The summary states that failed/ineligible runs share the backend `MISSING_OR_INELIGIBLE` bucket. Evidence: component tests; backend adapter coverage exists in `tests/analysis/test_spatial_support_and_unsupported.py` and `tests/analysis/test_stability_attribution_engine.py` (not re-run in this frontend pass), `stability-six-categories-1440x1000.png`. |
| `P3-3` | **DELIVERED** | `DemonstrationStepper` renders `Reference guide — not a live result` and `5Y Reference Guide:`/`Baseline reference:`. Dashboard’s reference grid labels each card `Reference` or `Live dataset`, and the section badge changes only when live dataset metadata is present. Live positions in analysis views read selected records and show explicit unavailable/empty states. Evidence: stepper unit test, Dashboard grid tests and Phase 3 E2E. |
| `P3-4` | **DELIVERED** | Canonical RSI `0.5959143907173985` and four-score mean `0.5995581764290283` are displayed separately with distinct labels. `RSI_DISTINCTION` explains that the canonical value is the SDR-008 Option A governance value, that it is not reproducible from the four-score arithmetic, and that neither establishes validation. Stability, Attribution, Interpretation, and Reports carry `experiment_comparisons` source labels; Dashboard carries `persisted_investigation`; Reports says `Report RSI (Option A, not canonical)`. Evidence: RSI label tests, Dashboard source test, interpretation/reports tests, Phase 3 E2E. |
| `P3-5` | **PARTIAL** | Multisource is labelled tenant-scoped, distinguishes tenant-ingested records from the NOAA baseline, and renders the full provenance/inference disclosure. Per-record `REFERENCE PILOT` vs `THIS TENANT` badges and dataset/tenant/as-of fields were **not** added because neither the API response nor the schema carries those fields (`SourceDatasetRecordSchema` has no tenant id or as-of timestamp). No metadata was invented. |
| `P3-6` | **DELIVERED** | Shared disclosure states depth regime `UNSUPPORTED` and that surface OISST cannot establish subsurface representation robustness. The Multisource depth panel carries a `Descriptive inspection only` caption, and the colocation diagnostic states that ARGO 0–5 m temperature is not identical to OISST foundation SST and that near-surface colocation is not sensor fusion. Evidence: depth disclosure tests, ARGO constant/disclosure and Multisource tests. |
| `P3-7` | **DELIVERED** | Configure lists all seven Method B clauses, states Method A remains authoritative under `se_choice="auto"` until SDR-009 ratification, explains each method’s purpose, and states that neither is claimed superior. Stability renders the selected uncertainty method, Method B permitted/not-permitted state, failed clauses, reasons, and the same purpose/non-superiority copy per comparison. Evidence: configuration test, Stability expanded-row test, Phase 3 E2E. |
| `P3-8` | **DELIVERED** | Configure and Stability disclose `PCG64`, seed `42`, `replace=False`, the sampling unit implication, and that overlapping alternatives are deterministic subsets, not independent evidence. Evidence: configuration test; Phase 3 E2E checks `PCG64` and `replace=False`. |
| `P3-9` | **DELIVERED** | Configure states PROT `0.010 °C/year`, bootstrap replications `200`, minimum observations `30`, diagnostic alpha `0.01`, sieve bootstraps `4999`, diagnostic seed `42`, and that these are exploratory settings, not accepted calibration. Evidence: configuration test. |
| `P3-10` | **DELIVERED** | One reusable `ScientificScopeDisclosure` is rendered on Dashboard, Representations, Stability, Configure, Attribution, Interpretation, Provenance, Reports, Multisource, Workbench, and Experiment History (11 views, 12 context variants), including their empty/loading states where applicable. It carries the five-class `INFORMATION_CLASSES` legend and RSI derivation distinction on every surface. The global stepper does not embed the full card because it is a constrained horizontal header; its reference/live separation is handled by the explicit labels in P3-3. |
| `P3-11` | **DELIVERED** | `experimentConfig.ts` derives `STANDARD_OAT_REPRESENTATION_COUNT = 5` and `CONFIGURED_DEFAULT_REPRESENTATION_COUNT = 8` from `DEFAULT_CONFIG_DRAFT` arrays. Representations and Configure render those values plus selected/executed/completed counts, with a note that the populations differ. Evidence: derivation unit test and representation/configuration tests. |

---

## 5. Scientific invariants preserved

| Invariant | Value | Status |
|---|---|---|
| Overall status | `INCONCLUSIVE` | Unchanged |
| Calibration | `CALIBRATION_NOT_ACCEPTED` | Unchanged |
| Scientific validation | `SCIENTIFICALLY_VALIDATED = 0` | Unchanged |
| Canonical RSI | `0.5959143907173985` | Unchanged; exact 16-decimal display |
| Four-score mean | `0.5995581764290283` | Unchanged; displayed separately |
| `UNSUPPORTED` vs `INCONCLUSIVE` | Distinct categories | Preserved in UI and backend counts |
| Baseline exclusion | REP_0 excluded from category counts | Preserved |
| Failed/ineligible exclusion | Not counted as stability evidence | Preserved as `MISSING_OR_INELIGIBLE` |
| Depth stability claim | None | Explicit `UNSUPPORTED` disclosure |
| Empirical multisource claim | None | Catalogue/ingestion/fusion/inference separated |
| Cross-sensor TOST | `UNSUPPORTED` | Constant + compact chip + prose |

No scientific artifact, manifest, dataset, evidence record, mask, or release database content was modified.

---

## 6. Files changed

### New Phase 3 modules, tests, and evidence

| File | Purpose |
|---|---|
| `frontend/src/utils/scientificGovernance.ts` | Frozen governance values, five-class information vocabulary, RSI derivation distinction, Method A/B purpose/non-superiority, Method B clauses, sampling defaults, depth/multisource disclosures, canonical dimension order, capability summary/fallback, cross-sensor TOST status. |
| `frontend/src/components/ScientificScopeDisclosure.tsx` | Shared disclosure with five-class legend, canonical/four-score RSI and derivation distinction, capability counts/chips, compact degraded-dimension chips and inference limits, loading-aware badge, depth block, context notes. |
| `frontend/src/components/StabilityCategorySummary.tsx` | Six-category renderer and comparison-derived counts; failed/ineligible bucket note. |
| `frontend/src/components/RsiSourceLabel.tsx` | Five-way RSI source distinction. |
| `frontend/src/test/scientific_scope_phase3.test.tsx` | 28 Phase 3 component/contract tests. |
| `frontend/e2e/phase3_scientific_scope.spec.ts` | Production-build disclosure, count, RSI, reference/live and six-width browser verification. |
| `docs/validation/phase3-assets/` | Screenshots and logs listed in §9. |

### Modified application and API (Phase 3 work)

| File | Change |
|---|---|
| `frontend/src/App.tsx` | One capability query passed to all relevant views. |
| `frontend/src/api/client.ts` | `conclusion_category`, `unsupported_count`, `missing_or_ineligible_count` schema fields. |
| `oceanx/api/schemas.py` | Comparison and workspace response fields. |
| `oceanx/api/services/orchestration_service.py` | Six-category presentation adapter, comparison category, workspace counts. |
| `frontend/src/views/DashboardView.tsx` | Canonical capability display, six-category summary and legend, persisted-investigation RSI source labels, per-card reference/live grid labels, live/reference section badge. |
| `frontend/src/views/RepresentationsView.tsx` | Capability guide, shared disclosure in result and empty/loading states, derived 5/8/selected/executed/completed strip. |
| `frontend/src/views/StabilityAnalysisView.tsx` | Shared disclosure in result and empty/loading states, six-category legend, RSI source label, Method B results disclosure, Method A/B purpose and non-superiority. |
| `frontend/src/views/ConfigureExperimentView.tsx` | Method A/B seven clauses, purpose/non-superiority, sampling/defaults disclosure, canonical capability badges with documented fallback, derived counts. |
| `frontend/src/views/AttributionView.tsx` | Shared disclosure in result and empty/loading states; experiment-report RSI weight labelling. |
| `frontend/src/views/InterpretationView.tsx` | Shared disclosure in result and empty/loading states; `EXPERIMENT REPORT RSI` label. |
| `frontend/src/views/ProvenanceView.tsx` | Shared disclosure in result and no-experiment states; replay verification is reproducibility, not scientific validation. |
| `frontend/src/views/ReportsView.tsx` | Shared disclosure in result and no-experiment states, report RSI label, reference/live export note. |
| `frontend/src/views/MultisourceView.tsx` | Full multisource disclosure, ARGO-versus-foundation-SST colocation caption, and depth-panel `Descriptive inspection only` / `UNSUPPORTED` caption. |
| `frontend/src/views/ResearchWorkbenchView.tsx` | Capability props with local fallback, shared disclosure. |
| `frontend/src/views/ExperimentsHistoryView.tsx` | History-context disclosure and persisted-RSI labels. |
| `frontend/src/views/experimentConfig.ts` | Derived standard/configured representation counts. |
| `frontend/src/components/DemonstrationStepper.tsx` | Reference-guide labels; no reference metric presented as a live result. |
| `frontend/src/components/demonstrationStages.ts` | Canonical/four-score RSI wording kept distinct. |
| `frontend/src/components/InvestigationOverview.tsx` | Persisted-investigation RSI source label. |
| `frontend/src/components/ControlledOrchestrationPanel.tsx` | Persisted-investigation RSI source label. |
| `frontend/src/test/frontend.test.tsx` | Updated Phase 3 dashboard/capability expectations. |
| `frontend/src/test/multisource.test.tsx` | Depth disclosure assertions and updated Phase 2/3 expectations. |
| `frontend/src/test/def036_multisource_history.test.tsx` | Updated disclosure/state expectations. |
| `frontend/src/test/investigation_presentation.test.tsx` | RSI source label expectations. |
| `frontend/src/test/research_workbench_evaluation.test.tsx` | Updated Workbench presentation expectations. |

Phase 1/2 files remain modified in the same working tree and were preserved.

---

## 7. Presentation adapter behavior

The six-category display contract is satisfied without changing persisted science:

1. Newer comparison records persist `conclusion_category`.
2. Legacy records are resolved in this order: persisted `conclusion_category`, `stability_classification.conclusion_category`, `finding_comparison.conclusion_category`, then the persisted status/stability status and directional-reversal flag.
3. `FAILED`, `INVALID`, missing stability status, or an explicit ineligible reason resolve to `MISSING_OR_INELIGIBLE`, not `UNSTABLE`.
4. `UNSUPPORTED` remains `UNSUPPORTED`; it is never counted as stable or inconclusive.
5. Workspace counts expose `stable_count`, `unstable_count`, `inconclusive_count`, `reversal_count`, `unsupported_count`, and `missing_or_ineligible_count`.
6. Legacy categories `WEAKENED`, `DISAPPEARED`, and `DIFFERENTLY_EXPLAINED` are left outside the six required counts.

---

## 8. Test results

### 8.1 Phase 3 focused unit/component suite

| Item | Value |
|---|---|
| Command | `npx vitest run src/test/scientific_scope_phase3.test.tsx` |
| Result | 1 file, **28/28 tests passed**, exit 0, **8.45 s** |
| Evidence | `docs/validation/phase3-assets/phase3-focused-final.log` |
| Covers | Exact RSI values and derivation distinction, five-class legend, capability summary/fallback/loading, canonical and documented Configure badges, compact degraded dimensions, cross-sensor TOST and sampling independence, six categories including failed/ineligible bucket wording, missing counts, legacy category exclusion, shared disclosure, depth, ARGO/foundation SST, Method A/B purpose and non-superiority, sampling defaults, derived 5/8 counts, reference/live Dashboard grid, Dashboard RSI sources, Stability empty/loading, report RSI/source labels. |

### 8.2 Full frontend suite

| Item | Value |
|---|---|
| Command | `npx vitest run` |
| Result | **17 files, 185/185 tests passed**, exit 0, **144.24 s** |
| Evidence | `docs/validation/phase3-assets/vitest-full-phase3-final.log` |
| Comparison | Phase 2 baseline was 17 files / 172 tests; Phase 3 adds 13 focused tests and removes none. |

The run emitted jsdom environment notices; there were no failures.

### 8.3 Static gates

| Gate | Command | Result |
|---|---|---|
| Typecheck | `npx tsc --noEmit -p tsconfig.app.json` | Exit 0 |
| Lint | `npx oxlint` | Exit 0; **4 warnings, 0 errors** |
| Production build | `npx vite build` | Exit 0; built in 4.43 s |

Evidence: `docs/validation/phase3-assets/phase3-static-gates-final.log` (explicit `TYPECHECK_EXIT=0`, `LINT_EXIT=0`, `BUILD_EXIT=0`).

Lint warnings are unchanged from Phase 2: two `react(only-export-components)` in `DataStatePanel.tsx`, one in `StabilityCategorySummary.tsx`, and one `react(refs)` in `ResearchWorkbenchView.tsx`. All are intentional and non-blocking. The Vite build retains the existing Plotly large-chunk warning; it is non-blocking and unchanged in nature.

### 8.4 Production-build browser evidence

| Spec | Result | Evidence |
|---|---|---|
| `e2e/phase3_scientific_scope.spec.ts` | **1/1 passed**, test 38.4 s, 1.3 m total | `docs/validation/phase3-assets/playwright-phase3-final.log`; fresh screenshots in §9 |

Command:

```powershell
$env:OCEANX_PYTHON='C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe'
npx playwright test e2e/phase3_scientific_scope.spec.ts
```

The spec runs against the production `frontend/dist` served by the real FastAPI app on `127.0.0.1:8019` with the disposable schema-v7 database. It verifies:

- exact canonical RSI `0.5959143907173985` and four-score mean `0.5995581764290283`, plus the derivation-distinction text;
- the five-class information legend, including the catalogue-versus-ingestion wording;
- `Canonical API metadata` capability source;
- reference-guide stepper label and Dashboard reference-grid badge;
- 5 standard / 8 configured / executed / completed representation counts;
- `depth_regime` `UNSUPPORTED`;
- all six stability category cards, the experiment-comparison RSI source, and the expanded Method A/B non-superiority statement;
- report reference/live note and non-canonical report RSI;
- Configure `PCG64`, `replace=False`, canonical capability badges, Method A/B purpose, and 8 configured defaults;
- no horizontal document overflow for 8 tabs at 320, 390, 1024, 1280, 1440, and 1920 px (48 tab-width checks);
- zero uncaught page errors.

### 8.5 Release database integrity during verification

| Check | Result |
|---|---|
| SHA-256 before Playwright | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| SHA-256 after Playwright | `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` |
| `quick_check` | `ok` |

The release DB was not opened by the E2E server; it used `scratch/e2e_pw.db` only.

---

## 9. Screenshot and log inventory

All screenshots below were re-captured from the production build on 2026-12-14 at 20:20 local time.

| Screenshot | Evidence |
|---|---|
| `dashboard-disclosure-1440x1000.png` | Canonical/four-score RSI, capability counts, degraded-dimension chips, depth `UNSUPPORTED`, governance badges. |
| `representations-counts-and-guide-1440x1000.png` | 5 standard / 8 configured / selected / executed / completed counts and capability guide. |
| `stability-six-categories-1440x1000.png` | All six category cards and experiment-comparison RSI source. |
| `interpretation-report-rsi-1440x1000.png` | `EXPERIMENT REPORT RSI` label and source distinction. |
| `reports-reference-live-1440x1000.png` | Report RSI label and reference/live export note. |
| `configure-method-sampling-1440x1000.png` | Method A/B clauses, PCG64, seed, `replace=False`, 5 vs 8 counts. |
| `scientific-scope-320x1000.png` … `scientific-scope-1920x1000.png` | Dashboard disclosure at 320, 390, 1024, 1280, 1440, 1920 px. |

| Log | Status |
|---|---|
| `phase3-focused-final.log` | **Current** — 28/28 focused tests. |
| `vitest-full-phase3-final.log` | **Current** — 17 files, 185/185 tests. |
| `phase3-static-gates-final.log` | **Current** — tsc, oxlint, build with exit codes. |
| `playwright-phase3-final.log` | **Current** — Phase 3 production-browser spec, 1/1 passed. |
| `vitest-full.log` | **Superseded** — earlier 148-test run; not evidence for this revision. |
| `playwright-phase3.log`, `playwright-responsive.log`, `playwright-full-synthetic-final.log` | **Superseded** — earlier-run artifacts; not evidence for this revision. |

---

## 10. Deviations and limitations

1. **P3-5 is partial.** The API returns tenant-scoped source datasets but no per-record provenance badge, tenant id, or as-of timestamp. The UI labels the catalogue `TENANT SOURCE CATALOGUE`, separates tenant-ingested datasets from the NOAA baseline, and states the scope in prose. It does not invent `REFERENCE PILOT`/`THIS TENANT` badges or as-of dates. The only truthful path to full P3-5 is an API/schema change outside this phase.
2. **Stepper embedding.** The stepper is a global horizontal header, not a page surface. It carries the reference-guide labels mandated by P3-3, while the full `ScientificScopeDisclosure` is rendered on all 11 page-level surfaces. Embedding the full card in the header would dominate every screen and break narrow-width layout.
3. **Release database.** Runtime verification uses `scratch/e2e_pw.db` (schema v7). The release database is also v7 and was byte-identical before and after verification. Phase 5 remains unauthorized and not started.
4. **Genuine fixtures.** No genuine populated second investigation, ARGO/RAMA/BOBOA ingestion, or real 5-year NOAA cache was available for this phase. Those cases remain `NOT VERIFIED`; no fixture is presented as empirical evidence.
5. **Full synthetic suite.** Only the dedicated Phase 3 spec was executed in this audit pass. The broader synthetic matrix was last run before the final Phase 3 edits and is **NOT VERIFIED** against this exact build; it belongs to the Phase 4 gate.
6. **Empty/loading disclosure coverage.** Component tests cover Stability empty/loading explicitly. Representations, Attribution, Interpretation, Provenance, and Reports empty/loading disclosures are verified by code inspection and typecheck/build, not by dedicated per-view component tests.
7. **Browser-level 403/retry and full Phase 4 matrix.** These are Phase 4 responsibilities and are not claimed here.

---

## 11. Verified versus not verified

| Requirement | Verification level | Result |
|---|---|---|
| Canonical and four-score RSI distinct and exact | Component + production browser | **VERIFIED** |
| Capability counts from canonical metadata, fallback and loading labelled | Component + production browser | **VERIFIED** |
| Compact disclosure names partial/unsupported/schema-only dimensions and inference limits | Component test | **VERIFIED** |
| Six categories render; absent counts `Not reported` | Component + production browser | **VERIFIED** |
| Six-category legend present on Dashboard and Stability | Component test + screenshots | **VERIFIED** |
| Legacy `WEAKENED`/`DISAPPEARED`/`DIFFERENTLY_EXPLAINED` excluded from six counts | Component test | **VERIFIED** |
| Failed/ineligible excluded from stability evidence | Component test + backend adapter code | **VERIFIED** (component only this pass) |
| Depth regime `UNSUPPORTED` and descriptive-only depth caption | Component test + shared disclosure | **VERIFIED** |
| Method B seven clauses and selected/failed clauses | Component test + code inspection of Stability view | **VERIFIED** (component; result-path rendering exists) |
| PCG64, seed 42, `replace=False`, non-independence | Component test + production browser | **VERIFIED** |
| Statistical defaults unchanged | Component test + constants inspection | **VERIFIED** |
| Derived 5 standard / 8 configured counts | Component test + production browser | **VERIFIED** |
| Reference/live separation in stepper and report | Component + production browser | **VERIFIED** |
| Shared disclosure across 11 page surfaces | Component tests + production browser (subset) | **VERIFIED**; all 11 mounts are code-present, screenshots cover Dashboard/Representations/Stability/Interpretation/Reports/Configure |
| Disclosure retained in empty/loading analysis states | Component tests (Stability) + code inspection (5 views) | **VERIFIED** (partial per-view test depth) |
| Dashboard RSI labelled persisted-investigation, not canonical | Component test | **VERIFIED** |
| Per-record multisource provenance badges and as-of metadata | API/schema absent | **NOT VERIFIED / PARTIAL** |
| Six viewports without horizontal overflow | Production browser | **VERIFIED** (8 tabs × 6 widths) |
| Genuine ARGO/RAMA/BOBOA or second investigation | Fixtures absent | **NOT VERIFIED** |
| Full synthetic matrix on this build | Not run in this pass | **NOT VERIFIED** (Phase 4 gate) |
| Full 13-step matrix, auth/403/retry, nested subdomain, Workbench isolation | Phase 4 | **PENDING PHASE 4** |
| Release database schema v7 | Read-only schema query | **VERIFIED** (rows 1–7; hash unchanged) |

---

## 12. Git status

| Item | Value |
|---|---|
| Branch | `reconcile/local-improvements` |
| HEAD | `26c756090eaae06cd4a15acec73342bba72f3d18` |
| Working tree | **71 entries**: 30 modified tracked files, 41 untracked files/directories |
| Staged changes | None (0) |
| Deleted files | None |
| Commits/pushes in this phase | None |
| Release DB | Schema v7; SHA-256 `DEE8…9461`, unchanged |

The separate `C:\Users\admin\Desktop\Mini-Project` worktree was not modified.

---

## 13. Confirmation: no migration, commit, or push

- No database migration was run against the release database in this phase.
- The release database remains schema v7 and byte-identical.
- No commit, push, merge, reset, clean, stash, rebase, or branch switch was performed.
- Phase 4 has not been started. Phase 5 (controlled-investigation enablement) remains unauthorized.
