# UI Workflow Phase 1 Delivery — Step-Authoritative Navigation

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

**Date:** 2026-12-13
**Branch:** `reconcile/local-improvements`
**HEAD:** `26c756090eaae06cd4a15acec73342bba72f3d18`
**Scope:** Phase 1 workflow navigation only. No scientific-disclosure or reference/live-separation work is included.
**Status:** Implementation and verification complete; all work remains uncommitted and unpushed.

---

## 1. Files changed

### New modules

| File | Purpose |
|---|---|
| `frontend/src/components/navigationState.ts` | Canonical step/tab derivation, strict URL parsing, precedence, serialization, and resolvers. |
| `frontend/src/components/WorkflowStepBanner.tsx` | Visible active-step identity for tabs that host more than one workflow step. |
| `frontend/src/test/navigationState.test.ts` | Pure mapping, parser, serializer, and precedence coverage. |
| `frontend/e2e/workflow_navigation.spec.ts` | Release-build E2E for the 13 steps, 24 transitions, URL/history/refresh, legacy links, workspace separation, and overflow. |

### Modified

| File | Change |
|---|---|
| `frontend/src/App.tsx` | One `NavigationState` union, atomic navigation commit, initial canonicalization, `popstate` recovery, workflow/workspace separation, preserved `exp`/`inv`, workspace resume control. |
| `frontend/src/components/DemonstrationStepper.tsx` | Single `currentStep` + `onNavigateStep(step)` contract; removed the parallel tab callback; returns `null` on workspace surfaces. |
| `frontend/src/components/Navigation.tsx` | Visible overflow controls, active-tab reveal on tab change and resize, wheel/trackpad and keyboard scrolling, `aria-current`, `WORKSPACE` label, no wrapping. |
| `frontend/src/views/DashboardView.tsx` | Shared steps 1/2 banner and active-section highlighting. |
| `frontend/src/views/RepresentationsView.tsx` | Shared steps 4/5/6 banner in data, empty, loading, and error states; active-section highlighting. |
| `frontend/src/views/AttributionView.tsx` | Shared steps 8/9 banner in data, empty, loading, and error states; active-section highlighting. |
| `frontend/src/views/MultisourceView.tsx` | Shared steps 10/11 banner and active-section highlighting. |
| `frontend/src/views/ResearchWorkbenchView.tsx` | Investigation-identity reset for `activeBaselineId`, `selectedAltIds`, `genSummary`, `inspectedRun`, `replayRes`, `exportNotice`, and `exportBusy`; draft form fields preserved. |
| `frontend/src/test/frontend.test.tsx` | App-level step, history, shared-banner, and workspace coverage. |
| `frontend/src/test/multisource.test.tsx` | Migrated stepper contract coverage. |
| `frontend/src/test/research_workbench_evaluation.test.tsx` | Investigation switch reset assertion. |
| `frontend/e2e/responsive_layout.spec.ts` | Narrow-viewport tab-strip, stepper, and no-wrap assertions at 320/390 px. |

### Evidence added

| File | Purpose |
|---|---|
| `docs/validation/phase1-matrix.json` | Machine-readable 13-step, 24-transition, history, refresh, legacy, invalid, shared-banner, workspace, and responsive results. |
| `docs/validation/phase1-assets/` | 11 Phase 1 screenshots (four viewports, full-page views, shared banner, workspace context, invalid recovery). |
| `docs/validation/UI_WORKFLOW_PHASE1_DELIVERY.md` | This report. |

### Preserved unchanged

- `docs/validation/UI_WORKFLOW_PHASE0_BASELINE.md`
- `docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md`
- `docs/validation/phase0-assets/` (all Phase 0 screenshots)
- All pre-existing uncommitted work in the release worktree.

---

## 2. Architecture

Navigation is now workflow-first: **`step` is the source of truth and the tab is derived**.

1. `DEMONSTRATION_STAGES` remains the only definition of the 13 scientific steps. No second hand-maintained step list exists.
2. At module initialization, `navigationState.ts` derives `STEP_TO_TAB` and `WORKFLOW_TAB_FIRST_STEP` from `DEMONSTRATION_STAGES` and fails fast if the definition does not contain exactly 13 unique steps or points at a non-workflow tab.
3. `NavigationState` is a discriminated union:
   - `{ kind: 'workflow', step, tab }` where `tab === STEP_TO_TAB[step]`;
   - `{ kind: 'workspace', step: null, tab }`.
   Both variants carry `experimentId` and `investigationId`.
4. `App.tsx` owns exactly one navigation object. Every explicit action resolves a complete next state and commits it once:
   - `pushState` for an explicit navigation action;
   - `replaceState` for canonicalizing an initial URL or recovering a malformed `popstate` URL.
5. `popstate` restores step, experiment, and investigation directly from the URL. It never routes through the stepper or the tab handlers, which prevents state-sync loops.
6. `DemonstrationStepper` is a pure consumer of `currentStep` and calls `onNavigateStep(step)`. It no longer has a second callback that can mutate the tab independently.
7. Workspace surfaces render a separate `WORKSPACE` context bar with a `Resume workflow` selector instead of the stepper. Workflow and workspace navigation remain distinct operations.
8. Shared-tab views render `WorkflowStepBanner`, which reuses canonical `DEMONSTRATION_STAGES` titles. It introduces no new scientific values.

---

## 3. Canonical step-to-tab mapping

| Step | Canonical tab | View identity | Stepper / banner |
|---:|---|---|---|
| 1 | `dashboard` | Project Framing & Research Question | Shared banner, step 1 |
| 2 | `dashboard` | Study Definition & Domain Horizon | Shared banner, step 2 |
| 3 | `dataset` | Physical Production NetCDF Archive | Singleton step |
| 4 | `representations` | Observational Finding Formulation | Shared banner, step 4 |
| 5 | `representations` | Controlled Alternative Representations | Shared banner, step 5 |
| 6 | `representations` | Re-estimation Matrix Across Representations | Shared banner, step 6 |
| 7 | `stability` | TOST Stability Analysis (Equivalence) | Singleton step |
| 8 | `attribution` | Representation Sensitivity Index (Option A) | Shared banner, step 8 |
| 9 | `attribution` | Multidimensional Variance Attribution | Shared banner, step 9 |
| 10 | `sources` | Empirical Multisource Integration | Shared banner, step 10 |
| 11 | `sources` | Descriptive Colocation Diagnostic | Shared banner, step 11 |
| 12 | `interpretation` | In-Depth Researcher Interpretation | Singleton step |
| 13 | `provenance` | Provenance Audit & Replay Verification | Singleton step |

Workflow tabs resolve to their canonical first step: dashboard 1, dataset 3, representations 4, stability 7, attribution 8, sources 10, interpretation 12, provenance 13.

---

## 4. Verification matrix

`docs/validation/phase1-matrix.json` records the executed matrix. Every row below is a passing runtime assertion against the production build.

| Dimension | Coverage | Result |
|---|---|---|
| Direct step URLs | `?step=1` through `?step=13` | 13/13 resolved to the canonical tab and exact step |
| Forward transitions | Next from step 1 to step 13 | 12/12, one history entry per click |
| Reverse transitions | Previous from step 13 to step 1 | 12/12, one history entry per click |
| Browser back | 13 → 1 | 12/12 restored the exact step and tab |
| Browser forward | 1 → 13 | 12/12 restored the exact step and tab |
| Refresh | Step 9 with `exp` and `inv` | Exact step, tab, experiment, and investigation restored |
| Shared-step identity | Steps 1, 2, 4, 5, 6, 8, 9, 10, 11 | 9/9 banners reported the active step |
| Legacy workflow link | `?tab=representations` | Upgraded in place to `?tab=representations&step=4` |
| Legacy workspace link | `?tab=reports` | `?tab=reports`, no step, workspace context visible |
| Invalid step + invalid tab | `?step=99&tab=bogus` | Dashboard step 1, canonical URL, `replaceState` |
| Valid step over conflicting tab | `step=5&tab=provenance` | Representations step 5; stale tab discarded |
| Workspace navigation | Reports from step 10 | No step, no stepper, `exp`/`inv` preserved |
| Resume workflow | Workspace selector to step 9 | Attribution step 9, workspace bar removed, IDs preserved |
| Workflow tab clicks | All 8 workflow tabs | 8/8 opened their canonical first step |
| Tab inventory | 14 tabs | Order unchanged; all 14 present at every width |
| Responsive widths | 1024, 1280, 1440, 1920 | No document overflow, no tab wrapping, active tab revealed |
| Narrow widths | 320, 390 | No document overflow, controls visible, stepper fits viewport |

The transition traces include the actual canonical URLs, for example `?tab=representations&step=4` and `?tab=attribution&step=9`, and confirm that `exp`/`inv` survive every workflow and workspace action.

---

## 5. URL and history contract

Canonical URL:

```text
?tab=<tab>&step=<1..13>&exp=<id>&inv=<id>
```

Resolution precedence:

| Input | Resolved state | URL action |
|---|---|---|
| Valid `step` (integer 1–13), regardless of `tab` | Workflow `{ step, tab: STEP_TO_TAB[step] }` | `replace` only when the tab is missing, invalid, or conflicting |
| Invalid step, valid workflow `tab` | Workflow with the tab's canonical first step | `replace` to rewrite the invalid step |
| Invalid step, valid workspace `tab` | Workspace `{ step: null, tab }` | `replace` to remove the invalid step |
| No step, valid workflow `tab` | Workflow with the tab's canonical first step | `replace` to add `step` |
| No step, valid workspace `tab` | Workspace `{ step: null, tab }` | None |
| Invalid step and invalid/missing `tab` | Dashboard step 1 | `replace` to `?tab=dashboard&step=1` |

Guarantees:

- Valid `exp` and `inv` values are preserved through step changes, tab changes, recovery, refresh, and history traversal.
- Stepper actions and workflow tab clicks update the URL exactly once and create exactly one history entry.
- Initial canonicalization and invalid recovery use `replaceState`, so refresh and sharing are deterministic without adding a back-button stop.
- `popstate` normalizes malformed URLs with `replaceState` and never re-pushes, preventing recovery loops.
- Workspace URLs never carry a stale `step` parameter.

Evidence: `e2e/workflow_navigation.spec.ts`, `src/test/navigationState.test.ts`, `src/test/frontend.test.tsx`, and the history sections of `phase1-matrix.json`.

---

## 6. Shared-tab identity

Tabs that host multiple steps now identify the active step visibly and canonically:

- **Dashboard:** steps 1 and 2, with the active section outlined.
- **Representations:** steps 4, 5, and 6, with the baseline, alternatives, or re-estimation section outlined.
- **Attribution:** steps 8 and 9, with the RSI or variance section outlined.
- **Multisource:** steps 10 and 11, with the integration or colocation section outlined.

`WorkflowStepBanner` displays `WORKFLOW STEP n OF 13`, the canonical category, the canonical title, and step buttons for the peers that share the tab. `data-active-step` exposes the active step for verification.

The banner is rendered in data, empty, loading, and error states for Representations and Attribution. This was a real gap found during E2E: before the fix, a direct `?step=4` load with no experiment selected showed the stepper but no banner. Singleton steps render no banner by design.

Canonical content is reused; no scientific values or labels were added by the banner.

Screenshot: [`phase1-assets/shared-step-banner-representations-1280x800.png`](phase1-assets/shared-step-banner-representations-1280x800.png)

---

## 7. Workspace tabs

The 14-tab order is unchanged. Workspace tabs (`experiments`, `configure`, `monitor`, `reports`, `workbench`, `evaluation`) now behave as operational surfaces:

1. Clicking a workspace tab clears `step` from the URL.
2. The stepper and `STEP n OF 13` are not rendered.
3. A `WORKSPACE` context bar names the active surface and states that no workflow progress is claimed.
4. A `Resume workflow` selector provides access to all 13 steps without leaving the workspace surface ambiguously.
5. `exp` and `inv` are preserved across entry into and exit from workspace tabs.
6. Workflow tabs retain their canonical first-step behavior.

The Workspace view itself is not duplicated or wrapped in workflow chrome. Existing investigation and experiment infrastructure remains in place.

Screenshot: [`phase1-assets/workspace-context-reports-1280x800.png`](phase1-assets/workspace-context-reports-1280x800.png)

---

## 8. Responsive layout and screenshots

Document and tab-strip measurements from `phase1-matrix.json`:

| Width | Document scroll width | Nav client / scroll width | Tab top spread | Active tab fully visible | Controls | Result |
|---:|---:|---:|---:|---|---|---|
| 1024 | 1024 | 828 / 1603 | 0 px | Yes | Left + right | PASS |
| 1280 | 1280 | 1084 / 1603 | 0 px | Yes | Left + right | PASS |
| 1440 | 1440 | 1084 / 1603 | 0 px | Yes | Left + right | PASS |
| 1920 | 1920 | 1084 / 1603 | 0 px | Yes | Left + right | PASS |
| 320 | 320 | overflow | 0 px | asserted | Left + right | PASS |
| 390 | 390 | overflow | 0 px | asserted | Left + right | PASS |

The 1920 px viewport still overflows the tab strip because the application container is capped at `max-w-7xl` (1280 px); this is intentional. The controls remain visible and usable rather than clipping or wrapping tabs.

Overflow behavior:

- Controls render only when `scrollWidth - clientWidth > 1`.
- Left/right controls are disabled at the corresponding scroll boundary.
- The active tab is revealed on step/tab change and on viewport resize.
- Vertical wheel/trackpad movement over the strip scrolls it horizontally.
- `ArrowLeft`, `ArrowRight`, `Home`, and `End` scroll the focused strip.
- Labels use `whitespace-nowrap`; no tab wraps to a second line.
- The strip never creates document-level horizontal overflow.

Viewport screenshots:

- [1024×768](phase1-assets/viewport-1024x768.png) · [full page](phase1-assets/fullpage-1024x768.png)
- [1280×800](phase1-assets/viewport-1280x800.png) · [full page](phase1-assets/fullpage-1280x800.png)
- [1440×900](phase1-assets/viewport-1440x900.png) · [full page](phase1-assets/fullpage-1440x900.png)
- [1920×1080](phase1-assets/viewport-1920x1080.png) · [full page](phase1-assets/fullpage-1920x1080.png)

Additional evidence:

- [Shared-step banner at 1280](phase1-assets/shared-step-banner-representations-1280x800.png)
- [Workspace context at 1280](phase1-assets/workspace-context-reports-1280x800.png)
- [Invalid URL recovery at 1280](phase1-assets/invalid-url-recovery-1280x800.png)

---

## 9. Test results

All commands were executed in `C:\Users\admin\Desktop\Mini-Project-reconciliation\frontend`.

| Gate | Command | Result |
|---|---|---|
| TypeScript | `npm run typecheck` | PASS (exit 0) |
| Lint | `npm run lint` | PASS (exit 0, `oxlint`) |
| Unit / integration | `npm test` | **12 files, 118 tests passed** (121.98 s) |
| Production build | `npm run build` | PASS; served bundle `dist/assets/index-DFrqVHZu.js` |
| Playwright E2E | `npx playwright test` | **16 tests passed** (4.8 min) |
| Evidence capture | matrix + screenshots | 13 direct steps, 12 forward, 12 reverse, 12 back, 12 forward-history, 9 shared banners, 4 responsive sizes |

E2E runtime context:

- Python: `C:\Users\admin\AppData\Local\Temp\opencode\oceanx-py312\Scripts\python.exe` via `OCEANX_PYTHON`.
- Server: `uvicorn oceanx.api.main:app` on `127.0.0.1:8019`.
- Frontend: production `frontend/dist`, mounted by the API.
- Database: disposable synthetic `scratch/e2e_pw.db`, **schema v7**.
- The 16 passing tests include the pre-existing `oceanx.spec.ts`, multisource, prompt4 workflow, workbench/evaluation, responsive layout, and the new workflow-navigation suite.

Timing note: during one interval when the host reported roughly 71% CPU load, three pre-existing 5-second-timeout integration tests timed out without assertion failures. The same tree passed `npm test -- --testTimeout=30000` (118/118), then passed the default `npm test` (118/118) once load dropped. No assertion, timeout, or test was weakened or removed.

---

## 10. Limitations and deferred work

1. **Release database schema mismatch.** `data/oceanx_experiments.db` is schema v3, while current release code requires v7. No migration was run and no release-DB write occurred. Runtime verification used a fresh disposable schema-v7 database.
2. **Real-fixture E2E not executed.** The `real-fixtures` project (including `phase4c_p1.spec.ts`) requires the production research DB at v7 and real NOAA/multisource fixtures. It was reviewed for compatibility but could not run without the separate migration prerequisite.
3. **Workbench investigation switching.** The reset boundary is covered by component tests that rerender with a different `investigationId` and assert all scoped artifacts clear while draft fields remain. A full E2E switch requires a populated second investigation fixture.
4. **Audit Finding 14** (nested spatial subdomain behavior) remains outside Phase 1.
5. **Tab overflow at 1920 px** is a consequence of the `max-w-7xl` container, not a layout defect. The visible controls are the intended Phase 1 remedy.
6. **Uvicorn shutdown noise.** Headless page teardown produced benign `ConnectionResetError` log lines during E2E server shutdown; no test failed because of them.
7. Phase 1 stops here. Scientific disclosure and reference/live separation were not started.

---

## 11. Git state

- **Branch:** `reconcile/local-improvements`
- **HEAD:** `26c756090eaae06cd4a15acec73342bba72f3d18`
- **Commits/pushes:** none
- **Worktree:** all Phase 0/1 documents, screenshots, source changes, and tests remain uncommitted/untracked.

Modified tracked files:

```text
frontend/e2e/responsive_layout.spec.ts
frontend/src/App.tsx
frontend/src/components/DemonstrationStepper.tsx
frontend/src/components/Navigation.tsx
frontend/src/test/frontend.test.tsx
frontend/src/test/multisource.test.tsx
frontend/src/test/research_workbench_evaluation.test.tsx
frontend/src/views/AttributionView.tsx
frontend/src/views/DashboardView.tsx
frontend/src/views/MultisourceView.tsx
frontend/src/views/RepresentationsView.tsx
frontend/src/views/ResearchWorkbenchView.tsx
```

New untracked files:

```text
frontend/src/components/navigationState.ts
frontend/src/components/WorkflowStepBanner.tsx
frontend/src/test/navigationState.test.ts
frontend/e2e/workflow_navigation.spec.ts
docs/validation/UI_WORKFLOW_PHASE0_BASELINE.md
docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md
docs/validation/UI_WORKFLOW_PHASE1_DELIVERY.md
docs/validation/phase1-matrix.json
docs/validation/phase0-assets/
docs/validation/phase1-assets/
```

Database state:

| Database | Schema | SHA-256 |
|---|---|---|
| Release `data/oceanx_experiments.db` | v3 (unchanged) | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |
| Disposable `scratch/e2e_pw.db` | v7 (fresh) | `FA9719A9B5A7CA17BF51A73109432DDEF85AC0AF8F12E47D284D5FF20C30A508` |

---

## 12. Confirmation: no database migration or scientific changes

- No file under `oceanx/`, `tests/`, `data/`, `scripts/`, or any migration directory was modified. `git diff --name-only` contains only frontend source, frontend tests, and documentation/evidence.
- No schema migration was executed. The release database remains schema v3 at the hash recorded above; its mtime and contents were not changed.
- No experiment, investigation, representation, report, replay, or scientific artifact was created, modified, or deleted in the release database.
- The disposable synthetic database exists only under `scratch/` and is not a scientific evidence source.
- Governance values are unchanged:
  - `INCONCLUSIVE`
  - `CALIBRATION_NOT_ACCEPTED`
  - `SCIENTIFICALLY_VALIDATED = 0`
  - canonical RSI `0.5959143907173985`
  - four-score mean `0.5995581764290283`
- No experiment or investigation record was fabricated for screenshots or tests.
- Phase 1 introduces no new scientific claim, threshold, or calibration outcome.

**Phase 1 is complete. No commit or push was performed.**
