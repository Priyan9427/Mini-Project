# OceanX - Navigation Alignment and Workflow Ordering

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283.

Delivery report for the focused navigation-alignment phase.

- Date: 2026-12-14
- Branch: `reconcile/local-improvements`
- HEAD: `26c756090eaae06cd4a15acec73342bba72f3d18` (unchanged - no commit, no push)
- Scope: top navigation order and grouping only. No terminology simplification,
  no beginner-facing rewrite, no scientific or result changes.
- Classification: **NAVIGATION ALIGNMENT COMPLETE - VERIFIED**

## 1. Initial repository state

| Item | Value |
|---|---|
| Branch | `reconcile/local-improvements` |
| HEAD | `26c756090eaae06cd4a15acec73342bba72f3d18` |
| Working tree before work | 59 entries - 29 modified, 30 untracked, 0 staged |
| Working tree after work | 61 entries - 29 modified, 32 untracked, 0 staged |
| Pre-existing changes | preserved; nothing reset, cleaned, stashed, rebased or discarded |
| Other worktree (`Mini-Project`) | not touched |
| Release database | schema v7, 21,360,640 B, SHA-256 `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` - unchanged before and after this phase |
| Migrations | none run |
| Commit / push / merge | none |

The only two new working-tree entries produced by this phase are the regression
and spec files plus the screenshot directory:

- `frontend/src/test/navigation_order.test.tsx` (new)
- `docs/validation/nav-alignment-assets/` (new)

## 2. Root cause of the confusing ordering

The navigation bar did not read the workflow definition at all.

- `frontend/src/components/demonstrationStages.ts` defines the single canonical
  `DEMONSTRATION_STAGES` (13 scientific steps).
- `frontend/src/components/navigationState.ts` derives `WORKFLOW_TABS`,
  `WORKSPACE_TABS`, `STEP_TO_TAB`, `WORKFLOW_TAB_FIRST_STEP` and `ALL_TABS`
  from it, and is the definition `App.tsx` actually uses for routing.
- `frontend/src/components/Navigation.tsx` nevertheless declared its **own**
  hardcoded `navItems` array, in a different order, and that array was the only
  thing rendered.

The hardcoded order was:

```
Overview, Dataset Explorer, Multisource, Experiments, Configure Experiment,
Execution Monitor, Representations, Stability Analysis, Attribution,
Interpretation, Provenance, Reports, Research Workbench, Evaluation
```

Three defects followed from that single duplication:

1. **Workflow order was wrong.** `Multisource` (steps 10-11) sat third, before
   `Representations` (steps 4-6), so the bar did not read as a journey.
2. **Supporting tools interrupted the journey.** Experiments, Configure
   Experiment and Execution Monitor were interleaved between step 3 and step 4.
   Two further workspace tools (Reports, Research Workbench, Evaluation) sat at
   the end with no visual distinction from scientific sections.
3. **Two sources of truth.** Any change to `DEMONSTRATION_STAGES` would have
   silently desynchronised the rendered navigation from the routing tables.

## 3. Final navigation structure

Order is now **derived, never restated**. `Navigation.tsx` keeps only
presentation metadata (`TAB_PRESENTATION`: label + icon) in a
`Record<ActiveTab, ...>`, which makes a missing label a compile error, and maps
over the canonical arrays:

```tsx
const workflowItems: NavigationItem[] = WORKFLOW_TABS.map((id) => ({ id, ...TAB_PRESENTATION[id] }));
const toolItems: NavigationItem[] = WORKSPACE_TABS.map((id) => ({
  id,
  ...TAB_PRESENTATION[id],
  badge: id === 'monitor' ? (isRunning ? 'RUNNING' : activeExperimentId ? 'ACTIVE' : undefined) : undefined,
}));
```

Rendered result, inside one scrollable `<nav aria-label="Primary sections">`:

| Group | Contents |
|---|---|
| `role="group"` `Scientific workflow` | `WORKFLOW` label (lg+), Overview, Dataset Explorer, Representations, Stability Analysis, Attribution, Multisource, Interpretation, Provenance |
| divider (`data-testid="navigation-group-divider"`) | 1 px vertical rule |
| `role="group"` `Supporting workspace tools` | `WORKSPACE` label (lg+), Experiments, Configure Experiment, Execution Monitor, Reports, Research Workbench, Evaluation |

Properties of the implementation:

- One `<nav>`, one tab strip: no second navigation component, no second routing
  system, no new menu, no duplicated workflow definition.
- Both groups live in the same horizontal scroller, so the existing scroll
  buttons, wheel/trackpad scrolling and Arrow/Home/End handling cover the whole
  strip. Group containers are `flex flex-none`, so group labels never wrap and
  never break the tab row.
- Every tab carries `data-nav-tab="<id>"`; groups carry
  `data-testid="workflow-nav-group"` / `"workspace-nav-group"`.
- Active state, `aria-current="page"`, `data-active-tab`, keyboard focus ring
  and the `RUNNING` / `ACTIVE` monitor badge are unchanged.

Visual separation: order alone already separates the groups; the divider plus
the two group labels (at 1024 px and above, where horizontal room exists) make
the boundary explicit without adding a second bar or a menu.

## 4. Files changed

| File | Change |
|---|---|
| `frontend/src/components/Navigation.tsx` | Removed the hardcoded `navItems`; added `TAB_PRESENTATION` + `NavigationItem`, `renderTab` helper, two ARIA groups, divider, `data-nav-tab`, group test ids, `aria-label` `Primary sections`. Header session-chip overflow fix (see section 6). |
| `frontend/src/test/navigation_order.test.tsx` | New. 5 unit tests: canonical workflow order, separate tool group, divider index, ARIA groups + unique labels, click ids + active state + `RUNNING` badge. |
| `frontend/e2e/workflow_navigation.spec.ts` | `NAV_ORDER` split into `WORKFLOW_NAV_ORDER` + `WORKSPACE_NAV_ORDER`; new grouping/order test (group membership, divider position, DOM sequence of all 14 tabs); selector updated to `Primary sections` (3 places); scroll-control assertion corrected. |
| `frontend/e2e/responsive_layout.spec.ts` | Selector updated to `nav[aria-label="Primary sections"]`. |
| `frontend/e2e/phase2_data_states.spec.ts` | Selector updated to `nav[aria-label="Primary sections"]`. |
| `docs/validation/nav-alignment-assets/` | New screenshots + `capture-metrics.json`. |

`navigationState.ts`, `demonstrationStages.ts`, `App.tsx`, `ActiveTab`, the 13-step
workflow definition and every scientific module were left untouched.

## 5. Routing and workflow behaviour preserved

Verified by the existing Phase 1 contract suite, which was re-run in full after
the change (9/9 passed):

| Behaviour | Result |
|---|---|
| `step` remains authoritative; active section derived from it | unchanged (`App.tsx` untouched) |
| Selecting a scientific section opens its canonical first step | passes (`workflow tab clicks open the canonical first step`) |
| Shared-tab steps reachable via stepper/banner (Representations 4-6, Attribution 8-9, Multisource 10-11, Overview 1-2) | passes (all 13 direct step URLs resolve) |
| All 13 steps forward/backward, one history entry per move | passes |
| Refresh restores step and `exp`/`inv` parameters | passes |
| Legacy/conflicting URLs canonicalise without adding history entries | passes |
| Browser Back/Forward | passes (same test, popstate assertions) |
| Workspace tools keep routes and hide workflow progress | passes |
| No duplicate history entries, no conflicting active tabs | passes |

### One assertion changed, deliberately

The e2e test `workspace tabs keep their order and horizontal overflow is controllable`
asserted that the left scroll control is *enabled* at step 13. That was only true
while Multisource sat third and the strip had to scroll a long way. With the
eight scientific sections first, step 13 (Provenance) is reachable at
`scrollLeft = 0`, where a disabled left control is the correct state. The check
was replaced - not deleted - with the real invariant:

```ts
await expect(right).toBeEnabled();
const scrollLeftBefore = await nav.evaluate((el) => el.scrollLeft);
if (scrollLeftBefore > 1) {
  await expect(left).toBeEnabled();
} else {
  await expect(left).toBeDisabled();
}
```

## 6. Responsive verification

Measured against the production bundle served by the API on `127.0.0.1:8022`
(`frontend/dist`, build exit 0), authenticated session, `?step=13`, screenshots
captured at the same time:

| Viewport | Document width | Viewport | Document overflow | Nav scroll width | Nav client width | Groups | Tabs |
|---|---|---|---|---|---|---|---|
| 320 | 320 | 320 | **no** | 1666 | 220 | 2 | 14 |
| 390 | 390 | 390 | **no** | 1666 | 290 | 2 | 14 |
| 1024 | 1024 | 1024 | **no** | 1788 | 892 | 2 | 14 |
| 1280 | 1280 | 1280 | **no** | 1788 | 1148 | 2 | 14 |
| 1440 | 1440 | 1440 | **no** | 1788 | 1148 | 2 | 14 |
| 1920 | 1920 | 1920 | **no** | 1788 | 1148 | 2 | 14 |

No label wraps: at 320 px and 390 px the strip scrolls horizontally (that is the
designed Phase 1 behaviour, with both scroll buttons and keyboard support), and
tab labels stay on one line.

### Header overflow defect found and fixed

The first post-change measurement at 320 px showed `documentWidth = 331` against
`innerWidth = 320`. A DOM probe attributed the 11 px to the **header session
chip** (`[data-testid="auth-session-button"]`, right = 331), not to the tab
strip, which is clipped by its own scroller. This was a pre-existing narrow-screen
defect in the same component, so it fell inside this phase's "no accidental
horizontal document overflow" requirement and was fixed minimally:

- Header status cluster: `min-w-0 shrink-0`.
- Session chip: `min-w-0 shrink-0`, `max-w-[46vw] sm:max-w-none`, truncating label.
- Below `sm` the chip collapses to the single word `Session` (or `Sign in` when
  unauthenticated) instead of truncating to `Session...`; the masked key and
  tenant return from `sm` upwards. Existing tests assert `toContainText('Session')`
  and still hold.
- The `Representation-Aware Stability Analysis` tagline moved to `sm:block`, so
  it no longer wraps onto two lines at 320 px and reclaims the space the chip
  needs.

Re-measurement after the fix: `320 -> 320`, `390 -> 390`, no document overflow at
any of the six widths. Header screenshots at 320/390/1024/1280/1440/1920 confirm a
single-line chip and an intact tab row.

## 7. Test results

All commands run from `frontend/` on 2026-12-14.

| Check | Command | Result |
|---|---|---|
| Typecheck | `npx tsc -b --pretty false` | exit 0 |
| Lint | `npm run lint` | exit 0 (4 pre-existing warnings: 3x `only-export-components`, 1x `refs` in `ResearchWorkbenchView`) |
| Production build | `npm run build` | exit 0 |
| Navigation unit tests | `npx vitest run src/test/navigation_order.test.tsx src/test/navigationState.test.ts --pool=vmThreads` | **22/22 passed** (2 files, 11.5 s) |
| Navigation e2e | `npx playwright test e2e/workflow_navigation.spec.ts` | **9/9 passed** |
| Responsive e2e | `npx playwright test e2e/responsive_layout.spec.ts` | **1/1 passed** |
| Data-state e2e | `npx playwright test e2e/phase2_data_states.spec.ts` | **7/7 passed** |
| Combined re-run after the header fix | `npx playwright test e2e/workflow_navigation.spec.ts e2e/responsive_layout.spec.ts e2e/phase2_data_states.spec.ts` | **17/17 passed** (2.4 min) |

Playwright ran against the disposable synthetic schema-v7 database on port 8019
(`scratch/e2e_pw.db`), never the release database. `OCEANX_PYTHON` was set to the
project's xarray-capable interpreter; without it Playwright picks a system
Python that cannot import `xarray`.

New regression coverage added by this phase:

1. `navigation_order.test.tsx` - order, grouping, divider, ARIA, click ids,
   active state, `RUNNING` badge (unaided by the e2e suite).
2. `workflow_navigation.spec.ts` - "scientific sections follow the workflow order
   and tools are grouped separately": exact label order in both groups, the
   divider's index equals the number of scientific sections, the full DOM
   sequence of `data-nav-tab` values, and negative assertions that
   `Multisource` never appears among the tools and `Execution Monitor`/`Reports`
   never appear among the scientific sections.

## 8. Screenshots

All in `docs/validation/nav-alignment-assets/`, captured from the rebuilt
production bundle at `127.0.0.1:8022/?step=13` with an authenticated tenant
session (`tenant_alpha`).

| File | Content |
|---|---|
| `header-step13-320.png` | 320 px header: single-line `Session` chip, scrollable strip, active Provenance |
| `header-step13-390.png` | 390 px header |
| `header-step13-1024.png` | 1024 px header: `WORKFLOW` group label visible, active Provenance, divider |
| `header-step13-1280.png` | 1280 px: full workflow order, divider, `WORKSPACE` label and tools |
| `header-step13-1440.png` | 1440 px |
| `header-step13-1920.png` | 1920 px |
| `viewport-step13-320.png` ... `viewport-step13-1920.png` | Full viewport at each width |
| `header-step1-overview-1280.png` | Active Overview (step 1) |
| `header-step5-representations-1280.png` | Shared Representations tab, step 5 |
| `header-step8-attribution-1280.png` | Active Attribution (step 8) |
| `header-tools-reports-1280.png` | Workspace tool active: Reports |
| `header-tools-monitor-1280.png` | Workspace tool active: Execution Monitor |
| `capture-metrics.json` | Raw measurements behind section 6 |

## 9. Remaining limitations

- The strip still scrolls horizontally below roughly 1200 px; that is the Phase 1
  design (scroll buttons, keyboard control, no wrapping), not a regression. At
  320 px only about two tabs are visible at a time.
- The `WORKFLOW` / `WORKSPACE` group labels are hidden below `lg` (1024 px) to
  protect tab space; at those widths the divider and the ordering carry the
  distinction.
- The divider is a 1 px rule. It is visible but deliberately quiet; a heavier
  separator would compete with the active-tab underline.
- At 1024 px the header tagline wraps onto two lines, making the header three
  rows tall. Pre-existing layout behaviour, readable, and out of scope for a
  navigation-ordering change.
- `aria-label` changed from `Workspace sections` to `Primary sections`. All four
  call sites in three spec files were updated; any external script or manual
  test keyed on the old label would need the same one-line change.
- No scientific content, terminology, configuration screen or result
  presentation was touched: this phase is ordering and grouping only.

## 10. Scientific and data integrity

| Assertion | Evidence |
|---|---|
| Release database untouched | schema v7, 21,360,640 B, SHA-256 `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` before and after |
| No migration run | no migration command executed in this phase |
| Scientific artifacts / manifests | not read for write, not modified |
| Governance values | untouched: `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, canonical provisional RSI `0.5959143907173985`, four-score mean `0.5995581764290283` |
| Browser tests | disposable `scratch/e2e_pw.db` only |
| Production bundle | rebuilt `frontend/dist`, served by the API process on 8022 |

This phase rendered labels and icons only. It read no persisted result, recomputed
no metric, and wrote nothing to the database or to any artifact.

## 11. Git confirmation

- HEAD remains `26c756090eaae06cd4a15acec73342bba72f3d18`.
- No commit, no push, no merge, no branch operation.
- No reset, clean, stash, rebase, checkout or discard.
- All pre-existing modified and untracked files are preserved.
- The separate `Mini-Project` worktree was not touched.
