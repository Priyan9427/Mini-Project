# OceanX — UI, Scientific Consistency & Workflow Stabilization

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

## Phase 1: Full Root-Cause Audit and Implementation Map

| Field | Value |
|---|---|
| Audit target | Release worktree `C:\Users\admin\Desktop\Mini-Project-reconciliation` |
| Branch | `reconcile/local-improvements` |
| Release commit | `26c756090eaae06cd4a15acec73342bba72f3d18` |
| Main worktree | `C:\Users\admin\Desktop\Mini-Project`, commit `3f73ead8ccd8bd73e3efbc02b17246c3b6cd6f84` |
| Audit date | 2026-12-13 |
| Change mode | Read-only. No application source changes, no scientific DB writes, no migrations, no commits, no pushes. |
| Deliverable | This document only. |
| Implementation status | Phase 2, Phase 3, and the Phase 4 final runtime/regression gate are complete and uncommitted. The phase delivery reports record verified work; this document remains the Phase 1 audit map and does not itself certify finding resolution. Phase 5 controlled-investigation enablement remains separately gated and is not part of this UI work. |

> **Evidence rule.** A visual change is not a fix. Every finding below is classified by its actual cause, not by whether a screenshot can be made to look different. Findings that cannot be proved from the release tree or a read-only data query are marked `NEEDS_RUNTIME_VERIFICATION`.

---

## 1. Executive Summary

All 23 findings from the screenshot review were traced against the release commit. The release tree is structurally sound in its scientific engine, but the **presentation and navigation layers conflate three different concepts**:

1. the **13-step demonstration workflow**;
2. the **14 workspace tabs**; and
3. **hardcoded 5-year reference-guide values**, which are not the currently selected experiment or investigation.

That conflation is the shared cause of most of the visible defects.

### 1.1 Finding dispositions

| Status | Count | Finding IDs |
|---|---:|---|
| `CONFIRMED_DEFECT` | 7 | 3, 5, 8, 10, 21, 22, 23 |
| `EXPECTED_UNAUTHENTICATED_STATE` | 3 | 1, 4, 6 |
| `EXPECTED_EMPTY_STATE` | 1 | 16 |
| `SCIENTIFIC_DISCLOSURE_REQUIRED` | 6 | 2, 9, 11, 12, 13, 15 |
| `REFERENCE_DATA_NOT_INVESTIGATION_DATA` | 4 | 7, 17, 18, 19 |
| `NEEDS_RUNTIME_VERIFICATION` | 2 | 14, 20 |
| **Total** | **23** | |

### 1.2 Highest-impact conclusions

- **Navigation is the primary functional defect.** `TAB_TO_STAGE` maps several workflow steps onto the same tab (`dashboard` 1; `representations` 4; `attribution` 8; `sources` 10). The stepper calls `onSelectStage(step)` and then `onNavigateTab(tab)`; the tab handler calls `navigateState`, which sets `currentStage = TAB_TO_STAGE[tab]`. The second state write therefore overwrites the requested step. Steps 1→2, 4→5, 5→6, 8→9, and 10→11 cannot be reached with the stepper controls. The URL stores `tab`, `exp`, and `inv`, but not `step`; refresh and browser history cannot restore a step. (Findings 21–23.)
- **The dashboard misstates scientific capability.** It hardcodes `Spatial, Temporal, Sampling` as the supported dimensions and derives a “stable” count by subtraction (`4 - inconclusive - unstable - reversal`). The canonical engine defines seven dimensions and six comparison categories, including `UNSUPPORTED` and `MISSING_OR_INELIGIBLE`. The dashboard hides four dimensions and can fabricate a stability count. (Findings 3 and 5.)
- **Reference-guide data is presented next to live pages without a strong enough boundary.** The persistent stepper always renders a hardcoded 5-year pilot metric and summary, including `RSI = 0.5996`. The analysis pages correctly render “No Experiment Selected”. The defect is the visual and semantic mixing of a reference guide with investigation data, not the page empty states. (Findings 17–19; governance risk in §6.)
- **The release database is not an empty database.** Read-only inventory found **286 experiments** (39 `default_tenant`, 247 `tenant_alpha`; 181 `COMPLETED`, 105 `FAILED`) and **zero controlled-investigation records**. The release schema does not contain the controlled-investigation tables. The dashboard’s zero is an authentication-gated view plus the absence of controlled investigations, not proof that no experiments exist. The copy “No experiments recorded yet” is therefore wrong for the unauthenticated case. (Findings 1 and 4.)
- **The canonical scientific record must not be “improved” in the UI.** Overall status remains `INCONCLUSIVE`; calibration remains `CALIBRATION_NOT_ACCEPTED`; `SCIENTIFICALLY_VALIDATED = 0`; canonical RSI remains `0.5959143907173985`; the four-score mean is `0.5995581764290283`. The UI’s `RSI = 0.5996` label is the four-score mean mislabeled as RSI and must be corrected as a disclosure, not by changing the canonical value.

### 1.3 What this audit does not claim

- It does not claim that the release build was exercised in a browser. The server observed during the review was the `main` build `3f73ead`, not the release build. Runtime-sensitive findings 14 and 20 remain open.
- It does not claim that the 286 experiments are visible to the default tenant: 247 belong to `tenant_alpha`.
- It does not claim that “no empirical multisource records exist.” ARGO/RAMA records are present under `data/sources/records/default_tenant`; the issue is the provenance and scope of the counts, not their existence.
- It does not claim that any scientific threshold or result should change.

---

## 2. Method and Evidence Basis

### 2.1 Sources inspected

| Area | Evidence |
|---|---|
| Git state | `git rev-parse HEAD`, `git status --porcelain` in both worktrees |
| Navigation | `frontend/src/App.tsx`, `frontend/src/components/Navigation.tsx`, `frontend/src/components/DemonstrationStepper.tsx`, `frontend/src/components/demonstrationStages.ts` |
| Dashboard | `frontend/src/views/DashboardView.tsx` |
| Dataset / multisource | `frontend/src/views/DatasetExplorerView.tsx`, `frontend/src/views/MultisourceView.tsx` |
| Configuration | `frontend/src/views/ConfigureExperimentView.tsx`, `frontend/src/views/experimentConfig.ts` |
| Analysis pages | `frontend/src/views/RepresentationsView.tsx`, `StabilityAnalysisView.tsx`, `AttributionView.tsx`, `InterpretationView.tsx`, `ProvenanceView.tsx`, `ExecutionMonitorView.tsx` |
| Workbench | `frontend/src/views/ResearchWorkbenchView.tsx` |
| Canonical dimensions | `oceanx/oceanx_engine/representation/dimensions.py`, `frontend/src/components/RepresentationCapabilityGuide.tsx` |
| Stability taxonomy | `oceanx/oceanx_engine/stability/comparator.py`, `oceanx/oceanx_engine/stability/normalizer.py` |
| Method B | `oceanx/oceanx_engine/analysis/method_b_contract.py` |
| Sampling | `oceanx/oceanx_engine/representation/sampling.py` |
| API contract | `frontend/src/api/client.ts` |
| Governance | `docs/SCIENTIFIC_VALIDATION.md` |
| Existing tests | `frontend/src/test/*.test.tsx`, `frontend/e2e/*.spec.ts`, `tests/orchestration/test_spatial_subdomain_e2e.py` |

### 2.2 Evidence labels

| Label | Meaning |
|---|---|
| `VERIFIED IN CODE` | Directly read from the release tree at `26c7560`. |
| `VERIFIED BY TEST` | Covered by an existing test whose assertions were read. |
| `VERIFIED BY READ-ONLY DB QUERY` | Read-only SQLite inspection; no writes. |
| `REPORTED BUT NOT INDEPENDENTLY VERIFIED` | From the screenshot review or prior runtime notes; not re-executed against release. |
| `INFERRED` | Follows from code or data, but not directly observed. |
| `UNKNOWN` | No evidence available. |

### 2.3 Runtime limitation

The browser session used the `main` worktree build (`3f73ead`) with `OCEANX_DEV_MODE=1`, not the release build. Therefore:

- static code and data findings are authoritative for release `26c7560`;
- prior visual observations are treated as **reported**, not as release-runtime proof;
- findings 14 and 20 are explicitly deferred to runtime verification;
- any future transition matrix must be re-captured against the release build before it is treated as release evidence.

---

## 3. Status Taxonomy

| Status | Definition | Required response |
|---|---|---|
| `CONFIRMED_DEFECT` | The implementation contradicts its own contract or the canonical scientific metadata. | Fix code and add a regression test. |
| `EXPECTED_UNAUTHENTICATED_STATE` | The data is tenant-scoped and the query is intentionally disabled without credentials. | Do not fabricate data; improve auth-aware empty copy and gate. |
| `EXPECTED_EMPTY_STATE` | No experiment or run is selected, and the page correctly says so. | Preserve the empty state; improve guidance if needed. |
| `SCIENTIFIC_DISCLOSURE_REQUIRED` | The behavior is technically correct, but the UI omits a material scientific limitation or scope condition. | Add explicit, consistent disclosure; do not change results. |
| `REFERENCE_DATA_NOT_INVESTIGATION_DATA` | The displayed value is a static reference-guide or frozen reference artifact, not the selected investigation. | Separate and label reference data; do not present it as live evidence. |
| `NEEDS_RUNTIME_VERIFICATION` | Static evidence is insufficient to prove or disprove the finding. | Reproduce against the release build at defined viewports and record evidence. |

---

## 4. The 23 Findings: Verified Status and Evidence

### 4.1 Register

| ID | Area | Finding (short) | Status | Impact |
|---|---|---|---|---|
| 1 | Overview | Baseline, stability outcome, RSI show `Not loaded` | `EXPECTED_UNAUTHENTICATED_STATE` | Medium (copy/gate) |
| 2 | Overview | ARGO/RAMA/BOBOA wording implies empirical ingestion | `SCIENTIFIC_DISCLOSURE_REQUIRED` | High (scope) |
| 3 | Overview | Supported dimensions do not reflect implementation | `CONFIRMED_DEFECT` | High (capability) |
| 4 | Overview | Recent Experiments shows zero despite existing records | `EXPECTED_UNAUTHENTICATED_STATE` | Medium (copy/scope) |
| 5 | Overview | Outcome definitions may differ from backend classification | `CONFIRMED_DEFECT` | High (governance) |
| 6 | Dataset | Dataset Explorer requires auth and looks empty | `EXPECTED_UNAUTHENTICATED_STATE` | Low/Medium (UX) |
| 7 | Multisource | Catalog counts need verified empirical provenance | `REFERENCE_DATA_NOT_INVESTIGATION_DATA` | High (provenance) |
| 8 | Multisource | Geographic overlay appears empty | `CONFIRMED_DEFECT` | Medium (empty panel) |
| 9 | Multisource | Depth visualization may imply unsupported depth inference | `SCIENTIFIC_DISCLOSURE_REQUIRED` | High (scope) |
| 10 | Configure | Representation count mismatch: 8 configured vs 5 standard | `CONFIRMED_DEFECT` | Medium (labeling) |
| 11 | Configure | Statistical defaults need methodology disclosure | `SCIENTIFIC_DISCLOSURE_REQUIRED` | Medium (method) |
| 12 | Configure | Method A/B restrictions are under-explained | `SCIENTIFIC_DISCLOSURE_REQUIRED` | High (validity) |
| 13 | Configure | Sampling alternatives need determinism/independence semantics | `SCIENTIFIC_DISCLOSURE_REQUIRED` | High (validity) |
| 14 | Configure | Nested spatial subdomain behavior requires runtime verification | `NEEDS_RUNTIME_VERIFICATION` | Medium (runtime) |
| 15 | Cross-page | Multisource and inferential scope disclosures are inconsistent | `SCIENTIFIC_DISCLOSURE_REQUIRED` | High (scope) |
| 16 | Monitor | No selected experiment and no registered baseline | `EXPECTED_EMPTY_STATE` | Low (empty state) |
| 17 | Representations | Reference baseline metrics beside “No Experiment Selected” | `REFERENCE_DATA_NOT_INVESTIGATION_DATA` | High (reference/live) |
| 18 | Stability | Reference summary counts beside “No Experiment Selected” | `REFERENCE_DATA_NOT_INVESTIGATION_DATA` | High (reference/live) |
| 19 | Attribution/Interpretation/Provenance | Reference summaries without a selected investigation | `REFERENCE_DATA_NOT_INVESTIGATION_DATA` | High (reference/live) |
| 20 | Navigation | Step dropdown positioning/clipping | `NEEDS_RUNTIME_VERIFICATION` | Low/Medium (visual) |
| 21 | Navigation | Previous/Next behave inconsistently | `CONFIRMED_DEFECT` | High (workflow) |
| 22 | Navigation | Page order and progress indicators disagree | `CONFIRMED_DEFECT` | High (workflow) |
| 23 | Navigation | Dropdown/content/history are not synchronized | `CONFIRMED_DEFECT` | High (workflow) |

---

### 4.2 A. Overview and scientific communication

#### Finding 1 — Baseline finding, stability outcome and RSI display `Not loaded`

**Status:** `EXPECTED_UNAUTHENTICATED_STATE`

**Verified behavior.** The dashboard queries are tenant-scoped and are disabled when no credentials exist:

- `App.tsx:257` — recent-experiments query: `enabled: Boolean(authCredentials)`;
- `App.tsx:272` — workspace-summary query: `enabled: Boolean(authCredentials)`;
- `DashboardView.tsx:150, 158, 166` — display `Not loaded` when the corresponding summary is absent.

**Root cause.** The queries are intentionally gated, but the placeholder copy conflates “not signed in” with “loading failed.” There is no auth-specific state in the dashboard cards.

**Affected components/endpoints.**

- `DashboardView.tsx`
- `App.tsx`
- `GET /api/v1/experiments/workspace-summary`
- `GET /api/v1/experiments?limit=...`
- `GET /api/v1/dataset/info`

**Required action.** Preserve the gate. Replace `Not loaded` with an auth-aware state: “Sign in to view tenant-scoped findings.” Do not hardcode replacement values. Add a regression test that asserts no numeric baseline/RSI appears while unauthenticated.

**Governance note.** This finding does not justify inserting canonical values into the unauthenticated dashboard. The dashboard must remain visibly incomplete rather than imply a live result.

---

#### Finding 2 — ARGO/RAMA/BOBOA integration wording potentially implies empirical ingestion

**Status:** `SCIENTIFIC_DISCLOSURE_REQUIRED`

**Verified behavior.**

- `demonstrationStages.ts:97–104` titles step 10 **“Empirical Multisource Integration”** and states static counts: “ARGO floats (18 floats, 57 profiles, 8,141 in 7 bins … + 11 >2000 m = 8,152 accepted), BOBOA (1/735), and RAMA 8s65e (1,141, 16 depths).”
- `demonstrationStages.ts:106–111` titles step 11 “Descriptive Colocation Diagnostic” and reports `+0.0729 °C (294 pairs, 23 dates)` with “Cross-sensor TOST is strictly UNSUPPORTED.”
- `MultisourceView.tsx:249–252` presents “Multisource Evidence, Depth Structure & Compatibility Workspace” and invites comparison of NOAA OISST against ARGO, RAMA/BOBOA, and depth-resolved data.
- The release tree contains empirical tenant records under `data/sources/records/default_tenant` (ARGO 8,152 / 1,279 / 294; RAMA 1,141 / 1), so the problem is **not** the absence of records.

**Root cause.** The word “Integration” and the static pilot counts read as a completed empirical integration, while the page’s actual inferential status is descriptive colocation only, with cross-sensor TOST `UNSUPPORTED`. The UI does not consistently distinguish:

1. the static reference pilot;
2. the current tenant’s ingested records; and
3. what inference is permitted from either.

**Affected components/endpoints.**

- `demonstrationStages.ts` (steps 10–11)
- `MultisourceView.tsx` (catalog, ingestion forms, compatibility panel)
- `GET /api/v1/sources/catalog`
- `GET /api/v1/sources/datasets`
- `POST /api/v1/sources/compatibility/evaluate`

**Required action.** Add a scope badge to every multisource surface: `REFERENCE PILOT` vs `THIS TENANT`; state that ARGO/RAMA/BOBOA records are point observations, not a second gridded product; and keep `UNSUPPORTED` visible next to any cross-sensor comparison. Do not remove the empirical records or relabel them as synthetic.

**Governance note.** Do not claim empirical multisource validation. Do not claim no records either. The accurate statement is: tenant-bound point records exist; cross-sensor statistical inference is unsupported.

---

#### Finding 3 — Supported dimensions do not accurately communicate implementation capabilities

**Status:** `CONFIRMED_DEFECT`

**Verified behavior.**

- `DashboardView.tsx:338` — “Method A Default • Supported Dimensions: Spatial, Temporal, Sampling”.
- `DashboardView.tsx:385` — the same three-item string is rendered as a headline metric.
- `dimensions.py:32–41` defines **seven** canonical dimensions:
  1. `spatial_resolution`
  2. `temporal_resolution`
  3. `sampling_density`
  4. `temporal_window`
  5. `spatial_subdomain`
  6. `depth_regime`
  7. `source_composition`
- `dimensions.py:170–200` records the verified capability map:
  - `IMPLEMENTED_AND_EXECUTABLE`: spatial resolution, temporal resolution, sampling density, spatial subdomain (**4 of 7**);
  - `PARTIALLY_IMPLEMENTED`: temporal window;
  - `UNSUPPORTED`: depth regime;
  - `SCHEMA_ONLY`: source composition.
- `RepresentationCapabilityGuide.tsx:8–24` already knows all seven labels and capabilities, but the dashboard does not use that source.

**Root cause.** The dashboard conflates the **three RSI sub-index dimensions** with the **seven-dimension execution capability set**. The label says “Supported Dimensions,” so the three-item list reads as the complete capability surface. It also omits the partial/unsupported/schema-only distinctions.

**Affected components/endpoints.**

- `DashboardView.tsx`
- `RepresentationCapabilityGuide.tsx`
- `dimensions.py`
- `GET /api/v1/representations/capabilities` (available but not used by the dashboard)

**Required action.** Derive the dashboard capability block from the canonical capability source. Display `4 of 7 executable`, plus the explicit partial/unsupported/schema-only dimensions. If the three RSI sub-indices are intended, label them “RSI sub-indices,” not “Supported Dimensions.”

**Governance note.** This is a communication defect, not a request to implement depth or source composition. The honest state is 4/7 executable, temporal window partial, depth unsupported, source composition schema-only.

---

#### Finding 4 — Recent Experiments shows zero records despite existing investigations

**Status:** `EXPECTED_UNAUTHENTICATED_STATE`

**Verified behavior.**

- `DashboardView.tsx:456` renders “No experiments recorded yet.”
- The recent-experiments query is gated on credentials (`App.tsx:257`), so an unauthenticated session always receives an empty list.
- Read-only DB inventory of the release database found:
  - **286 experiments** total;
  - **39** `default_tenant`, **247** `tenant_alpha`;
  - **181 COMPLETED**, **105 FAILED**;
  - **no controlled-investigation records**; the release schema lacks `controlled_investigations`, `evidence_configurations`, and `transformation_records` (the `main` DB has those tables with zero rows).

**Root cause.** Two separate scopes are being collapsed:

1. the dashboard’s **experiment** list, which is tenant-gated; and
2. **controlled investigations**, which the release database does not contain.

The finding’s premise that “existing investigations” are being hidden is not supported. Experiments exist; controlled investigations do not. The true defect is the empty-state copy, which says the workspace has no experiments when it actually means “not signed in.”

**Affected components/endpoints.**

- `DashboardView.tsx`
- `App.tsx`
- `GET /api/v1/experiments?limit=...`
- `GET /api/v1/experiments/workspace-summary`

**Required action.** Change the copy to “Sign in to view tenant experiments” and separately show “No controlled investigations available” only when an authenticated query returns zero. Do not merge experiments and investigations into one count.

**Governance note.** Do not claim 286 investigations. The verified inventory is 286 experiments and zero controlled investigations.

---

#### Finding 5 — Scientific outcome definitions may differ from backend classification logic

**Status:** `CONFIRMED_DEFECT`

**Verified behavior.**

- `DashboardView.tsx:157` computes the stable count as a fallback:
  `Math.max(0, 4 - sciSum.inconclusive_count - sciSum.unstable_count - sciSum.reversal_count)`.
- The dashboard legend at `DashboardView.tsx:562–574` lists only four statuses: `STABLE`, `UNSTABLE`, `INCONCLUSIVE`, `DIRECTIONAL_REVERSAL`.
- The backend taxonomy in `comparator.py:44–55` has **six** categories:
  `STABLE`, `DIRECTIONAL_REVERSAL`, `UNSTABLE`, `INCONCLUSIVE`, `UNSUPPORTED`, `MISSING_OR_INELIGIBLE`.
- `comparator.py` explicitly preserves `INCONCLUSIVE` and does not coerce it into `STABLE` or `UNSTABLE`.

**Root cause.** The dashboard is using a legacy four-state display and a subtraction fallback. The fallback assumes every comparison not counted as inconclusive/unstable/reversal is stable. That is false whenever an `UNSUPPORTED` or `MISSING_OR_INELIGIBLE` comparison exists. It also hides the two categories most important to the governance record.

**Affected components/endpoints.**

- `DashboardView.tsx`
- `comparator.py`
- workspace-summary response
- `GET /api/v1/experiments/workspace-summary`

**Required action.** Remove the subtraction. Consume backend counts for all six categories, or render “not reported” if a count is absent. Add `UNSUPPORTED` and `MISSING_OR_INELIGIBLE` to the legend and do not count either as stability evidence.

**Governance note.** This is the highest-risk presentation defect in the audit. A fabricated stable count can reverse the meaning of `INCONCLUSIVE`. Failed or ineligible runs must remain excluded from stability evidence and must never be converted into `STABLE`.

---

### 4.3 B. Dataset Explorer and Multisource

#### Finding 6 — Dataset Explorer requires authentication and displays a largely empty workspace

**Status:** `EXPECTED_UNAUTHENTICATED_STATE`

**Verified behavior.**

- `DatasetExplorerView.tsx:140–165` gates dataset info, coverage, and grid-sample queries on `enabled: isAuthenticated`.
- `DatasetExplorerView.tsx:168` renders an authentication panel with an “Authenticate API” action when not signed in.

**Root cause.** The data is tenant-scoped and intentionally unavailable without credentials. The page is not showing a broken dataset; it is showing an auth gate. The screenshot’s “largely empty” impression comes from the gate plus the page’s full chart scaffolding.

**Affected components/endpoints.**

- `DatasetExplorerView.tsx`
- `GET /api/v1/dataset/info`
- `GET /api/v1/dataset/coverage`
- `GET /api/v1/dataset/grid-sample`

**Required action.** Keep the gate. Make it the dominant state: hide or collapse empty chart frames, explain that the cache is public but the query surface is tenant-scoped, and provide a clear sign-in action. Add a test that the chart shells are not presented as “no data.”

**Governance note.** Do not expose tenant data to satisfy a screenshot. Do not label the gate as an empty dataset.

---

#### Finding 7 — Multisource catalog counts require verified empirical provenance

**Status:** `REFERENCE_DATA_NOT_INVESTIGATION_DATA`

**Verified behavior.**

- `MultisourceView.tsx:309–335` renders `SourceCatalogEntry` fields, including depth capability and known limitations, but does not label whether each count is a static reference value or a live tenant query.
- `getSourceCatalog` calls `GET /api/v1/sources/catalog`.
- The static stepper claims 1,826 daily files, ARGO 8,152 QC-accepted levels, 57 profiles, and RAMA/BOBOA counts.
- The local cache contains exactly **1,826 NetCDF files**, matching the reference count.
- The release `data/sources/records/default_tenant` directory contains empirical ARGO/RAMA records, so these are not purely fictional numbers.

**Root cause.** Reference metadata and tenant-bound records share the same visual language. A user cannot tell whether “8,152” is a catalog constant, a cached reference pilot, or the current tenant’s latest ingestion.

**Affected components/endpoints.**

- `MultisourceView.tsx`
- `demonstrationStages.ts`
- `GET /api/v1/sources/catalog`
- `GET /api/v1/sources/datasets`
- `GET /api/v1/sources/datasets/{id}/observations`

**Required action.** Add a provenance field to every count: `source=reference_catalog|tenant_query`, `dataset_id`, `tenant_id`, and `as_of_utc`. Never sum reference and tenant counts. Keep the 1,826 cache count labeled “cache reference.”

**Governance note.** This is a provenance finding, not a claim that the catalog is wrong. The count can be correct and still be misrepresented if its scope is hidden.

---

#### Finding 8 — Geographic Sensor & Grid Overlay appears empty

**Status:** `CONFIRMED_DEFECT`

**Verified behavior.**

- `MultisourceView.tsx:174–218` builds `mapTraces` only from `gridQ.data` and `obsQ.data`.
- The map panel at `MultisourceView.tsx:455–510` always renders `PlotlyChart data={mapTraces}` without a per-panel empty/auth fallback.
- `gridQ` is gated on `isAuthenticated` (`MultisourceView.tsx:65–68`).
- `obsQ` is gated on `isAuthenticated && activeDataset && activeDataset.source_system !== 'noaa_oisst'` (`MultisourceView.tsx:75–79`).
- The page-level auth banner exists (`MultisourceView.tsx:270–282`), but the map panel itself has no equivalent message. The depth panel does have a fallback (`MultisourceView.tsx:518–545`), which highlights the inconsistency.

**Root cause.** The map panel has no explicit state machine. When the grid sample is empty, no dataset is selected, or the user is unauthenticated, Plotly receives an empty trace list and renders a blank coordinate frame. The page-level banner does not explain the individual panel.

**Affected components/endpoints.**

- `MultisourceView.tsx`
- `GET /api/v1/dataset/grid-sample`
- `GET /api/v1/sources/datasets`
- `GET /api/v1/sources/datasets/{id}/observations`

**Required action.** Render explicit panel states: `SIGN IN REQUIRED`, `NO DATASET SELECTED`, `NO OBSERVATIONS RETURNED`, and `OVERLAY READY`. Render the chart only when `mapTraces.length > 0`. Keep the NOAA base grid separate from point overlays so a missing overlay does not blank the entire map.

**Governance note.** An empty map is not evidence of no spatial data. The panel must not imply that the domain is empty.

---

#### Finding 9 — Depth visualization risks implying unsupported depth stability inference

**Status:** `SCIENTIFIC_DISCLOSURE_REQUIRED`

**Verified behavior.**

- `MultisourceView.tsx:222–246` builds `depthTraces` from vertical bins.
- `MultisourceView.tsx:512–545` renders “Vertical Depth Structure (Non-Interpolated Bins)” and plots “Depth-Bin Mean Temp (°C)” against depth.
- The surrounding page reports depth capability and compatibility, and the compatibility panel can show `UNSUPPORTED` (`MultisourceView.tsx:599–605`).
- The canonical capability map marks `depth_regime` as `UNSUPPORTED` (`dimensions.py:202–204`).
- The baseline product is surface-only NOAA OISST.

**Root cause.** The depth panel is descriptive, but its title, axes, and proximity to the stability/compatibility workspace can read as a depth stability result. There is no persistent caption next to the chart saying that depth-regime stability is unsupported and that surface OISST cannot support a depth claim.

**Affected components/endpoints.**

- `MultisourceView.tsx`
- `dimensions.py`
- `GET /api/v1/sources/datasets/{id}/observations`
- `POST /api/v1/sources/compatibility/evaluate`

**Required action.** Add a non-dismissible caption: “Descriptive depth structure from point observations. Depth-regime stability is `UNSUPPORTED`; surface-only OISST cannot support a depth-stability conclusion.” Do not label the panel “stability,” “validation,” or “equivalence.”

**Governance note.** Preserve the distinction: a depth profile is not depth stability evidence.

---

### 4.4 C. Experiment configuration

#### Finding 10 — Representation count mismatch: baseline + seven alternatives vs five standard representations

**Status:** `CONFIRMED_DEFECT`

**Verified behavior.**

- `demonstrationStages.ts:52–59` (step 5) says **“5 Representations (SDR-003)”** and describes four controlled OAT alternatives: REP_1 weekly, REP_2 monthly, REP_3 0.50°, REP_4 1.00°.
- `ConfigureExperimentView.tsx:568` computes **1 Baseline + N Alternatives**, where N is the sum of temporal, spatial, subdomain, and sampling selections.
- `experimentConfig.ts:58–63` defaults are:
  - temporal: `['weekly', 'monthly']` (2);
  - spatial: `[0.50, 1.00]` (2);
  - sampling: `[0.75, 0.50, 0.25]` (3);
  - subdomains: `[]` (0);
  - total: **8 configured representations** (1 baseline + 7 alternatives).
- `DashboardView.tsx:390` labels the overview **“Five Representations Overview.”**
- `GET /api/v1/representations` returns five frozen standard representations.

**Root cause.** Two different suites share the word “representation” without qualification:

1. the **canonical SDR-003 five-representation OAT suite** (baseline + four alternatives); and
2. the **configurable experiment suite**, whose defaults add three sampling-density alternatives, producing eight.

Neither the stepper nor the configure header states which suite it is counting.

**Affected components/endpoints.**

- `demonstrationStages.ts`
- `ConfigureExperimentView.tsx`
- `DashboardView.tsx`
- `GET /api/v1/representations`
- `POST /api/v1/experiments` (configuration payload)

**Required action.** Introduce a single count source and explicit labels:
- “5 standard OAT representations (SDR-003)” for the frozen reference suite;
- “8 configured representations (1 baseline + 7 alternatives)” for the default draft.
Derive both counts from their arrays; never hardcode either.

**Governance note.** The eight configured representations are not eight independent scientific validations. Sampling-density variants are deterministic subsets of the same baseline.

---

#### Finding 11 — Statistical defaults need comparison with canonical methodology

**Status:** `SCIENTIFIC_DISCLOSURE_REQUIRED`

**Verified behavior.** `experimentConfig.ts:49–63` sets:

| Parameter | Default |
|---|---|
| Equivalence margin (PROT) | `0.010 °C/yr` |
| Bootstrap replications (B) | `200` (validated range 10–1,000) |
| Minimum observations per cell | `30` |
| Global PRNG seed | `42` |
| Seasonal diagnostic alpha | `0.01` |
| Seasonal diagnostic bootstraps | `4,999` |
| Seasonal diagnostic seed | `42` |
| Sampling strategy | `stratified_observation` |
| Sampling seed | `42` |

These values match the backend schema and the configure form’s validation ranges. The finding is therefore **not** a value mismatch. It is a disclosure gap: the UI does not say whether these are canonical methodology values, operational defaults, or benchmark settings.

**Root cause.** The form presents statistically consequential parameters as ordinary inputs. It does not distinguish:
- the canonical 5-year benchmark configuration;
- the interface’s operational defaults; and
- user-modified inference settings.

**Affected components/endpoints.**

- `ConfigureExperimentView.tsx`
- `experimentConfig.ts`
- `POST /api/v1/experiments`

**Required action.** Add a methodology note above the statistical section: defaults are operational interface defaults validated by the backend schema; they are not a claim of canonical benchmark equivalence; changing PROT, B, N_min, alpha, or seeds changes the inference. Preserve the values.

**Governance note.** Do not “align” the defaults to a benchmark by changing code without scientific approval. The audit found no default-value defect.

---

#### Finding 12 — Method A and Method B restrictions require accurate explanation

**Status:** `SCIENTIFIC_DISCLOSURE_REQUIRED`

**Verified behavior.**

- `ConfigureExperimentView.tsx:573–575` says only: “Method A (`se_choice="auto"`) evaluates equivalence within ±PROT; Method B remains restricted cleanly when sampling density is active.”
- `method_b_contract.py:24–31` defines **seven binding clauses**:
  1. identical source provenance;
  2. identical daily observations;
  3. deterministic linear temporal aggregation;
  4. zero independent sensor noise;
  5. sufficient calendar overlap;
  6. compatible missing-data rules;
  7. valid bootstrap support.
- The contract rejects a comparison if any clause fails and records the failed clauses and fallback reason.

**Root cause.** The one-line UI statement mentions only the sampling-density trigger. It omits the other six clauses and the fact that Method B is a **production applicability contract**, not a general cross-cadence option. A reader could conclude that Method B is available for any non-sampling comparison.

**Affected components/endpoints.**

- `ConfigureExperimentView.tsx`
- `method_b_contract.py`
- `POST /api/v1/experiments`
- experiment results’ uncertainty-method metadata

**Required action.** Replace the one-liner with a compact, expandable seven-clause disclosure. State that failure of any clause forces the documented fallback and that the fallback is not equivalent to Method B. Surface the selected uncertainty method and failed clauses in results.

**Governance note.** Do not describe Method B as “restricted only when sampling density is active.” That is materially incomplete.

---

#### Finding 13 — Sampling alternatives need clear deterministic and independent execution semantics

**Status:** `SCIENTIFIC_DISCLOSURE_REQUIRED`

**Verified behavior.**

- `sampling.py:53–57` defines three strategies:
  - `stratified_observation`: per-timestep deterministic selection of valid ocean cells;
  - `spatial_pixel`: deterministic subset of eligible ocean cells across all dates;
  - `temporal_random`: deterministic subset of valid dates across all ocean cells.
- `sampling.py:107–131` uses `np.random.Generator(np.random.PCG64(...))` and `rng.choice(..., replace=False)` for all three strategies.
- The seed is recorded in output attributes (`sampling_strategy`, `sampling_seed`).
- `ConfigureExperimentView.tsx:694–713` exposes strategy and seed inputs but does not explain the sampling unit or the non-independence of derived representations.

**Root cause.** The UI labels the alternatives as “Sampling Density” without stating:
- the same density + seed produces the same retained observations;
- the three strategies sample different units (cells per timestep, cells across dates, or dates);
- the resulting representations are deterministic subsets of the same baseline, not independent observational evidence.

**Affected components/endpoints.**

- `sampling.py`
- `ConfigureExperimentView.tsx`
- `POST /api/v1/experiments`

**Required action.** Add a deterministic-sampling disclosure next to the strategy controls: PRNG, seed, no replacement, sampling unit, and “derived from the same baseline; not independent evidence.” Link the sampling density alternatives to the Method B restriction.

**Governance note.** Determinism is not independence. Do not present three sampling densities as three independent validations.

---

#### Finding 14 — Nested spatial subdomain constraints and selection behavior require verification

**Status:** `NEEDS_RUNTIME_VERIFICATION`

**Verified behavior.**

- `experimentConfig.ts:66–84` validates that a subdomain is strictly nested within the baseline domain; `:126–138` validates latitude/longitude bounds and the 0.25° minimum span; `:184–200` rejects duplicates and non-0.25° multiples.
- `normalizer.py:341–352` returns `INELIGIBLE_DOMAIN` when spatial support is incompatible or when a nested bounding box is not explicitly registered as `spatial_subdomain`.
- `tests/orchestration/test_spatial_subdomain_e2e.py` exercises a nested subdomain end to end, including persistence, `dimension_role == "spatial_subdomain"`, `support_relationship == "nested_subdomain"`, and provenance-identical replay.

**What remains unverified.** The release UI’s actual add/remove/nested-selection behavior in a browser, including:
- whether the form communicates the nested relationship clearly;
- whether a backend `INELIGIBLE_DOMAIN` response is surfaced as a field-level error;
- whether removing a baseline or editing bounds invalidates existing subdomains correctly;
- whether the default empty subdomain list behaves correctly at all viewports.

**Affected components/endpoints.**

- `ConfigureExperimentView.tsx`
- `experimentConfig.ts`
- `normalizer.py`
- `POST /api/v1/experiments`

**Required action.** Run a release-build browser pass with nested, overlapping, duplicate, out-of-bounds, and non-grid-aligned subdomains. Capture the request payload and the rendered error. Add a frontend integration test for `INELIGIBLE_DOMAIN`.

**Governance note.** The backend contract is present; this finding is about proving the UI respects it, not about inventing a new constraint.

---

#### Finding 15 — Multisource and inferential scope disclosures require consistent application

**Status:** `SCIENTIFIC_DISCLOSURE_REQUIRED`

**Verified behavior.** The same scientific scope is described differently across surfaces:

| Surface | Current message | Problem |
|---|---|---|
| Dashboard | “Supported Dimensions: Spatial, Temporal, Sampling” | Omits four canonical dimensions. |
| Stepper step 10 | “Empirical Multisource Integration” + static counts | Implies integrated empirical evidence. |
| Stepper step 11 | `+0.0729 °C` with `UNSUPPORTED TOST` | The number is prominent; the limitation is a suffix. |
| Configure | Method B restricted only by sampling density | Omits six contract clauses. |
| Multisource depth panel | Depth profile chart | No persistent “descriptive only” caption. |
| Workbench capability guide | Seven dimensions with executable/partial/unsupported/schema-only | Correct, but isolated from the other surfaces. |

**Root cause.** Disclosure text is copied into individual components instead of coming from one shared scientific-scope component or metadata source.

**Affected components/endpoints.** All findings 2, 3, 7, 9, 11–13; shared frontend presentation layer.

**Required action.** Create one shared `ScientificScopeDisclosure` (or equivalent) driven by canonical metadata, and use it on dashboard, stepper, multisource, configure, and analysis pages. The disclosure must state: overall `INCONCLUSIVE`; 4/7 executable; temporal window partial; depth unsupported; source composition schema-only; cross-sensor TOST `UNSUPPORTED`; sampling alternatives are deterministic subsets, not independent evidence.

**Governance note.** Consistency is not cosmetic. A limitation shown on one page and omitted on another changes the scientific meaning of the product.

---

### 4.5 D. Execution and analysis pages

#### Finding 16 — Execution Monitor displays no selected experiment and no registered baseline

**Status:** `EXPECTED_EMPTY_STATE`

**Verified behavior.**

- `ExecutionMonitorView.tsx:143` renders “No Experiment Selected for Monitoring” when no experiment is selected.
- The monitor route depends on `exp` in the URL. Without it, there is no run to monitor.
- The lifecycle stage labels include “Baseline representation” and “Baseline analysis” (`ExecutionMonitorView.tsx:330–331`), but those stages exist only after an experiment is launched.

**Root cause.** The page is correctly empty. There is no selected experiment, so there is no registered baseline and no lifecycle event to display.

**Affected components/endpoints.**

- `ExecutionMonitorView.tsx`
- `GET /api/v1/experiments/{id}/status`
- `GET /api/v1/experiments/{id}/events`

**Required action.** Preserve the empty state. Add guidance: “Select an experiment from Experiments or launch a configured experiment; the baseline appears after execution starts.” Distinguish “no experiment selected” from “experiment selected but baseline not yet registered.”

**Governance note.** Do not pre-populate a baseline from the reference guide. A baseline is an execution artifact, not a static label.

---

#### Finding 17 — Representations page displays baseline metrics while its analysis panel says no experiment is selected

**Status:** `REFERENCE_DATA_NOT_INVESTIGATION_DATA`

**Verified behavior.**

- `RepresentationsView.tsx:57–62` returns “No Experiment Selected” when `experimentId` is null.
- The baseline metrics visible in the screenshot come from the persistent stepper’s reference guide:
  - `demonstrationStages.ts:43–49` — baseline `+0.08074 °C/yr`, HAC SE `0.02540`, `p = 0.0015`;
  - `DemonstrationStepper.tsx:96–100` — the key-metric pill is `hidden xl:flex`, so it is visible on wide screens;
  - `DemonstrationStepper.tsx:172` — the hardcoded `shortSummary` is always rendered.

**Root cause.** The page body is correct. The problem is that the stepper’s reference-guide content sits visually inside the analysis page and is not labeled strongly enough as “5Y Reference Guide.” At wide viewports, a reference metric can be mistaken for the page’s result.

**Affected components/endpoints.**

- `DemonstrationStepper.tsx`
- `demonstrationStages.ts`
- `RepresentationsView.tsx`
- `GET /api/v1/experiments/{id}/results`

**Required action.** Keep the page empty state. Make reference data visually distinct: a persistent “REFERENCE GUIDE — NOT CURRENT EXPERIMENT” band, a different surface treatment, and no reference metric rendered inside an analysis card when no experiment is selected. Add a test that no stepper reference number is exposed as page data.

**Governance note.** Reference values are allowed; mislabeling them as investigation data is not.

---

#### Finding 18 — Stability Analysis displays summary counts while the detailed panel says no experiment is selected

**Status:** `REFERENCE_DATA_NOT_INVESTIGATION_DATA`

**Verified behavior.**

- `StabilityAnalysisView.tsx:48–52` returns “No Experiment Selected” when no experiment is selected.
- The summary counts in the screenshot come from the stepper reference guide:
  - `demonstrationStages.ts:70–76` — “TOST against PROT = ±0.010 °C/yr: Spatial grids (paired SE) are STABLE; temporal aggregations (Method A independent SE) are INCONCLUSIVE. 0 reversals.”
  - `keyMetric: '2 STABLE • 2 INCONCLUSIVE • 0 REVERSALS'`.
- These are static values, not counts computed from the selected experiment.

**Root cause.** Same as Finding 17: reference-guide summary data is displayed in the persistent stepper while the page body correctly reports that no experiment is selected.

**Affected components/endpoints.**

- `DemonstrationStepper.tsx`
- `demonstrationStages.ts`
- `StabilityAnalysisView.tsx`
- `GET /api/v1/experiments/{id}/results`

**Required action.** Separate reference summary from live summary. If no experiment is selected, show only the reference-guide label and a link to the reference pilot; do not place the reference counts beside the “No Experiment Selected” panel as if they were the page’s result.

**Governance note.** Static reference counts must not be used to satisfy a stability query. The live page must show backend counts or nothing.

---

#### Finding 19 — Attribution, Interpretation and Provenance display reference summaries without a selected investigation

**Status:** `REFERENCE_DATA_NOT_INVESTIGATION_DATA`

**Verified behavior.**

- `AttributionView.tsx:42–46`, `InterpretationView.tsx:46–50`, and `ProvenanceView.tsx:82–84` all return or disable their content when no experiment/investigation is selected.
- The reference summaries are again in the stepper:
  - step 8: `RSI = 0.5996 (SDR-008 Option A, Prov. Band)`;
  - step 9: `Temporal 98.2% • Spatial 1.8% (OAT Ref)`;
  - step 12: “Sections A to H Synthesized”;
  - step 13: “Replay Ledger Audited (< 1e-12 Target)”.
- `RSI = 0.5996` is the four-score mean, not the canonical governance RSI (`0.5959143907173985`). See §6.

**Root cause.** The stepper presents hardcoded reference summaries continuously, including on pages that have no selected experiment. The pages themselves are correct. The semantic boundary between “reference guide” and “investigation result” is missing.

**Affected components/endpoints.**

- `DemonstrationStepper.tsx`
- `demonstrationStages.ts`
- `AttributionView.tsx`
- `InterpretationView.tsx`
- `ProvenanceView.tsx`
- `GET /api/v1/experiments/{id}/results`
- `GET /api/v1/experiments/{id}/provenance`
- `GET /api/v1/experiments/{id}/report`

**Required action.** Apply the same reference/live separation as Findings 17–18. In addition, correct the RSI label: never call `0.5996` the canonical RSI. Show it as “four-score mean” if it is shown at all, and show the canonical provisional RSI separately.

**Governance note.** This is where a presentation defect becomes a governance defect. The canonical RSI and the four-score mean must remain distinguishable everywhere.

---

### 4.6 E. Workflow navigation

#### Finding 20 — Step dropdown positioning, clipping and visual alignment problems

**Status:** `NEEDS_RUNTIME_VERIFICATION`

**Verified behavior.**

- The step selector is a native `<select>` at `DemonstrationStepper.tsx:121–135`, with long option labels (`{step}. {title}`).
- It sits inside a flex container with `flex-wrap`, `xl:flex-nowrap`, and the select uses `min-w-0 max-w-full`.
- There is no custom absolutely positioned dropdown, no `overflow` clipping container around the select, and no application-level z-index code for the popup.
- The native popup is rendered by the browser/OS, so application CSS cannot fully control its placement.

**Root cause.** Static inspection does not reveal an application-level clipping or positioning bug. The reported visual problem may be:
- native select popup behavior at a particular OS/browser/zoom;
- the select being compressed in the flex row;
- long labels truncating;
- the stepper’s responsive layout.

**Affected components/endpoints.**

- `DemonstrationStepper.tsx`
- `Navigation.tsx` (layout context only)
- No backend endpoint.

**Required action.** Reproduce at 1024, 1280, 1440, and 1920 px in the release build. Capture the select’s bounding box, computed width, overflow, and the open popup. If the issue is native popup rendering, do not replace it with a custom dropdown without an accessibility review. If it is width/layout, fix the flex sizing and test long titles.

**Governance note.** None. This is a visual/runtime finding.

---

#### Finding 21 — Previous and Next buttons behave inconsistently

**Status:** `CONFIRMED_DEFECT`

**Verified behavior.**

- `DemonstrationStepper.tsx:42–55`:
  - `handlePrev` calls `onSelectStage(nextStage.step)` and then `onNavigateTab(nextStage.tab)`;
  - `handleNext` does the same.
- `App.tsx:379–380` wires `onSelectStage` to `setCurrentStage` and `onNavigateTab` to `handleTabChange`.
- `App.tsx:227–232` `handleTabChange` calls `navigateState(tab, activeExperimentId)`.
- `App.tsx:210–224` `navigateState` calls:
  - `setActiveTabState(nextTab)`;
  - `setCurrentStage(TAB_TO_STAGE[nextTab] ?? 1)`;
  - `writeUrlState(...)`.

Because React batches the two state updates, the second `setCurrentStage` wins. The requested step is overwritten by the target tab’s canonical stage.

**Deterministic transition matrix (release code):**

| Transition | Target tab | `TAB_TO_STAGE[target]` | Result |
|---|---|---:|---|
| 1 → 2 | `dashboard` | 1 | **Fails**: stays 1 |
| 2 → 3 | `dataset` | 3 | Passes |
| 3 → 4 | `representations` | 4 | Passes |
| 4 → 5 | `representations` | 4 | **Fails**: stays 4 |
| 5 → 6 | `representations` | 4 | **Fails**: stays 4 |
| 6 → 7 | `stability` | 7 | Passes |
| 7 → 8 | `attribution` | 8 | Passes |
| 8 → 9 | `attribution` | 8 | **Fails**: stays 8 |
| 9 → 10 | `sources` | 10 | Passes |
| 10 → 11 | `sources` | 10 | **Fails**: stays 10 |
| 11 → 12 | `interpretation` | 12 | Passes |
| 12 → 13 | `provenance` | 13 | Passes |

The same invariant applies in reverse: any target step that is not the first step mapped to its tab is overwritten. For example, 12 → 11 targets `sources`, whose mapped stage is 10; 7 → 6 targets `representations`, whose mapped stage is 4; 3 → 2 targets `dashboard`, whose mapped stage is 1.

> The screenshot review reported additional reverse-direction anomalies from the earlier `main` build. Phase 4 re-executed the complete matrix against release `26c7560` on 2026-12-14: all 13 direct URLs, forward/reverse traversal, browser back/forward, refresh, legacy and conflicting URLs, shared-step banners, and workspace Resume passed in `workflow_navigation.spec.ts` (9/9). The static contract below remains the root-cause explanation.

**Root cause.** The stepper has a two-callback contract, but the second callback is a full navigation operation that recomputes the stage. There is no single atomic “go to step” operation.

**Affected components/endpoints.**

- `DemonstrationStepper.tsx`
- `App.tsx`
- No backend endpoint.

**Required action.** Replace the two callbacks with one `onNavigateStep(step)` that:
1. validates the step;
2. resolves the tab from the step;
3. sets tab, step, experiment, and investigation in one state update;
4. writes one URL/history entry.

Keep the tab strip as a separate workspace navigation path that resolves to the tab’s canonical first step.

**Governance note.** None directly, but a broken step sequence makes the scientific workflow unreproducible in the UI.

---

#### Finding 22 — Workflow page order and progress indicators disagree

**Status:** `CONFIRMED_DEFECT`

**Verified behavior.**

- The 13-step order is defined in `demonstrationStages.ts:12–132`.
- The 14 workspace tabs are defined in `Navigation.tsx:61–75` in this order:
  1. Overview
  2. Dataset Explorer
  3. Multisource
  4. Experiments
  5. Configure Experiment
  6. Execution Monitor
  7. Representations
  8. Stability Analysis
  9. Attribution
  10. Interpretation
  11. Provenance
  12. Reports
  13. Research Workbench
  14. Evaluation
- `TAB_TO_STAGE` maps multiple steps to one tab:
  - `dashboard` → 1 (steps 1 and 2);
  - `representations` → 4 (steps 4, 5, 6);
  - `attribution` → 8 (steps 8, 9);
  - `sources` → 10 (steps 10, 11);
  - `experiments`, `configure`, `monitor` → 2 (no unique step);
  - `reports` → 12; `workbench` → 13; `evaluation` → 13 (no unique step).
- The stepper always displays `STEP {activeStage.step} OF 13` (`DemonstrationStepper.tsx:84–86`), but the stage is derived from the tab.
- The tab order places Multisource (steps 10–11) at position 3, before Representations (steps 4–6) at position 7. It also inserts Experiments/Configure/Monitor between Dataset and Representations, although those tabs have no distinct workflow step.

**Root cause.** There are two legitimate navigation models (workspace tabs and scientific workflow) but the UI presents them as one ordered sequence. `TAB_TO_STAGE` is a lossy adapter from a 13-step model to a 14-tab model. The progress indicator is therefore not a progress indicator for the visible tab order.

**Affected components/endpoints.**

- `Navigation.tsx`
- `demonstrationStages.ts`
- `App.tsx` (`TAB_TO_STAGE`)
- `DemonstrationStepper.tsx`

**Required action.** Pick one of two coherent models:
1. **Workflow-first:** `step` is the source of truth; the tab is derived; the tab strip is labeled “Workspace” and does not claim workflow order.
2. **Workspace-first:** the tab is the source of truth; the stepper is a reference guide, not a progress indicator.

The smallest correction is workflow-first with a `step` URL parameter and a derived tab, while keeping the other workspace tabs available as non-step surfaces. Do not reorder tabs without a product decision.

**Governance note.** A progress indicator that resets when the user changes tabs misrepresents completion of the scientific workflow.

---

#### Finding 23 — Dropdown selection, page content, navigation and browser history are not consistently synchronized

**Status:** `CONFIRMED_DEFECT`

**Verified behavior.**

- `App.tsx:103–121` `parseUrlState` reads only `tab`, `exp`, and `inv`; it does not read `step`.
- `App.tsx:123–147` `writeUrlState` writes only `tab`, `exp`, and `inv`; it does not write `step`.
- `App.tsx:199–207` `popstate` restores tab, experiment, and investigation, then sets `currentStage = TAB_TO_STAGE[parsed.tab] ?? 1`.
- `handleJump` (`DemonstrationStepper.tsx:57–64`) calls `onSelectStage` then `onNavigateTab`, so the stage is overwritten exactly like Next/Prev.
- Refresh constructs the app from `parseUrlState`; the step is lost and reconstructed from the tab.
- Invalid `step` values are not parsed at all, so there is no validation/recovery path.

**Root cause.** The URL schema is tab-centric, not step-centric. Browser history stores workspace navigation, while the stepper displays workflow progress. The two cannot stay synchronized because only one of them is persisted.

**Affected components/endpoints.**

- `App.tsx`
- `DemonstrationStepper.tsx`
- `Navigation.tsx`
- No backend endpoint.

**Required action.** Add `step` to the URL contract:
- `?tab=<tab>&step=<1..13>&exp=<id>&inv=<id>`;
- validate `step` against `DEMONSTRATION_STAGES`;
- derive `tab` from `step` in workflow mode;
- on `popstate`, restore the step directly;
- on invalid step, recover to the nearest valid step of the tab and replace the URL;
- preserve `exp`/`inv` across step changes;
- add refresh and back/forward tests.

**Governance note.** Reproducibility requires that a copied URL reopen the same workflow step and investigation. A tab-only URL cannot do that.

---

## 5. Shared Architectural Root Causes

### 5.1 Two navigation models, one lossy adapter

`DEMONSTRATION_STAGES` (13 steps) and `Navigation.tsx` (14 tabs) are both treated as navigation sources of truth. `TAB_TO_STAGE` collapses many steps into one tab and has no inverse that can distinguish steps 1/2, 4/5/6, 8/9, or 10/11. Every symptom in Findings 21–23 follows from this.

**Smallest correction:** make **step** the source of truth for the workflow, derive the tab from the step, and keep the other workspace tabs as explicit non-step surfaces. Do not add a second navigation infrastructure.

### 5.2 Step state is derived, not stored

`currentStage` is initialized from the tab and reset from the tab on every `navigateState` and `popstate`. It is not an independent state variable with its own URL/history contract. The stepper therefore cannot own the current step.

### 5.3 Two-callback stepper contract

`onSelectStage` + `onNavigateTab` allows the second callback to overwrite the first. A single atomic `onNavigateStep` removes the race by construction.

### 5.4 Reference guide conflated with live investigation

`DemonstrationStepper` always renders `activeStage.shortSummary` and (at `xl`) `activeStage.keyMetric`. These are hardcoded 5-year reference values. The analysis pages correctly return “No Experiment Selected,” but the persistent stepper keeps reference numbers on screen. The result is a visual hybrid that looks like a live result.

### 5.5 Hardcoded scientific copy instead of canonical metadata

The dashboard hardcodes three dimensions; the stepper hardcodes pilot counts and RSI; the depth panel lacks a capability disclaimer. The canonical metadata already exists in `dimensions.py`, `comparator.py`, and the capability endpoint. The UI is duplicating and drifting from it.

### 5.6 Legacy stability taxonomy in the presentation layer

The backend has six comparison categories; the dashboard has four. The subtraction fallback turns “unknown/unsupported” into “stable.” This is a semantic corruption, not a styling issue.

### 5.7 Auth gating without auth-aware empty states

Queries are correctly disabled without credentials, but the components render generic empty/error copy. “Not loaded” and “No experiments recorded yet” are both wrong for an unauthenticated session.

### 5.8 Local Workbench state is not keyed by investigation

`ResearchWorkbenchView` holds `selectedAltIds`, `inspectedRun`, `replayRes`, `genSummary`, and `exportNotice` in local state. `selectInvestigation` clears them, but a browser back/forward prop change does not call `selectInvestigation`. A stale analysis can therefore survive an investigation switch. This is adjacent to Finding 23 and must be fixed in the same phase.

### 5.9 Release database/schema mismatch

The release database lacks the controlled-investigation tables that the Workbench and orchestration endpoints expect. The `main` database has the tables but zero rows. This is a deployment/migration concern, not a UI fix. Running the release backend against the release DB may fail Workbench/orchestration endpoints.

---

## 6. Scientific Governance Risks

The audit found no evidence that the scientific engine’s canonical results were changed. The risks are presentation and provenance risks.

| Risk | Affected findings | Required guardrail |
|---|---|---|
| UI labels the four-score mean `0.5996` as “RSI” | 5, 18, 19 | Show canonical RSI `0.5959143907173985` and four-score mean `0.5995581764290283` as distinct quantities. Never relabel the mean as canonical. The canonical RSI is not reproducible from the four committed scores; this remains an unresolved governance discrepancy. |
| Stable count fabricated by subtraction | 5 | Remove `4 - inconclusive - unstable - reversal`. Use backend counts for all six categories. `UNSUPPORTED` and `MISSING_OR_INELIGIBLE` are not stable. |
| `UNSUPPORTED` collapsed into `INCONCLUSIVE` | 5, 9, 15 | Keep the six-category taxonomy. `UNSUPPORTED` must remain visually and semantically distinct. |
| Failed/ineligible runs counted as evidence | 4, 5 | Exclude failed/ineligible comparisons from stability evidence. The DB contains 105 `FAILED` experiments; they must not inflate stability. |
| Depth profile read as depth-stability evidence | 9, 15 | Persistent caption: depth regime `UNSUPPORTED`; surface OISST cannot support depth stability. |
| Static multisource counts read as current empirical integration | 2, 7, 15 | Label `REFERENCE PILOT` vs `THIS TENANT`; do not sum; state cross-sensor TOST `UNSUPPORTED`. |
| Sampling alternatives read as independent validations | 10, 13 | State that sampling densities are deterministic subsets of the same baseline, not independent evidence. |
| Method B under-disclosed | 12, 15 | Show all seven clauses and the fallback; do not imply Method B is generally available. |
| Capability surface overstated | 3, 15 | Show 4/7 executable; temporal window partial; depth unsupported; source composition schema-only. |
| Overall status implied to be validated | 1, 5, 19 | Preserve `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`. No UI change may upgrade these. |

### 6.1 Canonical values that must not drift

| Quantity | Canonical value | UI rule |
|---|---|---|
| Overall classification | `INCONCLUSIVE` | Must remain visible and unchanged. |
| Calibration | `CALIBRATION_NOT_ACCEPTED` | Must not be presented as accepted. |
| Scientifically validated | `0` | Must not be incremented by presentation changes. |
| Canonical provisional RSI | `0.5959143907173985` | Must be labeled canonical provisional. |
| Four-score mean | `0.5995581764290283` | May be shown only as the four-score mean, never as canonical RSI. |
| Baseline regional trend | `0.08073837867954062 °C/year` | Must match the governance record. |

---

## 7. Navigation Architecture and Canonical 13-Step Mapping

### 7.1 Source of truth

- **Canonical workflow steps:** `frontend/src/components/demonstrationStages.ts` → `DEMONSTRATION_STAGES`.
- **Canonical workspace tabs:** `frontend/src/components/Navigation.tsx` → `navItems`.
- **Current lossy adapter:** `frontend/src/App.tsx` → `TAB_TO_STAGE`.

The recommended correction is to make `DEMONSTRATION_STAGES` the source of truth for workflow navigation and derive a `STEP_TO_TAB` map from it. The tab strip remains the workspace navigation and must not claim to be the workflow order.

### 7.2 Canonical 13-step map

| Step | Workflow name | Route/component | Navigation order |
|---:|---|---|---|
| 1 | Project Framing & Research Question | `?tab=dashboard&step=1` → `DashboardView` | Step 1 of 13; Overview tab 1 of 14 |
| 2 | Study Definition & Domain Horizon | `?tab=dashboard&step=2` → `DashboardView` | Step 2 of 13; Overview tab 1 of 14 |
| 3 | Physical Production NetCDF Archive | `?tab=dataset&step=3` → `DatasetExplorerView` | Step 3 of 13; Dataset Explorer tab 2 of 14 |
| 4 | Observational Finding Formulation | `?tab=representations&step=4` → `RepresentationsView` | Step 4 of 13; Representations tab 7 of 14 |
| 5 | Controlled Alternative Representations | `?tab=representations&step=5` → `RepresentationsView` | Step 5 of 13; Representations tab 7 of 14 |
| 6 | Re-estimation Matrix Across Representations | `?tab=representations&step=6` → `RepresentationsView` | Step 6 of 13; Representations tab 7 of 14 |
| 7 | TOST Stability Analysis (Equivalence) | `?tab=stability&step=7` → `StabilityAnalysisView` | Step 7 of 13; Stability Analysis tab 8 of 14 |
| 8 | Representation Sensitivity Index (Option A) | `?tab=attribution&step=8` → `AttributionView` | Step 8 of 13; Attribution tab 9 of 14 |
| 9 | Multidimensional Variance Attribution | `?tab=attribution&step=9` → `AttributionView` | Step 9 of 13; Attribution tab 9 of 14 |
| 10 | Empirical Multisource Integration | `?tab=sources&step=10` → `MultisourceView` | Step 10 of 13; Multisource tab 3 of 14 |
| 11 | Descriptive Colocation Diagnostic | `?tab=sources&step=11` → `MultisourceView` | Step 11 of 13; Multisource tab 3 of 14 |
| 12 | In-Depth Researcher Interpretation | `?tab=interpretation&step=12` → `InterpretationView` | Step 12 of 13; Interpretation tab 10 of 14 |
| 13 | Provenance Audit & Replay Verification | `?tab=provenance&step=13` → `ProvenanceView` | Step 13 of 13; Provenance tab 11 of 14 |

### 7.3 Current tab-to-stage adapter

| Tab | `TAB_TO_STAGE` | Steps sharing the tab |
|---|---:|---|
| `dashboard` | 1 | 1, 2 |
| `dataset` | 3 | 3 |
| `sources` | 10 | 10, 11 |
| `experiments` | 2 | none uniquely |
| `configure` | 2 | none uniquely |
| `monitor` | 2 | none uniquely |
| `representations` | 4 | 4, 5, 6 |
| `stability` | 7 | 7 |
| `attribution` | 8 | 8, 9 |
| `interpretation` | 12 | 12 |
| `provenance` | 13 | 13 |
| `reports` | 12 | none uniquely |
| `workbench` | 13 | none uniquely |
| `evaluation` | 13 | none uniquely |

### 7.4 Required navigation contract

1. `step` is a first-class URL parameter and state value.
2. `step` validates against `DEMONSTRATION_STAGES`; invalid values recover to the tab’s canonical first step.
3. `tab` is derived from `step` for workflow navigation.
4. The stepper calls one `onNavigateStep(step)`; it never calls a separate tab navigation.
5. Browser back/forward restores the step, experiment, and investigation.
6. Refresh preserves the step, experiment, and investigation.
7. The tab strip may navigate to a tab; it selects that tab’s canonical first step and labels itself as workspace navigation.
8. No stale Workbench analysis state survives an investigation switch.

---

## 8. Required Fixes Grouped by Dependency

Fixes are ordered so that navigation and shared state are corrected before page-level presentation. Each fix has an ID used by the regression-test plan in §9.

### Group 0 — Governance baseline and safety (no behavior change)

| Fix ID | Fix | Findings | Depends on |
|---|---|---|---|
| `G0-1` | Freeze canonical values in a shared read-only constants module used by UI copy and tests: `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, RSI `0.5959143907173985`, four-score mean `0.5995581764290283`. | 5, 19 | None |
| `G0-2` | Record the current release DB schema gap (no controlled-investigation tables) as a deployment prerequisite; do not migrate during UI work. | 4, 23 | None |
| `G0-3` | Capture a release-build baseline of the 13-step transitions, URL behavior, and viewports before code changes. | 20–23 | Release build running |

### Group 1 — Navigation core

| Fix ID | Fix | Findings | Depends on |
|---|---|---|---|
| `N1-1` | Introduce `step` in `parseUrlState` / `writeUrlState` and app state; validate against `DEMONSTRATION_STAGES`. | 23 | G0-3 |
| `N1-2` | Add `STEP_TO_TAB` derived from `DEMONSTRATION_STAGES`; replace ad-hoc stage derivation. | 22, 23 | N1-1 |
| `N1-3` | Replace `onSelectStage` + `onNavigateTab` with one atomic `onNavigateStep(step)` that updates tab, step, experiment, and investigation once. | 21, 23 | N1-2 |
| `N1-4` | Make `popstate` restore `step` directly; make refresh reconstruct from `step`; recover invalid steps deterministically. | 23 | N1-1, N1-3 |
| `N1-5` | Make the progress indicator and dropdown consume the same canonical step array and step state. | 22, 23 | N1-2 |
| `N1-6` | Make tab clicks select the tab’s canonical first step and label the tab strip as workspace navigation, not workflow progress. | 22 | N1-2 |
| `N1-7` | Resolve Finding 20 layout at defined viewports; keep the native select unless an accessible custom control is justified. | 20 | G0-3 |

### Group 2 — Shared selection and Workbench state

| Fix ID | Fix | Findings | Depends on |
|---|---|---|---|
| `S2-1` | Clear Workbench local state on `investigationId` prop change (or key the body by investigation). | 23, 19 | N1-4 |
| `S2-2` | Add a shared auth-aware query state component: `SIGNED_OUT`, `LOADING`, `EMPTY`, `ERROR`, `READY`. | 1, 4, 6, 8 | None |
| `S2-3` | Distinguish experiments from controlled investigations in dashboard copy and counts. | 4 | S2-2, G0-2 |
| `S2-4` | Add per-panel empty/auth states to Dataset Explorer and Multisource; never render an empty Plotly frame as data. | 6, 8 | S2-2 |

### Group 3 — Scientific presentation and disclosure

| Fix ID | Fix | Findings | Depends on |
|---|---|---|---|
| `P3-1` | Derive dashboard capability display from `dimensions.py` / capability endpoint; show 4/7 executable plus partial/unsupported/schema-only. | 3, 15 | None |
| `P3-2` | Replace stable-count subtraction with backend six-category counts; add `UNSUPPORTED` and `MISSING_OR_INELIGIBLE` to legend. | 5 | None |
| `P3-3` | Separate reference guide from live investigation in the stepper: persistent reference label, no reference metric inside an empty analysis panel. | 17, 18, 19 | N1-3 |
| `P3-4` | Correct RSI labeling: canonical provisional RSI vs four-score mean; never call `0.5996` canonical RSI. | 5, 19 | G0-1, P3-3 |
| `P3-5` | Add multisource provenance badges (`REFERENCE PILOT` vs `THIS TENANT`) and dataset/tenant/as-of metadata. | 2, 7 | S2-4 |
| `P3-6` | Add depth-profile disclosure: descriptive only; depth regime `UNSUPPORTED`; surface OISST cannot support depth stability. | 9, 15 | None |
| `P3-7` | Add Method A/B seven-clause disclosure and surface the selected uncertainty method/failed clauses in results. | 12, 15 | None |
| `P3-8` | Add deterministic sampling semantics: PRNG, seed, no replacement, sampling unit, non-independence. | 13, 15 | None |
| `P3-9` | Add statistical-default methodology note; do not change values. | 11, 15 | None |
| `P3-10` | Add one shared `ScientificScopeDisclosure` used across dashboard, stepper, multisource, configure, and analysis pages. | 15 | P3-1…P3-9 |
| `P3-11` | Make representation counts explicit: 5 standard OAT vs 8 configured defaults; derive both from arrays. | 10 | P3-10 |

#### Phase 3 delivery status (verified 2026-12-14)

This audit remains the Phase 1 implementation map. Certification and full evidence live in `docs/validation/UI_WORKFLOW_PHASE3_DELIVERY.md`. Verified status:

| Fix | Status | Evidence / limitation |
|---|---|---|
| `P3-1` | **DELIVERED** | Canonical capability metadata drives `4 of 7 fully executable` plus partial/unsupported/schema-only; compact surfaces name the three degraded dimensions; fallback and loading states are labelled. Component tests + production browser. |
| `P3-2` | **DELIVERED** | Six categories rendered and counted; failed/ineligible excluded from stability evidence; six-category legends on Dashboard and Stability. Component tests + production browser. |
| `P3-3` | **DELIVERED** | Stepper is a labelled reference guide; live panels never borrow reference metrics. Component test + production browser. |
| `P3-4` | **DELIVERED** | Canonical RSI and four-score mean separated; experiment/report/persisted sources labelled. Component tests + production browser. |
| `P3-5` | **PARTIAL** | Tenant scope and NOAA separation disclosed, but per-record badges and as-of metadata are absent from the API/schema and were not invented. |
| `P3-6` | **DELIVERED** | Depth regime `UNSUPPORTED`; multisource depth panel marked descriptive only. Component tests. |
| `P3-7` | **DELIVERED** | Method A/B seven clauses plus per-comparison selected/permitted/failed clauses. Component test + code inspection. |
| `P3-8` | **DELIVERED** | `PCG64`, seed `42`, `replace=False`, deterministic subsets are not independent evidence. Component test + production browser. |
| `P3-9` | **DELIVERED** | Statistical defaults disclosed unchanged. Component test. |
| `P3-10` | **DELIVERED** | Shared disclosure on 11 page surfaces, including empty/loading states where applicable. Component tests + production browser subset. |
| `P3-11` | **DELIVERED** | 5 standard / 8 configured counts derived from arrays and displayed with executed/completed counts. Component test + production browser. |

**Verification recorded for this status (second hardening pass, 2026-12-14):** focused Phase 3 suite 28/28 (8.45 s); full frontend suite 185/185 across 17 files (144.24 s); `tsc` exit 0; `oxlint` exit 0 with 4 pre-existing warnings; production build exit 0; Phase 3 Playwright 1/1 across 320/390/1024/1280/1440/1920 px and 8 tabs; release DB schema v7 with SHA-256 unchanged before and after verification. Phase 4 (`R4-1`…`R4-6`) final re-verification is recorded below: 39/39 synthetic E2E, 185/185 Vitest, and a genuine 768 px Execution Monitor overflow found and fixed. See `UI_WORKFLOW_PHASE4_FINAL_VERIFICATION.md`.

### Group 4 — Runtime verification and release gate

| Fix ID | Fix | Findings | Depends on |
|---|---|---|---|
| `R4-1` | Verify nested subdomain add/remove/duplicate/out-of-bounds/non-grid and `INELIGIBLE_DOMAIN` rendering in release runtime. | 14 | N1-6 |
| `R4-2` | Verify dropdown positioning/clipping at 1024/1280/1440/1920 px; record screenshots and bounding boxes. | 20 | N1-7 |
| `R4-3` | Run the full 13-step forward/reverse matrix on release; record step, tab, URL, and progress. | 21–23 | N1-1…N1-6 |
| `R4-4` | Verify refresh, direct URL, back/forward, invalid `step`, invalid `tab`, stale `inv`, and Workbench state reset. | 23 | S2-1, N1-4 |
| `R4-5` | Verify unauthenticated/authenticated/empty/error states for dashboard, Dataset Explorer, and Multisource. | 1, 4, 6, 8 | S2-2, S2-4 |
| `R4-6` | Verify scientific disclosure and counts with fixtures containing `UNSUPPORTED` and `MISSING_OR_INELIGIBLE`. | 2, 3, 5, 7, 9, 11–13, 15, 17–19 | P3-1…P3-11 |

**Phase 4 disposition (final re-verification, 2026-12-14):**

| Fix ID | Status | Evidence / limitation |
|---|---|---|
| `R4-1` | **DELIVERED (WITH LIMITATION)** | Nested `6–12°N, 82–88°E` added, duplicate-rejected, removed, re-added, executed, and persisted as `spatial_subdomain` with `nested_subdomain` support; JSON/CSV/Markdown identity verified. Browser-level `INELIGIBLE_DOMAIN` remains `NOT VERIFIED` because client validation prevents it. |
| `R4-2` | **DELIVERED** | Stepper visible, focusable, 13 options, and in-viewport at 320/375/768/1280/1920 px; step 7/1 navigation verified at 1280/1920 px. Native popup geometry remains `NOT VERIFIED`. |
| `R4-3` | **DELIVERED** | All 13 direct steps, forward/reverse traversal, browser back/forward, refresh, legacy/conflicting URLs, `exp`/`inv` preservation, shared-step banners, workspace tabs, and Resume pass. |
| `R4-4` | **DELIVERED (WITH LIMITATION)** | Refresh, direct URL, back/forward, invalid `step`/`tab`, stale `inv`, and Workbench state reset pass. Genuine populated A→B→C browser switching remains `NOT VERIFIED`; the component reset contract passes. |
| `R4-5` | **DELIVERED** | Loading, `500`/retry, `403`/retry, signed-out/empty/populated/tenant-switch states pass on Dashboard, Dataset Explorer, and Multisource. No stale tenant data or cross-investigation attribution observed. |
| `R4-6` | **DELIVERED** | 4/7 capabilities, six categories, RSI identities, Method A/B, sampling, representation counts, depth/multisource disclosures, and reference/live separation pass component and browser checks. |

---

## 9. Regression Tests Required for Each Fix

Existing coverage is useful but insufficient. The current tests cover:

- stepper callbacks (`frontend/src/test/multisource.test.tsx`);
- tab/experiment popstate and Workbench `inv` (`frontend/src/test/frontend.test.tsx`);
- one 7→8 transition (`frontend/e2e/phase4c_p1.spec.ts`);
- 14 tabs and Workbench URL persistence (`frontend/e2e/prompt4_workflow.spec.ts`);
- UNSUPPORTED rendering (`frontend/src/test/unsupported_status_rendering.test.tsx`);
- RSI band presentation (`frontend/src/test/def038_rsi_presentation.test.tsx`);
- backend nested-subdomain E2E (`tests/orchestration/test_spatial_subdomain_e2e.py`).

They do **not** cover same-tab step transitions, step URL persistence, progress consistency, reference/live separation, stable-count subtraction, or Workbench prop-change reset.

| Fix ID | Test | Level | Assertion |
|---|---|---|---|
| `G0-1` | `frontend/src/test/governanceConstants.test.ts` (new) | Unit | Canonical RSI `0.5959143907173985` and mean `0.5995581764290283` are distinct and exported read-only. |
| `G0-3` | `frontend/e2e/workflow_baseline.spec.ts` (new) | E2E | Capture pre-fix step/tab/URL matrix; fails if the build under test is not `26c7560` or its descendant. |
| `N1-1` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | `?tab=representations&step=5` mounts at step 5; invalid `step=99` recovers; `step` is written on navigation. |
| `N1-2` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | `STEP_TO_TAB` is total over all 13 steps and consistent with `DEMONSTRATION_STAGES`. |
| `N1-3` | `frontend/src/test/multisource.test.tsx` (extend) | Unit | Stepper emits one `onNavigateStep(step)`; it does not call a separate tab callback. |
| `N1-4` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | `popstate` restores step 5, not 4; refresh from `?step=5` keeps step 5. |
| `N1-5` | `frontend/src/test/multisource.test.tsx` (extend) | Unit | Dropdown options, progress text, and active step all come from `DEMONSTRATION_STAGES`. |
| `N1-6` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | Clicking “Representations” selects step 4; clicking “Attribution” selects step 8; tab label is “Workspace.” |
| `N1-7` | `frontend/e2e/responsive_layout.spec.ts` (extend) | E2E | Stepper select is visible, not clipped, and has a non-zero bounding box at 1024/1280/1440/1920. |
| `S2-1` | `frontend/src/test/research_workbench_evaluation.test.tsx` (extend) | Unit | Changing `investigationId` prop clears `selectedAltIds`, `inspectedRun`, `replayRes`, `genSummary`, `exportNotice`. |
| `S2-2` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | Signed-out dashboard shows sign-in copy, not `Not loaded`; empty authenticated state shows `No experiments` only after a successful empty query. |
| `S2-3` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | 286 experiments fixture does not produce “286 investigations”; controlled-investigation zero is separate. |
| `S2-4` | `frontend/src/test/multisource.test.tsx` (extend) | Unit | Unauthenticated map panel shows auth state; authenticated/no-dataset shows selection state; no empty Plotly chart. |
| `P3-1` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | Dashboard shows 4/7 executable and lists temporal window partial, depth unsupported, source composition schema-only. |
| `P3-2` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | Fixture with 1 `UNSUPPORTED` and 1 `MISSING_OR_INELIGIBLE` does not increase stable count; legend has six categories. |
| `P3-3` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | No experiment selected: reference guide is labeled; analysis page shows “No Experiment Selected”; no reference metric inside the page card. |
| `P3-4` | `frontend/src/test/def038_rsi_presentation.test.tsx` (extend) | Unit | `0.5996` is labeled four-score mean; `0.5959143907173985` is labeled canonical provisional RSI; neither is swapped. |
| `P3-5` | `frontend/src/test/multisource.test.tsx` (extend) | Unit | Every catalog count has `reference_catalog` or `tenant_query` provenance; no unconditional sum. |
| `P3-6` | `frontend/src/test/multisource.test.tsx` (extend) | Unit | Depth panel caption contains `UNSUPPORTED`, `descriptive`, and `surface-only`. |
| `P3-7` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | Method B disclosure lists all seven clauses; results surface selected method and failed clauses. |
| `P3-8` | `frontend/src/test/multisource.test.tsx` (extend) | Unit | Sampling disclosure contains `PCG64`, seed, `replace=False`, and `not independent`. |
| `P3-9` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | Defaults remain `0.010`, `200`, `30`, `42`, `0.01`, `4999`, `42`; methodology note is present. |
| `P3-10` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | All five surfaces render the same disclosure component/text. |
| `P3-11` | `frontend/src/test/frontend.test.tsx` (extend) | Unit | Default draft shows `8 configured`; frozen suite shows `5 standard`; neither hardcodes the other. |
| `R4-1` | `frontend/e2e/configure_subdomain.spec.ts` (new) | E2E | Nested accepted; duplicate/out-of-bounds/non-grid rejected; backend `INELIGIBLE_DOMAIN` visible. |
| `R4-2` | `frontend/e2e/responsive_layout.spec.ts` (extend) | E2E | Dropdown open/close, focus, and bounding box at four widths; no clipping. |
| `R4-3` | `frontend/e2e/workflow_steps.spec.ts` (new) | E2E | 13 forward + 12 reverse transitions land on the exact target step and URL. |
| `R4-4` | `frontend/e2e/workflow_steps.spec.ts` (extend) | E2E | Refresh, direct URL, back/forward, invalid step/tab, stale `inv`; Workbench state reset. |
| `R4-5` | `frontend/e2e/auth_empty_states.spec.ts` (new) | E2E | Signed-out, signed-in-empty, signed-in-populated, error; copy and panels match the state. |
| `R4-6` | `frontend/e2e/scientific_disclosure.spec.ts` (new) | E2E | Canonical values, six categories, 4/7 capability, reference/live separation visible on all pages. |

> **Delivered test mapping.** The placeholder filenames above were superseded during implementation. Actual coverage is in `phase4_final_verification.spec.ts`, `workflow_navigation.spec.ts`, `phase2_data_states.spec.ts`, `phase3_scientific_scope.spec.ts`, `beginner_experience.spec.ts`, and the widened `responsive_layout.spec.ts`; see `UI_WORKFLOW_PHASE4_FINAL_VERIFICATION.md`.

---

## 10. Recommended Sequential Implementation Phases

### Phase 0 — Freeze and baseline

1. Confirm release commit `26c7560` and clean release worktree.
2. Capture pre-fix screenshots and the current step/tab/URL matrix at 1024/1280/1440/1920.
3. Record the release DB schema gap and confirm no migrations.
4. Freeze governance constants.

**Exit criteria:** baseline evidence stored; no source change; canonical values recorded.

### Phase 1 — Navigation state model

1. Implement `step` URL/state and `STEP_TO_TAB`.
2. Replace the two-callback stepper contract with `onNavigateStep`.
3. Restore step on `popstate`/refresh; recover invalid steps.
4. Align progress indicator, dropdown, and tab strip.

**Exit criteria:** all 13 forward/reverse transitions land on the exact target step; refresh and back/forward preserve step; existing tests updated.

### Phase 2 — Shared selection and auth/empty states

1. Reset Workbench state on investigation prop change.
2. Add shared auth-aware query states.
3. Fix dashboard experiment/investigation copy.
4. Add per-panel states to Dataset Explorer and Multisource.

**Exit criteria:** no stale Workbench analysis; no `Not loaded`/“No experiments” when signed out; no empty Plotly frame presented as data.

> **Delivery status (2026-12-14):** Phase 2 is implemented uncommitted; see `docs/validation/UI_WORKFLOW_PHASE2_DELIVERY.md`. The four exit criteria are covered for the verifiable surfaces, including investigation **and** authentication-session identity isolation, shared auth/empty/error/forbidden states, truthful Dashboard record types, and per-panel Dataset Explorer/Multisource states. Genuine populated Workbench A→B→C, genuine ARGO/RAMA/BOBOA records, and a physical empty geographic domain remain `NOT VERIFIED`/`BLOCKED`. The release DB was not migrated; no commit or push was performed.

### Phase 3 — Scientific presentation and disclosure

1. Dashboard capabilities from canonical metadata.
2. Six-category stability counts; remove subtraction.
3. Reference/live separation in the stepper.
4. RSI labeling correction.
5. Multisource provenance, depth, Method B, sampling, defaults, representation count, and shared disclosure.

**Exit criteria:** every scientific claim is traceable to canonical metadata; no reference value is presented as investigation data; all governance invariants tested.

### Phase 4 — Runtime verification and regression gate

1. Run the 13-step matrix on release.
2. Verify dropdown at four widths.
3. Verify subdomain runtime behavior.
4. Verify auth/empty/error states.
5. Run unit, integration, and E2E suites; compare against baseline.

**Exit criteria:** all new tests pass; no regression; evidence attached to the release audit.

### Phase 5 — Controlled-investigation enablement (separate approval)

1. Decide whether to migrate the release DB to the controlled-investigation schema.
2. Back up the DB and record its hash before any migration.
3. Run migrations only with explicit approval.
4. Re-run Workbench/orchestration E2E.

**Exit criteria:** schema present, zero-state correct, no scientific data altered. This phase is **not** part of the UI fix and must not be bundled with it.

---

## 11. Risks and Unresolved Questions

### 11.1 Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Prior screenshots came from `main` `3f73ead`, not release `26c7560` | High | Medium | Re-capture all runtime evidence in Phase 0/4 against release. |
| Navigation refactor changes unrelated tab behavior | Medium | High | Single atomic step API; keep tab strip behavior; full transition matrix. |
| `step` URL parameter conflicts with existing `tab` deep links | Medium | Medium | Support both; when `step` is present it wins; when absent derive canonical step from tab. |
| Removing stable-count fallback exposes missing backend fields | Medium | Medium | Render “not reported” rather than inventing a count; add backend contract test. |
| Reference/live separation makes the demo look less complete | Medium | Low | Keep reference guide visible but clearly labeled; do not remove scientific content. |
| Disclosure changes are treated as “just copy” | High | High | Require tests that assert the disclosure and the canonical values. |
| Release DB lacks controlled-investigation tables | High | High | Treat Workbench enablement as a separate approved migration; do not run release backend against it blindly. |
| Existing tests mock API responses and miss integration drift | Medium | Medium | Add E2E against isolated DB; keep unit tests for copy/state. |
| Native select popup cannot be fixed by CSS | Medium | Low | Verify OS/browser behavior; only replace with a custom control if accessibility is preserved. |

### 11.2 Unresolved questions

1. **Which navigation model is product-canonical?** Workflow-first (step drives tab) or workspace-first (tab drives step)? This audit recommends workflow-first with a derived tab, but the final choice affects the tab strip.
2. **Should the stepper remain visible on non-step workspace tabs** (Experiments, Configure, Monitor, Reports, Workbench, Evaluation)? If yes, it must say “Reference Guide,” not “Step n of 13.”
3. **How should the canonical RSI discrepancy be presented?** The canonical value `0.5959143907173985` is not reproducible from the four committed scores (`mean 0.5995581764290283`). The UI must not silently choose one. A governance decision is required on whether to show both, show only canonical, or show neither until resolved.
4. **Is the release DB supposed to contain controlled-investigation tables?** `main` has them with zero rows; release does not. This is a release-engineering question, not a UI question.
5. **What is the authoritative count for “stable” when the backend summary lacks a field?** The audit recommends “not reported,” not subtraction. Product must confirm.
6. **Which multisource counts are reference vs tenant-bound?** The catalog schema needs an explicit provenance field; the current UI cannot infer it reliably.
7. **Does the 5-year reference guide correspond to a committed artifact?** If yes, link it to the artifact ID; if not, label it “illustrative reference.”
8. **Should the depth panel exist at all when depth regime is `UNSUPPORTED`?** It may remain as descriptive context with a strong caption, but product must confirm it does not imply capability.
9. **What are the exact runtime results for Finding 20?** No source-level clipping defect was found; the browser/OS behavior must be captured.
10. **What is the release deployment procedure for the frontend?** The audit did not restart the release server; the runtime gate must use the actual release artifact.

---

## Appendix A — Evidence Index

| Evidence | Location |
|---|---|
| 13-step definitions | `frontend/src/components/demonstrationStages.ts:12–132` |
| Stepper Prev/Next/Jump | `frontend/src/components/DemonstrationStepper.tsx:42–64` |
| Reference metric pill | `frontend/src/components/DemonstrationStepper.tsx:96–100` |
| Hardcoded short summary | `frontend/src/components/DemonstrationStepper.tsx:172` |
| `TAB_TO_STAGE` | `frontend/src/App.tsx:87–101` |
| URL parse/write | `frontend/src/App.tsx:103–147` |
| `popstate` | `frontend/src/App.tsx:199–207` |
| `navigateState` | `frontend/src/App.tsx:210–224` |
| Stepper wiring | `frontend/src/App.tsx:377–381` |
| Auth-gated queries | `frontend/src/App.tsx:257, 272` |
| Dashboard “Not loaded” | `frontend/src/views/DashboardView.tsx:150, 158, 166` |
| Dashboard 3-dimension copy | `frontend/src/views/DashboardView.tsx:338, 385` |
| Stable-count subtraction | `frontend/src/views/DashboardView.tsx:157` |
| Four-status legend | `frontend/src/views/DashboardView.tsx:562–574` |
| “No experiments recorded yet” | `frontend/src/views/DashboardView.tsx:456` |
| Seven dimensions | `oceanx/oceanx_engine/representation/dimensions.py:32–41` |
| Capability map | `oceanx/oceanx_engine/representation/dimensions.py:170–200` |
| Six comparison categories | `oceanx/oceanx_engine/stability/comparator.py:44–55` |
| Method B seven clauses | `oceanx/oceanx_engine/analysis/method_b_contract.py:24–31` |
| Sampling determinism | `oceanx/oceanx_engine/representation/sampling.py:53–57, 107–131` |
| Subdomain validation | `frontend/src/views/experimentConfig.ts:66–84, 126–138, 184–200` |
| `INELIGIBLE_DOMAIN` | `oceanx/oceanx_engine/stability/normalizer.py:341–352` |
| Subdomain E2E | `tests/orchestration/test_spatial_subdomain_e2e.py:56–128` |
| Configure default suite | `frontend/src/views/ConfigureExperimentView.tsx:568` |
| Default config | `frontend/src/views/experimentConfig.ts:49–63` |
| Method B one-liner | `frontend/src/views/ConfigureExperimentView.tsx:573–575` |
| Map traces | `frontend/src/views/MultisourceView.tsx:174–218` |
| Map panel | `frontend/src/views/MultisourceView.tsx:455–510` |
| Depth panel | `frontend/src/views/MultisourceView.tsx:512–545` |
| Multisource auth banner | `frontend/src/views/MultisourceView.tsx:270–282` |
| Dataset auth gate | `frontend/src/views/DatasetExplorerView.tsx:140–168` |
| Representations empty state | `frontend/src/views/RepresentationsView.tsx:57–62` |
| Stability empty state | `frontend/src/views/StabilityAnalysisView.tsx:48–52` |
| Attribution empty state | `frontend/src/views/AttributionView.tsx:42–46` |
| Interpretation empty state | `frontend/src/views/InterpretationView.tsx:46–50` |
| Provenance gating | `frontend/src/views/ProvenanceView.tsx:82–84` |
| Monitor empty state | `frontend/src/views/ExecutionMonitorView.tsx:143` |
| Workbench local state | `frontend/src/views/ResearchWorkbenchView.tsx:99–120` |
| Canonical RSI / mean | `docs/SCIENTIFIC_VALIDATION.md` §2 |
| Tab order | `frontend/src/components/Navigation.tsx:61–75` |

## Appendix B — Read-Only Data Inventory

| Item | Value | Source |
|---|---:|---|
| Experiments in release DB | 286 | Read-only SQLite inventory |
| `default_tenant` experiments | 39 | Read-only SQLite inventory |
| `tenant_alpha` experiments | 247 | Read-only SQLite inventory |
| `COMPLETED` experiments | 181 | Read-only SQLite inventory |
| `FAILED` experiments | 105 | Read-only SQLite inventory |
| Controlled investigations | 0 records; release schema lacks tables; `main` has tables with 0 rows | Read-only SQLite inventory |
| NetCDF files in `data/cache` | 1,826 | Filesystem inventory |
| ARGO records under `data/sources/records/default_tenant` | 8,152 / 1,279 / 294 | Filesystem inventory |
| RAMA records under `data/sources/records/default_tenant` | 1,141 / 1 | Filesystem inventory |

No database was migrated, written, or deleted. No scientific artifact was modified.

## Appendix C — Audit Constraint Verification

| Constraint | Result |
|---|---|
| Application source modified | No |
| Scientific DB modified | No |
| Migration run | No |
| Commit created | No |
| Push performed | No |
| `main` modified | No |
| Release commit preserved | Yes — `26c756090eaae06cd4a15acec73342bba72f3d18` |
| Destructive git operation | No |
| Background agents/subagents | No |
| Deliverable path | `docs/validation/UI_WORKFLOW_STABILIZATION_AUDIT.md` |

The release worktree was clean before this document was created. Creating this document adds one untracked documentation file; it does not change application code or scientific data. The separate `main` worktree has a pre-existing untracked file unrelated to this audit; it was not touched.
