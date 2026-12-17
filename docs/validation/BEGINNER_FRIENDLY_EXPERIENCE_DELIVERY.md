# OceanX - Beginner-Friendly Experience (Simple View / Research View)

> Note (18 December 2026): this report predates SDR-010 to SDR-012 in docs/FINAL_SPRINT/SCIENTIFIC_DECISIONS.md. The RSI value 0.5959143907173985 quoted here is withdrawn; the reported value is 0.5995581764290283. The ±0.010 °C/yr margin is exploratory.

Delivery report for the beginner-friendly experience phase.

- Date: 2026-12-14
- Branch: `reconcile/local-improvements`
- HEAD: `26c756090eaae06cd4a15acec73342bba72f3d18` (unchanged - no commit, no push)
- Scope: presentation and explanation layer only. No calculation, threshold, seed,
  bootstrap, classification, coverage factor, persisted result or database change.
- Classification: **BEGINNER-FRIENDLY EXPERIENCE COMPLETE - VERIFIED**

## 1. What the phase had to achieve

The brief asked for a beginner experience built on the existing engine, not a
second product:

1. Simple View is the default experience; Research View stays reachable and
   complete.
2. One engine, one result set, two explanation levels. Switching levels must not
   re-run, refetch or rewrite anything.
3. Six named components: `PlainLanguageExplanation`, `TermHelp`,
   `WhyThisMatters`, `ResultInterpretation`, `ResearchDetails`,
   `NextStepGuidance`.
4. Any statement not grounded in the repository's own documents must be marked
   `NEEDS SCIENTIFIC REVIEW`; anything unsupported must stay unsupported.
5. Tests covering default, persistence, switching without result change, glossary
   fidelity, unsupported wording, RSI source labels, truthful missing values,
   `INCONCLUSIVE` wording, all 13 steps, all workspace tools, navigation order
   and six viewports.
6. Three documents plus an additive index entry.

## 2. Architecture: one preference, one glossary, one explanation registry

| Concern | Single source of truth |
|---|---|
| Explanation level | `frontend/src/education/viewMode.ts` (`oceanx_view_mode`, default `simple`) |
| React binding | `frontend/src/education/useViewMode.ts` (`useSyncExternalStore`) |
| Terminology | `frontend/src/education/glossary.ts` + four category files (76 entries) |
| Per-screen explanation | `frontend/src/education/screenExplanations.ts` (14 records) |
| Classification wording | `frontend/src/education/classificationMeanings.ts` (8 classes) |
| Composition point | `frontend/src/components/education/ScreenGuide.tsx`, rendered once in `App.tsx` |

`viewMode.ts` deliberately mirrors the existing `api/authSession.ts`: one module
owns the storage key, has a safe storage accessor, an in-memory fallback for
non-browser environments and a listener set. It reads `localStorage`, not
`sessionStorage`, so the choice survives a reload and a new tab; it is per
browser profile, not per authenticated tenant, and it is never sent to the API.

`ScreenGuide` is rendered inside `<main>` before the lazy view, for every tab, so
a screen cannot exist without an explanation. `RESULT_SCREENS` only selects the
section heading ("What this result means" on result-bearing screens, "What this
screen tells you" elsewhere); the body, including
"What it does not establish", is rendered on every screen.

### 2.1 Where the toggle lives, and why it moved

The control was first placed in the header next to the session chip. Measurement
rejected that placement:

- at 640 px the header pushed the document to 782 px - a 142 px horizontal
  overflow;
- at 1024 px the two long labels crowded the experiment chip and the search
  affordance.

The control now sits in the ScreenGuide header row, next to the explanation it
governs. Re-measurement on the final build: document width equals viewport at
320, 390, 1024, 1280, 1440 and 1920 px; both labels are rendered and visible at
all six; header heights return to the navigation-phase values (142 px at 1280,
195 px at 390). The experiments are recorded in
`beginner-experience-assets/beginner-capture-metrics.json`.

## 3. Content inventory

| Layer | Count | Detail |
|---|---|---|
| Glossary terms | 76 | oceanography 14, research 22, statistics 22, application 18 |
| Screen explanations | 14 | 8 workflow sections + 6 workspace tools |
| Workflow steps covered | 13 | dashboard 1-2, dataset 3, representations 4-6, stability 7, attribution 8-9, sources 10-11, interpretation 12, provenance 13 |
| Classification meanings | 8 | STABLE, UNSTABLE, INCONCLUSIVE, DIRECTIONAL_REVERSAL, INVALID, UNSUPPORTED, MISSING_OR_INELIGIBLE, FAILED |
| Implementation-status words | 5 | IMPLEMENTED, PARTIALLY_IMPLEMENTED, UNSUPPORTED, DOCUMENTED_ONLY, NOT_APPLICABLE |

Each glossary entry carries `simple`, `research`, `why`, optional `example`,
`where`, `status`, `source` and optional `caveat`. `glossary.ts` throws at import
time on a duplicate id or a missing explanation, so neither level can go missing
silently. `screenTerms()` throws on an unknown term id, so a screen cannot
reference a term that does not exist.

The two companion documents are generated from this same data:

- `docs/education/OCEANX_BEGINNER_GUIDE.md` (854 lines) - audience guide,
  status words, classification words, all 76 entries with both levels, sources,
  boundaries and maintenance rules.
- `docs/education/OCEANX_SCREEN_EXPLANATION_MAP.md` (791 lines) - the written
  mirror of all 14 screen records and a reverse index of terms per screen.

## 4. The six required components

| Component | Rendered on | Test id | Contract |
|---|---|---|---|
| `PlainLanguageExplanation` | every screen | `plain-language-explanation` | 2-4 plain sentences; research wording is additive, never corrective |
| `WhyThisMatters` | every screen | `why-this-matters` | states the decision this screen supports |
| `TermHelp` | term chips | `term-help`, `-panel`, `-simple`, `-research`, `-status`, `-example`, `-caveat` | reads the glossary by id; both levels plus status and source |
| `ResultInterpretation` | every screen | `result-interpretation`, `screen-guide-result` | "What it indicates" plus a mandatory "What it does not establish" list; canonical class wording when a class is present |
| `ResearchDetails` | every screen | `research-details` | formal method, parameters, assumptions and sources; collapsed in Simple View, expanded in Research View |
| `NextStepGuidance` | every screen | `next-step-guidance` | one concrete next action, in workflow order |

`ViewModeToggle` (`view-mode-toggle`, `view-mode-simple`, `view-mode-research`)
is the single control; `aria-pressed` and `aria-label` make the state and the
purpose available to assistive technology.

## 5. Scientific integrity of the layer

The layer is presentation only. Evidence:

- No module under `frontend/src/education/` imports the API client, a scientific
  utility or a view.
- `ResultInterpretation` accepts a classification string and looks up the
  canonical meaning; it never derives or upgrades one.
- The e2e suite counts `/api/v1/` requests during a view switch and asserts zero,
  and compares the canonical RSI, four-score mean, status text and screen heading
  before and after.
- Governance values are read from `scientificGovernance.ts`, never retyped:
  RSI `0.5959143907173985`, four-score mean `0.5995581764290283`,
  `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`.
- Unsupported capabilities remain `UNSUPPORTED`/`SCHEMA_ONLY` with the same
  wording in both views.
- Nothing in the layer was labelled `NEEDS SCIENTIFIC REVIEW`: every screen and
  term statement is derived from `docs/SCIENTIFIC_METHODOLOGY.md`,
  `docs/RSI_SPECIFICATION.md`, `docs/SCIENTIFIC_VALIDATION.md`,
  `frontend/src/utils/scientificGovernance.ts`,
  `frontend/src/components/demonstrationStages.ts` or implemented behaviour, and
  each glossary entry cites the source it came from.

## 6. The five research documents were not available

The brief named five supporting research documents. They were searched for across
this repository, the `Mini-Project` worktree, the Desktop, Downloads, Documents,
OneDrive and the user profile, and **none of them exists on this machine**:

1. `OceanX(1).pdf`
2. `212224230237-...w1-report-Review1.docx`
3. `Executive Summary.docx`
4. `Prior Work_ Robustness Methods and Ocean Observing.docx`
5. `212224230237-...presentation_AIDS-Review1.pptx`

Nothing in the guide, the map or the UI is attributed to them, and no wording was
reconstructed from the brief's description of them. If they are supplied later,
the glossary can be diffed against them and every difference recorded. Until then
their content is `UNKNOWN`.

## 7. Verification: 18 required items

| # | Requirement | Method | Result |
|---|---|---|---|
| 1 | Simple View is the default | unit test on a fresh module; e2e on a fresh profile (`localStorage` null, `data-view-mode="simple"`) | MET |
| 2 | The choice persists | unit restore test; e2e reload, cross-tab navigation, `oceanx_view_mode` value | MET |
| 3 | Switching never changes a result | unit + e2e compare canonical RSI, four-score mean, status text and heading; zero `/api/v1/` requests | MET |
| 4 | Glossary fidelity | both levels non-empty, ids unique, module throws otherwise; rendered simple/research text compared against the source records | MET |
| 5 | Unsupported stays unsupported | `depth_regime` remains `UNSUPPORTED`, `source_composition` remains `SCHEMA_ONLY`, in both views | MET |
| 6 | RSI source identities stay distinct | canonical `0.5959143907173985` vs four-score mean `0.5995581764290283` asserted separately in both views | MET |
| 7 | Missing values stay truthful | baseline line reads `Not available`, no `0 °C` substitution (see section 9) | MET |
| 8 | `INCONCLUSIVE` is never misrepresented | wording asserted positive and negative: not stability, not instability, not "no change", not a failed execution | MET |
| 9 | All 13 steps explained | 13 distinct step chips, 8 distinct section headings, one explanation each | MET |
| 10 | Every workspace tool explained | 6 tools each carry heading, why, term chips, "does not establish" and next step | MET |
| 11 | Navigation order preserved | 14 tabs, 2 ARIA groups, canonical order unchanged by this phase | MET |
| 12 | Six viewports without overflow | 320/390/1024/1280/1440/1920 px: document width equals viewport in both views | MET |
| 13 | Research details reachable and complete | collapsed in Simple View, expanded in Research View; method, parameters, sources present | MET |
| 14 | Every screen states its limits | "What it does not establish" rendered on all 14 screens, including tools | MET |
| 15 | Term help explains status and boundary | panel shows level, status label, source and caveat where one exists | MET |
| 16 | Static gates | `tsc -b`, `oxlint`, `vite build` | MET |
| 17 | Governance unchanged | constants read-only; test and capture output show the same five values | MET |
| 18 | Environment unchanged | release DB hash and HEAD identical before and after | MET |

## 8. Command ledger

| Command | Exit | Result |
|---|---|---|
| `npx tsc -b --pretty false` | 0 | no diagnostics |
| `npm run lint` (`oxlint`) | 0 | 4 pre-existing warnings, none in new files |
| `npm run build` | 0 | `tsc -b` + `vite build`, bundle written to `frontend/dist` |
| `npx vitest run --pool=vmThreads` | 0 | 17 files, **167/167** tests (14 in `beginner_experience.test.tsx`) |
| `npx playwright test e2e/beginner_experience.spec.ts` | 0 | **9/9** |
| `npx playwright test` (full synthetic suite) | 0 | **37/37** (5.4 min; beginner 9/9 plus 28 existing) |

`--pool=vmThreads` is required on this host; the default worker pool stalls.

The beginner suite covers, one test per contract: default and 13 steps,
persistence, switching without refetch, unsupported wording, RSI identities and
missing values, `INCONCLUSIVE` wording, every section and tool, glossary identity
across views, and containment at six widths.

## 9. One defect found by evidence and fixed

The stability header rendered `Baseline β: Not available °C/yr`: a unit was
appended to a value that does not exist. In a beginner-facing screen that reads
like a formatting bug and invites the reader to interpret the unit as a value.
`StabilityAnalysisView.tsx` now emits the unit only when the trend is present, so
the header reads:

```
Baseline β: Not available • Configured Margin PROT: ±0.010 °C/yr
```

Confirmed by re-capture at 320, 390, 1024, 1280, 1440 and 1920 px after the
change, with the document width still equal to the viewport at every width. This
is a copy change only: no value, tolerance or classification moved.

## 10. Evidence assets

`docs/validation/beginner-experience-assets/` (final build):

| File | Shows |
|---|---|
| `simple-overview-1280.png`, `simple-overview-guide-1280.png` | Simple View default on the Overview screen |
| `research-overview-1280.png`, `research-details-open-1280.png` | Research View: formal labels, method section expanded |
| `term-help-open-1280.png` | One glossary entry with simple, research, example, source |
| `simple-stability-1280.png` / `-guide` | Verdicts, six-category accounting, "does not establish" |
| `simple-interpretation-1280.png` / `-guide` | Synthesis screen and its limits |
| `simple-representations-1280.png` / `-guide` | Representations screen |
| `simple-multisource-1280.png` / `-guide` | Descriptive comparison, unsupported wording |
| `simple-reports-1280.png` / `-guide`, `simple-configure-1280.png` / `-guide` | Workspace tools carry the same panel |
| `simple-stability-{320,390,1024,1440,1920}.png` | Containment at each required width |
| `simple-stability-guide-{320,390}.png` | Guide layout below 400 px |
| `beginner-capture-metrics.json` | Mode, stored preference, labels, toggle containment, document width, header height, nav counts, term chip counts |

Capture context: the production bundle served on `127.0.0.1:8022` against this
repository's release database, read-only. That database's most recent record is a
synthetic FAILED test run, so the result-bearing screens show the reference-guide
values, the `STATE: FAILED` chip and the truthful `Not available` presentation
rather than computed verdicts. The explanation contract itself is verified by the
automated suites against the disposable `scratch/e2e_pw.db`, not by the
screenshots.

The two header-crop screenshots from the rejected header placement were deleted
so no asset shows a layout that no longer exists.

## 11. Files

New:

- `frontend/src/education/`: `viewMode.ts`, `useViewMode.ts`, `glossaryTypes.ts`,
  `glossaryOceanography.ts`, `glossaryResearch.ts`, `glossaryStatistics.ts`,
  `glossaryApplication.ts`, `glossary.ts`, `screenExplanations.ts`,
  `classificationMeanings.ts`
- `frontend/src/components/education/`: `PlainLanguageExplanation.tsx`,
  `TermHelp.tsx`, `WhyThisMatters.tsx`, `ResultInterpretation.tsx`,
  `ResearchDetails.tsx`, `NextStepGuidance.tsx`, `ViewModeToggle.tsx`,
  `ScreenGuide.tsx`, `index.ts`
- `frontend/src/test/beginner_experience.test.tsx`
- `frontend/e2e/beginner_experience.spec.ts`
- `docs/education/OCEANX_BEGINNER_GUIDE.md`, `docs/education/OCEANX_SCREEN_EXPLANATION_MAP.md`
- `docs/validation/beginner-experience-assets/`
- this report

Modified:

- `frontend/src/App.tsx` - renders `ScreenGuide` inside `<main>`
- `frontend/src/views/StabilityAnalysisView.tsx` - missing-value unit fix
- `frontend/e2e/phase2_data_states.spec.ts` - the signed-out `/Ingest/i` guard now
  excludes the glossary help chip, whose accessible name is "Explain: Ingested
  records" but performs no ingest action
- `docs/validation/FINAL_EVIDENCE_INDEX.md` - section 14, additive

Test-only refinements worth recording: `VIEW_MODE_DESCRIPTIONS.simple` no longer
contains the words "next step", because Playwright's `getByTitle` matches names as
case-insensitive substrings and the description collided with the stepper's
`Next Step` tooltip. The copy change is cosmetic; the guard remains as strict as
before.

## 12. Not verified

- The five research documents (section 6) do not exist here, so no statement in
  this phase could be checked against them.
- Beginner screenshots were not captured on a tenant whose latest experiment is a
  completed run; the release database has no completed run with stability
  comparisons that the stability endpoint returns. The computed-result path is
  therefore exercised by unit fixtures and the synthetic e2e suite, not by the
  screenshots.
- No scientific claim in this phase was reviewed by a scientist. Nothing needed
  the `NEEDS SCIENTIFIC REVIEW` marker, and no new scientific statement was
  introduced.
- No assistive-technology session (screen reader) was run; accessibility is
  verified structurally (`aria-pressed`, `aria-label`, groups, headings, focus
  rings), not by a manual AT pass.

## 13. Environment and integrity

| Item | Value |
|---|---|
| Branch / HEAD | `reconcile/local-improvements` / `26c756090eaae06cd4a15acec73342bba72f3d18` |
| Working tree | 69 entries - 29 modified, 40 untracked, 0 staged |
| Commit / push / merge | none |
| Release database | schema v7, 21,360,640 B, SHA-256 `DEE8F6640E255B49746C1A927E8E7E845C110AE445A7D381E792B85A58C69461` - unchanged |
| Migrations run | none |
| Other worktree (`Mini-Project`) | not touched |
| Scientific values | `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0`, RSI `0.5959143907173985`, four-score mean `0.5995581764290283` - unchanged |

## 14. Reproduction

```powershell
cd frontend
npx tsc -b --pretty false          # expect exit 0
npm run lint                       # expect exit 0, 4 pre-existing warnings
npm run build                      # expect exit 0, writes dist/
npx vitest run --pool=vmThreads    # expect 17 files, 167/167
$env:OCEANX_PYTHON='C:\Users\admin\AppData\Local\Temp\opencode\oceanx-py312\Scripts\python.exe'
npx playwright test e2e/beginner_experience.spec.ts   # expect 9/9
```

The build must be rerun after any `src` change before screenshots or Playwright:
the e2e project serves `frontend/dist`, not the dev server.
