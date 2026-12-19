# OceanX — UI/Workflow Phase 0 Runtime Baseline and Atomic Navigation Design

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

| Field | Value |
|---|---|
| Phase | **Phase 0 — Freeze and baseline** (read-only) |
| Release worktree | `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Branch | `reconcile/local-improvements` |
| Release commit | `26c756090eaae06cd4a15acec73342bba72f3d18` |
| Main worktree | `C:\Users\admin\Desktop\Mini-Project` |
| Main commit | `3f73ead8ccd8bd73e3efbc02b17246c3b6cd6f84` |
| Baseline date | 2026-12-13 |
| Runtime | Release backend + release SPA on `http://127.0.0.1:8010` |
| Database used for runtime | Disposable schema-v7 DB in the OS temp directory; release DB untouched |
| Change mode | No application source, test, configuration, migration, database, or scientific-artifact changes. No commits, pushes, merges, resets, cleans, stashes, or branch switches. |
| Implementation status | **Not started.** This document records the baseline and the approved design; it does not claim any navigation defect is fixed. |

> **Evidence rule.** A finding is `VERIFIED_BY_RUNTIME` only when it was observed in the release build at commit `26c7560`. Findings proved from the release tree are `VERIFIED_IN_CODE`. Claims that could not be exercised are explicitly marked `NOT_VERIFIED` or `LIMITED`; they are not converted into passes.

---

## 1. Purpose, scope, and frozen governance values

### 1.1 Purpose

Phase 0 establishes an evidence-backed baseline for the UI/workflow stabilization work:

1. Confirm the release commit and the exact build being served.
2. Capture navigation, URL, history, refresh, and responsive-layout behavior at four required viewports.
3. Separate defects that are confirmed at runtime from findings that remain unverified.
4. Specify an implementation-ready, atomic navigation design for Phase 1.
5. Freeze the scientific governance values that must not change during UI work.

### 1.2 In scope

- The 13-step demonstration workflow and the 14 workspace tabs.
- Forward, reverse, and direct-dropdown step transitions.
- Direct step URLs, tab-plus-step URLs, tab-only URLs, and invalid URL inputs.
- Refresh on canonical and non-canonical steps.
- Back/Forward within one tab and across tabs.
- `exp` and `inv` preservation.
- Stepper, native step dropdown, and workspace tab strip at `1024×768`, `1280×800`, `1440×900`, and `1920×1080`.
- Workbench investigation switching, as far as the available data permits.

### 1.3 Out of scope

- Any source or test change.
- Any database migration or write to the release database.
- Any scientific re-analysis, recalculation, or result import.
- Workbench controlled-investigation enablement (separate approval and Phase 5).
- Re-adjudication of audit findings unrelated to navigation and layout.

### 1.4 Frozen governance values

These values are copied from `docs/SCIENTIFIC_VALIDATION.md` and are frozen for the duration of the UI work. This document does not recompute or reinterpret them.

| Governance item | Frozen value | Evidence |
|---|---|---|
| Overall classification | **`INCONCLUSIVE`** | `docs/SCIENTIFIC_VALIDATION.md:17`, `:45` |
| Seasonal calibration gate | **`CALIBRATION_NOT_ACCEPTED`** | `docs/SCIENTIFIC_VALIDATION.md:18`, `:46` |
| Fully validated scientific claims | **`SCIENTIFICALLY_VALIDATED = 0`** | `docs/SCIENTIFIC_VALIDATION.md:19`, `:47` |
| Canonical RSI (Option A) | **`0.5959143907173985`** | `docs/SCIENTIFIC_VALIDATION.md:44`, `:62–63` |
| Arithmetic mean of the four committed scores | **`0.5995581764290283`** | `docs/SCIENTIFIC_VALIDATION.md:62`, `:156` |
| Difference between mean and canonical RSI | `0.0036437857116298` | `docs/SCIENTIFIC_VALIDATION.md:63` |

**Governance rule.** UI stabilization must not silently choose between the canonical RSI and the four-score mean, must not present reference-guide values as live investigation data, and must not upgrade any scientific status.

### 1.5 Evidence labels used in this document

| Label | Meaning |
|---|---|
| `VERIFIED_BY_RUNTIME` | Observed in the release build served from the release `frontend/dist` at `26c7560`. |
| `VERIFIED_IN_CODE` | Proved by reading the release tree at `26c7560`. |
| `REPORTED_NOT_REPRODUCED` | Present in the accepted audit but not independently re-executed in Phase 0. |
| `NOT_VERIFIED` | Could not be exercised because of a data, authentication, or environment blocker. |
| `LIMITED` | Exercised, but the conclusion is constrained by the empty disposable database. |
| `INFERRED` | A design consequence, not a runtime observation. |

---

## 2. Repository, build, and runtime identity

### 2.1 Worktrees

| Worktree | Branch | HEAD | Status at baseline |
|---|---|---|---|
| Release: `C:\Users\admin\Desktop\Mini-Project-reconciliation` | `reconcile/local-improvements` | `26c756090eaae06cd4a15acec73342bba72f3d18` | Untracked `docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md` was preserved. A capture-only `.playwright-cli/` directory was generated during Phase 0 and is not part of the deliverable. |
| Main: `C:\Users\admin\Desktop\Mini-Project` | `main` | `3f73ead8ccd8bd73e3efbc02b17246c3b6cd6f84` | One pre-existing untracked file was left untouched. No main source, dist, database, or configuration file was changed. |

No branch switch, merge, rebase, reset, clean, stash, commit, or push was performed.

### 2.2 Served build identity

The release server mounted `C:\Users\admin\Desktop\Mini-Project-reconciliation\frontend\dist` (confirmed in the server log).

| Artifact | SHA-256 / identity | Result |
|---|---|---|
| Served bundle `/assets/index-CZtO_Hzl.js` | `A91D065CF97586E103AEA3B96C3E109E9A1F94DF91899E9AF39040496A03524A` | Identical to the release bundle on disk. |
| Release `frontend/dist/assets/index-CZtO_Hzl.js` | `A91D065CF97586E103AEA3B96C3E109E9A1F94DF91899E9AF39040496A03524A` | Match. |
| Release `frontend/dist/index.html` | `56C0D5CD19C14A4B75CC3F0ADABE237A962B56FD0E517BECF6318F80476CC432` | SPA entry references `index-CZtO_Hzl.js`. |
| Main `frontend/dist/index.html` | References `assets/index-I4d1jcZI.js` | Different bundle; main runtime did not contaminate the release capture. |

**Conclusion.** The screenshots and measurements in this document were produced by the release SPA bundle, not by `main`.

### 2.3 Server process

| Field | Value |
|---|---|
| URL | `http://127.0.0.1:8010` |
| PID | `44776` |
| Health | `{"status":"healthy","version":"0.5.0","scientific_engine":"OceanX V2 Stability Engine"}` |
| Working directory | Release worktree |
| Application module | `oceanx.api.main:app` from the release worktree |
| Static frontend | `C:\Users\admin\Desktop\Mini-Project-reconciliation\frontend\dist` |
| Migration policy | `manual` |
| Runtime environment | `OCEANX_DEV_MODE=1` with the known local development credential registry; no production secret or token was used. |
| Database path | Disposable `oceanx_phase0_fresh.db` in the temp evidence directory. |
| Artifact directory | Disposable temp directory, not the release `data/artifacts` directory. |
| Release DB opened for the runtime | **No.** A disposable schema-v7 database was used instead. |

**Interpreter caveat.** The release worktree does not carry its own virtual environment. The server was started with `C:\Users\admin\Desktop\Mini-Project\.venv\Scripts\python.exe`, but with the release worktree as the working directory. The imported application code resolved from the release worktree, and the served bundle matches the release bundle. This is a runtime-hygiene caveat, not evidence that `main` code was served.

The pre-existing main server on `127.0.0.1:8000` (PID `36312`) was left running and untouched. It does not belong to the release worktree and was never stopped or replaced.

### 2.4 Capture isolation

- A dedicated headless browser session (`oceanx-phase0`) was used.
- Exact viewport sizes were set with Playwright `page.setViewportSize`, not by resizing an OS window.
- No developer-console state mutation, no `history.pushState`/`replaceState` injection, and no React-state injection was used to produce transitions. History was only observed with browser Back/Forward.
- URL loads used ordinary browser navigation. Native `<select>` options were chosen through the rendered control.

---

## 3. Database conditions and startup path

### 3.1 Release database schema gap

The release database `data/oceanx_experiments.db` is a schema-v3 database:

| Property | Value |
|---|---|
| Size | `21,262,336` bytes |
| `PRAGMA user_version` | `0` (schema version is tracked in the `schema_version` table) |
| `schema_version` rows | `1`, `2`, `3` |
| Tables | `10` |
| `experiments` rows | `286` |
| `comparisons` rows | `1,128` |
| `lifecycle_events` rows | `1,421` |
| `provenance_records` rows | `282` |
| `representations` rows | `1,410` |
| `result_artifacts` rows | `2,517` |
| `validation_diagnostics` rows | `3,083` |
| `replay_verifications` rows | `0` |
| SHA-256 | `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` |

The release code requires schema version `7`. With `OCEANX_DB_MIGRATION_POLICY=manual`, startup fails before serving:

```
SchemaMigrationRequiredError
  raised by OrchestrationService()
  called from oceanx.api.routes.experiments.get_orchestration_service()
  during the FastAPI lifespan startup
```

The failure is the documented production-safe behavior: application startup must not silently rewrite a database. **No migration was run.** This is a release-engineering/deployment issue and remains a separate prerequisite; it is not a UI navigation defect and must not be bundled with the UI fix.

**Original database integrity.** The release database SHA-256 was `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D` before capture and the same value after capture. Only read-only inventory queries were issued. An earlier disposable byte-copy was used solely to reproduce the startup failure; that copy is in the temp evidence directory and is not the runtime baseline. The release database was never migrated, replaced, or written.

### 3.2 Disposable schema-v7 runtime

Per the approved Option 1 decision, a new database was created by starting the release backend with a path that did not exist. This uses the documented fresh-database initialization path; it is **not** a migration of an existing database.

| Property | Value |
|---|---|
| Path | `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\oceanx_phase0_fresh.db` |
| Size | `221,184` bytes |
| SHA-256 | `7C7C91726DF8EB9DD99E28CCF97F88DEA424A6A9D69D4CC109C93BBEED5E8853` |
| `schema_version` rows | `1–7` |
| Tables | `16` |
| Rows in every domain table | `0` |

The 16 tables include the controlled-investigation tables absent from the release database: `controlled_investigations`, `controlled_investigation_runs`, `evidence_configurations`, `evidence_validation_history`, `experiment_evidence_links`, and `transformation_records`.

**No experiment results, investigations, runs, representations, provenance records, or replays were fabricated or imported.** The runtime was empty by construction.

### 3.3 Data-dependent limitations

The following checks are `LIMITED` by the empty disposable database:

- Experiment-specific dashboard, Dataset Explorer, Representations, Stability, Attribution, Interpretation, Provenance, Reports, and Evaluation content.
- Workbench investigation selection and switching.
- Authenticated and populated 404/recovery behavior.
- Any claim about scientific values rendered from live data.

Navigation, URL, history, and layout measurements do not depend on populated scientific data and remain valid for the release bundle.

### 3.4 Runtime server log evidence

The successful startup log records:

```
OCEANX_DEV_MODE is enabled without OCEANX_API_KEYS; registering known local development credentials.
Mounted static frontend from C:\Users\admin\Desktop\Mini-Project-reconciliation\frontend\dist
Started server process [44776]
Database integrity verified: ok (foreign_key_violations=0)
Application startup complete.
Uvicorn running on http://127.0.0.1:8010
```

Raw logs are retained in the temp evidence directory:
`C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\release.err.log` and `manual.err.log`.

---

## 4. Browser, viewports, and capture method

### 4.1 Browser identity

| Field | Value |
|---|---|
| Engine | Headless Chrome |
| Browser version | `158.0.8127.109` |
| User agent | `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/158.0.0.0 Safari/537.36` |
| Device pixel ratio | `1` |
| Visual viewport zoom | `1` |
| Automation | Playwright CLI `0.1.22` |
| OS | Windows |

An initial probe through the Chrome DevTools MCP session reported DPR `1.25` at a `1024×768` window, because the outer window and OS scaling differed from the CSS viewport. That session was not used for the baseline. All reported measurements below come from the Playwright session with exact CSS viewports and DPR `1`.

### 4.2 Required viewports

| Nominal viewport | Measured `innerWidth × innerHeight` | DPR | Zoom |
|---|---:|---:|---:|
| `1024×768` | `1024×768` | 1 | 1 |
| `1280×800` | `1280×800` | 1 | 1 |
| `1440×900` | `1440×900` | 1 | 1 |
| `1920×1080` | `1920×1080` | 1 | 1 |

### 4.3 Measurement method

- Layout boxes: `getBoundingClientRect()` rounded to whole CSS pixels.
- Overflow: `clientWidth`, `scrollWidth`, `scrollLeft`, and `documentElement.scrollWidth` versus `clientWidth`.
- Stepper text: the progress pill's rendered text, the stage `<h3>`, and the selected `<option>`.
- Tab state: the button whose class contains the active `border-blue-500` state, plus its visible label.
- History: `window.history.length`, URL before/after, and `page.goBack()` / `page.goForward()` outcomes.
- Native dropdown: opened with a real click, screenshotted while open, then closed with `Escape`.

### 4.4 Method limitations

- The native `<select>` popup is rendered by the browser/OS. The screenshot proves what this browser did at DPR 1; it does not prove placement at other OS scaling factors or in Firefox/Safari.
- `history.length` reached `50`, the Chromium cap, so later length deltas are not a reliable entry-count metric. URL changes and Back/Forward restoration are the authoritative history evidence.
- The disposable database was empty, so all API-backed content checks are limited (see §3.3).

---

## 5. Screenshot evidence index

Curated screenshots are stored in [`docs/validation/phase0-assets/`](phase0-assets/). The complete raw set, including every failure capture, remains in `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\artifacts\`.

### 5.1 Viewport and full-page captures

| Screenshot | Viewport | What it shows |
|---|---|---|
| [`viewport-1024x768.png`](phase0-assets/viewport-1024x768.png) | `1024×768` | Initial dashboard, step 1; stepper compressed, Reference Guide hidden; tab strip cut after Representations. |
| [`viewport-1280x800.png`](phase0-assets/viewport-1280x800.png) | `1280×800` | Initial dashboard, step 1; Reference Guide visible; stepper title wraps to two lines. |
| [`viewport-1440x900.png`](phase0-assets/viewport-1440x900.png) | `1440×900` | Same stepper wrapping; tab strip still hides Reports, Workbench, Evaluation. |
| [`viewport-1920x1080.png`](phase0-assets/viewport-1920x1080.png) | `1920×1080` | Container caps at `max-w-7xl`; tab strip still overflows despite the wide viewport. |
| [`fullpage-1024x768.png`](phase0-assets/fullpage-1024x768.png) | `1024×768` | Full-page dashboard at step 1. |
| [`fullpage-1280x800.png`](phase0-assets/fullpage-1280x800.png) | `1280×800` | Full-page dashboard at step 1. |
| [`fullpage-1440x900.png`](phase0-assets/fullpage-1440x900.png) | `1440×900` | Full-page dashboard at step 1. |
| [`fullpage-1920x1080.png`](phase0-assets/fullpage-1920x1080.png) | `1920×1080` | Full-page dashboard at step 1. |

### 5.2 Native dropdown captures

| Screenshot | Viewport | What it shows |
|---|---|---|
| [`dropdown-open-1024x768.png`](phase0-assets/dropdown-open-1024x768.png) | `1024×768` | Native select open; all 13 options visible; no application clipping. |
| [`dropdown-open-1280x800.png`](phase0-assets/dropdown-open-1280x800.png) | `1280×800` | Same; popup extends beyond the stepper but is not clipped. |
| [`dropdown-open-1440x900.png`](phase0-assets/dropdown-open-1440x900.png) | `1440×900` | Same. |
| [`dropdown-open-1920x1080.png`](phase0-assets/dropdown-open-1920x1080.png) | `1920×1080` | Same. |

### 5.3 Non-step workspace captures at `1280×800`

All six non-step tabs display a misleading workflow progress badge even though they are not part of the 13-step sequence.

| Screenshot | Tab | Misleading badge |
|---|---|---|
| [`tab-experiments-1280x800.png`](phase0-assets/tab-experiments-1280x800.png) | Experiments | `STEP 2 OF 13` |
| [`tab-configure-1280x800.png`](phase0-assets/tab-configure-1280x800.png) | Configure Experiment | `STEP 2 OF 13` |
| [`tab-monitor-1280x800.png`](phase0-assets/tab-monitor-1280x800.png) | Execution Monitor | `STEP 2 OF 13` |
| [`tab-reports-1280x800.png`](phase0-assets/tab-reports-1280x800.png) | Reports | `STEP 12 OF 13` |
| [`tab-workbench-1280x800.png`](phase0-assets/tab-workbench-1280x800.png) | Research Workbench | `STEP 13 OF 13` |
| [`tab-evaluation-1280x800.png`](phase0-assets/tab-evaluation-1280x800.png) | Evaluation | `STEP 13 OF 13` |

### 5.4 Failure evidence

| Screenshot | What it shows |
|---|---|
| [`fail-forward-1-2.png`](phase0-assets/fail-forward-1-2.png) | Next from step 1 remains step 1; requested step 2 is lost. |
| [`fail-forward-10-11.png`](phase0-assets/fail-forward-10-11.png) | Next from step 10 remains step 10; requested step 11 is lost. |
| [`fail-reverse-12-11.png`](phase0-assets/fail-reverse-12-11.png) | Previous from step 12 lands on step 10, skipping the requested step 11. |
| [`url-invalid-step-1280x800.png`](phase0-assets/url-invalid-step-1280x800.png) | `?step=999` loads dashboard step 1 while the invalid parameter remains in the URL. |

---

## 6. Transition matrices

### 6.1 Reachability summary

| Measure | Result |
|---|---|
| Reachable workflow steps | **`1, 3, 4, 7, 8, 10, 12, 13`** |
| Unreachable workflow steps | **`2, 5, 6, 9, 11`** |
| Dropdown targets passing | `8 / 13` |
| Forward transitions passing | `3 / 12`; `4` failed, `5` could not be started |
| Reverse transitions passing | `3 / 12`; `4` failed, `5` could not be started |
| Combined 37 transition attempts | `14 PASS`, `13 FAIL`, `10 BLOCKED` |

A transition is `PASS` only when the actual step, active tab, stepper title, progress text, selected dropdown value, and URL `tab` all agree with the requested step. A transition is `BLOCKED` when the start step could not be activated without a developer-console state workaround; those starts were not clicked because the Next/Previous button would have requested a different target.

**Content evidence.** For every executed row, the automation recorded the rendered main heading and a short main-text excerpt in `matrix-parsed.json`, and captured a screenshot for every failure. Content is reported as observed evidence, not used as a synchronous pass gate: the tab views load data asynchronously, so a heading that appears after a delay must not convert a navigation failure into a pass. No transition was upgraded to `PASS` on the basis of content alone.

### 6.2 Direct dropdown matrix (13 targets)

Each target was selected once from the native dropdown. Start tabs were chosen to make the target reachable from the current tab where possible.

| # | Start step | Requested step | Actual step | Progress shown | Active tab | URL after | Verdict |
|---:|---:|---:|---:|---|---|---|---|
| 1 | 13 | 1 | 1 | `STEP 1 OF 13` | Overview | `?tab=dashboard` | **PASS** |
| 2 | 1 | 2 | 1 | `STEP 1 OF 13` | Overview | `?tab=dashboard` | **FAIL** — same tab, step overwritten to 1 |
| 3 | 1 | 3 | 3 | `STEP 3 OF 13` | Dataset Explorer | `?tab=dataset` | **PASS** |
| 4 | 1 | 4 | 4 | `STEP 4 OF 13` | Representations | `?tab=representations` | **PASS** |
| 5 | 4 | 5 | 4 | `STEP 4 OF 13` | Representations | `?tab=representations` | **FAIL** — same tab, step overwritten to 4 |
| 6 | 4 | 6 | 4 | `STEP 4 OF 13` | Representations | `?tab=representations` | **FAIL** — same tab, step overwritten to 4 |
| 7 | 4 | 7 | 7 | `STEP 7 OF 13` | Stability Analysis | `?tab=stability` | **PASS** |
| 8 | 7 | 8 | 8 | `STEP 8 OF 13` | Attribution | `?tab=attribution` | **PASS** |
| 9 | 8 | 9 | 8 | `STEP 8 OF 13` | Attribution | `?tab=attribution` | **FAIL** — same tab, step overwritten to 8 |
| 10 | 8 | 10 | 10 | `STEP 10 OF 13` | Multisource | `?tab=sources` | **PASS** |
| 11 | 10 | 11 | 10 | `STEP 10 OF 13` | Multisource | `?tab=sources` | **FAIL** — same tab, step overwritten to 10 |
| 12 | 10 | 12 | 12 | `STEP 12 OF 13` | Interpretation | `?tab=interpretation` | **PASS** |
| 13 | 12 | 13 | 13 | `STEP 13 OF 13` | Provenance | `?tab=provenance` | **PASS** |

**Pattern.** Every failure is a step whose canonical tab is already active and whose `TAB_TO_STAGE[tab]` is a different step. Targets that change tab succeed only when the target equals the new tab's canonical stage.

### 6.3 Forward matrix (Next button, 12 transitions)

| Transition | Start reachable? | Requested | Actual | Progress shown | Active tab | URL after | Verdict |
|---|---:|---:|---:|---|---|---|---|
| `1 → 2` | yes | 2 | 1 | `STEP 1 OF 13` | Overview | `?tab=dashboard` | **FAIL** |
| `2 → 3` | no | 3 | — | — | — | not reached | **BLOCKED** — step 2 cannot be activated |
| `3 → 4` | yes | 4 | 4 | `STEP 4 OF 13` | Representations | `?tab=representations` | **PASS** |
| `4 → 5` | yes | 5 | 4 | `STEP 4 OF 13` | Representations | `?tab=representations` | **FAIL** |
| `5 → 6` | no | 6 | — | — | — | not reached | **BLOCKED** — step 5 cannot be activated |
| `6 → 7` | no | 7 | — | — | — | not reached | **BLOCKED** — step 6 cannot be activated |
| `7 → 8` | yes | 8 | 8 | `STEP 8 OF 13` | Attribution | `?tab=attribution` | **PASS** |
| `8 → 9` | yes | 9 | 8 | `STEP 8 OF 13` | Attribution | `?tab=attribution` | **FAIL** |
| `9 → 10` | no | 10 | — | — | — | not reached | **BLOCKED** — step 9 cannot be activated |
| `10 → 11` | yes | 11 | 10 | `STEP 10 OF 13` | Multisource | `?tab=sources` | **FAIL** |
| `11 → 12` | no | 12 | — | — | — | not reached | **BLOCKED** — step 11 cannot be activated |
| `12 → 13` | yes | 13 | 13 | `STEP 13 OF 13` | Provenance | `?tab=provenance` | **PASS** |

### 6.4 Reverse matrix (Previous button, 12 transitions)

| Transition | Start reachable? | Requested | Actual | Progress shown | Active tab | URL after | Verdict |
|---|---:|---:|---:|---|---|---|---|
| `13 → 12` | yes | 12 | 12 | `STEP 12 OF 13` | Interpretation | `?tab=interpretation` | **PASS** |
| `12 → 11` | yes | 11 | **10** | `STEP 10 OF 13` | Multisource | `?tab=sources` | **FAIL** — lands two steps early |
| `11 → 10` | no | 10 | — | — | — | not reached | **BLOCKED** — step 11 cannot be activated |
| `10 → 9` | yes | 9 | **8** | `STEP 8 OF 13` | Attribution | `?tab=attribution` | **FAIL** — lands two steps early |
| `9 → 8` | no | 8 | — | — | — | not reached | **BLOCKED** — step 9 cannot be activated |
| `8 → 7` | yes | 7 | 7 | `STEP 7 OF 13` | Stability Analysis | `?tab=stability` | **PASS** |
| `7 → 6` | yes | 6 | **4** | `STEP 4 OF 13` | Representations | `?tab=representations` | **FAIL** — lands three steps early |
| `6 → 5` | no | 5 | — | — | — | not reached | **BLOCKED** — step 6 cannot be activated |
| `5 → 4` | no | 4 | — | — | — | not reached | **BLOCKED** — step 5 cannot be activated |
| `4 → 3` | yes | 3 | 3 | `STEP 3 OF 13` | Dataset Explorer | `?tab=dataset` | **PASS** |
| `3 → 2` | yes | 2 | **1** | `STEP 1 OF 13` | Overview | `?tab=dashboard` | **FAIL** — lands one step early |
| `2 → 1` | no | 1 | — | — | — | not reached | **BLOCKED** — step 2 cannot be activated |

### 6.5 Root cause of the transition loss

`DemonstrationStepper.tsx:42–64` calls two callbacks for every Previous/Next/Jump action:

```ts
onSelectStage(nextStage.step);
onNavigateTab(nextStage.tab);
```

`App.tsx:379–380` wires them as:

```tsx
onSelectStage={(stage) => setCurrentStage(stage)}
onNavigateTab={(tab) => handleTabChange(tab)}
```

`handleTabChange` → `navigateState` then executes `setCurrentStage(TAB_TO_STAGE[nextTab] ?? 1)` (`App.tsx:210–226`). React batches the two stage updates, so the second one wins. The requested step is replaced by the target tab's canonical stage. There is no single atomic “go to step” operation.

### 6.6 History-entry observations during the matrices

- Same-tab step changes (`1→2`, `4→5`, `4→6`, `8→9`, `10→11`) left the URL unchanged and created no observable entry. The URL early-return in `writeUrlState` (`App.tsx:142–144`) is the code-level reason.
- Tab-changing step selections changed the URL and were restored by Back/Forward (see §8).
- `history.length` was already at the Chromium cap of `50`, so the recorded zero deltas are not evidence either way. They are not used to score the matrices.

---

## 7. URL resolution, deep links, and invalid inputs

### 7.1 Direct step-only URLs

`?step=N` alone is ignored for every `N`. The app falls back to dashboard step 1 and leaves the parameter untouched.

| URL loaded | Actual step | Active tab | URL retained | Verdict |
|---|---:|---|---|---|
| `?step=1` | 1 | Overview | `?step=1` | **IGNORED** — matches by coincidence; `step` is never read |
| `?step=2` | 1 | Overview | `?step=2` | **IGNORED** |
| `?step=3` | 1 | Overview | `?step=3` | **IGNORED** |
| `?step=4` | 1 | Overview | `?step=4` | **IGNORED** |
| `?step=5` | 1 | Overview | `?step=5` | **IGNORED** |
| `?step=6` | 1 | Overview | `?step=6` | **IGNORED** |
| `?step=7` | 1 | Overview | `?step=7` | **IGNORED** |
| `?step=8` | 1 | Overview | `?step=8` | **IGNORED** |
| `?step=9` | 1 | Overview | `?step=9` | **IGNORED** |
| `?step=10` | 1 | Overview | `?step=10` | **IGNORED** |
| `?step=11` | 1 | Overview | `?step=11` | **IGNORED** |
| `?step=12` | 1 | Overview | `?step=12` | **IGNORED** |
| `?step=13` | 1 | Overview | `?step=13` | **IGNORED** |

`App.tsx:104–121` reads only `tab`, `exp`, and `inv`; no code path reads `step`.

### 7.2 Tab-plus-step URLs

When both parameters are present, the tab wins and `step` is ignored. For the eight canonical pairs the result matches only because the tab's canonical stage happens to equal the requested step.

| URL | Requested step | Actual step | Result |
|---|---:|---:|---|
| `?tab=dashboard&step=1` | 1 | 1 | canonical match; step not read |
| `?tab=dashboard&step=2` | 2 | 1 | **TAB WINS** |
| `?tab=dataset&step=3` | 3 | 3 | canonical match |
| `?tab=representations&step=4` | 4 | 4 | canonical match |
| `?tab=representations&step=5` | 5 | 4 | **TAB WINS** |
| `?tab=representations&step=6` | 6 | 4 | **TAB WINS** |
| `?tab=stability&step=7` | 7 | 7 | canonical match |
| `?tab=attribution&step=8` | 8 | 8 | canonical match |
| `?tab=attribution&step=9` | 9 | 8 | **TAB WINS** |
| `?tab=sources&step=10` | 10 | 10 | canonical match |
| `?tab=sources&step=11` | 11 | 10 | **TAB WINS** |
| `?tab=interpretation&step=12` | 12 | 12 | canonical match |
| `?tab=provenance&step=13` | 13 | 13 | canonical match |

### 7.3 Conflict cases that prove tab precedence

| URL | Requested step | Actual step | Active tab | Verdict |
|---|---:|---:|---|---|
| `?tab=dashboard&step=7` | 7 | 1 | Overview | **TAB WINS** |
| `?tab=sources&step=5` | 5 | 10 | Multisource | **TAB WINS** |
| `?tab=workbench&step=3` | 3 | 13 | Research Workbench | **TAB WINS** |
| `?tab=reports&step=4` | 4 | 12 | Reports | **TAB WINS** |

The third and fourth cases also demonstrate the non-step-tab problem: a workspace surface is assigned a workflow step solely because `TAB_TO_STAGE` contains an arbitrary entry for it.

### 7.4 Tab-only URLs

All 14 tab-only URLs resolved the requested tab. The step shown is the lossy canonical mapping.

| Tab URL | Active tab | Step shown | Surface type | Intended canonical meaning |
|---|---|---:|---|---|
| `?tab=dashboard` | Overview | 1 | workflow | step 1 |
| `?tab=dataset` | Dataset Explorer | 3 | workflow | step 3 |
| `?tab=sources` | Multisource | 10 | workflow | step 10 |
| `?tab=experiments` | Experiments | 2 | **workspace** | no step |
| `?tab=configure` | Configure Experiment | 2 | **workspace** | no step |
| `?tab=monitor` | Execution Monitor | 2 | **workspace** | no step |
| `?tab=representations` | Representations | 4 | workflow | step 4 |
| `?tab=stability` | Stability Analysis | 7 | workflow | step 7 |
| `?tab=attribution` | Attribution | 8 | workflow | step 8 |
| `?tab=interpretation` | Interpretation | 12 | workflow | step 12 |
| `?tab=provenance` | Provenance | 13 | workflow | step 13 |
| `?tab=reports` | Reports | 12 | **workspace** | no step |
| `?tab=workbench` | Research Workbench | 13 | **workspace** | no step |
| `?tab=evaluation` | Evaluation | 13 | **workspace** | no step |

### 7.5 Invalid inputs

All invalid inputs load a fallback state but leave the invalid URL untouched. There is no deterministic `replaceState` recovery.

| Input | Actual step | Active tab | Invalid value retained? | Required behavior under the design |
|---|---:|---|---|---|
| `?tab=bogus` | 1 | Overview | tab retained | replace with canonical dashboard/step 1 |
| `?tab=` | 1 | Overview | empty tab retained | replace |
| `?tab=Dashboard` | 1 | Overview | case-invalid tab retained | replace |
| `?tab=workbench%20` | 1 | Overview | trailing-space tab retained | replace |
| `?step=` | 1 | Overview | empty step retained | replace |
| `?step=abc` | 1 | Overview | step retained | replace |
| `?step=0` | 1 | Overview | step retained | replace |
| `?step=-1` | 1 | Overview | step retained | replace |
| `?step=14` | 1 | Overview | step retained | replace |
| `?step=13.5` | 1 | Overview | step retained | replace |
| `?step=05` | 1 | Overview | step retained | replace |
| `?step=999999999999999999999` | 1 | Overview | step retained | replace |
| `?tab=stability&step=0` | 7 | Stability Analysis | invalid step retained | honor valid tab; replace step with `7` |
| `?tab=bogus&step=7` | 1 | Overview | both retained | valid step should win; replace tab with dashboard |

### 7.6 `exp` / `inv` preservation and stale `step`

`exp` and `inv` were preserved through step navigation and Back:

| State | URL | Step | Active tab |
|---|---|---:|---|
| Before | `?tab=dataset&exp=exp_phase0_deeplink&inv=inv_phase0_deeplink` | 3 | Dataset Explorer |
| After selecting step 4 | `?tab=representations&exp=exp_phase0_deeplink&inv=inv_phase0_deeplink` | 4 | Representations |
| After Back | `?tab=dataset&exp=exp_phase0_deeplink&inv=inv_phase0_deeplink` | 3 | Dataset Explorer |

`expPreserved = true`; `invPreserved = true`.

A stale `step` can contradict the view because step navigation never rewrites the URL:

| State | URL | Actual step |
|---|---|---:|
| Loaded | `?tab=stability&step=9&exp=exp_phase0_deeplink&inv=inv_phase0_deeplink` | 7 (tab-derived) |
| After selecting step 10 | `?tab=sources&step=9&exp=exp_phase0_deeplink&inv=inv_phase0_deeplink` | 10 |

The URL still says `step=9` while the UI shows step 10. This is a direct consequence of `writeUrlState` never writing or deleting `step`.

---

## 8. Refresh and browser history

### 8.1 Refresh matrix

| Target | Step active before reload? | Step before | Step after | Result |
|---:|---:|---:|---:|---|
| 2 | **no** | 1 | 1 | **BLOCKED** — step 2 was never active |
| 3 | yes | 3 | 3 | **PASS** |
| 4 | yes | 4 | 4 | **PASS** |
| 5 | **no** | 4 | 4 | **BLOCKED** — step 5 was never active |
| 6 | **no** | 4 | 4 | **BLOCKED** — step 6 was never active |
| 7 | yes | 7 | 7 | **PASS** |
| 8 | yes | 8 | 8 | **PASS** |
| 9 | **no** | 8 | 8 | **BLOCKED** — step 9 was never active |
| 10 | yes | 10 | 10 | **PASS** |
| 11 | **no** | 10 | 10 | **BLOCKED** — step 11 was never active |
| 12 | yes | 12 | 12 | **PASS** |
| 13 | yes | 13 | 13 | **PASS** |

Only tab-canonical steps survive refresh, because the URL contains only `tab` and the stage is reconstructed from `TAB_TO_STAGE[tab]`. No non-canonical step can be active before reload, so refresh preservation for steps `2, 5, 6, 9, 11` is not testable in the current release.

### 8.2 Cross-tab Back/Forward

Starting at dashboard step 1, selecting step 3 changed the URL to `?tab=dataset` and moved to Dataset Explorer step 3.

| Action | URL | Step |
|---|---|---:|
| Before | `?tab=dashboard` | 1 |
| Select step 3 | `?tab=dataset` | 3 |
| Back | `?tab=dashboard` | 1 |
| Forward | `?tab=dataset` | 3 |

**Result:** cross-tab Back/Forward restores both tab and step. `backRestored = true`; `forwardRestored = true`.

### 8.3 Same-tab Back/Forward

Starting at Representations step 4, selecting step 5 did not change the URL or the step.

| Action | URL | Step | Observed |
|---|---|---|---|
| Before | `?tab=representations` | 4 | — |
| Select step 5 | `?tab=representations` | 4 | no URL change; no step change |
| Back | `?tab=dashboard` | 1 | Back left the view entirely |
| Forward | `?tab=representations` | 4 | returned to step 4, not step 5 |

`sameTabStepRestored = false`; `backLeftTheView = true`.

### 8.4 Consequences

1. The URL is not a complete description of navigation state.
2. Refresh is not step-stable.
3. Same-tab workflow transitions cannot be undone or replayed through history.
4. A shared `?step=N` link does not open step `N`.
5. Invalid URLs persist and can disagree with the rendered state.

The target design in §12 makes `step` URL-authoritative and writes one history entry per user-initiated navigation.

---

## 9. Responsive layout measurements

### 9.1 Stepper

The stepper was measured on dashboard step 1 and on the non-step Workbench surface (which currently displays step 13).

| Viewport | Surface | Stepper height | Progress pill height | Title height | Reference Guide | Observation |
|---|---|---:|---:|---:|---|---|
| `1024×768` | step 1 | 122 px | 23 px | 20 px | hidden | compact single-line pill and title |
| `1280×800` | step 1 | 122 px | 23 px | 40 px | visible | title wraps to two lines |
| `1440×900` | step 1 | 122 px | 23 px | 40 px | visible | title wraps |
| `1920×1080` | step 1 | 122 px | 23 px | 40 px | visible | title wraps |
| `1024×768` | step 13 | 122 px | 23 px | 20 px | hidden | compact |
| `1280×800` | step 13 | **139 px** | **39 px** | 40 px | visible | progress pill wraps; stepper grows by 17 px |
| `1440×900` | step 13 | **139 px** | **39 px** | 40 px | visible | same |
| `1920×1080` | step 13 | **139 px** | **39 px** | 40 px | visible | same |

The select is `346×26` CSS px. Its `clientWidth` is `344` and its `scrollWidth` is `344` at every viewport, so the closed control does not horizontally clip its selected option. Prev and Next are vertically centered on the same baseline (center delta `0 px`). No document-level horizontal overflow was detected at any viewport.

**Confirmed layout defect:** at widths `≥1280`, the combination of the visible Reference Guide pill and the longer progress/title text forces the progress badge to wrap (`39 px` instead of `23 px`) and the stepper to grow (`139 px` instead of `122 px`). This is responsive flex pressure, not dropdown clipping.

### 9.2 Native dropdown

| Property | Value |
|---|---|
| Element | native `<select>` inside `[data-testid="demonstration-stepper"]` |
| Rendered size | `346×26` px |
| Options | `13` |
| Longest option | `6. Re-estimation Matrix Across Representations` |
| Measured longest text width | `304` px |
| Select `clientWidth` / `scrollWidth` | `344` / `344` |
| Popup clipping | **none observed** at `1024`, `1280`, `1440`, `1920` |
| All options visible | **yes** in all four native-popup screenshots |

The popup is rendered by the browser/OS and extends outside the stepper without being clipped by an application container. Audit Finding 20's suspected application-level positioning/clipping defect is therefore resolved as **not present for this browser/OS at DPR 1**; other OS scaling factors and browsers remain unverified.

### 9.3 Workspace tab strip

The strip is `<nav aria-label="Workspace sections" class="flex space-x-1 overflow-x-auto pb-1 scrollbar-none">` (`Navigation.tsx:157`). The container is capped by `max-w-7xl`, so its content width is `1216 px` even at `1920×1080`.

| Viewport | Nav client width | Nav scroll width | Max scroll | Fully visible | Partially visible | Hidden |
|---|---:|---:|---:|---|---|---|
| `1024×768` | 960 | 1603 | 643 | Overview, Dataset Explorer, Multisource, Experiments, Configure Experiment, Execution Monitor, Representations | Stability Analysis | Attribution, Interpretation, Provenance, Reports, Research Workbench, Evaluation |
| `1280×800` | 1216 | 1603 | 387 | Overview, Dataset Explorer, Multisource, Experiments, Configure Experiment, Execution Monitor, Representations, Stability Analysis, Attribution, Interpretation | Provenance | Reports, Research Workbench, Evaluation |
| `1440×900` | 1216 | 1603 | 387 | same ten | Provenance | Reports, Research Workbench, Evaluation |
| `1920×1080` | 1216 | 1603 | 387 | same ten | Provenance | Reports, Research Workbench, Evaluation |

**Confirmed layout defect:** the tab strip overflows at every required viewport. `scrollbar-none` removes the only visible scroll affordance. At `1024`, six tabs are completely hidden; at `≥1280`, three tabs are completely hidden. Playwright could click hidden tabs only by auto-scrolling the container (`provenance` scrolled to `60`, `reports` to `387`); a human without a visible scrollbar or arrow has no equivalent discoverable control.

The tab order is also not the workflow order: Multisource (steps 10–11) is third, Experiments/Configure/Monitor (no step) sit between Dataset and Representations, and Reports/Workbench/Evaluation (no step) follow Provenance. This is independent of the overflow defect.

### 9.4 Layout disposition

| Item | Disposition |
|---|---|
| Native dropdown clipping/positioning (Finding 20) | **Resolved for the tested browser/OS at DPR 1 — no application clipping defect observed.** |
| Stepper wrapping at `≥1280` | **Confirmed responsive defect** (new observation; not the reported dropdown clipping). |
| Workspace tab strip overflow and missing affordance | **Confirmed layout defect.** |
| Document horizontal overflow | **Not present** at any required viewport. |
| Prev/Next alignment | **Pass** (center delta `0`). |

---

## 10. Audit finding disposition after runtime verification

| Finding | Audit status | Phase 0 disposition | Evidence |
|---|---|---|---|
| **20** — Step dropdown positioning, clipping, alignment | `NEEDS_RUNTIME_VERIFICATION` | **Resolved for the tested browser/OS at DPR 1: no dropdown clipping/positioning defect.** All 13 options render in the native popup at all four viewports; the longest option measures `304 px` against a `344 px` content width. A separate stepper-wrap defect exists at `≥1280`. | §9.1–9.2; `dropdown-open-*.png` |
| **21** — Stepper transitions overwrite the requested step | `CONFIRMED_DEFECT` | **Confirmed at runtime.** `6/24` forward/reverse transitions passed; `8` failed and `10` could not be started. `8/13` dropdown targets passed; `5` failed. | §6 |
| **22** — Workflow order and progress indicators disagree | `CONFIRMED_DEFECT` | **Confirmed.** Six non-step tabs display `STEP 2/12/13 OF 13`; the 14-tab order is not the 13-step order. | §7.4, §9.3, tab-*.png |
| **23** — Dropdown, content, navigation, and history are unsynchronized | `CONFIRMED_DEFECT` | **Confirmed.** `step` is never parsed or written; refresh and same-tab history lose step; stale `step` can contradict the view. | §7, §8 |
| **14** — Nested spatial subdomain constraints | `NEEDS_RUNTIME_VERIFICATION` | **Not verified.** Baseline registration requires authentication and a populated disposable investigation dataset, which the approved empty runtime does not provide. Remains open. | §3.3 |
| **1** — Baseline/stability/RSI show “Not loaded” | `EXPECTED_UNAUTHENTICATED_STATE` | **Consistent with expected unauthenticated state** in this runtime; not re-adjudicated as a defect. | inventory + viewport captures |
| **4** — Dataset/representation panels show unauthenticated state | `EXPECTED_UNAUTHENTICATED_STATE` | **Consistent with expected unauthenticated state**; data-dependent. | `LIMITED` by empty DB |
| **6** — “No experiments” while signed out | `EXPECTED_UNAUTHENTICATED_STATE` | **Consistent with expected unauthenticated state**; data-dependent. | `LIMITED` by empty DB |
| **16** — Empty Plotly frame presented as data | `EXPECTED_EMPTY_STATE` | **Consistent with expected empty state**; not re-adjudicated. | `LIMITED` by empty DB |

All other audit findings are outside the Phase 0 navigation/layout scope and were not re-adjudicated. Their audit statuses remain unchanged.

---

## 11. Current navigation architecture and root cause

### 11.1 State and URL flow

The release keeps three navigation concepts in separate variables:

- `activeTab: ActiveTab` — one of 14 workspace tabs.
- `currentStage: number` — a number from `1` to `13`, derived from the tab on every navigation.
- `activeExperimentId`, `activeInvestigationId` — optional context IDs.

The URL parser reads only `tab`, `exp`, and `inv` (`App.tsx:104–121`). The URL writer writes only those three (`App.tsx:123–151`). `writeUrlState` returns early when the search string is unchanged, so same-tab step changes produce no entry.

### 11.2 Lossy tab-to-step mapping

`TAB_TO_STAGE` (`App.tsx:87–102`) is a total map from 14 tabs to 13 steps:

```
dashboard: 1       dataset: 3        sources: 10       experiments: 2
configure: 2       monitor: 2        representations: 4 stability: 7
attribution: 8     interpretation: 12 provenance: 13   reports: 12
workbench: 13      evaluation: 13
```

The map is lossy in both directions:

- Steps `1/2` share `dashboard`; `4/5/6` share `representations`; `8/9` share `attribution`; `10/11` share `sources`.
- Six workspace tabs (`experiments`, `configure`, `monitor`, `reports`, `workbench`, `evaluation`) have no workflow step, yet receive `2`, `12`, or `13`.

Only the canonical-step tabs round-trip: `dashboard↔1`, `dataset↔3`, `representations↔4`, `stability↔7`, `attribution↔8`, `sources↔10`, `interpretation↔12`, `provenance↔13`.

### 11.3 Exact overwrite sequence

```
User clicks Next/Previous/Jump
  → onSelectStage(step)          → setCurrentStage(step)
  → onNavigateTab(tab)           → handleTabChange(tab)
      → navigateState(tab, exp)
          → setActiveTabState(tab)
          → setCurrentStage(TAB_TO_STAGE[tab] ?? 1)   // overwrites the requested step
          → writeUrlState(tab, exp, inv)              // writes no step
```

The same sequence is used by dropdown `handleJump` (`DemonstrationStepper.tsx:57–64`). Because the two stage updates are batched, the canonical tab stage always wins.

### 11.4 Consequences

- Non-canonical steps are not merely unaddressable; they are **unreachable** in the current UI.
- Refresh reconstructs the stage from `tab`, so it cannot preserve a non-canonical step.
- Same-tab step changes create no history entry, so Back does not restore the previous step.
- Direct `?step=N` links are inert.
- Invalid URLs remain in the address bar and can disagree with the view.
- Workspace tabs claim workflow progress they do not have.

---

## 12. Target atomic navigation design

The design is **workflow-first**: `step` is the source of truth for the 13-step workflow, and the workspace tab is derived from it. The 14 workspace tabs remain a separate navigation surface and are never presented as a second workflow sequence.

### 12.1 Invariants

1. A workflow state always has a valid `step` in `1..13` and a `tab` equal to `STEP_TO_TAB[step]`.
2. A workspace state always has `step = null` and a tab in the six non-step tabs.
3. The URL always describes the rendered navigation state: workflow URLs contain both `tab` and `step`; workspace URLs contain `tab` and no `step`.
4. Valid `step` takes precedence over a conflicting or missing `tab`.
5. `exp` and `inv` are preserved across every navigation when they are present and valid.
6. One user action performs one state commit and one URL/history operation.
7. Canonicalization and invalid-input recovery use `replaceState`, never a new history entry.
8. `popstate` restores state from the URL and never pushes a new entry.
9. The stepper is rendered only for workflow states and never claims progress on a workspace tab.
10. No scientific value, status, or label is changed by navigation work.

### 12.2 Types and canonical maps

```ts
export type WorkflowStep = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13;

export type WorkflowTab =
  | 'dashboard' | 'dataset' | 'representations' | 'stability'
  | 'attribution' | 'sources' | 'interpretation' | 'provenance';

export type WorkspaceTab =
  | 'experiments' | 'configure' | 'monitor'
  | 'reports' | 'workbench' | 'evaluation';

export type ActiveTab = WorkflowTab | WorkspaceTab;

export const STEP_TO_TAB: Record<WorkflowStep, WorkflowTab> = {
  1: 'dashboard',
  2: 'dashboard',
  3: 'dataset',
  4: 'representations',
  5: 'representations',
  6: 'representations',
  7: 'stability',
  8: 'attribution',
  9: 'attribution',
  10: 'sources',
  11: 'sources',
  12: 'interpretation',
  13: 'provenance',
};

export const WORKFLOW_TAB_FIRST_STEP: Record<WorkflowTab, WorkflowStep> = {
  dashboard: 1,
  dataset: 3,
  representations: 4,
  stability: 7,
  attribution: 8,
  sources: 10,
  interpretation: 12,
  provenance: 13,
};
```

`STEP_TO_TAB` preserves the current content association. It does **not** assert that the tab views visually distinguish every sub-step; see §13.4.

### 12.3 Navigation state union

Replace the independent `activeTab` / `currentStage` variables with one discriminated union:

```ts
type NavigationState =
  | {
      kind: 'workflow';
      step: WorkflowStep;
      tab: WorkflowTab;
      experimentId: string | null;
      investigationId: string | null;
    }
  | {
      kind: 'workspace';
      step: null;
      tab: WorkspaceTab;
      experimentId: string | null;
      investigationId: string | null;
    };
```

Derived values for rendering:

```ts
const activeTab = navigation.tab;
const currentStep = navigation.kind === 'workflow' ? navigation.step : null;
```

`activeExperimentId` and `activeInvestigationId` can be read from `navigation.experimentId` / `navigation.investigationId` everywhere. Keeping them inside the same object is what makes the commit atomic from the application's point of view.

### 12.4 URL grammar and precedence

Canonical URL shape:

```
?tab=<tab>&step=<1..13>&exp=<id>&inv=<id>
```

- Parameter order is deterministic: `tab`, `step`, `exp`, `inv`.
- `exp` and `inv` are omitted when absent or empty.
- Workflow states always include `step`; workspace states never include `step`.
- The hash, if any, is preserved.

Resolution rules, applied in order:

| Input condition | Resolved state | URL action |
|---|---|---|
| Valid `step` (integer `1..13`), regardless of `tab` | workflow `{ step, tab: STEP_TO_TAB[step] }` | `replace` if `tab` is missing, invalid, or conflicting; otherwise none |
| No `step`, valid workflow `tab` | workflow `{ step: WORKFLOW_TAB_FIRST_STEP[tab], tab }` | `replace` to add the canonical `step` |
| No `step`, valid workspace `tab` | workspace `{ step: null, tab }` | `replace` only if a stale `step` is present |
| Invalid `step`, valid workflow `tab` | workflow with the tab's canonical first step | `replace` to rewrite the invalid step |
| Invalid `step`, valid workspace `tab` | workspace `{ step: null, tab }` | `replace` to remove the invalid step |
| Invalid `step`, invalid/missing `tab` | workflow dashboard step 1 | `replace` to canonical `?tab=dashboard&step=1` |
| Bare `/` | workflow dashboard step 1 | `replace` to canonical `?tab=dashboard&step=1` |
| Valid `exp`/`inv` in any of the above | preserved as a non-empty ID (surrounding whitespace trimmed) | retained |
| Empty/whitespace `exp`/`inv` | treated as absent | removed on canonicalization |

**Strict step grammar.** Accept only the strings `1` through `13`. Reject `0`, `-1`, `14`, `05`, `1.0`, `+1`, whitespace, non-numeric text, and values beyond the range. Do not silently coerce.

**Strict tab grammar.** Accept only the 14 exact tab IDs. Reject case variants and trailing whitespace. `URLSearchParams` already performs percent-decoding; do not add fuzzy matching.

**Why step wins.** A step link is the most specific workflow intent. Normalizing the conflicting tab via `replaceState` makes the URL honest without adding a misleading history entry.

### 12.5 Parse algorithm

```ts
type ParseResult = {
  state: NavigationState;
  canonicalSearch: string;
  needsReplace: boolean;
};

function parseNavigation(search: string): ParseResult {
  const params = new URLSearchParams(search);
  const experimentId = cleanId(params.get('exp'));
  const investigationId = cleanId(params.get('inv'));
  const rawStep = params.get('step');
  const rawTab = params.get('tab');

  const step = parseWorkflowStep(rawStep); // WorkflowStep | null
  const tab = parseAnyTab(rawTab);         // ActiveTab | null

  if (step !== null) {
    const state: NavigationState = {
      kind: 'workflow',
      step,
      tab: STEP_TO_TAB[step],
      experimentId,
      investigationId,
    };
    return finalize(state, search);
  }

  if (tab !== null && isWorkflowTab(tab)) {
    const state: NavigationState = {
      kind: 'workflow',
      step: WORKFLOW_TAB_FIRST_STEP[tab],
      tab,
      experimentId,
      investigationId,
    };
    return finalize(state, search);
  }

  if (tab !== null) {
    const state: NavigationState = {
      kind: 'workspace',
      step: null,
      tab,
      experimentId,
      investigationId,
    };
    return finalize(state, search);
  }

  const fallback: NavigationState = {
    kind: 'workflow',
    step: 1,
    tab: 'dashboard',
    experimentId,
    investigationId,
  };
  return finalize(fallback, search);
}

function finalize(state: NavigationState, currentSearch: string): ParseResult {
  const canonicalSearch = serializeNavigation(state);
  return {
    state,
    canonicalSearch,
    needsReplace: canonicalSearch !== currentSearch,
  };
}
```

`cleanId` trims surrounding whitespace and returns `null` for an empty result. It does not validate server-side existence.

### 12.6 Serialize and commit algorithm

```ts
function serializeNavigation(state: NavigationState): string {
  const params = new URLSearchParams();
  params.set('tab', state.tab);
  if (state.kind === 'workflow') {
    params.set('step', String(state.step));
  }
  if (state.experimentId) params.set('exp', state.experimentId);
  if (state.investigationId) params.set('inv', state.investigationId);
  return `?${params.toString()}`;
}

type CommitMode = 'push' | 'replace';

function commitNavigation(next: NavigationState, mode: CommitMode): void {
  const nextSearch = serializeNavigation(next);
  setNavigation(next); // one React state update

  if (nextSearch === window.location.search) return;

  const nextUrl = `${window.location.pathname}${nextSearch}${window.location.hash}`;
  if (mode === 'replace') {
    window.history.replaceState(next, '', nextUrl);
  } else {
    window.history.pushState(next, '', nextUrl);
  }
}
```

Rules for choosing the mode:

| Action | Mode |
|---|---|
| Stepper Next/Previous/Jump | `push` |
| Tab-strip click | `push` |
| Investigation selection | `push` |
| Experiment selection/creation | `push` |
| Initial URL parse that needs normalization | `replace` |
| Invalid-URL recovery | `replace` |
| `popstate` normalization | `replace` |
| Any no-op where the canonical search is unchanged | no write |

One user action must call `commitNavigation` exactly once. Tests should spy on `history.pushState` and `history.replaceState` and assert the call count.

### 12.7 Stepper contract

Replace the two-callback contract with a single step callback.

**Before:**

```tsx
interface DemonstrationStepperProps {
  currentStage: number;
  onSelectStage: (stage: number) => void;
  onNavigateTab: (tab: ActiveTab) => void;
  // ...
}
```

**After:**

```tsx
interface DemonstrationStepperProps {
  currentStep: WorkflowStep | null;
  onNavigateStep: (step: WorkflowStep) => void;
  activeExperimentId: string | null;
  activeExperiment?: ExperimentSummary | null;
  onLaunchDemoStudy?: () => void;
}
```

Behavior:

- If `currentStep === null`, return `null` (the stepper is not rendered on workspace tabs).
- Resolve the stage with `DEMONSTRATION_STAGES[currentStep - 1]`.
- `handlePrev` / `handleNext` / `handleJump` call only `onNavigateStep(target.step)`.
- The progress badge uses the actual `currentStep`, not a tab-derived value.

App wiring:

```tsx
const handleNavigateStep = useCallback((step: WorkflowStep) => {
  commitNavigation(
    {
      kind: 'workflow',
      step,
      tab: STEP_TO_TAB[step],
      experimentId: navigation.experimentId,
      investigationId: navigation.investigationId,
    },
    'push'
  );
}, [navigation.experimentId, navigation.investigationId]);

<DemonstrationStepper
  currentStep={navigation.kind === 'workflow' ? navigation.step : null}
  onNavigateStep={handleNavigateStep}
  activeExperimentId={navigation.experimentId}
  activeExperiment={activeExperiment}
/>
```

### 12.8 Workspace tab operation

The tab strip keeps its own explicit operation, separate from workflow navigation:

```tsx
function handleNavigateTab(tab: ActiveTab) {
  if (isWorkflowTab(tab)) {
    commitNavigation(
      {
        kind: 'workflow',
        step: WORKFLOW_TAB_FIRST_STEP[tab],
        tab,
        experimentId: navigation.experimentId,
        investigationId: navigation.investigationId,
      },
      'push'
    );
    return;
  }

  commitNavigation(
    {
      kind: 'workspace',
      step: null,
      tab,
      experimentId: navigation.experimentId,
      investigationId: navigation.investigationId,
    },
    'push'
  );
}
```

Consequences:

- Clicking a workflow tab opens its canonical first step. For example, Representations opens step 4, not step 6.
- Clicking a workspace tab clears `step` from the URL and does not show workflow progress.
- The tab strip remains visually independent. It must be labeled as a workspace navigation surface, not as the workflow sequence.
- Do not reorder the 14 tabs without a separate product decision.

### 12.9 Non-step surface decision

**Recommended:** hide the stepper entirely on the six workspace tabs and show a plain workspace context label instead.

| Workspace tab | Header context | Stepper |
|---|---|---|
| Experiments | `Workspace · Experiments` | hidden |
| Configure Experiment | `Workspace · Configure Experiment` | hidden |
| Execution Monitor | `Workspace · Execution Monitor` | hidden |
| Reports | `Workspace · Reports` | hidden |
| Research Workbench | `Workspace · Research Workbench` | hidden |
| Evaluation | `Workspace · Evaluation` | hidden |

This removes the false `STEP n OF 13` claim and avoids inventing a workflow position for an operational surface. The tab strip's active state already tells the user where they are.

If product later requires a visible workflow shortcut on workspace tabs, it must be a separate “Resume workflow at step N” control, not a progress badge, and it must not highlight a current step. That is not required for Phase 1.

### 12.10 Workbench investigation scoping

Current behavior:

- `ResearchWorkbenchView` computes `effectiveInvId = selectedInvId || investigations[0]?.investigation_id || null` (`ResearchWorkbenchView.tsx:161`).
- `handleSelectInvestigation` always navigates to `workbench` and lets `TAB_TO_STAGE['workbench'] = 13` fabricate a workflow step (`App.tsx:340–345`).
- Local state (`activeBaselineId`, selected alternatives, generated summary, inspected run, replay result, notices) is not keyed by investigation identity, so switching investigations can display stale analysis.

Target behavior:

1. When `inv` is present, the URL is the sole source of truth. Do not silently fall back to the first investigation in the list.
2. Use one of:
   - render `<ResearchWorkbenchView key={investigationId ?? '__unselected__'} …>` so all scoped result state resets on identity change; or
   - keep the component mounted and reset the scoped result state in an effect keyed by `investigationId`.
3. Separate draft form state (title, dates, bounding box, scale choices) from server-derived result state. Draft state may be preserved or reset explicitly; result state must never leak across investigations.
4. If `inv` is absent, show an explicit “Select an investigation” state; if `inv` is present but not found, show an explicit not-found state with a clear action. Do not silently select a different investigation.
5. Switching investigation commits a workspace state:

```ts
{
  kind: 'workspace',
  step: null,
  tab: 'workbench',
  experimentId: navigation.experimentId,
  investigationId: nextId,
}
```

with `push` for a user selection and `replace` for canonicalization. Back/Forward then restores the investigation and remounts/resets the scoped view.

This is a Phase 2 item in the audit; Phase 0 records the required contract but does not implement it.

### 12.11 Tab strip overflow

Current: `overflow-x-auto` plus `scrollbar-none` at `Navigation.tsx:157`, inside a `max-w-7xl` container. The overflow measurements in §9.3 prove that tabs are hidden with no visible affordance.

Implementation options, to be decided before changing the component:

| Option | Behavior | Trade-off |
|---|---|---|
| **A. Wrap** | `flex flex-wrap` with row gap; all 14 tabs visible | Header grows; at `1024` it may consume two rows; no hidden content. |
| **B. Visible scroll controls** | Keep one row; add left/right buttons and/or edge fade; retain keyboard scroll | Compact; requires focus/disabled-state handling and an accessible label. |
| **C. Widen the container** | Allow the nav to grow beyond `max-w-7xl` | Fixes `1920`; still overflows at `1280/1440`; may break alignment with content. |

**Recommendation:** choose **A** if vertical space is acceptable, otherwise **B**. Do not ship `scrollbar-none` without a visible alternative. Do not reorder or remove tabs as a workaround. This is a product decision (§13.4).

### 12.12 Phase 1 migration sequence

1. Add a pure navigation module (`navigationState.ts` or equivalent) with `STEP_TO_TAB`, `WORKFLOW_TAB_FIRST_STEP`, `parseNavigation`, `serializeNavigation`, and unit tests.
2. Replace `activeTab` + `currentStage` in `App.tsx` with the `navigation` union. Keep `activeExperimentId`/`activeInvestigationId` reads derived from it.
3. Change the stepper props to `currentStep` + `onNavigateStep`; update all call sites and tests.
4. Route tab-strip clicks through `handleNavigateTab`; workflow tabs resolve to their canonical first step, workspace tabs set `step = null`.
5. Add initial canonicalization via `replaceState` and `popstate` parsing; remove tab-derived stage reconstruction.
6. Hide the stepper on workspace surfaces; add the workspace context label.
7. Update Workbench scoping (Phase 2) only after the navigation contract is stable.
8. Update `exp`/`inv` writers so every navigation preserves them and every workspace URL deletes `step`.
9. Run the full regression plan in §13.1.

No database or scientific-code change is part of this sequence.

### 12.13 Test seams

Expose or unit-test these pure functions directly:

- `parseWorkflowStep(raw: string | null): WorkflowStep | null`
- `parseAnyTab(raw: string | null): ActiveTab | null`
- `parseNavigation(search: string): ParseResult`
- `serializeNavigation(state: NavigationState): string`
- `resolveStep(step): NavigationState` (step → tab + preserved context)
- `resolveTab(tab): NavigationState` (tab → workflow first step or workspace `null`)

This keeps URL logic out of React and makes the full matrix cheap to test without a browser.

---

## 13. Regression plan, acceptance criteria, blockers, and decisions

### 13.1 Regression plan

No tests were run in Phase 0 because no code changed; this is a plan for Phase 1/4, not a claim of passing status.

**Commands** (from `frontend/`):

```
npm run typecheck
npm run lint
npm test
npm run build
npm run test:e2e
```

**Unit/component coverage to add or update:**

| Area | Test |
|---|---|
| Step parser | Accept `1..13`; reject `0`, `14`, `-1`, `05`, `1.0`, `+1`, empty, `abc`, huge values. |
| Tab parser | Accept all 14 exact IDs; reject case variants, trailing spaces, unknown IDs. |
| Step precedence | Valid step + conflicting tab resolves to step; valid step + missing tab derives tab. |
| Legacy tab-only | Workflow tab resolves to its canonical first step; workspace tab resolves to `step = null`. |
| Invalid recovery | Invalid step/tab falls back deterministically and requests `replace`, preserving valid `exp`/`inv`. |
| Serialization | Deterministic `tab,step,exp,inv` order; workspace omits `step`; empty `exp`/`inv` omitted. |
| Commit atomicity | One `pushState`/`replaceState` per action; no write for a no-op. |
| Stepper contract | Next/Prev/Jump call only `onNavigateStep`; no tab callback; `currentStep = null` renders nothing. |
| Non-step surfaces | No `STEP n OF 13` text on any of the six workspace tabs. |
| Workbench scoping | Changing `inv` resets scoped result state; Back restores the prior investigation. |

Existing tests that encode the old contract must be migrated, not deleted:

- `frontend/src/test/multisource.test.tsx:180–204` passes `currentStage` and asserts `STEP 12 OF 13`.
- `frontend/src/test/frontend.test.tsx:2087` passes `currentStage={4}`.
- `frontend/e2e/phase4c_p1.spec.ts:71–74` asserts the old `STEP 7` → `STEP 8` Next behavior.

**E2E matrix to add:**

1. All 12 forward transitions; assert exact step, tab, title, progress, URL `tab`, URL `step`, and one history entry.
2. All 12 reverse transitions; same assertions.
3. All 13 dropdown targets; same assertions.
4. All 13 direct `?step=N` loads; same assertions, including a bare `?step=N` with no `tab`.
5. Refresh on all 13 steps; assert the step and URL survive.
6. Same-tab Back/Forward: step 4 → 5 → Back → Forward; assert exact step 5.
7. Cross-tab Back/Forward: dashboard step 1 → dataset step 3 → Back → Forward.
8. Conflict URLs: `dashboard&step=7`, `sources&step=5`, `workbench&step=3`, `reports&step=4`; assert step wins and the URL is canonicalized with `replaceState`.
9. Invalid inputs from §7.5; assert deterministic fallback, canonical URL, preserved `exp`/`inv`.
10. Six workspace tab URLs; assert `step` is absent and the stepper is absent.
11. Tab strip at four widths; assert all 14 tabs are reachable and discoverable under the chosen overflow treatment.
12. Workbench investigation switch with two seeded investigations in an isolated test DB; assert no stale analysis and Back restoration. This requires a populated isolated fixture, not the release DB.

**Visual/layout checks:**

- Four viewports from §4.2.
- Stepper height and progress-pill wrapping at step 13.
- Native dropdown open at four widths; no clipping.
- No document horizontal overflow.
- Prev/Next vertical alignment.
- Tab strip visibility/affordance.

### 13.2 Acceptance criteria

Phase 1 is acceptable only when all of the following are true:

1. Every one of the 13 steps can be activated directly and via the dropdown.
2. All 12 forward and 12 reverse transitions land on the exact requested step; no step is skipped or substituted.
3. The rendered step, stepper title, progress text, selected dropdown value, active tab, URL `tab`, and URL `step` agree after every transition.
4. Refresh preserves the active step for all 13 steps.
5. A same-tab step change creates exactly one history entry; Back and Forward restore the exact step.
6. Cross-tab Back/Forward restores the exact tab and step.
7. `?step=N` alone opens step `N` for all 13 steps.
8. A valid `step` overrides a conflicting `tab`; the URL is normalized with `replaceState`, not a new entry.
9. Invalid step/tab inputs fall back deterministically, normalize the URL with `replaceState`, and preserve valid `exp`/`inv`.
10. No workspace tab displays `STEP n OF 13`; the stepper is hidden on all six workspace tabs.
11. The tab strip is fully discoverable under the chosen overflow treatment at all four viewports.
12. No document horizontal overflow and no dropdown clipping at the four viewports.
13. Workbench investigation switching resets scoped result state; Back restores the prior investigation.
14. Frozen governance values in §1.4 are unchanged.
15. Existing test integrity is preserved: no assertions weakened and no tests deleted to manufacture a pass.

### 13.3 Blockers

| Blocker | Impact | Status / required action |
|---|---|---|
| Release DB is schema v3; release code requires v7 | The actual release runtime cannot start against the production DB without a migration. | **Open, separate deployment prerequisite.** Do not run a migration as part of UI stabilization. |
| Fresh runtime DB is empty | API-backed experiment, investigation, and scientific-content checks are limited. | **Documented limitation.** Do not import fake results. |
| No controlled investigations in either DB | Workbench investigation switching could not be exercised. | **Open.** Requires an isolated populated fixture or Phase 5 enablement. |
| Audit Finding 14 needs authenticated baseline registration | Nested spatial subdomain behavior remains unverified. | **Open.** Requires an authenticated, populated disposable investigation dataset. |
| Native select popup tested only in headless Chrome 158 at DPR 1 | OS/browser-specific popup placement remains unverified. | **Limited.** Re-check on the target OS/browser/zoom before closing Finding 20 permanently. |
| Tab strip overflow treatment is undecided | Phase 1 cannot finalize the tab strip layout. | **Product decision required** (§13.4). |
| Same-tab sub-steps may render identical content | Steps 1/2, 4/5/6, 8/9, 10/11 share a tab; atomic step state alone may not visibly distinguish them. | **Product/UX decision required** (§13.4). |

### 13.4 Unresolved decisions

1. **Tab strip overflow:** wrap, visible scroll controls, or widen the container. Recommendation: wrap if vertical space allows, otherwise visible scroll controls. Do not reorder tabs.
2. **Stepper on non-step tabs:** hide entirely (recommended), show a non-progress “Reference Guide,” or show a “Resume workflow” shortcut. The current `STEP n OF 13` badge must not remain.
3. **Sub-step content differentiation:** should steps 1/2, 4/5/6, 8/9, and 10/11 render distinct content anchors/panels, or is a shared tab with a different step title acceptable? The navigation fix preserves the step; it does not by itself make the content differ.
4. **History policy for tab-strip clicks:** `push` for every explicit tab change (recommended, matches current behavior) or `replace` for workspace tabs to reduce history noise.
5. **Invalid-URL policy:** automatic canonicalization (recommended) versus preserving invalid parameters for debugging. Automatic canonicalization is required for a trustworthy refresh and shareable URL.
6. **Unknown `inv` behavior:** explicit not-found state (recommended) versus silent fallback to the first investigation. Silent fallback makes the URL lie.
7. **Release DB migration scheduling:** separate release-engineering decision; not part of Phase 1. The canonical values must remain frozen regardless.
8. **RSI presentation:** canonical `0.5959143907173985` versus four-score mean `0.5995581764290283`. This is a governance decision; the UI must not silently choose. Phase 0 does not resolve it.
9. **Native select replacement:** keep the native control (recommended; it is accessible and not clipped) unless product requires a custom popup. If replaced, preserve keyboard and screen-reader behavior.
10. **`exp`/`inv` existence validation at parse time:** URL parsing should not call the API (recommended); let the relevant view render an explicit not-found/error state. Confirm this contract with the backend error handling.

### 13.5 Phase 0 exit status and stop condition

| Exit criterion | Status |
|---|---|
| Release commit confirmed | **Met** — `26c7560` on `reconcile/local-improvements`. |
| Pre-fix screenshots and step/tab/URL matrix at four viewports | **Met** — §5–§9 and `phase0-assets/`. |
| Release DB schema gap recorded; no migration | **Met** — §3.1. |
| Governance constants frozen | **Met** — §1.4. |
| Baseline evidence stored | **Met** — this document, curated assets, and temp raw evidence. |
| No source/test/config/DB/migration/scientific-artifact change | **Met** — final verification recorded below. |
| Implementation started | **Not started, by instruction.** |

**Stop condition.** Phase 0 ends with this document. Phase 1 must not begin until the user reviews the design and resolves the decisions that block the tab strip and sub-step content. No commit, push, migration, or code change is part of this deliverable.

---

## Appendix A — Evidence file map

| Evidence | Path |
|---|---|
| Parsed matrix (authoritative JSON) | `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\matrix-parsed.json` |
| Dropdown/layout results | `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\dropdown-results.json` |
| Stepper measurements | `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\stepper-results.json` |
| Raw matrix stdout | `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\matrix-output.json` |
| Successful server log | `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\release.err.log` |
| Failed startup log (schema gap) | `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\manual.err.log` |
| Fresh disposable DB | `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\oceanx_phase0_fresh.db` |
| Screenshot set | `C:\Users\admin\AppData\Local\Temp\opencode\oceanx_phase0\artifacts\` |
| Curated screenshots | `docs/validation/phase0-assets/` |
| Accepted audit | `docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md` |
| Frozen governance values | `docs/SCIENTIFIC_VALIDATION.md` |

## Appendix B — Final safety verification

Recorded after the document and assets were written; see the completion report for the exact command output.

- Release HEAD remains `26c756090eaae06cd4a15acec73342bba72f3d18`; branch remains `reconcile/local-improvements`.
- Main HEAD remains `3f73ead8ccd8bd73e3efbc02b17246c3b6cd6f84`; branch remains `main`.
- Release DB SHA-256 remains `687C280D9B8B4FB80463C5A776E230F20EB5955B0A09170CF2D4C83965E4089D`.
- Final release status shows only untracked documentation deliverables: this baseline document, the preserved audit document, and `docs/validation/phase0-assets/`. There is no tracked diff and no staged change.
- Final main status shows only the pre-existing untracked file; it was not modified.
- No commits, pushes, migrations, source edits, test edits, configuration edits, or scientific-artifact edits were made.
- The release server `PID 44776` is stopped after evidence export; port `8010` is free. The main server `PID 36312` on port `8000` is left untouched.
- The Playwright session `oceanx-phase0` is closed; the capture-only `.playwright-cli/` directory was moved to the temp evidence directory and is not part of the repository deliverable.
